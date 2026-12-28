"""Firing arcs (Rules Reference p.6, p.11): arcs are infinite and include their lines."""

from __future__ import annotations

from .primitives import (
    Polygon,
    clip_polygon_halfplanes,
    closest_points,
    point_polygon_distance,
)
from .shapes import PlacedShip, PlacedSquadron

Target = tuple[PlacedShip, str] | PlacedSquadron


def in_arc(attacker: PlacedShip, zone: str, target: Target, eps: float) -> bool:
    if isinstance(target, PlacedSquadron):
        return point_polygon_distance(target.centre, attacker.arc_regions[zone]) <= target.radius + eps
    ship, target_zone = target
    # clip against the arc's half-planes pushed out by eps, so touching an arc line counts
    return bool(clip_polygon_halfplanes(ship.zones[target_zone], attacker.arc_halfplanes_loose[zone]))


def part_in_arc(attacker: PlacedShip, zone: str, target: tuple[PlacedShip, str], eps: float) -> Polygon | None:
    """The part of the target hull zone inside the attacking hull zone's arc, or None if none of it is.

    A target that only touches an arc line yields a one-point "polygon": the touching point.
    """
    ship, target_zone = target
    poly = ship.zones[target_zone]
    clipped = clip_polygon_halfplanes(poly, attacker.arc_halfplanes[zone])
    if clipped:
        return clipped
    if not in_arc(attacker, zone, target, eps):
        return None
    contact, _, _ = closest_points(poly, attacker.arc_regions[zone])
    return (contact,)
