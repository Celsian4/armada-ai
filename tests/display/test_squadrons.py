"""Squadrons on the developer display: the scene draws them, suggested spots are options, and a typed spot is taken or
refused with the reason. A game without squadrons is sent what it always was."""

import json
import random

import pytest

from armada.display.config import load_display_config
from armada.display.scene import game_scene, scene
from armada.display.session import Session
from armada.engine.records import GameRecord
from armada.engine.steps import Decision
from armada.rules.flow.squadron_activation import SQUADRON_MOVE
from armada.rules.spots import TOO_FAR, spot_payload
from armada.scenarios.scenario import load_scenario
from armada.seats.registry import HUMAN
from armada.view.spots import SPOT_REFUSALS, preview_spot
from tests.display.test_server import call, server  # noqa: F401  (a fixture)
from tests.squadrons import squadron_scenario

RS = "amg-1.6.0"
SEED = 3
# What a scene without squadrons holds, and its pending decision: the page reads nothing else.
SCENE_KEYS = {"view", "cursor", "length", "rounds", "seats", "waiting_for_human", "game_over", "result", "play_area",
              "obstacles", "round", "phase", "first_player", "turn_player", "players", "ships", "pending", "events",
              "trace", "recorded_option"}
PENDING_KEYS = {"type", "player", "kind", "prompt", "context", "options", "hidden", "is_course", "ship"}


@pytest.fixture(scope="module")
def config():
    return load_display_config()


def session(config, scenario=None) -> Session:
    return Session.new(RS, scenario or squadron_scenario(), SEED, (HUMAN, HUMAN), config)


def to_a_move(s: Session) -> Decision:
    """Answer at random until a squadron is asked where it goes."""
    rng = random.Random(SEED)
    while not (isinstance(p := s.game.current(), Decision) and p.kind == SQUADRON_MOVE):
        assert not s.game.is_over()
        if s.waiting_for_human():
            s.answer(rng.choice(p.options).payload)
        else:
            assert s.advance()
    return p


def free_spot(s: Session) -> tuple[float, float]:
    """A legal spot that is not suggested: a little beside where the squadron stands."""
    p = s.game.current()
    uid = dict(p.context)["squadron"]
    x, y = next(q.centre for q in s.game.state.squadrons if q.uid == uid)
    listed = {o.payload for o in p.options}
    for dx, dy in ((7.5, 3.25), (-7.5, 3.25), (7.5, -3.25), (-7.5, -3.25)):
        spot = (x + dx, y + dy)
        if spot_payload(spot) not in listed and preview_spot(s.game, *spot)["legal"]:
            return spot
    raise AssertionError("no free spot")


def test_a_scene_without_squadrons_is_what_it_was(config):
    s = session(config, load_scenario("core_learn"))
    rng = random.Random(SEED)
    while not s.game.is_over():
        for view in (0, 1, "all"):
            out = scene(s, view)
            assert out.keys() == SCENE_KEYS
            if (out["pending"] or {}).get("type") == "decision":
                assert out["pending"].keys() == PENDING_KEYS
        if s.waiting_for_human():
            s.answer(rng.choice(s.game.current().options).payload)
        else:
            assert s.advance()


@pytest.mark.parametrize("view", [0, 1, "all"])
def test_the_scene_has_every_squadron(config, view):
    s = session(config)
    out = scene(s, view)
    assert json.loads(json.dumps(out)) == out
    assert out["squadrons"] == game_scene(s.game, view, table=True)["squadrons"]
    assert [(q["uid"], q["owner"], q["hull"], q["centre"]) for q in out["squadrons"]] == [
        (q.uid, q.owner, q.hull, list(q.centre)) for q in s.game.state.squadrons]
    assert out["spot"] is None, "no spot is asked for"


def test_the_suggested_spots_are_sent_with_their_options(config):
    s = session(config)
    p = to_a_move(s)
    out = scene(s, p.player)
    assert out["spot"] == {"squadron": dict(p.context)["squadron"],
                           "suggested": [[i, list(o.payload[1:])] for i, o in enumerate(p.options)]}
    s.answer(p.options[-1].payload)
    assert s.cursor == s.length


def test_a_free_spot_is_asked_of_the_step(config):
    s = session(config)
    p = to_a_move(s)
    uid, spot, before = dict(p.context)["squadron"], free_spot(s), s.length
    with pytest.raises(ValueError) as refused:
        s.answer(spot_payload((spot[0] + 5000.0, spot[1])))
    assert str(refused.value) in SPOT_REFUSALS.values() and s.length == before
    with pytest.raises(ValueError):
        s.answer("nonsense")
    s.answer(spot_payload(spot))
    assert s.length == before + 1
    assert next(q.centre for q in s.game.state.squadrons if q.uid == uid) == spot


def test_a_free_spot_is_kept_rewound_and_saved(config):
    s = session(config)
    to_a_move(s)
    at, spot = s.cursor, free_spot(s)
    s.answer(spot_payload(spot))
    s.seek(at)
    assert scene(s, "all")["recorded_option"] is None, "no option of the list"
    s.answer(spot_payload(spot))  # the same again keeps the path
    assert s.length == at + 1 and s.record().answers[at] == spot_payload(spot)
    record = GameRecord.from_json(s.record().to_json())
    again = Session.from_record(record, config, scenario=squadron_scenario())
    assert again.game.state.squadrons == s.game.state.squadrons


def test_the_spot_route(server, config):  # noqa: F811
    server.session = s = session(config)
    p = to_a_move(s)
    uid, (x, y), length = dict(p.context)["squadron"], free_spot(s), s.length
    far = {"view": "all", "x": x + 200.0 if x < 450 else x - 200.0, "y": 450.0}
    status, out = call(server, "/api/spot", far)
    assert (status, out) == (400, {"error": SPOT_REFUSALS[preview_spot(s.game, far["x"], far["y"])["reason"]]})
    for bad in ({"x": "1", "y": 2}, {"x": True, "y": 2}, {"y": 2}, {"x": 10**400, "y": 2}, {"x": float("nan"), "y": 2}):
        status, out = call(server, "/api/spot", {"view": "all", **bad})
        assert (status, out) == (400, {"error": SPOT_REFUSALS["not_a_spot"]}), bad
    assert s.length == length
    status, out = call(server, "/api/spot", {"view": "all", "x": x, "y": y})
    assert status == 200 and s.length == length + 1
    assert next(q["centre"] for q in out["scene"]["squadrons"] if q["uid"] == uid) == [x, y]


def test_the_spot_route_when_no_spot_is_asked_for(server):  # noqa: F811
    status, out = call(server, "/api/spot", {"view": "all", "x": 1.0, "y": 2.0})
    assert status == 400 and "spot" in out["error"]


def test_too_far_has_the_same_words_as_on_the_website():
    from armada.web import room
    assert room.SPOT_REFUSALS is SPOT_REFUSALS and SPOT_REFUSALS[TOO_FAR].endswith(".")
