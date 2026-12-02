"""The seat protocol."""

from __future__ import annotations

from collections.abc import Hashable
from typing import Protocol

from armada.engine.observation import Observation
from armada.engine.steps import Decision


class Seat(Protocol):
    def choose(self, obs: Observation, decision: Decision) -> Hashable:
        """The payload of one of ``decision.options``."""
        ...
