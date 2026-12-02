"""Bot seats: they see only their observation, the engine context, their seed and their profile."""

from __future__ import annotations

import random
from collections.abc import Hashable
from typing import TYPE_CHECKING

from armada.bots.habits import habit_choice
from armada.bots.profiles import HabitConfig, load_habits
from armada.engine.observation import determinize

if TYPE_CHECKING:
    from armada.engine.game import EngineContext
    from armada.engine.observation import Observation
    from armada.engine.steps import Decision


class HabitSeat:
    """Plays by the habit policy on a determinization of what it can see; no search."""

    def __init__(self, seed: int, cfg: HabitConfig | None = None) -> None:
        self.cfg = cfg or load_habits()
        self.rng = random.Random(seed)
        self.ctx: EngineContext | None = None

    def begin_game(self, ctx: EngineContext, player: int) -> None:
        self.ctx = ctx

    def choose(self, obs: Observation, decision: Decision) -> Hashable:
        if self.ctx is None:
            raise RuntimeError("begin_game was not called")
        return habit_choice(determinize(obs, self.ctx, self.rng), decision, self.cfg, self.rng)


def habit_seat(*, seed: int, player: int) -> HabitSeat:
    """Registry factory: ``player`` is unused because ``begin_game`` tells the seat its side."""
    return HabitSeat(seed)
