import math
from dataclasses import fields, replace
from itertools import combinations

import pytest
from shapely.geometry import Polygon as SPolygon
from shapely.ops import unary_union

from armada.data.config import load_obstacles
from armada.geometry.primitives import Pose, polygon_area, polygon_centroid
from armada.geometry.shapes import Obstacle, PlacedShip, PlacedSquadron, ShipShape, ZONES

from .conftest import LAYOUTS, STARTER_SHIPS, hand_made


@pytest.mark.parametrize("sid", STARTER_SHIPS)
def test_zones_tile_the_token(shapes, sid):
    s = shapes[sid]
    union = unary_union([SPolygon(z) for z in s.zones.values()])
    assert union.area == pytest.approx(polygon_area(s.token), rel=1e-9)
    assert sum(polygon_area(z) for z in s.zones.values()) == pytest.approx(polygon_area(s.token), rel=1e-9)


@pytest.mark.parametrize("sid", STARTER_SHIPS)
def test_zones_are_convex_ccw(shapes, sid):
    for z in shapes[sid].zones.values():
        assert polygon_area(z) > 0
        sz = SPolygon(z)
        assert sz.convex_hull.area == pytest.approx(sz.area, rel=1e-9)


@pytest.mark.parametrize("sid", STARTER_SHIPS)
def test_token_inside_base_and_sized_from_config(shapes, m, sid):
    s = shapes[sid]
    b = m.bases[s.base_size]
    assert polygon_area(s.base) == pytest.approx(b.width_mm * b.length_mm)
    assert polygon_area(s.token) == pytest.approx((b.width_mm - 2 * b.token_inset_mm) * (b.length_mm - 2 * b.token_inset_mm))
    assert SPolygon(s.base).covers(SPolygon(s.token))


def test_zone_layout(shapes):
    s = shapes["cr90-corvette-a"]
    c = {z: polygon_centroid(s.zones[z]) for z in ZONES}
    assert c["front"][0] > c["rear"][0]
    assert c["left"][1] > c["right"][1]
    for z in ZONES:
        assert s.zones[z]  # all four exist
        # every zone's own centroid is inside its own arc
        assert all(
            (d[0] * (c[z][1] - o[1]) - d[1] * (c[z][0] - o[0])) >= 0 for o, d in s.arc_halfplanes[z]
        )


@pytest.mark.parametrize("layout", LAYOUTS)
def test_every_layout_tiles_the_token_with_convex_zones(layouts, layout):
    s = layouts[layout]
    zones = {z: SPolygon(s.zones[z]) for z in ZONES}
    for z, polygon in zones.items():
        assert polygon.is_valid, z
        assert polygon_area(s.zones[z]) > 0, z  # counter-clockwise
        assert polygon.convex_hull.area == pytest.approx(polygon.area, rel=1e-9), z
    for a, b in combinations(ZONES, 2):
        assert zones[a].intersection(zones[b]).area == pytest.approx(0, abs=1e-6), (a, b)
    assert unary_union(list(zones.values())).symmetric_difference(SPolygon(s.token)).area == pytest.approx(0, abs=1e-6)


def test_crosswise_zone_corners(layouts, m):
    """The sides are wedges from their own inner point; front and rear share the line between the two."""
    s = layouts["crosswise"]
    size = m.bases[s.base_size]
    half_gap = 0.1 * (size.width_mm - 2 * size.token_inset_mm)
    left, right = (pytest.approx((0.0, y), abs=1e-9) for y in (half_gap, -half_gap))
    for zone, corners in {"left": (True, False), "right": (False, True), "front": (True, True),
                          "rear": (True, True)}.items():
        assert tuple(any(p == corner for p in s.zones[zone]) for corner in (left, right)) == corners, zone


def test_equal_inner_points_build_the_same_shape_in_either_layout(layouts):
    a, b = layouts["one-point"], layouts["one-point-sides"]
    for f in fields(ShipShape):
        if f.name != "ship_id":
            assert getattr(a, f.name) == getattr(b, f.name), f.name


@pytest.mark.parametrize("layout", LAYOUTS)
def test_the_order_of_the_inner_points_does_not_matter(layouts, m, layout):
    g = hand_made(layout)
    turned = ShipShape.build(replace(g, inner_points=dict(reversed(g.inner_points.items()))), m)
    assert turned.zones == layouts[layout].zones
    assert turned.arc_halfplanes == layouts[layout].arc_halfplanes


def test_placed_ship_rotates(shapes):
    s = shapes["victory-ii-class-star-destroyer"]
    ship = PlacedShip(s, Pose(500.0, 400.0, math.pi / 2))
    fx, fy = polygon_centroid(ship.zones["front"])
    assert fy > 400.0 and fx == pytest.approx(500.0, abs=1e-6)
    assert polygon_area(ship.base) == pytest.approx(polygon_area(s.base))
    tx, ty = ship.targeting["front"]
    assert ty > 400.0


def test_squadron_and_obstacles(m):
    sq = PlacedSquadron.at((100.0, 100.0), m)
    assert sq.radius == pytest.approx(m.squadron_base.diameter_mm / 2)
    assert len(sq.clip_polygon) == m.squadron_base.clip_polygon_sides
    for spec in load_obstacles().values():
        ob = Obstacle.place(spec, Pose(300.0, 300.0, 0.3))
        for piece in ob.pieces:
            assert polygon_area(piece) > 0
            sp = SPolygon(piece)
            assert sp.convex_hull.area == pytest.approx(sp.area, rel=1e-9)
        if spec.radius_mm:
            assert ob.circle == ((300.0, 300.0), spec.radius_mm)
