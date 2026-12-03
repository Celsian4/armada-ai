"""Ship, squadron and obstacle shapes, in their own frame and placed on the table."""

from __future__ import annotations

import math
from collections.abc import Mapping
from dataclasses import dataclass
from functools import cached_property
from typing import Literal

from armada.data.config import Measurements, ObstacleSpec, ShipGeometry

from .primitives import (
    Point,
    Polygon,
    Pose,
    clip_polygon_halfplanes,
    ensure_ccw,
    polygon_centroid,
    regular_polygon,
    transform_polygon,
)

ZONES = ("front", "left", "right", "rear")
HalfPlane = tuple[Point, Point]  # (origin, direction): keep the left side


def _rect(length: float, width: float) -> Polygon:
    hl, hw = length / 2, width / 2
    return ((-hl, -hw), (hl, -hw), (hl, hw), (-hl, hw))


def _perimeter_param(p: Point, rect: Polygon) -> float:
    """Position of a point on the rectangle's boundary, measured CCW from corner 0."""
    total = 0.0
    n = len(rect)
    best = (math.inf, 0.0)
    for i in range(n):
        a, b = rect[i], rect[(i + 1) % n]
        edge = math.dist(a, b)
        dx, dy = b[0] - a[0], b[1] - a[1]
        t = ((p[0] - a[0]) * dx + (p[1] - a[1]) * dy) / (edge * edge)
        t = min(1.0, max(0.0, t))
        q = (a[0] + t * dx, a[1] + t * dy)
        d = math.dist(p, q)
        if d < best[0]:
            best = (d, total + t * edge)
        total += edge
    return best[1]


def _corners_between(start: Point, end: Point, rect: Polygon) -> list[Point]:
    """Corners of ``rect`` met walking CCW along its boundary from ``start`` to ``end``."""
    perim = sum(math.dist(rect[i], rect[(i + 1) % len(rect)]) for i in range(len(rect)))
    s, e = _perimeter_param(start, rect), _perimeter_param(end, rect)
    span = (e - s) % perim
    corners = []
    acc = 0.0
    params = []
    for i in range(len(rect)):
        params.append((acc, rect[i]))
        acc += math.dist(rect[i], rect[(i + 1) % len(rect)])
    for param, corner in params:
        offset = (param - s) % perim
        if 0 < offset < span:
            corners.append((offset, corner))
    return [c for _, c in sorted(corners)]


def _halfplane_containing(origin: Point, through: Point, inside: Point) -> HalfPlane:
    d = (through[0] - origin[0], through[1] - origin[1])
    side = d[0] * (inside[1] - origin[1]) - d[1] * (inside[0] - origin[0])
    return (origin, d) if side >= 0 else (origin, (-d[0], -d[1]))


@dataclass(frozen=True, eq=False)
class ShipShape:
    """A ship type's shapes in its own frame: origin at the base centre, +x forward, +y left."""

    ship_id: str
    base_size: str
    base: Polygon
    token: Polygon
    zones: dict[str, Polygon]
    arc_halfplanes: dict[str, tuple[HalfPlane, ...]]
    arc_halfplanes_loose: dict[str, tuple[HalfPlane, ...]]
    arc_regions: dict[str, Polygon]
    targeting: dict[str, Point]
    length_mm: float
    width_mm: float
    epsilon_mm: float

    @classmethod
    def build(cls, geom: ShipGeometry, m: Measurements) -> ShipShape:
        size = m.bases[geom.base_size]
        lt = size.length_mm - 2 * size.token_inset_mm
        wt = size.width_mm - 2 * size.token_inset_mm

        def local(frac: tuple[float, float]) -> Point:
            return ((frac[0] - 0.5) * lt, (frac[1] - 0.5) * wt)

        token = _rect(lt, wt)
        inner_f, inner_r = local(geom.inner_points["front"]), local(geom.inner_points["rear"])
        fl, fr = local(geom.arc_points["front_left"]), local(geom.arc_points["front_right"])
        rl, rr = local(geom.arc_points["rear_left"]), local(geom.arc_points["rear_right"])

        def walk(a: Point, b: Point) -> list[Point]:
            return [a, *_corners_between(a, b, token), b]

        zones = {
            "front": ensure_ccw((inner_f, *walk(fr, fl))),
            "left": ensure_ccw((inner_f, *walk(fl, rl), inner_r)),
            "rear": ensure_ccw((inner_r, *walk(rl, rr))),
            "right": ensure_ccw((inner_r, *walk(rr, fr), inner_f)),
        }
        zones = {z: tuple(dict.fromkeys(poly)) for z, poly in zones.items()}  # drop repeated points

        centroids = {z: polygon_centroid(p) for z, p in zones.items()}
        halfplanes: dict[str, tuple[HalfPlane, ...]] = {
            "front": (
                _halfplane_containing(inner_f, fl, centroids["front"]),
                _halfplane_containing(inner_f, fr, centroids["front"]),
            ),
            "rear": (
                _halfplane_containing(inner_r, rl, centroids["rear"]),
                _halfplane_containing(inner_r, rr, centroids["rear"]),
            ),
        }
        for z, (fp, rp) in (("left", (fl, rl)), ("right", (fr, rr))):
            planes = [
                _halfplane_containing(inner_f, fp, centroids[z]),
                _halfplane_containing(inner_r, rp, centroids[z]),
            ]
            if inner_f != inner_r:
                planes.append(_halfplane_containing(inner_r, inner_f, centroids[z]))
            halfplanes[z] = tuple(planes)

        def loosen(hp: HalfPlane) -> HalfPlane:
            (ox, oy), (dx, dy) = hp
            n = math.hypot(dx, dy)
            return ((ox + dy / n * m.epsilon_mm, oy - dx / n * m.epsilon_mm), (dx, dy))

        loose = {z: tuple(loosen(hp) for hp in hps) for z, hps in halfplanes.items()}

        extent = m.arc_extent_mm
        big = _rect(2 * extent, 2 * extent)
        regions = {z: clip_polygon_halfplanes(big, hp) for z, hp in halfplanes.items()}

        return cls(
            ship_id=geom.ship_id,
            base_size=geom.base_size,
            base=_rect(size.length_mm, size.width_mm),
            token=token,
            zones=zones,
            arc_halfplanes=halfplanes,
            arc_halfplanes_loose=loose,
            arc_regions=regions,
            targeting={z: local(p) for z, p in geom.targeting_points.items()},
            length_mm=size.length_mm,
            width_mm=size.width_mm,
            epsilon_mm=m.epsilon_mm,
        )


class _PerZone(Mapping):
    """A read-only dict keyed by hull zone that computes each entry on first access."""

    __slots__ = ("_fn", "_keys", "_cache")

    def __init__(self, fn, keys):
        self._fn = fn
        self._keys = keys
        self._cache = {}

    def __getitem__(self, zone):
        try:
            return self._cache[zone]
        except KeyError:
            if zone not in self._keys:
                raise
            value = self._cache[zone] = self._fn(zone)
            return value

    def __iter__(self):
        return iter(self._keys)

    def __len__(self):
        return len(self._keys)


class PlacedShip:
    """A ship shape at a pose. World-frame shapes are computed on first use and cached."""

    __slots__ = ("shape", "pose", "__dict__")

    def __init__(self, shape: ShipShape, pose: Pose):
        self.shape = shape
        self.pose = pose

    def __repr__(self) -> str:
        return f"PlacedShip({self.shape.ship_id!r}, {self.pose})"

    @cached_property
    def _cos_sin(self) -> tuple[float, float]:
        return math.cos(self.pose.heading), math.sin(self.pose.heading)

    def _halfplanes(self, local: tuple[HalfPlane, ...]) -> tuple[HalfPlane, ...]:
        c, s = self._cos_sin
        apply = self.pose.apply
        return tuple((apply(o), (c * d[0] - s * d[1], s * d[0] + c * d[1])) for o, d in local)

    @cached_property
    def base(self) -> Polygon:
        return transform_polygon(self.shape.base, self.pose)

    @cached_property
    def token(self) -> Polygon:
        return transform_polygon(self.shape.token, self.pose)

    @cached_property
    def zones(self) -> Mapping[str, Polygon]:
        return _PerZone(lambda z: transform_polygon(self.shape.zones[z], self.pose), ZONES)

    @cached_property
    def arc_halfplanes(self) -> Mapping[str, tuple[HalfPlane, ...]]:
        return _PerZone(lambda z: self._halfplanes(self.shape.arc_halfplanes[z]), ZONES)

    @cached_property
    def arc_halfplanes_loose(self) -> Mapping[str, tuple[HalfPlane, ...]]:
        """Arc half-planes moved outwards by the tolerance, so a target touching a line counts."""
        return _PerZone(lambda z: self._halfplanes(self.shape.arc_halfplanes_loose[z]), ZONES)

    @cached_property
    def arc_regions(self) -> Mapping[str, Polygon]:
        return _PerZone(lambda z: transform_polygon(self.shape.arc_regions[z], self.pose), ZONES)

    @cached_property
    def targeting(self) -> Mapping[str, Point]:
        return _PerZone(lambda z: self.pose.apply(self.shape.targeting[z]), ZONES)

    @cached_property
    def bounding_radius(self) -> float:
        return math.hypot(self.shape.length_mm, self.shape.width_mm) / 2


@dataclass(frozen=True, eq=False)
class PlacedSquadron:
    centre: Point
    radius: float
    clip_sides: int

    @classmethod
    def at(cls, centre: Point, m: Measurements) -> PlacedSquadron:
        return cls(centre, m.squadron_base.radius_mm, m.squadron_base.clip_polygon_sides)

    @cached_property
    def clip_polygon(self) -> Polygon:
        """Inscribed polygon, used only to clip the base to a firing arc."""
        return regular_polygon(self.centre, self.radius, self.clip_sides)


@dataclass(frozen=True, eq=False)
class Obstacle:
    name: str
    kind: str
    pieces: tuple[Polygon, ...]
    circle: tuple[Point, float] | None

    @classmethod
    def place(cls, spec: ObstacleSpec, pose: Pose) -> Obstacle:
        pieces = tuple(ensure_ccw(transform_polygon(p, pose)) for p in spec.pieces)
        circle = ((pose.x, pose.y), spec.radius_mm) if spec.radius_mm else None
        return cls(spec.name, spec.kind, pieces, circle)


Component = PlacedShip | PlacedSquadron | Obstacle
Part = tuple[Literal["poly"], Polygon] | tuple[Literal["circle"], Point, float]  # ("poly", polygon) or ("circle", centre, radius)


def component_parts(c: Component) -> tuple[Part, ...]:
    """The solid outline of a component: a ship's whole base, a squadron's base, an obstacle's pieces."""
    if isinstance(c, PlacedShip):
        return (("poly", c.base),)
    if isinstance(c, PlacedSquadron):
        return (("circle", c.centre, c.radius),)
    parts: list[Part] = [("poly", p) for p in c.pieces]
    if c.circle:
        parts.append(("circle", c.circle[0], c.circle[1]))
    return tuple(parts)
