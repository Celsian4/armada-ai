"""The display's scene: a session's position at its cursor, with the timeline around it.

The Game-based part (``game_scene``, the JSON shapes, the hidden-information rules) lives in
``armada.view.scene`` and is shared with the website; this module adds the session's cursor, rounds and seats and, in a
game with squadrons, these and the spots suggested to the one that is asked where it goes.
"""

from __future__ import annotations

from typing import Any

from armada.display.session import Session
from armada.engine.steps import Decision
from armada.rules.spots import spot_of
from armada.view.scene import ALL, CourseEntry, View, _poly, game_scene, squadron_rows

__all__ = ["ALL", "View", "_poly", "game_scene", "scene"]


def scene(session: Session, view: View) -> dict[str, Any]:
    """The session's position at its cursor as ``view`` sees it, with the timeline around it.

    ``recorded_option`` is the index of the option recorded at the cursor inside the timeline (the page asks
    before an answer that differs from it discards the later steps); None at the end, at a chance, or when the
    viewer is not sent the options.

    A game with squadrons also has ``squadrons``, all of them (``armada.view.scene.squadron_rows``), and ``spot``: for
    a decision that takes a spot, the squadron it is about and the suggested spots with their options; else None."""
    out: dict[str, Any] = {
        "view": view, "cursor": session.cursor, "length": session.length,
        "rounds": [[r, i] for r, i in sorted(session.rounds.items())], "seats": list(session.seats),
        "waiting_for_human": session.waiting_for_human(),
    }
    out.update(game_scene(session.game, view, _last_course(session)))
    out["recorded_option"] = _recorded_option(session, out["pending"])
    if session.game.state.squadrons:
        out["squadrons"] = squadron_rows(session.game.state, session.ctx)  # public, every one of them
        out["spot"] = _spot(session)
    return out


# ---- parts ----

def _last_course(session: Session) -> CourseEntry | None:
    log = session.course_log
    before = [i for i in log if i < session.cursor]
    return log[max(before)] if before else None


def _spot(session: Session) -> dict[str, Any] | None:
    """What an open decision asks a spot for, with ``[option index, [x, y]]`` for each suggestion (all public)."""
    p = session.game.current()
    if not isinstance(p, Decision) or not p.open:
        return None
    return {"squadron": dict(p.context)["squadron"],
            "suggested": [[i, list(spot_of(o.payload))] for i, o in enumerate(p.options)]}


def _recorded_option(session: Session, pending: dict[str, Any] | None) -> int | None:
    """The index of the option recorded at the cursor, when the viewer is sent the options; else None."""
    p = session.game.current()
    if session.cursor >= session.length or not isinstance(p, Decision) or not pending or pending["options"] is None:
        return None
    recorded = session.recorded_answer
    return next((i for i, o in enumerate(p.options) if o.payload == recorded), None)
