"""Many expansion games at once. The loops mirror `coupbot/vecenv.py`.

They are written out again because Numba compiles a loop together with the rules
it calls, so each game needs its own copy.
"""

import numpy as np

from ..vecenv import VecCoup
from . import engine as g
from .engine import njit
from .features import HIDDEN_SIZE, OBS_SIZE, observe, observe_hidden


@njit(cache=True)
def _reset(states, env, min_players, max_players):
    n = min_players + env % (max_players - min_players + 1)
    # A new cast every game, so one bot learns all twelve combinations.
    g.new_game(states[env], n, np.random.randint(0, n), np.random.randint(0, 3), np.random.randint(0, 4))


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
            finished = g.players_alive(s) == 1  # running out the clock pays nobody
            for p in range(s[g.N]):
                won = finished and p == s[g.WINNER]
                rewards[e, p] = 1.0 if won else -1.0 / (s[g.N] - 1)
            _reset(states, e, min_players, max_players)


class VecExpansion(VecCoup):
    rules, sizes = g, (OBS_SIZE, HIDDEN_SIZE)
    loops = (_reset_all, _view, _view_seat, _step)
