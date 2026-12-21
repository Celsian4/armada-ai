"""round.standard: start the game at round 1 and run each round's phases (spec 8.1)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from armada.engine.steps import RunResult, Step
from armada.rules import registry
from armada.rules.flow import enter

if TYPE_CHECKING:
    from armada.engine.game import EngineContext
    from armada.engine.state import GameState

PHASE_SLOTS = ("command_phase", "ship_phase", "squadron_phase", "status_phase")  # in the order a round runs them
FIRST_ROUND = 1


def phases(ctx: EngineContext) -> tuple[str, ...]:
    """The names ``GameState.phase`` takes during a round, in order: one from each of the ruleset's phase modules."""
    return tuple(m.phase for m in (registry.module_for(ctx, slot) for slot in PHASE_SLOTS) if m.phase is not None)


@dataclass(frozen=True)
class Round(Step):
    """Run one round's phases in order; the status phase starts the next round or ends the game."""

    def run(self, g: GameState, ctx: EngineContext) -> RunResult:
        g.stack.extend(reversed([enter(ctx, slot) for slot in PHASE_SLOTS]))
        return None


@dataclass(frozen=True)
class StartGame(Step):
    def run(self, g: GameState, ctx: EngineContext) -> RunResult:
        g.round = FIRST_ROUND
        g.stack.append(Round())
        return None


@registry.flow_module("round.standard")
def _module(ctx: EngineContext) -> registry.FlowModule:
    return registry.FlowModule("round.standard", start=StartGame(), begin=Round)
