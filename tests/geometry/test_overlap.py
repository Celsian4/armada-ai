import dataclasses
import math

import pytest

from armada.data.config import PlayArea
from armada.geometry.overlap import (
    components_overlap,
    in_deployment_zone,
    in_setup_area,
    inside_play_area,
    overlapping,
    squadron_can_reach,
    squadron_move_reach,
)
from armada.geometry.primitives import Pose
from armada.geometry.shapes import Obstacle, PlacedShip, PlacedSquadron


def test_touching_bases_do_not_overlap(shapes, m):
    s = shapes["cr90-corvette-a"]
    a = PlacedShip(s, Pose(0.0, 0.0, 0.0))
    side_by_side = PlacedShip(s, Pose(0.0, s.width_mm, 0.0))
    over = PlacedShip(s, Pose(0.0, s.width_mm - 1.0, 0.0))
    assert not components_overlap(a, side_by_side, m.epsilon_mm)
    assert components_overlap(a, over, m.epsilon_mm)
    assert overlapping(a, [side_by_side, over], m.epsilon_mm) == [over]


def test_ship_overlaps_squadron_and_obstacle(shapes, m):
    a = PlacedShip(shapes["cr90-corvette-a"], Pose(0.0, 0.0, 0.0))
    r = m.squadron_base.radius_mm
    half_w = shapes["cr90-corvette-a"].width_mm / 2
    touching = PlacedSquadron.at((0.0, half_w + r), m)
    on_top = PlacedSquadron.at((0.0, half_w + r - 1.0), m)
    rock = Obstacle("r", "asteroid", (((-5.0, -5.0), (5.0, -5.0), (5.0, 5.0), (-5.0, 5.0)),), None)
    assert overlapping(a, [touching, on_top, rock], m.epsilon_mm) == [on_top, rock]


def test_custom_table_size(shapes, m):
    """Review Focus 4: nothing assumes a 3 ft x 6 ft table."""
    small = PlayArea.custom(900.0, 900.0)
    ship = PlacedShip(shapes["cr90-corvette-a"], Pose(1000.0, 450.0, 0.0))
    assert not inside_play_area(ship, small, m.epsilon_mm)
    assert inside_play_area(ship, PlayArea.from_preset(m), m.epsilon_mm)


def test_touching_the_edge_is_inside(shapes, m):
    """Review Focus 5."""
    table = PlayArea.from_preset(m)
    s = shapes["cr90-corvette-a"]
    on_edge = PlacedShip(s, Pose(s.length_mm / 2, 300.0, 0.0))
    past_edge = PlacedShip(s, Pose(s.length_mm / 2 - 0.01, 300.0, 0.0))
    assert inside_play_area(on_edge, table, m.epsilon_mm)
    assert not inside_play_area(past_edge, table, m.epsilon_mm)
    r = m.squadron_base.radius_mm
    assert inside_play_area(PlacedSquadron.at((r, r), m), table, m.epsilon_mm)
    assert not inside_play_area(PlacedSquadron.at((r - 0.01, r), m), table, m.epsilon_mm)


def test_setup_and_deployment_zones(shapes, m):
    table = PlayArea.from_preset(m)
    s = shapes["cr90-corvette-a"]
    d3 = m.distance.band_end_mm[m.distance.deployment_distance - 1]
    mid_x = table.width_mm / 2
    # player 0's edge is y = 0; the base's far side may be up to distance 3 from it
    near = PlacedShip(s, Pose(mid_x, d3 - s.width_mm / 2, 0.0))
    too_far = PlacedShip(s, Pose(mid_x, d3 - s.width_mm / 2 + 0.01, 0.0))
    assert in_deployment_zone(near, table, 0, m)
    assert not in_deployment_zone(too_far, table, 0, m)
    assert not in_deployment_zone(near, table, 1, m)
    outside_setup = PlacedShip(s, Pose(table.setup_x0 - 50.0, 100.0, 0.0))
    assert not in_setup_area(outside_setup, table, m.epsilon_mm)
    assert not in_deployment_zone(outside_setup, table, 0, m)
    # the core table's setup area is the whole table
    core = PlayArea.from_preset(m, "core")
    assert in_setup_area(PlacedShip(s, Pose(60.0, 60.0, 0.0)), core, m.epsilon_mm)


def test_squadron_reach_from_distance_bands(m):
    sq = PlacedSquadron.at((500.0, 500.0), m)
    assert squadron_move_reach(sq, 0, m) == 0.0
    for speed, end in enumerate(m.distance.band_end_mm, start=1):
        reach = squadron_move_reach(sq, speed, m)
        assert reach == pytest.approx(end)
        assert squadron_can_reach(sq, speed, (500.0 + reach, 500.0), m)
        assert not squadron_can_reach(sq, speed, (500.0 + reach + 0.01, 500.0), m)


def test_deployment_zone_depth_is_data(shapes, m):
    """The zone reaches the end of the measurements' deployment_distance band, not a fixed band."""
    assert m.distance.deployment_distance >= 1
    table = PlayArea.from_preset(m)
    s = shapes["cr90-corvette-a"]
    mid_x = table.width_mm / 2
    two = dataclasses.replace(m, distance=dataclasses.replace(m.distance, deployment_distance=2))
    d2 = m.distance.band_end_mm[1]
    edge = PlacedShip(s, Pose(mid_x, d2 - s.width_mm / 2, 0.0))
    beyond = PlacedShip(s, Pose(mid_x, d2 - s.width_mm / 2 + 0.01, 0.0))
    assert in_deployment_zone(edge, table, 0, two)
    assert not in_deployment_zone(beyond, table, 0, two)
