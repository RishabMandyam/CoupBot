"""The two networks, and a NumPy copy of the policy for playing without PyTorch."""

import numpy as np

from .engine import N_ACTIONS
from .features import HIDDEN_SIZE, OBS_SIZE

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

        def __init__(self, width=384, depth=3):
            super().__init__()
            self.width, self.depth = width, depth
            self.net = _mlp(OBS_SIZE, width, depth, N_ACTIONS, 0.01)

        def forward(self, obs, mask):
            """Log-probabilities over actions, with illegal ones ruled out."""
            return torch.log_softmax(self.net(obs).masked_fill(~mask, -1e9), dim=-1)

    class Critic(nn.Module):
        """Training-only judge: everyone's cards -> how well this will end for me."""

        def __init__(self, width=384, depth=3):
            super().__init__()
            self.net = _mlp(OBS_SIZE + HIDDEN_SIZE, width, depth, 1, 1.0)

        def forward(self, obs, hidden):
            return self.net(torch.cat([obs, hidden], dim=-1)).squeeze(-1)


def _weights(policy):
    linear = [m for m in policy.net if hasattr(m, "weight")]
    to_numpy = lambda t: t.detach().cpu().numpy().astype(np.float32)
    return [(to_numpy(m.weight), to_numpy(m.bias)) for m in linear]


def save_policy(policy, path):
    """Export weights to a plain .npz that NumpyPolicy can run."""
    arrays = {}
    for i, (w, b) in enumerate(_weights(policy)):
        arrays[f"w{i}"], arrays[f"b{i}"] = w, b
    np.savez_compressed(path, **arrays)


def load_policy(path):
    """Load an exported .npz back into a PyTorch Policy."""
    layers = NumpyPolicy.load(path).layers
    policy = Policy(width=layers[0][0].shape[0], depth=len(layers) - 1)
    linear = [m for m in policy.net if hasattr(m, "weight")]
    with torch.no_grad():
        for m, (w, b) in zip(linear, layers):
            m.weight.copy_(torch.from_numpy(w))
            m.bias.copy_(torch.from_numpy(b))
    return policy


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

    def probs(self, obs, mask):
        x = np.atleast_2d(obs)
        for i, (w, b) in enumerate(self.layers):
            x = x @ w.T + b
            if i < len(self.layers) - 1:
                np.maximum(x, 0, out=x)
        x = np.where(np.atleast_2d(mask), x, -np.inf)
        x = np.exp(x - x.max(axis=1, keepdims=True))
        return x / x.sum(axis=1, keepdims=True)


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
