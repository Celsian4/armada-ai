"""Bot speed benchmarks. Run with: pytest tests/bots/test_bot_benchmarks.py --benchmark-only

Set ARMADA_ENFORCE_BENCH=1 to fail when slower than target x tolerance (targets: armada/data/benchmark_targets.toml).
"""

from __future__ import annotations

import os
import random
import tomllib
from functools import cache

import pytest

from armada.bots.habits import habit_choice
from armada.bots.profiles import load_habits
from armada.bots.seats import SearchSeat
from armada.bots.styles import style_names
from armada.data.config import DATA_DIR
from armada.engine.setup import new_game
from armada.engine.steps import Chance
from armada.rules.compiler import load_ruleset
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


@cache
def _searched_positions(skip: tuple[str, ...]):
    """(game, player, decision) at every EVERY-th decision a beginner whose ``habit_only`` is ``skip`` would search,
    in three habit-vs-habit games."""
    ruleset, habits, positions = load_ruleset(RS, features={"damage_effects": False}), load_habits(), []
    for seed in SEEDS:
        game, rng, n = new_game(ruleset, load_scenario("core_learn"), seed), random.Random(seed), 0
        while (p := game.current()) is not None:
            if isinstance(p, Chance):
                game.resolve_chance()
                continue
            if p.kind not in skip:
                if n % EVERY == 0:
                    positions.append((game.clone(), p.player, p))
                n += 1
            game.apply(habit_choice(game, p, habits, rng))
    return positions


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
