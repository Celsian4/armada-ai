"""The table safety check: can a ship still stay on the table to the end of the game (design 5.1, 5.2)?

``grade_ship`` answers for one ship: from its pose, at its speed, with its command dials and tokens, is there a legal
maneuver for every round left that ends with the whole base on the table? ``safe_options`` grades each option of a
decision that affects where a ship can go, and keeps the best graded ones. ``options_without_token`` is a stricter check
for the planner: it counts on no navigate token in the rounds after the move at hand.

The search is depth first over rounds. A round's move is one of the courses the ship's yaw chart allows, taken from a
table of end poses relative to the ship (built once per shape, speed and chart), and "on the table" is the engine's own
``inside_play_area``. Navigate changes speed and adds yaw as the ruleset's ``command.navigate`` says.

Ships of one fleet can also take each other's way out. Two rules keep the owner from doing that to itself:

- ``activate_ship``: each ship offered is graded as if it activated now, stopped by the ships in its way as the engine
  would stop it. Only the best graded ships are kept, so every ship graded lower waits while a better graded fleet mate
  can go first: one whose way out is blocked, and also one that only ``NEEDS_NAVIGATE``, even if nothing blocks it.
- ``course``: a course that ends on every way out of a fleet mate still to move this round counts as ``DOOMED``, unless
  every course that keeps the ship itself on the table does so: the moving ship comes first. Only mates with at most
  ``fragile_courses`` courses left are looked at. This is on the careful side: a ship that is stopped short on its way
  out may still stay on the table.

A grade is about what the owner can do, so it holds only while the owner's own choices keep to a way out. The choices
filtered are the ship to activate and those of ``GRADED``: setting a dial, keeping the revealed navigate dial or taking
its token, discarding a command token over the cap, Crew Panic's damage or dial, resolving navigate (which halves, the
speed, the joint for the yaw) and the course. No other choice of the owner is filtered. Some of those can matter here:
keeping another command's dial as a token can use up the room for a navigate token (the ship may still keep one by
discarding another, but the model does not count on it); the attacks change which ships are in the way; a pass gives
the opponent the next move; and the hull zone chosen for Crew Panic's damage can destroy the ship. A ship's navigate and
speed are weighed for itself only, not for the fleet mates its course may then box in.

A raid token on navigate blocks the command for every round left, dial and token alike.

Left out so that the model sees fewer ways out than there are: keeping a navigate dial as a token when another token
would have to go, yaw already added this round (``grade_ship`` only; ``safe_options`` counts it), and clearing a raid
token to navigate in a later round. Left out although it can take away a way out the model counts on:

- other ships and obstacles in rounds to come (design 8);
- in the ship's own activation, changes before it moves: the coming move is the engine's own (``move_end``), ships in
  the way included, but as they stand at the decision, and an attack in between could still destroy one;
- what opponents, and damage cards not yet dealt, may do to the ship's speed, dials, tokens or yaw, or to the ship.
  Damage chosen for Crew Panic counts only when it is certain to destroy the ship;
- in rounds to come, the damage that face-up damage cards attach to a way out (Thruster Fissure when the speed changes,
  Crew Panic when a dial is kept, and cards like them), an accepted limit (design 8): a ship one damage card from
  destruction can be graded SAFE on a path it would not survive. Such a ship is lost on every branch, so the grade
  changes no outcome.
"""

from __future__ import annotations

import enum
import math
from collections.abc import Hashable, Iterable, Iterator, Sequence
from dataclasses import dataclass, replace
from functools import lru_cache
from typing import TYPE_CHECKING, NamedTuple

from armada.geometry.maneuver import final_pose, legal_clicks, tool_overlaps_final
from armada.geometry.overlap import components_overlap, inside_play_area
from armada.geometry.primitives import Pose, point_segment_distance
from armada.geometry.shapes import PlacedShip
from armada.rules.blocks import (
    BLOCK_CHOICE,
    CHANGE_SPEED,
    CREW_PANIC_DISCARD,
    RunBlocks,
    no_reveal,
    resolve_seq,
    value,
)
from armada.rules.flow.activation import (
    BOTH,
    DIAL,
    DIAL_OR_TOKEN,
    DISCARD_COMMAND_TOKEN,
    TOKEN,
    USE_COMMAND,
    DialOrToken,
    EndActivation,
    RevealDial,
    _token_cap,
)
from armada.rules.flow.command_phase import SET_DIAL
from armada.rules.flow.maneuver import (
    ADD_YAW,
    COURSE,
    NO_YAW,
    SIDES,
    ChooseCourse,
    DetermineCourse,
    Maneuver,
    Move,
    added_yaw,
    move_end,
    yaw_chart,
)
from armada.rules.flow.ship_phase import ACTIVATE_SHIP
from armada.rules.registry import SHIP_OPTION

if TYPE_CHECKING:
    from armada.bots.profiles import HabitConfig
    from armada.data.config import ManeuverTool
    from armada.engine.game import Game
    from armada.engine.state import ShipState
    from armada.engine.steps import Decision, Option
    from armada.geometry.shapes import ShipShape

NAVIGATE = "navigate"  # the command that changes speed and adds yaw
NAVIGATE_ENTRY = f"command.{NAVIGATE}"
CREW_PANIC = "crew_panic"  # the prompt of the card's own choice, unique to it among the block choices
CREW_PANIC_ENTRY = f"damage_card.{CREW_PANIC}"
BEFORE_MOVE = (Maneuver, DetermineCourse, ChooseCourse, Move)  # on the stack while the ship has still to move


class Grade(enum.IntEnum):
    """How sure a ship is to be able to stay on the table; higher is better."""

    DOOMED = 0  # no way to stay on
    UNKNOWN = 1  # the node budget ran out first
    NEEDS_NAVIGATE = 2  # only if a dial not yet set is navigate
    SAFE = 3  # with the dials and tokens it has


class Course(NamedTuple):
    offset: Pose  # the end pose in the frame of the ship before the move
    clicks: tuple[int, ...]
    side: str


class Turn(NamedTuple):
    """One way to set up a round's move: the speed, the yaw added and the joints that may take it (None: no joint), and
    whether a navigate token is still held after it."""

    speed: int
    yaw: int
    joints: tuple[int | None, ...]
    token: bool


Path = tuple[Course, ...]  # the course of each round to come; it ends early if the ship stops (speed 0)


@lru_cache(maxsize=None)  # one entry per ship shape, speed and yaw limits met: a small, fixed set
def _courses(shape: ShipShape, chart: tuple[int, ...], tool: ManeuverTool, eps: float) -> tuple[Course, ...]:
    """The courses a ship of ``shape`` has at speed ``len(chart)`` with these yaw limits, less those that would end on
    the tool, or all of them if every one does (as ``course_options`` offers them)."""
    origin = PlacedShip(shape, Pose(0.0, 0.0, 0.0))
    speed = len(chart)
    every = tuple(Course(final_pose(origin, speed, clicks, side, tool), clicks, side)
                  for clicks in legal_clicks({speed: chart}, speed) for side in SIDES)
    return tuple(c for c in every if not tool_overlaps_final(origin, speed, c.clicks, c.side, tool, eps)) or every


@lru_cache(maxsize=None)  # one entry per ship shape met
def _extent(shape: ShipShape) -> tuple[float, float]:
    """How far (mm) the base reaches from the ship's middle: at least, over all directions, and at most."""
    base, middle = shape.base, (0.0, 0.0)
    sides = zip(base, (*base[1:], base[0]), strict=True)
    return min(point_segment_distance(middle, a, b) for a, b in sides), max(math.dist(middle, c) for c in base)


def _on_stack(game: Game, uid: int, *steps: type) -> bool:
    return any(isinstance(s, steps) and s.ship == uid for s in game.state.stack)


def has_moved(game: Game, ship: ShipState) -> bool:
    """Whether the ship's maneuver of the current round is behind it: it has activated, or it is activating and none
    of the steps up to its move is left on the stack. Before its activation (and in the command phase) it is not."""
    return ship.activated or (_on_stack(game, ship.uid, EndActivation) and not _on_stack(game, ship.uid, *BEFORE_MOVE))


def _dial_revealed(game: Game, ship: ShipState) -> bool:
    """The ship is activating and reveals no more dials: it is past that step, or its dial was discarded."""
    return _on_stack(game, ship.uid, EndActivation) and (
        bool(game.state.bindings.get(no_reveal(ship.uid))) or not _on_stack(game, ship.uid, RevealDial))


class _OutOfBudget(Exception):
    pass


@dataclass(frozen=True)
class _Start:
    """What a check starts from. ``rounds`` moves are left, revealing ``dials`` in order. With ``turns``, one more
    move comes first, set up in one of those ways, by ``mover`` in its own activation. ``tokens`` are the command
    tokens held besides navigate, which leave room to keep a navigate dial as a token or not."""

    pose: Pose
    speed: int
    token: bool
    tokens: int
    dials: tuple[str, ...]
    rounds: int
    turns: tuple[Turn, ...] = ()
    mover: ShipState | None = None


class _Planner:
    """Finds ways to stay on the table for one ship, looking at no more than ``budget`` positions in all its checks;
    positions found hopeless are remembered across them."""

    def __init__(self, game: Game, ship: ShipState, budget: int, *, without: int | None = None) -> None:
        """``without`` names a ship to leave out: one that will not be where it stands when ``ship`` moves."""
        g = game.state
        self.g = g if without is None else replace(g, ships=[s for s in g.ships if s.uid != without])
        self.ctx, self.ship, self.budget = game.ctx, ship, budget
        self.nodes = 0  # positions looked at so far
        self.shape = self.ctx.shapes[ship.card_id]
        self.eps = self.ctx.measurements.epsilon_mm
        self.inner, self.outer = _extent(self.shape)
        self.top = max(self.ctx.cards[ship.card_id].speed_chart)
        entry = self.ctx.ruleset.entries.get(NAVIGATE_ENTRY)
        # (speed change, added yaw) of each half of navigate
        self.halves = {h: self._effect(getattr(entry, h) if entry else ()) for h in (DIAL, TOKEN)}
        self.blocked = NAVIGATE in ship.raid_tokens  # navigate cannot be resolved
        self.tokens = _others(ship.command_tokens)
        self.cap = _token_cap(self.g, self.ctx, ship)
        self.dead: set[tuple] = set()
        self._graded: dict[tuple, Grade] = {}
        self._turns_of: dict[tuple, tuple[Turn, ...]] = {}
        self._courses_of: dict[tuple, tuple[Course, ...]] = {}

    # ---- navigate ----

    def may_bank(self, tokens: int) -> bool:
        """Whether there is room for a navigate token beside ``tokens`` others."""
        return tokens < self.cap

    @staticmethod
    def _effect(blocks: Iterable) -> tuple[int, int]:
        blocks = tuple(blocks)
        return (sum(b.args.get("by") for b in blocks if b.name == CHANGE_SPEED),
                sum(b.args.get("by") for b in blocks if b.name == ADD_YAW))

    def turns(self, speed: int, by: int, yaw: int, token: bool) -> list[Turn]:
        """A turn for each speed within ``by`` of ``speed``, slowest first, the yaw going to any joint or none."""
        low = max(self.ctx.ruleset.rules.min_speed, speed - by)
        return [Turn(v, yaw, (None, *range(v)) if yaw else (None,), token)
                for v in range(low, min(self.top, speed + by) + 1)]

    def spend(self, speed: int, token: bool, halves: tuple[str, ...], extra_yaw: int = 0) -> list[Turn]:
        """The turns that spending these halves of navigate (none: ()) leaves, holding a navigate token or not."""
        by = sum(self.halves[h][0] for h in halves)
        yaw = extra_yaw + sum(self.halves[h][1] for h in halves)
        return self.turns(speed, by, yaw, token and TOKEN not in halves)

    def ways(self, speed: int, token: bool, dial: bool) -> tuple[Turn, ...]:
        """Every turn open to a ship that may resolve navigate now with its revealed dial and/or its held token,
        slowest first, less each one another turn covers. None resolves navigate while a raid token blocks it."""
        if self.blocked:
            return tuple(self.spend(speed, token, ()))
        halves = [()] + [(TOKEN,)] * token + [(DIAL,)] * dial + [(DIAL, TOKEN)] * (token and dial)
        return self._best(t for h in halves for t in self.spend(speed, token, h))

    @staticmethod
    def _best(turns: Iterable[Turn]) -> tuple[Turn, ...]:
        """Drop a turn when another at its speed adds at least its yaw and keeps at least its token."""
        found = sorted(set(turns), key=lambda t: (t.speed, -t.yaw, -t.token))
        kept: list[Turn] = []
        for t in found:
            if not any(k.speed == t.speed and k.yaw >= t.yaw and k.token >= t.token for k in kept):
                kept.append(t)
        return tuple(kept)

    def round_turns(self, speed: int, token: bool, dial: bool, room: bool) -> tuple[Turn, ...]:
        """The turns of a round whose dial (navigate if ``dial``) may also be kept as a token if there is ``room``."""
        key = (speed, token, dial, room)
        found = self._turns_of.get(key)
        if found is None:
            found = self.ways(speed, token, dial)
            if dial and not token and room:
                found = self._best(found + self.ways(speed, True, False))
            self._turns_of[key] = found
        return found

    # ---- moves ----

    def on_table(self, pose: Pose) -> bool:
        """``inside_play_area``, which is only asked when the distance from the ship's middle to the nearest edge does
        not settle it: a base reaches at least ``inner`` every way and at most ``outer``."""
        area = self.ctx.play_area
        margin = min(pose.x, pose.y, area.width_mm - pose.x, area.depth_mm - pose.y)
        if margin >= self.outer:
            return True
        if margin < self.inner - 2 * self.eps:  # past the tolerance of the engine, rounding included
            return False
        return inside_play_area(PlacedShip(self.shape, pose), self.ctx.play_area, self.eps)

    def courses(self, turn: Turn) -> tuple[Course, ...]:
        key = turn[:3]
        found = self._courses_of.get(key)
        if found is None:
            at_speed = replace(self.ship, speed=turn.speed)  # yaw limits depend on the ship's speed
            by_move: dict[tuple, Course] = {}
            for joint in turn.joints:
                chart = yaw_chart(self.g, self.ctx, at_speed, joint, turn.yaw)[turn.speed]
                for c in _courses(self.shape, chart, self.ctx.measurements.tool, self.eps):
                    by_move.setdefault(c[1:], c)
            found = self._courses_of[key] = tuple(by_move.values())
        return found

    def ends(self, pose: Pose, turn: Turn) -> list[tuple[float, Pose, Course]]:
        """Each course with its end pose, the ones ending farthest from every edge first."""
        area = self.ctx.play_area
        width, depth = area.width_mm, area.depth_mm
        x0, y0, h0 = pose
        cos, sin = math.cos(h0), math.sin(h0)
        out = []
        for course in self.courses(turn):
            dx, dy, dh = course.offset
            x, y = x0 + cos * dx - sin * dy, y0 + sin * dx + cos * dy
            out.append((min(x, y, width - x, depth - y), Pose(x, y, h0 + dh), course))
        out.sort(key=lambda e: e[0], reverse=True)
        return out

    def moves(self, pose: Pose, turn: Turn) -> Iterator[tuple[Pose, Course]]:
        """The moves of a round to come that end on the table."""
        for _, end, course in self.ends(pose, turn):
            if self.on_table(end):
                yield end, course

    def moves_now(self, mover: ShipState, turn: Turn) -> Iterator[tuple[Pose, Course]]:
        """The moves of a ship in its own activation that end on the table, shortened by ships in the way. Courses
        whose full move leaves the table come last: they count only if a ship stops them on it."""
        off = []
        for _, end, course in self.ends(mover.pose, turn):
            if self.on_table(end):
                real = move_end(self.g, self.ctx, mover, course.clicks, course.side)[0]
                if self.on_table(real):
                    yield real, course
            else:
                off.append(course)
        for course in off:
            real = move_end(self.g, self.ctx, mover, course.clicks, course.side)[0]
            if self.on_table(real):
                yield real, course

    # ---- the search ----

    def _step(self, pose: Pose, turns: Iterable[Turn], later: tuple[bool, ...], room: bool,
              mover: ShipState | None) -> Path | None:
        """A path through one round set up by any of ``turns``, then the ``later`` rounds."""
        if self.nodes >= self.budget:
            raise _OutOfBudget
        self.nodes += 1
        for turn in turns:
            if turn.speed == 0:
                return ()
            moves = self.moves(pose, turn) if mover is None else self.moves_now(mover, turn)
            for end, course in moves:
                rest = self._stay(end, turn.speed, turn.token, later, room)
                if rest is not None:
                    return (course, *rest)
        return None

    def _stay(self, pose: Pose, speed: int, token: bool, rounds: tuple[bool, ...], room: bool) -> Path | None:
        """A path through ``rounds`` (whether each one's dial is navigate) from a pose on the table, or None."""
        if not rounds or speed == 0:
            return ()
        # Rounded to the measurements' tolerance, so the same place reached two ways is one position.
        key = (*(round(v / self.eps) for v in pose), speed, token, rounds, room)
        if key in self.dead:
            return None
        path = self._step(pose, self.round_turns(speed, token, rounds[0], room), rounds[1:], room, None)
        if path is None:
            self.dead.add(key)
        return path

    def path(self, start: _Start, unset_navigate: bool) -> Path | None:
        """Courses that keep the ship on the table to the end, or None if there are none; each dial not yet set counts
        as navigate or as another command. Raises ``_OutOfBudget``."""
        if not self.on_table(start.pose):
            return None
        rounds, room = self._rounds(start, unset_navigate), self.may_bank(start.tokens)
        if start.turns:
            return self._step(start.pose, start.turns, rounds, room, start.mover)
        return self._stay(start.pose, start.speed, start.token, rounds, room)

    def ways_out(self, start: _Start, limit: int) -> tuple[Pose, ...] | None:
        """Where the ship's coming move can end with a way left to stay on the table (dials not yet set may be
        navigate), one pose for each course; None if there are more than ``limit`` such courses, if the ship may stop
        instead (then no ship can take its place), or if the budget runs out."""
        if any(turn.speed == 0 for turn in start.turns):
            return None
        rounds, room = self._rounds(start, True), self.may_bank(start.tokens)
        found: dict[tuple, Pose] = {}
        try:
            for turn in start.turns:
                for end, course in self.moves_now(self.ship, turn):
                    if course[1:] in found or self._stay(end, turn.speed, turn.token, rounds, room) is None:
                        continue
                    found[course[1:]] = end
                    if len(found) > limit:
                        return None
        except _OutOfBudget:
            return None
        return tuple(found.values())

    @staticmethod
    def _rounds(start: _Start, unset_navigate: bool) -> tuple[bool, ...]:
        known = tuple(d == NAVIGATE for d in start.dials[:start.rounds])
        return known + (unset_navigate,) * (start.rounds - len(known))

    def grade(self, start: _Start | None) -> Grade:
        """The grade of ``start`` (None: the ship is lost at once); options that leave the ship the same ways (two
        commands that are not navigate) are checked once."""
        if start is None:
            return Grade.DOOMED
        key = (start.pose, start.speed, start.token, self.may_bank(start.tokens), start.turns,
               self._rounds(start, False), self._rounds(start, True))
        if key not in self._graded:
            self._graded[key] = self._grade(start)
        return self._graded[key]

    def _grade(self, start: _Start) -> Grade:
        """Two passes on what is left of the node budget: unset dials as another command, then as navigate."""
        ran_out = False
        try:
            if self.path(start, False) is not None:
                return Grade.SAFE
        except _OutOfBudget:
            ran_out = True
        if len(start.dials) >= start.rounds:  # no unset dial: the second pass would be the first again
            return Grade.UNKNOWN if ran_out else Grade.DOOMED
        try:
            return Grade.DOOMED if self.path(start, True) is None else Grade.NEEDS_NAVIGATE
        except _OutOfBudget:
            return Grade.UNKNOWN


class _TokenlessPlanner(_Planner):
    """Counts on no navigate token after the move at hand: neither one held now nor a dial kept as one later."""

    def _stay(self, pose: Pose, speed: int, token: bool, rounds: tuple[bool, ...], room: bool) -> Path | None:
        return super()._stay(pose, speed, False, rounds, False)


def _others(tokens: Iterable[str]) -> int:
    """How many of these command tokens are not navigate."""
    return sum(t != NAVIGATE for t in tokens)


def _ship(game: Game, uid: Hashable) -> ShipState | None:
    return next((s for s in game.state.ships if s.uid == uid), None)


def _rounds_after(game: Game) -> int:
    return game.ctx.ruleset.rules.rounds - game.state.round


def _start(game: Game, planner: _Planner, *, pose: Pose | None, speed: int | None, moved_this_round: bool,
           dials: tuple[str, ...] | None, navigate_token: bool | None) -> _Start:
    """The start of a ``grade_ship`` check."""
    ship = planner.ship
    pose = ship.pose if pose is None else pose
    speed = ship.speed if speed is None else speed
    token = NAVIGATE in ship.command_tokens if navigate_token is None else navigate_token
    queue = tuple(ship.dials) if dials is None else dials
    if moved_this_round or dials is not None or not _dial_revealed(game, ship):
        return _Start(pose, speed, token, planner.tokens, queue, _rounds_after(game) + (not moved_this_round))
    dial = ship.revealed_dial == NAVIGATE
    if NAVIGATE in ship.resolved_commands:
        turns = tuple(planner.spend(speed, token, ()))
    elif _on_stack(game, ship.uid, DialOrToken):  # the dial may still be kept as a token
        turns = planner.round_turns(speed, token, dial, planner.may_bank(planner.tokens))
    else:
        turns = planner.ways(speed, token, dial)
    return _Start(pose, speed, token, planner.tokens, queue, _rounds_after(game), turns, replace(ship, pose=pose))


def grade_ship(game: Game, uid: int, *, pose: Pose | None = None, speed: int | None = None, moved_this_round: bool,
               dials: tuple[str, ...] | None = None, navigate_token: bool | None = None, budget: int) -> Grade:
    """Can ship ``uid`` stay on the table from ``pose`` at ``speed`` (default: its own) to the end of the game?

    ``moved_this_round`` says whether this round's move is already made (``has_moved`` tells it for the ship as it
    stands). ``dials`` are the dials left to reveal, in order, the first for the next move to come. By default they are
    the ship's own; a ship that has already revealed this round's dial, or had to discard it, then moves with what it
    has in hand. ``budget`` bounds the positions looked at in all. A destroyed ship, or one off the table, is
    ``DOOMED``.
    """
    ship = _ship(game, uid)
    if ship is None:
        raise ValueError(f"no ship {uid}")
    if game.ctx.play_area is None:
        raise ValueError("the engine context has no play area to check the ship against")
    if ship.destroyed:
        return Grade.DOOMED
    planner = _Planner(game, ship, budget)
    return planner.grade(_start(game, planner, pose=pose, speed=speed, moved_this_round=moved_this_round, dials=dials,
                                navigate_token=navigate_token))


# ---- the option filter: the start of the check for each option ----

def _activated_now(game: Game, p: _Planner) -> _Start:
    """The ship has still to reveal this round's dial, the first in its queue, and then moves."""
    ship = p.ship
    turns = p.round_turns(ship.speed, NAVIGATE in ship.command_tokens, ship.dials[:1] == [NAVIGATE],
                          p.may_bank(p.tokens))
    return _before_move(game, p, turns, dials=ship.dials[1:])


def _after_course(game: Game, p: _Planner, payload: Hashable) -> _Start:
    _, clicks, side = payload  # type: ignore[misc]
    pose, _ = move_end(game.state, game.ctx, p.ship, clicks, side)
    return _Start(pose, p.ship.speed, NAVIGATE in p.ship.command_tokens, p.tokens, tuple(p.ship.dials),
                  _rounds_after(game))


def _before_move(game: Game, p: _Planner, turns: Iterable[Turn], tokens: int | None = None,
                 dials: Iterable[str] | None = None) -> _Start:
    """The coming move set up in one of ``turns``; then ``tokens`` besides navigate and ``dials`` (default: the ship's
    own) are what it has for later rounds."""
    ship = p.ship
    return _Start(ship.pose, ship.speed, False, p.tokens if tokens is None else tokens,
                  tuple(ship.dials if dials is None else dials), _rounds_after(game), tuple(turns), ship)


def _after_add_yaw(game: Game, p: _Planner, payload: Hashable) -> _Start:
    joint = None if payload == NO_YAW else payload[1]  # type: ignore[index]
    yaw = added_yaw(game.state, p.ship.uid)
    return _before_move(game, p, [Turn(p.ship.speed, yaw, (joint,), NAVIGATE in p.ship.command_tokens)])


def _after_change_speed(game: Game, p: _Planner, payload: Hashable) -> _Start:
    """The speed chosen, then what is still to run of the navigate being resolved: the asking step's later blocks and
    the other half's."""
    asking = game.state.stack[-1]
    blocks = [b for s in game.state.stack
              if isinstance(s, RunBlocks) and s.entry_id == NAVIGATE_ENTRY and dict(s.bindings)["ship"] == p.ship.uid
              for b in resolve_seq(game.ctx.ruleset.entries[s.entry_id], s.seq)[s.pc + (s is asking):]]
    by, yaw = p._effect(blocks)
    token = NAVIGATE in p.ship.command_tokens
    return _before_move(game, p, p.turns(payload, by, yaw + added_yaw(game.state, p.ship.uid), token))  # type: ignore


def _after_use_command(game: Game, p: _Planner, payload: Hashable) -> _Start:
    halves = {DIAL: (DIAL,), TOKEN: (TOKEN,), BOTH: (DIAL, TOKEN)}.get(payload, ())  # type: ignore[call-overload]
    token = NAVIGATE in p.ship.command_tokens
    return _before_move(game, p, p.spend(p.ship.speed, token, halves, added_yaw(game.state, p.ship.uid)))


def _after_dial_or_token(game: Game, p: _Planner, payload: Hashable) -> _Start:
    """Keep the dial for this move, or hold a token instead (not counted on if the ship has no room for it)."""
    if payload == TOKEN:
        return _before_move(game, p, p.ways(p.ship.speed, p.may_bank(p.tokens), False))
    return _before_move(game, p, p.ways(p.ship.speed, NAVIGATE in p.ship.command_tokens, True))


def _after_discard_token(game: Game, p: _Planner, payload: Hashable) -> _Start:
    """The tokens left; the dial just became one of them, so this round has no dial."""
    left = list(p.ship.command_tokens)
    left.remove(payload)  # type: ignore[arg-type]
    return _before_move(game, p, p.ways(p.ship.speed, NAVIGATE in left, False), tokens=_others(left))


def _crew_panic_destroys(p: _Planner) -> bool:
    """Whether Crew Panic's damage destroys the ship whichever hull zone suffers it."""
    env = {"ship": p.ship.uid, "owner": p.ship.owner}
    steps = p.ctx.ruleset.entries[CREW_PANIC_ENTRY].steps
    amount = sum(value(b.args.get("amount"), p.g, p.ctx, env) for step in steps if step.name == "if"
                 for b in step.args.get("then") if b.name == "suffer_damage")
    cards = amount - max(p.ship.shields.values())  # dealt when the best shielded zone suffers it
    return cards > 0 and len(p.ship.faceup) + len(p.ship.facedown) + cards >= p.ctx.cards[p.ship.card_id].hull


def _after_crew_panic(game: Game, p: _Planner, payload: Hashable) -> _Start | None:
    """Asked before the reveal: this round's dial, the first in the queue, is discarded or still to be revealed."""
    if payload != CREW_PANIC_DISCARD:
        return None if _crew_panic_destroys(p) else _activated_now(game, p)
    turns = p.ways(p.ship.speed, NAVIGATE in p.ship.command_tokens, False)
    return _before_move(game, p, turns, dials=p.ship.dials[1:])


def _after_set_dial(game: Game, p: _Planner, payload: Hashable) -> _Start:
    ship = p.ship  # a new dial goes to the back of the queue: it is revealed after those already set
    return _Start(ship.pose, ship.speed, NAVIGATE in ship.command_tokens, p.tokens, (*ship.dials, str(payload)),
                  _rounds_after(game) + (not has_moved(game, ship)))


GRADED = {
    COURSE: _after_course,
    ADD_YAW: _after_add_yaw,
    CHANGE_SPEED: _after_change_speed,
    USE_COMMAND: _after_use_command,
    DIAL_OR_TOKEN: _after_dial_or_token,
    DISCARD_COMMAND_TOKEN: _after_discard_token,
    BLOCK_CHOICE: _after_crew_panic,
    SET_DIAL: _after_set_dial,
}
# Of these kinds only the decisions with this prompt are graded: it names the command, or what is chosen.
PROMPTS = {USE_COMMAND: NAVIGATE, DIAL_OR_TOKEN: NAVIGATE, BLOCK_CHOICE: CREW_PANIC}


def _graded_ship(game: Game, decision: Decision) -> ShipState | None:
    """The ship whose way this decision affects, if the deciding player's own; None: the decision is not filtered."""
    if decision.kind not in GRADED or decision.prompt != PROMPTS.get(decision.kind, decision.prompt):
        return None
    ship = _ship(game, dict(decision.context).get("ship"))
    return None if ship is None or ship.destroyed or ship.owner != decision.player else ship


def _offered_ship(game: Game, decision: Decision, payload: Hashable) -> ShipState | None:
    """The deciding player's own ship that this answer to ``activate_ship`` activates; None for a pass."""
    if not isinstance(payload, tuple) or payload[0] != SHIP_OPTION:
        return None
    ship = _ship(game, payload[1])
    return None if ship is None or ship.destroyed or ship.owner != decision.player else ship


def _activation_grades(game: Game, decision: Decision, cfg: HabitConfig) -> list[Grade | None]:
    """The grade of each ship offered as if it activated now, other ships where they stand; None for other options."""
    left = cfg.table_safety_node_budget
    each: list[Grade | None] = []
    for option in decision.options:
        ship = _offered_ship(game, decision, option.payload)
        if ship is None:
            each.append(None)
            continue
        planner = _Planner(game, ship, left)
        each.append(planner.grade(_activated_now(game, planner)))
        left -= planner.nodes
    return each


def _boxed_in(game: Game, planner: _Planner, ends: list[Pose], cfg: HabitConfig) -> list[bool]:
    """For each of these end poses of ``planner``'s ship, whether it covers every way out of a fleet mate that has
    still to move this round and has few (``fragile_courses``) left. The ways out are found once, with the mover gone
    from where it stands; a mate that has none already is not counted."""
    mover, left = planner.ship, planner.budget - planner.nodes
    blocked = [False] * len(ends)
    for mate in game.state.ships:
        if mate.owner != mover.owner or mate.uid == mover.uid or mate.destroyed or has_moved(game, mate):
            continue
        p = _Planner(game, mate, left, without=mover.uid)
        ways = p.ways_out(_activated_now(game, p), cfg.table_safety_fragile_courses)
        left -= p.nodes
        if ways:
            spots = [PlacedShip(p.shape, pose) for pose in ways]
            for i, end in enumerate(ends):
                placed = PlacedShip(planner.shape, end)
                blocked[i] = blocked[i] or all(components_overlap(placed, spot, p.eps) for spot in spots)
    return blocked


def _sparing_mates(game: Game, planner: _Planner, ends: list[Pose], each: list[Grade],
                   cfg: HabitConfig) -> list[Grade]:
    """The grades of a ship's courses, with each course that boxes in a fleet mate as ``DOOMED``. The ship itself comes
    first: if every course that keeps it on the table boxes one in, the grades stay as they are."""
    alive = [i for i, grade in enumerate(each) if grade >= Grade.NEEDS_NAVIGATE]
    if len(alive) < 2 or not cfg.table_safety_fragile_courses:
        return each  # nothing to choose between, or switched off
    blocked = {i for i, b in zip(alive, _boxed_in(game, planner, [ends[i] for i in alive], cfg)) if b}
    if len(blocked) == len(alive):
        return each
    return [Grade.DOOMED if i in blocked else grade for i, grade in enumerate(each)]


def _grades(game: Game, decision: Decision, cfg: HabitConfig) -> Sequence[Grade | None]:
    """The grade of each option; None for one that is not graded and always stays."""
    if decision.kind == ACTIVATE_SHIP:
        return _activation_grades(game, decision, cfg)
    ship = _graded_ship(game, decision)
    if ship is None:
        return [None] * len(decision.options)
    planner = _Planner(game, ship, cfg.table_safety_node_budget)
    starts = [GRADED[decision.kind](game, planner, o.payload) for o in decision.options]
    each = [planner.grade(start) for start in starts]
    if decision.kind == COURSE:
        return _sparing_mates(game, planner, [start.pose for start in starts if start is not None], each, cfg)
    return each


def safe_options(game: Game, decision: Decision, cfg: HabitConfig) -> tuple[tuple[Option, ...], bool]:
    """The options to choose from: those with the best grade present (all of them if they grade equal) and those that
    are not graded, and whether this was a forced loss (every option ``DOOMED``). Decisions the check does not cover
    come back unchanged."""
    if not cfg.table_safety_enabled or game.ctx.play_area is None:
        return decision.options, False
    each = _grades(game, decision, cfg)
    graded = [g for g in each if g is not None]
    if not graded:
        return decision.options, False
    best = max(graded)
    kept = tuple(o for o, g in zip(decision.options, each) if g is None or g == best)
    return kept, best == Grade.DOOMED and len(graded) == len(each)


def options_without_token(game: Game, decision: Decision, cfg: HabitConfig) -> tuple[Option, ...]:
    """Of the options of a decision about a ship's own way, the best graded of those that keep it on the table without
    a navigate token in the rounds after this move (a damage card can take every token); all of them if none does.

    A stricter check than ``safe_options``, for a decision already filtered by it: fleet mates are not looked at again.
    The move at hand may still spend a token."""
    ship = _graded_ship(game, decision)
    if ship is None or not cfg.table_safety_enabled or game.ctx.play_area is None:
        return decision.options
    planner = _TokenlessPlanner(game, ship, cfg.table_safety_node_budget)
    each = [planner.grade(GRADED[decision.kind](game, planner, o.payload)) for o in decision.options]
    best = max(each)
    if best < Grade.NEEDS_NAVIGATE:
        return decision.options
    return tuple(o for o, grade in zip(decision.options, each) if grade == best)
