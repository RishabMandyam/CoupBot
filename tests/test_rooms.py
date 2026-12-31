import json

import numpy as np
import pytest

from coupbot import engine as g
from coupbot.features import OBS_SIZE
from coupbot.model import NumpyPolicy
from coupbot.server.rooms import Room, RoomError


def untrained():
    rng = np.random.default_rng(0)
    sizes = [OBS_SIZE, 16, g.N_ACTIONS]
    return NumpyPolicy([(rng.normal(size=(b, a)).astype(np.float32) * 0.1, np.zeros(b, np.float32)) for a, b in zip(sizes, sizes[1:])])


def make_room(humans=1, bots=2, seed=0):
    room = Room("TEST", untrained(), seed)
    people = [room.join(f"P{i}") for i in range(humans)]
    for m in people:
        m.connections = 1
    room.set_bots(bots)
    return room, people


def finish(room, rng, check=lambda: None):
    for _ in range(20_000):
        if room.phase != "playing":
            return
        check()
        for seat in room.waiting():
            if not room.table[seat].bot and seat not in room.replies:
                actions = room.view(room.table[seat])["prompt"]["actions"]
                assert room.reply(seat, actions[rng.integers(len(actions))]["id"], room.window)
        if not room.advance():
            room.apply(room.bot_action())
    raise AssertionError("the game never ended")


@pytest.mark.parametrize("humans,bots", [(1, 1), (1, 5), (2, 0), (3, 2), (6, 0)])
def test_games_finish_and_the_log_explains_every_coin_and_card(humans, bots):
    rng = np.random.default_rng(humans * 10 + bots)
    room, _ = make_room(humans, bots)
    for _ in range(25):
        room.start()
        n = len(room.table)
        coins = {p: int(room.state[g.COINS + p]) for p in range(n)}
        finish(room, rng)
        lost = dict.fromkeys(range(n), 0)
        for e in room.log:
            if e["t"] == "act":
                coins[e["p"]] -= {"assassinate": 3, "coup": 7}.get(e["verb"], 0)
            elif e["t"] == "refund":
                coins[e["p"]] += e["amount"]
            elif e["t"] == "gain":
                coins[e["p"]] += e["amount"]
                if e["source"] is not None:
                    coins[e["source"]] -= e["amount"]
            elif e["t"] == "lose":
                lost[e["p"]] += 1
            elif e["t"] == "out":
                coins[e["p"]] = 0
        winner = room.log[-1]["p"]
        assert room.log[-1]["t"] == "win" and lost[winner] < 2
        assert all(lost[p] == 2 for p in range(n) if p != winner)
        assert coins == {p: int(room.state[g.COINS + p]) for p in range(n)}


def test_views_never_contain_other_hands():
    rng = np.random.default_rng(3)
    room, people = make_room(3, 2)
    room.start()

    def check():
        for viewer in [*people, room.join("Watcher") if len(room.members) < 6 else room.members[3]]:
            view = room.view(viewer)
            json.dumps(view)  # everything must be sendable
            for p, player in enumerate(view["players"]):
                if room.table[p] is not viewer:
                    assert player["hand"] is None
                    assert player["held"] == g.cards_held(room.state, p)

    finish(room, rng, check)
    assert all(p["hand"] is not None for p in room.view(people[0])["players"])


def test_early_answers_wait_their_turn_and_stale_clicks_are_ignored():
    room, people = make_room(3, 0, seed=1)
    room.start()
    first = room.actor
    assert room.reply(first, g.TAX, room.window) and room.advance()
    second, third = room.waiting()
    window = room.window
    assert room.reply(third, g.CHALLENGE, window)
    assert not room.advance()  # the second player has not spoken yet
    assert room.view(room.table[second])["waiting"] == [second]
    assert room.reply(second, g.CHALLENGE, window) and room.advance()
    assert room.log[2]["t"] == "challenge" and room.log[2]["p"] == second
    assert not room.reply(third, g.CHALLENGE, window)  # that question is over
    assert room.replies == {}


def test_illegal_moves_are_refused():
    room, people = make_room(1, 1)
    room.start()
    while room.table[room.actor].bot:
        room.apply(room.bot_action())
    seat = room.actor
    with pytest.raises(RoomError):
        room.reply(seat, g.GIVE_UP if room.state[g.PHASE] == g.P_TURN else g.TAX, room.window)
    with pytest.raises(RoomError):
        room.reply(seat, 999, room.window)


def test_people_take_seats_from_bots_and_advice_is_solo_only():
    room, people = make_room(1, 5)
    room.set_advice(True)
    room.join("Friend")
    assert len(room.members) == 6 and len(room.humans) == 2 and not room.advice
    with pytest.raises(RoomError):
        room.set_advice(True)
    for _ in range(4):
        room.join("Friend")
    assert len({m.name for m in room.members}) == 6
    with pytest.raises(RoomError):
        room.join("Seventh")


def finished_game(seed, n=4, humans=1, critic=None):
    """Play a whole game with the untrained policy making every move."""
    room = Room("TEST", untrained(), seed, critic)
    people = [room.join(f"P{i}") for i in range(humans)]
    room.set_bots(n - humans)
    room.start()
    views = []
    while room.phase == "playing":
        views += [json.dumps(room.view(m)) for m in room.members]
        room.apply(room.bot_action())
    return room, people, views


def test_the_truth_stays_hidden_until_the_game_is_over():
    room, people, views = finished_game(3)
    assert views and not any('"review"' in v or '"bluff"' in v or '"deal"' in v for v in views)
    assert "review" in room.view(people[0])
    room.to_lobby()
    assert "review" not in room.view(people[0])


def test_review_matches_what_happened():
    lies = 0
    for seed in range(12):
        room, _, _ = finished_game(seed)
        review = room.review()
        assert len(review["bluff"]) == len(review["chance"]) == len(room.log)
        assert [len(hand) for hand in review["deal"]] == [2] * 4
        said = {(e["turn"], e["p"], e["role"]): review["bluff"][i] for i, e in enumerate(room.log) if e["t"] in ("act", "block")}
        for (turn, p, role), bluff in said.items():
            hand = next(m["hand"] for m in review["moves"] if (m["turn"], m["p"]) == (turn, p) and m["verb"] not in ("pass", "challenge", "give_up"))
            assert bluff == (None if role is None else role not in hand)
            lies += bool(bluff)
        for e in room.log:
            if e["t"] == "challenge":
                assert said[e["turn"], e["against"], e["role"]] == (not e["honest"])
        for p, s in enumerate(review["stats"]):
            assert s["bluffs"] == sum(bool(b) for b, e in zip(review["bluff"], room.log) if e["p"] == p)
            assert s["caught"] <= s["bluffs"] <= s["claims"] and s["right"] <= s["challenges"]
        for m in review["moves"]:
            assert 0 <= m["chance"] <= m["best"]["chance"] <= 1
    assert lies > 20


def test_win_chances_always_add_up_and_end_with_the_winner():
    class Fair:
        def win_chance(self, obs, hidden, n):
            return np.array([0.4])

    room, _, _ = finished_game(5, critic=Fair())
    chance = room.review()["chance"]
    assert all(abs(sum(c) - 1) < 0.01 for c in chance)
    assert chance[-1] == [float(p == room.state[g.WINNER]) for p in range(4)]


def test_drawing_cards_for_an_exchange_is_shown():
    seen = 0
    for seed in range(12):
        room, _, _ = finished_game(seed)
        kinds = [e["t"] for e in room.log]
        assert kinds.count("draw") == kinds.count("exchanged")
        seen += kinds.count("draw")
    assert seen


def test_speed_and_skipping():
    room = Room("TEST", untrained(), 1)
    room.join("A")
    room.set_bots(2)
    with pytest.raises(RoomError):
        room.set_speed("warp")
    room.set_speed("fast")
    room.start()
    assert room.view(room.members[0])["pace"] < 1
    assert not room.view(room.members[0])["canSkip"]
    while room.phase == "playing" and room.people_left():
        room.apply(room.bot_action())
    assert room.phase == "over" or room.view(room.members[0])["canSkip"]
