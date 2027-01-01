"""Hand-written players for the expansion, with the same personalities as `coupbot/scripted.py`."""

import numpy as np

from ..scripted import CALCULATOR, HONEST, HUSTLER, NAMES, PRESETS, RANDOM, _random_legal, random_personalities  # noqa: F401
from . import engine as g
from .engine import CLAIMS, COINS, COPIES, COURT, DEAD, HAND, KNOWS, MAX_PLAYERS, MONEY, N_ROLES, NONE, SURE, njit


@njit(cache=True)
def _unseen(s, p, role):
    """Copies of `role` that player p cannot account for."""
    left = COPIES - s[HAND + p * N_ROLES + role]
    for q in range(s[g.N]):
        left -= s[DEAD + q * N_ROLES + role]
    return left


@njit(cache=True)
def _chance_has(s, p, q, role):
    """How likely q is to hold `role`, from card counts and what p has seen."""
    if s[KNOWS + (p * MAX_PLAYERS + q) * N_ROLES + role] == SURE:
        return 1.0
    total = 0
    for r in range(N_ROLES):
        total += _unseen(s, p, r)
    k, miss = _unseen(s, p, role), 1.0
    for i in range(min(2, g.cards_held(s, q))):
        miss *= (total - k - i) / (total - i)
    return 1.0 - miss


@njit(cache=True)
def _pick(s, p, mode):
    """Relative seat of a player: 0 strongest I may attack, 1 richest such, 2 weakest of all."""
    best, seat = -999, 0
    for k in range(1, s[g.N]):
        q = (p + k) % s[g.N]
        held = g.cards_held(s, q)
        if held == 0 or (mode < 2 and not g.opposed(s, p, q)) or (mode == 1 and s[COINS + q] == 0):
            continue
        score = held * 10 + s[COINS + q]
        if mode == 2:
            score = -score
        if score > best:
            best, seat = score, k
    return seat


@njit(cache=True)
def _value(s, role):
    """How much a card is worth keeping."""
    if role == MONEY:
        return (5, 4, 4)[s[g.MONEY_CARD]]
    return (0, 3, 4, 1, 2)[role]


@njit(cache=True)
def _worst(s, mask, hand):
    worst, choice = 99, 0
    for r in range(N_ROLES):
        if mask[g.GIVE_UP + r]:
            value = _value(s, r) - (3 if s[hand + r] > 1 else 0)
            if value < worst:
                worst, choice = value, r
    return g.GIVE_UP + choice


@njit(cache=True)
def act(personality, s, mask):
    """Choose an action for the player to move."""
    bluff, doubt, hunch = personality
    if bluff < 0:
        return _random_legal(mask)
    p, phase, kind = s[g.ACTOR], s[g.PHASE], s[g.KIND]
    hand = HAND + p * N_ROLES
    luck = np.random.random()

    if phase == g.P_CHALLENGE or phase == g.P_CHALLENGE_BLOCK:
        if phase == g.P_CHALLENGE:
            q, role = s[g.TURN], g.KIND_ROLE[kind]
        else:
            q, role = s[g.BLOCKER], s[g.BLOCK_ROLE]
        if kind == g.EMBEZZLE and phase == g.P_CHALLENGE:
            belief = 1.0 - _chance_has(s, p, q, MONEY)
            if belief == 0.0:
                return g.CHALLENGE
        else:
            if _unseen(s, p, role) == 0:
                return g.CHALLENGE
            belief = _chance_has(s, p, q, role) + 0.12 * min(s[CLAIMS + q * N_ROLES + role] - 1, 3)
        involved = p == s[g.TARGET] or p == s[g.TURN]
        if belief < (1.5 * doubt if involved else doubt) or luck < hunch:
            return g.CHALLENGE
        return g.PASS

    if phase == g.P_BLOCK:
        role, rate = MONEY, 0.15
        if kind == g.K_ASSASSINATE:
            role, rate = g.CONTESSA, 1.0 if g.cards_held(s, p) == 1 else 0.6
        elif kind == g.K_DISORDER:
            role, rate = COURT, 0.2
        elif kind == g.K_STEAL:
            role, rate = g.CAPTAIN if s[hand + g.CAPTAIN] > 0 or s[hand + COURT] == 0 else COURT, 0.3
        if s[hand + role] > 0 or luck < rate * bluff:
            return g.BLOCK + role
        return g.PASS

    if phase == g.P_VERDICT:
        return g.REPLACE if _value(s, s[g.SHOWN]) >= 3 else g.PASS
    if phase == g.P_DONATE and mask[g.GIVE_COIN] and luck < 0.7:
        return g.GIVE_COIN
    if phase == g.P_TAKE:
        best, choice = -1, 0
        for r in range(N_ROLES):
            if mask[g.TAKE + r] and _value(s, r) > best:
                best, choice = _value(s, r), r
        return g.TAKE + choice
    if phase != g.P_TURN:
        return _worst(s, mask, hand)

    # My turn.
    coins, reserve = s[COINS + p], s[g.RESERVE]
    rival, rich, poor = _pick(s, p, 0), _pick(s, p, 1), _pick(s, p, 2)
    if coins >= 7:
        return g.COUP + rival - 1
    if coins >= 3 and (s[hand + g.ASSASSIN] > 0 or luck < 0.2 * bluff):
        return g.ASSASSINATE + rival - 1
    has_money, has_court = s[hand + MONEY] > 0, s[hand + COURT] > 0
    if reserve >= 3 and (not has_money or np.random.random() < 0.3 * bluff):
        return g.EMBEZZLE
    pretend = np.random.random() < bluff
    roll = np.random.random()
    if has_money or (pretend and roll < 0.6 and _unseen(s, p, MONEY) > 0):
        if s[g.MONEY_CARD] == g.DUKE:
            return g.TAX
        if s[g.MONEY_CARD] == g.BUREAUCRAT:
            return g.COOPERATE + poor - 1
        if coins >= 3:
            return g.GAMBLE
    if rich > 0 and (s[hand + g.CAPTAIN] > 0 or (pretend and roll < 0.75)):
        return g.STEAL + rich - 1
    if has_court or (pretend and roll < 0.85):
        if s[g.COURT_CARD] == g.SOCIALIST:
            return g.SHARE
        if s[g.COURT_CARD] == g.JESTER:
            return g.DISORDER + rival - 1
        if s[g.COURT_CARD] == g.INQUISITOR and np.random.random() < 0.5:
            return g.EXAMINE + rival - 1
        return g.EXCHANGE
    if coins >= 3 and np.random.random() < 0.15:
        return g.CONVERT
    return g.FOREIGN_AID if np.random.random() < 0.6 else g.INCOME


@njit(cache=True)
def act_batch(use, personalities, states, mask, out):
    """For each game e with use[e], write that personality's action to out[e]."""
    for e in range(len(states)):
        if use[e]:
            out[e] = act(personalities[e], states[e], mask[e])
