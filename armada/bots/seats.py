"""Bot seats: they see only their observation, the engine context, their seed and their profile."""

from __future__ import annotations

import random
from collections.abc import Callable, Hashable
from dataclasses import replace
from pathlib import Path
from typing import TYPE_CHECKING

from armada.bots.evaluate import check_weights, get_evaluator
from armada.bots.habits import habit_choice
from armada.bots.ismcts import pick, search_stats
from armada.bots.profiles import POLICY_FIRST, BotProfile, HabitConfig, load_habits, load_profile
from armada.bots.search_game import EngineSearchGame
from armada.bots.squadron_habits import about_squadrons, short_look
from armada.bots.styles import NEUTRAL, styled_profile
from armada.bots.table_safety import safe_options
from armada.engine.observation import DialSampler, determinize

if TYPE_CHECKING:
    from armada.bots.planner import PlannerSeat
    from armada.engine.game import EngineContext, Game
    from armada.engine.observation import Observation
    from armada.engine.steps import Decision


class _TableSafeSeat:
    """What the bot seats share: a random stream, the engine context, and the table safety filter that a decision goes
    through before the seat chooses (design 5.2). ``forced_losses`` counts this game's decisions in which every option
    dooms the ship."""

    def __init__(self, seed: int) -> None:
        self.rng = random.Random(seed)
        self.filter_rng = random.Random(seed)  # its own stream, so the filter never shifts the draws of ``rng``
        self.ctx: EngineContext | None = None
        self.forced_losses = 0

    def begin_game(self, ctx: EngineContext, player: int) -> None:
        self.ctx = ctx
        self.forced_losses = 0

    def _filtered(self, obs: Observation, decision: Decision, cfg: HabitConfig,
                  guesser: DialSampler | None = None) -> Decision:
        """The decision with only the options the table safety check keeps; the decision itself if it keeps all."""
        if self.ctx is None:
            raise RuntimeError("begin_game was not called")
        if not cfg.table_safety_enabled:
            return decision
        # One determinization will do: the check reads the seat's own ships and what is open to both players.
        game = determinize(obs, self.ctx, self.filter_rng, guesser)
        options, forced = safe_options(game, decision, cfg)
        self.forced_losses += forced
        return decision if len(options) == len(decision.options) else replace(decision, options=options)

    def _habit_answer(self, obs: Observation, decision: Decision, cfg: HabitConfig) -> Hashable:
        """The habits' choice among the options of a decision already filtered."""
        if len(decision.options) == 1:
            return decision.options[0].payload
        return habit_choice(determinize(obs, self.ctx, self.rng), decision, cfg, self.rng)


class HabitSeat(_TableSafeSeat):
    """Plays by the habit policy on a determinization of what it can see; no search.

    It takes no play style: styled habits measured as a label or inverted on this seat (see the spec, section 8).
    A ``cfg`` (e.g. ``styled_habits(style)``) still sets its thresholds directly.
    """

    def __init__(self, seed: int, cfg: HabitConfig | None = None) -> None:
        super().__init__(seed)
        self.cfg = load_habits() if cfg is None else cfg

    def choose(self, obs: Observation, decision: Decision) -> Hashable:
        return self._habit_answer(obs, self._filtered(obs, decision, self.cfg), self.cfg)


def habit_seat(*, seed: int, player: int) -> HabitSeat:
    """Registry factory; seeded like the runner's seats (``seed * 2 + player``)."""
    return HabitSeat(seed * 2 + player)


class HabitRandomSquadronsSeat(HabitSeat):
    """The habit bot, but every decision about squadrons (``about_squadrons``) is drawn at random from its options. A
    yardstick: what the habit bot wins against it is what its squadron rules are worth."""

    def choose(self, obs: Observation, decision: Decision) -> Hashable:
        if about_squadrons(obs, decision):
            return self.rng.choice(decision.options).payload
        return super().choose(obs, decision)


def habit_random_squadrons_seat(*, seed: int, player: int) -> HabitRandomSquadronsSeat:
    """Registry factory; seeded like the runner's seats (``seed * 2 + player``)."""
    return HabitRandomSquadronsSeat(seed * 2 + player)


def _random_option(game: Game, decision: Decision, cfg: HabitConfig, rng: random.Random) -> Hashable:
    return rng.choice(decision.options).payload


# Playout policies answer decisions past the search tree on a determinized game, by profile name.
PLAYOUT_POLICIES: dict[str, Callable[[Game, Decision, HabitConfig, random.Random], Hashable]] = {
    "habit": habit_choice,
    "random": _random_option,
}

# Dial guessers fill the opponent's unrevealed dials when determinizing; None is determinize's uniform draw.
DIAL_GUESSERS: dict[str, DialSampler | None] = {"uniform": None}


def _lookup(registry: dict, name: str, what: str) -> object:
    try:
        return registry[name]
    except KeyError:
        raise ValueError(f"unknown {what} {name!r}; known: {', '.join(sorted(registry))}") from None


class SearchSeat(_TableSafeSeat):
    """Chooses by MO-ISMCTS over determinizations of its observation, with the budgets and policies of a profile.

    Decision kinds in the profile's ``habit_only`` are answered by the habit policy, without search, and so is any
    decision about squadrons (``about_squadrons``) if the profile says ``habit_for_squadrons``. Either way the choice is
    among the options the table safety check keeps; playouts are not filtered.

    ``style`` lays a play style over a named or file profile: the search's aggression and the bot's own habits change.
    The opponent is modelled with the unstyled profile's habits in playouts. A ready ``BotProfile`` takes no style
    (None and neutral are the same as no style).
    """

    def __init__(self, seed: int, profile: BotProfile | str | Path = "beginner", style: str | None = None) -> None:
        super().__init__(seed)
        if isinstance(profile, BotProfile):
            if style not in (None, NEUTRAL):
                raise ValueError("a play style needs a profile name or path, not a loaded profile")
            self.profile = profile
            self.neutral_habits = profile.habits
        else:
            self.profile = styled_profile(profile, style)
            self.neutral_habits = load_profile(profile).habits
        s = self.profile.search
        self.policy = _lookup(PLAYOUT_POLICIES, s.playout_policy, "playout policy")
        self.guesser = _lookup(DIAL_GUESSERS, s.dial_guesser, "dial guesser")
        self.evaluator = get_evaluator(s.evaluator)
        check_weights(s.evaluator, s.weights)

    def choose(self, obs: Observation, decision: Decision) -> Hashable:
        ctx, s, habits, neutral = self.ctx, self.profile.search, self.profile.habits, self.neutral_habits
        asked, decision = decision, self._filtered(obs, decision, habits, self.guesser)
        if len(decision.options) == 1:
            return decision.options[0].payload
        if decision.kind in s.habit_only or (s.habit_for_squadrons and about_squadrons(obs, decision)):
            return habit_choice(determinize(obs, ctx, self.rng, self.guesser), decision, habits, self.rng)

        kept = None if decision is asked else {o.payload for o in decision.options}

        def root(rng: random.Random) -> EngineSearchGame:
            game = determinize(obs, ctx, rng, self.guesser)
            if kept is None:
                return EngineSearchGame(game)
            return EngineSearchGame(game, tuple(o for o in game.current().options if o.payload in kept))

        def playout(g: EngineSearchGame, d: Decision, rng: random.Random) -> Hashable:
            cfg = habits if d.player == obs.player else neutral
            return self.policy(g.game, short_look(d, cfg), cfg, rng)

        def evaluate(g: EngineSearchGame, p: int) -> tuple[float, float]:
            return self.evaluator(g.game, p, s.weights)  # search divides by reward_scale

        aggression = [s.opponent_aggression, s.opponent_aggression]  # indexed by player
        aggression[obs.player] = s.aggression
        stats = search_stats(root, obs.player, s, self.rng, playout, evaluate, (aggression[0], aggression[1]))
        if s.expansion == POLICY_FIRST:
            means = {k: mean for k, (_, mean) in stats.items()}
            return pick({k: visits for k, (visits, _) in stats.items()}, s.temperature, self.rng, means)
        return pick({o.payload: stats[o.payload][0] for o in decision.options}, s.temperature, self.rng)


def beginner_seat(*, seed: int, player: int, style: str | None = None) -> SearchSeat:
    """Registry factory; seeded like the runner's seats (``seed * 2 + player``)."""
    return SearchSeat(seed * 2 + player, "beginner", style)


def _planner_seat(profile: str, seed: int, player: int) -> PlannerSeat:
    from armada.bots.planner import PlannerSeat  # deferred: planner imports this module

    return PlannerSeat(seed * 2 + player, profile)


def hard_seat(*, seed: int, player: int) -> PlannerSeat:
    """Registry factory; seeded like the runner's seats (``seed * 2 + player``)."""
    return _planner_seat("hard", seed, player)


def medium_seat(*, seed: int, player: int) -> PlannerSeat:
    """Registry factory; seeded like the runner's seats (``seed * 2 + player``)."""
    return _planner_seat("medium", seed, player)
