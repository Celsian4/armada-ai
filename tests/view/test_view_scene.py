"""game_scene over a Game: a player's view never holds the opponent's dials."""

import json

from armada.display.config import load_display_config
from armada.display.session import CourseEntry as DisplayCourseEntry
from armada.display.session import Session
from armada.engine.steps import Decision
from armada.seats.registry import HUMAN
from armada.view.scene import ALL, CourseEntry, game_scene

RS = "amg-1.6.0"
SCEN = "core_learn"
DIAL_SET = "dial_set"


def test_game_scene_hides_dials():
    s = Session.new(RS, SCEN, 1, ("random", "random"), load_display_config())
    commands = s.ctx.ruleset.rules.commands
    checked = 0
    while True:
        p = s.game.current()
        if p is None or s.game.is_over():
            break
        for view in (0, 1):
            out = game_scene(s.game, view)
            for ship in out["ships"]:
                if ship["owner"] != view:
                    assert ship["dials"] is None
            theirs = [e for e in out["events"] if e["kind"] == DIAL_SET
                      and s.game.state.ships[e["data"][0]].owner != view]
            text = json.dumps(theirs)
            assert not [c for c in commands if json.dumps(c) in text]
            checked += bool(out["events"])
        if not s.advance():
            break
    assert checked
    assert all(x["dials"] is not None for x in game_scene(s.game, ALL)["ships"] if x["dial_count"])


def test_course_entry_is_shared():
    assert DisplayCourseEntry is CourseEntry


def test_shape_encoders_are_public():
    from armada.data.config import load_obstacles
    from armada.geometry.primitives import Pose
    from armada.geometry.shapes import Obstacle
    from armada.view import scene as view_scene

    square = ((0.0, 0.0), (2.0, 0.0), (2.0, 2.0), (0.0, 2.0))
    assert view_scene.poly(square) == [[0.0, 0.0], [2.0, 0.0], [2.0, 2.0], [0.0, 2.0]]
    for spec in load_obstacles().values():
        placed = Obstacle.place(spec, Pose(0.0, 0.0, 0.0))
        shown = view_scene.obstacle_shape(placed)
        assert (shown["name"], shown["kind"]) == (placed.name, placed.kind)
        assert shown["pieces"] == [view_scene.poly(p) for p in placed.pieces]
        assert shown["circle"] == (None if placed.circle is None else [list(placed.circle[0]), placed.circle[1]])
    # the old names stay, for the dev display and its tests
    assert view_scene._poly is view_scene.poly and view_scene._obstacle is view_scene.obstacle_shape
