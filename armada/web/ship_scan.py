"""A systematic search for a place where a ship can stand in its deployment zone, for when random tries find none.

The headings are tried in steps, from facing the other side of the table outwards, and for each heading the zone is
gone through in rows. A row is not tried point by point: everything on the table keeps the centre of the ship's base out
of one stretch of it (``_Shadow``), and the first point outside all of those stretches is a place. So a place is only
missed when it lies between two rows or two headings. The place found is checked with the measures every ship is placed
by.
"""

from __future__ import annotations

import math
from collections.abc import Iterator, Sequence

from armada.data.config import Measurements, PlayArea
from armada.geometry.overlap import components_overlap, in_deployment_zone, inside_play_area
from armada.geometry.primitives import Point, Polygon, Pose, ensure_ccw
from armada.geometry.shapes import Component, Part, PlacedShip, ShipShape, component_parts

Stretch = tuple[float, float]  # of a row: the x where it starts and where it ends


def free_pose(shape: ShipShape, player: int, play_area: PlayArea, m: Measurements, taken: Sequence[Component],
              step_mm: float, step_deg: float) -> Pose | None:
    """The first legal pose found for a ship of ``player`` clear of ``taken``, with rows ``step_mm`` and headings
    ``step_deg`` degrees apart; None when there is none. The same table always gives the same pose."""
    parts = [part for component in taken for part in component_parts(component)]
    depth = m.distance.band_end_mm[m.distance.deployment_distance - 1]
    low, high = ((play_area.setup_y0, depth) if player == 0
                 else (play_area.depth_mm - depth, play_area.setup_y1))
    for heading in _headings(player, step_deg):
        base = PlacedShip(shape, Pose(0.0, 0.0, heading)).base
        across, up = max(x for x, _ in base), max(y for _, y in base)
        left, right = play_area.setup_x0 + across, play_area.setup_x1 - across
        shadows = [_Shadow(part, base) for part in parts]
        for y in _rows(low + up, high - up, step_mm):
            x = _first_free(left, [stretch for shadow in shadows if (stretch := shadow.on_row(y)) is not None])
            if x > right:
                continue
            ship = PlacedShip(shape, Pose(x, y, heading))
            if (inside_play_area(ship, play_area, m.epsilon_mm) and in_deployment_zone(ship, play_area, player, m)
                    and not any(components_overlap(ship, other, m.epsilon_mm) for other in taken)):
                return ship.pose
    return None


def _headings(player: int, step_deg: float) -> Iterator[float]:
    """From facing the other side to a quarter turn either way: turned by half a circle, a base covers the same."""
    facing = math.pi / 2 if player == 0 else -math.pi / 2
    step, quarter = math.radians(step_deg), math.pi / 2
    yield facing
    for i in range(1, math.floor(quarter / step) + 1):
        yield facing + i * step
        yield facing - i * step


def _rows(low: float, high: float, step: float) -> Iterator[float]:
    """From ``low`` every ``step``, and ``high``."""
    if high < low:
        return
    for i in range(math.ceil((high - low) / step)):
        yield low + i * step
    yield high


def _first_free(x: float, stretches: list[Stretch]) -> float:
    """The first point from ``x`` on that is inside none of ``stretches``; their ends are free."""
    for start, end in sorted(stretches):
        if start >= x:
            break
        x = max(x, end)
    return x


class _Shadow:
    """The points where the centre of a ship's base may not be, because the base would overlap ``part``.

    ``base`` is the ship's base at its heading with its centre at the origin. It is symmetric about its centre, so the
    points are those of ``part`` and of the base laid at each of them: a convex shape, which meets a row in one stretch.
    """

    def __init__(self, part: Part, base: Polygon) -> None:
        self.half_planes: list[tuple[float, float, float]] = []  # (nx, ny, c): inside where nx x + ny y < c
        self.discs: list[Point] = []  # round these corners, for a circle
        self.edges: list[tuple[Point, Point]] = []  # between them
        self.radius = 0.0
        if part[0] == "poly":
            polygon = part[1]
            for nx, ny in (*_normals(polygon), *_normals(base)):
                self.half_planes.append((nx, ny, max(nx * x + ny * y for x, y in polygon)
                                         + max(nx * x + ny * y for x, y in base)))
            return
        (cx, cy), self.radius = part[1], part[2]
        base = ensure_ccw(base)
        self.discs = [(cx + x, cy + y) for x, y in base]
        for i, (nx, ny) in enumerate(_normals(base)):
            out_x, out_y = nx * self.radius, ny * self.radius
            (ax, ay), (bx, by) = self.discs[i], self.discs[(i + 1) % len(base)]
            self.edges.append(((ax + out_x, ay + out_y), (bx + out_x, by + out_y)))

    def on_row(self, y: float) -> Stretch | None:
        """The stretch of the row at ``y`` inside the shape, or None when the row passes it by."""
        return self._round_circle(y) if self.discs else self._round_polygon(y)

    def _round_polygon(self, y: float) -> Stretch | None:
        start, end = -math.inf, math.inf
        for nx, ny, c in self.half_planes:
            rest = c - ny * y
            if nx > 0:
                end = min(end, rest / nx)
            elif nx < 0:
                start = max(start, rest / nx)
            elif rest <= 0:
                return None
        return (start, end) if start < end else None

    def _round_circle(self, y: float) -> Stretch | None:
        start, end = math.inf, -math.inf
        for x, at in self.discs:
            square = self.radius ** 2 - (y - at) ** 2
            if square > 0:
                half = math.sqrt(square)
                start, end = min(start, x - half), max(end, x + half)
        for (ax, ay), (bx, by) in self.edges:
            if min(ay, by) <= y <= max(ay, by) and ay != by:
                x = ax + (bx - ax) * (y - ay) / (by - ay)
                start, end = min(start, x), max(end, x)
        return (start, end) if start < end else None


def _normals(polygon: Polygon) -> list[Point]:
    """The outward unit normal of each edge of a convex polygon, from its first point anticlockwise."""
    points = ensure_ccw(polygon)
    out = []
    for i, (ax, ay) in enumerate(points):
        bx, by = points[(i + 1) % len(points)]
        size = math.hypot(bx - ax, by - ay)
        out.append(((by - ay) / size, (ax - bx) / size))
    return out
