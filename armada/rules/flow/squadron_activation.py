"""One squadron's activation, in the Squadron phase or caused by a command, and its move (squadrons design 7.3).

``ActivateSquadron`` asks what the squadron does until it is done or there is nothing left that it can do, and then
marks it activated. In the Squadron phase it does one thing; activated by a command it may do each once, in either
order. An engaged squadron may be held (``armada.rules.engagement.held``), and then it cannot move. It can attack when
it has a target (``armada.rules.flow.attack_targets.squadron_attack_choices``); the ``attack`` module does the rest.
A squadron destroyed by the answer to its attack does nothing more.

``MoveSquadron`` asks for a spot. It lists suggestions and takes any legal spot (``armada.rules.spots``). Staying where
it is counts as moving.
"""

from __future__ import annotations

from collections.abc import Hashable
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from armada.engine.events import Event
from armada.engine.steps import Decision, Option, RunResult, Step
from armada.geometry.overlap import squadron_move_reach
from armada.rules import registry, spots
from armada.rules.conditions import _squadron
from armada.rules.engagement import held
from armada.rules.flow import enter
from armada.rules.flow.attack_targets import squadron_attack_choices
from armada.rules.flow.end import OVER
from armada.rules.windows import DONE

if TYPE_CHECKING:
    from armada.engine.game import EngineContext
    from armada.engine.state import GameState

SQUADRON_ACTION = registry.decision_kind("squadron_action")
SQUADRON_MOVE = registry.decision_kind("squadron_move")
SQUADRON_ACTIVATED, SQUADRON_MOVED = "squadron_activated", "squadron_moved"  # event kinds
ACTIVE_SQUADRON = "active_squadron"  # g.bindings key while a squadron activates: (its uid, whether by a command)
# What a squadron can do; the ``squadron_action`` payloads are ``(MOVE,)``, ``(ATTACK,)`` and DONE.
MOVE, ATTACK = "move", "attack"


def _tell(g: GameState, kind: str, *data: Hashable) -> None:
    g.events.append(Event(kind, tuple(range(len(g.players))), data))


@dataclass(frozen=True)
class ActivateSquadron(Step):
    """Activate a squadron. ``done`` is what it has done so far."""

    squadron: int
    by_command: bool
    done: tuple[str, ...] = ()

    def _possible(self, g: GameState, ctx: EngineContext) -> tuple[Option, ...]:
        """What the squadron can do now, besides ending its activation."""
        if self.done and not self.by_command:
            return ()
        out = []
        if MOVE not in self.done and not held(g, ctx, self.squadron):
            out.append(Option((MOVE,), "move"))
        if ATTACK not in self.done and squadron_attack_choices(g, ctx, self.squadron):
            out.append(Option((ATTACK,), "attack"))
        return tuple(out)

    def run(self, g: GameState, ctx: EngineContext) -> RunResult:
        squadron = _squadron(g, self.squadron)
        gone = squadron.destroyed or g.phase == OVER
        active = (self.squadron, self.by_command)
        if g.bindings.get(ACTIVE_SQUADRON) != active and not gone:
            g.bindings[ACTIVE_SQUADRON] = active
            _tell(g, SQUADRON_ACTIVATED, *active)
            g.stack.append(self)
            return None
        possible = () if gone else self._possible(g, ctx)
        if possible:
            return Decision(squadron.owner, SQUADRON_ACTION, "choose what the squadron does",
                            (*possible, Option(DONE, "done")),
                            context=(("squadron", self.squadron), ("by_command", self.by_command)))
        g.stack.append(EndSquadronActivation(self.squadron))
        return None

    def answer(self, g: GameState, ctx: EngineContext, payload: Hashable) -> None:
        if payload == DONE:
            g.stack.append(EndSquadronActivation(self.squadron))
            return
        (action,) = payload  # type: ignore[misc]
        step = MoveSquadron(self.squadron) if action == MOVE else enter(ctx, "attack", squadron=self.squadron)
        g.stack.extend([replace(self, done=(*self.done, action)), step])


@dataclass(frozen=True)
class EndSquadronActivation(Step):
    """Mark the squadron activated, whatever it did."""

    squadron: int

    def run(self, g: GameState, ctx: EngineContext) -> RunResult:
        _squadron(g, self.squadron).activated = True
        g.bindings.pop(ACTIVE_SQUADRON, None)
        return None


@dataclass(frozen=True)
class MoveSquadron(Step):
    """Move a squadron as far as speed ``distance`` allows, its own speed if None. A destroyed one does not move."""

    squadron: int
    distance: int | None = None

    def _reach(self, g: GameState, ctx: EngineContext) -> float:
        """The farthest its centre may go, in mm."""
        squadron = _squadron(g, self.squadron)
        speed = ctx.squadron_cards[squadron.card_id].speed if self.distance is None else self.distance
        return squadron_move_reach(squadron.placed(ctx.measurements), speed, ctx.measurements)

    def run(self, g: GameState, ctx: EngineContext) -> RunResult:
        squadron = _squadron(g, self.squadron)
        if squadron.destroyed:
            return None
        found = spots.suggested_moves(g, ctx, self.squadron, self._reach(g, ctx))
        return Decision(squadron.owner, SQUADRON_MOVE, "move the squadron",
                        tuple(Option(spots.spot_payload(p), f"({p[0]:.0f}, {p[1]:.0f})") for p in found),
                        context=(("squadron", self.squadron),), open=True)

    def validate(self, g: GameState, ctx: EngineContext, payload: Hashable) -> None:
        reason = spots.why_not(g, ctx, self.squadron, spots.spot_of(payload), self._reach(g, ctx))
        if reason is not None:
            raise ValueError(reason)

    def answer(self, g: GameState, ctx: EngineContext, payload: Hashable) -> None:
        squadron = _squadron(g, self.squadron)
        start, squadron.centre = squadron.centre, spots.spot_of(payload)
        _tell(g, SQUADRON_MOVED, self.squadron, start, squadron.centre)
