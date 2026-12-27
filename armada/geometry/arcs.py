"""Firing arcs (Rules Reference p.6, p.11): arcs are infinite and include their lines."""

from __future__ import annotations

from .primitives import (
    Polygon,
    clip_polygon_halfplanes,
    closest_point_on_polygon,
    closest_points,
    point_polygon_distance,
)
from .shapes import PlacedShip, PlacedSquadron

Target = tuple[PlacedShip, str] | PlacedSquadron


def target_polygon(target: Target) -> Polygon:
    """The outline that is clipped to an arc: a hull zone, or a polygon in a squadron's base (no range is measured to
    that one)."""
    if isinstance(target, PlacedSquadron):
        return target.clip_polygon
    ship, zone = target
    return ship.zones[zone]


def in_arc(attacker: PlacedShip, zone: str, target: Target, eps: float) -> bool:
    if isinstance(target, PlacedSquadron):
        return point_polygon_distance(target.centre, attacker.arc_regions[zone]) <= target.radius + eps
    # clip against the arc's half-planes pushed out by eps, so touching an arc line counts
    return bool(clip_polygon_halfplanes(target_polygon(target), attacker.arc_halfplanes_loose[zone]))


def part_in_arc(attacker: PlacedShip, zone: str, target: Target, eps: float) -> Polygon | None:
    """The part of the target inside the attacking hull zone's arc, or None if none of it is.

    A target that only touches an arc line yields a one-point "polygon": the touching point.
    """
    poly = target_polygon(target)
    clipped = clip_polygon_halfplanes(poly, attacker.arc_halfplanes[zone])
    if clipped:
        return clipped
    if not in_arc(attacker, zone, target, eps):
        return None
    region = attacker.arc_regions[zone]
    if isinstance(target, PlacedSquadron):
        # the circle reaches the arc although its inscribed polygon does not: use the region's nearest point
        return (closest_point_on_polygon(target.centre, region),)
    contact, _, _ = closest_points(poly, region)
    return (contact,)
