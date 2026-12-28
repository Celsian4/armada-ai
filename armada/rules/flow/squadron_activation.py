"""One squadron's activation, in the Squadron phase or caused by a command, and its move (squadrons design 7.3).

``ActivateSquadron`` asks what the squadron does until it is done or there is nothing left that it can do, and then
marks it activated. In the Squadron phase it does one thing, unless its standing rules let it do more; activated by a
command it may do each once, in either order. An engaged squadron may be held (``armada.rules.engagement.held``), and
then it cannot move. It can attack when it has a target
(``armada.rules.flow.attack_targets.squadron_attack_choices``); the ``attack`` module does the rest.
A squadron destroyed by the answer to its attack does nothing more.

``MoveSquadron`` asks for a spot. It lists suggestions and takes any legal spot (``armada.rules.spots``). Staying where
it is counts as moving. Then ``squadron.overlaps_obstacle`` opens for each obstacle under its base (``obstacle`` bound
to its index in ``g.obstacles``), and the ``squadron_obstacle`` entry gatherer names the entry of the obstacle's kind:
``squadron_obstacle.<kind>``.
"""

from __future__ import annotations

from collections.abc import Hashable
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from armada.engine.steps import Decision, Option, RunResult, Step
from armada.geometry.overlap import components_overlap, squadron_move_reach
from armada.rules import checks, registry, spots
from armada.rules.conditions import _squadron
from armada.rules.blocks import BlockImpl, Outcome
from armada.rules.engagement import held
from armada.rules.flow import enter
from armada.rules.flow.attack_targets import squadron_attack_choices
from armada.rules.flow.damage import _tell
from armada.rules.flow.end import OVER
from armada.rules.registry import ParamType
from armada.rules.windows import DONE, OpenMoment

if TYPE_CHECKING:
    from armada.engine.game import EngineContext
    from armada.engine.state import GameState
    from armada.rules.blocks import Bindings

SQUADRON_ACTION = registry.decision_kind("squadron_action")
SQUADRON_MOVE = registry.decision_kind("squadron_move")
SQUADRON_ACTIVATED, SQUADRON_MOVED = "squadron_activated", "squadron_moved"  # event kinds
SQUADRON_RECOVERED = "squadron_recovered"  # event kind: (uid, hull points gained, hull points now)
SQUADRON_OBSTACLE = registry.entry_kind("squadron_obstacle")  # the entry kind of obstacles under a squadron
ACTIVE_SQUADRON = "active_squadron"  # g.bindings key while a squadron activates: (its uid, whether by a command)
# What a squadron can do; the ``squadron_action`` payloads are ``(MOVE,)``, ``(ATTACK,)`` and DONE.
MOVE, ATTACK = "move", "attack"


@dataclass(frozen=True)
class ActivateSquadron(Step):
    """Activate a squadron. ``done`` is what it has done so far."""

    squadron: int
    by_command: bool
    done: tuple[str, ...] = ()

    def _possible(self, g: GameState, ctx: EngineContext) -> tuple[Option, ...]:
        """What the squadron can do now, besides ending its activation."""
        me = _squadron(g, self.squadron)
        if self.done and not self.by_command and not checks.may(g, ctx, me, checks.MOVE_AND_ATTACK_IN_PHASE):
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
                        spots.spot_options(found), context=(("squadron", self.squadron),), open=True)

    def validate(self, g: GameState, ctx: EngineContext, payload: Hashable) -> None:
        reason = spots.why_not(g, ctx, self.squadron, spots.spot_of(payload), self._reach(g, ctx))
        if reason is not None:
            raise ValueError(reason)

    def answer(self, g: GameState, ctx: EngineContext, payload: Hashable) -> None:
        squadron = _squadron(g, self.squadron)
        start, squadron.centre = squadron.centre, spots.spot_of(payload)
        _tell(g, SQUADRON_MOVED, self.squadron, start, squadron.centre)
        m = ctx.measurements
        g.stack.extend(OpenMoment("squadron.overlaps_obstacle",
                                  (("obstacle", i), ("owner", squadron.owner), ("squadron", self.squadron)))
                       for i, obstacle in reversed(list(enumerate(g.obstacles)))
                       if components_overlap(squadron.placed(m), obstacle, m.epsilon_mm))


# ---- obstacles under a squadron ----

@registry.entry_gatherer(SQUADRON_OBSTACLE)
def gather_squadron_obstacles(g: GameState, ctx: EngineContext, moment: str, bindings: Bindings) -> tuple:
    """The entry of the obstacle bound with a squadron (named by the obstacle's kind), for the squadron's owner."""
    bound = dict(bindings)
    if not {"squadron", "obstacle"} <= bound.keys():
        return ()
    i = bound["obstacle"]
    return ((bound["owner"], (g.obstacles[i].kind, i)),)


@registry.block("recover_hull", {"by": ParamType.INT}, frozenset({"squadron"}))
class RecoverHull(BlockImpl):
    """The squadron gets back ``by`` hull points, at most up to its card's hull."""

    def do(self, r, g, ctx, args, env):
        squadron = _squadron(g, env["squadron"])
        gained = min(args.get("by"), ctx.squadron_cards[squadron.card_id].hull - squadron.hull)
        if gained > 0:
            squadron.hull += gained
            _tell(g, SQUADRON_RECOVERED, squadron.uid, gained, squadron.hull)
        return Outcome()


# ---- a move that a keyword gives ----

@registry.block("move_squadron", {"distance": ParamType.INT}, frozenset({"own"}))
class MoveOwnSquadron(BlockImpl):
    """The squadron whose keyword it is moves up to distance ``distance``, whoever it is engaged with."""

    def do(self, r, g, ctx, args, env):
        return Outcome(steps=(MoveSquadron(env["own"], args.get("distance")),))
