"""The seat protocol."""

from __future__ import annotations

from collections.abc import Hashable
from typing import Protocol

from armada.engine.observation import Observation
from armada.engine.steps import Decision


class Seat(Protocol):
    """Answers decisions for one player.

    Optional hook: a seat may define ``begin_game(self, ctx: EngineContext, player: int) -> None``. ``play()``
    and the game display call it once per seat, right after the game starts and before its first decision,
    with the game's public, immutable rules data (``game.ctx``) and the seat's player index. Seats without the
    method are fine; this is not a Protocol member.
    """

    def choose(self, obs: Observation, decision: Decision) -> Hashable:
        """The payload of one of ``decision.options``."""
        ...
