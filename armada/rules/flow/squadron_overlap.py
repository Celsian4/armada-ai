"""A ship that ends its move on squadrons: they are placed beside it (squadrons design 7.3; RRG Overlapping).

The maneuver finds the squadrons the ship overlaps where it ends (``overlapped_squadrons``) and, if there are any, runs
``PlaceOverlapped`` after the damage of overlapped ships and before anything else. The opponent of the ship's player
places them all, whoever owns them, one at a time in the order they choose: ``overlapped_squadron`` asks which is next,
unless one is left, and ``place_squadron`` asks where. That decision is open: it lists suggestions and takes any legal
spot (``armada.rules.placements``). Squadrons that wait are off the table meanwhile.

A ship destroyed before that places nothing: the squadrons stay where they are. An obstacle does nothing to a squadron
placed on it.
"""

from __future__ import annotations

from collections.abc import Hashable
from dataclasses import dataclass
from typing import TYPE_CHECKING

from armada.engine.steps import Decision, Option, RunResult, Step
from armada.geometry.overlap import components_overlap
from armada.rules import registry, spots
from armada.rules.conditions import _ship, _squadron
from armada.rules.flow.damage import _tell

if TYPE_CHECKING:
    from armada.engine.game import EngineContext
    from armada.engine.state import GameState, ShipState

OVERLAPPED_SQUADRON = registry.decision_kind("overlapped_squadron")
PLACE_SQUADRON = registry.decision_kind("place_squadron")
SQUADRON_PLACED = "squadron_placed"  # event kind: (uid, the ship it was placed beside, its new centre)


def overlapped_squadrons(g: GameState, ctx: EngineContext, ship: ShipState) -> tuple[int, ...]:
    """The uids of the squadrons that ``ship`` overlaps where it is."""
    m = ctx.measurements
    return tuple(s.uid for s in g.squadrons
                 if not s.destroyed and components_overlap(ship.placed(ctx.shapes), s.placed(m), m.epsilon_mm))


@dataclass(frozen=True)
class PlaceOverlapped(Step):
    """Have the squadrons ``waiting``, which ``ship`` overlaps, placed beside it, unless it has been destroyed."""

    ship: int
    waiting: tuple[int, ...]

    def run(self, g: GameState, ctx: EngineContext) -> RunResult:
        ship = _ship(g, self.ship)
        if ship.destroyed:
            return None
        if len(self.waiting) == 1:
            g.stack.append(PlaceSquadron(self.ship, self.waiting[0], self.waiting))
            return None
        options = tuple(Option((registry.SQUADRON_OPTION, uid), f"squadron {uid}") for uid in self.waiting)
        return Decision(1 - ship.owner, OVERLAPPED_SQUADRON, "place which squadron next", options,
                        context=(("ship", self.ship),))

    def answer(self, g: GameState, ctx: EngineContext, payload: Hashable) -> None:
        g.stack.append(PlaceSquadron(self.ship, payload[1], self.waiting))  # type: ignore[index]


@dataclass(frozen=True)
class PlaceSquadron(Step):
    """Place ``squadron``, one of those ``waiting``, beside ``ship``; then the others."""

    ship: int
    squadron: int
    waiting: tuple[int, ...]

    def run(self, g: GameState, ctx: EngineContext) -> RunResult:
        found = spots.suggested_placements(g, ctx, self.squadron, self.ship, self.waiting)
        return Decision(1 - _ship(g, self.ship).owner, PLACE_SQUADRON, "place the squadron beside the ship",
                        spots.spot_options(found), context=(("ship", self.ship), ("squadron", self.squadron)),
                        open=True)

    def validate(self, g: GameState, ctx: EngineContext, payload: Hashable) -> None:
        reason = spots.why_not_placed(g, ctx, self.squadron, self.ship, spots.spot_of(payload), self.waiting)
        if reason is not None:
            raise ValueError(reason)

    def answer(self, g: GameState, ctx: EngineContext, payload: Hashable) -> None:
        squadron = _squadron(g, self.squadron)
        squadron.centre = spots.spot_of(payload)
        _tell(g, SQUADRON_PLACED, self.squadron, self.ship, squadron.centre)
        rest = tuple(uid for uid in self.waiting if uid != self.squadron)
        if rest:
            g.stack.append(PlaceOverlapped(self.ship, rest))
