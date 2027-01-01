"""Teach a policy to play Coup by having it play itself (PPO self-play).

    python -m coupbot.train --name main --millions 300

The same loop measures how beatable a finished bot is. Freeze the bot, then train
a fresh policy whose only goal is to beat it (an "exploiter"):

    python -m coupbot.train --name exploiter --against models/coupbot.npz --players 2 2

docs/how-it-learns.md walks through this file idea by idea.
"""

import argparse
import copy
import csv
import time
from pathlib import Path

import numpy as np
import torch

from .engine import MAX_PLAYERS, njit
from .evaluate import win_rate
from .games import GAMES
from .model import Critic, NumpyPolicy, Policy, critic_path, load_critic, load_policy, sample, save, trim


@njit(cache=True)
def advantages(values, rewards, cost, done, actor, mine, next_value, lam, adv):
    """Generalised advantage estimation, tracked separately for every seat.

    "Advantage" is how much better things turned out than the critic expected. In
    a multiplayer game my next state is not the next row of the data: it is my
    next turn to decide, several opponents' moves later. So we walk backwards in
    time and remember, for each seat, the value and advantage at its next move.
    """
    steps, n_envs = values.shape
    for e in range(n_envs):
        value = next_value[e].copy()
        carry = np.zeros(MAX_PLAYERS)
        for t in range(steps - 1, -1, -1):
            if done[t, e]:
                value[:] = rewards[t, e]  # the game ended: the outcome is known
                carry[:] = 0.0
            if mine[t, e]:
                p = actor[t, e]
                surprise = value[p] - cost[t, e] - values[t, e]
                carry[p] = surprise + lam * carry[p]
                adv[t, e] = carry[p]
                value[p] = values[t, e]


class Rollout:
    """Storage for one batch of experience."""

    def __init__(self, steps, n_envs, sizes):
        shape = (steps, n_envs)
        self.obs = np.zeros((*shape, sizes[0]), np.float32)
        self.hidden = np.zeros((*shape, sizes[1]), np.float32)
        self.mask = np.zeros((*shape, sizes[2]), np.bool_)
        self.action = np.zeros(shape, np.int64)
        self.logp = np.zeros(shape, np.float32)
        self.value = np.zeros(shape, np.float32)
        self.reward = np.zeros((*shape, MAX_PLAYERS), np.float32)
        self.cost = np.zeros(shape, np.float32)
        self.done = np.zeros(shape, np.bool_)
        self.turns = np.zeros(shape, np.int64)
        self.actor = np.zeros(shape, np.int64)
        self.mine = np.ones(shape, np.bool_)
        self.players = np.zeros(shape, np.float32)
        self.adv = np.zeros(shape, np.float32)


# Who sits in a seat during training.
LEARNER, SCRIPTED, FROZEN = 0, 1, 2


class Trainer:
    def __init__(self, args):
        self.args = args
        self.game = GAMES[args.game]
        self.device = "mps" if torch.backends.mps.is_available() else "cuda" if torch.cuda.is_available() else "cpu"
        torch.manual_seed(args.seed)
        self.rng = np.random.default_rng(args.seed)
        self.env = self.game.Env(args.envs, *args.players, seed=args.seed)
        self.policy = Policy(args.width, args.depth, self.game.sizes).to(self.device)
        self.critic = Critic(args.width, args.depth, self.game.sizes).to(self.device)
        self.warmup = 0
        if args.resume:
            self.policy = load_policy(args.resume).to(self.device)
            if critic_path(args.resume).exists() and not args.against:
                self.critic = load_critic(critic_path(args.resume)).to(self.device)
            else:
                self.warmup = 25  # let a brand-new critic settle before trusting its advice
        self.average = copy.deepcopy(self.policy)
        self.opponent = load_policy(args.against).to(self.device) if args.against else None
        self.params = [*self.policy.parameters(), *self.critic.parameters()]
        self.optimizer = torch.optim.Adam(self.params, lr=args.lr, eps=1e-5)
        self.data = Rollout(args.steps, args.envs, self.game.sizes)
        self.updates = 0
        self.rivals = [load_policy(p).to(self.device) for p in args.rivals]  # e.g. exploiters
        self.past = []  # earlier versions of the policy, for variety
        self.seats = np.zeros((args.envs, MAX_PLAYERS), np.int64)
        self.crowd = np.zeros((args.envs, MAX_PLAYERS, 3))
        self.invite(np.ones(args.envs, np.bool_))

    def invite(self, tables):
        """Decide who plays at tables that are about to start a new game.

        Most tables are pure self-play. At the rest some seats go to a frozen
        earlier version of the bot, or to scripted players with random
        personalities, so it cannot come to rely on everyone thinking alike.
        """
        rows = np.flatnonzero(tables)
        if self.opponent is not None:  # measuring how beatable a finished bot is
            self.seats[rows] = FROZEN
            self.seats[rows, 0] = LEARNER
            return
        kind = self.rng.random(len(rows))
        guest = np.where(kind < self.args.crowd, SCRIPTED, FROZEN if self.rivals or self.past else LEARNER)
        mixed = kind < self.args.crowd + self.args.old_selves
        taken = mixed[:, None] & (self.rng.random((len(rows), MAX_PLAYERS)) < 0.65)
        taken[np.arange(len(rows)), self.rng.integers(self.env.n_players[rows])] = False  # keep a learner
        self.seats[rows] = np.where(taken, guest[:, None], LEARNER)
        self.crowd[rows] = self.game.scripted.random_personalities(len(rows) * MAX_PLAYERS, self.rng).reshape(-1, MAX_PLAYERS, 3)

    def tensor(self, x):
        return torch.from_numpy(x).to(self.device)

    @torch.no_grad()
    def collect(self):
        """Play `steps` decisions at every table, writing everything down."""
        d, env, rows = self.data, self.env, np.arange(self.args.envs)
        rules, scripted = self.game.rules, self.game.scripted
        pool = [self.opponent] if self.opponent else self.rivals + self.past
        frozen = pool[self.rng.integers(len(pool))] if pool else None
        for t in range(self.args.steps):
            obs, hidden, mask = env.view()
            d.obs[t], d.hidden[t], d.mask[t] = obs, hidden, mask
            d.actor[t], d.players[t] = env.actor, env.n_players
            obs_t, mask_t = self.tensor(d.obs[t]), self.tensor(d.mask[t])
            logp = self.policy(obs_t, mask_t).cpu().numpy()
            action = sample(np.exp(logp), self.rng)
            d.logp[t] = logp[rows, action]
            seated = self.seats[rows, d.actor[t]]
            d.mine[t] = seated == LEARNER
            if frozen is not None:
                probs = trim(np.exp(frozen(obs_t, mask_t).cpu().numpy()))
                action = np.where(seated == FROZEN, sample(probs, self.rng), action)
            scripted.act_batch(seated == SCRIPTED, self.crowd[rows, d.actor[t]], env.states, mask, action)
            d.action[t] = action
            # A whisper of a cost for each turn taken. Without it, three-player games
            # froze: striking first helps the third player most, so nobody did.
            d.cost[t] = self.args.turn_cost * (env.states[:, rules.PHASE] == rules.P_TURN)
            d.turns[t] = env.states[:, rules.TURNS]
            d.reward[t], d.done[t] = env.step(action)
            self.invite(d.done[t])

        # The critic only judges, it never plays, so it can look at everything
        # afterwards in a few big batches.
        for t in range(0, self.args.steps, 8):
            obs, hidden = self.tensor(d.obs[t : t + 8]), self.tensor(d.hidden[t : t + 8])
            d.value[t : t + 8] = self.critic(obs, hidden).cpu().numpy()
        # Games still running: ask the critic how each seat is doing right now.
        next_value = np.zeros((self.args.envs, MAX_PLAYERS))
        for seat in range(self.args.players[1]):
            obs, hidden = env.view_seat(seat)
            next_value[:, seat] = self.critic(self.tensor(obs), self.tensor(hidden)).cpu().numpy()
        advantages(d.value, d.reward, d.cost, d.done, d.actor, d.mine, next_value, self.args.lam, d.adv)

    def learn(self, entropy_weight):
        """Improve both networks using the batch just collected."""
        d, args = self.data, self.args
        keep = np.flatnonzero(d.mine.ravel())
        flat = lambda x: self.tensor(x.reshape(-1, *x.shape[2:])[keep])
        obs, hidden, mask, action = flat(d.obs), flat(d.hidden), flat(d.mask), flat(d.action)
        old_logp, adv, target = flat(d.logp), flat(d.adv), flat(d.adv + d.value)
        # One decision moves your chances less at a bigger table, so the same bonus
        # would buy far more randomness there. Shrink it to match.
        bonus = entropy_weight * (2 / flat(d.players)) ** 2.5
        learn_policy = self.updates >= self.warmup
        stats = []
        for _ in range(args.epochs):
            order = torch.randperm(len(keep), device=self.device)
            for idx in order.split(args.minibatch):
                logp = self.policy(obs[idx], mask[idx])
                chosen = logp.gather(1, action[idx, None]).squeeze(1)
                ratio = (chosen - old_logp[idx]).exp()

                # Do more of what beat expectations, but stop pushing once an
                # action's probability has moved 20%: the data came from the old
                # policy and says little about a very different one.
                a = adv[idx]
                clipped = ratio.clamp(1 - args.clip, 1 + args.clip)
                policy_loss = -torch.min(ratio * a, clipped * a).mean()

                # Pay for unpredictability. In a bluffing game this is what keeps
                # the policy near an equilibrium instead of chasing its own tail.
                entropy = -(logp.exp() * logp.clamp(min=-20)).sum(1)

                value_loss = (self.critic(obs[idx], hidden[idx]) - target[idx]).pow(2).mean()
                loss = 0.5 * value_loss
                if learn_policy:
                    loss = loss + policy_loss - (bonus[idx] * entropy).mean()

                self.optimizer.zero_grad(set_to_none=True)
                loss.backward()
                torch.nn.utils.clip_grad_norm_(self.params, 0.5)
                self.optimizer.step()
                stats.append(torch.stack([entropy.mean(), value_loss, (chosen - old_logp[idx]).pow(2).mean() / 2]).detach())
        # The averaged policy is steadier than any one snapshot. Average over a short
        # window at first, or it would mostly remember its random starting weights.
        self.updates += 1
        blend = max(1 - args.average, 1 / (1 + self.updates / 4))
        with torch.no_grad():
            for slow, fast in zip(self.average.parameters(), self.policy.parameters()):
                slow.lerp_(fast, blend)
        variance = target.var()
        entropy, value_loss, kl = torch.stack(stats).mean(0).tolist()
        return entropy, 1 - value_loss / variance.item(), kl

    def measure(self):
        """Quick strength check of the averaged policy. Returns a dict for the log."""
        policy = NumpyPolicy.from_torch(self.average)
        lo, hi = self.args.players
        if self.args.against:
            bot = NumpyPolicy.load(self.args.against)
            return {f"vs_bot_{n}p": win_rate(policy, bot, n, 4000) for n in range(lo, hi + 1)}
        sizes, scripted = [n for n in (2, 4, 6) if lo <= n <= hi] or [lo], self.game.scripted
        styles = (scripted.HONEST, scripted.HUSTLER, scripted.CALCULATOR)
        return {f"{scripted.NAMES[k]}_{n}p": win_rate(policy, k, n, 2000) for n in sizes for k in styles}

    def save(self, path):
        save(self.average, path)
        save(self.critic, critic_path(path))

    def run(self):
        args = self.args
        out = Path("runs") / args.name
        out.mkdir(parents=True, exist_ok=True)
        log, writer = open(out / "log.csv", "w", newline=""), None
        start, steps, iteration = time.time(), 0, 0
        while (progress := steps / (args.millions * 1e6)) < 1:
            # Explore boldly at first, then settle: both dials shrink over time.
            entropy_weight = args.entropy[0] * (args.entropy[1] / args.entropy[0]) ** progress
            for group in self.optimizer.param_groups:
                group["lr"] = args.lr * (args.lr_end / args.lr) ** progress
            self.collect()
            entropy, explained, kl = self.learn(entropy_weight)
            steps += self.data.mine.sum()
            iteration += 1
            if self.opponent is None and iteration % args.remember_every == 0:
                self.past = [*self.past, copy.deepcopy(self.policy)][-12:]
            if iteration % args.log_every == 0:
                # Look at the largest tables alone: they stall first, and an average
                # over all sizes is mostly quick two-player games, which hides it.
                largest = self.data.turns[self.data.done & (self.data.players == args.players[1])]
                row = {
                    "minutes": (time.time() - start) / 60, "decisions": int(steps),
                    "entropy": entropy, "critic_r2": explained, "kl": kl,
                    "turns": largest.mean(), "stalled": (largest >= self.game.rules.MAX_TURNS - 2).mean(), **self.measure(),
                }
                if writer is None:
                    writer = csv.DictWriter(log, row)
                    writer.writeheader()
                writer.writerow({k: round(v, 5) for k, v in row.items()})
                log.flush()
                print("  ".join(f"{k}={v:.3g}" if k != "decisions" else f"{v / 1e6:.0f}M" for k, v in row.items()), flush=True)
                self.save(out / "policy.npz")
        self.save(out / "policy.npz")
        print(f"saved {out / 'policy.npz'} after {steps / 1e6:.0f}M decisions")


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--game", choices=GAMES, default="classic")
    parser.add_argument("--name", default="main", help="results go to runs/<name>/")
    parser.add_argument("--millions", type=float, default=300, help="decisions to learn from, in millions")
    parser.add_argument("--players", type=int, nargs=2, default=(2, 6), metavar=("MIN", "MAX"))
    parser.add_argument("--against", help="freeze this policy and learn to beat it")
    parser.add_argument("--crowd", type=float, default=0.25, help="share of tables with scripted guests")
    parser.add_argument("--old-selves", type=float, default=0.15, help="share of tables with earlier versions")
    parser.add_argument("--remember-every", type=int, default=100, help="iterations between saved versions")
    parser.add_argument("--rivals", nargs="*", default=[], help="saved policies to invite as guests, such as exploiters")
    parser.add_argument("--resume", help="start from a saved policy (and its critic, if saved)")
    parser.add_argument("--entropy", type=float, nargs=2, default=(0.05, 0.003), metavar=("START", "END"))
    parser.add_argument("--turn-cost", type=float, default=0.005, help="small price per turn, to discourage stalling")
    parser.add_argument("--lr", type=float, default=5e-4)
    parser.add_argument("--lr-end", type=float, default=5e-5)
    parser.add_argument("--clip", type=float, default=0.2)
    parser.add_argument("--lam", type=float, default=0.95)
    parser.add_argument("--epochs", type=int, default=2)
    parser.add_argument("--minibatch", type=int, default=16384)
    parser.add_argument("--envs", type=int, default=4096)
    parser.add_argument("--steps", type=int, default=64)
    parser.add_argument("--width", type=int, default=384)
    parser.add_argument("--depth", type=int, default=3)
    parser.add_argument("--average", type=float, default=0.98, help="how slowly the averaged policy moves")
    parser.add_argument("--log-every", type=int, default=40)
    parser.add_argument("--seed", type=int, default=1)
    Trainer(parser.parse_args()).run()


if __name__ == "__main__":
    main()
