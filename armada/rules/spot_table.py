"""What the base of a squadron must stay clear of, wherever it is put, and the reasons a spot is refused.

Shared by the moves (``armada.rules.spots``) and the placements beside a ship (``armada.rules.placements``), which say
what each of them allows. A spot is the centre of a squadron's base, in mm.
"""

from __future__ import annotations

import math
from collections.abc import Iterable
from typing import TYPE_CHECKING

from armada.geometry.primitives import Point, circle_overlaps_polygon
from armada.geometry.shapes import PlacedShip

if TYPE_CHECKING:
    from armada.engine.game import EngineContext
    from armada.engine.state import GameState

Spot = tuple[float, float]

NOT_A_SPOT = "not_a_spot"
OFF_TABLE = "off_table"
TOO_FAR = "too_far"
OVERLAPS_SHIP = "overlaps_ship"
OVERLAPS_SQUADRON = "overlaps_squadron"
NOT_TOUCHING = "not_touching"
LEAVES_NO_ROOM = "leaves_no_room"


class _Table:
    """What a base must stay clear of: the table's edge, ships and the centres of squadrons, by uid."""

    __slots__ = ("radius", "width", "depth", "ships", "squadrons")

    def __init__(self, radius: float, width: float, depth: float, ships: dict[int, PlacedShip],
                 squadrons: dict[int, Point]) -> None:
        self.radius = radius
        self.width = width
        self.depth = depth
        self.ships = ships
        self.squadrons = squadrons

    @classmethod
    def of(cls, g: GameState, ctx: EngineContext, lifted: Iterable[int]) -> _Table:
        """Everything that is not destroyed, without the squadrons ``lifted``."""
        area = ctx.play_area
        return cls(ctx.measurements.squadron_base.radius_mm, area.width_mm, area.depth_mm,
                   {s.uid: s.placed(ctx.shapes) for s in g.ships if not s.destroyed},
                   {s.uid: s.centre for s in g.squadrons if not s.destroyed and s.uid not in lifted})

    def without_ship(self, uid: int) -> _Table:
        return _Table(self.radius, self.width, self.depth, {u: s for u, s in self.ships.items() if u != uid},
                      self.squadrons)

    def with_squadron(self, uid: int, centre: Point) -> _Table:
        return _Table(self.radius, self.width, self.depth, self.ships, self.squadrons | {uid: centre})

    def off_table(self, point: Point, eps: float) -> bool:
        x, y = point
        margin = self.radius - eps
        return x < margin or y < margin or x > self.width - margin or y > self.depth - margin

    def overlapped(self, point: Point, eps: float) -> str | None:
        """Why a base at ``point`` overlaps something, or None. ``eps`` is how far it may."""
        radius = self.radius
        for ship in self.ships.values():
            pose = ship.pose
            if (math.hypot(point[0] - pose.x, point[1] - pose.y) < ship.bounding_radius + radius
                    and circle_overlaps_polygon(point, radius, ship.base, eps)):
                return OVERLAPS_SHIP
        for centre in self.squadrons.values():
            if math.dist(point, centre) < 2 * radius - eps:
                return OVERLAPS_SQUADRON
        return None

    def why_not(self, start: Point, reach_mm: float, point: Point, eps: float) -> str | None:
        if self.off_table(point, eps):
            return OFF_TABLE
        if math.dist(start, point) > reach_mm + eps:
            return TOO_FAR
        return self.overlapped(point, eps)
