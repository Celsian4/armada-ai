"""squadron_phase.none: the Squadron Phase does nothing until squadrons exist (spec 8.1)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from armada.engine.steps import RunResult, Step
from armada.rules import registry

if TYPE_CHECKING:
    from armada.engine.game import EngineContext
    from armada.engine.state import GameState

PHASE = "squadron"


@dataclass(frozen=True)
class NoSquadronPhase(Step):
    def run(self, g: GameState, ctx: EngineContext) -> RunResult:
        g.phase = PHASE
        return None


@registry.flow_module("squadron_phase.none")
def _module(ctx: EngineContext) -> registry.FlowModule:
    return registry.FlowModule("squadron_phase.none", begin=NoSquadronPhase, phase=PHASE)
