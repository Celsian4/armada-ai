"""Where a squadron may be put, and the spots suggested to it.

A spot is the centre of a squadron's base, in mm. This module is geometry only: it knows no turn, no speed and no
decision, reads public facts of the position and changes nothing. The flow that asks for a spot
(``Decision.open``) checks an answer with ``spot_of`` and then ``why_not`` or ``why_not_placed``, whose answer is None
for a legal spot or one of the reasons below.

**A move** (``why_not``) ends with the whole base on the table, within reach, overlapping no ship and no squadron.
Staying is always legal.

**A placement** (``why_not_placed``) is of a squadron that a ship moved over: touching that ship, on the table and
overlapping nothing. The squadrons still waiting for a place are off the table. A spot is refused when it leaves room
beside the ship for fewer of them than there could be. The room is counted on the line the centre of a touching base
follows round the ship (``_Ring``): its stretches that nothing blocks are filled one base after another. Only when there
is no room for even one may a squadron be placed touching a squadron that touches the ship instead.

Every check allows the measurements' ``epsilon_mm``, so a base that exactly touches another is legal whatever the
rounding. Suggested moves stay ``contact_gap_mm`` clear of it and are legal without that allowance; suggested
placements do too where there is that much room, but need it to count as touching.
"""

from __future__ import annotations

import math
from collections.abc import Hashable, Iterable, Iterator, Sequence
from functools import cached_property
from typing import TYPE_CHECKING

from armada.data.squadrons import squadron_spots
from armada.geometry.primitives import (Point, Polygon, circle_overlaps_polygon, closest_point_on_polygon,
                                        point_polygon_distance)
from armada.geometry.shapes import ZONES, PlacedShip, PlacedSquadron
from armada.geometry.sight import line_of_sight
from armada.rules.conditions import _squadron
from armada.rules.registry import SPOT_OPTION

if TYPE_CHECKING:
    from armada.data.config import Measurements
    from armada.engine.game import EngineContext
    from armada.engine.state import GameState, SquadronState

Spot = tuple[float, float]

NOT_A_SPOT = "not_a_spot"
OFF_TABLE = "off_table"
TOO_FAR = "too_far"
OVERLAPS_SHIP = "overlaps_ship"
OVERLAPS_SQUADRON = "overlaps_squadron"
NOT_TOUCHING = "not_touching"
LEAVES_NO_ROOM = "leaves_no_room"


def spot_payload(point: Spot) -> tuple[str, float, float]:
    """The answer that puts a squadron at ``point``."""
    return SPOT_OPTION, float(point[0]), float(point[1])


def spot_of(payload: Hashable) -> Spot:
    """The spot of an answer; ValueError unless it is one with exactly two finite floats."""
    if not isinstance(payload, tuple) or len(payload) != 3 or payload[0] != SPOT_OPTION:
        raise ValueError(NOT_A_SPOT)
    _, x, y = payload
    if type(x) is not float or type(y) is not float or not math.isfinite(x) or not math.isfinite(y):
        raise ValueError(NOT_A_SPOT)
    return x, y


# ---- what is in the way ----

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
        """Whether a base at ``point`` would be at distance 1 of ``enemy`` with nothing between their centres."""
        if math.dist(point, enemy.centre) > 2 * self.table.radius + _distance_1(self.m):
            return False
        sight = line_of_sight(PlacedSquadron.at(point, self.m), None, enemy.placed(self.m), self.ships,
                              self.obstacles, self.m.epsilon_mm)
        return sight.status == "clear"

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


# ---- the line round a ship ----

class _Ring:
    """The closed line at a distance round a convex polygon (or round a point), as positions in mm along it.

    It is made of the polygon's edges moved outwards and an arc round each corner. A crossing found up to ``eps`` past
    the end of one of these counts as at its end, so that rounding loses none where two of them join.
    """

    def __init__(self, core: Polygon, distance: float, eps: float) -> None:
        self.distance = distance
        self.eps = eps
        # An edge: where it starts, its length, its first point and its direction. An arc: where it starts, its length,
        # its corner and the direction from there to its first point, in radians.
        self.edges: list[tuple[float, float, Point, float, float]] = []
        self.arcs: list[tuple[float, float, Point, float]] = []
        self.length = 0.0
        if len(core) == 1:
            self.length = math.tau * distance
            self.arcs.append((0.0, self.length, core[0], 0.0))
            return
        count = len(core)
        ways = []
        for i in range(count):
            (ax, ay), (bx, by) = core[i], core[(i + 1) % count]
            size = math.hypot(bx - ax, by - ay)
            ways.append(((bx - ax) / size, (by - ay) / size, size))
        for i, (dx, dy, size) in enumerate(ways):
            x, y = core[i]
            self.edges.append((self.length, size, (x + dy * distance, y - dx * distance), dx, dy))
            self.length += size
            nx, ny, _ = ways[(i + 1) % count]
            turn = math.atan2(dx * ny - dy * nx, dx * nx + dy * ny)
            self.arcs.append((self.length, turn * distance, core[(i + 1) % count], math.atan2(-dx, dy)))
            self.length += turn * distance

    def at(self, position: float) -> Point:
        position %= self.length
        for start, size, (x, y), dx, dy in self.edges:
            if start <= position <= start + size:
                return x + dx * (position - start), y + dy * (position - start)
        start, _, (x, y), angle = max((arc for arc in self.arcs if arc[0] <= position), key=lambda arc: arc[0])
        angle += (position - start) / self.distance
        return x + self.distance * math.cos(angle), y + self.distance * math.sin(angle)

    def _on_edge(self, start: float, size: float, along: float) -> list[float]:
        """The position ``along`` an edge, if it is on it."""
        return [start + min(max(along, 0.0), size)] if -self.eps <= along <= size + self.eps else []

    def _on_arc(self, arc: tuple[float, float, Point, float], angle: float) -> list[float]:
        """The position of the arc's point in direction ``angle``, if the arc has one."""
        start, size, _, first = arc
        along = (angle - first) % math.tau * self.distance
        if along > size + self.eps:
            along -= math.tau * self.distance  # just before the start, or not on the arc at all
        return [start + min(max(along, 0.0), size)] if along >= -self.eps else []

    def meets_circle(self, centre: Point, radius: float) -> list[float]:
        """Where the line crosses a circle."""
        out: list[float] = []
        for start, size, (x, y), dx, dy in self.edges:
            along = (centre[0] - x) * dx + (centre[1] - y) * dy
            off = (centre[0] - x) * dy - (centre[1] - y) * dx
            if abs(off) < radius:
                half = math.sqrt(radius * radius - off * off)
                out += self._on_edge(start, size, along - half) + self._on_edge(start, size, along + half)
        for arc in self.arcs:
            x, y = arc[2]
            apart = math.hypot(centre[0] - x, centre[1] - y)
            if apart and abs(radius - self.distance) < apart < radius + self.distance:
                towards = math.atan2(centre[1] - y, centre[0] - x)
                cosine = (apart * apart + self.distance ** 2 - radius * radius) / (2 * apart * self.distance)
                half = math.acos(max(-1.0, min(1.0, cosine)))
                out += self._on_arc(arc, towards - half) + self._on_arc(arc, towards + half)
        return out

    def meets_line(self, point: Point, nx: float, ny: float) -> list[float]:
        """Where the line round crosses the straight line through ``point`` with the unit normal (nx, ny)."""
        out: list[float] = []
        for start, size, (x, y), dx, dy in self.edges:
            across = dx * nx + dy * ny
            if across:
                out += self._on_edge(start, size, ((point[0] - x) * nx + (point[1] - y) * ny) / across)
        for arc in self.arcs:
            off = (point[0] - arc[2][0]) * nx + (point[1] - arc[2][1]) * ny
            if abs(off) < self.distance:
                towards, half = math.atan2(ny, nx), math.acos(off / self.distance)
                out += self._on_arc(arc, towards - half) + self._on_arc(arc, towards + half)
        return out


def _stretches(ring: _Ring, table: _Table, spare: float) -> list[tuple[float, float]]:
    """The stretches of ``ring`` where a base stays ``spare`` clear of everything on ``table`` (which must not hold what
    the ring goes round), from start to end; an end past the ring's length has gone round. A ring that is free all
    round is one stretch from 0."""
    clear = table.radius + spare
    cuts: list[float] = []
    for centre in table.squadrons.values():
        cuts += ring.meets_circle(centre, clear + table.radius)
    for ship in table.ships.values():
        base = ship.base
        for i, (ax, ay) in enumerate(base):
            bx, by = base[(i + 1) % len(base)]
            size = math.hypot(bx - ax, by - ay)
            nx, ny = (by - ay) / size, (ax - bx) / size
            cuts += ring.meets_circle((ax, ay), clear)
            cuts += ring.meets_line((ax + nx * clear, ay + ny * clear), nx, ny)
    cuts += ring.meets_line((clear, clear), 1.0, 0.0) + ring.meets_line((clear, clear), 0.0, 1.0)
    far = (table.width - clear, table.depth - clear)
    cuts += ring.meets_line(far, 1.0, 0.0) + ring.meets_line(far, 0.0, 1.0)
    cuts = sorted(set(cuts)) or [0.0]

    # Between two cuts everything is free or nothing is: the middle tells which.
    ends = [*cuts[1:], cuts[0] + ring.length]
    middles = [ring.at((a + b) / 2) for a, b in zip(cuts, ends)]
    free = [not table.off_table(p, -spare) and table.overlapped(p, -spare) is None for p in middles]
    if all(free):
        return [(0.0, ring.length)]
    out: list[tuple[float, float]] = []
    first = free.index(False)
    for i in range(first, first + len(cuts)):
        k = i % len(cuts)
        if not free[k]:
            continue
        if free[k - 1]:  # goes on from the one before
            out[-1] = (out[-1][0], out[-1][1] + ends[k] - cuts[k])
        else:
            out.append((cuts[k], ends[k]))
    return out


def _fits(ring: _Ring, stretches: Sequence[tuple[float, float]], apart: float) -> int:
    """How many bases have room on the stretches of a ring, their centres ``apart`` from each other.

    From the start of a stretch, each next one goes at the first free point far enough from the last, until the first
    is in the way. The most that any start gives is the most there is room for, since any arrangement can be moved back
    until one base is at the start of a stretch.
    """
    best = 0
    ahead = sorted([*stretches, *((a + ring.length, b + ring.length) for a, b in stretches)])
    for start, _ in stretches:
        count, position, last = 1, start, None
        while True:
            crossings = sorted((p - position) % ring.length for p in ring.meets_circle(ring.at(position), apart))
            if not crossings:
                break  # the ring is too small for a second one
            if last is None:
                last = start + crossings[-1]
            wanted = position + crossings[0]
            position = next((max(a, wanted) for a, b in ahead if b >= wanted), math.inf)
            if position > last:
                break
            count += 1
        best = max(best, count)
    return best


# ---- placements ----

class _Placement:
    """The places of one squadron that a ship moved over, with the others that still wait for one."""

    def __init__(self, g: GameState, ctx: EngineContext, uid: int, ship_uid: int, waiting: Sequence[int]) -> None:
        to_place = {uid, *waiting}
        self.uid = uid
        self.count = len(to_place)
        self.eps = ctx.measurements.epsilon_mm
        self.table = _Table.of(g, ctx, to_place)
        self.beside = self.table.without_ship(ship_uid)  # what blocks the line round the ship
        self.base = self.table.ships[ship_uid].base
        # Counted with half the allowance, so that every place counted stays legal whatever the rounding.
        self.spare = -self.eps / 2
        self.ring = _Ring(self.base, self.table.radius + self.spare, self.eps)

    def room(self, table: _Table) -> int:
        return _fits(self.ring, _stretches(self.ring, table, self.spare), 2 * table.radius + self.spare)

    @cached_property
    def before(self) -> int:
        """How many bases have room beside the ship as things stand."""
        return self.room(self.beside)

    def touches_ship(self, point: Point) -> bool:
        return point_polygon_distance(point, self.base) <= self.table.radius + self.eps

    @cached_property
    def touching(self) -> list[int]:
        """The squadrons that touch the ship."""
        return [uid for uid, centre in self.table.squadrons.items() if self.touches_ship(centre)]

    def why_not(self, point: Point) -> str | None:
        table = self.table
        if table.off_table(point, self.eps):
            return OFF_TABLE
        reason = table.overlapped(point, self.eps)
        if reason is not None:
            return reason
        if self.touches_ship(point):
            if self.count == 1:
                return None  # nobody is left to need room
            after = self.room(self.beside.with_squadron(self.uid, point))
            return LEAVES_NO_ROOM if 1 + after < min(self.count, self.before) else None
        contact = 2 * table.radius + self.eps
        if any(math.dist(point, table.squadrons[uid]) <= contact for uid in self.touching) and not self.before:
            return None
        return NOT_TOUCHING

    def openings(self, spare: float, step: float) -> list[Spot]:
        """Legal spots every ``step`` mm along the free stretches, both ends included, ``spare`` from what they touch:
        round the ship or, when it is full, round each squadron that touches it."""
        radius = self.table.radius
        if self.before:
            rings = [(_Ring(self.base, radius + spare, self.eps), self.beside)]
        else:
            rings = []
            for uid in self.touching:
                others = {u: centre for u, centre in self.table.squadrons.items() if u != uid}
                table = _Table(radius, self.table.width, self.table.depth, self.table.ships, others)
                rings.append((_Ring((self.table.squadrons[uid],), 2 * radius + spare, self.eps), table))
        out: list[Spot] = []
        for ring, table in rings:
            for start, end in _stretches(ring, table, spare):
                steps = (start + step * i for i in range(math.ceil((end - start) / step)))
                for position in (*steps, end):
                    point = ring.at(position)
                    if all(math.dist(point, p) > self.eps for p in out) and self.why_not(point) is None:
                        out.append(point)
        return out


def why_not_placed(g: GameState, ctx: EngineContext, uid: int, ship_uid: int, point: Spot,
                   waiting: Sequence[int]) -> str | None:
    """Why squadron ``uid``, which ship ``ship_uid`` moved over, may not be placed at ``point``, or None.

    ``waiting`` are the overlapped squadrons still to place (``uid`` may be among them): they are off the table.
    """
    return _Placement(g, ctx, uid, ship_uid, waiting).why_not(point)


def suggested_placements(g: GameState, ctx: EngineContext, uid: int, ship_uid: int,
                         waiting: Sequence[int]) -> tuple[Spot, ...]:
    """Legal spots for squadron ``uid``, which ship ``ship_uid`` moved over, from all round the ship, the nearest to
    where it stood first (``waiting`` as in ``why_not_placed``). At most ``max_spots``, evenly thinned.

    Empty only when neither the ship nor any squadron that touches it has room for a base.
    """
    settings = squadron_spots()
    placement = _Placement(g, ctx, uid, ship_uid, waiting)
    # The second only where an opening is too tight for the gap.
    found = (placement.openings(settings.contact_gap_mm, settings.placement_step_mm)
             or placement.openings(placement.spare, settings.placement_step_mm))
    if len(found) > settings.max_spots:
        found = [found[i * len(found) // settings.max_spots] for i in range(settings.max_spots)]
    old = _squadron(g, uid).centre
    return tuple(sorted(found, key=lambda p: math.dist(old, p)))
