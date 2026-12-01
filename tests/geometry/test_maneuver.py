import dataclasses
import itertools
import math

import numpy as np
import pytest

from armada.data.cards import load_ship_card
from armada.geometry.batch import all_final_poses
from armada.geometry.maneuver import final_pose, legal_clicks, tool_footprint, tool_overlaps_final
from armada.geometry.primitives import Pose
from armada.geometry.shapes import PlacedShip

from .conftest import STARTER_SHIPS

ORIGIN = Pose(0.0, 0.0, 0.0)


def test_speed_zero_leaves_ship_in_place(shapes, m):
    ship = PlacedShip(shapes["cr90-corvette-a"], Pose(100.0, 200.0, 0.4))
    assert final_pose(ship, 0, (), "left", m.tool) == ship.pose


@pytest.mark.parametrize("sid", STARTER_SHIPS)
def test_straight_course_moves_straight_ahead(shapes, m, sid):
    card = load_ship_card(sid)
    ship = PlacedShip(shapes[sid], Pose(300.0, 300.0, 0.9))
    for speed in card.speed_chart:
        expected = m.tool.start_length_mm + sum(m.tool.segment_lengths_mm[: speed - 1])
        for side in ("left", "right"):
            p = final_pose(ship, speed, (0,) * speed, side, m.tool)
            assert math.dist((p.x, p.y), (ship.pose.x, ship.pose.y)) == pytest.approx(expected)
            assert p.heading == pytest.approx(ship.pose.heading)
            assert math.atan2(p.y - ship.pose.y, p.x - ship.pose.x) == pytest.approx(ship.pose.heading)


def test_mirrored_course_gives_mirrored_pose(shapes, m):
    ship = PlacedShip(shapes["cr90-corvette-a"], ORIGIN)
    for clicks in [(2,), (1, -2), (0, 1, 2), (0, -1, 1, 2)]:
        a = final_pose(ship, len(clicks), clicks, "left", m.tool)
        b = final_pose(ship, len(clicks), tuple(-c for c in clicks), "right", m.tool)
        assert (a.x, a.y, a.heading) == pytest.approx((b.x, -b.y, -b.heading))


def test_legal_clicks_follow_speed_chart():
    vsd = load_ship_card("victory-ii-class-star-destroyer")
    courses = legal_clicks(vsd.speed_chart, 2)
    assert len(courses) == 3 and all(c[0] == 0 for c in courses)
    assert legal_clicks(vsd.speed_chart, 0) == [()]
    cr90 = load_ship_card("cr90-corvette-a")
    for speed, joints in cr90.speed_chart.items():
        assert len(legal_clicks(cr90.speed_chart, speed)) == math.prod(2 * j + 1 for j in joints)


def test_final_joint_yaw_setting(shapes, m):
    ship = PlacedShip(shapes["cr90-corvette-a"], ORIGIN)
    after = final_pose(ship, 1, (1,), "left", m.tool)
    assert after.heading == pytest.approx(math.radians(m.tool.click_deg))
    before_tool = dataclasses.replace(m.tool, final_heading="before_joint")
    before = final_pose(ship, 1, (1,), "left", before_tool)
    assert before.heading == pytest.approx(0.0)


@pytest.mark.parametrize("sid", STARTER_SHIPS)
def test_batch_matches_scalar(shapes, m, sid):
    card = load_ship_card(sid)
    ship = PlacedShip(shapes[sid], Pose(500.0, 400.0, -0.6))
    for speed in [0, *card.speed_chart]:
        for side in ("left", "right"):
            clicks, poses = all_final_poses(ship, speed, card.speed_chart, side, m.tool)
            assert len(clicks) == len(legal_clicks(card.speed_chart, speed))
            for row, pose in zip(clicks, poses):
                p = final_pose(ship, speed, tuple(int(c) for c in row), side, m.tool)
                assert pose == pytest.approx(np.array([p.x, p.y, p.heading]))


def test_tool_footprint_and_side_rule(shapes, m):
    ship = PlacedShip(shapes["cr90-corvette-a"], ORIGIN)
    assert len(tool_footprint(ship, 3, (0, 0, 0), "left", m.tool)) == 3
    assert not tool_overlaps_final(ship, 2, (0, 0), "left", m.tool, m.epsilon_mm)
    assert not tool_overlaps_final(ship, 2, (0, 0), "right", m.tool, m.epsilon_mm)
    hits = {
        (side, clicks)
        for side in ("left", "right")
        for clicks in itertools.product(range(-2, 3), repeat=1)
        if tool_overlaps_final(ship, 1, clicks, side, m.tool, m.epsilon_mm)
    }
    assert hits  # some hard turns put the ship on top of the tool
    for side, clicks in hits:  # and the other side then works
        other = "right" if side == "left" else "left"
        assert (other, clicks) not in hits


def test_wrong_click_count_rejected(shapes, m):
    ship = PlacedShip(shapes["cr90-corvette-a"], ORIGIN)
    with pytest.raises(ValueError):
        final_pose(ship, 2, (0,), "left", m.tool)
