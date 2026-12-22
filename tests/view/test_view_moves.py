"""The Game-based moves match the display's Session wrappers, for every offered course."""

import pytest

from armada.display import moves as display_moves
from armada.display.config import load_display_config
from armada.display.session import Session
from armada.engine.steps import Decision
from armada.rules.flow.maneuver import COURSE
from armada.seats.registry import HUMAN
from armada.view import moves as view_moves

RS = "amg-1.6.0"
SCEN = "core_learn"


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
