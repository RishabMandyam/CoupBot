"""What a player can see, written as numbers a neural network can read.

`observe` is the most important function for honesty: it receives the full game
state, hidden cards included, and must only write down what `viewer` is entitled
to know. `tests/test_features.py` checks that by shuffling everything hidden and
confirming the observation does not move.

`observe_hidden` adds the opponents' cards. Only the critic sees those, and only
during training (see docs/how-it-learns.md).
"""

from .engine import (
    ACCUSED, ACTOR, BLOCKER, BLOCK_ROLE, CAUGHT, CLAIMS, COINS, COPIES, DEAD, DECLINED, HAND, KIND,
    MAX_PLAYERS, N, N_KINDS, N_PHASES, N_ROLES, NONE, PHASE, PROVEN, RETURNED, SWAPS, TARGET,
    TO_RETURN, TURN, TURNS, cards_held, njit,
)

SEAT_FEATURES = 35
GLOBAL_FEATURES = N_PHASES + N_KINDS + N_ROLES * 6 + (MAX_PLAYERS - 1) + 2
OBS_SIZE = GLOBAL_FEATURES + MAX_PLAYERS * SEAT_FEATURES
HIDDEN_SIZE = (MAX_PLAYERS - 1) * N_ROLES


@njit(cache=True)
def observe(s, viewer, out):
    """Write `viewer`'s view of state `s` into the float vector `out`."""
    out[:] = 0.0
    n = s[N]
    i = 0

    # The situation: what is being decided, and about what.
    out[i + s[PHASE]] = 1.0
    i += N_PHASES
    if s[KIND] != NONE:
        out[i + s[KIND]] = 1.0
    i += N_KINDS
    if s[BLOCK_ROLE] != NONE:
        out[i + s[BLOCK_ROLE]] = 1.0
    i += N_ROLES

    # My own cards, as "at least 1", "at least 2", "at least 3" of each role.
    for r in range(N_ROLES):
        have = s[HAND + viewer * N_ROLES + r]
        for c in range(COPIES):
            if have > c:
                out[i + c] = 1.0
        i += COPIES
    # Card counting: how many of each role are not accounted for, and which
    # cards I personally put back into the deck.
    for r in range(N_ROLES):
        unseen = COPIES - s[HAND + viewer * N_ROLES + r]
        for p in range(n):
            unseen -= s[DEAD + p * N_ROLES + r]
        out[i + r] = unseen / COPIES
        out[i + N_ROLES + r] = s[RETURNED + viewer * N_ROLES + r] / 2
    i += 2 * N_ROLES

    out[i + n - 2] = 1.0
    i += MAX_PLAYERS - 1
    out[i] = min(s[TURNS], 60) / 60
    out[i + 1] = s[TO_RETURN] / 2 if viewer == s[ACTOR] else 0.0
    i += 2

    # Everyone at the table, starting with me and going clockwise.
    for k in range(n):
        p = (viewer + k) % n
        j = i + k * SEAT_FEATURES
        held = cards_held(s, p)
        if p == s[ACTOR]:
            held -= s[TO_RETURN]  # extra cards drawn for an exchange
        for r in range(N_ROLES):
            out[j + r] = s[DEAD + p * N_ROLES + r] / 2
            out[j + 5 + r] = min(s[CLAIMS + p * N_ROLES + r], 3) / 3
        j += 10
        out[j] = 1.0 if held >= 1 else 0.0
        out[j + 1] = 1.0 if held >= 2 else 0.0
        coins = s[COINS + p]
        out[j + 2] = coins / 10
        for c in range(9):  # thresholds matter: 3 to assassinate, 7 to coup, 10 forced
            out[j + 3 + c] = 1.0 if coins > c else 0.0
        out[j + 12] = 1.0 if coins >= 10 else 0.0
        j += 13
        for c in range(3):
            out[j + c] = s[DECLINED + p * 3 + c]
        out[j + 3] = min(s[SWAPS + p], 3) / 3
        out[j + 4] = 1.0 if s[TURN] == p else 0.0
        out[j + 5] = 1.0 if s[TARGET] == p else 0.0
        out[j + 6] = 1.0 if s[BLOCKER] == p else 0.0
        out[j + 7] = 1.0 if s[ACTOR] == p else 0.0
        out[j + 8] = 1.0
        out[j + 9] = min(s[PROVEN + p], 3) / 3
        out[j + 10] = min(s[CAUGHT + p], 3) / 3
        out[j + 11] = min(s[ACCUSED + p], 3) / 3


@njit(cache=True)
def observe_hidden(s, viewer, out):
    """Write the opponents' hidden cards. Never give this to an acting policy."""
    out[:] = 0.0
    n = s[N]
    for k in range(1, n):
        p = (viewer + k) % n
        for r in range(N_ROLES):
            out[(k - 1) * N_ROLES + r] = s[HAND + p * N_ROLES + r] / 2
