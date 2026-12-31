import numpy as np
import pytest

from coupbot import engine as g
from coupbot import scripted


def make_game(hands, coins=None, first=0):
    """A game with chosen hands; the deck holds whatever is left."""
    n = len(hands)
    s = np.zeros(g.STATE_SIZE, dtype=np.int16)
    g.new_game(s, n, first)
    s[g.HAND : g.HAND + g.MAX_PLAYERS * g.N_ROLES] = 0
    s[g.DECK : g.DECK + g.N_ROLES] = g.COPIES
    for p, hand in enumerate(hands):
        s[g.COINS + p] = coins[p] if coins else 2
        for role in hand:
            s[g.HAND + p * g.N_ROLES + role] += 1
            s[g.DECK + role] -= 1
    return s


def play(s, *actions):
    for a in actions:
        assert a in legal(s), f"action {a} is not legal in phase {s[g.PHASE]}"
        g.step(s, a)
    return s


def legal(s):
    mask = np.zeros(g.N_ACTIONS, dtype=np.bool_)
    g.legal_mask(s, mask)
    return set(np.flatnonzero(mask))


coins = lambda s, p: s[g.COINS + p]
hand = lambda s, p: list(s[g.HAND + p * g.N_ROLES : g.HAND + (p + 1) * g.N_ROLES])
DD = (g.DUKE, g.DUKE)
CC = (g.CONTESSA, g.CONTESSA)


def test_two_player_starter_gets_one_coin():
    s = np.zeros(g.STATE_SIZE, dtype=np.int16)
    g.new_game(s, 2, 1)
    assert (coins(s, 0), coins(s, 1)) == (2, 1)
    g.new_game(s, 4, 1)
    assert [coins(s, p) for p in range(4)] == [2, 2, 2, 2]


def test_income_and_unchallenged_tax():
    s = play(make_game([DD, CC, CC[:1] + DD[:1]]), g.INCOME)
    assert coins(s, 0) == 3 and s[g.TURN] == 1
    s = play(s, g.TAX, g.PASS, g.PASS)
    assert coins(s, 1) == 5 and s[g.TURN] == 2


def test_caught_bluff_loses_card_and_refunds_the_assassin():
    s = play(make_game([CC, DD, DD[:1] + CC[:1]], [3, 2, 2]), g.ASSASSINATE)
    assert coins(s, 0) == 0
    play(s, g.CHALLENGE)
    assert coins(s, 0) == 3  # refunded
    play(s, g.GIVE_UP + g.CONTESSA)
    assert g.cards_held(s, 0) == 1 and g.cards_held(s, 1) == 2 and s[g.TURN] == 1


def test_wrong_challenge_costs_the_challenger_and_action_proceeds():
    s = play(make_game([DD, CC, (g.CAPTAIN, g.ASSASSIN)]), g.TAX, g.PASS, g.CHALLENGE, g.GIVE_UP + g.CAPTAIN)
    assert g.cards_held(s, 2) == 1 and coins(s, 0) == 5
    assert g.cards_held(s, 0) == 2  # the shown Duke was replaced
    assert sum(s[g.DECK : g.DECK + 5]) == 15 - 6


def test_assassin_fee_stays_spent_when_blocked():
    s = play(make_game([(g.ASSASSIN, g.DUKE), CC], [3, 2]), g.ASSASSINATE, g.PASS, g.BLOCK_CONTESSA, g.PASS)
    assert coins(s, 0) == 0 and g.cards_held(s, 1) == 2 and s[g.TURN] == 1


def test_bluffed_contessa_costs_both_cards():
    s = play(make_game([(g.ASSASSIN, g.DUKE), DD], [3, 2]), g.ASSASSINATE, g.PASS, g.BLOCK_CONTESSA, g.CHALLENGE)
    play(s, g.GIVE_UP + g.DUKE)  # for the bluff; the assassination then takes the other
    assert s[g.PHASE] == g.P_OVER and s[g.WINNER] == 0


def test_challenging_a_real_assassin_can_also_cost_both_cards():
    s = make_game([(g.ASSASSIN, g.DUKE), DD], [3, 2])
    play(s, g.ASSASSINATE, g.CHALLENGE, g.GIVE_UP + g.DUKE)
    assert s[g.PHASE] == g.P_BLOCK and s[g.ACTOR] == 1  # one last chance to claim Contessa
    play(s, g.PASS)
    assert s[g.WINNER] == 0


def test_steal_takes_what_is_there_and_two_roles_block_it():
    s = play(make_game([(g.CAPTAIN, g.DUKE), DD], [2, 1]), g.STEAL, g.PASS)
    assert {g.BLOCK_CAPTAIN, g.BLOCK_AMBASSADOR, g.PASS} == legal(s)
    play(s, g.PASS)
    assert (coins(s, 0), coins(s, 1)) == (3, 0)


def test_anyone_may_block_foreign_aid_and_anyone_may_challenge_the_block():
    s = play(make_game([CC, CC[:1] + DD[:1], (g.CAPTAIN, g.CAPTAIN)]), g.FOREIGN_AID, g.PASS, g.BLOCK_DUKE)
    assert s[g.ACTOR] == 0
    play(s, g.PASS, g.CHALLENGE)  # player 1, not the one collecting, calls the bluff
    play(s, g.GIVE_UP + g.CAPTAIN)
    assert coins(s, 0) == 4 and g.cards_held(s, 2) == 1


def test_ten_coins_forces_a_coup():
    s = make_game([DD, CC, CC[:1]], [10, 2, 2])
    assert legal(s) == {g.COUP, g.COUP + 1}


def test_exchange_keeps_hand_size_and_the_deck_full():
    s = play(make_game([(g.AMBASSADOR, g.DUKE), CC]), g.EXCHANGE, g.PASS)
    assert g.cards_held(s, 0) == 4
    for _ in range(2):
        play(s, max(legal(s)))
    assert g.cards_held(s, 0) == 2 and sum(s[g.DECK : g.DECK + 5]) == 11


def test_losing_one_of_a_pair_still_asks():
    """Skipping the question would tell the table that both cards match."""
    s = play(make_game([DD, CC, DD[:1] + CC[:1]], [7, 2, 2]), g.COUP)
    assert s[g.PHASE] == g.P_LOSE and legal(s) == {g.GIVE_UP + g.CONTESSA}


@pytest.mark.parametrize("n", range(2, 7))
def test_random_games_never_break_the_rules(n):
    g.seed(n)
    s = np.zeros(g.STATE_SIZE, dtype=np.int16)
    mask = np.zeros(g.N_ACTIONS, dtype=np.bool_)
    for game in range(1500):
        g.new_game(s, n, game % n)
        for _ in range(20_000):
            if s[g.PHASE] == g.P_OVER:
                break
            g.legal_mask(s, mask)
            assert mask.any()
            p = s[g.ACTOR]
            assert g.cards_held(s, p) > 0, "an exiled player was asked to act"
            g.step(s, scripted.act(scripted.PRESETS[game % 4], s, mask))
            assert s[g.COINS : g.COINS + n].min() >= 0
            for r in range(g.N_ROLES):  # no card is ever created or destroyed
                total = s[g.DECK + r]
                for q in range(n):
                    total += s[g.HAND + q * g.N_ROLES + r] + s[g.DEAD + q * g.N_ROLES + r]
                assert total == g.COPIES
        assert s[g.PHASE] == g.P_OVER and g.cards_held(s, s[g.WINNER]) > 0
