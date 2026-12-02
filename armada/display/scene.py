"""The scene: one game position as plain JSON for the page to draw, as one view sees it.

A view is a player index or ``"all"``. Player views are built from ``observe(game, player)`` only, so they hold
nothing that player may not know (see ``armada.engine.observation``): the opponent's dials are None, face-down
damage cards are a count, the event log is the player's redacted one, and a pending decision hidden from its
opponent is sent to that opponent without its options. The ``"all"`` view reads the true state, with each ship's
face-down cards under an extra ``facedown`` key.

Coordinates are millimetres in the world frame (y up, headings in radians anticlockwise from +x); polygons are
lists of ``[x, y]``. Tuples become lists (the records' encoding), so the result goes straight to ``json.dumps``.
"""

from __future__ import annotations

from collections.abc import Hashable, Mapping
from typing import Any, Literal

from armada.display.session import CourseEntry, Session
from armada.engine.game import EngineContext, Game
from armada.engine.observation import ShipView, observe
from armada.engine.records import _encode
from armada.engine.state import ShipState
from armada.engine.steps import Chance, Decision
from armada.geometry.maneuver import Side, final_pose, tool_footprint
from armada.geometry.primitives import Polygon, Pose
from armada.geometry.shapes import Obstacle, PlacedShip
from armada.rules.flow.maneuver import COURSE

View = int | Literal["all"]
ALL: Literal["all"] = "all"


def scene(session: Session, view: View) -> dict[str, Any]:
    """The session's position at its cursor as ``view`` sees it, with the timeline around it.

    ``recorded_option`` is the index of the option recorded at the cursor inside the timeline (the page asks
    before an answer that differs from it discards the later steps); None at the end, at a chance, or when the
    viewer is not sent the options."""
    out: dict[str, Any] = {
        "view": view, "cursor": session.cursor, "length": session.length,
        "rounds": [[r, i] for r, i in sorted(session.rounds.items())], "seats": list(session.seats),
        "waiting_for_human": session.waiting_for_human(),
    }
    out.update(game_scene(session.game, view, _last_course(session)))
    out["recorded_option"] = _recorded_option(session, out["pending"])
    return out


def game_scene(game: Game, view: View, course: CourseEntry | None = None) -> dict[str, Any]:
    """``game``'s position as ``view`` sees it; ``course`` is the last course answered, drawn as the trace."""
    players = len(game.state.players)
    if view != ALL and (isinstance(view, bool) or not isinstance(view, int) or not 0 <= view < players):
        raise ValueError(f"view must be a player index below {players} or {ALL!r}, got {view!r}")
    ctx = game.ctx
    if view == ALL:
        pending = game.current()
        s = game.state
        facts = s
        ships = [(_true_view(x), list(x.facedown)) for x in s.ships]
        player_rows = [(p.index, p.score, p.pass_tokens) for p in s.players]
        events = list(s.events)
        obstacles = s.obstacles
    else:
        obs = observe(game, view)
        pending = obs.pending
        facts = obs
        ships = [(v, None) for v in obs.ships]
        player_rows = [(p.index, p.score, p.pass_tokens) for p in obs.players]
        events = list(obs.events)
        obstacles = obs.obstacles
    over = game.is_over()
    result = game.result() if over else None
    by_uid = {v.uid: v for v, _ in ships}
    return {
        "game_over": over,
        "result": None if result is None else {"scores": list(result.scores), "winner": result.winner,
                                               "margin": result.margin},
        "play_area": {"width": ctx.play_area.width_mm, "depth": ctx.play_area.depth_mm},
        "obstacles": [_obstacle(o) for o in obstacles],
        "round": facts.round, "phase": facts.phase, "first_player": facts.first_player,
        "turn_player": facts.turn_player,
        "players": [{"index": i, "score": score, "pass_tokens": tokens} for i, score, tokens in player_rows],
        "ships": [_ship(ctx, v, facedown) for v, facedown in ships],
        "pending": _pending(pending, view),
        "events": [{"kind": e.kind, "data": _encode(e.data)} for e in events],
        "trace": None if course is None else _trace(ctx, course, by_uid[course.ship]),
    }


# ---- parts ----

def _last_course(session: Session) -> CourseEntry | None:
    log = session.course_log
    before = [i for i in log if i < session.cursor]
    return log[max(before)] if before else None


def _recorded_option(session: Session, pending: dict[str, Any] | None) -> int | None:
    """The index of the option recorded at the cursor, when the viewer is sent the options; else None."""
    p = session.game.current()
    if session.cursor >= session.length or not isinstance(p, Decision) or not pending or pending["options"] is None:
        return None
    recorded = session.recorded_answer
    return next((i for i, o in enumerate(p.options) if o.payload == recorded), None)


def _true_view(s: ShipState) -> ShipView:
    """A ship of the true state in the observation's shape, its dials included."""
    return ShipView(
        uid=s.uid, owner=s.owner, card_id=s.card_id, pose=s.pose, speed=s.speed, shields=tuple(s.shields.items()),
        tokens=tuple(s.tokens), dial_count=len(s.dials), dials=tuple(s.dials), revealed_dial=s.revealed_dial,
        command_tokens=tuple(s.command_tokens), faceup=tuple(s.faceup), facedown_count=len(s.facedown),
        resolved_commands=tuple(s.resolved_commands), activated=s.activated, destroyed=s.destroyed,
    )


def _ship(ctx: EngineContext, v: ShipView, facedown: list[str] | None) -> dict[str, Any]:
    placed = PlacedShip(ctx.shapes[v.card_id], v.pose)
    out = {
        "uid": v.uid, "owner": v.owner, "card_id": v.card_id, "name": ctx.cards[v.card_id].name,
        "pose": list(v.pose), "speed": v.speed, "shields": _encode(v.shields), "tokens": _encode(v.tokens),
        "dials": None if v.dials is None else list(v.dials), "dial_count": v.dial_count,
        "revealed_dial": v.revealed_dial, "command_tokens": list(v.command_tokens), "faceup": list(v.faceup),
        "facedown_count": v.facedown_count, "destroyed": v.destroyed, "activated": v.activated,
        "base": _poly(placed.base), "zones": _by_zone(placed.zones, _poly), "arcs": _by_zone(placed.arc_regions, _poly),
        "targeting": _by_zone(placed.targeting, list),
    }
    if facedown is not None:
        out["facedown"] = facedown
    return out


def _obstacle(o: Obstacle) -> dict[str, Any]:
    return {"name": o.name, "kind": o.kind, "pieces": [_poly(p) for p in o.pieces],
            "circle": None if o.circle is None else [list(o.circle[0]), o.circle[1]]}


def _pending(p: Decision | Chance | None, view: View) -> dict[str, Any] | None:
    if p is None:
        return None
    if isinstance(p, Chance):
        return {"type": "chance", "kind": p.kind}
    concealed = p.hidden_from_opponent and view != ALL and view != p.player
    context: Mapping[str, Hashable] = dict(p.context)
    return {
        "type": "decision", "player": p.player, "kind": p.kind, "prompt": p.prompt,
        "context": [[k, _encode(v)] for k, v in p.context],
        "options": None if concealed else [{"index": i, "label": o.label} for i, o in enumerate(p.options)],
        "hidden": p.hidden_from_opponent, "is_course": p.kind == COURSE, "ship": context.get("ship"),
    }


def _trace(ctx: EngineContext, course: CourseEntry, now: ShipView) -> dict[str, Any]:
    """The course as set (start, tool, where the tool puts the ship) against where the ship is now."""
    shape = ctx.shapes[now.card_id]
    start = PlacedShip(shape, course.start)
    speed, tool = len(course.clicks), ctx.measurements.tool
    side: Side = course.side  # type: ignore[assignment]  # None only at speed 0, where the tool is unused
    planned: Pose = final_pose(start, speed, course.clicks, side, tool)
    return {
        "ship": course.ship, "start": _poly(start.base),
        "tool": [_poly(r) for r in tool_footprint(start, speed, course.clicks, side, tool)],
        "planned": _poly(PlacedShip(shape, planned).base), "actual": _poly(PlacedShip(shape, now.pose).base),
        "differs": planned != now.pose,
    }


def _poly(poly: Polygon) -> list[list[float]]:
    return [list(p) for p in poly]


def _by_zone(by_zone: Mapping[str, Any], encode: Any) -> list[list[Any]]:
    return [[zone, encode(value)] for zone, value in by_zone.items()]
