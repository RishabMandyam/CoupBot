"""Training and playing must agree about what the bot sees, or skill is lost on the way."""

import subprocess
import sys

import numpy as np

from coupbot import engine as g
from coupbot import scripted
from coupbot.features import OBS_SIZE, observe
from coupbot.vecenv import VecCoup


def play_on(env, steps):
    crowd = np.broadcast_to(scripted.PRESETS[scripted.HUSTLER], (env.n_envs, 3)).copy()
    actions = np.zeros(env.n_envs, np.int64)
    for _ in range(steps):
        _, _, mask = env.view()
        scripted.act_batch(np.ones(env.n_envs, bool), crowd, env.states, mask, actions)
        env.step(actions)


def test_training_sees_exactly_what_the_server_sees():
    env = VecCoup(400, seed=0)
    seen = np.zeros(OBS_SIZE, bool)
    for _ in range(20):
        play_on(env, 7)
        batch, _, masks = env.view()
        for e, s in enumerate(env.states):
            one, mask = np.zeros(OBS_SIZE, np.float32), np.zeros(g.N_ACTIONS, np.bool_)
            observe(s, s[g.ACTOR], one)
            g.legal_mask(s, mask)
            np.testing.assert_array_equal(batch[e], one)
            np.testing.assert_array_equal(masks[e], mask)
        seen |= (batch != 0).any(0)
    assert seen.mean() > 0.9
    assert env.states[:, g.PROVEN : g.RETURNED].any()  # habits really are recorded


def test_every_table_size_gets_equal_practice():
    env = VecCoup(1000, 2, 6, seed=0)
    play_on(env, 300)
    assert list(np.bincount(env.n_players)[2:]) == [200] * 5


def test_waiting_for_the_turn_limit_pays_nobody():
    env = VecCoup(5, 2, 6, seed=0)
    env.states[:, g.TURNS] = g.MAX_TURNS - 1
    sizes = env.n_players.copy()
    rewards, done = env.step(np.zeros(5, np.int64))  # everyone takes income
    assert done.all()
    for n, row in zip(sizes, rewards):
        np.testing.assert_allclose(row[:n], -1 / (n - 1), rtol=1e-6)


def test_compiled_code_is_tied_to_the_source():
    """An edit anywhere in the package must not leave old rules running elsewhere."""
    show = "import coupbot.engine, numba; print(numba.config.CACHE_DIR)"
    where = subprocess.run([sys.executable, "-c", show], capture_output=True, text=True, check=True).stdout.strip()
    from numba import config

    assert where == config.CACHE_DIR and "numba-" in where
