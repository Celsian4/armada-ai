"""Bot speed benchmarks. Run with: pytest tests/bots/test_bot_benchmarks.py --benchmark-only

Set ARMADA_ENFORCE_BENCH=1 to fail when slower than target x tolerance (targets: armada/data/benchmark_targets.toml).
"""

from __future__ import annotations

import os
import random
import tomllib
from collections.abc import Callable
from functools import cache

import pytest

from armada.bots.habits import habit_choice
from armada.bots.planner import PlannerSeat
from armada.bots.profiles import load_habits
from armada.bots.seats import SearchSeat
from armada.bots.styles import style_names
from armada.data.config import DATA_DIR
from armada.engine.setup import new_game
from armada.engine.steps import Chance
from armada.rules.compiler import load_ruleset
from armada.rules.flow.maneuver import COURSE
from armada.scenarios.scenario import load_scenario

RS = "amg-1.6.0"
SEEDS = range(3)  # the benchmark replays the searched decisions of three seeded games
EVERY = 4  # time every fourth searched decision, so a run stays short

with (DATA_DIR / "benchmark_targets.toml").open("rb") as f:
    TARGETS = tomllib.load(f)


def check(benchmark, name, per=1):
    if os.environ.get("ARMADA_ENFORCE_BENCH") != "1" or benchmark.stats is None:
        return
    mean_us = benchmark.stats.stats.mean * 1e6 / per
    assert mean_us <= TARGETS["targets_us"][name] * TARGETS["tolerance"], f"{name}: {mean_us:.1f} us"


def _positions(wanted: Callable[[str], bool], every: int):
    """(game, player, decision) at every ``every``-th decision of a ``wanted`` kind, in three habit-vs-habit games."""
    ruleset, habits, positions = load_ruleset(RS, features={"damage_effects": False}), load_habits(), []
    for seed in SEEDS:
        game, rng, n = new_game(ruleset, load_scenario("core_learn"), seed), random.Random(seed), 0
        while (p := game.current()) is not None:
            if isinstance(p, Chance):
                game.resolve_chance()
                continue
            if wanted(p.kind):
                if n % every == 0:
                    positions.append((game.clone(), p.player, p))
                n += 1
            game.apply(habit_choice(game, p, habits, rng))
    return positions


@cache
def _searched_positions(skip: tuple[str, ...]):
    """The decisions a beginner whose ``habit_only`` is ``skip`` would search."""
    return _positions(lambda kind: kind not in skip, EVERY)


@pytest.mark.parametrize("style", style_names())
def test_beginner_decision_speed(benchmark, style):
    """Mean time of one searched beginner decision (SearchSeat.choose) in each play style, over decisions from three
    seeded games; every style is held to the beginner's target."""
    positions = _searched_positions(tuple(SearchSeat(0, style=style).profile.search.habit_only))
    seats = []
    for i, (game, player, _) in enumerate(positions):
        seat = SearchSeat(i, style=style)
        seat.begin_game(game.ctx, player)
        seats.append(seat)

    def run():
        for seat, (game, player, decision) in zip(seats, positions, strict=True):
            seat.choose(game.observe(player), decision)

    benchmark.pedantic(run, rounds=1, iterations=1)
    check(benchmark, "beginner_decision", per=len(positions))


def test_hard_course_decision_speed(benchmark):
    """Mean time of one planned course decision of hard (PlannerSeat.choose), over every course decision of three
    seeded games (there are too few to time only every EVERY-th). Medium has no benchmark of its own: its planned
    decisions run the same code with the same settings, and only ``plan_share``, how many activations are planned,
    differs (test_profiles.py holds the two files to that)."""
    positions = _positions(COURSE.__eq__, 1)
    seats = []
    for i, (game, player, _) in enumerate(positions):
        seat = PlannerSeat(i, "hard")
        seat.begin_game(game.ctx, player)
        seats.append(seat)

    def run():
        for seat, (game, player, decision) in zip(seats, positions, strict=True):
            seat.choose(game.observe(player), decision)

    benchmark.pedantic(run, rounds=1, iterations=1)
    check(benchmark, "hard_course_decision", per=len(positions))
