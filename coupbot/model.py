"""The two networks, and a NumPy copy of the policy for playing without PyTorch."""

from pathlib import Path

import numpy as np

from .engine import N_ACTIONS
from .features import HIDDEN_SIZE, OBS_SIZE

CLASSIC_SIZES = (OBS_SIZE, HIDDEN_SIZE, N_ACTIONS)

try:
    import torch
    from torch import nn
except ImportError:  # the game server only needs NumPy
    torch = None

if torch is not None:

    def _mlp(n_in, width, depth, n_out, out_gain):
        layers = []
        for i in range(depth):
            layers += [nn.Linear(n_in if i == 0 else width, width), nn.ReLU()]
        layers.append(nn.Linear(width, n_out))
        for layer in layers[:-1]:
            if isinstance(layer, nn.Linear):
                nn.init.orthogonal_(layer.weight, np.sqrt(2))
                nn.init.zeros_(layer.bias)
        nn.init.orthogonal_(layers[-1].weight, out_gain)
        nn.init.zeros_(layers[-1].bias)
        return nn.Sequential(*layers)

    class Policy(nn.Module):
        """The bot itself: what I can see -> how much I like each action."""

        def __init__(self, width=384, depth=3, sizes=CLASSIC_SIZES):
            super().__init__()
            self.net = _mlp(sizes[0], width, depth, sizes[2], 0.01)

        def forward(self, obs, mask):
            """Log-probabilities over actions, with illegal ones ruled out."""
            return torch.log_softmax(self.net(obs).masked_fill(~mask, -1e9), dim=-1)

    class Critic(nn.Module):
        """Training-only judge: everyone's cards -> how well this will end for me."""

        def __init__(self, width=384, depth=3, sizes=CLASSIC_SIZES):
            super().__init__()
            self.net = _mlp(sizes[0] + sizes[1], width, depth, 1, 1.0)

        def forward(self, obs, hidden):
            return self.net(torch.cat([obs, hidden], dim=-1)).squeeze(-1)


def _weights(policy):
    linear = [m for m in policy.net if hasattr(m, "weight")]
    to_numpy = lambda t: t.detach().cpu().numpy().astype(np.float32)
    return [(to_numpy(m.weight), to_numpy(m.bias)) for m in linear]


def save(network, path):
    """Export either network's weights to a plain .npz that NumPy can run."""
    arrays = {}
    for i, (w, b) in enumerate(_weights(network)):
        arrays[f"w{i}"], arrays[f"b{i}"] = w, b
    np.savez_compressed(path, **arrays)


def critic_path(policy_path):
    """Where the critic that belongs to a saved policy lives."""
    path = Path(policy_path)
    return path.with_name(path.stem + "-critic.npz")


def _load(cls, path):
    layers = NumpyPolicy.load(path).layers
    # The weights tell us how big everything was. (A critic's input already
    # includes the hidden cards, hence the 0.)
    sizes = (layers[0][0].shape[1], 0, layers[-1][0].shape[0])
    network = cls(width=layers[0][0].shape[0], depth=len(layers) - 1, sizes=sizes)
    linear = [m for m in network.net if hasattr(m, "weight")]
    with torch.no_grad():
        for m, (w, b) in zip(linear, layers):
            m.weight.copy_(torch.from_numpy(w))
            m.bias.copy_(torch.from_numpy(b))
    return network


def load_policy(path):
    """Load an exported policy back into PyTorch."""
    return _load(Policy, path)


def load_critic(path):
    return _load(Critic, path)


class NumpyPolicy:
    """The trained policy as a few matrix multiplications."""

    def __init__(self, layers):
        self.layers = layers

    @classmethod
    def load(cls, path):
        data = np.load(path)
        return cls([(data[f"w{i}"], data[f"b{i}"]) for i in range(len(data.files) // 2)])

    @classmethod
    def from_torch(cls, policy):
        return cls(_weights(policy))

    def forward(self, x):
        x = np.atleast_2d(x)
        for i, (w, b) in enumerate(self.layers):
            x = x @ w.T + b
            if i < len(self.layers) - 1:
                np.maximum(x, 0, out=x)
        return x

    def probs(self, obs, mask):
        x = self.forward(obs)
        x = np.where(np.atleast_2d(mask), x, -np.inf)
        x = np.exp(x - x.max(axis=1, keepdims=True))
        return x / x.sum(axis=1, keepdims=True)


class NumpyCritic(NumpyPolicy):
    """The critic, for looking back at a finished game. It sees everyone's cards."""

    def win_chance(self, obs, hidden, n_players):
        value = self.forward(np.concatenate([np.atleast_2d(obs), np.atleast_2d(hidden)], axis=1))[:, 0]
        loss = -1 / (n_players - 1)  # turn the reward scale back into a probability
        return np.clip((value - loss) / (1 - loss), 0, 1)


def trim(probs, floor=0.02):
    """Drop actions the policy almost never takes, then renormalise.

    Training keeps every action slightly alive so the bot goes on exploring. At
    the table those leftovers are just occasional blunders.
    """
    kept = np.where(probs >= floor, probs, 0.0)
    return kept / kept.sum(axis=-1, keepdims=True)


def sample(probs, rng):
    """Draw one action per row."""
    cumulative = probs.cumsum(axis=1)
    pick = (cumulative < rng.random((len(probs), 1)) * cumulative[:, -1:]).sum(axis=1)
    return np.minimum(pick, probs.shape[1] - 1)
