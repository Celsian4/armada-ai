"""Where a squadron may be put, and the spots suggested to it.

A spot is the centre of a squadron's base, in mm. This module is geometry only: it knows no turn, no speed and no
decision, reads public facts of the position and changes nothing. The flow that asks for a spot
(``Decision.open``) checks an answer with ``spot_of`` and then ``why_not`` or ``why_not_placed``, whose answer is None
for a legal spot or one of the reasons below.

**A move** (``why_not``) ends with the whole base on the table, within reach, overlapping no ship and no squadron.
Staying is always legal.

**A placement** (``why_not_placed``) is of a squadron that a ship moved over; ``armada.rules.placements`` has the rules.

Every check allows the measurements' ``epsilon_mm``, so a base that exactly touches another is legal whatever the
rounding. Suggested moves stay ``contact_gap_mm`` clear of it and are legal without that allowance.
"""

from __future__ import annotations

import math
from collections.abc import Hashable, Iterable, Iterator, Sequence
from typing import TYPE_CHECKING

from armada.data.squadrons import squadron_spots
from armada.engine.steps import Option
from armada.geometry.primitives import Point, closest_point_on_polygon, point_polygon_distance
from armada.geometry.shapes import ZONES, PlacedShip, PlacedSquadron
from armada.geometry.sight import line_of_sight
from armada.rules.conditions import _squadron
from armada.rules.engagement import engages
from armada.rules.placements import suggested_placements, why_not_placed  # noqa: F401  (re-exported)
from armada.rules.registry import SPOT_OPTION
from armada.rules.spot_table import (  # noqa: F401  (some only re-exported)
    LEAVES_NO_ROOM, NOT_A_SPOT, NOT_TOUCHING, OFF_TABLE, OVERLAPS_SHIP, OVERLAPS_SQUADRON, TOO_FAR, Spot, _Table,
)

if TYPE_CHECKING:
    from armada.data.config import Measurements
    from armada.engine.game import EngineContext
    from armada.engine.state import GameState, SquadronState

def spot_payload(point: Spot) -> tuple[str, float, float]:
    """The answer that puts a squadron at ``point``."""
    return SPOT_OPTION, float(point[0]), float(point[1])


def spot_options(points: Iterable[Spot]) -> tuple[Option, ...]:
    """The options of a decision that suggests ``points``."""
    return tuple(Option(spot_payload(p), f"({p[0]:.0f}, {p[1]:.0f})") for p in points)


def spot_of(payload: Hashable) -> Spot:
    """The spot of an answer; ValueError unless it is one with exactly two finite floats."""
    if not isinstance(payload, tuple) or len(payload) != 3 or payload[0] != SPOT_OPTION:
        raise ValueError(NOT_A_SPOT)
    _, x, y = payload
    if type(x) is not float or type(y) is not float or not math.isfinite(x) or not math.isfinite(y):
        raise ValueError(NOT_A_SPOT)
    return x, y


# ---- moves ----

def why_not(g: GameState, ctx: EngineContext, uid: int, point: Spot, reach_mm: float) -> str | None:
    """Why squadron ``uid`` may not move to ``point`` with its centre going at most ``reach_mm``, or None."""
    start = _squadron(g, uid).centre
    return _Table.of(g, ctx, (uid,)).why_not(start, reach_mm, point, ctx.measurements.epsilon_mm)


def _round(centre: Point, towards: Point, distance: float, angles: Sequence[float]) -> Iterator[Point]:
    """The points at ``distance`` from ``centre``: straight ``towards`` a point, then turned from there by each of
    ``angles`` (degrees) to both sides. Nothing when the two points are the same."""
    dx, dy = towards[0] - centre[0], towards[1] - centre[1]
    length = math.hypot(dx, dy)
    if not length:
        return
    dx, dy = dx * distance / length, dy * distance / length
    yield centre[0] + dx, centre[1] + dy
    for angle in angles:
        c, s = math.cos(math.radians(angle)), math.sin(math.radians(angle))
        yield centre[0] + c * dx - s * dy, centre[1] + s * dx + c * dy
        yield centre[0] + c * dx + s * dy, centre[1] - s * dx + c * dy


def _distance_1(m: Measurements) -> float:
    return m.distance.band_end_mm[0]


class _Moves:
    """The search for the suggested moves of one squadron."""

    def __init__(self, g: GameState, ctx: EngineContext, uid: int, reach_mm: float) -> None:
        self.me = _squadron(g, uid)
        self.reach = reach_mm
        self.m = ctx.measurements
        self.settings = squadron_spots()
        self.table = _Table.of(g, ctx, (uid,))
        self.ships = tuple(self.table.ships.values())
        self.obstacles = g.obstacles
        self.squadrons = [s for s in g.squadrons if s.uid in self.table.squadrons]
        self.enemies = [s for s in self.squadrons if s.owner != self.me.owner]
        owners = {s.uid: s.owner for s in g.ships}
        self.enemy_ships = [s for u, s in self.table.ships.items() if owners[u] != self.me.owner]
        self.friendly_ships = [s for u, s in self.table.ships.items() if owners[u] == self.me.owner]

    def legal(self, point: Point) -> bool:
        return self.table.why_not(self.me.centre, self.reach, point, 0.0) is None

    def by_nearness(self, points: Iterable[Point]) -> Iterator[Point]:
        """Where the squadron stands, then the legal ones of ``points``, nearest first."""
        start = self.me.centre
        yield start
        for point in sorted(points, key=lambda p: math.dist(start, p)):
            if self.legal(point):
                yield point

    # Each of these gives spots in the order of the design (section 7.2).

    def engaging(self, enemy: SquadronState) -> tuple[Spot | None, Spot | None]:
        """The nearest spot that engages ``enemy``, and the nearest that engages no other; None where there is none."""
        contact = 2 * self.table.radius
        far = contact + _distance_1(self.m)
        start, gap, angles = self.me.centre, self.settings.contact_gap_mm, self.settings.search_angles_deg
        nearest = alone = None
        if math.dist(start, enemy.centre) - far <= self.reach:
            for point in self.by_nearness((*_round(enemy.centre, start, far - gap, angles),
                                           *_round(enemy.centre, start, contact + gap, angles))):
                if not self.engages(point, enemy):
                    continue
                nearest = nearest or point
                if not any(self.engages(point, other) for other in self.enemies if other is not enemy):
                    alone = point
                    break
        return nearest, alone

    def engages(self, point: Point, enemy: SquadronState) -> bool:
        """Whether the squadron would engage ``enemy`` from ``point``."""
        return engages(PlacedSquadron.at(point, self.m), enemy.placed(self.m), self.ships, self.obstacles, self.m)

    def attacking(self, ship: PlacedShip, zone: str) -> Spot | None:
        """The nearest spot at distance 1 of a hull zone from which the zone can be seen, else the nearest at distance
        1 of it; None where there is none."""
        far = self.table.radius + _distance_1(self.m)
        start, polygon = self.me.centre, ship.zones[zone]
        closest = closest_point_on_polygon(start, polygon)
        if math.dist(start, closest) - far > self.reach:
            return None
        nearest = None
        for point in self.by_nearness(_round(closest, start, far - self.settings.contact_gap_mm,
                                             self.settings.search_angles_deg)):
            if point_polygon_distance(point, polygon) > far:
                continue  # only where it stands: the others are this near to a point of the zone
            sight = line_of_sight(PlacedSquadron.at(point, self.m), None, (ship, zone), self.ships, self.obstacles,
                                  self.m.epsilon_mm)
            if sight.status != "blocked":
                return point
            nearest = nearest or point
        return nearest

    def nearest_enemy(self, point: Point) -> Point | None:
        """The point of the enemy ships' bases and the enemy squadrons' centres that is nearest to ``point``."""
        points = [closest_point_on_polygon(point, s.base) for s in self.enemy_ships]
        points += [s.centre for s in self.enemies]
        return min(points, key=lambda p: math.dist(point, p), default=None)

    def beside_ship(self, ship: PlacedShip) -> Spot | None:
        """A spot touching a friendly ship, between it and its nearest enemy or as near to there as is free."""
        radius, base = self.table.radius, ship.base
        if point_polygon_distance(self.me.centre, base) - radius > self.reach:
            return None
        centre = (ship.pose.x, ship.pose.y)
        enemy = self.nearest_enemy(centre)
        if enemy is None:
            return None
        # Seen from outside the base's corners, so that the way in always meets the base.
        outside = max(math.dist(centre, enemy), ship.bounding_radius + radius)
        for seen in _round(centre, enemy, outside, self.settings.search_angles_deg):
            side = closest_point_on_polygon(seen, base)
            point = next(_round(side, seen, radius + self.settings.contact_gap_mm, ()))
            if self.legal(point):
                return point
        return None

    def beside_squadron(self, friend: SquadronState) -> Spot | None:
        """A spot touching a friendly squadron, between it and its nearest enemy or as near to there as is free."""
        contact = 2 * self.table.radius
        if math.dist(self.me.centre, friend.centre) - contact > self.reach:
            return None
        enemy = self.nearest_enemy(friend.centre)
        if enemy is None:
            return None
        points = _round(friend.centre, enemy, contact + self.settings.contact_gap_mm, self.settings.search_angles_deg)
        return next(filter(self.legal, points), None)

    def ring(self) -> Iterator[Spot]:
        x, y = self.me.centre
        far, count = self.reach - self.settings.contact_gap_mm, self.settings.ring_directions
        for i in range(count if far > 0 else 0):
            angle = math.tau * i / count
            point = x + far * math.cos(angle), y + far * math.sin(angle)
            if self.legal(point):
                yield point

    def all(self) -> Iterator[tuple[Spot | None, bool]]:
        """Every suggestion in order, and whether it is a second one for the same enemy squadron."""
        yield self.me.centre, False
        for enemy in self.enemies:
            nearest, alone = self.engaging(enemy)
            yield nearest, False
            yield alone, True
        for ship in self.enemy_ships:
            for zone in ZONES:
                yield self.attacking(ship, zone), False
        for ship in self.friendly_ships:
            yield self.beside_ship(ship), False
        for friend in self.squadrons:
            if friend.owner == self.me.owner:
                yield self.beside_squadron(friend), False
        for point in self.ring():
            yield point, False


def suggested_moves(g: GameState, ctx: EngineContext, uid: int, reach_mm: float) -> tuple[Spot, ...]:
    """Spots worth a look for squadron ``uid`` to move to with its centre going at most ``reach_mm``, all legal.

    In order: staying; for each enemy squadron in reach the nearest spot that engages it, and the nearest that engages
    no other; for each enemy hull zone in reach the nearest spot at distance 1 of it (one the zone can be seen from, if
    there is one); beside each friendly ship, then squadron, in reach, on the side of its nearest enemy; a ring of
    directions at full speed. No spot comes twice. Past ``max_spots``, the second spots for an enemy squadron are left
    out first, then the others, each from the end.
    """
    moves = _Moves(g, ctx, uid, reach_mm)
    found: list[Spot] = []
    seconds: list[int] = []
    for point, second in moves.all():
        if point is not None and all(math.dist(point, p) > moves.m.epsilon_mm for p in found):
            if second:
                seconds.append(len(found))
            found.append(point)
    limit = moves.settings.max_spots
    left_out = set(seconds[::-1][:max(0, len(found) - limit)])
    return tuple(p for i, p in enumerate(found) if i not in left_out)[:limit]
