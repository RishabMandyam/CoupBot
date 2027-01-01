"""One table of Coup: who is sitting there, what has happened, and what each
person is allowed to see. No networking in here, which keeps it easy to test.

A table plays the classic game or the expansion. The two share everything except
their rules, which come from `coupbot/games.py`.
"""

import secrets
from dataclasses import dataclass, field

import numpy as np

from ..engine import MAX_PLAYERS, NONE
from ..expansion.engine import CARD_NAMES, COURT_CARDS, MONEY_CARDS
from ..games import GAMES
from ..model import NumpyCritic, NumpyPolicy, sample, trim

BOT_NAMES = ("Orsino", "Lucrezia", "Cesare", "Bianca", "Vesper")
# How long each event is shown for, in milliseconds at normal speed. The browser
# animates for this long and the bots wait for it, so the table never runs ahead
# of what people have seen.
SHOW = {
    "start": 1700, "act": 1100, "block": 1100, "challenge": 3000, "refund": 700, "blocked": 1000,
    "lose": 1500, "out": 800, "gain": 800, "draw": 800, "exchanged": 800, "win": 1800,
    # only in the expansion
    "gift": 700, "convert": 1300, "show": 1000, "returned": 900, "replaced": 1200, "handed": 900,
    "dealt": 1200, "donate": 800, "shared": 1400, "united": 1500,
}
SPEEDS = {"slow": 1.7, "normal": 1.0, "fast": 0.45}
# Unambiguous letters only, since codes get read out loud.
CODE_LETTERS = "ABCDEFGHJKMNPQRSTUVWXYZ"
# The cards that can fill each changing place. Left open, a new one is drawn every game.
PLACES = {"money": [CARD_NAMES[c].lower() for c in MONEY_CARDS], "court": [CARD_NAMES[c].lower() for c in COURT_CARDS]}


class RoomError(Exception):
    """Something the player asked for is not possible; the text is shown to them."""


@dataclass
class Brain:
    """A trained bot for one game."""

    policy: NumpyPolicy
    critic: NumpyCritic = None  # optional: judges who was ahead, for the review


@dataclass
class Member:
    name: str
    bot: bool = False
    token: str = field(default_factory=lambda: secrets.token_urlsafe(16))
    connections: int = 0
    away: bool = False  # a bot is filling in until they return


class Room:
    def __init__(self, code, brains, seed=None):
        self.code = code
        self.brains = brains  # name of the game -> Brain
        self.rng = np.random.default_rng(seed)
        self.members = []  # everyone in the room, in seating order
        self.table = []  # the members dealt into the current game
        self.phase = "lobby"  # lobby, playing, over
        self.round = 0  # counts games, so a browser can tell a new one has begun
        self.log = []  # what everyone at the table saw
        self.asides = []  # details of each log entry that only some of them saw: (seats, details)
        self.secrets = []  # the truth behind each log entry, revealed after the game
        self.moves = []  # every decision, with what the bot would have done
        self.deal = []  # the hands everyone started with
        self.speed = "normal"
        self.window = 0  # identifies the current question, so late clicks are ignored
        self.replies = {}  # seat -> answer given before their turn to answer
        self.advice = False
        self.last_winner = None
        self.cast = dict.fromkeys(PLACES)  # the expansion's changing cards; None means surprise me
        self.set_game(next(iter(brains)))

    # --- Which game ---------------------------------------------------------
    def set_game(self, name, **cast):
        if self.phase == "playing":
            raise RoomError("Finish this game first.")
        if name not in self.brains:
            raise RoomError("That game is not available.")
        for place, card in cast.items():
            if place not in PLACES or card is not None and card not in PLACES[place]:
                raise RoomError("That card does not exist.")
            self.cast[place] = card
        self.game = GAMES[name]
        self.rules, self.brain = self.game.rules, self.brains[name]
        self.state = np.zeros(self.rules.STATE_SIZE, dtype=np.int16)
        self.phase = "lobby"

    def _new_game(self, n, first):
        g = self.rules
        if self.game.name == "classic":
            return g.new_game(self.state, n, first)
        # Surprises come from the cards that are new to this game, whatever the last one used.
        pick = lambda place: PLACES[place].index(self.cast[place]) if self.cast[place] else int(self.rng.integers(1, len(PLACES[place])))
        g.new_game(self.state, n, first, pick("money"), pick("court"))

    # --- People -----------------------------------------------------------
    @property
    def humans(self):
        return [m for m in self.members if not m.bot]

    @property
    def host(self):
        present = [m for m in self.humans if m.connections] or self.humans
        return present[0] if present else None

    def find(self, token):
        return next((m for m in self.members if token and not m.bot and m.token == token), None)

    def join(self, name):
        if len(self.members) >= MAX_PLAYERS:
            bot = next((m for m in reversed(self.members) if m.bot), None)
            if bot is None:
                raise RoomError("This table is full. Six players is the most Coup allows.")
            self.members.remove(bot)  # people take priority over bots
        name = " ".join(name.split())[:16] or "Guest"
        taken, base, i = {m.name for m in self.members}, name, 2
        while name in taken:
            name, i = f"{base} {i}", i + 1
        member = Member(name)
        self.members.insert(len(self.humans), member)
        self._check_advice()
        return member

    def leave(self, member):
        if member in self.members:
            self.members.remove(member)
        member.away = True

    def set_bots(self, count):
        count = max(0, min(int(count), MAX_PLAYERS - len(self.humans)))
        bots = [m for m in self.members if m.bot][:count]
        names = [n for n in BOT_NAMES if n not in {m.name for m in self.members}]
        while len(bots) < count:
            bots.append(Member(names.pop(0) if names else f"Bot {len(bots) + 1}", bot=True))
        self.members = self.humans + bots

    def set_advice(self, on):
        if on and len(self.humans) != 1:
            raise RoomError("Advice is only available when you are the only human at the table.")
        self.advice = bool(on)

    def set_speed(self, speed):
        if speed not in SPEEDS:
            raise RoomError("That speed does not exist.")
        self.speed = speed

    def _check_advice(self):
        if len(self.humans) > 1:
            self.advice = False

    # --- Play -------------------------------------------------------------
    def start(self):
        if self.phase == "playing":
            raise RoomError("A game is already running.")
        if len(self.members) < 2:
            raise RoomError("You need at least two players. Add a bot or invite someone.")
        self.table = list(self.members)
        n = len(self.table)
        first = self.table.index(self.last_winner) if self.last_winner in self.table else int(self.rng.integers(n))
        self.rules.seed(int(self.rng.integers(2**31)))
        self._new_game(n, first)
        self.cards = self.rules.cards_in_play(self.state)  # role number -> card
        self.phase, self.replies = "playing", {}
        self.log, self.asides, self.secrets, self.moves = [], [], [], []
        self.deal = [self._hand(p) for p in range(n)]
        self.chance = [1 / n] * n
        self.round += 1
        self.window += 1
        self._note("start", first)

    def to_lobby(self):
        if self.phase == "playing":
            raise RoomError("Finish this game first.")
        self.phase = "lobby"

    @property
    def actor(self):
        return int(self.state[self.rules.ACTOR])

    def _as_if(self, seat):
        """The state as it would be if `seat` were asked right now."""
        if seat == self.actor:
            return self.state
        view = self.state.copy()
        view[self.rules.ACTOR] = seat
        return view

    def waiting(self):
        """Seats that owe an answer right now, the one that counts first leading."""
        if self.phase != "playing":
            return []
        g, s = self.rules, self.state
        phase, following, stop = g.PHASE_NAMES[s[g.PHASE]], g.next_alive, s[g.TURN]
        if phase == "block" and g.KIND_VERBS[s[g.KIND]] == "foreign_aid":
            following = g.next_blocker
        elif phase == "challenge_block":
            stop = s[g.BLOCKER]
        elif phase not in ("challenge", "donate"):
            return [self.actor]
        seats, p = [], self.actor
        while p != stop:
            if g.forced(self._as_if(p)) == NONE:
                seats.append(int(p))
            p = following(s, p)
        return seats

    def _legal(self, seat=None):
        mask = np.zeros(self.rules.N_ACTIONS, dtype=np.bool_)
        self.rules.legal_mask(self.state if seat is None else self._as_if(seat), mask)
        return mask

    def policy_probs(self, seat):
        """The bot's move probabilities from `seat`, using only what they can see."""
        obs = np.zeros(self.game.sizes[0], dtype=np.float32)
        self.game.features.observe(self._as_if(seat), seat, obs)
        return trim(self.brain.policy.probs(obs, self._legal(seat)))[0]

    def bot_action(self):
        return int(sample(self.policy_probs(self.actor)[None], self.rng)[0])

    def controlled_by_bot(self, seat):
        return self.table[seat].bot or self.table[seat].away

    def reply(self, seat, action, window):
        """A person answered. Applies it now, or keeps it until it counts."""
        if self.phase != "playing" or window != self.window:
            return False  # the question has already moved on
        if seat not in self.waiting() or seat in self.replies:
            return False
        if not (0 <= action < self.rules.N_ACTIONS and self._legal(seat)[action]):
            raise RoomError("That move is not allowed right now.")
        self.replies[seat] = action
        return True

    def advance(self):
        """Apply the acting person's answer if they have given one."""
        if self.phase == "playing" and self.actor in self.replies:
            self.apply(self.replies.pop(self.actor))
            return True
        return False

    def people_left(self):
        """Is any human still holding cards?"""
        return any(not self.controlled_by_bot(p) and self.rules.cards_held(self.state, p) for p in range(len(self.table)))

    # --- Telling what happens ----------------------------------------------
    def _card(self, role):
        return None if role is None or role < 0 else int(self.cards[role])

    def _pile(self, base):
        return [self._card(r) for r in range(5) for _ in range(self.state[base + r])]

    def _hand(self, p):
        return self._pile(self.rules.HAND + p * 5)

    def _describe(self, a, p):
        verb, target, role = self.rules.describe(int(a), p, int(self.state[self.rules.N]))
        return {"verb": verb, "target": None if target is None else int(target), "role": self._card(role)}

    def _note(self, kind, seat, bluff=None, aside=None, **details):
        """Record something the table saw and, separately, what only some of it may know."""
        self.log.append({"t": kind, "p": int(seat), "ms": SHOW[kind], "turn": int(self.state[self.rules.TURNS]), **details})
        self.asides.append(aside)
        self.secrets.append({"bluff": bluff, "chance": [round(c, 3) for c in self.chance]})

    def _remember(self, a, bluff):
        """Keep this decision for the review: how likely was it, and what was best?"""
        p = self.actor
        probs = self.policy_probs(p)
        best = int(probs.argmax())
        self.moves.append({
            "at": len(self.log), "turn": int(self.state[self.rules.TURNS]), "p": p, "bluff": bluff, "hand": self._hand(p), **self._describe(a, p),
            "phase": self.rules.PHASE_NAMES[self.state[self.rules.PHASE]],
            "chance": round(float(probs[a]), 3), "best": {**self._describe(best, p), "chance": round(float(probs[best]), 3)},
        })

    def _judge(self):
        """Everyone's chance of winning, seeing all the cards. Asked between turns.

        The critic only ever learned to judge for the player about to move, so it is
        asked once per player as if the turn were theirs, and the answers are scaled
        to add up to one.
        """
        g, n, chances = self.rules, len(self.table), []
        for q in range(n):
            if not g.cards_held(self.state, q):
                chances.append(0.0)
                continue
            view = self.state.copy()
            view[g.TURN] = view[g.ACTOR] = q
            obs, hidden = np.zeros(self.game.sizes[0], np.float32), np.zeros(self.game.sizes[1], np.float32)
            self.game.features.observe(view, q, obs)
            self.game.features.observe_hidden(view, q, hidden)
            chances.append(0.01 + float(self.brain.critic.win_chance(obs, hidden, n)[0]))
        return [c / sum(chances) for c in chances]

    def apply(self, a):
        """Play one action, and any that follow without a choice."""
        g, s = self.rules, self.state
        phase, turns = s[g.PHASE], s[g.TURNS]
        bluff = self._is_bluff(a)
        self._remember(a, bluff)
        self._apply_one(a, bluff)
        while self.phase == "playing" and (a := g.forced(s)) != NONE:
            self._apply_one(a, None)
        if self.phase == "playing" and g.PHASE_NAMES[s[g.PHASE]] == "turn" and self.brain.critic is not None:
            self.chance = self._judge()
            self.secrets[-1]["chance"] = [round(c, 3) for c in self.chance]
        same_question = s[g.PHASE] == phase and s[g.TURNS] == turns and g.PHASE_NAMES[phase] in ("challenge", "block", "challenge_block", "donate")
        if not same_question:
            self.window += 1
            self.replies.clear()

    def _is_bluff(self, a):
        """Would this action be a lie? None if it says nothing about a card."""
        g, s, p = self.rules, self.state, self.actor
        verb, _, role = g.describe(int(a), p, int(s[g.N]))
        holds = lambda r: bool(s[g.HAND + p * 5 + r])
        if verb == "embezzle":
            return holds(g.MONEY)  # the claim is *not* to have this card
        if g.PHASE_NAMES[s[g.PHASE]] == "turn":
            role = g.KIND_ROLE[g.KIND_VERBS.index(verb)]
        elif verb != "block":
            return None
        return None if role == NONE else not holds(role)

    def _apply_one(self, a, bluff):
        """Play a single step and describe what everyone at the table saw."""
        g, s, before = self.rules, self.state, self.state.copy()
        phase, p, turn = g.PHASE_NAMES[before[g.PHASE]], self.actor, int(before[g.TURN])
        move = self._describe(a, p)
        verb = move["verb"]
        kind = g.KIND_VERBS.index(verb) if phase == "turn" else int(before[g.KIND])
        action, target = g.KIND_VERBS[kind], move["target"] if phase == "turn" else int(before[g.TARGET])
        denies = {"denies": True} if action == "embezzle" else {}
        claim = self._card(g.MONEY if denies else g.KIND_ROLE[kind])
        g.apply_one(s, a)
        now, s[g.TURNS] = int(s[g.TURNS]), before[g.TURNS]  # log it under the turn it belongs to
        coins = lambda q: int(s[g.COINS + q] - before[g.COINS + q])
        paid = int(g.KIND_COST[kind]) if phase == "turn" else 0

        if phase == "turn":
            self._note("act", p, verb=action, target=target, role=claim, bluff=bluff, **denies)
            if action in ("convert", "convert_other"):
                who = p if target is None else target
                self._note("convert", p, target=who, side=int(s[g.SIDE + who]), amount=paid)
        elif verb == "block":
            self._note("block", p, role=move["role"], verb=action, bluff=bluff)
        elif verb == "challenge":
            self._tell_challenge(before, p, turn, kind, claim, denies)
        elif phase == "challenge_block" and g.PHASE_NAMES[s[g.PHASE]] != phase:
            self._note("blocked", int(before[g.BLOCKER]), verb=action, against=turn)
        elif phase == "lose":
            self._note("lose", p, role=move["role"])
            if not g.cards_held(s, p):
                self._note("out", p)
        elif phase == "exchange" and s[g.TO_RETURN] == 0:
            self._note("exchanged", p, count=2 if self.cards[g.KIND_ROLE[kind]] == 3 else 1)
        elif phase == "show":
            self._note("show", p, to=turn, aside=([p, turn], {"role": move["role"]}))
        elif phase == "verdict":
            self._note("replaced" if verb == "replace" else "returned", p, against=target, aside=([p, target], {"role": self._card(before[g.SHOWN])}))
        elif phase == "hand_over":
            self._note("handed", p, to=turn, aside=([p, turn], {"role": move["role"]}))
            self._note("draw", turn, count=1)
        elif phase == "deal_deck":
            self._note("dealt", p, to=target, aside=([p, target], {"role": self._card(before[g.DEALT])}))
        elif phase == "donate":
            coin = verb == "give_coin"
            self._note("donate", p, to=turn, coin=coin, aside=None if coin else ([p, turn], {"role": move["role"]}))
        elif phase == "take":
            self._note("shared", p, to=[q for q in range(before[g.N]) if before[g.GAVE + q] != NONE])

        # Did that carry out the turn's action?
        if phase != "donate" and verb != "challenge" and action not in ("convert", "convert_other") and coins(turn) + paid > 0:
            present = action == "cooperate" and coins(target) > 0
            source = target if action == "steal" else "reserve" if action == "embezzle" else None
            self._note("gain", turn, amount=coins(turn) + paid + present, source=source)
            if present:
                self._note("gift", turn, to=target, amount=1)
        if phase != "exchange" and s[g.PHASE] == g.P_EXCHANGE:
            self._note("draw", turn, count=int(s[g.TO_RETURN]))

        if s[g.PHASE] == g.P_OVER:
            self.phase = "over"
            self.last_winner = self.table[int(s[g.WINNER])]
            self.chance = [float(q == s[g.WINNER]) for q in range(len(self.table))]
            self._note("win", int(s[g.WINNER]))
        elif self.game.name == "expansion" and g.united(s) != g.united(before):
            self._note("united", turn, now=bool(g.united(s)))
        s[g.TURNS] = now

    def _tell_challenge(self, before, p, turn, kind, claim, denies):
        g, s = self.rules, self.state
        on_action = g.PHASE_NAMES[before[g.PHASE]] == "challenge"
        claimant = turn if on_action else int(before[g.BLOCKER])
        role = (g.MONEY if denies else g.KIND_ROLE[kind]) if on_action else before[g.BLOCK_ROLE]
        denies = denies if on_action else {}
        holds = before[g.HAND + claimant * 5 + role] > 0
        honest = bool(holds != bool(denies))
        details = {}
        if denies and honest:  # proving you lack a card means showing all you have
            details["cards"] = [self._card(r) for r in range(5) for _ in range(before[g.HAND + claimant * 5 + r])]
        self._note("challenge", p, against=claimant, role=self._card(role), honest=honest, **denies, **details)
        if on_action and not honest:
            if g.KIND_COST[kind]:
                self._note("refund", turn, amount=int(g.KIND_COST[kind]))
            seized = int(s[g.COINS + p] - before[g.COINS + p])
            if seized > 0:
                self._note("gain", p, amount=seized, source=turn)

    # --- What each person sees ---------------------------------------------
    def view(self, member):
        """Everything `member` may know, and nothing else."""
        playing = self.phase != "lobby"
        seat = self.table.index(member) if playing and member in self.table else None
        out = {
            "code": self.code, "phase": self.phase, "you": seat, "window": self.window,
            "host": member is self.host, "advice": self.advice,
            "canAdvise": len(self.humans) == 1, "speed": self.speed, "pace": SPEEDS[self.speed],
            "game": self.game.name, "games": list(self.brains), "cast": self.cast, "round": self.round,
            "members": [{"name": m.name, "bot": m.bot, "here": m.bot or m.connections > 0, "me": m is member} for m in self.members],
            "log": [], "players": [], "prompt": None, "waiting": [], "pending": None,
        }
        if not playing:
            return out

        g, s, over = self.rules, self.state, self.phase == "over"
        out["log"] = [{**e, **x[1]} if x and (over or seat in x[0]) else e for e, x in zip(self.log, self.asides)]
        for p, m in enumerate(self.table):
            player = {
                "name": m.name, "bot": m.bot, "away": m.away, "coins": int(s[g.COINS + p]),
                "held": int(g.cards_held(s, p)), "lost": self._pile(g.DEAD + p * 5),
                "hand": self._hand(p) if p == seat or over else None,
            }
            if self.game.name == "expansion":
                player["side"] = int(s[g.SIDE + p])
            out["players"].append(player)
        out["deck"] = int(sum(s[g.DECK : g.DECK + 5]))
        out["roles"] = list(self.cards)
        if self.game.name == "expansion":
            out["reserve"], out["united"] = int(s[g.RESERVE]), bool(g.united(s))
        if over:
            out["winner"] = int(s[g.WINNER])
            out["review"] = self.review()
            return out
        out["canSkip"] = not self.people_left()

        kind, blocker, target = int(s[g.KIND]), int(s[g.BLOCKER]), int(s[g.TARGET])
        denies = kind >= 0 and g.KIND_VERBS[kind] == "embezzle"
        out["turn"] = int(s[g.TURN])
        out["pending"] = {
            "phase": g.PHASE_NAMES[s[g.PHASE]],
            "actor": self.actor, "target": target if target >= 0 else None,
            "verb": g.KIND_VERBS[kind] if kind >= 0 else None,
            "role": None if kind < 0 else self._card(g.MONEY if denies else g.KIND_ROLE[kind]), "denies": denies,
            "blocker": blocker if blocker >= 0 else None,
            "blockRole": self._card(s[g.BLOCK_ROLE]) if blocker >= 0 else None,
            "toReturn": int(s[g.TO_RETURN]),
        }
        # Say who has yet to answer, never what the others answered.
        out["waiting"] = [p for p in self.waiting() if p not in self.replies]
        if seat in out["waiting"] and not member.away:
            probs = self.policy_probs(seat) if self.advice else None
            out["prompt"] = {"actions": [], **self._desk(seat)}
            for a in np.flatnonzero(self._legal(seat)):
                option = {"id": int(a), **self._describe(a, seat)}
                if probs is not None:
                    option["advice"] = round(float(probs[a]), 3)
                out["prompt"]["actions"].append(option)
        return out

    def _desk(self, seat):
        """The cards `seat` is choosing between: their hand, and any laid out beside it."""
        g, s, hand, tray = self.rules, self.state, self._hand(seat), []
        phase = g.PHASE_NAMES[s[g.PHASE]]
        if phase in ("verdict", "deal_target", "deal_deck"):
            tray.append({"role": self._card(s[g.SHOWN]), "from": int(s[g.TARGET])})
            if phase != "verdict":
                tray.append({"role": self._card(s[g.DRAWN]), "from": "deck"})
        elif phase in ("add", "take"):
            tray = [{"role": self._card(s[g.GAVE + q]), "from": q} for q in range(s[g.N]) if s[g.GAVE + q] != NONE]
        if phase in ("deal_deck", "take"):  # one card has already been set aside
            dealt = self._card(s[g.DEALT])
            laid_out = next((card for card in tray if card["role"] == dealt), None)
            if phase == "deal_deck" and laid_out:
                tray.remove(laid_out)
            else:
                hand.remove(dealt)
            if phase == "take":
                tray.append({"role": dealt, "from": seat})
        return {"hand": hand, "tray": tray}

    def review(self):
        """The whole truth about a finished game. Never call this during one."""
        assert self.phase == "over"
        stats = []
        for p in range(len(self.table)):
            claims = [m for m in self.moves if m["p"] == p and m["bluff"] is not None]
            called = [e for e in self.log if e["t"] == "challenge" and e["p"] == p]
            stats.append({
                "claims": len(claims), "bluffs": sum(m["bluff"] for m in claims),
                "caught": sum(e["t"] == "challenge" and e["against"] == p and not e["honest"] for e in self.log),
                "challenges": len(called), "right": sum(not e["honest"] for e in called),
            })
        return {
            "deal": self.deal, "stats": stats, "moves": self.moves, "judged": self.brain.critic is not None,
            "bluff": [x["bluff"] for x in self.secrets], "chance": [x["chance"] for x in self.secrets],
        }
