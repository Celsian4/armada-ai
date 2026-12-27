"""The Squadron phase: squadron_phase.standard, where players take turns activating squadrons (squadrons design 7.3),
and squadron_phase.none, the phase of rules without squadrons, which does nothing (spec 8.1)."""

from __future__ import annotations

from collections.abc import Hashable
from dataclasses import dataclass
from typing import TYPE_CHECKING

from armada.engine.steps import Decision, Option, RunResult, Step
from armada.rules import registry
from armada.rules.flow.squadron_activation import ActivateSquadron
from armada.rules.windows import OpenMoment

if TYPE_CHECKING:
    from armada.engine.game import EngineContext
    from armada.engine.state import GameState

PHASE = "squadron"
ACTIVATE_SQUADRON = registry.decision_kind("activate_squadron")


@dataclass(frozen=True)
class NoSquadronPhase(Step):
    def run(self, g: GameState, ctx: EngineContext) -> RunResult:
        g.phase = PHASE
        return None


def _unactivated(g: GameState, player: int) -> list[int]:
    """The uids of the squadrons that ``player`` can still activate this round."""
    return [s.uid for s in g.squadrons if s.owner == player and not s.activated and not s.destroyed]


def _start_turn(g: GameState, player: int) -> None:
    """Give the turn to ``player``, or to the opponent if ``player`` has no squadron left to activate, or to nobody if
    neither has. So a player without squadrons is never waited for."""
    for p in (player, 1 - player):
        if _unactivated(g, p):
            g.turn_player = p
            g.stack.append(SquadronTurn(p))
            return


@dataclass(frozen=True)
class SquadronTurn(Step):
    """A player's turn: activate squadrons one after another, up to the ruleset's ``squadrons_per_turn``, as long as
    there is one left. ``asked`` is how many were chosen before."""

    player: int
    asked: int = 0

    def run(self, g: GameState, ctx: EngineContext) -> RunResult:
        mine, most = _unactivated(g, self.player), ctx.ruleset.rules.squadrons_per_turn
        if not mine or self.asked >= most:
            _start_turn(g, 1 - self.player)
            return None
        return Decision(self.player, ACTIVATE_SQUADRON, "activate a squadron",
                        tuple(Option((registry.SQUADRON_OPTION, uid), f"activate squadron {uid}") for uid in mine),
                        context=(("activation", self.asked + 1), ("of", min(most, self.asked + len(mine)))))

    def answer(self, g: GameState, ctx: EngineContext, payload: Hashable) -> None:
        _, uid = payload  # type: ignore[misc]
        g.stack.extend([SquadronTurn(self.player, self.asked + 1), ActivateSquadron(uid, by_command=False)])


@dataclass(frozen=True)
class SquadronPhase(Step):
    def run(self, g: GameState, ctx: EngineContext) -> RunResult:
        g.phase = PHASE
        g.stack.append(OpenMoment("squadron_phase.end", ()))
        _start_turn(g, g.first_player)
        return None


@registry.flow_module("squadron_phase.none")
def _none(ctx: EngineContext) -> registry.FlowModule:
    return registry.FlowModule("squadron_phase.none", begin=NoSquadronPhase, phase=PHASE)


@registry.flow_module("squadron_phase.standard")
def _standard(ctx: EngineContext) -> registry.FlowModule:
    return registry.FlowModule("squadron_phase.standard", begin=SquadronPhase, phase=PHASE)
