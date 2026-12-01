import math

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st
from shapely.geometry import LineString, Point, Polygon as SPolygon

from armada.data.config import ObstacleSpec
from armada.geometry.primitives import Pose, segment_length_inside
from armada.geometry.shapes import Obstacle, PlacedShip, PlacedSquadron
from armada.geometry.sight import line_of_sight

from .strategies import convex_polygons, segments

SQUARE = ((0.0, 0.0), (20.0, 0.0), (20.0, 20.0), (0.0, 20.0))


def ship(shapes, sid, x, y, h=0.0):
    return PlacedShip(shapes[sid], Pose(x, y, h))


def test_clear_shot(shapes, m):
    a = ship(shapes, "cr90-corvette-a", 0.0, 0.0)
    d = ship(shapes, "nebulon-b-escort-frigate", 250.0, 0.0, math.pi)
    res = line_of_sight(a, "front", (d, "front"), [a, d], [], m.epsilon_mm)
    assert res.status == "clear" and res.obstructed_by == ()


def test_ship_between_obstructs(shapes, m):
    a = ship(shapes, "cr90-corvette-a", 0.0, 0.0)
    d = ship(shapes, "nebulon-b-escort-frigate", 300.0, 0.0, math.pi)
    blocker = ship(shapes, "cr90-corvette-a", 150.0, 0.0, math.pi / 2)
    res = line_of_sight(a, "front", (d, "front"), [a, d, blocker], [], m.epsilon_mm)
    assert res.status == "obstructed" and res.obstructed_by == (blocker,)


def test_squadron_attacker_ignores_its_own_kind(shapes, m):
    sq = PlacedSquadron.at((0.0, 0.0), m)
    d = ship(shapes, "nebulon-b-escort-frigate", 100.0, 0.0, math.pi)
    res = line_of_sight(sq, None, (d, "front"), [d], [], m.epsilon_mm)
    assert res.status == "clear"


def test_through_other_hull_zone_is_blocked(shapes, m):
    a = ship(shapes, "cr90-corvette-a", -200.0, 0.0)
    d = ship(shapes, "nebulon-b-escort-frigate", 0.0, 0.0)  # facing away from the attacker
    res = line_of_sight(a, "front", (d, "front"), [a, d], [], m.epsilon_mm)
    assert res.status == "blocked"
    assert line_of_sight(a, "front", (d, "rear"), [a, d], [], m.epsilon_mm).status == "clear"


def test_line_along_obstacle_edge_obstructs(shapes, m):
    """Review Focus 3: touching an obstacle counts as passing through it."""
    a = PlacedSquadron.at((0.0, 0.0), m)
    target = PlacedSquadron.at((200.0, 0.0), m)
    edge_obstacle = Obstacle("o", "asteroid", (((50.0, 0.0), (100.0, 0.0), (100.0, 30.0), (50.0, 30.0)),), None)
    corner_obstacle = Obstacle("c", "asteroid", (((50.0, 0.0), (70.0, -20.0), (90.0, -20.0)),), None)
    res = line_of_sight(a, None, target, [], [edge_obstacle], m.epsilon_mm)
    assert res.status == "obstructed"
    res = line_of_sight(a, None, target, [], [corner_obstacle], m.epsilon_mm)
    assert res.status == "obstructed"


def test_circle_obstacle(shapes, m):
    a = PlacedSquadron.at((0.0, 0.0), m)
    target = PlacedSquadron.at((200.0, 0.0), m)
    station = Obstacle.place(ObstacleSpec("s", "station", (), 30.0), Pose(100.0, 30.0, 0.0))
    away = Obstacle.place(ObstacleSpec("s", "station", (), 30.0), Pose(100.0, 30.5, 0.0))
    assert line_of_sight(a, None, target, [], [station], m.epsilon_mm).status == "obstructed"
    assert line_of_sight(a, None, target, [], [away], m.epsilon_mm).status == "clear"


@settings(max_examples=500, deadline=None)
@given(convex_polygons(), segments)
def test_segment_length_inside_matches_shapely(poly, seg):
    expected = SPolygon(poly).intersection(LineString(seg)).length
    assert segment_length_inside(*seg, poly) == pytest.approx(expected, abs=1e-6)
