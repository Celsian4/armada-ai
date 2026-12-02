"""Course ghosts, limits and previews (display Task 5): the display only checks offered options, never re-derives.

Review Focus 4: a course at the highest speed with the most clicks the chart allows, and one click beyond, is
previewed (legal, then illegal with a reason) and never raises.
"""

import dataclasses

import pytest

from armada.display.config import load_display_config
from armada.display.moves import (BEYOND_CHART, NOT_OFFERED, TOOL_OVERLAPS, WRONG_JOINTS, course_limits,
                                  course_payload, ghosts, preview)
from armada.display.scene import _poly
from armada.display.session import Session
from armada.engine.steps import Chance, Decision
from armada.geometry.maneuver import final_pose, tool_footprint, tool_overlaps_final
from armada.geometry.primitives import Pose
from armada.geometry.shapes import PlacedShip
from armada.rules.flow.maneuver import ADD_YAW, COURSE, SIDES
from armada.data.config import PlayArea, load_measurements
from armada.scenarios import Scenario, ShipPlacement
from armada.data.cards import load_ship_card
from armada.seats.registry import HUMAN
from tests.display.test_scene import RS, _pick
from tests.rules.flow.test_maneuver import CR90, FAR, UP, X, Y, ahead, place
from tests.rules.flow.test_phases import BASE

NAVIGATE = "navigate"
TOP = max(load_ship_card(CR90).speed_chart)


@pytest.fixture(scope="module")
def config():
    return load_display_config()


def _session(config, speed, fleet1=(place(CR90, FAR),)):
    scen = Scenario(BASE, PlayArea.from_preset(load_measurements(), "core"),
                    ((ShipPlacement(CR90, Pose(X, Y, UP), speed),), tuple(fleet1)), (), 0)
    return Session.new(RS, scen, 0, (HUMAN, HUMAN), config)


def _drive(s: Session, stop, prefer=()) -> Decision:
    """Answer (preferring ``prefer`` payloads) until ``stop(decision)``."""
    while True:
        p = s.game.current()
        if isinstance(p, Decision) and stop(p):
            return p
        if isinstance(p, Chance) or len(p.options) == 1:
            s.advance()
            continue
        payloads = [o.payload for o in p.options]
        s.answer(next((w for w in prefer if w in payloads), None) or _pick(p))


def _to_course(s: Session) -> Decision:
    return _drive(s, lambda p: p.kind == COURSE)


def _ship(s: Session, uid=0):
    return next(x for x in s.game.state.ships if x.uid == uid)


def _snapshot(s: Session):
    """The session's game state, comparable (``random.Random`` compares by identity, so its state stands in)."""
    st = s.game.state
    return {f.name: getattr(st, f.name) for f in dataclasses.fields(st) if f.name != "rng"}, st.rng.getstate(), s.game.current(), s.cursor


def _payloads(p):
    return [o.payload for o in p.options]


SPEEDS = sorted(load_ship_card(CR90).speed_chart)


@pytest.mark.parametrize("speed", SPEEDS)
def test_ghosts_are_exactly_offered_options(config, speed):
    s = _session(config, speed)
    assert ghosts(s) == []  # nothing pending is a course yet
    p = _to_course(s)
    gs = ghosts(s)
    assert [(g["option_index"], course_payload(g["clicks"], g["side"])) for g in gs] == list(enumerate(_payloads(p)))
    ship = _ship(s)
    placed = ship.placed(s.ctx.shapes)
    for g in gs:
        end = final_pose(placed, ship.speed, tuple(g["clicks"]), g["side"], s.ctx.measurements.tool)
        assert g["base"] == _poly(PlacedShip(placed.shape, end).base)


@pytest.mark.parametrize("speed", SPEEDS)
def test_preview_legal_matches_options(config, speed):
    s = _session(config, speed)
    p = _to_course(s)
    for i, (_, clicks, side) in enumerate(_payloads(p)):
        pv = preview(s, clicks, side)
        assert pv["legal"] and pv["reason"] is None and pv["option_index"] == i
        assert pv["actual"] is not None


def test_preview_actual_equals_engine(config):
    # a blocker just ahead, so some courses end where the engine moves the ship back (planned != actual)
    probe = _session(config, 2)
    end = final_pose(PlacedShip(probe.ctx.shapes[CR90], Pose(X, Y, UP)), 2, (0, 0), SIDES[0],
                     probe.ctx.measurements.tool)
    from tests.rules.flow.test_maneuver import ahead
    s = _session(config, 2, (place(CR90, ahead(end, probe.ctx.shapes[CR90].length_mm * 3 / 4)),))
    p = _to_course(s)
    at = s.cursor
    differs = 0
    for _, clicks, side in _payloads(p):
        s.seek(at)
        before = _snapshot(s)
        pv = preview(s, clicks, side)
        assert _snapshot(s) == before  # the session's game is never mutated
        s.answer(course_payload(clicks, side))
        s.game.current()
        ship = _ship(s)
        assert pv["actual"] == {"base": _poly(ship.placed(s.ctx.shapes).base), "destroyed": ship.destroyed}
        differs += pv["actual"]["base"] != pv["planned"]
        assert pv["differs"] == (pv["actual"]["base"] != pv["planned"])
    assert differs  # the blocker made at least one course end short


def test_preview_beyond_chart_is_illegal_not_error(config):
    s = _session(config, TOP)
    p = _to_course(s)
    lim = course_limits(s)
    assert lim["speed"] == TOP and lim["max_clicks"] == list(load_ship_card(CR90).speed_chart[TOP])
    most = tuple(lim["max_clicks"])
    offered = [o for o in _payloads(p) if o[1] == most]
    assert offered  # the most the chart allows is offered on some side
    assert preview(s, most, offered[0][2])["legal"]
    for j in range(TOP):
        for sign in (1, -1):
            beyond = tuple(sign * (m + (k == j)) for k, m in enumerate(most))
            for side in SIDES:
                pv = preview(s, beyond, side)
                assert not pv["legal"] and pv["reason"] == BEYOND_CHART and pv["option_index"] is None
                assert pv["actual"] is None
    # anything at all: never raises
    for clicks, side in [(most, "up"), (most, None), (("a",) * TOP, SIDES[0]), (None, SIDES[0]),
                         ((1.5,) * TOP, SIDES[0]), ((True,) * TOP, SIDES[0]), ((10 ** 400,) * TOP, SIDES[0]), (most, []),
                         (5, SIDES[0]), ("ab", SIDES[0])]:
        pv = preview(s, clicks, side)
        assert not pv["legal"] and pv["reason"] in (NOT_OFFERED, WRONG_JOINTS, BEYOND_CHART)


def test_preview_wrong_joint_count(config):
    s = _session(config, 2)
    _to_course(s)
    for n in (0, 1, 3):
        pv = preview(s, (0,) * n, SIDES[0])
        assert pv == {"legal": False, "reason": WRONG_JOINTS, "option_index": None, "planned": None, "tool": [],
                      "actual": None, "differs": False}


def test_preview_without_a_course_is_not_offered(config):
    s = _session(config, 2)
    assert course_limits(s) is None
    pv = preview(s, (0, 0), SIDES[0])
    assert not pv["legal"] and pv["reason"] == NOT_OFFERED


def test_preview_tool_overlap_reason(config):
    """A sharp turn whose end overlaps the tool on one side is not offered, with the overlap reason."""
    s = _session(config, 2)
    p = _to_course(s)
    ship = _ship(s)
    placed, tool, eps = ship.placed(s.ctx.shapes), s.ctx.measurements.tool, s.ctx.measurements.epsilon_mm
    lim = course_limits(s)
    found = 0
    for o in _payloads(p):
        other = SIDES[1 - SIDES.index(o[2])]
        if course_payload(o[1], other) in _payloads(p):
            continue
        assert tool_overlaps_final(placed, ship.speed, o[1], other, tool, eps)
        pv = preview(s, o[1], other)
        assert not pv["legal"] and pv["reason"] == TOOL_OVERLAPS
        assert pv["tool"] == [_poly(r) for r in tool_footprint(placed, ship.speed, o[1], other, tool)]
        found += 1
    assert found and lim["sides"] == list(SIDES)


def test_speed_zero(config):
    s = _session(config, 0)
    p = _to_course(s)
    assert _payloads(p) == [course_payload((), None)]
    assert course_limits(s)["max_clicks"] == []
    pv = preview(s, (), None)
    base = _poly(_ship(s).placed(s.ctx.shapes).base)
    assert pv["legal"] and pv["option_index"] == 0 and pv["tool"] == [] and pv["planned"] == base
    assert ghosts(s) == [{"option_index": 0, "clicks": [], "side": None, "base": base}]
    assert preview(s, (), SIDES[0])["reason"] == NOT_OFFERED


def test_limits_follow_added_yaw(config):
    speed = 2
    chart = load_ship_card(CR90).speed_chart[speed]
    s = _session(config, speed)
    _drive(s, lambda d: d.kind == ADD_YAW, prefer=(NAVIGATE, "dial", speed))
    joint = 0
    s.answer(("joint", joint))
    _to_course(s)
    lim = course_limits(s)
    assert lim["ship"] == 0 and lim["speed"] == speed
    assert lim["max_clicks"] == [n + (j == joint) for j, n in enumerate(chart)]
    assert lim["max_clicks"] != list(chart)
    turned = tuple(lim["max_clicks"])
    side = next(o[2] for o in _payloads(s.game.current()) if o[1] == turned)
    assert preview(s, turned, side)["legal"]
