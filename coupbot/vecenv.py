"""Many games of Coup at once, stepped together.

Neural networks are efficient on batches and wasteful one input at a time, so
training plays thousands of games side by side: ask the network for every game's
next move in one go, apply them all, repeat. Finished games restart immediately.

Every table keeps its number of players for good. Drawing a new number for each
game sounds just as fair but is not: games with more players last far longer, so
they would crowd out the short two-player ones.
"""

import numpy as np

from . import engine as g
from .engine import njit
from .features import HIDDEN_SIZE, OBS_SIZE, observe, observe_hidden


@njit(cache=True)
def _reset(states, env, min_players, max_players):
    n = min_players + env % (max_players - min_players + 1)
    g.new_game(states[env], n, np.random.randint(0, n))


@njit(cache=True)
def _reset_all(states, min_players, max_players):
    for e in range(len(states)):
        _reset(states, e, min_players, max_players)


@njit(cache=True)
def _view(states, obs, hidden, mask):
    for e in range(len(states)):
        p = states[e, g.ACTOR]
        observe(states[e], p, obs[e])
        observe_hidden(states[e], p, hidden[e])
        g.legal_mask(states[e], mask[e])


@njit(cache=True)
def _view_seat(states, seat, obs, hidden):
    for e in range(len(states)):
        p = seat % states[e, g.N]
        observe(states[e], p, obs[e])
        observe_hidden(states[e], p, hidden[e])


@njit(cache=True)
def _step(states, actions, rewards, done, min_players, max_players):
    rewards[:] = 0.0
    for e in range(len(states)):
        s = states[e]
        g.step(s, actions[e])
        done[e] = s[g.PHASE] == g.P_OVER
        if done[e]:
            # The winner takes 1, paid for evenly by the losers. If the turn limit ended
            # the game, everyone loses: when the leader on coins still got the prize,
            # big tables learned to steal in circles and wait for the clock.
            finished = g.players_alive(s) == 1
            for p in range(s[g.N]):
                won = finished and p == s[g.WINNER]
                rewards[e, p] = 1.0 if won else -1.0 / (s[g.N] - 1)
            _reset(states, e, min_players, max_players)


class VecCoup:
    rules, sizes = g, (OBS_SIZE, HIDDEN_SIZE)
    loops = (_reset_all, _view, _view_seat, _step)  # the expansion brings its own

    def __init__(self, n_envs, min_players=2, max_players=6, seed=0):
        self.n_envs, self.min_players, self.max_players = n_envs, min_players, max_players
        self.states = np.zeros((n_envs, self.rules.STATE_SIZE), dtype=np.int16)
        self.obs = np.zeros((n_envs, self.sizes[0]), dtype=np.float32)
        self.hidden = np.zeros((n_envs, self.sizes[1]), dtype=np.float32)
        self.mask = np.zeros((n_envs, self.rules.N_ACTIONS), dtype=np.bool_)
        self.rewards = np.zeros((n_envs, g.MAX_PLAYERS), dtype=np.float32)
        self.done = np.zeros(n_envs, dtype=np.bool_)
        g.seed(seed)
        self.loops[0](self.states, min_players, max_players)

    @property
    def actor(self):
        return self.states[:, g.ACTOR]

    @property
    def n_players(self):
        return self.states[:, g.N]

    def view(self):
        """The acting player's observation, the hidden cards, and legal moves."""
        self.loops[1](self.states, self.obs, self.hidden, self.mask)
        return self.obs, self.hidden, self.mask

    def view_seat(self, seat):
        """The same, but through the eyes of a fixed seat."""
        obs, hidden = np.zeros_like(self.obs), np.zeros_like(self.hidden)
        self.loops[2](self.states, seat, obs, hidden)
        return obs, hidden

    def step(self, actions):
        """Apply one action per game. Returns per-seat rewards and done flags."""
        self.loops[3](self.states, actions, self.rewards, self.done, self.min_players, self.max_players)
        return self.rewards, self.done
