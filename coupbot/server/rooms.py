"""One table of Coup: who is sitting there, what has happened, and what each
person is allowed to see. No networking in here, which keeps it easy to test.
"""

import secrets
from dataclasses import dataclass, field

import numpy as np

from .. import engine as g
from ..features import HIDDEN_SIZE, OBS_SIZE, observe, observe_hidden
from ..model import sample, trim

BOT_NAMES = ("Orsino", "Lucrezia", "Cesare", "Bianca", "Vesper")
KIND_VERBS = ("income", "foreign_aid", "tax", "exchange", "steal", "assassinate", "coup")
# How long each event is shown for, in milliseconds at normal speed. The browser
# animates for this long and the bots wait for it, so the table never runs ahead
# of what people have seen.
SHOW = {
    "start": 1700, "act": 1100, "block": 1100, "challenge": 3000, "refund": 700, "blocked": 1000,
    "lose": 1500, "out": 800, "gain": 800, "draw": 800, "exchanged": 800, "win": 1800,
}
SPEEDS = {"slow": 1.7, "normal": 1.0, "fast": 0.45}
# Unambiguous letters only, since codes get read out loud.
CODE_LETTERS = "ABCDEFGHJKMNPQRSTUVWXYZ"


class RoomError(Exception):
    """Something the player asked for is not possible; the text is shown to them."""


@dataclass
class Member:
    name: str
    bot: bool = False
    token: str = field(default_factory=lambda: secrets.token_urlsafe(16))
    connections: int = 0
    away: bool = False  # a bot is filling in until they return


class Room:
    def __init__(self, code, policy, seed=None, critic=None):
        self.code = code
        self.policy = policy
        self.critic = critic  # optional: judges who was ahead, for the review
        self.rng = np.random.default_rng(seed)
        self.members = []  # everyone in the room, in seating order
        self.table = []  # the members dealt into the current game
        self.state = np.zeros(g.STATE_SIZE, dtype=np.int16)
        self.phase = "lobby"  # lobby, playing, over
        self.game = 0  # counts games, so a browser can tell a new one has begun
        self.log = []  # what everyone at the table saw
        self.secrets = []  # the truth behind each log entry, revealed after the game
        self.moves = []  # every decision, with what the bot would have done
        self.deal = []  # the hands everyone started with
        self.speed = "normal"
        self.window = 0  # identifies the current question, so late clicks are ignored
        self.replies = {}  # seat -> answer given before their turn to answer
        self.advice = False
        self.last_winner = None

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
        if len(self.members) >= g.MAX_PLAYERS:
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
        count = max(0, min(int(count), g.MAX_PLAYERS - len(self.humans)))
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
        g.seed(int(self.rng.integers(2**31)))
        g.new_game(self.state, n, first)
        self.phase, self.log, self.replies = "playing", [], {}
        self.secrets, self.moves = [], []
        self.deal = self._hands()
        self.chance = [1 / n] * n
        self.game += 1
        self.window += 1
        self._note("start", first)

    def to_lobby(self):
        if self.phase == "playing":
            raise RoomError("Finish this game first.")
        self.phase = "lobby"

    @property
    def actor(self):
        return int(self.state[g.ACTOR])

    def waiting(self):
        """Seats that owe an answer right now, the one that counts first leading."""
        if self.phase != "playing":
            return []
        s, phase = self.state, self.state[g.PHASE]
        if phase == g.P_CHALLENGE or (phase == g.P_BLOCK and s[g.KIND] == g.K_FOREIGN_AID):
            stop = s[g.TURN]
        elif phase == g.P_CHALLENGE_BLOCK:
            stop = s[g.BLOCKER]
        else:
            return [self.actor]
        seats, p = [], self.actor
        while p != stop:
            seats.append(int(p))
            p = g.next_alive(s, p)
        return seats

    def _legal(self):
        mask = np.zeros(g.N_ACTIONS, dtype=np.bool_)
        g.legal_mask(self.state, mask)
        return mask

    def policy_probs(self, seat):
        """The bot's move probabilities from `seat`, using only what they can see."""
        obs = np.zeros(OBS_SIZE, dtype=np.float32)
        view = self.state
        if seat != self.actor:  # answering early: look at it as if asked now
            view = self.state.copy()
            view[g.ACTOR] = seat
        observe(view, seat, obs)
        return trim(self.policy.probs(obs, self._legal()))[0]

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
        if not (0 <= action < g.N_ACTIONS and self._legal()[action]):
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
        return any(not self.controlled_by_bot(p) and g.cards_held(self.state, p) for p in range(len(self.table)))

    def _hands(self):
        hand = lambda p: self.state[g.HAND + p * 5 : g.HAND + p * 5 + 5]
        return [[r for r in range(5) for _ in range(hand(p)[r])] for p in range(len(self.table))]

    def _note(self, kind, seat, bluff=None, **details):
        """Record something the table saw and, separately, whether it was a lie."""
        self.log.append({"t": kind, "p": int(seat), "ms": SHOW[kind], "turn": int(self.state[g.TURNS]), **details})
        self.secrets.append({"bluff": bluff, "chance": [round(c, 3) for c in self.chance]})

    def _remember(self, a, bluff):
        """Keep this decision for the review: how likely was it, and what was best?"""
        s, p = self.state, self.actor
        probs = self.policy_probs(p)
        best = int(probs.argmax())
        describe = lambda x: dict(zip(("verb", "target", "role"), (int(v) if isinstance(v, np.integer) else v for v in g.describe(x, p, int(s[g.N])))))
        self.moves.append({
            "at": len(self.log), "turn": int(s[g.TURNS]), "p": p, "bluff": bluff, "hand": self._hands()[p], **describe(a),
            "chance": round(float(probs[a]), 3), "best": {**describe(best), "chance": round(float(probs[best]), 3)},
        })

    def _judge(self):
        """Everyone's chance of winning, seeing all the cards. Asked between turns.

        The critic only ever learned to judge for the player about to move, so it is
        asked once per player as if the turn were theirs, and the answers are scaled
        to add up to one.
        """
        n, chances = len(self.table), []
        for q in range(n):
            if not g.cards_held(self.state, q):
                chances.append(0.0)
                continue
            view = self.state.copy()
            view[g.TURN] = view[g.ACTOR] = q
            obs, hidden = np.zeros(OBS_SIZE, np.float32), np.zeros(HIDDEN_SIZE, np.float32)
            observe(view, q, obs)
            observe_hidden(view, q, hidden)
            chances.append(0.01 + float(self.critic.win_chance(obs, hidden, n)[0]))
        return [c / sum(chances) for c in chances]

    def apply(self, a):
        """Play one action and describe what everyone at the table saw."""
        s, before = self.state, self.state.copy()
        phase, p, turn, kind = before[g.PHASE], self.actor, int(before[g.TURN]), before[g.KIND]
        verb, target, role = g.describe(a, p, before[g.N])
        if phase == g.P_TURN:
            said = int(g.KIND_ROLE[KIND_VERBS.index(verb)])
        else:
            said = role if verb == "block" else g.NONE
        bluff = None if said == g.NONE else not before[g.HAND + p * 5 + said]
        self._remember(a, bluff)
        g.step(s, a)
        now, s[g.TURNS] = int(s[g.TURNS]), before[g.TURNS]  # log it under the turn it belongs to
        refund = 0

        if phase == g.P_TURN:
            kind = KIND_VERBS.index(verb)
            claim = int(g.KIND_ROLE[kind])
            self._note("act", p, verb=verb, target=None if target is None else int(target), role=claim if claim >= 0 else None, bluff=bluff)
        elif phase == g.P_BLOCK and a != g.PASS:
            self._note("block", p, role=role, verb=KIND_VERBS[kind], bluff=bluff)
        elif a == g.CHALLENGE:
            on_action = phase == g.P_CHALLENGE
            claimant = turn if on_action else int(before[g.BLOCKER])
            claim = int(g.KIND_ROLE[kind] if on_action else before[g.BLOCK_ROLE])
            honest = before[g.HAND + claimant * 5 + claim] > 0
            self._note("challenge", p, against=claimant, role=claim, honest=bool(honest))
            if on_action and not honest and g.KIND_COST[kind]:
                refund = int(g.KIND_COST[kind])
                self._note("refund", turn, amount=refund)
        elif phase == g.P_CHALLENGE_BLOCK and s[g.PHASE] != g.P_CHALLENGE_BLOCK:
            self._note("blocked", int(before[g.BLOCKER]), verb=KIND_VERBS[kind], against=turn)

        for q in range(before[g.N]):
            for r in range(g.N_ROLES):
                for _ in range(s[g.DEAD + q * 5 + r] - before[g.DEAD + q * 5 + r]):
                    self._note("lose", q, role=r)
            if g.cards_held(before, q) > 0 and g.cards_held(s, q) == 0:
                self._note("out", q)

        paid = g.KIND_COST[kind] if phase == g.P_TURN else 0
        gained = int(s[g.COINS + turn] - before[g.COINS + turn] + paid - refund)
        if gained > 0:
            source = int(before[g.TARGET]) if kind == g.K_STEAL else None
            self._note("gain", turn, amount=gained, source=source)
        if s[g.PHASE] == g.P_EXCHANGE and phase != g.P_EXCHANGE:
            self._note("draw", turn)
        if phase == g.P_EXCHANGE and s[g.TO_RETURN] == 0:
            self._note("exchanged", p)

        if s[g.PHASE] == g.P_OVER:
            self.phase = "over"
            self.last_winner = self.table[int(s[g.WINNER])]
            self.chance = [float(q == s[g.WINNER]) for q in range(len(self.table))]
            self._note("win", int(s[g.WINNER]))
        elif s[g.PHASE] == g.P_TURN and self.critic is not None:
            self.chance = self._judge()
            self.secrets[-1]["chance"] = [round(c, 3) for c in self.chance]
        s[g.TURNS] = now
        same_question = s[g.PHASE] == phase and s[g.TURNS] == before[g.TURNS] and phase in (
            g.P_CHALLENGE, g.P_BLOCK, g.P_CHALLENGE_BLOCK,
        )
        if not same_question:
            self.window += 1
            self.replies.clear()

    # --- What each person sees ---------------------------------------------
    def view(self, member):
        """Everything `member` may know, and nothing else."""
        s, playing = self.state, self.phase != "lobby"
        seat = self.table.index(member) if playing and member in self.table else None
        waiting = self.waiting()
        out = {
            "code": self.code, "phase": self.phase, "you": seat, "window": self.window,
            "host": member is self.host, "advice": self.advice,
            "canAdvise": len(self.humans) == 1, "speed": self.speed, "pace": SPEEDS[self.speed], "game": self.game,
            "members": [{"name": m.name, "bot": m.bot, "here": m.bot or m.connections > 0, "me": m is member} for m in self.members],
            "log": self.log, "players": [], "prompt": None, "waiting": [], "pending": None,
        }
        if not playing:
            return out

        for p, m in enumerate(self.table):
            hand = [r for r in range(5) for _ in range(s[g.HAND + p * 5 + r])]
            out["players"].append({
                "name": m.name, "bot": m.bot, "away": m.away, "coins": int(s[g.COINS + p]),
                "held": len(hand),
                "lost": [r for r in range(5) for _ in range(s[g.DEAD + p * 5 + r])],
                "hand": hand if p == seat or self.phase == "over" else None,
            })
        out["deck"] = int(sum(s[g.DECK : g.DECK + 5]))
        if self.phase == "over":
            out["winner"] = int(s[g.WINNER])
            out["review"] = self.review()
            return out
        out["canSkip"] = not self.people_left()

        blocker, target = int(s[g.BLOCKER]), int(s[g.TARGET])
        out["turn"] = int(s[g.TURN])
        out["pending"] = {
            "phase": ("turn", "challenge", "block", "challenge_block", "lose", "exchange")[s[g.PHASE]],
            "actor": self.actor, "target": target if target >= 0 else None,
            "verb": KIND_VERBS[s[g.KIND]] if s[g.KIND] >= 0 else None,
            "role": int(g.KIND_ROLE[s[g.KIND]]) if s[g.KIND] >= 0 and g.KIND_ROLE[s[g.KIND]] >= 0 else None,
            "blocker": blocker if blocker >= 0 else None,
            "blockRole": int(s[g.BLOCK_ROLE]) if blocker >= 0 else None,
            "toReturn": int(s[g.TO_RETURN]),
        }
        # Say who has yet to answer, never what the others answered.
        out["waiting"] = [p for p in waiting if p not in self.replies]
        if seat in out["waiting"] and not member.away:
            probs = self.policy_probs(seat) if self.advice else None
            out["prompt"] = {"actions": []}
            for a in np.flatnonzero(self._legal()):
                verb, to, role = g.describe(int(a), seat, s[g.N])
                option = {"id": int(a), "verb": verb, "target": None if to is None else int(to), "role": role}
                if probs is not None:
                    option["advice"] = round(float(probs[a]), 3)
                out["prompt"]["actions"].append(option)
        return out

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
            "deal": self.deal, "stats": stats, "moves": self.moves, "judged": self.critic is not None,
            "bluff": [x["bluff"] for x in self.secrets], "chance": [x["chance"] for x in self.secrets],
        }
