import math

import pytest
from hypothesis import assume, given, settings
from hypothesis import strategies as st
from shapely.geometry import Point as SPoint
from shapely.geometry import Polygon as SPolygon

from armada.geometry.arcs import in_arc, part_in_arc
from armada.geometry.primitives import Pose, point_in_polygon, polygon_distance
from armada.geometry.ranges import (
    attack_range, component_distance, distance_band, range_band, squadron_attack_distance,
)
from armada.geometry.shapes import ZONES, PlacedShip, PlacedSquadron

from .conftest import LAYOUTS, STARTER_SHIPS


def _front_left_line(ship):
    (o, d) = ship.arc_halfplanes["front"][0]
    return o, d


def test_squadron_tangent_to_arc_line_is_in_arc(shapes, m):
    ship = PlacedShip(shapes["cr90-corvette-a"], Pose(0.0, 0.0, 0.0))
    for o, d in ship.arc_halfplanes["front"]:
        n = math.hypot(*d)
        ux, uy = d[0] / n, d[1] / n
        out = (uy, -ux)  # right of the direction = outside the half-plane
        r = m.squadron_base.radius_mm
        sign = 1.0 if ux > 0 else -1.0  # walk along the ray that leaves the ship forwards
        along = (o[0] + sign * ux * 150, o[1] + sign * uy * 150)
        touching = PlacedSquadron.at((along[0] + out[0] * r, along[1] + out[1] * r), m)
        apart = PlacedSquadron.at((along[0] + out[0] * (r + 0.01), along[1] + out[1] * (r + 0.01)), m)
        assert in_arc(ship, "front", touching, m.epsilon_mm)
        assert not in_arc(ship, "front", apart, m.epsilon_mm)


def _arcs_with(shape, point, eps):
    """The zones whose arc has the point, which the arc region and the half-planes agree on."""
    found = {z for z in ZONES if point_in_polygon(point, shape.arc_regions[z], eps)}
    assert found == {z for z in ZONES if all(_keeps(hp, point) for hp in shape.arc_halfplanes[z])}
    return found


def _keeps(halfplane, point):
    (ox, oy), (dx, dy) = halfplane
    return dx * (point[1] - oy) - dy * (point[0] - ox) >= 0


@pytest.mark.parametrize("layout", LAYOUTS)
def test_arcs_of_every_layout(layouts, m, layout):
    shape = layouts[layout]
    far = m.ruler.long_mm
    for zone, point in {"front": (far, 0.0), "rear": (-far, 0.0), "left": (0.0, far), "right": (0.0, -far)}.items():
        assert _arcs_with(shape, point, m.epsilon_mm) == {zone}
        ship, squadron = PlacedShip(shape, Pose(0.0, 0.0, 0.0)), PlacedSquadron.at(point, m)
        assert [z for z in ZONES if in_arc(ship, z, squadron, m.epsilon_mm)] == [zone]


def test_crosswise_arc_lines_start_at_their_sides_inner_point(layouts, m):
    shape = layouts["crosswise"]
    (ox, oy), (dx, dy) = shape.arc_halfplanes["left"][0]  # the front-left line, from the left inner point
    assert oy > 0
    sign = math.copysign(1.0, dx)  # forwards
    length = math.hypot(dx, dy)
    ux, uy = sign * dx / length, sign * dy / length
    x, y = ox + ux, oy + uy  # on the line, one millimetre out
    assert _arcs_with(shape, (x - 0.1 * uy, y + 0.1 * ux), m.epsilon_mm) == {"left"}
    assert _arcs_with(shape, (x + 0.1 * uy, y - 0.1 * ux), m.epsilon_mm) == {"front"}


@pytest.mark.parametrize("zone, behind", [("front", "rear"), ("rear", "front")])
def test_the_crosswise_line_bounds_the_front_and_rear_arcs(layouts, m, zone, behind):
    shape = layouts["crosswise"]
    point = (-1.0 if zone == "front" else 1.0, 0.0)  # just behind the line between the inner points
    lines = shape.arc_halfplanes[zone]
    assert len(lines) == 3 and [_keeps(hp, point) for hp in lines] == [True, True, False]
    assert _arcs_with(shape, point, m.epsilon_mm) == {behind}
    assert len(shape.arc_halfplanes["left"]) == len(shape.arc_halfplanes["right"]) == 2


def test_range_uses_only_the_in_arc_part(shapes, m):
    """Review Focus 1: the defender's closest corner is outside the arc, so range is longer."""
    attacker = PlacedShip(shapes["victory-ii-class-star-destroyer"], Pose(0.0, 0.0, 0.0))
    target_shape = shapes["cr90-corvette-a"]
    region = SPolygon(attacker.arc_regions["front"])
    found = False
    for x in range(60, 260, 5):
        for y in range(-200, 200, 5):
            for h in (0.0, 0.7, 1.4, 2.1):
                defender = PlacedShip(target_shape, Pose(float(x), float(y), h))
                for z in ZONES:
                    zone = defender.zones[z]
                    if polygons_touch(zone, attacker.base):
                        continue
                    clipped = SPolygon(zone).intersection(region)
                    if clipped.is_empty or clipped.area < 1:
                        continue
                    raw = polygon_distance(attacker.zones["front"], zone)
                    expected = SPolygon(attacker.zones["front"]).distance(clipped)
                    if expected > raw + 1.0:
                        band, got = attack_range(attacker, "front", (defender, z), m)
                        assert got == pytest.approx(expected, abs=1e-6)
                        found = True
                        break
                if found:
                    break
            if found:
                break
        if found:
            break
    assert found


def polygons_touch(a, b):
    return SPolygon(a).intersects(SPolygon(b))


def test_range_band_edges(m):
    eps = m.epsilon_mm
    r = m.ruler
    assert range_band(r.close_mm, m) == "close"
    assert range_band(r.close_mm + 0.01, m) == "medium"
    assert range_band(r.medium_mm, m) == "medium"
    assert range_band(r.long_mm, m) == "long"
    assert range_band(r.long_mm + 10 * eps + 0.01, m) == "beyond"
    assert range_band(0.0, m) == "close"


def test_range_to_squadron_straight_ahead(shapes, m):
    ship = PlacedShip(shapes["cr90-corvette-a"], Pose(0.0, 0.0, 0.0))
    front_x = max(x for x, _ in ship.zones["front"])
    r = m.squadron_base.radius_mm
    sq = PlacedSquadron.at((front_x + m.ruler.close_mm + r, 0.0), m)
    band, mm = attack_range(ship, "front", sq, m)
    assert band == "close" and mm == pytest.approx(m.ruler.close_mm, abs=1e-9)


@settings(max_examples=300, deadline=None)
@given(
    st.sampled_from([*STARTER_SHIPS, "crosswise"]), st.floats(-math.pi, math.pi), st.sampled_from(ZONES),
    st.floats(-300, 300), st.floats(-300, 300),
)
def test_range_to_a_round_base_is_to_its_closest_point_in_the_arc(shapes, layouts, m, ship_id, heading, zone, x, y):
    ship = PlacedShip((shapes | layouts)[ship_id], Pose(0.0, 0.0, heading))
    base = PlacedSquadron.at((x, y), m)
    disc = SPoint(x, y).buffer(base.radius, quad_segs=2048)  # within a millionth of the circle
    part = disc.intersection(SPolygon(ship.arc_regions[zone]))
    assume(part.is_empty or part.area > 1e-3)
    band, mm = attack_range(ship, zone, base, m)
    if part.is_empty:
        assert (band, mm) == ("beyond", math.inf)
    else:
        assert mm == pytest.approx(SPolygon(ship.zones[zone]).distance(part), abs=1e-4)
        assert mm >= squadron_attack_distance(base, (ship, zone)) - 1e-9  # what is outside the arc does not count


def test_not_in_arc_is_beyond(shapes, m):
    ship = PlacedShip(shapes["cr90-corvette-a"], Pose(0.0, 0.0, 0.0))
    behind = PlacedSquadron.at((-200.0, 0.0), m)
    assert not in_arc(ship, "front", behind, m.epsilon_mm)
    assert part_in_arc(ship, "front", behind, m.epsilon_mm) is None
    assert attack_range(ship, "front", behind, m) == ("beyond", math.inf)


def test_distance_band_edges_and_symmetry(m):
    r = m.squadron_base.radius_mm
    a = PlacedSquadron.at((0.0, 0.0), m)
    for k, end in enumerate(m.distance.band_end_mm, start=1):
        b = PlacedSquadron.at((end + 2 * r, 0.0), m)
        assert distance_band(a, b, m) == k
        assert distance_band(b, a, m) == k
        c = PlacedSquadron.at((end + 2 * r + 0.01, 0.0), m)
        assert distance_band(a, c, m) == (k + 1 if k < 5 else None)


@settings(max_examples=200, deadline=None)
@given(
    st.sampled_from([*STARTER_SHIPS, "crosswise"]),
    st.sampled_from([*STARTER_SHIPS, "crosswise"]),
    st.floats(-300, 300),
    st.floats(-300, 300),
    st.floats(-math.pi, math.pi),
    st.floats(-math.pi, math.pi),
    st.sampled_from(ZONES),
    st.sampled_from(ZONES),
)
def test_attack_range_matches_shapely(shapes, layouts, m, a_id, d_id, x, y, ha, hd, za, zd):
    shapes = shapes | layouts
    attacker = PlacedShip(shapes[a_id], Pose(0.0, 0.0, ha))
    defender = PlacedShip(shapes[d_id], Pose(x, y, hd))
    assume(not SPolygon(attacker.base).intersects(SPolygon(defender.base)))
    clipped = SPolygon(defender.zones[zd]).intersection(SPolygon(attacker.arc_regions[za]))
    assume(clipped.is_empty or clipped.area > 1e-3)
    band, mm = attack_range(attacker, za, (defender, zd), m)
    if clipped.is_empty:
        assume(SPolygon(defender.zones[zd]).distance(SPolygon(attacker.arc_regions[za])) > 1e-4)
        assert mm == math.inf
    else:
        assert mm == pytest.approx(SPolygon(attacker.zones[za]).distance(clipped), abs=1e-6)


def test_component_distance_ship_to_squadron(shapes, m):
    ship = PlacedShip(shapes["cr90-corvette-a"], Pose(0.0, 0.0, 0.0))
    half_len = shapes["cr90-corvette-a"].length_mm / 2
    r = m.squadron_base.radius_mm
    sq = PlacedSquadron.at((half_len + r + 50.0, 0.0), m)
    assert component_distance(ship, sq) == pytest.approx(50.0)
