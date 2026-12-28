"""The terminal seat with squadrons: the list of them, and a free spot typed as ``x y``. Without them it reads as it
always did."""

import io
import math

import pytest

from armada.engine.setup import new_game
from armada.geometry.primitives import Pose
from armada.rules.flow.squadron_activation import SQUADRON_MOVE, MoveSquadron
from armada.rules.spots import OVERLAPS_SQUADRON, TOO_FAR, spot_payload
from armada.scenarios.scenario import load_scenario
from armada.seats.runner import main
from armada.seats.terminal import TerminalSeat
from armada.view.spots import SPOT_REFUSALS
from tests.squadrons import squadron_scenario, table_game

RS = "amg-1.6.0"
TIE, X_WING, CORRAN = "tie-fighter-squadron", "x-wing-squadron", "corran-horn"
SHIPS = [(0, "cr90-corvette-a", Pose(100.0, 100.0, 0.0)), (1, "cr90-corvette-a", Pose(800.0, 800.0, math.pi))]


def ask(game, *replies):
    """The answer of a terminal seat that types ``replies``, and everything it was shown, its prompts too."""
    asked, shown, typed = game.current(), [], iter(replies)

    def read(prompt):
        shown.append(prompt)
        return next(typed)

    seat = TerminalSeat(read, shown.append)
    if hasattr(seat, "begin_game"):
        seat.begin_game(game.ctx, asked.player)
    answer = seat.choose(game.observe(asked.player), asked)
    assert next(typed, None) is None, "every reply was read"
    return answer, shown


def moving(at=(400.0, 400.0), other=(460.0, 400.0)):
    """A TIE fighter (uid 2) of player 0 about to move, with another of theirs (uid 3) near it."""
    game = table_game(SHIPS, [(0, TIE, at), (0, TIE, other)], MoveSquadron(2))
    assert game.current().kind == SQUADRON_MOVE and game.current().open
    return game


def test_a_game_without_squadrons_reads_as_it_always_did():
    game = new_game(RS, load_scenario("core_learn"), 0)
    _, shown = ask(game, "x", "300 300", "1")
    assert shown == [
        "Round 1, command phase. You are player 0.",
        "Your ships:",
        "  ship 0 victory-ii-class-star-destroyer: speed 1, shields 3/3/3/1, damage 0, dials ",
        "Opponent ships:",
        "  ship 1 cr90-corvette-a: speed 2, shields 2/2/2/1, damage 0, dials 0",
        "  ship 2 nebulon-b-escort-frigate: speed 2, shields 3/1/1/2, damage 0, dials 0",
        "set a command dial",
        "  1. navigate", "  2. squadron", "  3. concentrate_fire", "  4. repair",
        "Choose 1-4: ", "Not a choice: 'x'", "Choose 1-4: ", "Not a choice: '300 300'", "Choose 1-4: "]


def test_the_squadrons_are_listed_with_their_hull_and_state():
    game = new_game(RS, squadron_scenario(), 0)
    mine, other, black, x_wing, corran = game.state.squadrons
    mine.activated, other.hull = True, 1
    black.destroyed, black.hull = True, 0
    x_wing.centre = (400.0, 140.0)  # within distance 1 of the second TIE fighter only: these two are engaged
    _, shown = ask(game, "1")
    lines = shown[:shown.index("set a command dial")]
    at = lines.index("Your squadrons:")
    assert lines[at:] == [
        "Your squadrons:",
        f"  squadron {mine.uid} {TIE}: hull 3 of 3, at (250, 100), activated",
        f"  squadron {other.uid} {TIE}: hull 1 of 3, at (300, 100), engaged with {x_wing.uid}",
        f"  squadron {black.uid} black-squadron: hull 0 of 3, at (667, 90) DESTROYED",
        "Opponent squadrons:",
        f"  squadron {x_wing.uid} {X_WING}: hull 5 of 5, at (400, 140), engaged with {other.uid}",
        f"  squadron {corran.uid} {CORRAN}: hull 5 of 5, at (700, 800), tokens brace (ready), brace (ready)",
    ]
    assert lines[1] == "Your ships:" and "Opponent ships:" in lines[:at], "the ships come first, as ever"


def test_a_suggested_spot_is_taken_by_its_number():
    game = moving()
    answer, shown = ask(game, "2")
    options = game.current().options
    assert answer == options[1].payload
    assert shown[-1] == f"Choose 1-{len(options)}, or type x y for another spot: "


@pytest.mark.parametrize("typed", ["400 450.5", " 400,450.5 ", "(400, 450.5)"])
def test_a_free_spot_is_typed_as_x_and_y(typed):
    game = moving()
    answer, _ = ask(game, typed)
    assert answer == spot_payload((400.0, 450.5))
    assert answer not in [o.payload for o in game.current().options]
    game.apply(answer)
    assert game.state.squadrons[0].centre == (400.0, 450.5)


def test_a_refused_spot_is_told_why_and_asked_again():
    game = moving()
    answer, shown = ask(game, "700 400", "450 400", "nan 400", "400 450")
    assert answer == spot_payload((400.0, 450.0))
    said = [line for line in shown if line in SPOT_REFUSALS.values()]
    assert said == [SPOT_REFUSALS[r] for r in (TOO_FAR, OVERLAPS_SQUADRON, "not_a_spot")]


@pytest.mark.parametrize("typed", ["400", "four hundred", "1 2 3", "", "a b"])
def test_what_is_neither_a_number_of_an_option_nor_a_spot_is_no_choice(typed):
    _, shown = ask(moving(), typed, "1")
    assert f"Not a choice: {typed!r}" in shown


def test_the_runner_plays_a_game_with_squadrons_at_the_terminal(monkeypatch, capsys):
    """Whole, through the command line: the person takes the first option of everything."""
    monkeypatch.setattr("sys.stdin", io.StringIO("1\n" * 5000))
    assert main(["--scenario", "core_squadrons", "--seats", "terminal", "random", "--seed", "1"]) == 0
    out = capsys.readouterr().out
    assert "Your squadrons:" in out and "squadron phase" in out and "Game over" in out
