"""The game room with squadrons: free spots and previews of them, hostile coordinates, records and replays of games
with free spots, and a player whose time is up."""

from __future__ import annotations

import json
import math
import random
from collections.abc import Callable

import pytest

from armada.engine.records import GameRecord
from armada.engine.steps import Decision
from armada.geometry.primitives import Pose
from armada.rules import spots
from armada.rules.compiler import load_ruleset
from armada.rules.flow.squadron_activation import SQUADRON_MOVE
from armada.rules.flow.squadron_overlap import PLACE_SQUADRON
from armada.scenarios.scenario import Scenario, scenario_to_toml
from armada.seats.registry import HUMAN
from armada.web.replay import replays
from armada.web.room import (ALREADY_ANSWERED, BOT_SEAT, NO_SPOT_ASKED, NOT_YOUR_DECISION, SPOT_REFUSALS, GameRoom,
                             RoomError)
from tests.engine.test_random_games import snapshot
from tests.squadrons import SMALL, crowded_corner_scenario, table_scenario
from tests.web.sentences import is_sentence

RS = "amg-1.6.0"
COMPILED = load_ruleset(RS)
SEED = 5
DIAL_AT_TIMEOUT = "squadron"
# Two small ships far apart, one askew, and near it a TIE fighter (uid 2) and an X-wing (uid 3) that it can reach.
OPEN_TABLE = table_scenario([(0, SMALL, Pose(300.0, 500.0, 0.3)), (1, SMALL, Pose(750.0, 750.0, math.pi))],
                            [(0, "tie-fighter-squadron", (360.0, 400.0)), (1, "x-wing-squadron", (530.1, 390.7))])
TIE, XWING = 2, 3
# What a browser may send where a coordinate is expected, as Python reads its JSON.
NOT_COORDINATES = [math.nan, math.inf, -math.inf, True, False, None, "400", "", [400.0], {"x": 1}, 10**400, -10**400]
# In the order they are looked for: the answers of someone who does nothing they need not, and moves squadrons.
QUIETLY = [("ship", 0), ("move",), ("none",), ("done",), "not_now", ("course", (0,), "left"),
           ("course", (0, 0, 0), "left")]


def room(scenario: Scenario = OPEN_TABLE, seats=(HUMAN, HUMAN), seed: int = SEED) -> GameRoom:
    return GameRoom(COMPILED, scenario, scenario_to_toml(scenario), seed, seats)


def pending(r: GameRoom) -> Decision:
    p = r.game.current()
    assert isinstance(p, Decision)
    return p


def quietly(r: GameRoom, until: Callable[[GameRoom], bool]) -> GameRoom:
    """``r`` played on, as ``QUIETLY`` says, until ``until`` holds."""
    while not until(r):
        assert not r.over
        offered = [o.payload for o in pending(r).options]
        r.answer(r.waiting_on, next((offered.index(p) for p in QUIETLY if p in offered), 0), r.answered)
    return r


def moving(uid: int = TIE, **kw) -> GameRoom:
    """A room in which squadron ``uid`` is asked where it goes."""
    return quietly(room(**kw), lambda r: (pending(r).kind == SQUADRON_MOVE
                                          and dict(pending(r).context)["squadron"] == uid))


def in_the_corner() -> GameRoom:
    """A room in which a squadron is to be placed and only the nearest free place, far from the ship, is legal."""
    return quietly(room(crowded_corner_scenario()), lambda r: pending(r).kind == PLACE_SQUADRON)


def squadron(r: GameRoom, uid: int):
    return next(s for s in r.game.state.squadrons if s.uid == uid)


def radius(r: GameRoom) -> float:
    return r.game.ctx.measurements.squadron_base.radius_mm


def beside_squadron(r: GameRoom, uid: int, angle: float) -> tuple[float, float]:
    """Where a base exactly touches squadron ``uid``'s."""
    x, y = squadron(r, uid).centre
    return x + 2 * radius(r) * math.cos(angle), y + 2 * radius(r) * math.sin(angle)


def beside_ship(r: GameRoom) -> tuple[float, float]:
    """Where a base exactly touches the middle of ship 0's right side."""
    ship = r.game.state.ships[0]
    out = r.game.ctx.shapes[ship.card_id].width_mm / 2 + radius(r)
    return ship.pose.x + out * math.sin(ship.pose.heading), ship.pose.y - out * math.cos(ship.pose.heading)


def as_sent(*spot: float) -> list[float]:
    """The numbers as they arrive from a browser."""
    return json.loads(json.dumps(spot))


def refused(r: GameRoom, message: str, act: Callable[[], object]) -> None:
    """``act`` is refused with ``message`` and nothing about the game has changed."""
    before, answered, logs = snapshot(r.game), r.answered, [r.view(p)["log"] for p in (0, 1)]
    with pytest.raises(RoomError) as error:
        act()
    assert str(error.value) == message and is_sentence(message)
    assert snapshot(r.game) == before and r.answered == answered and [r.view(p)["log"] for p in (0, 1)] == logs


# ---- free spots ----

@pytest.mark.parametrize("place", [
    lambda r: (squadron(r, TIE).centre[0] + 1 / 3, squadron(r, TIE).centre[1] - 0.1),
    lambda r: beside_squadron(r, XWING, 2.9), lambda r: beside_squadron(r, XWING, 4.0), beside_ship,
], ids=["free", "touching a squadron", "touching it elsewhere", "touching a ship"])
def test_a_free_spot_is_played_saved_reloaded_and_replayed(place):
    r = moving()
    x, y = as_sent(*place(r))
    n, start = r.answered, squadron(r, TIE).centre
    assert ("spot", x, y) not in [o.payload for o in pending(r).options]
    assert r.preview_spot(0, x, y)["legal"]
    r.answer_spot(0, x, y, n)
    assert squadron(r, TIE).centre == (x, y) and r.game.state.history[n] == ("spot", x, y)
    for player in (0, 1):
        assert {"kind": "squadron_moved", "round": 1, "phase": "squadron", "squadron": TIE, "from": list(start),
                "to": [x, y]} in r.view(player)["log"]

    # saved as JSON and reloaded, now and at the end of the game
    text = scenario_to_toml(OPEN_TABLE)
    back = GameRoom.from_record(GameRecord.from_json(r.record().to_json()), text)
    assert squadron(back, TIE).centre == (x, y) and back.answered == r.answered
    assert [back.view(p) for p in (0, 1)] == [r.view(p) for p in (0, 1)]
    pick = random.Random(SEED)
    while not back.over:
        back.answer(back.waiting_on, pick.randrange(len(pending(back).options)), back.answered)
    record = GameRecord.from_json(back.record().to_json())
    for seat, replay in enumerate(json.loads(json.dumps(replays(record, text)))):
        step = replay["steps"][n + 1]
        assert step["answer"] is None and step["spot"] == [x, y]
        assert any(line["kind"] == "squadron_moved" and line["to"] == [x, y] for line in step["log"])
        moved = next(s for s in step["scene"]["squadrons"] if s["uid"] == TIE)
        assert moved["centre"] == [x, y] and replay["you"] == seat
        assert all(s["spot"] is None for i, s in enumerate(replay["steps"]) if i != n + 1)


def test_whole_numbers_are_taken_as_the_floats_they_are():
    r = moving()
    x, y = (round(c) for c in squadron(r, TIE).centre)
    assert type(x) is type(y) is int
    r.answer_spot(0, x, y - 5, r.answered)
    x_, y_ = squadron(r, TIE).centre
    assert (x_, y_) == (x, y - 5) and type(x_) is type(y_) is float


def test_a_suggested_spot_sent_as_a_spot_is_that_option():
    r = moving()
    n, option = r.answered, pending(r).options[-1].payload
    r.answer_spot(0, *as_sent(*option[1:]), n)
    assert r.game.state.history[n] == option
    pick = random.Random(SEED)
    while not r.over:
        r.answer(r.waiting_on, pick.randrange(len(pending(r).options)), r.answered)
    step = replays(r.record(), r.scenario_text)[0]["steps"][n + 1]
    assert step["answer"] is not None and step["spot"] is None


def test_the_only_place_left_is_offered_sent_saved_and_replayed():
    """Nothing that touches the ship has room: the page is told of the one legal place, and it survives JSON."""
    r = in_the_corner()
    n, me = r.answered, r.waiting_on
    assert me == 1  # the ship is player 0's
    asked = json.loads(json.dumps(r.view(me)))["scene"]["pending"]
    assert asked["open"] and asked["spot"] == {"squadron": 2, "reach_mm": None, "ship": 0}
    assert asked["options"]
    ship = r.game.state.ships[0]
    for option in asked["options"]:
        assert option["kind"] == "spot" and r.preview_spot(me, option["x"], option["y"])["legal"]
        assert math.dist((option["x"], option["y"]), (ship.pose.x, ship.pose.y)) > 71.0 / 2 + 2 * radius(r)
    x, y = asked["options"][0]["x"], asked["options"][0]["y"]
    refused(r, SPOT_REFUSALS[spots.NOT_TOUCHING], lambda: r.answer_spot(me, x + 60.0, y + 300.0, n))
    r.answer_spot(me, x, y, n)
    assert squadron(r, 2).centre == (x, y)
    back = GameRoom.from_record(GameRecord.from_json(r.record().to_json()), r.scenario_text)
    assert squadron(back, 2).centre == (x, y)
    while not back.over:
        back.time_out(back.waiting_on, DIAL_AT_TIMEOUT)
    step = replays(GameRecord.from_json(back.record().to_json()), back.scenario_text)[me]["steps"][n + 1]
    assert (step["answer"], step["spot"]) == (0, None)
    assert next(s for s in step["scene"]["squadrons"] if s["uid"] == 2)["centre"] == [x, y]


# ---- what is refused ----

@pytest.mark.parametrize("bad", NOT_COORDINATES)
def test_what_is_no_number_is_refused(bad):
    r = moving()
    n, (x, y) = r.answered, squadron(r, TIE).centre
    for spot in ((bad, y), (x, bad), (bad, bad)):
        refused(r, SPOT_REFUSALS[spots.NOT_A_SPOT], lambda: r.answer_spot(0, *spot, n))
        refused(r, SPOT_REFUSALS[spots.NOT_A_SPOT], lambda: r.preview_spot(0, *spot))


@pytest.mark.parametrize("spot, reason", [
    ((1e308, 1e308), spots.OFF_TABLE), ((-1e308, 0), spots.OFF_TABLE), ((10**300, 10**300), spots.OFF_TABLE),
    ((0, 0), spots.OFF_TABLE), ((-0.0, 5e-324), spots.OFF_TABLE), ((850, 100), spots.TOO_FAR),
])
def test_a_spot_out_of_bounds_is_refused_with_its_reason(spot, reason):
    r = moving()
    refused(r, SPOT_REFUSALS[reason], lambda: r.answer_spot(0, *spot, r.answered))
    shown = r.preview_spot(0, *spot)
    assert shown == {"legal": False, "reason": SPOT_REFUSALS[reason], "engages": [], "attacks": []}
    corner = in_the_corner()  # a placement measures from the ship: the same numbers do no harm there
    refused(corner, SPOT_REFUSALS[spots.NOT_TOUCHING if reason == spots.TOO_FAR else reason],
            lambda: corner.answer_spot(1, *spot, corner.answered))


def test_an_illegal_spot_is_refused_with_the_sentence_its_preview_gives():
    r = moving()
    for spot, reason in ((squadron(r, XWING).centre, spots.OVERLAPS_SQUADRON),
                         (r.game.state.ships[0].pose[:2], spots.OVERLAPS_SHIP)):
        before = snapshot(r.game)
        assert r.preview_spot(0, *spot)["reason"] == SPOT_REFUSALS[reason]
        assert snapshot(r.game) == before
        refused(r, SPOT_REFUSALS[reason], lambda: r.answer_spot(0, *spot, r.answered))


def test_the_same_spot_twice_and_one_for_an_old_decision():
    r = moving()
    n, (x, y) = r.answered, squadron(r, TIE).centre
    r.answer_spot(0, x + 3, y, n)
    refused(r, ALREADY_ANSWERED, lambda: r.answer_spot(0, x + 3, y, n))
    refused(r, ALREADY_ANSWERED, lambda: r.answer_spot(0, x + 6, y, n - 1))
    for count in (None, True, "1", 1.0, 10**30, -1):
        refused(r, ALREADY_ANSWERED, lambda: r.answer_spot(0, x + 6, y, count))


def test_a_spot_after_the_time_ran_out_is_refused():
    r = moving()
    n, (x, y) = r.answered, squadron(r, TIE).centre
    r.time_out(0, DIAL_AT_TIMEOUT)
    assert squadron(r, TIE).centre == (x, y)
    refused(r, ALREADY_ANSWERED, lambda: r.answer_spot(0, x + 3, y, n))


def test_a_spot_when_none_is_asked_is_refused():
    r = room()
    assert not pending(r).open
    me = r.waiting_on
    refused(r, NO_SPOT_ASKED, lambda: r.answer_spot(me, 400, 400, r.answered))
    refused(r, NO_SPOT_ASKED, lambda: r.preview_spot(me, 400, 400))


def test_only_the_player_asked_may_answer_or_preview():
    r = moving()
    x, y = squadron(r, TIE).centre
    refused(r, NOT_YOUR_DECISION, lambda: r.answer_spot(1, x, y, r.answered))
    refused(r, NO_SPOT_ASKED, lambda: r.preview_spot(1, x, y))
    for nobody in (2, None, True, "0"):
        with pytest.raises(RoomError):
            r.preview_spot(nobody, x, y)
    bots = room(seats=(HUMAN, "random"))
    refused(bots, BOT_SEAT, lambda: bots.answer_spot(1, x, y, bots.answered))


def test_every_reason_has_a_sentence_of_its_own():
    reasons = {spots.NOT_A_SPOT, spots.OFF_TABLE, spots.TOO_FAR, spots.OVERLAPS_SHIP, spots.OVERLAPS_SQUADRON,
               spots.NOT_TOUCHING, spots.LEAVES_NO_ROOM}
    assert set(SPOT_REFUSALS) == reasons and len(set(SPOT_REFUSALS.values())) == len(reasons)
    assert all(is_sentence(text) for text in (*SPOT_REFUSALS.values(), NO_SPOT_ASKED))
