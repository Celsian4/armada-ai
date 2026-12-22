"""command_phase.standard: each player tops up each ship's command dials (spec 8.1)."""

from __future__ import annotations

from collections.abc import Hashable
from dataclasses import dataclass
from typing import TYPE_CHECKING

from armada.engine.events import Event
from armada.engine.steps import Decision, Option, RunResult, Step
from armada.rules import checks, registry
from armada.rules.windows import OpenMoment

if TYPE_CHECKING:
    from armada.engine.game import EngineContext
    from armada.engine.state import GameState, ShipState

PHASE = "command"
SET_DIAL = registry.decision_kind("set_dial")
DIAL_SET = "dial_set"  # event kind: the command is visible to the dial's owner only


def _needs_dial(g: GameState, ctx: EngineContext, player: int) -> ShipState | None:
    """The player's first ship, in uid order, with fewer dials than its command value."""
    for s in sorted(g.ships, key=lambda s: s.uid):
        if s.owner == player and not s.destroyed and len(s.dials) < checks.stat(g, ctx, s, "command"):
            return s
    return None


@dataclass(frozen=True)
class SetDials(Step):
    """Ask ``player`` for one dial at a time until each of their ships has its command value of dials.

    New dials go under the stack (``dials[0]`` is the top). The decision is hidden from the opponent, so
    answering one player after the other is equivalent to setting dials at the same time; the opponent's
    event log shows only that a dial was set on the ship.
    """

    player: int

    def run(self, g: GameState, ctx: EngineContext) -> RunResult:
        ship = _needs_dial(g, ctx, self.player)
        if ship is None:
            return None
        options = tuple(Option(c, c) for c in ctx.ruleset.rules.commands)
        return Decision(self.player, SET_DIAL, "set a command dial", options, context=(("ship", ship.uid),),
                        hidden_from_opponent=True)

    def answer(self, g: GameState, ctx: EngineContext, payload: Hashable) -> None:
        ship = _needs_dial(g, ctx, self.player)
        assert ship is not None
        ship.dials.append(str(payload))
        g.events.append(Event(DIAL_SET, (self.player,), (ship.uid, str(payload)), redacted=(ship.uid,)))
        g.stack.append(self)


@dataclass(frozen=True)
class CommandPhase(Step):
    def run(self, g: GameState, ctx: EngineContext) -> RunResult:
        g.phase = PHASE
        first = g.first_player
        steps = [OpenMoment("command_phase.start", (("round", g.round),)), SetDials(first), SetDials(1 - first)]
        g.stack.extend(reversed(steps))
        return None


@registry.flow_module("command_phase.standard")
def _module(ctx: EngineContext) -> registry.FlowModule:
    return registry.FlowModule("command_phase.standard", begin=CommandPhase, phase=PHASE)
