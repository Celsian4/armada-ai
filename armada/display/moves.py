"""Course ghosts, limits and previews for a display session: thin wrappers over ``armada.view.moves``.

The code is Game-based and shared with the website (see ``armada.view.moves`` for the rules it follows); these
functions only take the session's game.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

from armada.display.session import Session
from armada.view import moves as _moves
from armada.view.moves import BEYOND_CHART, COURSE_TAG, NOT_OFFERED, TOOL_OVERLAPS, WRONG_JOINTS, course_payload

__all__ = ["BEYOND_CHART", "COURSE_TAG", "NOT_OFFERED", "TOOL_OVERLAPS", "WRONG_JOINTS", "course_limits",
           "course_payload", "ghosts", "preview"]


def ghosts(session: Session) -> list[dict[str, Any]]:
    """One ghost per offered course, in option order: its index, clicks, side and the planned base."""
    return _moves.ghosts(session.game)


def course_limits(session: Session) -> dict[str, Any] | None:
    """The clicks each joint may take (added yaw included) and the tool's sides, for the pending course."""
    return _moves.course_limits(session.game)


def preview(session: Session, clicks: Sequence[int], side: str | None) -> dict[str, Any]:
    """The course ``clicks``/``side`` for the pending course decision; see ``armada.view.moves.preview``."""
    return _moves.preview(session.game, clicks, side)
