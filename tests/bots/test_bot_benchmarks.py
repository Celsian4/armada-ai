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

from armada.bots.benchmarks import load_benchmark
from armada.bots.habits import habit_choice
from armada.bots.planner import PlannerSeat
from armada.bots.profiles import load_habits
from armada.bots.seats import HabitSeat, SearchSeat
from armada.bots.squadron_habits import about_squadrons
from armada.bots.styles import style_names
from armada.data.config import DATA_DIR
from armada.engine.game import Game
from armada.engine.setup import new_game
from armada.engine.steps import Chance, Decision
from armada.rules.compiler import load_ruleset
from armada.rules.flow.maneuver import COURSE
from armada.scenarios.scenario import load_scenario

RS = "amg-1.6.0"
SEEDS = range(3)  # the benchmark replays the searched decisions of three seeded games
EVERY = 4  # time every fourth searched decision, so a run stays short
SQUADRON_MATCHUPS = 3  # the first match-ups of the test set squadrons, a game each, for the benchmarks with squadrons
EVERY_WITH_SQUADRONS = 40  # their searched decisions are more, and each takes longer

with (DATA_DIR / "benchmark_targets.toml").open("rb") as f:
    TARGETS = tomllib.load(f)


def check(benchmark, name, per=1):
    if os.environ.get("ARMADA_ENFORCE_BENCH") != "1" or benchmark.stats is None:
        return
    mean_us = benchmark.stats.stats.mean * 1e6 / per
    assert mean_us <= TARGETS["targets_us"][name] * TARGETS["tolerance"], f"{name}: {mean_us:.1f} us"


def _core_games():
    ruleset = load_ruleset(RS, features={"damage_effects": False})
    return [new_game(ruleset, load_scenario("core_learn"), seed) for seed in SEEDS]


def _squadron_games():
    return [new_game(load_ruleset(RS), matchup.scenario, seed)
            for seed, matchup in enumerate(load_benchmark("squadrons")[:SQUADRON_MATCHUPS])]


def _positions(wanted: Callable[[Game, Decision], bool], every: int, games: list[Game]):
    """(game, player, decision) at every ``every``-th ``wanted`` decision when the habits play these ``games``."""
    habits, positions = load_habits(), []
    for seed, game in enumerate(games):
        rng, n = random.Random(seed), 0
        while (p := game.current()) is not None:
            if isinstance(p, Chance):
                game.resolve_chance()
                continue
            if wanted(game, p):
                if n % every == 0:
                    positions.append((game.clone(), p.player, p))
                n += 1
            game.apply(habit_choice(game, p, habits, rng))
    return positions


@cache
def _searched_positions(skip: tuple[str, ...]):
    """The decisions a beginner whose ``habit_only`` is ``skip`` would search."""
    return _positions(lambda game, p: p.kind not in skip, EVERY, _core_games())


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
    positions = _positions(lambda game, p: p.kind == COURSE, 1, _core_games())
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


# ---- with squadrons ----

def _time(benchmark, name, seats, positions):
    for seat, (game, player, _) in zip(seats, positions, strict=True):
        seat.begin_game(game.ctx, player)

    def run():
        for seat, (game, player, decision) in zip(seats, positions, strict=True):
            seat.choose(game.observe(player), decision)

    benchmark.pedantic(run, rounds=1, iterations=1)
    check(benchmark, name, per=len(positions))


def test_habit_answer_about_squadrons_speed(benchmark):
    """Mean time of one answer of the habit bot about squadrons (HabitSeat.choose): every one of three games."""
    positions = _positions(lambda game, p: about_squadrons(game.state, p), 1, _squadron_games())
    _time(benchmark, "habit_squadron_answer", [HabitSeat(i) for i in range(len(positions))], positions)


def test_beginner_decision_with_squadrons_speed(benchmark):
    """Mean time of one searched beginner decision in games with squadrons. (The design's bound, at most twice as long
    as without, is about whole test sets: docs/superpowers/notes/2026-12-26-squadrons-measurements.md.)"""
    skip = SearchSeat(0).profile.search.habit_only
    positions = _positions(
        lambda game, p: len(p.options) > 1 and p.kind not in skip and not about_squadrons(game.state, p),
        EVERY_WITH_SQUADRONS, _squadron_games())
    _time(benchmark, "beginner_decision_squadrons", [SearchSeat(i) for i in range(len(positions))], positions)
