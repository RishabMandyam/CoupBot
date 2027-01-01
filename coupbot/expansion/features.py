"""What a player can see in the expansion, as numbers. See `coupbot/features.py`."""

from ..engine import COPIES, MAX_PLAYERS, NONE, njit
from .engine import (
    ACCUSED, ACTOR, BLOCKER, BLOCK_ROLE, CAUGHT, CLAIMS, COINS, COURT_CARD, DEAD, DEALT, DECLINED, DENIED,
    DRAWN, GAVE, HAND, KIND, KNOWS, MONEY_CARD, N, N_KINDS, N_PHASES, N_ROLES, P_ADD, P_TAKE, PHASE, PROVEN,
    RESERVE, RETURNED, SHOWN, SIDE, SURE, SWAPS, TARGET, TO_RETURN, TURN, TURNS, cards_held, opposed, united,
)

SEAT_FEATURES = 45
GLOBAL_FEATURES = N_PHASES + N_KINDS + 7 + N_ROLES * 11 + (MAX_PLAYERS - 1) + 5
OBS_SIZE = GLOBAL_FEATURES + MAX_PLAYERS * SEAT_FEATURES
HIDDEN_SIZE = (MAX_PLAYERS - 1) * N_ROLES


@njit(cache=True)
def observe(s, viewer, out):
    """Write `viewer`'s view of state `s` into the float vector `out`."""
    out[:] = 0.0
    n = s[N]
    i = 0
    # The situation, and which cards are in play.
    out[i + s[PHASE]] = 1.0
    i += N_PHASES
    if s[KIND] != NONE:
        out[i + s[KIND]] = 1.0
    i += N_KINDS
    out[i + s[MONEY_CARD]] = 1.0
    out[i + 3 + s[COURT_CARD]] = 1.0
    i += 7
    if s[BLOCK_ROLE] != NONE:
        out[i + s[BLOCK_ROLE]] = 1.0
    i += N_ROLES

    # My own cards, then card counting, then what I know went into the deck.
    for r in range(N_ROLES):
        have = s[HAND + viewer * N_ROLES + r]
        for c in range(COPIES):
            if have > c:
                out[i + c] = 1.0
        i += COPIES
    for r in range(N_ROLES):
        unseen = COPIES - s[HAND + viewer * N_ROLES + r]
        for p in range(n):
            unseen -= s[DEAD + p * N_ROLES + r]
        out[i + r] = unseen / COPIES
        out[i + N_ROLES + r] = s[RETURNED + viewer * N_ROLES + r] / 2
    i += 2 * N_ROLES

    # Cards on view right now, each only for the people who really see them.
    mine = viewer == s[TURN]
    if s[SHOWN] != NONE and (mine or viewer == s[TARGET]):
        out[i + s[SHOWN]] = 1.0
    i += N_ROLES
    if s[DRAWN] != NONE and mine:
        out[i + s[DRAWN]] = 1.0
    i += N_ROLES
    if s[DEALT] != NONE and mine:
        out[i + s[DEALT]] = 1.0
    i += N_ROLES
    if mine and (s[PHASE] == P_ADD or s[PHASE] == P_TAKE):
        for p in range(n):
            if s[GAVE + p] != NONE:
                out[i + s[GAVE + p]] += 1 / COPIES
    i += N_ROLES
    # Which of my cards has somebody seen? I was there when they did.
    for p in range(n):
        if p != viewer:
            for r in range(N_ROLES):
                if s[KNOWS + (p * MAX_PLAYERS + viewer) * N_ROLES + r] == SURE:
                    out[i + r] = 1.0
    i += N_ROLES

    out[i + n - 2] = 1.0
    i += MAX_PLAYERS - 1
    out[i] = min(s[TURNS], 60) / 60
    out[i + 1] = s[TO_RETURN] / 2 if viewer == s[ACTOR] else 0.0
    out[i + 2] = min(s[RESERVE], 10) / 10
    out[i + 3] = 1.0 if s[RESERVE] > 0 else 0.0
    out[i + 4] = 1.0 if united(s) else 0.0
    i += 5

    # Everyone at the table, starting with me and going clockwise.
    for k in range(n):
        p = (viewer + k) % n
        j = i + k * SEAT_FEATURES
        held = cards_held(s, p)
        if p == s[ACTOR]:
            held -= s[TO_RETURN]
        for r in range(N_ROLES):
            out[j + r] = s[DEAD + p * N_ROLES + r] / 2
            out[j + 5 + r] = min(s[CLAIMS + p * N_ROLES + r], 3) / 3
        j += 10
        out[j] = 1.0 if held >= 1 else 0.0
        out[j + 1] = 1.0 if held >= 2 else 0.0
        coins = s[COINS + p]
        out[j + 2] = coins / 10
        for c in range(9):
            out[j + 3 + c] = 1.0 if coins > c else 0.0
        out[j + 12] = 1.0 if coins >= 10 else 0.0
        j += 13
        for c in range(4):
            out[j + c] = s[DECLINED + p * 4 + c]
        out[j + 4] = min(s[SWAPS + p], 3) / 3
        out[j + 5] = 1.0 if s[TURN] == p else 0.0
        out[j + 6] = 1.0 if s[TARGET] == p else 0.0
        out[j + 7] = 1.0 if s[BLOCKER] == p else 0.0
        out[j + 8] = 1.0 if s[ACTOR] == p else 0.0
        out[j + 9] = 1.0
        out[j + 10] = min(s[PROVEN + p], 3) / 3
        out[j + 11] = min(s[CAUGHT + p], 3) / 3
        out[j + 12] = min(s[ACCUSED + p], 3) / 3
        out[j + 13] = min(s[DENIED + p], 3) / 3
        out[j + 14] = 1.0 if s[SIDE + p] == s[SIDE + viewer] else 0.0
        out[j + 15] = 1.0 if opposed(s, viewer, p) else 0.0
        out[j + 16] = 1.0 if s[GAVE + p] != NONE else 0.0
        j += 17
        if k > 0:
            for r in range(N_ROLES):
                out[j + r] = s[KNOWS + (viewer * MAX_PLAYERS + p) * N_ROLES + r] / SURE


@njit(cache=True)
def observe_hidden(s, viewer, out):
    """Write the opponents' hidden cards. Never give this to an acting policy."""
    out[:] = 0.0
    n = s[N]
    for k in range(1, n):
        p = (viewer + k) % n
        for r in range(N_ROLES):
            out[(k - 1) * N_ROLES + r] = s[HAND + p * N_ROLES + r] / 2
