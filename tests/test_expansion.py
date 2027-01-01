"""The expansion's rules, one by one, then thousands of random games."""

import numpy as np
import pytest

from coupbot.expansion import engine as g
from coupbot.expansion import scripted
from coupbot.expansion.features import OBS_SIZE, observe
from coupbot.expansion.vecenv import VecExpansion

M, A, C, K, T = g.MONEY, g.ASSASSIN, g.CAPTAIN, g.COURT, g.CONTESSA
ALL = [(money, court) for money in range(3) for court in range(4)]


def game(hands, coins=None, sides=None, money=g.DUKE, court=g.AMBASSADOR, reserve=0):
    """A game where seat 0 is about to move, with the given hands."""
    s = np.zeros(g.STATE_SIZE, dtype=np.int16)
    n = len(hands)
    g.new_game(s, n, 0, money, court)
    s[g.HAND : g.DECK] = 0
    s[g.DECK : g.DECK + 5] = 3
    for p, hand in enumerate(hands):
        s[g.COINS + p] = coins[p] if coins else 2
        for r in hand:
            s[g.HAND + p * 5 + r] += 1
            s[g.DECK + r] -= 1
    if sides:
        s[g.SIDE : g.SIDE + n] = sides
    s[g.RESERVE] = reserve
    return s


def legal(s):
    mask = np.zeros(g.N_ACTIONS, np.bool_)
    g.legal_mask(s, mask)
    return set(np.flatnonzero(mask).tolist())


def play(s, *actions):
    for a in actions:
        assert a in legal(s), f"{g.describe(a, s[g.ACTOR], s[g.N])} is not legal in phase {s[g.PHASE]}"
        g.step(s, a)
    return s


def hand(s, p):
    return sorted(r for r in range(5) for _ in range(s[g.HAND + p * 5 + r]))


def coins(s):
    return s[g.COINS : g.COINS + s[g.N]].tolist()


def stack_deck(s, *roles):
    s[g.DECK : g.DECK + 5] = 0
    for r in roles:
        s[g.DECK + r] += 1


def knows(s, viewer, other, role):
    return s[g.KNOWS + (viewer * 6 + other) * 5 + role]


# --- Allegiance ----------------------------------------------------------------
def test_sides_alternate_from_the_first_player():
    s = np.zeros(g.STATE_SIZE, dtype=np.int16)
    g.new_game(s, 5, 2, 0, 0)
    assert s[g.SIDE : g.SIDE + 5].tolist() == [1, 0, 0, 1, 0]


def test_you_cannot_attack_your_own_side():
    s = game([[A, C], [M, M], [C, T]], coins=[9, 2, 2], sides=[0, 0, 1], court=g.INQUISITOR)
    options = legal(s)
    for base in (g.STEAL, g.ASSASSINATE, g.COUP, g.EXAMINE):
        assert base not in options and base + 1 in options
    assert g.CONVERT_OTHER in options and g.CONVERT_OTHER + 1 in options


def test_when_everyone_is_on_one_side_it_is_open_season():
    s = game([[A, C], [M, M], [C, T]], coins=[9, 2, 2], sides=[1, 1, 1])
    assert {g.STEAL, g.STEAL + 1, g.COUP, g.COUP + 1} <= legal(s)


def test_only_the_other_side_may_block_foreign_aid():
    s = play(game([[A, C], [M, M], [C, T], [T, T]], sides=[0, 0, 1, 0]), g.FOREIGN_AID)
    assert s[g.PHASE] == g.P_BLOCK and s[g.ACTOR] == 2
    play(s, g.PASS)
    assert coins(s) == [4, 2, 2, 2] and s[g.TURN] == 1


def test_allies_may_block_each_other_once_their_rivals_are_gone():
    s = game([[A, C], [M, M], [C, T]], sides=[0, 0, 1])
    s[g.HAND + 2 * 5 : g.HAND + 3 * 5] = 0
    assert play(s, g.FOREIGN_AID)[g.ACTOR] == 1 and s[g.PHASE] == g.P_BLOCK


def test_converting_pays_into_the_reserve():
    s = play(game([[A, C], [M, M], [C, T]], sides=[0, 1, 0]), g.CONVERT)
    assert s[g.SIDE] == 1 and coins(s) == [1, 2, 2] and s[g.RESERVE] == 1 and s[g.TURN] == 1
    play(s, g.CONVERT_OTHER)  # player 1 converts player 2
    assert s[g.SIDE + 2] == 1 and coins(s) == [1, 0, 2] and s[g.RESERVE] == 3


# --- Embezzling ------------------------------------------------------------------
def test_embezzling_takes_the_reserve():
    s = game([[A, C], [M, T]], reserve=5)
    play(s, g.EMBEZZLE, g.PASS)
    assert coins(s) == [7, 2] and s[g.RESERVE] == 0
    assert g.EMBEZZLE not in legal(s)


def test_embezzling_with_the_money_card_is_a_bluff():
    s = play(game([[M, C], [M, T]], reserve=5), g.EMBEZZLE, g.CHALLENGE)
    assert s[g.PHASE] == g.P_LOSE and s[g.ACTOR] == 0
    play(s, g.GIVE_UP + C)
    assert coins(s) == [2, 2] and s[g.RESERVE] == 5 and s[g.CAUGHT] == 1


def test_an_honest_embezzler_shows_everything_and_gets_new_cards():
    s = game([[A, C], [M, T]], reserve=5)
    stack_deck(s, T, T)  # with A and C going in, both new cards come from these four
    play(s, g.EMBEZZLE, g.CHALLENGE, g.GIVE_UP + T)
    assert coins(s) == [7, 2] and len(hand(s, 0)) == 2 and hand(s, 1) == [M] and s[g.PROVEN] == 1


# --- Money roles --------------------------------------------------------------------
def test_each_cast_offers_its_own_actions():
    for money, court in ALL:
        options = legal(game([[A, C], [A, C]], money=money, court=court))
        assert (g.TAX in options) == (money == g.DUKE)
        assert (g.COOPERATE in options) == (money == g.BUREAUCRAT)
        assert (g.GAMBLE in options) == (money == g.SPECULATOR)
        assert (g.EXCHANGE in options) == (court in (g.AMBASSADOR, g.INQUISITOR))
        assert (g.EXAMINE in options) == (court == g.INQUISITOR)
        assert (g.DISORDER in options) == (court == g.JESTER)
        assert (g.SHARE in options) == (court == g.SOCIALIST)


def test_the_bureaucrat_may_give_to_either_side():
    s = game([[M, C], [M, T], [C, T]], sides=[0, 0, 1], money=g.BUREAUCRAT)
    play(s, g.COOPERATE, g.PASS, g.PASS)
    assert coins(s) == [4, 3, 2]


def test_gambling_doubles_up_to_five():
    for have, gain in ((3, 3), (8, 5)):
        s = play(game([[M, C], [M, T]], coins=[have, 2], money=g.SPECULATOR), g.GAMBLE, g.PASS)
        assert coins(s)[0] == have + gain
    assert g.GAMBLE not in legal(game([[M, C], [M, T]], coins=[0, 2], money=g.SPECULATOR))


def test_a_failed_gamble_costs_every_coin():
    s = play(game([[A, C], [M, T], [C, T]], coins=[6, 2, 1], money=g.SPECULATOR), g.GAMBLE, g.PASS, g.CHALLENGE)
    assert coins(s) == [0, 2, 7] and s[g.ACTOR] == 0 and s[g.PHASE] == g.P_LOSE


def test_a_true_gamble_survives_a_challenge():
    s = play(game([[M, C], [M, T]], coins=[4, 2], money=g.SPECULATOR), g.GAMBLE, g.CHALLENGE, g.GIVE_UP + T)
    assert coins(s) == [8, 2]


# --- Court roles ----------------------------------------------------------------------
def test_the_inquisitor_exchanges_one_card():
    s = game([[K, C], [M, T]], court=g.INQUISITOR)
    stack_deck(s, M)
    play(s, g.EXCHANGE, g.PASS)
    assert s[g.PHASE] == g.P_EXCHANGE and hand(s, 0) == [M, C, K]
    play(s, g.GIVE_UP + C)
    assert hand(s, 0) == [M, K] and s[g.DECK + C] == 1


def test_examining_and_handing_back():
    s = play(game([[K, C], [M, T]], court=g.INQUISITOR), g.EXAMINE, g.PASS)
    assert s[g.PHASE] == g.P_SHOW and s[g.ACTOR] == 1
    play(s, g.GIVE_UP + T)
    assert s[g.PHASE] == g.P_VERDICT and s[g.ACTOR] == 0
    play(s, g.PASS)
    assert hand(s, 1) == [M, T] and knows(s, 0, 1, T) == g.SURE and knows(s, 0, 1, M) == 0


def test_examining_and_replacing():
    s = game([[K, C], [M, T]], court=g.INQUISITOR)
    stack_deck(s, A)
    play(s, g.EXAMINE, g.PASS, g.GIVE_UP + M, g.REPLACE)
    assert hand(s, 1) == [A, T] and s[g.DECK + M] == 1  # never the same card back
    assert knows(s, 0, 1, M) == 0


def test_the_jester_trades_at_most_one_card():
    s = game([[K, C], [M, T]], court=g.JESTER)
    stack_deck(s, A)
    play(s, g.DISORDER, g.PASS, g.PASS, g.GIVE_UP + M)
    assert s[g.PHASE] == g.P_DEAL_TARGET and legal(s) == {g.GIVE_UP + r for r in (K, C, M, A)}
    play(s, g.GIVE_UP + C)  # their new card is one of mine, so the deck must get one of theirs
    assert legal(s) == {g.GIVE_UP + M, g.GIVE_UP + A}
    play(s, g.GIVE_UP + A)
    assert hand(s, 0) == [M, K] and hand(s, 1) == [C, T] and s[g.DECK + A] == 1
    assert knows(s, 0, 1, C) == g.SURE and knows(s, 1, 0, M) == g.MAYBE


def test_the_jester_can_be_blocked_by_a_jester():
    s = play(game([[K, C], [M, T]], court=g.JESTER), g.DISORDER, g.PASS)
    assert legal(s) == {g.PASS, g.BLOCK + K}
    play(s, g.BLOCK + K, g.CHALLENGE, g.GIVE_UP + M)  # a bluff: the action goes on
    assert s[g.PHASE] == g.P_DEAL_TARGET and s[g.SHOWN] == T


def test_the_jester_does_not_learn_about_a_second_copy():
    for rest in (M, T):  # the target holds two Dukes, or a Duke and a Contessa
        s = game([[K, C], [M, rest]], court=g.JESTER)
        s[g.KNOWS + (0 * 6 + 1) * 5 + M] = g.SURE
        play(s, g.DISORDER, g.PASS, g.PASS, g.GIVE_UP + M, g.GIVE_UP + C)
        play(s, g.GIVE_UP + s[g.DRAWN])
        assert knows(s, 0, 1, M) == 0


def test_the_socialist_collects_and_deals_back():
    s = game([[K, T], [M, A], [C, C], [T, A]], coins=[2, 2, 0, 3], court=g.SOCIALIST)
    stack_deck(s, K)
    play(s, g.SHARE, g.PASS, g.PASS, g.PASS)
    assert s[g.PHASE] == g.P_DONATE and g.GIVE_COIN in legal(s)
    play(s, g.GIVE_UP + M)
    assert s[g.ACTOR] == 2 and g.GIVE_COIN not in legal(s)  # broke, so it must be a card
    play(s, g.GIVE_UP + C, g.GIVE_COIN)
    assert coins(s) == [3, 2, 0, 2] and s[g.PHASE] == g.P_ADD and s[g.ACTOR] == 0
    play(s, g.GIVE_UP + T)
    assert legal(s) == {g.TAKE + M, g.TAKE + C, g.TAKE + T}
    play(s, g.TAKE + M)
    assert hand(s, 0) == [M, K] and hand(s, 3) == [A, T]
    given = hand(s, 1) + hand(s, 2)
    given.remove(A), given.remove(C)
    left = [r for r in range(5) for _ in range(s[g.DECK + r])]
    assert sorted(given + left) == sorted([C, T, K])


def test_sharing_ends_at_once_if_everyone_pays():
    s = play(game([[K, T], [M, A], [C, C]], court=g.SOCIALIST), g.SHARE, g.PASS, g.PASS, g.GIVE_COIN, g.GIVE_COIN)
    assert coins(s) == [4, 1, 1] and s[g.TURN] == 1 and hand(s, 0) == [K, T]


def test_a_last_card_is_given_without_asking():
    s = game([[K, C], [M], [T, A]], coins=[2, 0, 2], court=g.SOCIALIST)
    play(s, g.SHARE, g.PASS, g.PASS)
    assert s[g.ACTOR] == 2 and s[g.GAVE + 1] == M


# --- Everything together -----------------------------------------------------------------
@pytest.mark.parametrize("seed", range(3))
def test_random_games_keep_every_card_and_every_secret(seed):
    env = VecExpansion(1000, 2, 6, seed)
    crowd = np.array([scripted.PRESETS[i % 4] for i in range(1000)])
    rng, actions, seen, finished = np.random.default_rng(seed), np.zeros(1000, np.int64), np.zeros(OBS_SIZE, bool), 0
    for turn in range(400):
        obs, _, mask = env.view()
        s = env.states
        assert mask.any(1).all()
        hands = s[:, g.HAND : g.DEAD].reshape(-1, 6, 5)
        dead = s[:, g.DEAD : g.DECK].reshape(-1, 6, 5)
        assert (hands.sum(1) + dead.sum(1) + s[:, g.DECK : g.DECK + 5] == 3).all()
        assert hands.min() >= 0 and s[:, g.COINS : g.SIDE].min() >= 0 and s[:, g.RESERVE].min() >= 0
        # Whatever somebody is sure about must be true.
        sure = s[:, g.KNOWS :].reshape(-1, 6, 6, 5) == g.SURE
        assert (np.broadcast_to(hands[:, None], sure.shape)[sure] > 0).all()
        seen |= (obs != 0).any(0)
        if turn % 10 == 0:
            for e in range(0, 1000, 7):
                _check_nothing_leaks(s[e], rng)
        scripted.act_batch(np.ones(1000, bool), crowd, s, mask, actions)
        finished += env.step(actions)[1].sum()
    assert finished > 1000 and seen.mean() > 0.95


def _check_nothing_leaks(s, rng):
    """Change everything a viewer should not know. Their view must stay the same."""
    n, viewer = s[g.N], int(rng.integers(s[g.N]))
    before, after, other = np.zeros(OBS_SIZE, np.float32), np.zeros(OBS_SIZE, np.float32), s.copy()
    observe(s, viewer, before)
    hidden = [r for p in range(n) if p != viewer for r in range(5) for _ in range(s[g.HAND + p * 5 + r])]
    hidden += [r for r in range(5) for _ in range(s[g.DECK + r])]
    rng.shuffle(hidden)
    for p in range(n):
        if p != viewer:
            count = s[g.HAND + p * 5 : g.HAND + p * 5 + 5].sum()
            other[g.HAND + p * 5 : g.HAND + p * 5 + 5] = np.bincount([hidden.pop() for _ in range(count)], minlength=5)
            other[g.RETURNED + p * 5 : g.RETURNED + p * 5 + 5] = rng.integers(0, 3, 5)
            for q in range(6):
                if q != viewer:
                    other[g.KNOWS + (p * 6 + q) * 5 : g.KNOWS + (p * 6 + q + 1) * 5] = rng.integers(0, 3, 5)
                else:  # I know when somebody saw my card, but not what they merely suspect
                    mine = other[g.KNOWS + (p * 6 + q) * 5 : g.KNOWS + (p * 6 + q + 1) * 5]
                    mine[mine < g.SURE] = rng.integers(0, 2)
    other[g.DECK : g.DECK + 5] = np.bincount(hidden, minlength=5) if hidden else 0
    if viewer != s[g.TURN]:
        for slot in (g.DRAWN, g.DEALT, *([] if viewer == s[g.TARGET] else [g.SHOWN])):
            other[slot] = rng.integers(0, 5)
        for p in range(n):
            if s[g.GAVE + p] != g.NONE:
                other[g.GAVE + p] = rng.integers(0, 5)
    observe(other, viewer, after)
    np.testing.assert_array_equal(before, after)
