"""The rules of Coup as a fast state machine.

One game is one flat vector of small integers. That looks austere, but it buys
two things: thousands of games fit in a single 2-D array, and Numba can compile
the rules to machine code. Training needs hundreds of millions of decisions, so
speed here is what makes learning on a laptop possible.

The game never runs by itself. At any moment exactly one player (`s[ACTOR]`) has
to choose one of 30 actions, `legal_mask` says which are allowed, and `step`
applies the choice. Real Coup lets everyone shout "challenge!" at once; here the
players are asked one at a time, clockwise from whoever made the claim.

If Numba is not installed the same code runs as ordinary Python: far too slow to
train with, but plenty for hosting a game.
"""

import hashlib
from pathlib import Path

import numpy as np

try:
    import numba
    from numba import njit

    # Numba saves compiled code between runs but only notices changes to the file a
    # function is written in, not to the files it calls. After an edit here, code
    # elsewhere would silently keep running the old rules. So the saved code goes in
    # a folder named after the contents of the whole package.
    _here = Path(__file__).parent
    _sources = b"".join(f.read_bytes() for f in sorted([*_here.glob("*.py"), *_here.glob("expansion/*.py")]))
    numba.config.CACHE_DIR = str(_here / "__pycache__" / f"numba-{hashlib.sha256(_sources).hexdigest()[:12]}")
except ImportError:  # pragma: no cover - exercised only on lightweight servers

    def njit(*args, **kwargs):
        if args and callable(args[0]):
            return args[0]
        return lambda f: f


# --- Roles -----------------------------------------------------------------
DUKE, ASSASSIN, CAPTAIN, AMBASSADOR, CONTESSA = range(5)
ROLE_NAMES = ("Duke", "Assassin", "Captain", "Ambassador", "Contessa")
N_ROLES = 5
COPIES = 3  # of each role, so 15 cards in total
MAX_PLAYERS = 6
NONE = -1

# --- Actions ---------------------------------------------------------------
# Targeted actions use *relative* seats: "steal from the player k places to my
# left". That way the network sees the table the same way from every chair.
INCOME, FOREIGN_AID, TAX, EXCHANGE = 0, 1, 2, 3
STEAL = 4  # 4..8:   steal from relative seat 1..5
ASSASSINATE = 9  # 9..13
COUP = 14  # 14..18
PASS, CHALLENGE = 19, 20
BLOCK_DUKE, BLOCK_CONTESSA, BLOCK_CAPTAIN, BLOCK_AMBASSADOR = 21, 22, 23, 24
GIVE_UP = 25  # 25..29: reveal (or return to the deck) a card of role 0..4
N_ACTIONS = 30

# --- Turn-action kinds, stored in s[KIND] -----------------------------------
K_INCOME, K_FOREIGN_AID, K_TAX, K_EXCHANGE, K_STEAL, K_ASSASSINATE, K_COUP = range(7)
N_KINDS = 7
KIND_VERBS = ("income", "foreign_aid", "tax", "exchange", "steal", "assassinate", "coup")

# --- Phases ----------------------------------------------------------------
P_TURN = 0  # choose a turn action
P_CHALLENGE = 1  # challenge the claimed action, or let it go
P_BLOCK = 2  # block the action, or let it go
P_CHALLENGE_BLOCK = 3  # challenge the claimed block, or let it go
P_LOSE = 4  # choose which card to lose
P_EXCHANGE = 5  # choose which cards to put back
P_OVER = 6
N_PHASES = 7
PHASE_NAMES = ("turn", "challenge", "block", "challenge_block", "lose", "exchange")

# --- What happens after a player finishes losing a card ---------------------
AFTER_NEXT_TURN = 0
AFTER_ACTION_PROCEEDS = 1  # the action survived a challenge
AFTER_BLOCK_FAILED = 2  # the block was a bluff, so the action goes through

# --- State layout ----------------------------------------------------------
N = 0  # number of players
PHASE = 1
ACTOR = 2  # who must decide right now
TURN = 3  # whose turn it is
KIND = 4  # the turn action being resolved
TARGET = 5  # its target seat, or NONE
BLOCKER = 6  # who is blocking, or NONE
BLOCK_ROLE = 7  # which role the blocker claims
AFTER = 8  # continuation once P_LOSE is done
TO_RETURN = 9  # cards still to put back during an exchange
TURNS = 10  # turns played so far
WINNER = 11

COINS = 12  # [player]
HAND = COINS + MAX_PLAYERS  # [player, role] hidden cards held
DEAD = HAND + MAX_PLAYERS * N_ROLES  # [player, role] cards lost, face up
DECK = DEAD + MAX_PLAYERS * N_ROLES  # [role] cards left in the court deck

# Public memory. The networks have no recurrence, so everything worth remembering
# about past play is summarised here by the engine.
CLAIMS = DECK + N_ROLES  # [player, role] claims since they last changed cards
DECLINED = CLAIMS + MAX_PLAYERS * N_ROLES  # [player, 3] chose not to block (see below)
SWAPS = DECLINED + MAX_PLAYERS * 3  # [player] exchanges completed
# Habits: these last all game, so the bot can tell a truthful friend from a liar.
PROVEN = SWAPS + MAX_PLAYERS  # [player] times challenged and shown to be honest
CAUGHT = PROVEN + MAX_PLAYERS  # [player] times caught bluffing
ACCUSED = CAUGHT + MAX_PLAYERS  # [player] challenges they have made
# Private memory: roles this player put into the deck, which only they know.
RETURNED = ACCUSED + MAX_PLAYERS  # [player, role]
STATE_SIZE = RETURNED + MAX_PLAYERS * N_ROLES

DECLINED_FOREIGN_AID, DECLINED_STEAL, DECLINED_ASSASSINATE = 0, 1, 2

KIND_ROLE = np.array([NONE, NONE, DUKE, AMBASSADOR, CAPTAIN, ASSASSIN, NONE], dtype=np.int64)
KIND_COST = np.array([0, 0, 0, 0, 0, 3, 7], dtype=np.int64)

# A game that drags on this long is cut off; the most cards, then coins, wins.
MAX_TURNS = 200


# --- Small helpers ---------------------------------------------------------
@njit(cache=True)
def cards_held(s, p):
    total = 0
    for r in range(N_ROLES):
        total += s[HAND + p * N_ROLES + r]
    return total


@njit(cache=True)
def players_alive(s):
    total = 0
    for p in range(s[N]):
        if cards_held(s, p) > 0:
            total += 1
    return total


@njit(cache=True)
def next_alive(s, p):
    n = s[N]
    q = (p + 1) % n
    while cards_held(s, q) == 0:
        q = (q + 1) % n
    return q


@njit(cache=True)
def _draw(s, p):
    """Move one uniformly random card from the deck to player p's hand."""
    total = 0
    for r in range(N_ROLES):
        total += s[DECK + r]
    k = np.random.randint(0, total)
    for r in range(N_ROLES):
        k -= s[DECK + r]
        if k < 0:
            s[DECK + r] -= 1
            s[HAND + p * N_ROLES + r] += 1
            return


@njit(cache=True)
def seed(value):
    """Seed the generator the compiled rules use (separate from NumPy's own)."""
    np.random.seed(value)


@njit(cache=True)
def new_game(s, n, first):
    """Deal a fresh n-player game into s, with seat `first` to act."""
    s[:] = 0
    s[N] = n
    s[TARGET] = s[BLOCKER] = s[BLOCK_ROLE] = s[WINNER] = NONE
    s[KIND] = NONE
    for r in range(N_ROLES):
        s[DECK + r] = COPIES
    for p in range(n):
        s[COINS + p] = 2
        _draw(s, p)
        _draw(s, p)
    if n == 2:
        s[COINS + first] = 1  # rulebook: offsets the advantage of going first
    s[TURN] = s[ACTOR] = first
    s[PHASE] = P_TURN


# --- Legal actions ---------------------------------------------------------
@njit(cache=True)
def legal_mask(s, out):
    """Write 1 into out[a] for every legal action a, and 0 elsewhere."""
    out[:] = 0
    phase, p, n = s[PHASE], s[ACTOR], s[N]
    if phase == P_TURN:
        coins = s[COINS + p]
        for k in range(1, n):
            q = (p + k) % n
            if cards_held(s, q) == 0:
                continue
            if coins >= 7:
                out[COUP + k - 1] = 1
            if coins < 10:
                if coins >= 3:
                    out[ASSASSINATE + k - 1] = 1
                if s[COINS + q] > 0:
                    out[STEAL + k - 1] = 1
        if coins < 10:  # with 10 or more coins you must launch a coup
            out[INCOME] = out[FOREIGN_AID] = out[TAX] = out[EXCHANGE] = 1
    elif phase == P_CHALLENGE or phase == P_CHALLENGE_BLOCK:
        out[PASS] = out[CHALLENGE] = 1
    elif phase == P_BLOCK:
        out[PASS] = 1
        kind = s[KIND]
        if kind == K_FOREIGN_AID:
            out[BLOCK_DUKE] = 1
        elif kind == K_ASSASSINATE:
            out[BLOCK_CONTESSA] = 1
        else:
            out[BLOCK_CAPTAIN] = out[BLOCK_AMBASSADOR] = 1
    elif phase == P_LOSE or phase == P_EXCHANGE:
        for r in range(N_ROLES):
            if s[HAND + p * N_ROLES + r] > 0:
                out[GIVE_UP + r] = 1


# --- Transitions -----------------------------------------------------------
@njit(cache=True)
def _next_turn(s):
    alive, last = 0, NONE
    for p in range(s[N]):
        if cards_held(s, p) > 0:
            alive += 1
            last = p
    if alive > 1 and s[TURNS] + 1 >= MAX_TURNS:
        best = -1
        for p in range(s[N]):
            score = cards_held(s, p) * 100 + s[COINS + p]
            if cards_held(s, p) > 0 and score > best:
                best, last = score, p
        alive = 1
    s[KIND] = s[TARGET] = s[BLOCKER] = s[BLOCK_ROLE] = NONE
    if alive == 1:
        s[PHASE] = P_OVER
        s[WINNER] = last
        s[ACTOR] = last
        return
    s[TURNS] += 1
    s[TURN] = next_alive(s, s[TURN])
    s[ACTOR] = s[TURN]
    s[PHASE] = P_TURN


@njit(cache=True)
def _forget_claims(s, p):
    """Player p's cards changed, so what they claimed before means little now."""
    for r in range(N_ROLES):
        s[CLAIMS + p * N_ROLES + r] = 0
    for i in range(3):
        s[DECLINED + p * 3 + i] = 0


@njit(cache=True)
def _claim(s, p, role):
    s[CLAIMS + p * N_ROLES + role] += 1


@njit(cache=True)
def _lose_card(s, p, after):
    """Player p must lose a card; continue with `after` once they have."""
    s[AFTER] = after
    s[ACTOR] = p
    s[PHASE] = P_LOSE


@njit(cache=True)
def _give_up(s, p, role):
    s[HAND + p * N_ROLES + role] -= 1
    s[DEAD + p * N_ROLES + role] += 1
    s[CLAIMS + p * N_ROLES + role] = 0
    if cards_held(s, p) == 0:
        s[COINS + p] = 0  # an exiled player's coins go back to the treasury
    after = s[AFTER]
    if players_alive(s) == 1:
        _next_turn(s)  # nobody is left to act against, so the game ends here
    elif after == AFTER_ACTION_PROCEEDS:
        _offer_block(s)
    elif after == AFTER_BLOCK_FAILED:
        _resolve(s)
    else:
        _next_turn(s)


@njit(cache=True)
def _offer_block(s):
    """The action stands. Let whoever may block it do so, otherwise resolve it."""
    kind, target = s[KIND], s[TARGET]
    if kind == K_FOREIGN_AID:
        s[PHASE] = P_BLOCK
        s[ACTOR] = next_alive(s, s[TURN])
    elif (kind == K_STEAL or kind == K_ASSASSINATE) and cards_held(s, target) > 0:
        s[PHASE] = P_BLOCK
        s[ACTOR] = target
    else:
        _resolve(s)


@njit(cache=True)
def _resolve(s):
    """Carry out the turn action."""
    kind, p, target = s[KIND], s[TURN], s[TARGET]
    if kind == K_INCOME:
        s[COINS + p] += 1
    elif kind == K_FOREIGN_AID:
        s[COINS + p] += 2
    elif kind == K_TAX:
        s[COINS + p] += 3
    elif kind == K_STEAL:
        amount = min(2, s[COINS + target])
        s[COINS + target] -= amount
        s[COINS + p] += amount
    elif kind == K_EXCHANGE:
        _draw(s, p)
        _draw(s, p)
        s[TO_RETURN] = 2
        s[PHASE] = P_EXCHANGE
        s[ACTOR] = p
        return
    elif cards_held(s, target) > 0:  # assassinate or coup
        _lose_card(s, target, AFTER_NEXT_TURN)
        return
    _next_turn(s)


@njit(cache=True)
def _showdown(s, claimant, role, challenger, if_true, if_bluff):
    """Settle a challenge: whoever was wrong loses a card."""
    held = HAND + claimant * N_ROLES + role
    s[ACCUSED + challenger] += 1
    if s[held] == 0:
        s[CAUGHT + claimant] += 1
        _lose_card(s, claimant, if_bluff)
        return
    # Honest: the card is shown, shuffled into the deck, and replaced.
    s[PROVEN + claimant] += 1
    s[held] -= 1
    s[DECK + role] += 1
    _draw(s, claimant)
    s[CLAIMS + claimant * N_ROLES + role] = 0
    for i in range(3):
        s[DECLINED + claimant * 3 + i] = 0
    _lose_card(s, challenger, if_true)


@njit(cache=True)
def _apply(s, a):
    phase, p, n = s[PHASE], s[ACTOR], s[N]

    if phase == P_TURN:
        target = NONE
        if a < STEAL:
            kind = a
        elif a < ASSASSINATE:
            kind, target = K_STEAL, (p + a - STEAL + 1) % n
        elif a < COUP:
            kind, target = K_ASSASSINATE, (p + a - ASSASSINATE + 1) % n
        else:
            kind, target = K_COUP, (p + a - COUP + 1) % n
        s[KIND], s[TARGET] = kind, target
        s[COINS + p] -= KIND_COST[kind]
        role = KIND_ROLE[kind]
        if role != NONE:
            _claim(s, p, role)
            s[PHASE] = P_CHALLENGE
            s[ACTOR] = next_alive(s, p)
        elif kind == K_FOREIGN_AID:
            _offer_block(s)
        else:
            _resolve(s)

    elif phase == P_CHALLENGE:
        turn = s[TURN]
        if a == CHALLENGE:
            kind = s[KIND]
            honest_role = KIND_ROLE[kind]
            if s[HAND + turn * N_ROLES + honest_role] == 0:
                # Caught bluffing: the action never happened, so refund its cost.
                s[COINS + turn] += KIND_COST[kind]
            _showdown(s, turn, honest_role, p, AFTER_ACTION_PROCEEDS, AFTER_NEXT_TURN)
        else:
            q = next_alive(s, p)
            if q == turn:
                _offer_block(s)
            else:
                s[ACTOR] = q

    elif phase == P_BLOCK:
        kind = s[KIND]
        if a == PASS:
            if kind == K_FOREIGN_AID:
                s[DECLINED + p * 3 + DECLINED_FOREIGN_AID] = 1
                q = next_alive(s, p)
                if q == s[TURN]:
                    _resolve(s)
                else:
                    s[ACTOR] = q
            else:
                i = DECLINED_STEAL if kind == K_STEAL else DECLINED_ASSASSINATE
                s[DECLINED + p * 3 + i] = 1
                _resolve(s)
        else:
            if a == BLOCK_DUKE:
                role = DUKE
            elif a == BLOCK_CONTESSA:
                role = CONTESSA
            elif a == BLOCK_CAPTAIN:
                role = CAPTAIN
            else:
                role = AMBASSADOR
            s[BLOCKER], s[BLOCK_ROLE] = p, role
            _claim(s, p, role)
            s[PHASE] = P_CHALLENGE_BLOCK
            s[ACTOR] = next_alive(s, p)

    elif phase == P_CHALLENGE_BLOCK:
        blocker = s[BLOCKER]
        if a == CHALLENGE:
            _showdown(s, blocker, s[BLOCK_ROLE], p, AFTER_NEXT_TURN, AFTER_BLOCK_FAILED)
        else:
            q = next_alive(s, p)
            if q == blocker:
                _next_turn(s)  # the block stands; an assassin's fee stays spent
            else:
                s[ACTOR] = q

    elif phase == P_LOSE:
        _give_up(s, p, a - GIVE_UP)

    elif phase == P_EXCHANGE:
        role = a - GIVE_UP
        if s[TO_RETURN] == 2:  # first card back: old private knowledge is stale
            for r in range(N_ROLES):
                s[RETURNED + p * N_ROLES + r] = 0
        s[HAND + p * N_ROLES + role] -= 1
        s[DECK + role] += 1
        s[RETURNED + p * N_ROLES + role] += 1
        s[TO_RETURN] -= 1
        if s[TO_RETURN] == 0:
            _forget_claims(s, p)
            s[SWAPS + p] += 1
            _next_turn(s)


@njit(cache=True)
def forced(s):
    """The next action if there is no choice and everyone can tell, otherwise NONE.

    Losing your last card is not a choice, and everyone can see that. Holding two
    identical cards is not a choice either, but skipping the question would tell
    the table you have a pair, so that case still asks.
    """
    if s[PHASE] == P_LOSE and cards_held(s, s[ACTOR]) == 1:
        for r in range(N_ROLES):
            if s[HAND + s[ACTOR] * N_ROLES + r] > 0:
                return GIVE_UP + r
    return NONE


@njit(cache=True)
def apply_one(s, a):
    """Apply action `a` and stop, even if the next answer is forced."""
    _apply(s, a)


@njit(cache=True)
def step(s, a):
    """Apply action `a` for the player s[ACTOR]. The action must be legal."""
    _apply(s, a)
    a = forced(s)
    while a != NONE:
        _apply(s, a)
        a = forced(s)


def cards_in_play(s):
    """What card each role number stands for. Always the same five here."""
    return 0, 1, 2, 3, 4


next_blocker = next_alive  # anyone may block foreign aid; the expansion is pickier


def describe(a, actor, n):
    """Return (verb, target seat or None, role or None) for an action index."""
    seat = lambda base: (actor + a - base + 1) % n
    if a < STEAL:
        return ("income", "foreign_aid", "tax", "exchange")[a], None, None
    if a < ASSASSINATE:
        return "steal", seat(STEAL), None
    if a < COUP:
        return "assassinate", seat(ASSASSINATE), None
    if a < PASS:
        return "coup", seat(COUP), None
    if a < BLOCK_DUKE:
        return ("pass", "challenge")[a - PASS], None, None
    if a < GIVE_UP:
        return "block", None, (DUKE, CONTESSA, CAPTAIN, AMBASSADOR)[a - BLOCK_DUKE]
    return "give_up", None, a - GIVE_UP
