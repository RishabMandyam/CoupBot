"""Coup with the Reformation expansion and the promo cards, as a fast state machine.

Same idea as `coupbot/engine.py` (read that one first): one game is one row of
integers, one player at a time has to choose, `legal_mask` lists the options and
`step` applies one. What is new:

* **Different casts.** Five roles are in play, three cards each, but two of the
  five change from game to game. The *money* role is the Duke, Bureaucrat or
  Speculator; the *court* role is the Ambassador, Inquisitor, Jester or Socialist.
  Roles are therefore numbered by their place in the cast (MONEY..CONTESSA) and
  `cards_in_play` turns a place into an actual card.
* **Allegiances.** Everyone is a Loyalist or a Reformist and may only attack the
  other side, until all survivors are on the same side. Changing sides costs coins,
  which pile up in the reserve until somebody embezzles them.
* **Seeing other people's cards.** The Inquisitor, Jester and Socialist look at
  cards that belong to others, so the engine keeps track of who knows what.
"""

import numpy as np

from ..engine import COPIES, MAX_PLAYERS, NONE, njit, seed  # noqa: F401  (seed is part of the interface)

# --- Roles, by their place in the cast --------------------------------------
MONEY, ASSASSIN, CAPTAIN, COURT, CONTESSA = range(5)
N_ROLES = 5
DUKE, BUREAUCRAT, SPECULATOR = range(3)  # who fills the money place
AMBASSADOR, INQUISITOR, JESTER, SOCIALIST = range(4)  # who fills the court place

# Every card that exists, in the order the web page knows them.
CARD_NAMES = (
    "Duke", "Assassin", "Captain", "Ambassador", "Contessa",
    "Inquisitor", "Jester", "Socialist", "Bureaucrat", "Speculator",
)
MONEY_CARDS, COURT_CARDS = (0, 8, 9), (3, 5, 6, 7)


def cards_in_play(s):
    """What card each role number stands for in this game, as indices into CARD_NAMES."""
    return MONEY_CARDS[s[MONEY_CARD]], 1, 2, COURT_CARDS[s[COURT_CARD]], 4


# --- Actions ---------------------------------------------------------------
INCOME, FOREIGN_AID, TAX, GAMBLE, EXCHANGE, SHARE, CONVERT, EMBEZZLE = range(8)
STEAL = 8  # 8..12: relative seat 1..5, as in the classic game
ASSASSINATE = 13
COUP = 18
COOPERATE = 23  # take 3 coins, one of them for this player
EXAMINE = 28
DISORDER = 33
CONVERT_OTHER = 38
PASS, CHALLENGE = 43, 44
BLOCK = 45  # 45..49: block by claiming the role in that place
GIVE_UP = 50  # 50..54: lose, show or hand over a card of that role
TAKE = 55  # 55..59: keep this card from the Socialist's pool
REPLACE = 60  # the Inquisitor makes the other player swap the card
GIVE_COIN = 61  # the Socialist gets a coin, not a card
N_ACTIONS = 62

# --- Turn-action kinds, stored in s[KIND] -----------------------------------
# Untargeted actions share their number with the action itself.
K_STEAL, K_ASSASSINATE, K_COUP, K_COOPERATE, K_EXAMINE, K_DISORDER, K_CONVERT_OTHER = range(8, 15)
N_KINDS = 15
KIND_VERBS = (
    "income", "foreign_aid", "tax", "gamble", "exchange", "share", "convert", "embezzle",
    "steal", "assassinate", "coup", "cooperate", "examine", "disorder", "convert_other",
)
KIND_ROLE = np.array(
    [NONE, NONE, MONEY, MONEY, COURT, COURT, NONE, NONE, CAPTAIN, ASSASSIN, NONE, MONEY, COURT, COURT, NONE], dtype=np.int64
)
KIND_COST = np.array([0, 0, 0, 0, 0, 0, 1, 0, 0, 3, 7, 0, 0, 0, 2], dtype=np.int64)

# --- Phases ----------------------------------------------------------------
P_TURN = 0
P_CHALLENGE = 1
P_BLOCK = 2
P_CHALLENGE_BLOCK = 3
P_LOSE = 4
P_EXCHANGE = 5  # Ambassador or Inquisitor: put cards back into the deck
P_SHOW = 6  # choose which card the Inquisitor gets to see
P_VERDICT = 7  # the Inquisitor hands it back, or has it replaced
P_HAND_OVER = 8  # choose which card the Jester takes
P_DEAL_TARGET = 9  # the Jester picks a card for the other player...
P_DEAL_DECK = 10  # ...and one for the deck
P_DONATE = 11  # give the Socialist a coin or a card
P_ADD = 12  # the Socialist adds one of their own cards to the pool...
P_TAKE = 13  # ...and keeps one from it
P_OVER = 14
N_PHASES = 15
PHASE_NAMES = (
    "turn", "challenge", "block", "challenge_block", "lose", "exchange", "show", "verdict",
    "hand_over", "deal_target", "deal_deck", "donate", "add", "take",
)

AFTER_NEXT_TURN, AFTER_ACTION_PROCEEDS, AFTER_BLOCK_FAILED = 0, 1, 2

# --- State layout ----------------------------------------------------------
N, PHASE, ACTOR, TURN, KIND, TARGET, BLOCKER, BLOCK_ROLE, AFTER, TO_RETURN, TURNS, WINNER = range(12)
MONEY_CARD, COURT_CARD = 12, 13  # which cards fill the two changing places
RESERVE = 14  # coins paid for changing sides
SHOWN = 15  # role on view: to the Inquisitor, or taken by the Jester; or NONE
DRAWN = 16  # role the Jester took from the deck, or NONE
DEALT = 17  # role the Jester or Socialist has already set aside, or NONE

COINS = 18  # [player]
SIDE = COINS + MAX_PLAYERS  # [player] 0 Loyalist, 1 Reformist
GAVE = SIDE + MAX_PLAYERS  # [player] card given to the Socialist: role, or NONE
HAND = GAVE + MAX_PLAYERS  # [player, role]
DEAD = HAND + MAX_PLAYERS * N_ROLES  # [player, role]
DECK = DEAD + MAX_PLAYERS * N_ROLES  # [role]
# Public memory, as in the classic game.
CLAIMS = DECK + N_ROLES  # [player, role]
DENIED = CLAIMS + MAX_PLAYERS * N_ROLES  # [player] times they claimed not to hold the money role
DECLINED = DENIED + MAX_PLAYERS  # [player, 4] chose not to block
SWAPS = DECLINED + MAX_PLAYERS * 4
PROVEN = SWAPS + MAX_PLAYERS
CAUGHT = PROVEN + MAX_PLAYERS
ACCUSED = CAUGHT + MAX_PLAYERS
# Private memory: only the first player listed may use it.
RETURNED = ACCUSED + MAX_PLAYERS  # [player, role] cards they know went into the deck
KNOWS = RETURNED + MAX_PLAYERS * N_ROLES  # [player, other, role] SURE, MAYBE or 0
STATE_SIZE = KNOWS + MAX_PLAYERS * MAX_PLAYERS * N_ROLES

SURE, MAYBE = 2, 1  # seen with their own eyes / seen, but the hand may have changed since
D_FOREIGN_AID, D_STEAL, D_ASSASSINATE, D_DISORDER = range(4)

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
def united(s):
    """Are all survivors on the same side? Then allegiance protects nobody."""
    side = NONE
    for p in range(s[N]):
        if cards_held(s, p) > 0:
            if side == NONE:
                side = s[SIDE + p]
            elif s[SIDE + p] != side:
                return False
    return True


@njit(cache=True)
def opposed(s, p, q):
    """May p act against q? (Being on the other side also lets q block p's foreign aid.)"""
    return p != q and cards_held(s, q) > 0 and (s[SIDE + p] != s[SIDE + q] or united(s))


@njit(cache=True)
def next_blocker(s, p):
    """The next player after p who may block the foreign aid, or whoever's turn it is."""
    q = next_alive(s, p)
    while q != s[TURN] and not opposed(s, s[TURN], q):
        q = next_alive(s, q)
    return q


@njit(cache=True)
def _random_from(s, base):
    """A uniformly random card among the counts at s[base..base+4]."""
    total = 0
    for r in range(N_ROLES):
        total += s[base + r]
    k = np.random.randint(0, total)
    for r in range(N_ROLES):
        k -= s[base + r]
        if k < 0:
            return r
    return 0


@njit(cache=True)
def _draw(s, p):
    r = _random_from(s, DECK)
    s[DECK + r] -= 1
    s[HAND + p * N_ROLES + r] += 1


@njit(cache=True)
def new_game(s, n, first, money, court):
    """Deal a fresh game with the given money and court cards; seat `first` starts."""
    s[:] = 0
    s[N] = n
    s[KIND] = s[TARGET] = s[BLOCKER] = s[BLOCK_ROLE] = s[WINNER] = NONE
    s[SHOWN] = s[DRAWN] = s[DEALT] = NONE
    s[MONEY_CARD], s[COURT_CARD] = money, court
    for r in range(N_ROLES):
        s[DECK + r] = COPIES
    for p in range(n):
        s[COINS + p] = 2
        s[SIDE + p] = ((p - first) % n) % 2  # sides alternate clockwise from the first player
        s[GAVE + p] = NONE
        _draw(s, p)
        _draw(s, p)
    if n == 2:
        s[COINS + first] = 1
    s[TURN] = s[ACTOR] = first
    s[PHASE] = P_TURN


# --- Legal actions ---------------------------------------------------------
@njit(cache=True)
def legal_mask(s, out):
    """Write 1 into out[a] for every legal action a, and 0 elsewhere."""
    out[:] = 0
    phase, p, n = s[PHASE], s[ACTOR], s[N]
    hand = HAND + p * N_ROLES
    if phase == P_TURN:
        coins = s[COINS + p]
        for k in range(1, n):
            q = (p + k) % n
            if cards_held(s, q) == 0:
                continue
            rival = opposed(s, p, q)
            if coins >= 7 and rival:
                out[COUP + k - 1] = 1
            if coins >= 10:
                continue
            if rival:
                if coins >= 3:
                    out[ASSASSINATE + k - 1] = 1
                if s[COINS + q] > 0:
                    out[STEAL + k - 1] = 1
                if s[COURT_CARD] == INQUISITOR:
                    out[EXAMINE + k - 1] = 1
                elif s[COURT_CARD] == JESTER:
                    out[DISORDER + k - 1] = 1
            if s[MONEY_CARD] == BUREAUCRAT:
                out[COOPERATE + k - 1] = 1  # a present may go to either side
            if coins >= 2:
                out[CONVERT_OTHER + k - 1] = 1
        if coins < 10:  # with 10 or more coins you must launch a coup
            out[INCOME] = out[FOREIGN_AID] = 1
            if s[MONEY_CARD] == DUKE:
                out[TAX] = 1
            elif s[MONEY_CARD] == SPECULATOR and coins > 0:
                out[GAMBLE] = 1
            if s[COURT_CARD] == AMBASSADOR or s[COURT_CARD] == INQUISITOR:
                out[EXCHANGE] = 1
            elif s[COURT_CARD] == SOCIALIST:
                out[SHARE] = 1
            if coins >= 1:
                out[CONVERT] = 1
            if s[RESERVE] > 0:
                out[EMBEZZLE] = 1
    elif phase == P_CHALLENGE or phase == P_CHALLENGE_BLOCK:
        out[PASS] = out[CHALLENGE] = 1
    elif phase == P_BLOCK:
        out[PASS] = 1
        kind = s[KIND]
        if kind == FOREIGN_AID:
            out[BLOCK + MONEY] = 1
        elif kind == K_ASSASSINATE:
            out[BLOCK + CONTESSA] = 1
        elif kind == K_DISORDER:
            out[BLOCK + COURT] = 1
        else:
            out[BLOCK + CAPTAIN] = out[BLOCK + COURT] = 1
    elif phase == P_VERDICT:
        out[PASS] = out[REPLACE] = 1
    elif phase == P_TAKE:
        for q in range(n):
            if s[GAVE + q] != NONE:
                out[TAKE + s[GAVE + q]] = 1
        out[TAKE + s[DEALT]] = 1
    elif phase == P_DEAL_TARGET:
        for r in range(N_ROLES):
            if s[hand + r] > 0:
                out[GIVE_UP + r] = 1
        out[GIVE_UP + s[SHOWN]] = out[GIVE_UP + s[DRAWN]] = 1
    elif phase == P_DEAL_DECK:
        # The Jester may trade away only one of their own cards.
        if s[DEALT] == s[SHOWN] or s[DEALT] == s[DRAWN]:
            for r in range(N_ROLES):
                if s[hand + r] > 0:
                    out[GIVE_UP + r] = 1
            out[GIVE_UP + (s[DRAWN] if s[DEALT] == s[SHOWN] else s[SHOWN])] = 1
        else:
            out[GIVE_UP + s[SHOWN]] = out[GIVE_UP + s[DRAWN]] = 1
    elif phase != P_OVER:  # lose, exchange, show, hand over, donate, add
        for r in range(N_ROLES):
            if s[hand + r] > 0:
                out[GIVE_UP + r] = 1
        if phase == P_DONATE and s[COINS + p] > 0:
            out[GIVE_COIN] = 1


# --- Who knows what ---------------------------------------------------------
@njit(cache=True)
def _doubt(s, p, keep):
    """Player p's hand may have changed. Everyone but `keep` is less sure of it now."""
    for v in range(s[N]):
        if v != keep:
            for r in range(N_ROLES):
                i = KNOWS + (v * MAX_PLAYERS + p) * N_ROLES + r
                if s[i] == SURE:
                    s[i] = MAYBE


@njit(cache=True)
def _forget_card(s, p, role):
    """Everyone saw player p part with a card of this role."""
    for v in range(s[N]):
        s[KNOWS + (v * MAX_PLAYERS + p) * N_ROLES + role] = 0


@njit(cache=True)
def _forget_claims(s, p):
    for r in range(N_ROLES):
        s[CLAIMS + p * N_ROLES + r] = 0
    s[DENIED + p] = 0
    for i in range(4):
        s[DECLINED + p * 4 + i] = 0


@njit(cache=True)
def _changed_cards(s, p, keep):
    """Player p got at least one new card that the table did not see."""
    _forget_claims(s, p)
    _doubt(s, p, keep)


@njit(cache=True)
def _clear_returned(s, p):
    for r in range(N_ROLES):
        s[RETURNED + p * N_ROLES + r] = 0


# --- Transitions -----------------------------------------------------------
@njit(cache=True)
def _next_turn(s):
    alive, last = 0, NONE
    for p in range(s[N]):
        s[GAVE + p] = NONE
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
    s[SHOWN] = s[DRAWN] = s[DEALT] = NONE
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
def _lose_card(s, p, after):
    s[AFTER] = after
    s[ACTOR] = p
    s[PHASE] = P_LOSE


@njit(cache=True)
def _give_up(s, p, role):
    s[HAND + p * N_ROLES + role] -= 1
    s[DEAD + p * N_ROLES + role] += 1
    s[CLAIMS + p * N_ROLES + role] = 0
    _forget_card(s, p, role)
    if cards_held(s, p) == 0:
        s[COINS + p] = 0
    after = s[AFTER]
    if players_alive(s) == 1:
        _next_turn(s)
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
    if kind == FOREIGN_AID:
        s[PHASE] = P_BLOCK
        s[ACTOR] = next_blocker(s, s[TURN])  # there always is one
    elif (kind == K_STEAL or kind == K_ASSASSINATE or kind == K_DISORDER) and cards_held(s, target) > 0:
        s[PHASE] = P_BLOCK
        s[ACTOR] = target
    else:
        _resolve(s)


@njit(cache=True)
def _resolve(s):
    """Carry out the turn action."""
    kind, p, target = s[KIND], s[TURN], s[TARGET]
    s[ACTOR] = p
    if kind == INCOME:
        s[COINS + p] += 1
    elif kind == FOREIGN_AID:
        s[COINS + p] += 2
    elif kind == TAX:
        s[COINS + p] += 3
    elif kind == K_COOPERATE:
        s[COINS + p] += 2
        if cards_held(s, target) > 0:
            s[COINS + target] += 1
    elif kind == GAMBLE:
        s[COINS + p] += min(5, s[COINS + p])
    elif kind == EMBEZZLE:
        s[COINS + p] += s[RESERVE]
        s[RESERVE] = 0
    elif kind == CONVERT:
        s[RESERVE] += 1
        s[SIDE + p] = 1 - s[SIDE + p]
    elif kind == K_CONVERT_OTHER:
        s[RESERVE] += 2
        s[SIDE + target] = 1 - s[SIDE + target]
    elif kind == K_STEAL:
        amount = min(2, s[COINS + target])
        s[COINS + target] -= amount
        s[COINS + p] += amount
    elif kind == EXCHANGE:
        s[TO_RETURN] = 2 if s[COURT_CARD] == AMBASSADOR else 1
        for _ in range(s[TO_RETURN]):
            _draw(s, p)
        s[PHASE] = P_EXCHANGE
        _clear_returned(s, p)
        return
    elif kind == SHARE:
        s[PHASE] = P_DONATE
        s[ACTOR] = next_alive(s, p)
        return
    elif cards_held(s, target) > 0:
        if kind == K_EXAMINE or kind == K_DISORDER:
            s[PHASE] = P_SHOW if kind == K_EXAMINE else P_HAND_OVER
            s[ACTOR] = target
        else:  # assassinate or coup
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
    s[PROVEN + claimant] += 1
    s[held] -= 1
    s[DECK + role] += 1
    _draw(s, claimant)
    s[CLAIMS + claimant * N_ROLES + role] = 0
    s[DENIED + claimant] = 0
    for i in range(4):
        s[DECLINED + claimant * 4 + i] = 0
    _forget_card(s, claimant, role)
    _lose_card(s, challenger, if_true)


@njit(cache=True)
def _embezzle_showdown(s, p, challenger):
    """The odd one out: p claims *not* to hold the money role, so proof means showing everything."""
    s[ACCUSED + challenger] += 1
    if s[HAND + p * N_ROLES + MONEY] > 0:
        s[CAUGHT + p] += 1
        _lose_card(s, p, AFTER_NEXT_TURN)
        return
    s[PROVEN + p] += 1
    count = cards_held(s, p)
    for r in range(N_ROLES):
        s[DECK + r] += s[HAND + p * N_ROLES + r]
        s[HAND + p * N_ROLES + r] = 0
        _forget_card(s, p, r)
    for _ in range(count):
        _draw(s, p)
    _forget_claims(s, p)
    _lose_card(s, challenger, AFTER_ACTION_PROCEEDS)


@njit(cache=True)
def _finish_disorder(s, role):
    """The Jester deals s[DEALT] to the target and `role` to the deck."""
    p, target = s[TURN], s[TARGET]
    mine, theirs = HAND + p * N_ROLES, HAND + target * N_ROLES
    s[mine + s[SHOWN]] += 1
    s[mine + s[DRAWN]] += 1
    s[theirs + s[SHOWN]] -= 1
    s[DECK + s[DRAWN]] -= 1
    s[mine + s[DEALT]] -= 1
    s[mine + role] -= 1
    s[theirs + s[DEALT]] += 1
    s[DECK + role] += 1
    _changed_cards(s, target, p)
    _changed_cards(s, p, NONE)
    seen = KNOWS + (p * MAX_PLAYERS + target) * N_ROLES
    s[seen + s[SHOWN]] = 0
    s[seen + s[DEALT]] = SURE
    # If their own card did not come back, the Jester may well have kept it.
    if s[DEALT] != s[SHOWN]:
        s[KNOWS + (target * MAX_PLAYERS + p) * N_ROLES + s[SHOWN]] = MAYBE
    _clear_returned(s, p)
    s[RETURNED + p * N_ROLES + role] = 1
    s[SWAPS + p] += 1


@njit(cache=True)
def _finish_share(s, keep):
    """The Socialist keeps one card of the pool; the rest is shuffled and dealt back."""
    p, n = s[TURN], s[N]
    pool = np.zeros(N_ROLES, dtype=np.int16)
    for q in range(n):
        if s[GAVE + q] != NONE:
            pool[s[GAVE + q]] += 1
            s[HAND + q * N_ROLES + s[GAVE + q]] -= 1
    pool[s[DEALT]] += 1
    s[HAND + p * N_ROLES + s[DEALT]] -= 1
    pool[keep] -= 1
    s[HAND + p * N_ROLES + keep] += 1
    extra = _random_from(s, DECK)
    s[DECK + extra] -= 1
    left = pool.copy()  # what the Socialist knows is going round
    pool[extra] += 1
    for q in range(n):
        if s[GAVE + q] != NONE:
            r = _random_from(pool, 0)
            pool[r] -= 1
            s[HAND + q * N_ROLES + r] += 1
            _changed_cards(s, q, NONE)
            for i in range(N_ROLES):
                if left[i] > 0:
                    s[KNOWS + (p * MAX_PLAYERS + q) * N_ROLES + i] = MAYBE
    for r in range(N_ROLES):
        s[DECK + r] += pool[r]
    _changed_cards(s, p, NONE)
    _clear_returned(s, p)
    s[SWAPS + p] += 1


@njit(cache=True)
def _next_donor(s):
    """Move on to the next player who owes the Socialist something."""
    q = next_alive(s, s[ACTOR])
    s[ACTOR] = q
    if q != s[TURN]:
        return
    for i in range(s[N]):
        if s[GAVE + i] != NONE:
            s[PHASE] = P_ADD
            return
    _next_turn(s)  # everyone paid with coins, so there are no cards to pick from


@njit(cache=True)
def _apply(s, a):
    phase, p, n = s[PHASE], s[ACTOR], s[N]
    kind, turn = s[KIND], s[TURN]

    if phase == P_TURN:
        target = NONE
        if a < STEAL:
            kind = a
        else:
            kind = K_STEAL + (a - STEAL) // 5
            target = (p + (a - STEAL) % 5 + 1) % n
        s[KIND], s[TARGET] = kind, target
        s[COINS + p] -= KIND_COST[kind]
        role = KIND_ROLE[kind]
        if role != NONE or kind == EMBEZZLE:
            if kind == EMBEZZLE:
                s[DENIED + p] += 1
            else:
                s[CLAIMS + p * N_ROLES + role] += 1
            s[PHASE] = P_CHALLENGE
            s[ACTOR] = next_alive(s, p)
        elif kind == FOREIGN_AID:
            _offer_block(s)
        else:
            _resolve(s)

    elif phase == P_CHALLENGE:
        if a == CHALLENGE:
            if kind == EMBEZZLE:
                _embezzle_showdown(s, turn, p)
                return
            role = KIND_ROLE[kind]
            if s[HAND + turn * N_ROLES + role] == 0:
                s[COINS + turn] += KIND_COST[kind]  # it never happened, so refund it
                if kind == GAMBLE:  # the price of a failed gamble: everything
                    s[COINS + p] += s[COINS + turn]
                    s[COINS + turn] = 0
            _showdown(s, turn, role, p, AFTER_ACTION_PROCEEDS, AFTER_NEXT_TURN)
        else:
            q = next_alive(s, p)
            if q == turn:
                _offer_block(s)
            else:
                s[ACTOR] = q

    elif phase == P_BLOCK:
        if a == PASS:
            if kind == FOREIGN_AID:
                s[DECLINED + p * 4 + D_FOREIGN_AID] = 1
                q = next_blocker(s, p)
                if q == turn:
                    _resolve(s)
                else:
                    s[ACTOR] = q
            else:
                i = D_STEAL if kind == K_STEAL else D_ASSASSINATE if kind == K_ASSASSINATE else D_DISORDER
                s[DECLINED + p * 4 + i] = 1
                _resolve(s)
        else:
            role = a - BLOCK
            s[BLOCKER], s[BLOCK_ROLE] = p, role
            s[CLAIMS + p * N_ROLES + role] += 1
            s[PHASE] = P_CHALLENGE_BLOCK
            s[ACTOR] = next_alive(s, p)

    elif phase == P_CHALLENGE_BLOCK:
        blocker = s[BLOCKER]
        if a == CHALLENGE:
            _showdown(s, blocker, s[BLOCK_ROLE], p, AFTER_NEXT_TURN, AFTER_BLOCK_FAILED)
        else:
            q = next_alive(s, p)
            if q == blocker:
                _next_turn(s)
            else:
                s[ACTOR] = q

    elif phase == P_LOSE:
        _give_up(s, p, a - GIVE_UP)

    elif phase == P_EXCHANGE:
        role = a - GIVE_UP
        s[HAND + p * N_ROLES + role] -= 1
        s[DECK + role] += 1
        s[RETURNED + p * N_ROLES + role] += 1
        s[TO_RETURN] -= 1
        if s[TO_RETURN] == 0:
            _changed_cards(s, p, NONE)
            s[SWAPS + p] += 1
            _next_turn(s)

    elif phase == P_SHOW:
        s[SHOWN] = a - GIVE_UP
        s[KNOWS + (turn * MAX_PLAYERS + p) * N_ROLES + s[SHOWN]] = SURE
        s[ACTOR] = turn
        s[PHASE] = P_VERDICT

    elif phase == P_VERDICT:
        if a == REPLACE:
            # The new card is drawn before the old one goes back.
            target, role = s[TARGET], s[SHOWN]
            _draw(s, target)
            s[HAND + target * N_ROLES + role] -= 1
            s[DECK + role] += 1
            _changed_cards(s, target, p)
            s[KNOWS + (p * MAX_PLAYERS + target) * N_ROLES + role] = 0
            for v in (p, target):  # both of them know where that card went
                _clear_returned(s, v)
                s[RETURNED + v * N_ROLES + role] = 1
        _next_turn(s)

    elif phase == P_HAND_OVER:
        s[SHOWN] = a - GIVE_UP
        s[DRAWN] = _random_from(s, DECK)
        s[ACTOR] = turn
        s[PHASE] = P_DEAL_TARGET

    elif phase == P_DEAL_TARGET:
        s[DEALT] = a - GIVE_UP
        s[PHASE] = P_DEAL_DECK

    elif phase == P_DEAL_DECK:
        _finish_disorder(s, a - GIVE_UP)
        _next_turn(s)

    elif phase == P_DONATE:
        if a == GIVE_COIN:
            s[COINS + p] -= 1
            s[COINS + turn] += 1
        else:
            s[GAVE + p] = a - GIVE_UP
        _next_donor(s)

    elif phase == P_ADD:
        s[DEALT] = a - GIVE_UP
        s[PHASE] = P_TAKE

    elif phase == P_TAKE:
        _finish_share(s, a - TAKE)
        _next_turn(s)


@njit(cache=True)
def forced(s):
    """The next action if there is no choice and everyone can tell, otherwise NONE.

    A last card is lost, shown or handed over without asking. Two identical cards
    leave no choice either, but skipping that question would reveal the pair.
    """
    phase, p = s[PHASE], s[ACTOR]
    asks_card = phase == P_LOSE or phase == P_SHOW or phase == P_HAND_OVER or (phase == P_DONATE and s[COINS + p] == 0)
    if asks_card and cards_held(s, p) == 1:
        for r in range(N_ROLES):
            if s[HAND + p * N_ROLES + r] > 0:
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


def describe(a, actor, n):
    """Return (verb, target seat or None, role or None) for an action index."""
    if a < STEAL:
        return KIND_VERBS[a], None, None
    if a < PASS:
        return KIND_VERBS[K_STEAL + (a - STEAL) // 5], (actor + (a - STEAL) % 5 + 1) % n, None
    if a < BLOCK:
        return ("pass", "challenge")[a - PASS], None, None
    if a < GIVE_UP:
        return "block", None, a - BLOCK
    if a < TAKE:
        return "give_up", None, a - GIVE_UP
    if a < REPLACE:
        return "take", None, a - TAKE
    return ("replace", "give_coin")[a - REPLACE], None, None
