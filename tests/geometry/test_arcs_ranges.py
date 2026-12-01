import math

import pytest
from hypothesis import assume, given, settings
from hypothesis import strategies as st
from shapely.geometry import Polygon as SPolygon

from armada.geometry.arcs import in_arc, part_in_arc
from armada.geometry.primitives import Pose, polygon_distance
from armada.geometry.ranges import attack_range, component_distance, distance_band, range_band
from armada.geometry.shapes import ZONES, PlacedShip, PlacedSquadron

from .conftest import STARTER_SHIPS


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
    # the clip polygon is inscribed, so allow its sagitta at the closest point
    assert mm == pytest.approx(m.ruler.close_mm, abs=r * (1 - math.cos(math.pi / m.squadron_base.clip_polygon_sides)) + 1e-6)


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
    st.sampled_from(STARTER_SHIPS),
    st.sampled_from(STARTER_SHIPS),
    st.floats(-300, 300),
    st.floats(-300, 300),
    st.floats(-math.pi, math.pi),
    st.floats(-math.pi, math.pi),
    st.sampled_from(ZONES),
    st.sampled_from(ZONES),
)
def test_attack_range_matches_shapely(shapes, m, a_id, d_id, x, y, ha, hd, za, zd):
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
