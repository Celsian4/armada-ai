"""Games without squadrons go as they did on main before squadrons: what is stored, how it was made, and why it is never
made again are in ``ship_only_games.py``."""

import json
import os

import pytest

from armada.engine.records import replay
from armada.engine.steps import Decision
from armada.rules.flow.command_phase import SET_DIAL
from tests.engine.ship_only_games import (
    BENCHMARK,
    CASES,
    DATA_DIR,
    MATCHUPS,
    POSE_TOLERANCE,
    SCENARIOS,
    WRITE_ENV,
    Asked,
    case_data,
    end_state,
    finished,
    first_difference,
    live_scenario,
    load,
    path_of,
    play,
    questions,
    seats_of,
    with_squadrons,
    write,
)

# Marked slow, for their games take long: the beginner's up to 16 minutes. The other cases together take about two
# minutes (each is played twice), medium's mixed game among them: it plans some activations and leaves the rest to the
# habits.
SLOW = {"beginner-empire-republic", "hard-empire-republic",
        "beginner-separatists-rebels", "medium-separatists-rebels", "hard-separatists-rebels"}
every_case = pytest.mark.parametrize("case", CASES, ids=lambda case: case.name)
off_and_on = pytest.mark.parametrize("squadrons", [False, True], ids=["squadrons_off", "squadrons_on"])
# The settings that hold a bot's wall-clock cap, by seat. The other seats have none.
CAPPED_SETTINGS = {"beginner": "search", "medium": "planner", "hard": "planner"}


def check_end(case, game, stored):
    now = end_state(game)
    assert {**now, "poses": None} == {**stored.end, "poses": None}, f"{case.name} ends differently"
    same_poses = [pytest.approx(pose, abs=POSE_TOLERANCE) for pose in stored.end["poses"]]
    assert now["poses"] == same_poses, f"{case.name} ends with a ship in another place"


@pytest.mark.parametrize("case", [
    pytest.param(case, id=case.name, marks=[pytest.mark.slow] if case.name in SLOW else []) for case in CASES
])
@off_and_on
def test_the_game_goes_as_stored(case, squadrons):
    if os.environ.get(WRITE_ENV) and not squadrons:
        write(case)
    stored = load(case)
    if squadrons:
        case = with_squadrons(case)
    played = play(case)
    if difference := first_difference(stored.asked, played):
        pytest.fail(f"{case.name}: {difference}", pytrace=False)
    check_end(case, finished(case, played), stored)


@every_case
def test_the_stored_record_still_replays(case):
    stored = load(case)
    check_end(case, replay(stored.record, stored.scenario), stored)


@every_case
@off_and_on
def test_exactly_the_dials_are_hidden_from_the_opponent(case, squadrons):
    answers = load(case).record.answers
    asked = [question for question, _ in questions(with_squadrons(case) if squadrons else case, answers)
             if isinstance(question, Decision)]
    assert {question.kind for question in asked if question.hidden_from_opponent} == {SET_DIAL}
    assert all(question.hidden_from_opponent for question in asked if question.kind == SET_DIAL)


@every_case
def test_the_stored_game_is_of_the_case(case):
    assert load(case).case == case_data(case)


@pytest.mark.parametrize("name", SCENARIOS)
def test_the_scenario_is_still_made_as_stored(name):
    """Apart from the games, which are played from the stored scenarios and so do not depend on this."""
    live = live_scenario(name)
    if any(load(case).scenario != live for case in CASES if case.scenario == name):
        what = f"the match-up {name} of the {BENCHMARK} set" if name in MATCHUPS else f"the scenario {name}"
        pytest.fail(f"{what} is no longer the stored one: ship-only benchmarks have changed", pytrace=False)


def test_no_stored_game_is_left_over():
    assert {path.name for path in DATA_DIR.iterdir()} == {path_of(case).name for case in CASES}


@every_case
def test_no_seat_stops_for_the_clock(case):
    for name, seat in zip(case.seats, seats_of(case), strict=True):
        if name in CAPPED_SETTINGS:
            assert getattr(seat.profile, CAPPED_SETTINGS[name]).time_cap_s is None
        else:
            assert not hasattr(seat, "profile"), f"the seat {name} has a profile: does it have a wall-clock cap?"


def test_a_stored_game_is_never_replaced():
    case = CASES[0]
    before = path_of(case).read_bytes()
    with pytest.raises(FileExistsError, match="never made again"):
        write(case)
    assert path_of(case).read_bytes() == before


ASKED = [Asked(0, "set_dial", "set a command dial", (("ship", ship),), 4, "0a", "navigate") for ship in range(3)]


@pytest.mark.parametrize("played, expected", [
    ([ASKED[0], ASKED[1]._replace(answer="repair"), ASKED[2]], ("answer 1 of 3", "in: answer\n", "navigate", "repair")),
    ([*ASKED[:2], ASKED[2]._replace(options=5, digest="0b")], ("answer 2 of 3", "'set_dial'", "in: options, digest\n")),
    ([ASKED[1], ASKED[0], ASKED[2]], ("answer 0 of 3", "in: context\n")),
    (ASKED[:2], ("first 2 answers", "now:    the game is over")),
    ([*ASKED, ASKED[0]], ("first 3 answers", "stored: the game is over")),
])
def test_the_first_difference_is_named(played, expected):
    message = first_difference(ASKED, played)
    for part in expected:
        assert part in message


def test_equal_games_have_no_difference():
    from_file = [Asked(*json.loads(json.dumps(asked))) for asked in ASKED]
    assert first_difference(from_file, ASKED) is None
