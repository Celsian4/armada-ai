"""Overlap, table bounds, deployment and squadron reach (Rules Reference p.5, p.14, p.16, p.20-21)."""

from __future__ import annotations

import math
from typing import Literal, Sequence

from armada.data.config import Measurements, PlayArea

from .primitives import circle_overlaps_polygon, polygons_overlap
from .shapes import Component, PlacedSquadron, component_parts


def components_overlap(a: Component, b: Component, eps: float) -> bool:
    """True if the outlines overlap. Touching is not overlapping."""
    for pa in component_parts(a):
        for pb in component_parts(b):
            if pa[0] == "poly" and pb[0] == "poly":
                hit = polygons_overlap(pa[1], pb[1], eps)
            elif pa[0] == "poly" and pb[0] == "circle":
                hit = circle_overlaps_polygon(pb[1], pb[2], pa[1], eps)
            elif pb[0] == "poly" and pa[0] == "circle":
                hit = circle_overlaps_polygon(pa[1], pa[2], pb[1], eps)
            elif pa[0] == "circle" and pb[0] == "circle":
                hit = math.dist(pa[1], pb[1]) < pa[2] + pb[2] - eps
            if hit:
                return True
    return False


def overlapping(component: Component, others: Sequence[Component], eps: float) -> list[Component]:
    """The other components this one overlaps, in the order given."""
    return [o for o in others if o is not component and components_overlap(component, o, eps)]


def _bounds(c: Component) -> tuple[float, float, float, float]:
    xs: list[float] = []
    ys: list[float] = []
    for part in component_parts(c):
        if part[0] == "poly":
            xs.extend(p[0] for p in part[1])
            ys.extend(p[1] for p in part[1])
        else:
            (cx, cy), r = part[1], part[2]
            xs.extend((cx - r, cx + r))
            ys.extend((cy - r, cy + r))
    return min(xs), min(ys), max(xs), max(ys)


def _within(c: Component, x0: float, y0: float, x1: float, y1: float, eps: float) -> bool:
    bx0, by0, bx1, by1 = _bounds(c)
    return bx0 >= x0 - eps and by0 >= y0 - eps and bx1 <= x1 + eps and by1 <= y1 + eps


def inside_play_area(c: Component, play_area: PlayArea, eps: float) -> bool:
    """True if the whole base is on the table (touching the edge counts as on)."""
    return _within(c, 0.0, 0.0, play_area.width_mm, play_area.depth_mm, eps)


def in_setup_area(c: Component, play_area: PlayArea, eps: float) -> bool:
    return _within(c, play_area.setup_x0, play_area.setup_y0, play_area.setup_x1, play_area.setup_y1, eps)


def in_deployment_zone(c: Component, play_area: PlayArea, player: Literal[0, 1], m: Measurements) -> bool:
    """Inside the setup area and wholly within the deployment distance (measurements) of the player's long edge.

    Player 0 sits at the y = 0 edge, player 1 at the far edge.
    """
    if not in_setup_area(c, play_area, m.epsilon_mm):
        return False
    _, by0, _, by1 = _bounds(c)
    far = by1 if player == 0 else play_area.depth_mm - by0
    return far <= m.distance.band_end_mm[m.distance.deployment_distance - 1] + m.epsilon_mm


def squadron_move_reach(sq: PlacedSquadron, speed: int, m: Measurements) -> float:
    """Farthest the squadron's centre can move at this speed.

    The ruler's distance-1 end touches the base, and the base may not cross the end of the
    band matching the speed, so the centre moves at most that band's end.
    """
    if speed <= 0:
        return 0.0
    bands = m.distance.band_end_mm
    return bands[min(speed, len(bands)) - 1]


def squadron_can_reach(sq: PlacedSquadron, speed: int, point: tuple[float, float], m: Measurements) -> bool:
    return math.dist(sq.centre, point) <= squadron_move_reach(sq, speed, m) + m.epsilon_mm
