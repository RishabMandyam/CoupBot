"""Web server for playing against the bot.

Each browser holds one WebSocket. After every change the server sends each person
a complete picture of what *they* may see, so nothing can get out of step and
hidden cards never leave this process.
"""

import asyncio
import json
import os
import random
import socket
import time
from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI, Request, WebSocket, WebSocketDisconnect
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles

from ..games import game_of
from ..model import NumpyCritic, NumpyPolicy, critic_path
from .rooms import CARD_NAMES, CODE_LETTERS, SPEEDS, Brain, Room, RoomError

STATIC = Path(__file__).parent / "static"
MODELS = Path(__file__).parents[2] / "models"
# One bot per game. COUPBOT_MODEL swaps in another one; its game is recognised by itself.
BRAINS = [MODELS / "coupbot.npz", MODELS / "expansion.npz"]
if "COUPBOT_MODEL" in os.environ:
    BRAINS.append(Path(os.environ["COUPBOT_MODEL"]))
# Photos of your own cards go here and replace the built-in portraits.
MY_CARDS = Path(__file__).parents[2] / "my-cards"
PICTURES = (*(name.lower() for name in CARD_NAMES), "back")
MAX_ROOMS = 200
AWAY_AFTER = 30  # seconds before a bot fills in for someone who dropped out
EMPTY_ROOM_LIFETIME = 60 * 30


class LiveRoom(Room):
    """A Room plus the sockets watching it and the task that keeps it moving."""

    def __init__(self, code, brains):
        super().__init__(code, brains)
        self.sockets = {}  # WebSocket -> Member
        self.changed = asyncio.Event()
        self.task = None
        self.last_used = time.monotonic()
        self.shown_until = 0.0  # when everyone will have seen what has happened so far
        self.skipping = False

    def _note(self, kind, seat, **details):
        super()._note(kind, seat, **details)
        seconds = self.log[-1]["ms"] / 1000 * SPEEDS[self.speed]
        self.shown_until = max(self.shown_until, time.monotonic()) + seconds

    async def broadcast(self):
        self.last_used = time.monotonic()
        for socket_, member in list(self.sockets.items()):
            try:
                await socket_.send_text(json.dumps({"type": "view", **self.view(member)}))
            except Exception:
                self.sockets.pop(socket_, None)

    def pause(self):
        """How long to wait before a bot acts. It must not depend on its cards."""
        if self.skipping:
            return 0
        thinking = 0.7 if self.state[self.rules.PHASE] == self.rules.P_TURN else 0.3
        return max(self.shown_until - time.monotonic(), 0) + thinking * SPEEDS[self.speed]

    async def play(self):
        """Run one game: bots move by themselves, people when their answer arrives."""
        self.skipping = False
        await self.broadcast()
        while self.phase == "playing":
            window = self.window
            if self.advance():
                await self.broadcast()
                continue
            seat = self.actor
            if self.controlled_by_bot(seat):
                await asyncio.sleep(self.pause())
                if self.window == window and self.actor == seat and self.controlled_by_bot(seat):
                    self.apply(self.bot_action())
                    if not self.skipping or self.phase == "over":
                        await self.broadcast()
                continue
            self.changed.clear()
            try:
                here = self.table[seat].connections > 0
                await asyncio.wait_for(self.changed.wait(), None if here else AWAY_AFTER)
            except asyncio.TimeoutError:
                if self.table[seat].connections == 0:
                    self.table[seat].away = True
                    await self.broadcast()


rooms: dict[str, LiveRoom] = {}


async def sweep():
    """Forget rooms nobody has used for a while."""
    while True:
        await asyncio.sleep(60)
        for code, room in list(rooms.items()):
            if not room.sockets and time.monotonic() - room.last_used > EMPTY_ROOM_LIFETIME:
                if room.task:
                    room.task.cancel()
                del rooms[code]


@asynccontextmanager
async def lifespan(app):
    app.state.brains = {}
    for path in BRAINS:
        if not path.exists():
            raise SystemExit(f"No trained bot found at {path}. Train one with: python -m coupbot.train")
        policy, judge = NumpyPolicy.load(path), critic_path(path)
        app.state.brains[game_of(policy).name] = Brain(policy, NumpyCritic.load(judge) if judge.exists() else None)
    task = asyncio.create_task(sweep())
    yield
    task.cancel()


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
FRESH = {"Cache-Control": "no-cache"}  # ask again each time, so an update never mixes old and new files


class FreshFiles(StaticFiles):
    def file_response(self, *args, **kwargs):
        response = super().file_response(*args, **kwargs)
        response.headers.update(FRESH)
        return response


app.mount("/static", FreshFiles(directory=STATIC), name="static")


def lan_address():
    """This computer's address on the local network, if it has one."""
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(("10.255.255.255", 1))  # sends nothing; just picks an interface
            return s.getsockname()[0]
        except OSError:
            return None


@app.get("/")
@app.get("/r/{code}")
async def page(code: str = ""):
    return FileResponse(STATIC / "index.html", headers=FRESH)


@app.post("/api/rooms")
async def create_room(request: Request):
    if len(rooms) >= MAX_ROOMS:
        return JSONResponse({"error": "Too many tables are open. Try again in a few minutes."}, 503)
    code = "".join(random.SystemRandom().choices(CODE_LETTERS, k=4))
    while code in rooms:
        code = "".join(random.SystemRandom().choices(CODE_LETTERS, k=4))
    room = LiveRoom(code, request.app.state.brains)
    try:
        wanted = json.loads(await request.body() or "{}")
        if wanted:
            room.set_game(wanted["game"], **wanted.get("cast", {}))
    except (RoomError, AttributeError, KeyError, TypeError, ValueError):
        return JSONResponse({"error": "That game does not exist."}, 400)
    rooms[code] = room
    return {"code": code}


def own_card(name):
    for ending in (".jpg", ".jpeg", ".png", ".webp"):
        if (MY_CARDS / (name + ending)).is_file():
            return MY_CARDS / (name + ending)
    return None


@app.get("/api/cards")
async def cards():
    """Which card pictures are the player's own photos."""
    return [name for name in PICTURES if own_card(name)]


@app.get("/cards/{name}")
async def card(name: str):
    path = own_card(name) if name in PICTURES else None
    return FileResponse(path, headers=FRESH) if path else JSONResponse({"error": "No such card."}, 404)


@app.get("/api/share")
async def share(request: Request):
    """The address friends should open, when the host is browsing on localhost."""
    if os.environ.get("COUPBOT_SHARE") != "1":
        return {"origin": None}
    address = lan_address()
    return {"origin": f"http://{address}:{request.url.port}" if address else None}


async def handle(room, member, message):
    kind = message.get("type")
    if kind == "act":
        if room.reply(room.table.index(member) if member in room.table else -1, int(message["action"]), message.get("window")):
            room.changed.set()
        return
    if kind == "leave":
        room.leave(member)
        room.changed.set()
        return
    if kind == "back":
        member.away = False
        return
    if member is not room.host:
        raise RoomError("Only the host can change the table.")
    if kind == "bots":
        room.set_bots(message["count"])
    elif kind == "advice":
        room.set_advice(message["on"])
    elif kind == "speed":
        room.set_speed(message["to"])
    elif kind == "skip":
        if room.phase == "playing" and not room.people_left():
            room.skipping = True
    elif kind == "lobby":
        room.to_lobby()
    elif kind == "game":
        room.set_game(message["game"], **message.get("cast", {}))
    elif kind == "start":
        room.start()
        room.task = asyncio.create_task(room.play())


@app.websocket("/ws/{code}")
async def connect(ws: WebSocket, code: str):
    await ws.accept()
    room = rooms.get(code.upper())
    if room is None:
        await ws.send_text(json.dumps({"type": "gone", "message": f"There is no table with the code {code.upper()[:8]}."}))
        return await ws.close()
    member = room.find(ws.query_params.get("token"))
    try:
        member = member or room.join(ws.query_params.get("name", ""))
    except RoomError as error:
        await ws.send_text(json.dumps({"type": "gone", "message": str(error)}))
        return await ws.close()
    member.connections += 1
    member.away = False
    room.sockets[ws] = member
    room.changed.set()
    try:
        await ws.send_text(json.dumps({"type": "hello", "token": member.token}))
        await room.broadcast()
        while True:
            message = json.loads(await ws.receive_text())
            try:
                await handle(room, member, message)
            except RoomError as error:
                await ws.send_text(json.dumps({"type": "error", "message": str(error)}))
            except (AttributeError, KeyError, TypeError, ValueError):
                continue  # malformed message: ignore it
            await room.broadcast()
            if member not in room.members:
                break  # they left
    except (WebSocketDisconnect, json.JSONDecodeError, RuntimeError):
        pass
    finally:
        room.sockets.pop(ws, None)
        member.connections -= 1
        room.changed.set()
        await room.broadcast()
