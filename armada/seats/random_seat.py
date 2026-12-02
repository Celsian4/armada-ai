"""A seat that picks uniformly among the options."""

from __future__ import annotations

import random
from collections.abc import Hashable

from armada.engine.observation import Observation
from armada.engine.steps import Decision


class RandomSeat:
    def __init__(self, seed: int) -> None:
        self.rng = random.Random(seed)

    def choose(self, obs: Observation, decision: Decision) -> Hashable:
        return self.rng.choice(decision.options).payload


def factory(seed: int, player: int) -> RandomSeat:
    """Registry entry point; same seeding as the runner's ``--seats random``."""
    return RandomSeat(seed * 2 + player)
