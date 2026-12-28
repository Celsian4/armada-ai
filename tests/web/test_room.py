"""The game room: whose decision it is, stale and malformed answers, courses, bots, and the record round trip."""

from __future__ import annotations

import dataclasses
import json
import random

import pytest

from armada.engine.records import INLINE_SCENARIO, GameRecord, apply_answers, replay
from armada.engine.setup import new_game
from armada.engine.steps import Chance, Decision, Option, Step
from armada.rules.compiler import load_ruleset
from armada.rules.flow.attack import SPEND_DEFENSE_TOKEN
from armada.rules.flow.command_phase import SET_DIAL
from armada.rules.flow.maneuver import COURSE
from armada.rules.flow.ship_phase import ACTIVATE_SHIP
from armada.rules.flow.squadron_phase import ACTIVATE_SQUADRON
from armada.scenarios.scenario import Scenario, load_scenario, scenario_from_text, scenario_to_toml
from armada.seats.registry import HUMAN
from armada.view import moves
from armada.view.moves import NOT_OFFERED, WRONG_JOINTS, course_limits, course_payload
from armada.view.scene import game_scene
from armada.web import room as room_module
from armada.web.replay import replays
from armada.web.room import (ALREADY_ANSWERED, BOT_SEAT, COURSE_REFUSALS, GAME_OVER, NO_SUCH_PLAYER, NOT_YOUR_DECISION,
                             GameRoom, RoomError)
from tests.web.sentences import is_sentence

RS = "amg-1.6.0"
SEED = 5
BOT = "random"
DIAL_AT_TIMEOUT = "squadron"
COMPILED = load_ruleset(RS)
SCENARIO = load_scenario("core_learn")
TEXT = scenario_to_toml(SCENARIO)
# What a browser may send where a number or a list is expected.
NOT_INDEXES = [None, True, 1.0, "0", [0], {"a": 1}, 10**30, -1]
NOT_CLICKS = [None, "12", 3, {"a": 1}, [[1], [2]], [1.5], [True], ["1"], [None]]
NOT_SIDES = [3, True, ["left"], {"side": "left"}, 1.5]
# What a corrupt record, or a bot gone wrong, may hold where an answer is expected.
NOT_PAYLOADS = [7, None, 1.5, "nothing offered", (), [0], {"a": 1}]
NOT_COURSE_PAYLOADS = [(COURSE,), (COURSE, (0,)), (COURSE, 3, "left"), (COURSE, (10**30,), "left"), COURSE]


def room(seats=(HUMAN, HUMAN), seed=SEED) -> GameRoom:
    return GameRoom(COMPILED, SCENARIO, TEXT, seed, seats)


def pending(r: GameRoom) -> Decision:
    p = r.game.current()
    assert isinstance(p, Decision)
    return p


def play(r: GameRoom, pick: random.Random, until=lambda r: False) -> None:
    """Answer every decision at random (people through ``answer``, bots through ``bot_move``) until ``until``."""
    while not r.over and not until(r):
        if r.bot_to_move:
            r.bot_move()
        else:
            r.answer(r.waiting_on, pick.randrange(len(pending(r).options)), r.view(r.waiting_on)["answered"])


def at_course(r: GameRoom) -> bool:
    return pending(r).kind == COURSE


def course_room(seats=(HUMAN, HUMAN)) -> GameRoom:
    r = room(seats)
    play(r, random.Random(SEED), at_course)
    assert not r.over
    return r


# ---- a new room ----

def test_new_room_waits_on_a_real_choice():
    r = room()
    p = pending(r)
    assert r.seats == (HUMAN, HUMAN) and not r.over and not r.bot_to_move
    assert r.waiting_on == p.player and len(p.options) > 1


def test_seat_count_must_match_the_scenario():
    with pytest.raises(ValueError):
        GameRoom(COMPILED, SCENARIO, TEXT, SEED, (HUMAN,))


def test_view_shape():
    r = room((HUMAN, BOT))
    for player in (0, 1):
        v = r.view(player)
        assert v["scene"] == game_scene(r.game, player, table=True)
        assert set(v) == {"scene", "log", "log_from", "answered", "seats", "you"}
        assert v["log_from"] == 0 and v["log"]
        assert v["answered"] == len(r.game.state.history)
        assert v["seats"] == [HUMAN, BOT] and v["you"] == player
        assert "thinking" not in v
        json.dumps(v)


def test_both_players_views_call_a_named_ship_by_its_name():
    names = {0: "Tantive IV", 2: '"><b>x</b>'}
    plain, named = room(), GameRoom(COMPILED, SCENARIO, TEXT, SEED, (HUMAN, HUMAN), names=names)
    assert named.names == names and plain.names == {}
    for player in (0, 1):
        for was, now in zip(plain.view(player)["scene"]["ships"], named.view(player)["scene"]["ships"]):
            name = names.get(was["uid"])
            assert was["given_name"] is None and was["title"] == was["class_title"]
            assert now == {**was, "given_name": name, "title": name or was["class_title"]}
        assert named.view(player)["log"] == plain.view(player)["log"]  # the log tells of ships by uid
    back = GameRoom.from_record(named.record(), TEXT, names=names)
    assert back.names == names and back.view(0)["scene"]["ships"] == named.view(0)["scene"]["ships"]
    assert GameRoom.from_record(named.record(), TEXT).names == {}


def test_view_sends_the_log_from_a_line_on():
    r = room((BOT, BOT))
    whole = r.view(0)["log"]
    while len(r.view(0)["log"]) == len(whole):
        r.bot_move()
    longer = r.view(0)["log"]
    for start in (0, 1, len(whole), len(longer)):
        v = r.view(0, log_from=start)
        assert v["log_from"] == start and v["log"] == longer[start:]
        assert {**v, "log": None, "log_from": None} == {**r.view(0), "log": None, "log_from": None}
    for wrong in (len(longer) + 1, -1, None, True, "1", 1.5):  # not a line of this log: all of it
        v = r.view(0, log_from=wrong)
        assert v["log_from"] == 0 and v["log"] == longer


@pytest.mark.parametrize("player", [2, -1, None, True, "0", 1.0])
def test_view_of_no_such_player_refused(player):
    with pytest.raises(RoomError):
        room().view(player)


# ---- answers ----

def test_answer_applies_and_counts():
    r = room()
    before = r.view(0)["answered"]
    r.answer(r.waiting_on, 0, before)
    assert r.view(0)["answered"] > before
    assert r.view(0)["answered"] == r.view(1)["answered"] == len(r.game.state.history)


def test_answer_wrong_player_refused():
    r = room()
    n = r.view(0)["answered"]
    with pytest.raises(RoomError):
        r.answer(1 - r.waiting_on, 0, n)
    assert r.view(0)["answered"] == n


def test_stale_answer_refused():
    r = room()
    n = r.view(0)["answered"]
    first = r.waiting_on
    r.answer(first, 0, n)
    after = r.view(0)["answered"]
    for player in (0, 1):  # a double click, or a second tab: the count names a decision already answered
        with pytest.raises(RoomError, match=ALREADY_ANSWERED):
            r.answer(player, 0, n)
    with pytest.raises(RoomError, match=ALREADY_ANSWERED):
        r.answer(r.waiting_on, 0, after + 1)
    assert r.view(0)["answered"] == after


def test_answer_index_out_of_range_refused():
    r = room()
    n = r.view(0)["answered"]
    with pytest.raises(RoomError):
        r.answer(r.waiting_on, len(pending(r).options), n)
    assert r.view(0)["answered"] == n


@pytest.mark.parametrize("bad", NOT_INDEXES)
def test_answer_malformed_index_refused(bad):
    r = room()
    n = r.view(0)["answered"]
    with pytest.raises(RoomError):
        r.answer(r.waiting_on, bad, n)
    assert r.view(0)["answered"] == n


@pytest.mark.parametrize("bad", [None, True, 1.0, "0", [0], 10**30])
def test_answer_malformed_count_refused(bad):
    r = room()
    with pytest.raises(RoomError):
        r.answer(r.waiting_on, 0, bad)


def test_answer_for_a_bot_seat_refused():
    r = room((BOT, BOT))
    with pytest.raises(RoomError):
        r.answer(r.waiting_on, 0, r.view(0)["answered"])


def test_forced_steps_are_taken_by_the_room():
    """Between asks the room resolves chance and single-option decisions itself."""
    r = room()
    pick = random.Random(SEED)
    while not r.over:
        p = pending(r)
        assert len(p.options) > 1 and r.waiting_on == p.player
        r.answer(p.player, pick.randrange(len(p.options)), r.view(0)["answered"])
    assert r.waiting_on is None and r.game.current() is None


def test_game_over_refuses_everything():
    r = room()
    play(r, random.Random(SEED))
    n = r.view(0)["answered"]
    assert r.over and r.waiting_on is None and not r.bot_to_move
    assert r.view(0)["scene"]["game_over"] and r.view(0)["scene"]["result"] is not None
    for player in (0, 1):
        with pytest.raises(RoomError, match=GAME_OVER):
            r.answer(player, 0, n)
        with pytest.raises(RoomError, match=GAME_OVER):
            r.answer_course(player, [0], "left", n)
        with pytest.raises(RoomError):
            r.preview(player, [0], "left")
    with pytest.raises(RoomError):
        r.bot_move()


# ---- open decisions ----

@dataclasses.dataclass(frozen=True)
class AskOpen(Step):
    """An open decision of ``player`` that lists one answer, or a closed one."""

    player: int
    open: bool = True

    def run(self, g, ctx):
        return Decision(self.player, "toy", "pick", (Option("listed", "listed"),), open=self.open)

    def validate(self, g, ctx, payload):
        if payload != "free":
            raise ValueError("not_free")

    def answer(self, g, ctx, payload):
        pass


def asking(step: Step, seats=(HUMAN, HUMAN)) -> GameRoom:
    """A room whose game asks ``step`` before it goes on, as it would after an answer."""
    r = room(seats)
    r.game.state.stack.append(step)
    r.game._pending = None
    r._settle()
    return r


@pytest.mark.parametrize("seats", [(HUMAN, HUMAN), (BOT, HUMAN)])
def test_an_open_decision_with_one_option_is_never_answered_by_the_room(seats):
    r = asking(AskOpen(0), seats)
    assert r.answered == 0 and pending(r).open and r.waiting_on == 0
    assert r.bot_to_move == (seats[0] == BOT)
    assert r._is_persons_choice(pending(r)) == (seats[0] == HUMAN)  # so its time can run out, also after a reload
    if r.bot_to_move:
        r.bot_move()
    else:
        r.answer(0, 0, 0)
    assert r.game.state.history[0] == "listed" and r.waiting_on is not None


def test_a_closed_decision_with_one_option_is_still_answered_by_the_room():
    r = asking(AskOpen(0, open=False))
    assert r.game.state.history == ["listed"] and not pending(r).open


# ---- courses ----

def test_course_limits_only_for_the_player_deciding():
    r = course_room()
    me = r.waiting_on
    assert r.view(me)["course"] == course_limits(r.game) and r.view(me)["course"] is not None
    assert "course" not in r.view(1 - me)
    assert "course" not in room().view(0)  # no course is pending in a new game


def test_course_by_clicks():
    r = course_room()
    me, n = r.waiting_on, r.view(0)["answered"]
    _, clicks, side = pending(r).options[-1].payload
    ship = r.view(me)["course"]["ship"]
    r.answer_course(me, list(clicks), side, n)
    assert r.game.state.history[n] == course_payload(clicks, side)
    trace = r.view(1 - me)["scene"]["trace"]  # both players see where the ship moved from
    assert trace is not None and trace["ship"] == ship
    assert r.view(me)["scene"]["trace"] == trace


def test_course_not_offered_refused_with_the_reason():
    r = course_room()
    me, n = r.waiting_on, r.view(0)["answered"]
    speed = r.view(me)["course"]["speed"]
    with pytest.raises(RoomError) as refusal:
        r.answer_course(me, [0] * (speed + 1), "left", n)
    assert str(refusal.value) == COURSE_REFUSALS[WRONG_JOINTS]
    with pytest.raises(RoomError) as refusal:
        r.answer_course(me, [0] * speed, "upwards", n)
    assert str(refusal.value) == COURSE_REFUSALS[NOT_OFFERED]
    with pytest.raises(RoomError) as refusal:
        r.answer_course(me, [10**30] * speed, "left", n)
    assert str(refusal.value) in COURSE_REFUSALS.values()
    assert r.view(0)["answered"] == n


def test_course_checks_player_and_count():
    r = course_room()
    me, n = r.waiting_on, r.view(0)["answered"]
    _, clicks, side = pending(r).options[0].payload
    with pytest.raises(RoomError):
        r.answer_course(1 - me, list(clicks), side, n)
    with pytest.raises(RoomError, match=ALREADY_ANSWERED):
        r.answer_course(me, list(clicks), side, n - 1)
    assert r.view(0)["answered"] == n


def test_course_when_none_is_asked_refused():
    r = room()
    assert not at_course(r)
    with pytest.raises(RoomError):
        r.answer_course(r.waiting_on, [0], "left", r.view(0)["answered"])


@pytest.mark.parametrize("bad", NOT_CLICKS)
def test_malformed_clicks_refused(bad):
    r = course_room()
    me, n = r.waiting_on, r.view(0)["answered"]
    with pytest.raises(RoomError):
        r.answer_course(me, bad, "left", n)
    with pytest.raises(RoomError):
        r.preview(me, bad, "left")
    assert r.view(0)["answered"] == n


@pytest.mark.parametrize("bad", NOT_SIDES)
def test_malformed_side_refused(bad):
    r = course_room()
    me, n = r.waiting_on, r.view(0)["answered"]
    clicks = list(pending(r).options[0].payload[1])
    with pytest.raises(RoomError):
        r.answer_course(me, clicks, bad, n)
    with pytest.raises(RoomError):
        r.preview(me, clicks, bad)
    assert r.view(0)["answered"] == n


def test_preview_reasons():
    r = course_room()
    me, n = r.waiting_on, r.view(0)["answered"]
    limits = r.view(me)["course"]
    for i, o in enumerate(pending(r).options):
        got = r.preview(me, list(o.payload[1]), o.payload[2])
        assert got["legal"] and got["reason"] is None and got["option_index"] == i
    # the reason is a whole sentence for the player, the one a refused answer of that course gets
    assert r.preview(me, [0] * (limits["speed"] + 1), "left")["reason"] == COURSE_REFUSALS[WRONG_JOINTS]
    assert r.preview(me, [0] * limits["speed"], "upwards")["reason"] == COURSE_REFUSALS[NOT_OFFERED]
    huge = r.preview(me, [10**30] * limits["speed"], limits["sides"][0])
    assert not huge["legal"] and is_sentence(huge["reason"])
    # the dev display's preview keeps its short reasons
    assert moves.preview(r.game, [0] * (limits["speed"] + 1), "left")["reason"] == WRONG_JOINTS
    json.dumps(huge)
    assert r.view(0)["answered"] == n  # a preview changes nothing


def test_preview_only_for_the_player_deciding():
    r = course_room()
    _, clicks, side = pending(r).options[0].payload
    with pytest.raises(RoomError):
        r.preview(1 - r.waiting_on, list(clicks), side)
    fresh = room()
    with pytest.raises(RoomError):
        fresh.preview(fresh.waiting_on, [0], "left")


# ---- bots ----

def test_bot_vs_bot_finishes():
    r = room((BOT, BOT))
    assert r.bot_to_move
    while not r.over:
        before = r.view(0)["answered"]
        r.bot_move()
        assert r.view(0)["answered"] > before
    assert not r.bot_to_move and r.record().result is not None


def test_bot_vs_bot_is_reproducible():
    a, b = room((BOT, BOT)), room((BOT, BOT))
    for r in (a, b):
        while not r.over:
            r.bot_move()
    assert a.record() == b.record()
    assert a.record() != _finished((BOT, BOT), SEED + 1).record()


def _finished(seats, seed) -> GameRoom:
    r = room(seats, seed)
    play(r, random.Random(seed))
    return r


def test_bot_move_refused_on_a_persons_decision():
    r = room((HUMAN, HUMAN))
    n = r.view(0)["answered"]
    with pytest.raises(RoomError):
        r.bot_move()
    assert r.view(0)["answered"] == n


@pytest.mark.parametrize("bad", NOT_PAYLOADS + NOT_COURSE_PAYLOADS)
def test_bot_answer_that_is_not_offered_is_a_value_error(bad, monkeypatch):
    """A bot is the server's own code: its bad answer is the engine's ValueError, not a player's RoomError."""
    r = course_room((BOT, BOT))
    n, trace = r.view(0)["answered"], r.view(0)["scene"]["trace"]
    monkeypatch.setattr(r._bots[r.waiting_on], "choose", lambda observation, decision: bad)
    with pytest.raises(ValueError):
        r.bot_move()
    assert r.view(0)["answered"] == n and r.view(0)["scene"]["trace"] == trace and at_course(r)


def test_person_against_bot_takes_turns():
    r = room((HUMAN, BOT))
    pick = random.Random(SEED)
    turns = set()
    while not r.over:
        assert r.bot_to_move == (r.waiting_on == 1)
        turns.add(r.waiting_on)
        if r.bot_to_move:
            r.bot_move()
        else:
            r.answer(0, pick.randrange(len(pending(r).options)), r.view(0)["answered"])
    assert turns == {0, 1}


# ---- turns, and a player whose time is up ----

def time_lines(r: GameRoom, player: int = 0) -> list[dict]:
    return [line for line in r.view(player)["log"] if line["kind"] == "time_ran_out"]


def turns_started(record: GameRecord, scenario: Scenario = SCENARIO) -> list[int]:
    """For each number of answers, how many turns had started: one with every round (its command phase comes first)
    and one with every question which ship, or which first squadron of a turn, to activate, also when there is only
    one to answer with."""
    game = new_game(COMPILED, scenario, record.seed, auto_single=False)
    started, rounds, out = 0, 0, []
    steps = apply_answers(game, record.answers, partial=True)
    while True:
        asked = game.current()
        started += (game.state.round != rounds) + (isinstance(asked, Decision) and (
            asked.kind == ACTIVATE_SHIP
            or asked.kind == ACTIVATE_SQUADRON and dict(asked.context)["activation"] == 1))
        rounds = game.state.round
        out.append(started)
        if next(steps, None) is None:
            return out


def test_a_turn_starts_with_every_command_phase_and_every_ship_to_activate():
    r = room()
    seen = {r.answered: r.turn}
    pick = random.Random(SEED)
    while not r.over:
        r.answer(r.waiting_on, pick.randrange(len(pending(r).options)), r.answered)
        seen[r.answered] = r.turn
    started = turns_started(r.record())
    assert seen == {answers: started[answers] for answers in seen}
    activated = sum(line["kind"] == "ship_activated" for line in r.view(0)["log"])
    assert activated and r.turn == r.game.state.round + activated  # nobody has a pass token here
    assert GameRoom.from_record(r.record(), TEXT).turn == r.turn


def test_time_out_while_choosing_a_ship_runs_to_the_end_of_its_activation():
    r = room()
    play(r, random.Random(SEED), lambda r: pending(r).kind == ACTIVATE_SHIP)
    me, turn, first = r.waiting_on, r.turn, pending(r).options[0].payload
    n, lines = r.answered, len(r.view(me)["log"])
    r.time_out(me, DIAL_AT_TIMEOUT)
    assert r.game.state.history[n] == first and r.game.state.ships[first[1]].activated
    assert r.turn > turn and r.timeouts == (n,)
    for player in (0, 1):
        told = r.view(player)["log"][lines:]
        assert [line["kind"] for line in told[:2]] == ["time_ran_out", "ship_activated"]
        assert told[0] == {"kind": "time_ran_out", "round": told[1]["round"], "phase": "ship", "player": me}
        assert time_lines(r, player) == [told[0]]
        assert not any(line["kind"] == "attack_declared" for line in told)


def test_time_out_in_the_command_phase_sets_every_dial_and_leaves_the_opponents():
    r = room()
    assert pending(r).kind == SET_DIAL
    me, turn = r.waiting_on, r.turn
    r.time_out(me, DIAL_AT_TIMEOUT)
    assert r.waiting_on == 1 - me and pending(r).kind == SET_DIAL and r.turn == turn
    dials = [ship.dials for ship in r.game.state.ships if ship.owner == me]
    assert dials and all(dials) and {dial for stack in dials for dial in stack} == {DIAL_AT_TIMEOUT}
    r.time_out(1 - me, DIAL_AT_TIMEOUT)  # both can run out in one turn: a line for each
    assert [line["player"] for line in time_lines(r)] == [me, 1 - me] and len(r.timeouts) == 2


def defender_asked_twice() -> tuple[GameRoom, int]:
    """A room where a player ran out of time in the other's activation and is asked again in it, and the player."""
    def defending(r: GameRoom) -> bool:
        return pending(r).kind == SPEND_DEFENSE_TOKEN and r.game.state.turn_player != r.waiting_on

    for seed in range(20):
        r, pick = room(seed=seed), random.Random(seed)
        play(r, pick, defending)
        while not r.over:
            me, turn = r.waiting_on, r.turn
            r.time_out(me, DIAL_AT_TIMEOUT)
            assert r.over or r.waiting_on == 1 - me or r.turn > turn  # stopped as soon as the opponent is asked
            play(r, pick, lambda r: r.waiting_on == me or r.turn > turn)
            if not r.over and r.turn == turn:
                return r, me
            play(r, pick, defending)
    raise AssertionError("no game asked a player twice in the other's activation")


def test_time_out_in_the_opponents_activation_stops_when_the_opponent_is_asked():
    r, me = defender_asked_twice()
    turn, before, answered, lines = r.turn, r.timeouts, r.answered, time_lines(r)
    spent = [ship.tokens for ship in r.game.state.clone().ships if ship.owner == me]
    asked = pending(r).kind
    r.time_out(me, DIAL_AT_TIMEOUT)  # out of time already in this turn: answered, but not told again
    assert r.answered > answered and r.timeouts == before and time_lines(r) == lines
    assert r.over or r.waiting_on == 1 - me or r.turn > turn
    if asked == SPEND_DEFENSE_TOKEN:
        assert [ship.tokens for ship in r.game.state.ships if ship.owner == me] == spent


def test_a_reload_in_the_turn_of_a_timeout_does_not_tell_it_again():
    r, me = defender_asked_twice()
    back = GameRoom.from_record(r.record(), TEXT, timeouts=r.timeouts)
    assert back.turn == r.turn and back.timeouts == r.timeouts
    back.time_out(me, DIAL_AT_TIMEOUT)
    assert back.timeouts == r.timeouts and time_lines(back) == time_lines(r)


def test_time_out_is_refused_when_the_game_does_not_wait_for_that_person():
    r = room((HUMAN, BOT))
    play(r, random.Random(SEED), lambda r: r.waiting_on == 0)
    n = r.answered
    for player, refusal in ((1, BOT_SEAT), (2, NO_SUCH_PLAYER), (None, NO_SUCH_PLAYER)):
        with pytest.raises(RoomError, match=refusal):
            r.time_out(player, DIAL_AT_TIMEOUT)
    play(r, random.Random(SEED), lambda r: r.waiting_on == 1)
    with pytest.raises(RoomError, match=NOT_YOUR_DECISION):
        r.time_out(0, DIAL_AT_TIMEOUT)
    assert r.timeouts == () and time_lines(r) == [] and r.answered > n
    play(r, random.Random(SEED))
    with pytest.raises(RoomError, match=GAME_OVER):
        r.time_out(0, DIAL_AT_TIMEOUT)


@pytest.mark.parametrize("seats", [(HUMAN, HUMAN), (HUMAN, BOT)])
def test_a_game_nobody_answers_in_time_is_played_to_its_end(seats):
    r = room(seats)
    while not r.over:
        if r.bot_to_move:
            r.bot_move()
        else:
            r.time_out(r.waiting_on, DIAL_AT_TIMEOUT)
    assert r.record().result is not None and len(time_lines(r)) == len(r.timeouts) > r.game.state.round
    assert seats[1] == HUMAN or {line["player"] for line in time_lines(r)} == {0}


def _timed_out_now_and_then(seed: int = SEED) -> GameRoom:
    """A whole game at random in which the people run out of time at about one decision in eight."""
    r, pick = room(seed=seed), random.Random(seed)
    while not r.over:
        if pick.random() < 1 / 8:
            r.time_out(r.waiting_on, DIAL_AT_TIMEOUT)
        else:
            r.answer(r.waiting_on, pick.randrange(len(pending(r).options)), r.answered)
    assert len(r.timeouts) > 2 and {line["player"] for line in time_lines(r)} == {0, 1}
    return r


def test_a_game_with_timeouts_reloads_to_the_same_state_and_log():
    r = _timed_out_now_and_then()
    back = GameRoom.from_record(GameRecord.from_json(r.record().to_json()), TEXT, timeouts=r.timeouts)
    assert back.record() == r.record() and back.timeouts == r.timeouts and back.turn == r.turn
    assert all(back.view(player) == r.view(player) for player in (0, 1))
    untold = GameRoom.from_record(r.record(), TEXT)  # saved before there were timeouts, or their file is lost
    assert untold.timeouts == () and time_lines(untold) == []
    for player in (0, 1):
        assert untold.view(player)["scene"] == r.view(player)["scene"]
        assert untold.view(player)["log"] == [e for e in r.view(player)["log"] if e["kind"] != "time_ran_out"]


def test_a_replay_tells_the_timeouts_at_the_answers_they_forced():
    r = _timed_out_now_and_then()
    for seat, made in enumerate(replays(r.record(), TEXT, timeouts=r.timeouts)):
        steps = made["steps"]
        assert [line for step in steps for line in step["log"]] == r.view(seat)["log"]
        told = [n for n, step in enumerate(steps) for line in step["log"] if line["kind"] == "time_ran_out"]
        assert told == [n + 1 for n in r.timeouts]  # step n + 1 is the one answer n made
        assert all(steps[n]["log"][0]["kind"] == "time_ran_out" for n in told)


def test_timeouts_that_do_not_fit_the_record_are_ignored():
    r = _timed_out_now_and_then()
    record = r.record()
    game = new_game(COMPILED, SCENARIO, record.seed, auto_single=False)
    dice = next(n for n, (asked, _) in enumerate(apply_answers(game, record.answers)) if isinstance(asked, Chance))
    end = len(record.answers)
    wrong = (dice, end, end + 1, -1)
    back = GameRoom.from_record(record, TEXT, timeouts=(*wrong, *r.timeouts))
    assert back.timeouts == r.timeouts and back.view(0) == r.view(0)  # and so they are not saved again
    assert replays(record, TEXT, timeouts=(*wrong, *r.timeouts)) == replays(record, TEXT, timeouts=r.timeouts)


def test_a_timeout_at_an_answer_no_person_was_waited_for_is_ignored():
    """A bot has no clock, and a decision with one option is the room's to answer: neither can have run out."""
    r, pick = room((HUMAN, BOT)), random.Random(SEED)
    while not r.over:
        if r.bot_to_move:
            r.bot_move()
        elif not r.timeouts:
            r.time_out(r.waiting_on, DIAL_AT_TIMEOUT)
        else:
            r.answer(r.waiting_on, pick.randrange(len(pending(r).options)), r.answered)
    record = r.record()
    game = new_game(COMPILED, SCENARIO, record.seed, auto_single=False)
    bots, single = [], []
    for n, (asked, _) in enumerate(apply_answers(game, record.answers)):
        if isinstance(asked, Decision):
            if asked.player == 1:
                bots.append(n)
            elif len(asked.options) == 1:
                single.append(n)
    assert bots and single
    for wrong in (bots, single):
        back = GameRoom.from_record(record, TEXT, timeouts=(*wrong, *r.timeouts))
        assert back.timeouts == r.timeouts and back.view(0) == r.view(0)


# ---- the record ----

def test_record_has_seats_and_inline_scenario():
    r = room((HUMAN, BOT))
    rec = r.record()
    assert rec.seats == (HUMAN, BOT) and rec.scenario == INLINE_SCENARIO and rec.seed == SEED
    assert rec.result is None and rec.answers == tuple(r.game.state.history)
    done = _finished((BOT, BOT), SEED).record()
    assert done.result is not None
    assert replay(done, scenario_from_text(TEXT, "room"), COMPILED).result() == done.result


def test_record_round_trip():
    r = room((HUMAN, BOT))
    play(r, random.Random(SEED), lambda r: at_course(r) and r.view(0)["scene"]["trace"] is not None)
    assert not r.over
    rec = GameRecord.from_json(r.record().to_json())  # as the store keeps it
    back = GameRoom.from_record(rec, TEXT)
    for player in (0, 1):
        assert back.view(player) == r.view(player)
    assert back.seats == r.seats and back.waiting_on == r.waiting_on and back.bot_to_move == r.bot_to_move
    assert back.record() == r.record()


def test_reloaded_room_plays_to_the_end():
    r = room((HUMAN, BOT))
    first_round = r.game.state.round
    play(r, random.Random(SEED), lambda r: r.game.state.round != first_round)  # a whole round in, dice included
    assert not r.over
    rec = r.record()
    ends = []
    for _ in range(2):
        back = GameRoom.from_record(rec, TEXT)
        play(back, random.Random(SEED))
        assert back.over and back.record().answers[:len(rec.answers)] == rec.answers
        final = back.record()
        assert replay(final, scenario_from_text(TEXT, "room"), COMPILED).result() == final.result
        ends.append(final)
    assert ends[0] == ends[1]  # the dice after a reload depend only on the seed and where the record ended


def test_planner_levels_play_through_the_room_and_a_reload():
    r = room(("hard", "medium"))
    for _ in range(25):
        r.bot_move()
    assert not r.over
    answered = r.view(0)["answered"]
    back = GameRoom.from_record(GameRecord.from_json(r.record().to_json()), TEXT)
    assert back.view(0)["answered"] == answered > 0
    while back.bot_to_move:
        back.bot_move()
    final = back.record()
    assert back.over and final.seats == ("hard", "medium") and final.result is not None
    assert back.view(0)["answered"] > answered


def test_reload_of_a_finished_game():
    r = _finished((BOT, BOT), SEED)
    back = GameRoom.from_record(r.record(), TEXT)
    assert back.over and back.view(0) == r.view(0) and back.record() == r.record()


def test_the_view_is_the_table_scene_with_the_log():
    r = room((BOT, BOT))
    first_round = r.game.state.round
    play(r, random.Random(SEED), lambda r: r.game.state.round != first_round)
    for player in (0, 1):
        view = r.view(player)
        assert view["scene"] == game_scene(r.game, player, r._last_course, table=True)
        assert {"rules", "measures", "attack"} <= set(view["scene"])
        log = view["log"]
        assert [e["kind"] for e in log[:2]] == ["round_started", "phase_started"]
        assert log[-1]["round"] == r.game.state.round and {e["kind"] for e in log} >= {"ship_moved", "dial_revealed"}
        json.dumps(view)
    mine = [e for e in r.view(0)["log"] if e["kind"] == "dial_set"]
    assert {"command" in e for e in mine} == {True, False}  # my dials by name, the opponent's only as set


def test_a_reloaded_room_tells_the_same_log():
    r = room((BOT, BOT))
    play(r, random.Random(SEED), lambda r: r.view(0)["scene"]["attack"] is not None
         and r.view(0)["scene"]["attack"]["pool"])
    assert not r.over
    back = GameRoom.from_record(r.record(), TEXT)
    for player in (0, 1):
        assert back.view(player) == r.view(player)
    assert back.view(0)["scene"]["attack"]["pool"]


def test_from_record_refuses_a_changed_ruleset():
    rec = room().record()
    with pytest.raises(ValueError):
        GameRoom.from_record(dataclasses.replace(rec, ruleset_hash="changed"), TEXT)


def test_from_record_refuses_a_record_without_seats():
    rec = room().record()
    with pytest.raises(ValueError):
        GameRoom.from_record(dataclasses.replace(rec, seats=None), TEXT)


def _with_answer(rec: GameRecord, answer) -> GameRecord:
    return dataclasses.replace(rec, answers=rec.answers + (answer,))


@pytest.mark.parametrize("bad", NOT_PAYLOADS + NOT_COURSE_PAYLOADS)
def test_from_record_refuses_an_answer_that_does_not_fit_a_course(bad):
    rec = course_room().record()
    with pytest.raises(ValueError):
        GameRoom.from_record(_with_answer(rec, bad), TEXT)


@pytest.mark.parametrize("bad", NOT_PAYLOADS + NOT_COURSE_PAYLOADS)
def test_from_record_refuses_an_answer_that_does_not_fit_a_choice(bad):
    r = room()
    assert not at_course(r)
    with pytest.raises(ValueError):
        GameRoom.from_record(_with_answer(r.record(), bad), TEXT)


def test_from_record_refuses_an_option_index_in_place_of_an_answer():
    """A record holds the options' payloads; an index, in range or past the end, is not one of them."""
    r = room()
    options = pending(r).options
    assert not any(isinstance(o.payload, int) for o in options)
    for index in (0, len(options)):
        with pytest.raises(ValueError):
            GameRoom.from_record(_with_answer(r.record(), index), TEXT)


def test_from_record_refuses_answers_after_the_game_is_over():
    rec = _finished((BOT, BOT), SEED).record()
    with pytest.raises(ValueError):
        GameRoom.from_record(_with_answer(rec, rec.answers[-1]), TEXT)


def test_every_refusal_is_a_whole_sentence():
    """The page shows a refusal as it is: no capital or full stop is added there."""
    names = ("GAME_OVER", "ALREADY_ANSWERED", "NOT_YOUR_DECISION", "BOT_SEAT", "NO_SUCH_PLAYER", "NO_SUCH_OPTION",
             "NO_COURSE_ASKED", "BAD_COURSE", "NOT_A_BOT_DECISION")
    texts = {name: getattr(room_module, name) for name in names}
    assert all(is_sentence(text) for text in texts.values()), texts
    reasons = {value for name, value in vars(moves).items()
               if name in ("WRONG_JOINTS", "BEYOND_CHART", "TOOL_OVERLAPS", "NOT_OFFERED")}
    assert set(COURSE_REFUSALS) == reasons and len(reasons) == 4  # a sentence for every reason a preview gives
    assert all(is_sentence(text) for text in COURSE_REFUSALS.values()), COURSE_REFUSALS
