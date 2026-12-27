import math

import pytest
from hypothesis import assume, given, settings
from hypothesis import strategies as st
from shapely.geometry import LineString, Point, box

from armada.geometry.primitives import (
    Pose,
    circle_overlaps_polygon,
    circle_polygon_distance,
    clip_polygon_halfplane,
    closest_points,
    ensure_ccw,
    point_in_polygon,
    point_segment_distance,
    polygon_area,
    polygon_distance,
    polygons_overlap,
    polygons_touch_or_overlap,
    segment_in_circle,
    segment_intersects_polygon,
    segment_segment_distance,
    segments_intersect,
    transform_polygon,
)

from .strategies import convex_polygons, coord, points, segments, to_shapely

EPS = 1e-6
TOL = 1e-6
N = settings(max_examples=500, deadline=None)

UNIT = ((0.0, 0.0), (1.0, 0.0), (1.0, 1.0), (0.0, 1.0))


def shifted(poly, dx, dy):
    return tuple((x + dx, y + dy) for x, y in poly)


@N
@given(points, segments)
def test_point_segment_distance_matches_shapely(p, seg):
    a, b = seg
    assert math.isclose(point_segment_distance(p, a, b), Point(p).distance(LineString([a, b])), abs_tol=TOL)


@N
@given(segments, segments)
def test_segment_distance_and_intersection_match_shapely(s1, s2):
    l1, l2 = LineString(s1), LineString(s2)
    d = l1.distance(l2)
    assume(d == 0 or d > 1e-4)
    assert math.isclose(segment_segment_distance(*s1, *s2), d, abs_tol=TOL)
    assert segments_intersect(*s1, *s2, EPS) == l1.intersects(l2)


@N
@given(convex_polygons(), convex_polygons())
def test_polygon_distance_matches_shapely(p, q):
    d = to_shapely(p).distance(to_shapely(q))
    assert math.isclose(polygon_distance(p, q), d, abs_tol=TOL)
    a, b, dd = closest_points(p, q)
    assert math.isclose(dd, d, abs_tol=TOL)
    assert math.isclose(math.dist(a, b), d, abs_tol=TOL)


@N
@given(convex_polygons(), convex_polygons())
def test_polygon_overlap_matches_shapely(p, q):
    sp, sq = to_shapely(p), to_shapely(q)
    area = sp.intersection(sq).area
    dist = sp.distance(sq)
    assume(area == 0 or area > 1e-3)
    assume(dist == 0 or dist > 1e-4)
    assert polygons_overlap(p, q, EPS) == (area > 0)
    assert polygons_touch_or_overlap(p, q, EPS) == sp.intersects(sq)


@N
@given(convex_polygons(), points)
def test_point_in_polygon_matches_shapely(poly, p):
    sp = to_shapely(poly)
    d = sp.exterior.distance(Point(p))
    assume(d > 1e-4)
    assert point_in_polygon(p, poly, EPS) == sp.covers(Point(p))


@N
@given(convex_polygons(), segments)
def test_segment_intersects_polygon_matches_shapely(poly, seg):
    sp, ls = to_shapely(poly), LineString(seg)
    d = sp.distance(ls)
    assume(d == 0 or d > 1e-4)
    assert segment_intersects_polygon(*seg, poly, EPS) == sp.intersects(ls)


@N
@given(convex_polygons(), points, st.floats(min_value=0, max_value=2 * math.pi))
def test_clip_halfplane_matches_shapely(poly, origin, angle):
    direction = (math.cos(angle), math.sin(angle))
    clipped = clip_polygon_halfplane(poly, origin, direction)
    # left half-plane as a huge box rotated into place
    big = 1e5
    left_normal = (-direction[1], direction[0])
    o = origin
    corners = [
        (o[0] - direction[0] * big, o[1] - direction[1] * big),
        (o[0] + direction[0] * big, o[1] + direction[1] * big),
        (o[0] + direction[0] * big + left_normal[0] * big, o[1] + direction[1] * big + left_normal[1] * big),
        (o[0] - direction[0] * big + left_normal[0] * big, o[1] - direction[1] * big + left_normal[1] * big),
    ]
    expected = to_shapely(poly).intersection(to_shapely(tuple(corners))).area
    got = polygon_area(clipped) if len(clipped) >= 3 else 0.0
    assert math.isclose(got, expected, rel_tol=1e-6, abs_tol=1e-4)


@N
@given(convex_polygons(), points, st.floats(min_value=0.5, max_value=50))
def test_circle_polygon_matches_shapely(poly, c, r):
    d = to_shapely(poly).distance(Point(c))
    assume(abs(d - r) > 1e-4)
    assert math.isclose(circle_polygon_distance(c, r, poly), max(0.0, d - r), abs_tol=TOL)
    assert circle_overlaps_polygon(c, r, poly, EPS) == (d < r)


@N
@given(convex_polygons(), coord, coord, st.floats(min_value=-7, max_value=7))
def test_pose_transform_preserves_area_and_distance(poly, x, y, h):
    moved = transform_polygon(poly, Pose(x, y, h))
    assert math.isclose(polygon_area(moved), polygon_area(poly), rel_tol=1e-9, abs_tol=1e-6)
    assert math.isclose(math.dist(moved[0], moved[1]), math.dist(poly[0], poly[1]), abs_tol=1e-9)


def test_pose_compose_and_apply():
    p = Pose(10.0, 0.0, math.pi / 2)
    assert p.apply((1.0, 0.0)) == pytest.approx((10.0, 1.0))
    q = p.compose(Pose(1.0, 0.0, math.pi / 2))
    assert (q.x, q.y) == pytest.approx((10.0, 1.0))
    assert q.heading == pytest.approx(math.pi)


def test_touching_squares():
    other = shifted(UNIT, 1.0, 0.0)
    assert not polygons_overlap(UNIT, other, EPS)
    assert polygons_touch_or_overlap(UNIT, other, EPS)
    assert polygon_distance(UNIT, other) == 0.0
    corner = shifted(UNIT, 1.0, 1.0)
    assert not polygons_overlap(UNIT, corner, EPS)
    assert polygons_touch_or_overlap(UNIT, corner, EPS)


def test_ensure_ccw():
    cw = tuple(reversed(UNIT))
    assert polygon_area(ensure_ccw(cw)) > 0
    assert ensure_ccw(UNIT) == UNIT


def test_segment_along_edge_intersects():
    assert segment_intersects_polygon((-1.0, 0.0), (2.0, 0.0), UNIT, EPS)
    assert segment_intersects_polygon((1.0, 1.0), (2.0, 2.0), UNIT, EPS)
    assert not segment_intersects_polygon((2.0, 0.0), (3.0, 1.0), UNIT, EPS)


def test_clip_everything_and_nothing():
    assert clip_polygon_halfplane(UNIT, (0.0, 5.0), (1.0, 0.0)) == ()
    assert polygon_area(clip_polygon_halfplane(UNIT, (0.0, -5.0), (1.0, 0.0))) == pytest.approx(1.0)
    half = clip_polygon_halfplane(UNIT, (0.0, 0.5), (1.0, 0.0))
    assert polygon_area(half) == pytest.approx(0.5)
    assert box(0, 0.5, 1, 1).equals(to_shapely(half))


@pytest.mark.parametrize("a, b, inside", [
    ((-3.0, 0.0), (3.0, 0.0), ((-1.0, 0.0), (1.0, 0.0))), ((0.0, 0.5), (0.0, 9.0), ((0.0, 0.5), (0.0, 1.0))),
    ((-3.0, 1.0), (3.0, 1.0), ((0.0, 1.0), (0.0, 1.0))), ((0.25, 0.0), (0.5, 0.0), ((0.25, 0.0), (0.5, 0.0))),
    ((-3.0, 1.1), (3.0, 1.1), None), ((2.0, 0.0), (3.0, 0.0), None), ((-3.0, 0.0), (-2.0, 0.0), None),
    ((0.5, 0.0), (0.5, 0.0), ((0.5, 0.0), (0.5, 0.0))), ((2.0, 0.0), (2.0, 0.0), None),
])
def test_segment_in_circle(a, b, inside):
    assert segment_in_circle(a, b, (0.0, 0.0), 1.0) == inside
