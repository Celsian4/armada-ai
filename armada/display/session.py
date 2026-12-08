"""One game on the display: a timeline of answers with a cursor, rewind, branching and saves.

The *timeline* is the list of answers (decision payloads and chance outcomes) the game has had, the same list a
``GameRecord`` holds. The cursor is how many of them are applied to the game shown. The game always runs with
``auto_single=False``, so every answer, forced ones included, is one step.

Dice on rewind: while play follows the timeline, stepping forward re-applies the recorded chance outcomes and
restores the random state stored for each step, so the dice match the original exactly. The first answer that
leaves the timeline (a different answer, or any new answer after a loaded record, whose random states are not
known) reseeds the game's rng from the seed, a branch counter and the index where the path diverged
(``random.Random(f"{seed}:{branch}:{index}")``), so the new path is still reproducible and saves continued from
different points get different dice.

Bots are rebuilt from the seat factory whenever the cursor moves back, so their answers never depend on what
happened after the point rewound to.
"""

from __future__ import annotations

import dataclasses
import random
from collections.abc import Callable, Hashable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from armada.display.config import DisplayConfig
from armada.engine.game import EngineContext, Game
from armada.engine.records import INLINE_SCENARIO, GameRecord, make_record, record_switches
from armada.engine.setup import new_game
from armada.engine.steps import Chance, Decision
from armada.geometry.primitives import Pose
from armada.rules.compiler import CompiledRuleset, load_ruleset
from armada.rules.flow.end import GameResult
from armada.rules.flow.maneuver import COURSE
from armada.rulesets.switches import resolve_switches
from armada.scenarios.scenario import Scenario, load_scenario
from armada.seats.base import Seat
from armada.seats.registry import HUMAN, make_seat

SeatFactory = Callable[[str, int, int], "Seat | None"]


@dataclass(frozen=True)
class CourseEntry:
    """The course answered at timeline index ``index``: the ship, where it started, and the course."""

    index: int
    ship: int
    start: Pose
    clicks: tuple[int, ...]
    side: str | None


class Session:
    def __init__(self, compiled: CompiledRuleset, scenario: Scenario, scenario_name: str, seed: int,
                 seats: Sequence[str], config: DisplayConfig, seat_factory: SeatFactory) -> None:
        if len(seats) != len(scenario.fleets):
            raise ValueError(f"the scenario needs {len(scenario.fleets)} seats, got {len(seats)}")
        self._compiled = compiled
        self._scenario = scenario
        self._scenario_name = scenario_name
        self._seed = seed
        self._seat_names: tuple[str, ...] = tuple(seats)
        self._config = config
        self._seat_factory = seat_factory
        self._game = new_game(compiled, scenario, seed, auto_single=False)
        self._game.current()  # run setup up to the first ask, so round and snapshot 0 show that position
        self._answers: list[Hashable] = []
        self._snapshots: dict[int, Game] = {0: self._game.clone()}
        # rng state after answer i, kept only where it changed (setup, sampled chances, reseeds); the state at
        # any index is the latest kept one at or before it.
        self._rng_states: dict[int, Any] = {0: self._game.state.rng.getstate()}
        self._rounds: dict[int, int] = {self._game.state.round: 0}
        self._course_log: dict[int, CourseEntry] = {}
        self._branch = 0
        self._live_end = True  # the timeline's end was reached by live play, so its rng state is known
        self._end_result: GameResult | None = self._game.result() if self._game.is_over() else None
        self._bots = self._build_bots()

    # ---- construction ----

    @classmethod
    def new(cls, ruleset: CompiledRuleset | str, scenario: str | Scenario, seed: int, seats: Sequence[str],
            config: DisplayConfig, *, features: Mapping[str, bool] | None = None,
            seat_factory: SeatFactory = make_seat) -> Session:
        """A new game. ``features`` switch features on or off over the ruleset's defaults and the scenario's pins;
        they apply when ``ruleset`` is an id (a compiled ruleset is used as it is)."""
        loaded = load_scenario(scenario) if isinstance(scenario, str) else scenario
        if isinstance(ruleset, str):
            asked = features or {}
            ruleset = load_ruleset(ruleset, features=resolve_switches(
                ruleset, loaded, [n for n, v in asked.items() if v], [n for n, v in asked.items() if not v]))
        return cls(ruleset, loaded, scenario if isinstance(scenario, str) else INLINE_SCENARIO, seed, seats,
                   config, seat_factory)

    @classmethod
    def from_record(cls, record: GameRecord, config: DisplayConfig, seats: Sequence[str] | None = None,
                    scenario: Scenario | None = None, *, seat_factory: SeatFactory = make_seat) -> Session:
        """The record's game with the cursor at its end; seats default to the record's, else two humans."""
        ref = record.ruleset_ref or record.ruleset_id
        compiled = load_ruleset(ref, features=record_switches(record, ref))
        if compiled.raw.content_hash != record.ruleset_hash:
            raise ValueError(f"ruleset {record.ruleset_id!r} has changed since the record was made "
                             f"(hash {compiled.raw.content_hash} != {record.ruleset_hash})")
        if scenario is None:
            if record.scenario == INLINE_SCENARIO:
                raise ValueError("the record is of an inline scenario: pass it to from_record")
            scenario = load_scenario(record.scenario)
        names = seats if seats is not None else record.seats if record.seats is not None else (HUMAN, HUMAN)
        s = cls(compiled, scenario, record.scenario, record.seed, names, config, seat_factory)
        for answer in record.answers:
            if s._game.current() is None:
                raise ValueError("the game is over before the record ends")
            s._extend(answer)
        s._live_end = not record.answers
        return s

    def _build_bots(self) -> tuple[Seat | None, ...]:
        bots = []
        for player, name in enumerate(self._seat_names):
            seat = None if name == HUMAN else self._seat_factory(name, self._seed, player)
            if seat is not None and hasattr(seat, "begin_game"):
                seat.begin_game(self.ctx, player)
            bots.append(seat)
        return tuple(bots)

    # ---- properties ----

    @property
    def game(self) -> Game:
        return self._game

    @property
    def ctx(self) -> EngineContext:
        return self._game.ctx

    @property
    def cursor(self) -> int:
        return len(self._game.state.history)

    @property
    def length(self) -> int:
        return len(self._answers)

    @property
    def seats(self) -> tuple[str, ...]:
        return self._seat_names

    @property
    def seed(self) -> int:
        return self._seed

    @property
    def rounds(self) -> dict[int, int]:
        """Round → the first cursor index at which the game is in that round."""
        return dict(self._rounds)

    @property
    def recorded_answer(self) -> Hashable | None:
        """The answer recorded at the cursor, or None at the timeline's end."""
        return self._answers[self.cursor] if self.cursor < self.length else None

    @property
    def course_log(self) -> dict[int, CourseEntry]:
        return dict(self._course_log)

    # ---- play ----

    def waiting_for_human(self) -> bool:
        p = self._game.current()
        return (isinstance(p, Decision) and len(p.options) > 1 and self._seat_names[p.player] == HUMAN
                and self.cursor == self.length)

    def advance(self) -> bool:
        """One answer: the recorded one inside the timeline, else a chance, a forced answer or a bot's.

        False (nothing changes) when the game is over or a human must decide.
        """
        p = self._game.current()
        if p is None:
            return False
        if self.cursor < self.length:
            self._replay_one()
            return True
        if self.waiting_for_human():
            return False
        if isinstance(p, Chance):
            self._live(None)
        elif len(p.options) == 1:
            self._live(p.options[0].payload)
        else:
            seat = self._bots[p.player]
            assert seat is not None  # a human's multi-option decision waits above
            self._live(seat.choose(self._game.observe(p.player), p))
        return True

    def answer(self, payload: Hashable) -> None:
        """Answer the pending decision; inside the timeline a different answer discards the later ones."""
        p = self._game.current()
        if not isinstance(p, Decision):
            raise ValueError("no decision is pending")
        _check_offered(p, payload)
        c = self.cursor
        if c < self.length:
            if payload == self._answers[c]:
                self._replay_one()
                return
            self._truncate(c)
        self._live(payload)

    def redecide(self) -> None:
        """Ask the bot seat again at a decision inside the timeline (the same answer keeps the path)."""
        p = self._game.current()
        if not isinstance(p, Decision) or self._bots[p.player] is None or self.cursor >= self.length:
            raise ValueError("redecide needs a bot's decision inside the timeline")
        self.answer(self._bots[p.player].choose(self._game.observe(p.player), p))  # type: ignore[union-attr]

    def seek(self, n: int) -> None:
        """Move the cursor to ``n`` (clamped to the timeline); moving back rebuilds the bots."""
        n = max(0, min(n, self.length))
        if n < self.cursor:
            start = max(i for i in self._snapshots if i <= n)
            self._game = self._snapshots[start].clone()
            self._bots = self._build_bots()
        while self.cursor < n:
            self._replay_one()

    def record(self) -> GameRecord:
        """The whole timeline (not just up to the cursor), with the seat names."""
        rec = make_record(self._game, self._compiled, self._scenario_name, self._seed, self._seat_names)
        return dataclasses.replace(rec, answers=tuple(self._answers), result=self._end_result)

    # ---- timeline ----

    def _replay_one(self) -> None:
        answer = self._answers[self.cursor]
        if isinstance(self._game.current(), Chance):
            self._game.resolve_chance(answer)
        else:
            self._game.apply(answer)
        state = self._rng_states.get(self.cursor)
        if state is not None:
            self._game.state.rng.setstate(state)

    def _live(self, payload: Hashable | None) -> None:
        """A new answer at the timeline's end (``None`` samples a pending chance with the game's rng)."""
        p = self._game.current()
        if isinstance(p, Decision):
            _check_offered(p, payload)
        reseed = not self._live_end
        if reseed:
            self._branch += 1
            seeded = random.Random(f"{self._seed}:{self._branch}:{self.cursor}")  # cursor: the divergence index
            self._game.state.rng.setstate(seeded.getstate())
        self._extend(payload)
        if reseed or (isinstance(p, Chance) and payload is None):
            self._rng_states[self.cursor] = self._game.state.rng.getstate()
        self._live_end = True

    def _extend(self, payload: Hashable | None) -> None:
        """Apply ``payload`` at the timeline's end and record it with its course, round and snapshot."""
        g = self._game
        p = g.current()
        index = self.cursor
        entry = None
        if isinstance(p, Decision) and p.kind == COURSE:
            uid = dict(p.context)["ship"]
            ship = next(s for s in g.state.ships if s.uid == uid)
            entry = CourseEntry(index, uid, ship.pose, payload[1], payload[2])  # type: ignore[index]
        if isinstance(p, Chance):
            g.resolve_chance(payload)
        else:
            g.apply(payload)
        self._answers.append(g.state.history[-1])
        if entry is not None:
            self._course_log[index] = entry
        self._end_result = g.result() if g.is_over() else None  # is_over runs the steps up to the next ask
        self._rounds.setdefault(g.state.round, self.cursor)
        self._snapshot_if_due()

    def _snapshot_if_due(self) -> None:
        if self.cursor % self._config.snapshot_every == 0:
            self._snapshots[self.cursor] = self._game.clone()

    def _truncate(self, c: int) -> None:
        """Drop the timeline after cursor ``c`` and everything kept about it; the next answer is a branch."""
        del self._answers[c:]
        self._snapshots = {i: g for i, g in self._snapshots.items() if i <= c}
        self._rng_states = {i: s for i, s in self._rng_states.items() if i <= c}
        self._rounds = {r: i for r, i in self._rounds.items() if i <= c}
        self._course_log = {i: e for i, e in self._course_log.items() if i < c}
        self._end_result = None
        self._live_end = False


def _check_offered(decision: Decision, payload: Hashable) -> None:
    if not any(o.payload == payload for o in decision.options):
        raise ValueError(f"{payload!r} is not an option of {decision.kind}")
