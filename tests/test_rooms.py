import json

import numpy as np
import pytest

from coupbot import engine as classic
from coupbot.expansion import engine as expansion
from coupbot.games import GAMES
from coupbot.model import NumpyPolicy
from coupbot.server.rooms import PLACES, Brain, Room, RoomError

COSTS = {"assassinate": 3, "coup": 7, "convert": 1, "convert_other": 2}
both_games = pytest.mark.parametrize("game", ["classic", "expansion"])


def untrained(game):
    rng = np.random.default_rng(0)
    obs, _, actions = GAMES[game].sizes
    sizes = [obs, 16, actions]
    return NumpyPolicy([(rng.normal(size=(b, a)).astype(np.float32) * 0.1, np.zeros(b, np.float32)) for a, b in zip(sizes, sizes[1:])])


def new_room(seed=0, game="classic", critic=None):
    room = Room("TEST", {name: Brain(untrained(name), critic) for name in GAMES}, seed)
    room.set_game(game)
    return room


def make_room(humans=1, bots=2, seed=0, game="classic"):
    room = new_room(seed, game)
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


@both_games
@pytest.mark.parametrize("humans,bots", [(1, 1), (1, 5), (2, 0), (3, 2), (6, 0)])
def test_games_finish_and_the_log_explains_every_coin_and_card(game, humans, bots):
    rng = np.random.default_rng(humans * 10 + bots)
    room, _ = make_room(humans, bots, game=game)
    g, seen = room.rules, set()
    for i in range(24):  # twice with every cast of the expansion
        room.set_game(game, money=PLACES["money"][i % 3], court=PLACES["court"][i % 4])
        room.start()
        n = len(room.table)
        coins = {p: int(room.state[g.COINS + p]) for p in range(n)}
        side = {p: int(room.state[g.SIDE + p]) for p in range(n)} if game == "expansion" else {}
        reserve = 0
        finish(room, rng)
        lost = dict.fromkeys(range(n), 0)
        for e in room.log:
            seen.add(e["t"])
            if e["t"] == "act":
                coins[e["p"]] -= COSTS.get(e["verb"], 0)
            elif e["t"] == "convert":
                side[e["target"]] = 1 - side[e["target"]]
                assert side[e["target"]] == e["side"]
                reserve += e["amount"]
            elif e["t"] == "refund":
                coins[e["p"]] += e["amount"]
            elif e["t"] == "gift" or e["t"] == "donate" and e["coin"]:
                coins[e["p"]] -= 1
                coins[e["to"]] += 1
            elif e["t"] == "gain":
                coins[e["p"]] += e["amount"]
                if e["source"] == "reserve":
                    assert e["amount"] == reserve
                    reserve = 0
                elif e["source"] is not None:
                    coins[e["source"]] -= e["amount"]
            elif e["t"] == "lose":
                lost[e["p"]] += 1
            elif e["t"] == "out":
                coins[e["p"]] = 0
            assert min(coins.values()) >= 0
        winner = room.log[-1]["p"]
        assert room.log[-1]["t"] == "win" and lost[winner] < 2
        assert all(lost[p] == 2 for p in range(n) if p != winner)
        assert coins == {p: int(room.state[g.COINS + p]) for p in range(n)}
        if game == "expansion":
            assert side == {p: int(room.state[g.SIDE + p]) for p in range(n)}
            assert reserve == room.state[g.RESERVE]
    new = {"gift", "convert", "show", "returned", "replaced", "handed", "dealt", "donate", "shared", "united"}
    assert seen & new == (new if game == "expansion" else set())


@both_games
def test_views_never_contain_other_hands(game):
    rng = np.random.default_rng(3)
    room, people = make_room(3, 2, game=game)
    g = room.rules
    watcher = room.join("Watcher")
    room.leave(watcher)
    for _ in range(8):
        room.start()

        def check():
            for viewer in [*people, watcher]:
                view = room.view(viewer)
                json.dumps(view)  # everything must be sendable
                for p, player in enumerate(view["players"]):
                    if room.table[p] is not viewer:
                        assert player["hand"] is None
                        assert player["held"] == g.cards_held(room.state, p)
                for e, aside in zip(view["log"], room.asides):
                    if aside and view["you"] not in aside[0]:
                        assert "role" not in e
                    elif aside:
                        assert e["role"] in view["roles"]

        finish(room, rng, check)
        assert all(p["hand"] is not None for p in room.view(people[0])["players"])


def test_early_answers_wait_their_turn_and_stale_clicks_are_ignored():
    g = classic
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


@both_games
def test_illegal_moves_are_refused(game):
    room, people = make_room(1, 1, game=game)
    g = room.rules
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


def finished_game(seed, n=4, humans=1, critic=None, game="classic"):
    """Play a whole game with the untrained policy making every move."""
    room = new_room(seed, game, critic)
    people = [room.join(f"P{i}") for i in range(humans)]
    room.set_bots(n - humans)
    room.start()
    views = []
    while room.phase == "playing":
        views += [json.dumps(room.view(m)) for m in room.members]
        room.apply(room.bot_action())
    return room, people, views


@both_games
def test_the_truth_stays_hidden_until_the_game_is_over(game):
    room, people, views = finished_game(3, game=game)
    assert views and not any('"review"' in v or '"bluff"' in v or '"deal"' in v for v in views)
    assert "review" in room.view(people[0])
    room.to_lobby()
    assert "review" not in room.view(people[0])


@both_games
def test_review_matches_what_happened(game):
    lies = 0
    for seed in range(12):
        room, _, _ = finished_game(seed, game=game)
        review = room.review()
        assert len(review["bluff"]) == len(review["chance"]) == len(room.log) == len(room.asides)
        assert [len(hand) for hand in review["deal"]] == [2] * 4
        said = {(e["turn"], e["p"], e["role"]): review["bluff"][i] for i, e in enumerate(room.log) if e["t"] in ("act", "block")}
        denied = {(e["turn"], e["p"]) for e in room.log if e.get("denies")}
        for (turn, p, role), bluff in said.items():
            hand = next(m["hand"] for m in review["moves"] if (m["turn"], m["p"]) == (turn, p) and m["phase"] in ("turn", "block") and m["verb"] != "pass")
            lie = None if role is None else (role in hand) if (turn, p) in denied else (role not in hand)
            assert bluff == lie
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


@both_games
def test_win_chances_always_add_up_and_end_with_the_winner(game):
    class Fair:
        def win_chance(self, obs, hidden, n):
            return np.array([0.4])

    room, _, _ = finished_game(5, critic=Fair(), game=game)
    chance = room.review()["chance"]
    assert all(abs(sum(c) - 1) < 0.01 for c in chance)
    assert chance[-1] == [float(p == room.state[room.rules.WINNER]) for p in range(4)]


def test_drawing_cards_for_an_exchange_is_shown():
    seen = 0
    for seed in range(12):
        room, _, _ = finished_game(seed)
        kinds = [e["t"] for e in room.log]
        assert kinds.count("draw") == kinds.count("exchanged")
        seen += kinds.count("draw")
    assert seen


def test_speed_and_skipping():
    room = new_room(1)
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


# --- Only in the expansion ----------------------------------------------------
def deal(room, hands, coins, first=0, sides=None):
    """Start a game and replace what was dealt. Hands use role places, not card numbers."""
    g, s = expansion, room.state
    room.last_winner = room.members[first]
    room.start()
    for p, hand in enumerate(hands):
        s[g.COINS + p] = coins[p]
        if sides:
            s[g.SIDE + p] = sides[p]
        for r in range(5):
            s[g.DECK + r] += s[g.HAND + p * 5 + r]
            s[g.HAND + p * 5 + r] = hand.count(r)
            s[g.DECK + r] -= hand.count(r)


def table_for(money, court, humans=3):
    room, people = make_room(humans, 0, game="expansion")
    room.set_game("expansion", money=money, court=court)
    return room, people


def play(room, *actions):
    for a in actions:
        assert room._legal()[a], a
        room.apply(a)


def test_the_host_picks_the_game_and_its_cards():
    room, people = make_room(1, 2)
    room.set_game("expansion", money="bureaucrat", court=None)
    for seed in range(10):
        room.start()
        cards = room.view(people[0])["roles"]
        assert cards[0] == 8 and cards[3] in (5, 6, 7), "a surprise is always one of the new cards"
        with pytest.raises(RoomError):
            room.set_game("classic")
        finish(room, np.random.default_rng(seed))
    for bad in ({"money": "jester"}, {"court": "king"}):
        with pytest.raises(RoomError):
            room.set_game("expansion", **bad)
    with pytest.raises(RoomError):
        room.set_game("chess")
    room.set_game("classic")
    view = room.view(people[0])
    assert view["phase"] == "lobby" and view["game"] == "classic" and view["cast"]["money"] == "bureaucrat"
    room.start()
    assert room.view(people[0])["roles"] == [0, 1, 2, 3, 4] and "reserve" not in room.view(people[0])


def test_every_place_can_be_filled_with_every_card():
    for money in PLACES["money"]:
        for court in PLACES["court"]:
            room, people = table_for(money, court, humans=2)
            room.start()
            names = [expansion.CARD_NAMES[c].lower() for c in room.view(people[0])["roles"]]
            assert names == [money, "assassin", "captain", court, "contessa"]


def test_an_examined_card_is_only_shown_to_the_two_players_involved():
    g = expansion
    room, people = table_for("duke", "inquisitor")
    deal(room, [[3, 0], [1, 2], [4, 4]], [2, 2, 2], sides=[0, 1, 1])
    play(room, g.EXAMINE, g.PASS, g.PASS)
    assert room.waiting() == [1] and room.view(people[1])["pending"]["phase"] == "show"
    play(room, g.GIVE_UP + 1)
    asked, shown, watching = (room.view(m) for m in people)
    assert asked["prompt"]["tray"] == [{"role": 1, "from": 1}]
    assert {a["verb"] for a in asked["prompt"]["actions"]} == {"pass", "replace"}
    assert shown["prompt"] is None and shown["log"][-1]["role"] == 1 == asked["log"][-1]["role"]
    assert watching["log"][-1] == {"t": "show", "p": 1, "ms": 1000, "turn": 0, "to": 0}
    play(room, g.REPLACE)
    assert room.view(people[2])["log"][-1]["t"] == "replaced" and "role" not in room.view(people[2])["log"][-1]


def test_the_jester_sees_the_cards_they_may_deal_out():
    g = expansion
    room, people = table_for("duke", "jester")
    deal(room, [[3, 0], [1, 2], [4, 4]], [2, 2, 2], sides=[0, 1, 1])
    play(room, g.DISORDER, g.PASS, g.PASS, g.PASS, g.GIVE_UP + 2)
    drawn = int(room.state[g.DRAWN])
    desk = room.view(people[0])["prompt"]
    assert desk["tray"] == [{"role": 2, "from": 1}, {"role": room.cards[drawn], "from": "deck"}]
    assert desk["hand"] == [0, 6]
    play(room, g.GIVE_UP + 0)  # hand over my own Duke
    desk = room.view(people[0])["prompt"]
    assert len(desk["tray"]) + len(desk["hand"]) == 3
    play(room, g.GIVE_UP + 2)
    assert room.view(people[0])["log"][-1]["role"] == 0 == room.view(people[1])["log"][-1]["role"]
    assert "role" not in room.view(people[2])["log"][-1]


def test_everyone_answers_the_socialist_at_once():
    g = expansion
    room, people = table_for("duke", "socialist")
    deal(room, [[3, 0], [1, 2], [4, 4]], [2, 2, 2])
    play(room, g.SHARE, g.PASS, g.PASS)
    assert room.waiting() == [1, 2]
    assert room.reply(2, g.GIVE_UP + 4, room.window) and not room.advance()
    assert room.view(people[1])["waiting"] == [1]
    assert room.reply(1, g.GIVE_COIN, room.window) and room.advance() and room.advance()
    assert [(e["p"], e["coin"], e.get("role")) for e in room.view(people[0])["log"][-2:]] == [(1, True, None), (2, False, 4)]
    assert "role" not in room.view(people[1])["log"][-1]
    assert room.view(people[0])["prompt"]["tray"] == [{"role": 4, "from": 2}]
    play(room, g.GIVE_UP + 0)
    desk = room.view(people[0])["prompt"]
    assert desk == {**desk, "hand": [7], "tray": [{"role": 4, "from": 2}, {"role": 0, "from": 0}]}
    play(room, g.TAKE + 4)
    assert room.log[-1] == {"t": "shared", "p": 0, "ms": 1400, "turn": 0, "to": [2]}


def test_a_failed_gamble_and_an_honest_embezzler():
    g = expansion
    room, people = table_for("speculator", "jester")
    deal(room, [[1, 1], [1, 2], [4, 4]], [4, 2, 2])
    play(room, g.GAMBLE, g.CHALLENGE)
    assert [e["t"] for e in room.log[1:]] == ["act", "challenge", "gain"]
    assert room.log[-1]["p"] == 1 and room.log[-1]["amount"] == 4 and room.log[-1]["source"] == 0

    room, people = table_for("speculator", "jester")
    deal(room, [[1, 2], [1, 2], [4, 4]], [4, 2, 2])
    room.state[g.RESERVE] = 3
    play(room, g.EMBEZZLE, g.CHALLENGE)
    said = room.log[-1]
    assert said["honest"] and said["denies"] and said["cards"] == [1, 2] and said["role"] == 9
    play(room, int(np.flatnonzero(room._legal())[0]))
    assert room.log[-1]["t"] == "gain" and room.log[-1]["source"] == "reserve" and room.log[-1]["amount"] == 3
    assert room.secrets[1]["bluff"] is False


def test_everyone_hears_when_only_one_side_is_left():
    g = expansion
    room, people = table_for("duke", "jester")
    deal(room, [[1, 1], [1, 2], [4, 4]], [5, 2, 2], sides=[0, 1, 1])
    play(room, g.CONVERT)
    assert [e["t"] for e in room.log[1:]] == ["act", "convert", "united"] and room.log[-1]["now"]
    play(room, g.CONVERT_OTHER)
    assert room.log[-1]["t"] == "united" and not room.log[-1]["now"]


def test_only_opponents_are_asked_about_foreign_aid():
    g = expansion
    room, people = table_for("duke", "jester")
    deal(room, [[1, 1], [1, 2], [4, 4]], [2, 2, 2], sides=[0, 0, 1])
    play(room, g.FOREIGN_AID)
    assert room.waiting() == [2]
