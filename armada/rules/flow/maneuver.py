"""maneuver.standard: determine course, move, ship overlaps, obstacles and the play area (spec 8.4, 18; RRG Maneuver
Tool, Ship Movement, Overlapping, Obstacles, Play Area).

A ship's maneuver, in order:

1. ``maneuver.determine_course`` opens: navigate resolves here (its blocks change the speed and add yaw, recorded in
   ``g.bindings[("added_yaw", uid)]``). With added yaw and a speed above 0, the owner picks the joint that takes it
   (``add_yaw``), or none.
2. ``course``: one decision naming the clicks per joint and the side of the tool. The options are every clicks tuple
   the yaw chart allows at the ship's speed (the added yaw raising one joint), on the left then the right side, less
   each side where the ship would end overlapping the tool; a clicks tuple whose both sides overlap the tool is
   dropped (spec 18). If that leaves nothing, every course is offered with the tool overlap ignored: the rules
   (RRG p.14) let a ship overlap the tool at a reduced speed, so this is the least-bad legal fallback, and a
   decision is never empty. At speed 0 the only course is ``("course", (), None)``: the ship does not move. Yaw at
   speed 0 (RRG p.17 sidebar) is not modelled yet.
3. Move: the ship takes the course's final pose. If it overlaps another ship there, it retries at one speed lower
   keeping the first clicks on the same side, down to speed 0 (the tool may be overlapped then). Ships pass through
   each other: only the final position matters. The dial's speed does not change.
4. If it overlapped ships: it and the closest of them (``component_distance`` from its final pose, among every ship
   it overlapped on the way down; ties are the owner's choice, ``overlap_closest``) are each dealt the ruleset's
   ``overlap_damage_cards`` face-down cards, through the damage module, the moving ship first; with
   ``overlap_spares_non_flotillas``, when either of the two is a flotilla only the flotillas are dealt them. Then
   ``ship.overlaps_ship`` opens.
5. Squadrons the ship overlaps where it ended are placed beside it by the opponent (``squadron_overlap``). A ship over
   none adds no step.
6. ``maneuver.executed`` opens.
7. Each obstacle the final base overlaps resolves at ``ship.overlaps_obstacle`` (``obstacle`` bound to its index in
   ``g.obstacles``); with several, the owner picks the next (``obstacle_order``, options in scenario order). The
   ``obstacle`` entry gatherer names the bound obstacle's entry: ``obstacle.<kind>``.
8. A ship with any part of its base outside the play area is destroyed.

A ship destroyed part way (an overlap card, an obstacle, leaving the table) resolves nothing more: every later step
does nothing for a destroyed ship, and the end module ends the game at once if its fleet is gone.
"""

from __future__ import annotations

from collections.abc import Hashable
from dataclasses import dataclass
from typing import TYPE_CHECKING

from armada.engine.steps import Decision, Option, RunResult, Step
from armada.geometry.maneuver import final_pose, legal_clicks, tool_overlaps_final
from armada.geometry.overlap import components_overlap, inside_play_area
from armada.geometry.ranges import component_distance
from armada.geometry.shapes import PlacedShip
from armada.rules import checks, registry
from armada.rules.blocks import Bindings
from armada.rules.conditions import _ship
from armada.rules.flow import enter
from armada.rules.flow.damage import destroy
from armada.rules.flow.squadron_overlap import PlaceOverlapped, overlapped_squadrons
from armada.rules.windows import OpenMoment

if TYPE_CHECKING:
    from armada.engine.game import EngineContext
    from armada.engine.state import GameState, ShipState
    from armada.geometry.primitives import Pose

ADD_YAW = registry.decision_kind("add_yaw")
COURSE = registry.decision_kind("course")
OVERLAP_CLOSEST = registry.decision_kind("overlap_closest")
OBSTACLE_ORDER = registry.decision_kind("obstacle_order")
OBSTACLE = registry.entry_kind("obstacle")  # the entry kind of obstacles
SIDES = ("left", "right")  # the sides of the maneuver tool, in option order
NO_YAW: Hashable = ("none",)


def _bindings(ship: ShipState) -> Bindings:
    return (("owner", ship.owner), ("ship", ship.uid))


def _eps(ctx: EngineContext) -> float:
    return ctx.measurements.epsilon_mm


def added_yaw(g: GameState, uid: int) -> int:
    """Yaw added to this activation's maneuver (navigate's ``add_yaw`` block)."""
    return g.bindings.get(("added_yaw", uid), 0)


# ---- course options ----

def yaw_chart(g: GameState, ctx: EngineContext, ship: ShipState, joint: int | None,
              extra: int) -> dict[int, tuple[int, ...]]:
    """The ship's speed chart as its standing rules leave it (``checks.yaw_limits``), with ``extra`` clicks added
    to ``joint`` (0-based) at its current speed."""
    chart = checks.yaw_limits(g, ctx, ship, ctx.cards[ship.card_id].speed_chart)
    if joint is not None and ship.speed in chart:
        chart[ship.speed] = tuple(n + extra * (j == joint) for j, n in enumerate(chart[ship.speed]))
    return chart


def course_options(g: GameState, ctx: EngineContext, ship: ShipState, joint: int | None) -> tuple[Hashable, ...]:
    """The ``course`` payloads for ``ship`` at its speed, ``joint`` taking the added yaw (module docstring, step 2)."""
    if ship.speed == 0:
        return ((registry.COURSE_OPTION, (), None),)
    chart = yaw_chart(g, ctx, ship, joint, added_yaw(g, ship.uid))
    placed = ship.placed(ctx.shapes)
    tool = ctx.measurements.tool
    every = [(registry.COURSE_OPTION, c, side) for c in legal_clicks(chart, ship.speed) for side in SIDES]
    legal = tuple(o for o in every if not tool_overlaps_final(placed, ship.speed, o[1], o[2], tool, _eps(ctx)))
    # Review Focus 2: no course clears the tool, so every course is offered with the tool overlap ignored.
    return legal or tuple(every)


@dataclass(frozen=True)
class DetermineCourse(Step):
    """With yaw added and a speed above 0, the owner picks the joint that takes it, or none; then the course."""

    ship: int

    def run(self, g: GameState, ctx: EngineContext) -> RunResult:
        ship = _ship(g, self.ship)
        if ship.destroyed:
            return None
        if ship.speed == 0 or added_yaw(g, ship.uid) <= 0:
            g.stack.append(ChooseCourse(self.ship))
            return None
        options = (tuple(Option((registry.JOINT_OPTION, j), f"joint {j + 1}") for j in range(ship.speed))
                   + (Option(NO_YAW, "none"),))
        return Decision(ship.owner, ADD_YAW, "add yaw to a joint", options, context=(("ship", ship.uid),))

    def answer(self, g: GameState, ctx: EngineContext, payload: Hashable) -> None:
        g.stack.append(ChooseCourse(self.ship, None if payload == NO_YAW else payload[1]))  # type: ignore[index]


@dataclass(frozen=True)
class ChooseCourse(Step):
    ship: int
    joint: int | None = None  # the joint that takes the added yaw

    def run(self, g: GameState, ctx: EngineContext) -> RunResult:
        ship = _ship(g, self.ship)
        if ship.destroyed:
            return None
        options = tuple(Option(o, f"{o[1]} {o[2]}") for o in course_options(g, ctx, ship, self.joint))
        return Decision(ship.owner, COURSE, "choose a course", options, context=(("ship", ship.uid),))

    def answer(self, g: GameState, ctx: EngineContext, payload: Hashable) -> None:
        _, clicks, side = payload  # type: ignore[misc]
        g.stack.append(Move(self.ship, clicks, side))


# ---- moving and overlapping ships ----

def _others(g: GameState, uid: int) -> list[ShipState]:
    return [s for s in g.ships if s.uid != uid and not s.destroyed]


def move_end(g: GameState, ctx: EngineContext, ship: ShipState, clicks: tuple[int, ...],
             side: str | None) -> tuple[Pose, tuple[int, ...]]:
    """Where ``ship`` ends its move on this course (module docstring, step 3) and the sorted uids of the ships it
    overlapped on the way down to that speed. Changes nothing."""
    start = ship.placed(ctx.shapes)
    others = _others(g, ship.uid)
    tool = ctx.measurements.tool
    overlapped: set[int] = set()
    pose = start.pose
    for speed in range(len(clicks), -1, -1):
        pose = final_pose(start, speed, clicks[:speed], side, tool)  # type: ignore[arg-type]
        end = PlacedShip(start.shape, pose)
        hit = [o.uid for o in others if components_overlap(end, o.placed(ctx.shapes), _eps(ctx))]
        if not hit:
            break
        overlapped.update(hit)
    return pose, tuple(sorted(overlapped))


@dataclass(frozen=True)
class Move(Step):
    """Take the course's final pose, reducing the speed of the move by one while it ends overlapping a ship; then come
    the ships it overlapped and the squadrons it is over."""

    ship: int
    clicks: tuple[int, ...]
    side: str | None

    def run(self, g: GameState, ctx: EngineContext) -> RunResult:
        ship = _ship(g, self.ship)
        if ship.destroyed:
            return None
        ship.pose, overlapped = move_end(g, ctx, ship, self.clicks, self.side)
        squadrons = overlapped_squadrons(g, ctx, ship)
        if squadrons:
            g.stack.append(PlaceOverlapped(self.ship, squadrons))
        if overlapped:
            g.stack.append(ShipOverlap(self.ship, overlapped))
        return None


@dataclass(frozen=True)
class ShipOverlap(Step):
    """Deal the overlap cards to the moving ship and the closest ship it overlapped (ties: the owner's choice);
    a flotilla among the two may take them alone (``overlap_spares_non_flotillas``)."""

    ship: int
    overlapped: tuple[int, ...]  # uids, sorted

    def _closest(self, g: GameState, ctx: EngineContext) -> tuple[int, ...]:
        mover = _ship(g, self.ship).placed(ctx.shapes)
        dist = {u: component_distance(mover, _ship(g, u).placed(ctx.shapes)) for u in self.overlapped
                if not _ship(g, u).destroyed}
        if not dist:
            return ()
        best = min(dist.values())
        return tuple(u for u in self.overlapped if u in dist and dist[u] <= best + _eps(ctx))

    def run(self, g: GameState, ctx: EngineContext) -> RunResult:
        ship = _ship(g, self.ship)
        if ship.destroyed:
            return None
        closest = self._closest(g, ctx)
        if len(closest) > 1:
            options = tuple(Option((registry.SHIP_OPTION, u), f"ship {u}") for u in closest)
            return Decision(ship.owner, OVERLAP_CLOSEST, "the closest overlapped ship", options,
                            context=(("ship", ship.uid),))
        if closest:
            self._deal(g, ctx, closest[0])
        return None

    def answer(self, g: GameState, ctx: EngineContext, payload: Hashable) -> None:
        self._deal(g, ctx, payload[1])  # type: ignore[index]

    def _deal(self, g: GameState, ctx: EngineContext, other: int) -> None:
        n = ctx.ruleset.rules.overlap_damage_cards
        dealt = (self.ship, other)
        if ctx.ruleset.rules.overlap_spares_non_flotillas:
            dealt = tuple(u for u in dealt if ctx.cards[_ship(g, u).card_id].flotilla) or dealt
        g.stack.extend(reversed([*(enter(ctx, "damage", ship=u, amount=n) for u in dealt),
                                 OpenOverlapsShip(self.ship, other)]))


@dataclass(frozen=True)
class OpenOverlapsShip(Step):
    ship: int
    other: int

    def run(self, g: GameState, ctx: EngineContext) -> RunResult:
        ship = _ship(g, self.ship)
        if not ship.destroyed:
            g.stack.append(OpenMoment("ship.overlaps_ship",
                                      (("other_ship", self.other), ("owner", ship.owner), ("ship", ship.uid))))
        return None


@dataclass(frozen=True)
class OpenForShip(Step):
    """Open a moment bound to the ship and its owner, unless the ship has been destroyed."""

    ship: int
    moment: str

    def run(self, g: GameState, ctx: EngineContext) -> RunResult:
        ship = _ship(g, self.ship)
        if not ship.destroyed:
            g.stack.append(OpenMoment(self.moment, _bindings(ship)))
        return None


# ---- obstacles ----

@registry.entry_gatherer(OBSTACLE)
def gather_obstacles(g: GameState, ctx: EngineContext, moment: str, bindings: Bindings) -> tuple:
    """The bound obstacle's entry (named by its kind), for the overlapping ship's owner."""
    bound = dict(bindings)
    if OBSTACLE not in bound:
        return ()
    i = bound[OBSTACLE]
    return ((bound["owner"], (g.obstacles[i].kind, i)),)


@dataclass(frozen=True)
class ResolveObstacles(Step):
    """Resolve each obstacle the ship's final base overlaps; with several, its owner picks the next."""

    ship: int
    remaining: tuple[int, ...] | None = None  # obstacle indexes, scenario order; None: not found yet

    def run(self, g: GameState, ctx: EngineContext) -> RunResult:
        ship = _ship(g, self.ship)
        if ship.destroyed:
            return None
        remaining = self.remaining
        if remaining is None:
            placed = ship.placed(ctx.shapes)
            remaining = tuple(i for i, o in enumerate(g.obstacles) if components_overlap(placed, o, _eps(ctx)))
        if len(remaining) == 1:
            self._resolve(g, ship, remaining[0], ())
        elif remaining:
            if self.remaining is None:  # ask with the obstacles found recorded on the pending step
                g.stack.append(ResolveObstacles(self.ship, remaining))
                return None
            options = tuple(Option((OBSTACLE, i), g.obstacles[i].name) for i in remaining)
            return Decision(ship.owner, OBSTACLE_ORDER, "resolve which obstacle next", options,
                            context=(("ship", ship.uid),))
        return None

    def answer(self, g: GameState, ctx: EngineContext, payload: Hashable) -> None:
        i = payload[1]  # type: ignore[index]
        self._resolve(g, _ship(g, self.ship), i, tuple(r for r in self.remaining or () if r != i))

    def _resolve(self, g: GameState, ship: ShipState, i: int, rest: tuple[int, ...]) -> None:
        if rest:
            g.stack.append(ResolveObstacles(self.ship, rest))
        g.stack.append(OpenMoment("ship.overlaps_obstacle", ((OBSTACLE, i), *_bindings(ship))))


# ---- the play area ----

@dataclass(frozen=True)
class CheckPlayArea(Step):
    """A ship with any part of its base outside the play area is destroyed."""

    ship: int

    def run(self, g: GameState, ctx: EngineContext) -> RunResult:
        ship = _ship(g, self.ship)
        if ship.destroyed:
            return None
        if ctx.play_area is None:
            raise ValueError("the engine context has no play area to check the ship against")
        if not inside_play_area(ship.placed(ctx.shapes), ctx.play_area, _eps(ctx)):
            destroy(g, ctx, self.ship)
            g.stack.append(enter(ctx, "end"))
        return None


# ---- the module ----

@dataclass(frozen=True)
class Maneuver(Step):
    ship: int

    def run(self, g: GameState, ctx: EngineContext) -> RunResult:
        ship = _ship(g, self.ship)
        if ship.destroyed:
            return None
        steps = [
            OpenMoment("maneuver.determine_course", _bindings(ship)),
            DetermineCourse(self.ship),
            OpenForShip(self.ship, "maneuver.executed"),
            ResolveObstacles(self.ship),
            CheckPlayArea(self.ship),
        ]
        g.stack.extend(reversed(steps))
        return None


def begin(ship: int) -> Step:
    return Maneuver(ship)


@registry.flow_module("maneuver.standard")
def _module(ctx: EngineContext) -> registry.FlowModule:
    return registry.FlowModule("maneuver.standard", begin=begin)
