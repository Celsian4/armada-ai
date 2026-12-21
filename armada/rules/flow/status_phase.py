"""status_phase.standard: ready exhausted defense tokens, then start the next round or end the game (spec 8.1)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from armada.engine.steps import RunResult, Step
from armada.rules import checks, registry
from armada.rules.flow import enter
from armada.rules.windows import OpenMoment

if TYPE_CHECKING:
    from armada.engine.game import EngineContext
    from armada.engine.state import GameState

PHASE = "status"


@dataclass(frozen=True)
class ReadyShips(Step):
    """Ready exhausted defense tokens (discarded ones stay discarded; none on a ship whose standing rules say it
    cannot), clear each ship's activation, the commands it resolved and its count of attacks on ships this round.

    The first player then flips the initiative token; slice 1 has no squadrons, so the token's side needs
    no state yet.
    """

    def run(self, g: GameState, ctx: EngineContext) -> RunResult:
        for s in g.ships:
            if checks.may_ready_tokens(g, ctx, s):
                s.tokens = [(t, "ready" if state == "exhausted" else state) for t, state in s.tokens]
            g.bindings.pop((checks.SHIP_ATTACKS, s.uid), None)
            s.activated = False
            s.resolved_commands = []
        return None


@dataclass(frozen=True)
class AdvanceRound(Step):
    def run(self, g: GameState, ctx: EngineContext) -> RunResult:
        if g.round >= ctx.ruleset.rules.rounds:
            g.stack.append(enter(ctx, "end", last_round=True))
        else:
            g.round += 1
            g.stack.append(enter(ctx, "round"))
        return None


@dataclass(frozen=True)
class StatusPhase(Step):
    def run(self, g: GameState, ctx: EngineContext) -> RunResult:
        g.phase = PHASE
        bindings = (("round", g.round),)
        steps = [OpenMoment("status_phase.start", bindings), ReadyShips(), OpenMoment("round.end", bindings),
                 AdvanceRound()]
        g.stack.extend(reversed(steps))
        return None


@registry.flow_module("status_phase.standard")
def _module(ctx: EngineContext) -> registry.FlowModule:
    return registry.FlowModule("status_phase.standard", begin=StatusPhase, phase=PHASE)
