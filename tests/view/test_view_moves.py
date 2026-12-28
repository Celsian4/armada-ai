"""The Game-based moves match the display's Session wrappers, for every offered course."""

import pytest

from armada.data.cards import load_ship_card
from armada.display import moves as display_moves
from armada.display.config import load_display_config
from armada.display.session import Session
from armada.engine.steps import Decision
from armada.geometry.primitives import Pose
from armada.rules.flow.maneuver import COURSE
from armada.seats.registry import HUMAN
from armada.view import moves as view_moves

from tests.squadrons import END, FAR, SMALL, flying

RS = "amg-1.6.0"
SCEN = "core_learn"
ASTEROID, TIE, XWING = "asteroid_field_1", "tie-fighter-squadron", "x-wing-squadron"


@pytest.fixture(scope="module")
def session() -> Session:
    s = Session.new(RS, SCEN, 0, (HUMAN, HUMAN), load_display_config())
    while True:
        p = s.game.current()
        if isinstance(p, Decision) and p.kind == COURSE:
            return s
        s.answer(p.options[0].payload) if isinstance(p, Decision) and len(p.options) > 1 else s.advance()


def test_preview_over_game_matches_session(session):
    p = session.game.current()
    assert isinstance(p, Decision) and p.options
    for o in p.options:
        _, clicks, side = o.payload
        got = view_moves.preview(session.game, clicks, side)
        assert got == display_moves.preview(session, clicks, side)
        assert got["legal"]
    assert view_moves.preview(session.game, [], None) == display_moves.preview(session, [], None)


def test_limits_and_ghosts_over_game_match_session(session):
    assert view_moves.course_limits(session.game) == display_moves.course_limits(session)
    assert view_moves.course_limits(session.game) is not None
    assert view_moves.ghosts(session.game) == display_moves.ghosts(session)
    assert len(view_moves.ghosts(session.game)) == len(session.game.current().options)


def test_course_payload_is_shared():
    assert view_moves.course_payload([1], "left") == display_moves.course_payload([1], "left")


def test_no_course_pending_gives_nothing():
    s = Session.new(RS, SCEN, 0, (HUMAN, HUMAN), load_display_config())
    assert view_moves.course_limits(s.game) is None and view_moves.ghosts(s.game) == []


UNDER = ((0, TIE, (390.0, 390.0)), (1, XWING, (410.0, 425.0)))  # both lie where ``flying`` ends


@pytest.mark.parametrize("cards_left", [1, 2])
def test_a_preview_over_squadrons_goes_on_to_the_obstacle(cards_left):
    """The asteroid field's card destroys a ship that can take no more."""
    game = flying(UNDER, obstacles=[(ASTEROID, END)], more=[(0, SMALL, Pose(100.0, 800.0, 0.0)), FAR])
    ship, deck = game.state.ships[0], game.state.decks[0]
    ship.facedown = [deck.draw.pop() for _ in range(load_ship_card(SMALL).hull - cards_left)]
    game.current()
    centres = [s.centre for s in game.state.squadrons]
    seen = view_moves.preview(game, [0], "left")
    assert seen["legal"] and not seen["differs"] and seen["actual"]["base"] == seen["planned"]
    assert seen["actual"]["destroyed"] == (cards_left == 1)
    assert [s.centre for s in game.state.squadrons] == centres and game.current().kind == COURSE


def test_a_preview_over_squadrons_shows_a_ship_lost_off_the_table():
    end = Pose(400.0, 914.4 - 20.0, END.heading)
    game = flying([(0, TIE, (385.0, 890.0)), (1, XWING, (422.0, 890.0))], end=end,
                  more=[(0, SMALL, Pose(100.0, 200.0, 0.0)), FAR])
    assert view_moves.preview(game, [0], "left")["actual"]["destroyed"]
