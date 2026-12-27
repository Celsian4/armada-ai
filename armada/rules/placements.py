"""Where a squadron that a ship moved over may be placed, and the spots suggested for it.

Geometry only, like ``armada.rules.spots``, which passes the public names on. A placement touches that ship, is on the
table and overlaps nothing. The squadrons still waiting for a place are off the table. A spot is refused when it leaves
room beside the ship for fewer of them than there could be. The room is counted on the line the centre of a touching
base follows round the ship (``_Ring``): its stretches that nothing blocks are filled one base after another.

When the ship has no room for even one, a squadron is placed touching a squadron that touches the ship. When those have
none either (a ship in a crowded corner), it goes as near to the ship as there is room anywhere on the table
(``_Placement.nearest``). So there is always a spot, as long as the table has room for one more base.

Every check allows the measurements' ``epsilon_mm``. Suggestions stay ``contact_gap_mm`` clear where there is that much
room, but need the allowance to count as touching.
"""

from __future__ import annotations

import math
from collections.abc import Sequence
from functools import cached_property
from typing import TYPE_CHECKING

from armada.data.squadrons import squadron_spots
from armada.geometry.primitives import Point, Polygon, point_polygon_distance
from armada.rules.conditions import _squadron
from armada.rules.spot_table import LEAVES_NO_ROOM, NOT_TOUCHING, OFF_TABLE, Spot, _Table

if TYPE_CHECKING:
    from armada.engine.game import EngineContext
    from armada.engine.state import GameState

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

    def opposite(self, polygon: Polygon) -> list[float]:
        """Where a straight part of the line passes a corner of ``polygon``. It is nearest to it there or at an end."""
        out: list[float] = []
        for start, size, (x, y), dx, dy in self.edges:
            for px, py in polygon:
                out += self._on_edge(start, size, (px - x) * dx + (py - y) * dy)
        return out


def _cuts(ring: _Ring, table: _Table, spare: float) -> list[float]:
    """Where a base that follows ``ring`` comes ``spare`` near to something on ``table``, or leaves it, in order."""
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
    return sorted(set(cuts))


def _stretches(ring: _Ring, table: _Table, spare: float) -> list[tuple[float, float]]:
    """The stretches of ``ring`` where a base stays ``spare`` clear of everything on ``table`` (which must not hold what
    the ring goes round), from start to end; an end past the ring's length has gone round. A ring that is free all
    round is one stretch from 0."""
    cuts = _cuts(ring, table, spare) or [0.0]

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
        return self._from_ship(point) <= self.table.radius + self.eps

    @cached_property
    def touching(self) -> list[int]:
        """The squadrons that touch the ship."""
        return [uid for uid, centre in self.table.squadrons.items() if self.touches_ship(centre)]

    def _rings_of_touching(self, spare: float) -> list[tuple[_Ring, _Table]]:
        """The line at ``spare`` from each squadron that touches the ship, and what blocks it."""
        return [self._ring_round_squadron(uid, spare) for uid in self.touching]

    def _ring_round_squadron(self, uid: int, spare: float) -> tuple[_Ring, _Table]:
        table = self.table
        others = {u: centre for u, centre in table.squadrons.items() if u != uid}
        return (_Ring((table.squadrons[uid],), 2 * table.radius + spare, self.eps),
                _Table(table.radius, table.width, table.depth, table.ships, others))

    @cached_property
    def nearest(self) -> float | None:
        """How near to the ship (from its base to the centre) a base has room anywhere on the table; None when it has
        room beside the ship or a squadron that touches it.

        That spot lies behind something, seen from the ship: where two of the lines round what is on the table, or the
        table's margin, meet, or where a straight one passes a corner of the ship. (A round one turns away from the ship
        there, so it comes nearer towards its ends.)"""
        if self.before or any(_stretches(ring, table, self.spare)
                              for ring, table in self._rings_of_touching(self.spare)):
            return None
        return min(self._from_ship(p) for p in self._corners())

    def _from_ship(self, point: Point) -> float:
        return point_polygon_distance(point, self.base)

    def _corners(self) -> list[Point]:
        """The free ones of the spots that ``nearest`` compares."""
        table, spare = self.table, self.spare
        rings = [self._ring_round_squadron(uid, spare) for uid in table.squadrons]
        rings += [(_Ring(ship.base, table.radius + spare, self.eps), table.without_ship(uid))
                  for uid, ship in self.beside.ships.items()]
        points = [ring.at(at) for ring, others in rings for at in (*_cuts(ring, others, spare),
                                                                   *ring.opposite(self.base))]
        low, right, top = table.radius + spare, table.width - table.radius - spare, table.depth - table.radius - spare
        points += [(x, y) for x in (low, right) for y in (low, top)]
        points += [p for x, y in self.base for p in ((x, low), (x, top), (low, y), (right, y))]
        return [p for p in points if not table.off_table(p, self.eps) and table.overlapped(p, self.eps) is None]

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
        if self.before:
            return NOT_TOUCHING
        contact = 2 * table.radius + self.eps
        if any(math.dist(point, table.squadrons[uid]) <= contact for uid in self.touching):
            return None
        near = self.nearest is not None and self._from_ship(point) <= self.nearest + self.eps
        return None if near else NOT_TOUCHING

    def openings(self, spare: float, step: float) -> list[Spot]:
        """Legal spots every ``step`` mm along the free stretches, both ends included, ``spare`` from what they touch:
        round the ship or, when it is full, round each squadron that touches it."""
        rings = ([(_Ring(self.base, self.table.radius + spare, self.eps), self.beside)] if self.before
                 else self._rings_of_touching(spare))
        out: list[Spot] = []
        for ring, table in rings:
            for start, end in _stretches(ring, table, spare):
                steps = (start + step * i for i in range(math.ceil((end - start) / step)))
                for position in (*steps, end):
                    point = ring.at(position)
                    self._add(out, point)
        return out

    def _add(self, out: list[Spot], point: Point) -> None:
        """Put ``point`` in ``out`` if it is legal and not there yet."""
        if all(math.dist(point, p) > self.eps for p in out) and self.why_not(point) is None:
            out.append(point)

    def elsewhere(self) -> list[Spot]:
        """The legal spots when there is no room beside the ship nor beside what touches it: the nearest to the ship."""
        out: list[Spot] = []
        for point in self._corners():
            self._add(out, point)
        return out


def why_not_placed(g: GameState, ctx: EngineContext, uid: int, ship_uid: int, point: Spot,
                   waiting: Sequence[int]) -> str | None:
    """Why squadron ``uid``, which ship ``ship_uid`` moved over, may not be placed at ``point``, or None.

    When there is room neither beside the ship nor beside a squadron that touches it, only the nearest free spots to the
    ship are legal. ``waiting`` are the overlapped squadrons still to place (``uid`` may be among them): they are off
    the table.
    """
    return _Placement(g, ctx, uid, ship_uid, waiting).why_not(point)


def suggested_placements(g: GameState, ctx: EngineContext, uid: int, ship_uid: int,
                         waiting: Sequence[int]) -> tuple[Spot, ...]:
    """Legal spots for squadron ``uid``, which ship ``ship_uid`` moved over, from all round the ship, the nearest to
    where it stood first (``waiting`` as in ``why_not_placed``). At most ``max_spots``, evenly thinned.

    Never empty while the table has room for a base: see ``why_not_placed`` for the squadrons the ship has no room for.
    """
    settings = squadron_spots()
    placement = _Placement(g, ctx, uid, ship_uid, waiting)
    # The second only where an opening is too tight for the gap, the last only where there is no opening.
    found = (placement.openings(settings.contact_gap_mm, settings.placement_step_mm)
             or placement.openings(placement.spare, settings.placement_step_mm)
             or placement.elsewhere())
    if len(found) > settings.max_spots:
        found = [found[i * len(found) // settings.max_spots] for i in range(settings.max_spots)]
    old = _squadron(g, uid).centre
    return tuple(sorted(found, key=lambda p: math.dist(old, p)))
