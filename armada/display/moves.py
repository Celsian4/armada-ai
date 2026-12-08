"""Course ghosts, limits and previews: what the page needs to let a human set the maneuver tool.

Legality comes only from the engine: a course is legal when its payload is one of the pending ``course``
decision's options. When it is not, the reason names the first rule it breaks, checked in this order: the number
of joints, the speed chart (with any added yaw, read from the yaw chart the decision used), the tool overlapping
the ship's final position on that side, else simply not offered. ``preview`` never raises for any input.

``actual`` is where the engine would leave the ship: a clone of the session's game answers the course and runs
to its next ask, so ship overlaps, obstacles and the play area are the engine's own. The session is never changed.
"""

from __future__ import annotations

from collections.abc import Hashable, Sequence
from typing import Any

from armada.display.scene import _poly
from armada.display.session import Session
from armada.engine.state import ShipState
from armada.engine.steps import Decision
from armada.geometry.maneuver import final_pose, tool_footprint, tool_overlaps_final
from armada.geometry.shapes import PlacedShip
from armada.rules.flow.maneuver import COURSE, SIDES, ChooseCourse, added_yaw, yaw_chart

WRONG_JOINTS = "wrong number of joints"
BEYOND_CHART = "beyond the speed chart"
TOOL_OVERLAPS = "the tool overlaps the ship's final position on this side"
NOT_OFFERED = "not offered"

COURSE_TAG = "course"  # the first item of every course payload


def course_payload(clicks: Sequence[int], side: str | None) -> tuple:
    return (COURSE_TAG, tuple(clicks), side)


def _pending(session: Session) -> tuple[Decision, ShipState, ChooseCourse] | None:
    """The pending course decision, its ship and the step that asked it, or None."""
    p = session.game.current()
    if not isinstance(p, Decision) or p.kind != COURSE:
        return None
    step = session.game.state.stack[-1]
    if not isinstance(step, ChooseCourse):
        return None
    uid = dict(p.context)["ship"]
    ship = next(s for s in session.game.state.ships if s.uid == uid)
    return p, ship, step


def _max_clicks(session: Session, ship: ShipState, step: ChooseCourse) -> list[int]:
    if ship.speed == 0:
        return []
    chart = yaw_chart(session.game.state, session.ctx, ship, step.joint, added_yaw(session.game.state, ship.uid))
    return list(chart[ship.speed])


def _end_base(session: Session, ship: ShipState, clicks: tuple[int, ...], side: Any) -> list[list[float]]:
    placed = ship.placed(session.ctx.shapes)
    if ship.speed == 0:
        return _poly(placed.base)
    end = final_pose(placed, ship.speed, clicks, side, session.ctx.measurements.tool)
    return _poly(PlacedShip(placed.shape, end).base)


def ghosts(session: Session) -> list[dict[str, Any]]:
    """One ghost per offered course, in option order: its index, clicks, side and the planned base."""
    found = _pending(session)
    if found is None:
        return []
    p, ship, _ = found
    return [{"option_index": i, "clicks": list(o.payload[1]), "side": o.payload[2],  # type: ignore[index]
             "base": _end_base(session, ship, o.payload[1], o.payload[2])}  # type: ignore[index]
            for i, o in enumerate(p.options)]


def course_limits(session: Session) -> dict[str, Any] | None:
    """The clicks each joint may take (added yaw included) and the tool's sides, for the pending course."""
    found = _pending(session)
    if found is None:
        return None
    _, ship, step = found
    return {"ship": ship.uid, "speed": ship.speed, "max_clicks": _max_clicks(session, ship, step),
            "sides": list(SIDES) if ship.speed else []}


def _result(legal: bool, reason: str | None, index: int | None = None, planned: Any = None,
            tool: list | None = None, actual: Any = None, differs: bool = False) -> dict[str, Any]:
    return {"legal": legal, "reason": reason, "option_index": index, "planned": planned, "tool": tool or [],
            "actual": actual, "differs": differs}


def _clicks(clicks: Any) -> tuple | None:
    """``clicks`` as a tuple, or None when it is not a sequence (a string is not)."""
    if isinstance(clicks, (str, bytes)):
        return None
    try:
        return tuple(clicks)
    except TypeError:
        return None


def preview(session: Session, clicks: Sequence[int], side: str | None) -> dict[str, Any]:
    """The course ``clicks``/``side`` for the pending course decision: legal or why not, the tool, the planned end
    and (when legal) the engine's actual end. Never raises."""
    found = _pending(session)
    got = _clicks(clicks)
    if found is None or got is None:
        return _result(False, NOT_OFFERED)
    p, ship, step = found
    if len(got) != ship.speed:
        return _result(False, WRONG_JOINTS)
    if not all(isinstance(c, int) and not isinstance(c, bool) for c in got):
        return _result(False, NOT_OFFERED)
    if ship.speed and side not in SIDES:
        return _result(False, NOT_OFFERED)
    payload = course_payload(got, side)
    index = next((i for i, o in enumerate(p.options) if o.payload == payload), None)
    beyond = any(abs(c) > m for c, m in zip(got, _max_clicks(session, ship, step)))
    planned, tool, overlaps = _geometry(session, ship, got, side)
    if index is not None:
        actual, pose = _actual(session, ship.uid, payload)
        differs = _planned_pose(session, ship, got, side) != pose  # the scene trace's comparison: poses
        return _result(True, None, index, planned, tool, actual, differs)
    if beyond:
        return _result(False, BEYOND_CHART, None, planned, tool)
    if overlaps:
        return _result(False, TOOL_OVERLAPS, None, planned, tool)
    return _result(False, NOT_OFFERED, None, planned, tool)


def _geometry(session: Session, ship: ShipState, clicks: tuple[int, ...], side: Any) -> tuple[Any, list, bool]:
    """Planned base, tool rectangles and whether the tool overlaps the end; (None, [], False) if not computable."""
    placed = ship.placed(session.ctx.shapes)
    if ship.speed == 0:
        return _poly(placed.base), [], False
    tool = session.ctx.measurements.tool
    try:
        planned = _end_base(session, ship, clicks, side)
        rects = [_poly(r) for r in tool_footprint(placed, ship.speed, clicks, side, tool)]
        overlaps = tool_overlaps_final(placed, ship.speed, clicks, side, tool, session.ctx.measurements.epsilon_mm)
    except (OverflowError, ValueError):  # clicks too large for floats; a speed the tool has no joint for
        return None, [], False
    return planned, rects, overlaps


def _planned_pose(session: Session, ship: ShipState, clicks: tuple[int, ...], side: Any) -> Any:
    if ship.speed == 0:
        return ship.pose
    return final_pose(ship.placed(session.ctx.shapes), ship.speed, clicks, side, session.ctx.measurements.tool)


def _actual(session: Session, uid: int, payload: Hashable) -> tuple[dict[str, Any], Any]:
    """Where the engine leaves the ship after ``payload`` (as a result entry and a pose), on a clone of the game."""
    g = session.game.clone()
    g.apply(payload)
    g.current()
    ship = next(s for s in g.state.ships if s.uid == uid)
    return {"base": _poly(ship.placed(g.ctx.shapes).base), "destroyed": ship.destroyed}, ship.pose
