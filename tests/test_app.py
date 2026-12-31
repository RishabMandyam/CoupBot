"""Plays whole games over the real WebSocket protocol."""

import re

import numpy as np
import pytest
from fastapi.testclient import TestClient

from coupbot import engine as g
from coupbot.features import HIDDEN_SIZE, OBS_SIZE
from coupbot.server import app as server


@pytest.fixture
def client(tmp_path, monkeypatch):
    rng = np.random.default_rng(0)
    np.savez(tmp_path / "tiny-critic.npz", w0=np.zeros((g.MAX_PLAYERS, OBS_SIZE + HIDDEN_SIZE), np.float32), b0=np.zeros(g.MAX_PLAYERS, np.float32))
    np.savez(tmp_path / "tiny.npz", w0=rng.normal(size=(g.N_ACTIONS, OBS_SIZE)).astype(np.float32) * 0.1, b0=np.zeros(g.N_ACTIONS, np.float32))
    monkeypatch.setattr(server, "MODEL", tmp_path / "tiny.npz")
    monkeypatch.setattr(server.LiveRoom, "pause", lambda self: 0)
    server.rooms.clear()
    with TestClient(server.app) as client:
        yield client


def until(ws, wanted):
    """Read messages until one satisfies `wanted`."""
    for _ in range(5000):
        message = ws.receive_json()
        if wanted(message):
            return message
    raise AssertionError("the expected message never came")


def test_a_person_can_play_a_whole_game_against_bots(client):
    code = client.post("/api/rooms").json()["code"]
    rng = np.random.default_rng(0)
    with client.websocket_connect(f"/ws/{code}?name=Ana") as ws:
        ws.send_json({"type": "bots", "count": 3})
        ws.send_json({"type": "start"})
        view = until(ws, lambda m: m.get("phase") == "playing")
        done = -1
        while view["phase"] == "playing":
            assert all(p["hand"] is None for i, p in enumerate(view["players"]) if i != view["you"])
            if view["prompt"] and view["window"] != done:
                done = view["window"]
                options = view["prompt"]["actions"]
                ws.send_json({"type": "act", "action": options[rng.integers(len(options))]["id"], "window": done})
            view = until(ws, lambda m: m["type"] == "view")
        assert view["winner"] in range(4)
        assert view["review"]["judged"] and len(view["review"]["deal"]) == 4
        ws.send_json({"type": "start"})
        assert until(ws, lambda m: m.get("phase") == "playing")["log"][0]["t"] == "start"


def test_two_people_share_a_table_and_can_reconnect(client):
    code = client.post("/api/rooms").json()["code"]
    with client.websocket_connect(f"/ws/{code}?name=Ana") as ana:
        with client.websocket_connect(f"/ws/{code.lower()}?name=Ana") as ben:
            token = ben.receive_json()["token"]
            assert [m["name"] for m in until(ben, lambda m: m["type"] == "view")["members"]] == ["Ana", "Ana 2"]
            ben.send_json({"type": "start"})
            assert "host" in until(ben, lambda m: m["type"] == "error")["message"]
            ana.send_json({"type": "start"})
            hand = until(ben, lambda m: m.get("phase") == "playing")["players"][1]["hand"]
        with client.websocket_connect(f"/ws/{code}?token={token}") as ben:
            view = until(ben, lambda m: m["type"] == "view")
            assert view["you"] == 1 and view["players"][1]["hand"] == hand


def test_bad_input_is_survivable(client):
    with client.websocket_connect("/ws/NOPE") as ws:
        assert ws.receive_json()["type"] == "gone"
    code = client.post("/api/rooms").json()["code"]
    with client.websocket_connect(f"/ws/{code}?name=Ana") as ws:
        for junk in ({"type": "bots"}, {"type": "bots", "count": "many"}, {"type": "act", "action": None}, {"type": "???"}, []):
            ws.send_json(junk)
        ws.send_json({"type": "bots", "count": 99})
        assert len(until(ws, lambda m: len(m.get("members", [])) > 1)["members"]) == 6


def test_every_file_the_page_needs_is_served_fresh(client):
    static = server.STATIC
    for path in [p for p in static.rglob("*") if p.is_file() and not p.name.startswith(".")]:
        response = client.get(f"/static/{path.relative_to(static)}")
        assert response.status_code == 200 and response.headers["cache-control"] == "no-cache"
    text = "".join(p.read_text() for p in static.glob("*.*") if p.suffix in (".js", ".css", ".html"))
    for name in set(re.findall(r"(?:art|fonts)/([\w-]+\.(?:png|svg|woff2))", text)):
        assert list(static.rglob(name)), f"{name} is used but missing"


def test_speed_reaches_every_screen(client):
    code = client.post("/api/rooms").json()["code"]
    with client.websocket_connect(f"/ws/{code}?name=Ana") as ws:
        ws.send_json({"type": "speed", "to": "fast"})
        assert until(ws, lambda m: m.get("speed") == "fast")["pace"] < 1
        ws.send_json({"type": "speed", "to": "warp"})
        assert "speed" in until(ws, lambda m: m["type"] == "error")["message"]


def test_photos_of_your_own_cards_replace_the_paintings(client, tmp_path, monkeypatch):
    monkeypatch.setattr(server, "MY_CARDS", tmp_path)
    assert client.get("/api/cards").json() == []
    assert client.get("/cards/duke").status_code == 404
    (tmp_path / "duke.jpg").write_bytes(b"a photo")
    (tmp_path / "secret.jpg").write_bytes(b"not a card")
    assert client.get("/api/cards").json() == ["duke"]
    assert client.get("/cards/duke").content == b"a photo"
    assert client.get("/cards/secret").status_code == 404
