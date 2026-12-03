"""Bot seats: they see only their observation, the engine context, their seed and their profile."""

from __future__ import annotations

import random
from collections.abc import Callable, Hashable
from pathlib import Path
from typing import TYPE_CHECKING

from armada.bots.evaluate import check_weights, get_evaluator
from armada.bots.habits import KIND_RANKINGS, habit_choice
from armada.bots.ismcts import pick, search
from armada.bots.profiles import BotProfile, HabitConfig, load_habits, load_profile
from armada.bots.search_game import EngineSearchGame
from armada.bots.styles import NEUTRAL, styled_profile
from armada.engine.observation import DialSampler, determinize

if TYPE_CHECKING:
    from armada.engine.game import EngineContext, Game
    from armada.engine.observation import Observation
    from armada.engine.steps import Decision


class HabitSeat:
    """Plays by the habit policy on a determinization of what it can see; no search.

    It takes no play style: styled habits measured as a label or inverted on this seat (see the spec, section 8).
    A ``cfg`` (e.g. ``styled_habits(style)``) still sets its thresholds directly.
    """

    def __init__(self, seed: int, cfg: HabitConfig | None = None) -> None:
        self.cfg = load_habits() if cfg is None else cfg
        self.rng = random.Random(seed)
        self.ctx: EngineContext | None = None

    def begin_game(self, ctx: EngineContext, player: int) -> None:
        self.ctx = ctx

    def choose(self, obs: Observation, decision: Decision) -> Hashable:
        if self.ctx is None:
            raise RuntimeError("begin_game was not called")
        return habit_choice(determinize(obs, self.ctx, self.rng), decision, self.cfg, self.rng)


def habit_seat(*, seed: int, player: int) -> HabitSeat:
    """Registry factory; seeded like the runner's seats (``seed * 2 + player``)."""
    return HabitSeat(seed * 2 + player)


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


class SearchSeat:
    """Chooses by MO-ISMCTS over determinizations of its observation, with the budgets and policies of a profile.

    Decision kinds in the profile's ``habit_only`` are answered by the habit policy, without search.

    ``style`` lays a play style over a named or file profile: the search's aggression and the bot's own habits change.
    The opponent is modelled with the unstyled profile's habits in playouts. A ready ``BotProfile`` takes no style
    (None and neutral are the same as no style).
    """

    def __init__(self, seed: int, profile: BotProfile | str | Path = "beginner", style: str | None = None) -> None:
        if isinstance(profile, BotProfile):
            if style not in (None, NEUTRAL):
                raise ValueError("a play style needs a profile name or path, not a loaded profile")
            self.profile = profile
            self.neutral_habits = profile.habits
        else:
            self.profile = styled_profile(profile, style)
            self.neutral_habits = load_profile(profile).habits
        s = self.profile.search
        if unknown := sorted(set(s.ordered_kinds) - set(KIND_RANKINGS)):
            raise ValueError(f"unknown ordered_kinds {', '.join(map(repr, unknown))}; known: {', '.join(sorted(KIND_RANKINGS))}")
        self.policy = _lookup(PLAYOUT_POLICIES, s.playout_policy, "playout policy")
        self.guesser = _lookup(DIAL_GUESSERS, s.dial_guesser, "dial guesser")
        self.evaluator = get_evaluator(s.evaluator)
        check_weights(s.evaluator, s.weights)
        self.rng = random.Random(seed)
        self.ctx: EngineContext | None = None

    def begin_game(self, ctx: EngineContext, player: int) -> None:
        self.ctx = ctx

    def choose(self, obs: Observation, decision: Decision) -> Hashable:
        if self.ctx is None:
            raise RuntimeError("begin_game was not called")
        ctx, s, habits, neutral = self.ctx, self.profile.search, self.profile.habits, self.neutral_habits
        if decision.kind in s.habit_only:
            return habit_choice(determinize(obs, ctx, self.rng, self.guesser), decision, habits, self.rng)

        def root(rng: random.Random) -> EngineSearchGame:
            return EngineSearchGame(determinize(obs, ctx, rng, self.guesser))

        def playout(g: EngineSearchGame, d: Decision, rng: random.Random) -> Hashable:
            return self.policy(g.game, d, habits if d.player == obs.player else neutral, rng)

        def evaluate(g: EngineSearchGame, p: int) -> tuple[float, float]:
            # the search divides by reward_scale
            return self.evaluator(g.game, p, s.weights, escape_command=habits.escape_command)

        def order(g: EngineSearchGame, d: Decision) -> list[Hashable]:
            ranking = KIND_RANKINGS.get(d.kind) if d.kind in s.ordered_kinds else None
            return [] if ranking is None else ranking(g.game, d, habits if d.player == obs.player else neutral)

        aggression = [s.opponent_aggression, s.opponent_aggression]  # indexed by player
        aggression[obs.player] = s.aggression
        visits = search(root, obs.player, s, self.rng, playout, evaluate, (aggression[0], aggression[1]),
                        order=order if s.ordered_kinds else None)
        return pick(visits, s.temperature, self.rng)


def beginner_seat(*, seed: int, player: int, style: str | None = None) -> SearchSeat:
    """Registry factory; seeded like the runner's seats (``seed * 2 + player``)."""
    return SearchSeat(seed * 2 + player, "beginner", style)
