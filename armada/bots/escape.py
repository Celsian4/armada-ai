"""Grades whether a ship can still stay on the table next round: the off-board guard's one geometry question.

``escape_level`` tries courses straightest first. If one at the ship's current speed keeps the base on the table the
ship is ``FREE``; if only a navigate (a speed change, an added yaw click) opens one it ``NEEDS_NAVIGATE``; otherwise
it is ``TRAPPED``.
"""

from __future__ import annotations

import itertools
from enum import IntEnum
from typing import TYPE_CHECKING

from armada.geometry.maneuver import final_pose
from armada.geometry.overlap import inside_play_area
from armada.geometry.shapes import PlacedShip

if TYPE_CHECKING:
    from armada.engine.game import EngineContext
    from armada.engine.state import ShipState

SIDES = ("left", "right")


class Escape(IntEnum):
    FREE = 0
    NEEDS_NAVIGATE = 1
    TRAPPED = 2


# (id of a ruleset, command) -> (that ruleset, (dial speed by, dial yaw by, token speed by))
_NAVIGATE: dict[tuple[int, str], tuple[object, tuple[int, int, int]]] = {}


def _by(blocks, name: str) -> int:
    return sum(call.args.get("by", 0) for call in blocks if call.name == name)


def navigate_change(ctx: EngineContext, command: str) -> tuple[int, int, int]:
    """``(dial speed change, dial extra yaw, token speed change)`` of ``command``; zeros if the ruleset lacks it."""
    ruleset = ctx.ruleset
    held = _NAVIGATE.get((id(ruleset), command))
    if held is None or held[0] is not ruleset:  # the entry keeps its ruleset alive, so an id is never reused under it
        entry = ruleset.entries.get(f"command.{command}")
        change = (0, 0, 0) if entry is None else (
            _by(entry.dial, "change_speed"), _by(entry.dial, "add_yaw"), _by(entry.token, "change_speed"))
        held = _NAVIGATE[(id(ruleset), command)] = (ruleset, change)
    return held[1]


def navigate_ready(ship: ShipState, command: str) -> bool:
    # only the next dial (RevealDial pops dials[0]) counts; a token counts too although it only changes speed (accepted)
    return ship.revealed_dial == command or bool(ship.dials and ship.dials[0] == command) or command in ship.command_tokens


def _courses(chart: dict[int, tuple[int, ...]], speed: int, extra_yaw: int) -> list[tuple[int, ...]]:
    """Click settings at ``speed``, straightest first; ``extra_yaw`` widens one joint at a time (and none)."""
    if speed == 0:
        return [()]
    joints = chart[speed]
    widened = {joints}
    if extra_yaw:
        widened |= {joints[:i] + (j + extra_yaw,) + joints[i + 1:] for i, j in enumerate(joints)}
    clicks = {c for w in widened for c in itertools.product(*(range(-j, j + 1) for j in w))}
    return sorted(clicks, key=lambda c: (sum(abs(x) for x in c), c))


def _stays_on(ctx: EngineContext, placed: PlacedShip, chart: dict[int, tuple[int, ...]], speed: int,
              extra_yaw: int) -> bool:
    tool, eps = ctx.measurements.tool, ctx.measurements.epsilon_mm
    for clicks in _courses(chart, speed, extra_yaw):
        for side in SIDES:
            pose = final_pose(placed, speed, clicks, side, tool)
            if inside_play_area(PlacedShip(placed.shape, pose), ctx.play_area, eps):
                return True
    return False


# (id of an engine context, card, pose, speed, command) -> (that context, level): the search asks again and again about
# the ends of the same courses from the same positions, and grading a trapped ship tries every course
_LEVELS: dict[tuple, tuple[object, Escape]] = {}
MAX_CACHED_LEVELS = 100_000  # the cache is emptied when it grows past this; its size is no tunable and never changes results (as engine/state.py PLACEMENT_CACHE_SIZE)


def escape_level(ctx: EngineContext, ship: ShipState, command: str) -> Escape:
    """Whether ``ship`` can end its next maneuver on the table, and if not whether ``command`` (navigate) could save it."""
    key = (id(ctx), ship.card_id, ship.pose, ship.speed, command)
    held = _LEVELS.get(key)
    if held is None or held[0] is not ctx:  # the entry keeps its context alive, so an id is never reused under it
        if len(_LEVELS) >= MAX_CACHED_LEVELS:
            _LEVELS.clear()
        held = _LEVELS[key] = (ctx, _grade(ctx, ship, command))
    return held[1]


def _grade(ctx: EngineContext, ship: ShipState, command: str) -> Escape:
    placed = ship.placed(ctx.shapes)
    chart = ctx.cards[ship.card_id].speed_chart
    if _stays_on(ctx, placed, chart, ship.speed, 0):
        return Escape.FREE
    speed_by, yaw_by, _token_by = navigate_change(ctx, command)
    if not (speed_by or yaw_by):
        return Escape.TRAPPED
    top = max(chart)
    for speed in range(max(ctx.ruleset.rules.min_speed, ship.speed - speed_by), min(top, ship.speed + speed_by) + 1):
        if _stays_on(ctx, placed, chart, speed, yaw_by):
            return Escape.NEEDS_NAVIGATE
    return Escape.TRAPPED
