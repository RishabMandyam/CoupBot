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

from .. import engine as g
from ..model import NumpyPolicy
from .rooms import CODE_LETTERS, Room, RoomError

STATIC = Path(__file__).parent / "static"
MODEL = Path(os.environ.get("COUPBOT_MODEL", Path(__file__).parents[2] / "models" / "coupbot.npz"))
MAX_ROOMS = 200
AWAY_AFTER = 30  # seconds before a bot fills in for someone who dropped out
EMPTY_ROOM_LIFETIME = 60 * 30


class LiveRoom(Room):
    """A Room plus the sockets watching it and the task that keeps it moving."""

    def __init__(self, code, policy):
        super().__init__(code, policy)
        self.sockets = {}  # WebSocket -> Member
        self.changed = asyncio.Event()
        self.task = None
        self.last_used = time.monotonic()

    async def broadcast(self):
        self.last_used = time.monotonic()
        for socket_, member in list(self.sockets.items()):
            try:
                await socket_.send_text(json.dumps({"type": "view", **self.view(member)}))
            except Exception:
                self.sockets.pop(socket_, None)

    def pause(self):
        """How long a bot appears to think. It must not depend on its cards."""
        phase = self.state[g.PHASE]
        if phase == g.P_TURN:
            return 1.3
        if phase in (g.P_LOSE, g.P_EXCHANGE):
            return 0.9
        return 0.7 if len(self.table) < 4 else 0.45

    async def play(self):
        """Run one game: bots move by themselves, people when their answer arrives."""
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
    if not MODEL.exists():
        raise SystemExit(f"No trained bot found at {MODEL}. Train one with: python -m coupbot.train")
    app.state.policy = NumpyPolicy.load(MODEL)
    task = asyncio.create_task(sweep())
    yield
    task.cancel()


app = FastAPI(lifespan=lifespan, docs_url=None, redoc_url=None, openapi_url=None)
app.mount("/static", StaticFiles(directory=STATIC), name="static")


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
    return FileResponse(STATIC / "index.html")


@app.post("/api/rooms")
async def create_room(request: Request):
    if len(rooms) >= MAX_ROOMS:
        return JSONResponse({"error": "Too many tables are open. Try again in a few minutes."}, 503)
    code = "".join(random.SystemRandom().choices(CODE_LETTERS, k=4))
    while code in rooms:
        code = "".join(random.SystemRandom().choices(CODE_LETTERS, k=4))
    rooms[code] = LiveRoom(code, request.app.state.policy)
    return {"code": code}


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
    elif kind == "lobby":
        room.to_lobby()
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
