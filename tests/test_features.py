"""The bot must not be able to cheat."""

import numpy as np

from coupbot import engine as g
from coupbot import scripted
from coupbot.features import OBS_SIZE, observe


def scramble_hidden(s, viewer, rng):
    """Re-deal every card `viewer` cannot see: rivals' hands and the deck."""
    t = s.copy()
    n, others = s[g.N], [p for p in range(s[g.N]) if p != viewer]
    counts = {p: int(g.cards_held(s, p)) for p in others}
    pool = np.repeat(np.arange(5), s[g.DECK : g.DECK + 5])
    for p in others:
        pool = np.concatenate([pool, np.repeat(np.arange(5), s[g.HAND + p * 5 : g.HAND + p * 5 + 5])])
        # What others privately put back in the deck is secret as well.
        t[g.RETURNED + p * 5 : g.RETURNED + p * 5 + 5] = rng.integers(0, 3, 5)
    rng.shuffle(pool)
    for p in others:
        mine, pool = pool[: counts[p]], pool[counts[p] :]
        t[g.HAND + p * 5 : g.HAND + p * 5 + 5] = np.bincount(mine, minlength=5)
    t[g.DECK : g.DECK + 5] = np.bincount(pool, minlength=5)
    return t


def test_observation_reveals_nothing_hidden():
    rng = np.random.default_rng(0)
    g.seed(0)
    a, b = np.zeros(OBS_SIZE, np.float32), np.zeros(OBS_SIZE, np.float32)
    s = np.zeros(g.STATE_SIZE, np.int16)
    mask = np.zeros(g.N_ACTIONS, np.bool_)
    changed = 0
    for game in range(150):
        n = 2 + game % 5
        g.new_game(s, n, 0)
        while s[g.PHASE] != g.P_OVER:
            for viewer in range(n):
                t = scramble_hidden(s, viewer, rng)
                changed += not np.array_equal(s, t)
                observe(s, viewer, a)
                observe(t, viewer, b)
                np.testing.assert_array_equal(a, b)
            g.legal_mask(s, mask)
            g.step(s, scripted.act(scripted.PRESETS[scripted.HUSTLER], s, mask))
    assert changed > 1000  # the scrambling really did something


def test_observation_is_bounded_and_uses_its_whole_width():
    g.seed(1)
    s = np.zeros(g.STATE_SIZE, np.int16)
    mask = np.zeros(g.N_ACTIONS, np.bool_)
    out = np.zeros(OBS_SIZE, np.float32)
    used = np.zeros(OBS_SIZE, bool)
    for game in range(1500):
        g.new_game(s, 2 + game % 5, 0)
        while s[g.PHASE] != g.P_OVER:
            observe(s, s[g.ACTOR], out)
            assert out.min() >= 0 and out.max() <= 1.5
            used |= out != 0
            g.legal_mask(s, mask)
            g.step(s, scripted.act(scripted.PRESETS[1 + game % 3], s, mask))
    assert used.mean() > 0.9
