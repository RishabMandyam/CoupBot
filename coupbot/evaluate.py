"""Measure how strong a policy is by playing it against known opponents.

    python -m coupbot.evaluate models/coupbot.npz
    python -m coupbot.evaluate models/coupbot.npz --versus runs/old/policy.npz

One seat goes to the policy being tested and every other seat to the opponent, so
a player of equal strength would win 1/n of n-player games.
"""

import argparse

import numpy as np

from .games import game_of
from .model import NumpyPolicy, sample, trim


def win_rate(policy, opponent, n_players, games=4000, seed=0):
    """Win rate of `policy` in one seat against copies of `opponent` in the rest.

    `opponent` is a NumpyPolicy or the index of a preset in scripted.py.
    """
    game, rng = game_of(policy), np.random.default_rng(seed)
    scripted = game.scripted
    n_envs = 500
    per_env = -(-games // n_envs)
    env = game.Env(n_envs, n_players, n_players, seed)
    seat = np.arange(n_envs) % n_players  # where the tested policy sits
    played, won = np.zeros(n_envs, int), np.zeros(n_envs, int)
    actions = np.zeros(n_envs, dtype=np.int64)
    # Every table plays the same number of games. Counting whatever finishes
    # first would favour quick games and skew the result.
    while (played < per_env).any():
        obs, _, mask = env.view()
        mine = env.actor == seat
        actions[mine] = sample(trim(policy.probs(obs[mine], mask[mine])), rng)
        if isinstance(opponent, NumpyPolicy):
            if not mine.all():
                actions[~mine] = sample(trim(opponent.probs(obs[~mine], mask[~mine])), rng)
        else:
            crowd = np.broadcast_to(scripted.PRESETS[opponent], (n_envs, 3)).copy()
            scripted.act_batch(~mine, crowd, env.states, mask, actions)
        rewards, done = env.step(actions)
        counts = done & (played < per_env)
        won += counts & (rewards[np.arange(n_envs), seat] > 0)
        played += counts
    return won.sum() / played.sum()


def report(policy, versus=None, games=4000):
    opponents = [(name, preset) for preset, name in enumerate(game_of(policy).scripted.NAMES)]
    if versus is not None:
        opponents = [("other", versus)]
    print(f"{'players':>12}" + "".join(f"{n:>9}" for n in range(2, 7)))
    print(f"{'even odds':>12}" + "".join(f"{1 / n:9.1%}" for n in range(2, 7)))
    for name, opponent in opponents:
        rates = [win_rate(policy, opponent, n, games) for n in range(2, 7)]
        print(f"{name:>12}" + "".join(f"{r:9.1%}" for r in rates))


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("policy")
    parser.add_argument("--versus", help="another exported policy, instead of the scripted ones")
    parser.add_argument("--games", type=int, default=4000)
    args = parser.parse_args()
    versus = NumpyPolicy.load(args.versus) if args.versus else None
    report(NumpyPolicy.load(args.policy), versus, args.games)
