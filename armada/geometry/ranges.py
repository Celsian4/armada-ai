"""Attack range and distance (Rules Reference p.11, p.15).

Lines on the ruler belong to the band nearer the zero end, so a distance equal to a band's
end is in that band. A squadron's base is measured as the circle it is, from either side.
"""

from __future__ import annotations

import math
from typing import Literal

from armada.data.config import Measurements

from .arcs import Target, in_arc, part_in_arc
from .primitives import (
    Polygon,
    circle_polygon_distance,
    closest_point_on_polygon,
    point_in_polygon,
    point_polygon_distance,
    polygon_distance,
    segment_in_circle,
)
from .shapes import Component, PlacedShip, PlacedSquadron, component_parts

RangeBand = Literal["close", "medium", "long", "beyond"]


def range_band(mm: float, m: Measurements) -> RangeBand:
    eps = m.epsilon_mm
    r = m.ruler
    if mm <= r.close_mm + eps:
        return "close"
    if mm <= r.medium_mm + eps:
        return "medium"
    if mm <= r.long_mm + eps:
        return "long"
    return "beyond"


def distance_band_of(mm: float, m: Measurements) -> int | None:
    for k, end in enumerate(m.distance.band_end_mm, start=1):
        if mm <= end + m.epsilon_mm:
            return k
    return None


def _poly_to_part_distance(zone: Polygon, part: Polygon) -> float:
    if len(part) == 1:
        return point_polygon_distance(part[0], zone)
    return polygon_distance(zone, part)


def attack_range(attacker: PlacedShip, zone: str, target: Target, m: Measurements) -> tuple[RangeBand, float]:
    """Range from the attacking hull zone to the closest in-arc point of the target.

    Returns ("beyond", inf) when no part of the target is in the arc.
    """
    if isinstance(target, PlacedSquadron):
        mm = _distance_to_base_in_arc(attacker, zone, target, m.epsilon_mm)
        return range_band(mm, m), mm
    part = part_in_arc(attacker, zone, target, m.epsilon_mm)
    if part is None:
        return "beyond", math.inf
    mm = _poly_to_part_distance(attacker.zones[zone], part)
    return range_band(mm, m), mm


def _distance_to_base_in_arc(ship: PlacedShip, zone: str, base: PlacedSquadron, eps: float) -> float:
    """From the hull zone to the closest point of the round base inside the zone's arc; inf when none of it is."""
    if not in_arc(ship, zone, base, eps):
        return math.inf
    polygon, arc = ship.zones[zone], ship.arc_regions[zone]
    mm = squadron_attack_distance(base, (ship, zone))
    if not mm:
        return mm  # the zone is inside its own arc
    (x, y), near = base.centre, closest_point_on_polygon(base.centre, polygon)
    share = base.radius / math.dist(base.centre, near)
    if point_in_polygon((x + (near[0] - x) * share, y + (near[1] - y) * share), arc, eps):
        return mm
    # The base's closest point is outside the arc, so the closest one inside is on an arc line.
    chords = [segment_in_circle(a, b, base.centre, base.radius) for a, b in zip(arc, (*arc[1:], arc[0]))]
    found = [polygon_distance(polygon, chord) for chord in chords if chord is not None]
    # With no line across it, the base only touches the arc, within the tolerance.
    return min(found) if found else point_polygon_distance(closest_point_on_polygon(base.centre, arc), polygon)


def squadron_attack_distance(attacker: PlacedSquadron, target: Target) -> float:
    """Squadrons attack all around them, measured from the closest point of the base (p.11)."""
    if isinstance(target, PlacedSquadron):
        return max(0.0, math.dist(attacker.centre, target.centre) - attacker.radius - target.radius)
    ship, zone = target
    return circle_polygon_distance(attacker.centre, attacker.radius, ship.zones[zone])


def component_distance(a: Component, b: Component) -> float:
    """Closest distance between two components' outlines (bases, obstacle pieces)."""
    best = math.inf
    for pa in component_parts(a):
        for pb in component_parts(b):
            if pa[0] == "poly" and pb[0] == "poly":
                d = polygon_distance(pa[1], pb[1])
            elif pa[0] == "poly" and pb[0] == "circle":
                d = circle_polygon_distance(pb[1], pb[2], pa[1])
            elif pb[0] == "poly" and pa[0] == "circle":
                d = circle_polygon_distance(pa[1], pa[2], pb[1])
            elif pa[0] == "circle" and pb[0] == "circle":
                d = max(0.0, math.dist(pa[1], pb[1]) - pa[2] - pb[2])
            if d < best:
                best = d
    return best


def distance_band(a: Component, b: Component, m: Measurements) -> int | None:
    """Distance 1-5 between two components, or None if beyond distance 5."""
    return distance_band_of(component_distance(a, b), m)
