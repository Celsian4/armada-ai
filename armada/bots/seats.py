"""Bot seats: they see only their observation, the engine context, their seed and their profile."""

from __future__ import annotations

import random
from collections.abc import Callable, Hashable
from typing import TYPE_CHECKING

from armada.bots.evaluate import check_weights, get_evaluator
from armada.bots.habits import habit_choice
from armada.bots.ismcts import pick, search
from armada.bots.profiles import BotProfile, HabitConfig, load_habits, load_profile
from armada.bots.search_game import EngineSearchGame
from armada.engine.observation import DialSampler, determinize
from armada.seats.base import Seat
from armada.seats.random_seat import RandomSeat

if TYPE_CHECKING:
    from armada.engine.game import EngineContext, Game
    from armada.engine.observation import Observation
    from armada.engine.steps import Decision


class HabitSeat:
    """Plays by the habit policy on a determinization of what it can see; no search."""

    def __init__(self, seed: int, cfg: HabitConfig | None = None) -> None:
        self.cfg = cfg if cfg is not None else load_habits()
        self.rng = random.Random(seed)
        self.ctx: EngineContext | None = None

    def begin_game(self, ctx: EngineContext, player: int) -> None:
        self.ctx = ctx

    def choose(self, obs: Observation, decision: Decision) -> Hashable:
        if self.ctx is None:
            raise RuntimeError("begin_game was not called")
        return habit_choice(determinize(obs, self.ctx, self.rng), decision, self.cfg, self.rng)


def habit_seat(*, seed: int, player: int) -> HabitSeat:
    """Registry factory: ``player`` is unused because ``begin_game`` tells the seat its side."""
    return HabitSeat(seed)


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
    """

    def __init__(self, seed: int, profile: BotProfile | str = "beginner") -> None:
        self.profile = load_profile(profile) if isinstance(profile, str) else profile
        s = self.profile.search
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
        ctx, s, habits = self.ctx, self.profile.search, self.profile.habits
        if decision.kind in s.habit_only:
            return habit_choice(determinize(obs, ctx, self.rng, self.guesser), decision, habits, self.rng)

        def root(rng: random.Random) -> EngineSearchGame:
            return EngineSearchGame(determinize(obs, ctx, rng, self.guesser))

        def playout(g: EngineSearchGame, d: Decision, rng: random.Random) -> Hashable:
            return self.policy(g.game, d, habits, rng)

        def evaluate(g: EngineSearchGame, p: int) -> tuple[float, float]:
            return self.evaluator(g.game, p, s.weights)  # search divides by reward_scale

        visits = search(root, obs.player, s, self.rng, playout, evaluate)  # neutral aggression until styles are wired
        return pick(visits, s.temperature, self.rng)


def beginner_seat(*, seed: int, player: int) -> SearchSeat:
    """Registry factory: ``player`` is unused because ``begin_game`` tells the seat its side."""
    return SearchSeat(seed, "beginner")


def _random_seat(*, seed: int, player: int) -> RandomSeat:
    return RandomSeat(seed)


# Bot and baseline seat kinds by name, each called as factory(seed=int, player=int); the runner and the arena both
# resolve kinds here. When armada/seats/registry.py lands on main, register them there instead.
SEAT_FACTORIES: dict[str, Callable[..., Seat]] = {
    "random": _random_seat,
    "habit": habit_seat,
    "beginner": beginner_seat,
}
