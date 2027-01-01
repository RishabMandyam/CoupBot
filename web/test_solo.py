"""Exercise the browser adapter and the real model bundles without a network."""

import json
import zipfile

import pytest

from . import build, solo


@pytest.mark.parametrize("game,count", [("classic", 1), ("expansion", 5)])
def test_solo_round(tmp_path, monkeypatch, game, count):
    monkeypatch.setattr(build, "SITE", tmp_path)
    build.bundle()
    monkeypatch.chdir(tmp_path)
    with zipfile.ZipFile(game + ".zip") as weights:
        assert set(weights.namelist()) == {"policy.npz", "policy-critic.npz"}
        weights.extractall()
    cast = {"money": "speculator", "court": "socialist"} if game == "expansion" else {}
    dispatch = solo.connect(json.dumps({"game": game, "name": "Test", "count": count, "cast": cast}))

    def send(kind, **params):
        return json.loads(dispatch(json.dumps({"type": kind, **params})))

    start = send("start")
    assert start["game"] == game and len(start["players"]) == count + 1
    if cast:
        assert start["cast"] == cast
    assert send("speed", to="invalid")["type"] == "error"
    assert send("speed", to="fast")["speed"] == "fast"
    assert send("skip")["log"] == start["log"]  # still holding cards
    view = send("advice", on=True)
    for _ in range(20_000):
        if view["phase"] == "over":
            break
        assert all(player["hand"] is None for player in view["players"][1:])
        if view["canSkip"]:
            view = send("skip")
            assert view["phase"] == "over"
        elif view["prompt"]:
            actions = view["prompt"]["actions"]
            assert all("advice" in action for action in actions)
            view = send("act", action=actions[0]["id"], window=view["window"])
        else:
            assert view["players"][view["pending"]["actor"]]["bot"]
            view = send("bot")
    assert view["phase"] == "over" and view["review"]["judged"]
    assert len(view["review"]["stats"]) == count + 1
    again = send("start")
    assert again["round"] == 2 and len(again["log"]) == 1
    assert again["advice"] and again["speed"] == "fast"
