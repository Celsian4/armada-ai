"""The move planner: tries each maneuver of its activating ship and keeps the one that leaves the best position.

``PlannerSeat`` plans the maneuver decisions of its own ship (whether to use navigate, the speed, the joint for added
yaw, the course); the habits answer everything else, as in ``HabitSeat``. For each option it clones a determinization of
what it sees, and plays on with the habits answering for both players until the next ship or squadron is to be activated
or the next dial set, or the game ends. A later maneuver decision of the same activation is searched in the same way, so
using navigate is judged by the best speed, yaw and course it leads to. (The engine answers a decision with one option
by itself, so a playout runs on through the activation of a player with one ship left to activate, or one squadron: that
squadron's activation is played out by the habits, dice included.)

A position is rated by the profile's evaluator, less the drive when it applies: a cost for each ship's distance to the
nearest enemy beyond its own longest attack range. It only pulls ships into range. Whether it applies is decided once
for a decision, before any option is tried, so that no option can switch it off.

Only options that the table check keeps are tried. Unless the profile says ``rely_on_navigate_token``, options that keep
the ship on the table only by a navigate token held for a later round are left out too, while there are others: a damage
card can take the token, and the planner, unlike the habits, saves tokens.
"""

from __future__ import annotations

import random
from collections.abc import Callable, Hashable, Iterable, Mapping
from dataclasses import replace
from pathlib import Path
from statistics import fmean
from time import perf_counter
from typing import TYPE_CHECKING, NamedTuple

from armada.bots.evaluate import check_weights, get_evaluator
from armada.bots.habits import habit_choice, nearest_enemy_distance
from armada.bots.profiles import DRIVE_WHEN, PlannerProfile, load_planner_profile
from armada.bots.seats import _TableSafeSeat
from armada.bots.squadron_habits import short_look
from armada.bots.table_safety import NAVIGATE, options_without_token, safe_options
from armada.data.cards import BATTERY_COLORS
from armada.engine.observation import determinize
from armada.engine.steps import Chance
from armada.rules.blocks import CHANGE_SPEED
from armada.rules.flow.activation import USE_COMMAND
from armada.rules.flow.attack import _dice_at
from armada.rules.flow.command_phase import SET_DIAL
from armada.rules.flow.maneuver import ADD_YAW, COURSE
from armada.rules.flow.ship_phase import ACTIVATE_SHIP
from armada.rules.flow.squadron_phase import ACTIVATE_SQUADRON

if TYPE_CHECKING:
    from armada.bots.profiles import PlannerConfig
    from armada.engine.game import EngineContext, Game
    from armada.engine.observation import Observation
    from armada.engine.steps import Decision

MANEUVER = (CHANGE_SPEED, ADD_YAW, COURSE)  # planned, and so is USE_COMMAND for navigate
STOPS = (ACTIVATE_SHIP, ACTIVATE_SQUADRON, SET_DIAL)  # a playout ends when one of these is asked, of either player

Evaluator = Callable[["Game", int, Mapping[str, float]], tuple[float, float]]


def _maneuvering(decision: Decision) -> Hashable | None:
    """The ship whose maneuver the decision is about; None for any other decision."""
    if decision.kind in MANEUVER or (decision.kind == USE_COMMAND and decision.prompt == NAVIGATE):
        return dict(decision.context)["ship"]
    return None


def drive_applies(game: Game, player: int, when: str) -> bool:
    """Whether ``player`` should press for a fight in this position (design 5.2). ``not_ahead``: it does not have the
    higher score. ``losing``: the game would not be its win if it ended now, by the engine's own result, so at an equal
    score the tie rule decides."""
    if when not in DRIVE_WHEN:
        raise ValueError(f"unknown drive setting {when!r}; known: {', '.join(DRIVE_WHEN)}")
    if when in ("always", "never"):
        return when == "always"
    result = game.result()
    if when == "losing":
        return result.winner != player
    return result.scores[player] <= result.scores[1 - player]


# ids of (card, dice data, ruler) -> (those three, longest range)
_LONGEST_RANGE: dict[tuple[int, int, int], tuple[tuple, float | None]] = {}


def longest_range(ctx: EngineContext, card_id: str) -> float | None:
    """The farthest distance (mm) at which any battery die of the ship can attack; None for a ship without dice. Cached
    per card."""
    card, ruler = ctx.cards[card_id], ctx.measurements.ruler
    source = (card, ctx.ruleset.dice, ruler)
    key = tuple(map(id, source))
    if key not in _LONGEST_RANGE:  # an entry keeps its source alive, so an id is never reused under it
        colors = tuple(c for counts in card.battery.values() for c, n in zip(BATTERY_COLORS, counts) if n)
        ends = {"close": ruler.close_mm, "medium": ruler.medium_mm, "long": ruler.long_mm}
        reach = max((end for band, end in ends.items() if _dice_at(ctx, colors, band)), default=None)
        _LONGEST_RANGE[key] = source, reach
    return _LONGEST_RANGE[key][1]


def closing_distance(game: Game, player: int, cap: float) -> float:
    """How far (mm) the player's surviving ships are from having an enemy in range, in all: for each, the distance to
    the nearest enemy, at most ``cap``, beyond the ship's longest attack range. A ship without dice adds nothing, nor
    does any when no enemy is left.

    The distance is between bases, arcs aside; the range of an attack is measured from a hull zone to what is in its
    arc, so it can be a little longer."""
    if all(s.destroyed for s in game.state.ships if s.owner != player):
        return 0.0
    total = 0.0
    for ship in game.state.ships:
        if ship.owner == player and not ship.destroyed:
            reach = longest_range(game.ctx, ship.card_id)
            if reach is not None:
                total += max(0.0, min(nearest_enemy_distance(game, ship.uid), cap) - reach)
    return total


def position_score(game: Game, player: int, cfg: PlannerConfig, evaluator: Evaluator, drive: bool) -> float:
    """How good the position is for ``player``: the evaluator's rating, less the cost of the closing distance when the
    ``drive`` applies."""
    difference, _ = evaluator(game, player, cfg.weights)
    if not drive:
        return difference
    return difference - cfg.drive_close * closing_distance(game, player, cfg.drive_distance_cap_mm)


class _Plan(NamedTuple):
    """What holds for a whole decision, the later ones inside its playouts included."""

    ship: Hashable  # the uid of the ship whose maneuver is planned
    drive: bool  # whether the drive applies
    deadline: float | None  # when to stop trying options, by ``perf_counter``


class PlannerSeat(_TableSafeSeat):
    """Plans its ships' maneuvers one activation deep; plays by the habits otherwise.

    With a ``plan_share`` below 1 only that share of its activations is planned, drawn once for each; the habits answer
    the others whole. ``planned`` counts this game's planned decisions, and ``plan_seconds`` and ``plan_max_seconds``
    are the time they took, the table check included, in all and at most.
    """

    def __init__(self, seed: int, profile: PlannerProfile | str | Path = "hard") -> None:
        super().__init__(seed)
        if not isinstance(profile, (PlannerProfile, str, Path)):
            raise TypeError(f"a planner seat needs a planner profile, not a {type(profile).__name__}")
        self.profile = profile if isinstance(profile, PlannerProfile) else load_planner_profile(profile)
        p = self.profile.planner
        self.evaluator = get_evaluator(p.evaluator)
        check_weights(p.evaluator, p.weights)
        self.share_rng = random.Random(f"plan_share {seed}")  # its own stream: which activations are planned
        self._reset()

    def _reset(self) -> None:
        self.planned = 0
        self.plan_seconds = self.plan_max_seconds = 0.0
        self._activation: tuple[int, Hashable] | None = None  # the round and ship ``_planning`` was drawn for
        self._planning = False

    def begin_game(self, ctx: EngineContext, player: int) -> None:
        super().begin_game(ctx, player)
        self._reset()

    def choose(self, obs: Observation, decision: Decision) -> Hashable:
        started = perf_counter()
        decision = self._filtered(obs, decision, self.profile.habits)
        uid = _maneuvering(decision)
        planning = uid is not None and self._plans_activation(obs.round, uid)
        if len(decision.options) == 1:
            return decision.options[0].payload
        if not planning:
            return self._habit_answer(obs, decision, self.profile.habits)
        cfg = self.profile.planner
        game = determinize(obs, self.ctx, self.rng)
        decision = self._without_token(game, decision)
        if len(decision.options) == 1:
            return decision.options[0].payload
        seeds = [self.rng.getrandbits(64) for _ in range(cfg.samples)]  # the same dice for every option
        deadline = None if cfg.time_cap_s is None else started + cfg.time_cap_s
        plan = _Plan(uid, drive_applies(game, obs.player, cfg.drive_when), deadline)
        payload, _ = self._best(game, decision, plan, seeds)
        took = perf_counter() - started
        self.planned += 1
        self.plan_seconds += took
        self.plan_max_seconds = max(self.plan_max_seconds, took)
        return payload

    def _plans_activation(self, round_: int, uid: Hashable) -> bool:
        """Whether this activation's maneuver is planned: drawn at its first maneuver decision, then remembered."""
        if self._activation != (round_, uid):
            self._activation = (round_, uid)
            self._planning = self.share_rng.random() < self.profile.planner.plan_share
        return self._planning

    def _without_token(self, game: Game, decision: Decision) -> Decision:
        """The decision with only the options that count on no navigate token later, unless the profile relies on it."""
        if self.profile.planner.rely_on_navigate_token:
            return decision
        return replace(decision, options=options_without_token(game, decision, self.profile.habits))

    def _best(self, game: Game, decision: Decision, plan: _Plan,
              seeds: Iterable[int | None] = (None,)) -> tuple[Hashable, float]:
        """The best of the decision's options and its score, the mean over ``seeds``: what each playout's dice are
        seeded with (None: they go on from ``game``'s own generator). Of equals the first tried is kept. Past the
        plan's deadline no further option is tried."""
        best: tuple[Hashable, float] | None = None
        for payload in self._to_try(game, decision):
            if best is not None and plan.deadline is not None and perf_counter() >= plan.deadline:
                break
            score = fmean(self._value(game, payload, decision.player, plan, seed) for seed in seeds)
            if best is None or score > best[1]:
                best = payload, score
        assert best is not None  # a decision has options
        return best

    def _to_try(self, game: Game, decision: Decision) -> list[Hashable]:
        """The habits' choice, then the other options in their order; of more courses than ``course_cap``, an evenly
        spaced subset."""
        payloads = [o.payload for o in decision.options]
        habit = habit_choice(game, decision, self.profile.habits, game.state.rng)
        cap = self.profile.planner.course_cap
        if decision.kind == COURSE and len(payloads) > cap:
            payloads = [payloads[i * len(payloads) // cap] for i in range(cap)]
        return [habit, *(p for p in payloads if p != habit)]

    def _value(self, game: Game, payload: Hashable, player: int, plan: _Plan, seed: int | None) -> float:
        """The score of the position ``payload`` leads to, by the best maneuver decisions still to come in this
        activation."""
        game = game.clone()
        if seed is not None:
            game.state.rng.seed(seed)
        game.apply(payload)
        habits = self.profile.habits
        while (pending := game.current()) is not None:
            if isinstance(pending, Chance):
                game.resolve_chance()
            elif pending.kind in STOPS:
                break
            elif pending.player == player and _maneuvering(pending) == plan.ship:
                kept, _ = safe_options(game, pending, habits)
                return self._best(game, self._without_token(game, replace(pending, options=kept)), plan)[1]
            else:
                game.apply(habit_choice(game, short_look(pending, habits), habits, game.state.rng))
        return position_score(game, player, self.profile.planner, self.evaluator, plan.drive)
