"""Line of sight and obstruction (Rules Reference p.10, p.13).

Line of sight is traced between yellow targeting points (hull zones) or base centres
(squadrons). Tracing through one of the defender's other hull zones means no line of
sight. Other ships' bases and obstacles obstruct; squadrons never obstruct.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal, Sequence

from .arcs import Target
from .primitives import Point, point_segment_distance, segment_intersects_polygon, segment_length_inside
from .shapes import Obstacle, PlacedShip, PlacedSquadron

SightStatus = Literal["clear", "obstructed", "blocked"]


@dataclass(frozen=True)
class SightResult:
    status: SightStatus
    obstructed_by: tuple[object, ...] = ()


def _point(component: PlacedShip | PlacedSquadron, zone: str | None) -> Point:
    if isinstance(component, PlacedSquadron):
        return component.centre
    if zone is None:
        raise ValueError("a ship needs a hull zone to trace line of sight")
    return component.targeting[zone]


def _segment_hits_obstacle(a: Point, b: Point, ob: Obstacle, eps: float) -> bool:
    if ob.circle and point_segment_distance(ob.circle[0], a, b) <= ob.circle[1] + eps:
        return True
    return any(segment_intersects_polygon(a, b, piece, eps) for piece in ob.pieces)


def line_of_sight(
    attacker: PlacedShip | PlacedSquadron,
    attacker_zone: str | None,
    target: Target,
    ships: Sequence[PlacedShip],
    obstacles: Sequence[Obstacle],
    eps: float,
) -> SightResult:
    """Trace line of sight from the attacker to the target.

    ``ships`` may include the attacker and defender; they are skipped.
    """
    defender, defending_zone = (None, None) if isinstance(target, PlacedSquadron) else target
    a = _point(attacker, attacker_zone)
    if isinstance(target, PlacedSquadron):
        b = target.centre
    else:
        assert defender is not None and defending_zone is not None
        b = defender.targeting[defending_zone]

    if defender is not None:
        for z, poly in defender.zones.items():
            if z != defending_zone and segment_length_inside(a, b, poly) > eps:
                return SightResult("blocked")

    blockers: list[object] = []
    for s in ships:
        if s is attacker or s is defender:
            continue
        if segment_intersects_polygon(a, b, s.base, eps):
            blockers.append(s)
    for ob in obstacles:
        if _segment_hits_obstacle(a, b, ob, eps):
            blockers.append(ob)
    if blockers:
        return SightResult("obstructed", tuple(blockers))
    return SightResult("clear")
