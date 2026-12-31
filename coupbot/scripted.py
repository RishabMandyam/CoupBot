"""Hand-written players with adjustable personalities.

They have two jobs. Four fixed presets are yardsticks for the trained bot: its win
rate against itself is always even, so it says nothing about strength. And players
with random personalities join its training games, because friends do not play like
a copy of the bot. Every one of them uses only what a player at the table knows.
"""

import numpy as np

from . import engine as g
from .engine import CLAIMS, COINS, COPIES, DEAD, HAND, N_ROLES, NONE, njit

# A personality is three numbers:
#   bluff  how freely they claim roles they lack (0 never, 1 often; -1 = random moves)
#   doubt  they challenge a claim they think is less likely than this
#   hunch  how often they challenge for no reason at all
RANDOM, HONEST, HUSTLER, CALCULATOR = range(4)
NAMES = ("random", "honest", "hustler", "calculator")
PRESETS = np.array([[-1.0, 0.0, 0.0], [0.0, 0.0, 0.0], [1.0, 0.0, 0.15], [1.0, 0.25, 0.0]])


def random_personalities(count, rng):
    """A crowd ranging from saints to compulsive liars, trusting to paranoid."""
    bluff = rng.random(count) * (rng.random(count) > 0.3)  # three in ten never bluff
    doubt = rng.random(count) * 0.5
    hunch = rng.random(count) * 0.3 * (rng.random(count) > 0.5)
    return np.stack([bluff, doubt, hunch], axis=1)


@njit(cache=True)
def _unseen(s, p, role):
    """Copies of `role` that player p cannot account for."""
    left = COPIES - s[HAND + p * N_ROLES + role]
    for q in range(s[g.N]):
        left -= s[DEAD + q * N_ROLES + role]
    return left


@njit(cache=True)
def _chance_has(s, p, q, role):
    """How likely q is to hold `role`, judging by card counts alone."""
    total = 0
    for r in range(N_ROLES):
        total += _unseen(s, p, r)
    k, miss = _unseen(s, p, role), 1.0
    for i in range(min(2, g.cards_held(s, q))):
        miss *= (total - k - i) / (total - i)
    return 1.0 - miss


@njit(cache=True)
def _random_legal(mask):
    k = np.random.randint(0, mask.sum())
    for a in range(len(mask)):
        k -= mask[a]
        if k < 0:
            return a
    return 0


@njit(cache=True)
def _leader(s, p, need_coins):
    """Relative seat (1..) of the most threatening rival, or 0 if there is none."""
    best, seat = -1, 0
    for k in range(1, s[g.N]):
        q = (p + k) % s[g.N]
        held = g.cards_held(s, q)
        if held == 0 or (need_coins and s[COINS + q] == 0):
            continue
        score = held * 10 + s[COINS + q]
        if score > best:
            best, seat = score, k
    return seat


@njit(cache=True)
def _keep_value(role):
    return (5, 3, 4, 1, 2)[role]


@njit(cache=True)
def act(personality, s, mask):
    """Choose an action for the player to move."""
    bluff, doubt, hunch = personality
    if bluff < 0:
        return _random_legal(mask)
    p, phase = s[g.ACTOR], s[g.PHASE]
    hand = HAND + p * N_ROLES

    if phase == g.P_LOSE or phase == g.P_EXCHANGE:
        worst, choice = 99, 0
        for r in range(N_ROLES):
            if s[hand + r] > 0:
                value = _keep_value(r) - (3 if s[hand + r] > 1 else 0)
                if value < worst:
                    worst, choice = value, r
        return g.GIVE_UP + choice

    if phase == g.P_CHALLENGE or phase == g.P_CHALLENGE_BLOCK:
        if phase == g.P_CHALLENGE:
            q, role = s[g.TURN], g.KIND_ROLE[s[g.KIND]]
        else:
            q, role = s[g.BLOCKER], s[g.BLOCK_ROLE]
        if _unseen(s, p, role) == 0:
            return g.CHALLENGE  # every copy is accounted for: a certain bluff
        # Rare cards are hard to believe; repeating a claim makes it more credible.
        belief = _chance_has(s, p, q, role) + 0.12 * min(s[CLAIMS + q * N_ROLES + role] - 1, 3)
        involved = p == s[g.TARGET] or p == s[g.TURN]
        if belief < (1.5 * doubt if involved else doubt) or np.random.random() < hunch:
            return g.CHALLENGE
        return g.PASS

    if phase == g.P_BLOCK:
        kind = s[g.KIND]
        if kind == g.K_FOREIGN_AID:
            has, bluff_rate = s[hand + g.DUKE] > 0, 0.15
            block = g.BLOCK_DUKE
        elif kind == g.K_ASSASSINATE:
            has, bluff_rate = s[hand + g.CONTESSA] > 0, 0.6
            if g.cards_held(s, p) == 1:
                bluff_rate = 1.0  # out of the game otherwise
            block = g.BLOCK_CONTESSA
        else:
            has, bluff_rate = s[hand + g.CAPTAIN] > 0 or s[hand + g.AMBASSADOR] > 0, 0.3
            use_captain = s[hand + g.CAPTAIN] > 0 or s[hand + g.AMBASSADOR] == 0
            block = g.BLOCK_CAPTAIN if use_captain else g.BLOCK_AMBASSADOR
        if has or np.random.random() < bluff_rate * bluff:
            return block
        return g.PASS

    # My turn.
    coins = s[COINS + p]
    rival, rich_rival = _leader(s, p, False), _leader(s, p, True)
    if coins >= 7:
        return g.COUP + rival - 1
    if coins >= 3 and (s[hand + g.ASSASSIN] > 0 or np.random.random() < 0.2 * bluff):
        return g.ASSASSINATE + rival - 1
    if s[hand + g.DUKE] > 0:
        return g.TAX
    if s[hand + g.CAPTAIN] > 0 and rich_rival > 0:
        return g.STEAL + rich_rival - 1
    if np.random.random() < bluff:
        roll = np.random.random()
        if roll < 0.6 and _unseen(s, p, g.DUKE) > 0:
            return g.TAX
        if roll < 0.75 and rich_rival > 0:
            return g.STEAL + rich_rival - 1
    if s[hand + g.AMBASSADOR] > 0:
        return g.EXCHANGE
    return g.FOREIGN_AID if np.random.random() < 0.6 else g.INCOME


@njit(cache=True)
def act_batch(use, personalities, states, mask, out):
    """For each game e with use[e], write that personality's action to out[e]."""
    for e in range(len(states)):
        if use[e]:
            out[e] = act(personalities[e], states[e], mask[e])
