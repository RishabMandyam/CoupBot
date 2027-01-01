"""The two games this project plays, and what the shared code needs to know about each.

Training, evaluation and the web server work on either one. They ask a `Game` for
the rules, the observations and so on instead of importing them directly.
"""

from dataclasses import dataclass
from types import ModuleType

from . import engine, features, scripted, vecenv
from .expansion import engine as x_engine
from .expansion import features as x_features
from .expansion import scripted as x_scripted
from .expansion import vecenv as x_vecenv


@dataclass(frozen=True)
class Game:
    name: str
    rules: ModuleType  # the state machine: legal_mask, step, describe, ...
    features: ModuleType  # observe, observe_hidden and their sizes
    scripted: ModuleType  # hand-written opponents
    Env: type  # many games stepped together

    @property
    def sizes(self):
        """What the networks read and write: (observation, hidden cards, actions)."""
        return self.features.OBS_SIZE, self.features.HIDDEN_SIZE, self.rules.N_ACTIONS


CLASSIC = Game("classic", engine, features, scripted, vecenv.VecCoup)
EXPANSION = Game("expansion", x_engine, x_features, x_scripted, x_vecenv.VecExpansion)
GAMES = {game.name: game for game in (CLASSIC, EXPANSION)}


def game_of(policy):
    """Which game a saved policy plays. The size of its input gives it away."""
    return next(game for game in GAMES.values() if game.features.OBS_SIZE == policy.layers[0][0].shape[1])
