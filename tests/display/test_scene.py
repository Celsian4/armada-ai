"""Scene JSON (display Task 4): what the page draws, per view, with no hidden information in a player view.

Hidden-information checks mirror ``tests/engine/test_observation.py``: over whole random games, a player view
must not change when everything that player may not know is perturbed, and must not name the opponent's dials.
"""

import json
import random

import pytest

from armada.display.config import load_display_config
from armada.display.scene import game_scene, scene
from armada.display.session import Session
from armada.engine.steps import Chance, Decision
from armada.geometry.maneuver import final_pose
from armada.data.config import PlayArea, load_measurements
from armada.geometry.primitives import Pose
from armada.geometry.shapes import PlacedShip
from armada.rules.flow.command_phase import DIAL_SET, SET_DIAL
from armada.rules.flow.maneuver import COURSE
from armada.scenarios import Scenario, ShipPlacement
from armada.seats.registry import HUMAN
from tests.engine.test_observation import perturb
from tests.rules.flow.test_maneuver import CR90, FAR, QUIET, UP, X, Y, ahead, place
from tests.rules.flow.test_phases import BASE

RS = "amg-1.6.0"
SCEN = "core_learn"
SEEDS = (3, 4)
PLAYERS = (0, 1)
VIEWS = (*PLAYERS, "all")
NO_ATTACK = ("none",)


@pytest.fixture(scope="module")
def config():
    return load_display_config()


def _full(config, seed) -> Session:
    s = Session.new(RS, SCEN, seed, ("random", "random"), config)
    while s.advance():
        pass
    return s


@pytest.fixture(scope="module")
def sessions(config):
    return [_full(config, seed) for seed in SEEDS]


def _positions(s: Session):
    """Seek ``s`` through every cursor index, yielding at each."""
    s.seek(0)
    yield
    while s.cursor < s.length:
        s.advance()
        yield


def _commands(s: Session) -> tuple[str, ...]:
    return s.ctx.ruleset.rules.commands


def _mentions(blob, words) -> set[str]:
    text = json.dumps(blob)
    return {w for w in words if json.dumps(w) in text}


def test_scene_is_json_serialisable(sessions):
    for s in sessions:
        for _ in _positions(s):
            for view in VIEWS:
                out = scene(s, view)
                assert json.loads(json.dumps(out)) == out
                assert out["view"] == view and out["cursor"] == s.cursor and out["length"] == s.length


def test_player_view_hides_opponent_dials_and_facedown(sessions):
    rng = random.Random(0)
    for s in sessions:
        commands = _commands(s)
        for _ in _positions(s):
            g = s.game
            for view in PLAYERS:
                out = scene(s, view)
                for ship in out["ships"]:
                    assert "facedown" not in ship
                    if ship["owner"] != view:
                        assert ship["dials"] is None
                # nothing the viewer may not know changes the view
                assert game_scene(g, view) == game_scene(perturb(g, view, rng), view)
                # the opponent's dial choices are never named in a decision or an event
                p = out["pending"]
                if p is not None and p["type"] == "decision" and p["player"] != view and p["hidden"]:
                    assert not _mentions(p, commands)
                hidden_events = [e for e in out["events"] if e["kind"] == DIAL_SET
                                 and g.state.ships[e["data"][0]].owner != view]
                assert not _mentions(hidden_events, commands)


def test_all_view_shows_true_dials(sessions):
    s = sessions[0]
    seen = False
    for _ in _positions(s):
        out = scene(s, "all")
        for ship, true in zip(out["ships"], s.game.state.ships, strict=True):
            assert ship["dials"] == list(true.dials)
            assert ship["facedown"] == list(true.facedown)
            seen |= bool(true.dials)
    assert seen


def test_hidden_decision_options_not_sent(sessions):
    """Review Focus 3: while the opponent sets a dial, its options and the opponent's dials stay out of the JSON."""
    s = sessions[0]
    found = 0
    for _ in _positions(s):
        p = s.game.current()
        if not (isinstance(p, Decision) and p.kind == SET_DIAL and p.hidden_from_opponent):
            continue
        found += 1
        other = 1 - p.player
        hidden = scene(s, other)
        assert hidden["pending"]["options"] is None and hidden["pending"]["hidden"]
        assert hidden["pending"]["player"] == p.player
        assert not _mentions(hidden["pending"], _commands(s))
        assert all(x["dials"] is None for x in hidden["ships"] if x["owner"] == p.player)
        for view in (p.player, "all"):
            shown = scene(s, view)["pending"]["options"]
            assert shown == [{"index": i, "label": o.label} for i, o in enumerate(p.options)]
    assert found


def test_polygons_match_geometry(sessions):
    s = sessions[0]
    s.seek(s.length // 2)
    for view in VIEWS:
        out = scene(s, view)
        for ship, true in zip(out["ships"], s.game.state.ships, strict=True):
            placed = true.placed(s.ctx.shapes)
            assert ship["base"] == [list(p) for p in placed.base]
            assert ship["pose"] == list(true.pose)
            assert ship["zones"] == [[z, [list(p) for p in poly]] for z, poly in placed.zones.items()]
            assert ship["arcs"] == [[z, [list(p) for p in poly]] for z, poly in placed.arc_regions.items()]
            assert ship["targeting"] == [[z, list(p)] for z, p in placed.targeting.items()]
            assert ship["name"] == s.ctx.cards[true.card_id].name
        assert [o["name"] for o in out["obstacles"]] == [o.name for o in s.game.state.obstacles]
        assert out["play_area"] == {"width": s.ctx.play_area.width_mm, "depth": s.ctx.play_area.depth_mm}


# ---- movement: a hand-built scenario with human seats ----

STRAIGHT_SPEED = 2


def _course_session(config, blocker_ahead: float | None) -> Session:
    """Player 0's CR90 (uid 0) at (X, Y) facing +y; player 1's CR90 either ``blocker_ahead`` mm ahead of where a
    straight course ends, or out of the way."""
    probe = Session.new(RS, _scenario([place(CR90, FAR)]), 0, (HUMAN, HUMAN), config)
    end = final_pose(PlacedShip(probe.ctx.shapes[CR90], Pose(X, Y, UP)), STRAIGHT_SPEED, (0,) * STRAIGHT_SPEED,
                     "left", probe.ctx.measurements.tool)
    other = FAR if blocker_ahead is None else ahead(end, blocker_ahead)
    return Session.new(RS, _scenario([place(CR90, other)]), 0, (HUMAN, HUMAN), config)


def _scenario(fleet1):
    return Scenario(BASE, PlayArea.from_preset(load_measurements(), "core"),
                    ((place(CR90, Pose(X, Y, UP), STRAIGHT_SPEED),), tuple(fleet1)), (), 0)


def _pick(p: Decision):
    payloads = [o.payload for o in p.options]
    for want in (QUIET, ("ship", 0), "dial", NO_ATTACK):
        if want in payloads:
            return want
    return payloads[0]


def _to_course(s: Session) -> Decision:
    while True:
        p = s.game.current()
        if isinstance(p, Decision) and p.kind == COURSE:
            return p
        if isinstance(p, Chance) or len(p.options) == 1:
            s.advance()
        else:
            s.answer(_pick(p))


def _steer_straight(s: Session) -> None:
    _to_course(s)
    s.answer(("course", (0,) * STRAIGHT_SPEED, "left"))


def test_trace_planned_and_actual(config):
    clean = _course_session(config, None)
    assert scene(clean, "all")["trace"] is None
    _steer_straight(clean)
    t = scene(clean, "all")["trace"]
    assert t["ship"] == 0 and not t["differs"] and t["planned"] == t["actual"] and t["start"] != t["actual"]
    assert t["tool"] and all(len(poly) > 2 for poly in t["tool"])
    assert scene(clean, 1)["trace"] == t  # the trace is public

    # a blocker overlapping the straight course's end (as in test_maneuver's overlap tests)
    blocked = _course_session(config, clean.ctx.shapes[CR90].length_mm * 3 / 4)
    _steer_straight(blocked)
    t = scene(blocked, "all")["trace"]
    assert t["differs"] and t["planned"] != t["actual"]
    ship = scene(blocked, "all")["ships"][0]
    assert t["actual"] == ship["base"]
    # rewinding to before the course drops the trace
    blocked.seek(max(blocked.course_log))
    assert scene(blocked, "all")["trace"] is None


def test_pending_course_flags_ship(config):
    s = _course_session(config, None)
    p = _to_course(s)
    for view in VIEWS:
        pend = scene(s, view)["pending"]
        assert pend["type"] == "decision" and pend["is_course"] and pend["ship"] == dict(p.context)["ship"]
        assert pend["kind"] == COURSE and pend["player"] == p.player
        assert pend["options"] == [{"index": i, "label": o.label} for i, o in enumerate(p.options)]
    assert scene(s, "all")["waiting_for_human"]


@pytest.mark.parametrize("view", [len(PLAYERS), -1, "0", True, None])
def test_bad_view_is_an_error(sessions, view):
    with pytest.raises(ValueError):
        scene(sessions[0], view)


def test_recorded_option_inside_timeline_only_when_visible(sessions):
    """Inside the timeline the scene names the option recorded at the cursor (the page confirms a different
    answer before branching); at the end, at a chance, or for a decision hidden from the viewer it is None."""
    s = sessions[1]
    seen = 0
    for _ in _positions(s):
        p = s.game.current()
        for view in VIEWS:
            out = scene(s, view)
            pend = out["pending"]
            if s.cursor == s.length or not isinstance(p, Decision) or pend["options"] is None:
                assert out["recorded_option"] is None
                continue
            recorded = s.recorded_answer
            assert out["recorded_option"] == next(i for i, o in enumerate(p.options) if o.payload == recorded)
            seen += 1
    assert seen
