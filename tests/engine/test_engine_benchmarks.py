"""Engine speed benchmarks. Run with: pytest tests/engine/test_engine_benchmarks.py --benchmark-only

Set ARMADA_ENFORCE_BENCH=1 to fail when slower than target x tolerance (targets: armada/data/benchmark_targets.toml).
"""

import os
import random
import tomllib

import pytest

from armada.data.config import DATA_DIR, PlayArea, load_measurements
from armada.engine.setup import new_game
from armada.engine.steps import Chance
from armada.rules.compiler import load_ruleset
from armada.scenarios.random_scenario import random_scenario
from armada.scenarios.scenario import load_scenario
from armada.seats.random_seat import RandomSeat

RS = "amg-1.6.0"
BASE = load_scenario("core_learn")
FLEETS = tuple(tuple(p.card_id for p in f) for f in BASE.fleets)
KINDS = tuple(o[0] for o in BASE.obstacles)
PA = PlayArea.from_preset(load_measurements(), "core")

with (DATA_DIR / "benchmark_targets.toml").open("rb") as f:
    TARGETS = tomllib.load(f)


def check(benchmark, name, per=1):
    if os.environ.get("ARMADA_ENFORCE_BENCH") != "1" or benchmark.stats is None:
        return
    mean_us = benchmark.stats.stats.mean * 1e6 / per
    assert mean_us <= TARGETS["targets_us"][name] * TARGETS["tolerance"], f"{name}: {mean_us:.1f} us"


def _new(seed):
    s = random_scenario(RS, FLEETS, PA, random.Random(seed), KINDS)
    return new_game(load_ruleset(RS, features={"damage_effects": False}), s, seed)


def _play(g, seed):
    """Play to the end with random seats; returns the number of answers given."""
    seats = (RandomSeat(seed), RandomSeat(seed + 1))
    n = 0
    while (p := g.current()) is not None:
        if isinstance(p, Chance):
            g.resolve_chance()
        else:
            g.apply(seats[p.player].choose(g.observe(p.player), p))
        n += 1
    return n


def _midgame(seed=0, answers=40):
    g = _new(seed)
    seats = (RandomSeat(seed), RandomSeat(seed + 1))
    for _ in range(answers):
        p = g.current()
        if p is None:
            break
        if isinstance(p, Chance):
            g.resolve_chance()
        else:
            g.apply(seats[p.player].choose(g.observe(p.player), p))
    return g


def test_bench_game_clone(benchmark):
    g = _midgame(answers=40)
    assert g.current() is not None  # a genuine mid-game state, not a finished game
    benchmark(g.clone)
    check(benchmark, "game_clone")


def test_bench_decision(benchmark):
    """One answered decision or chance (including the seat's choice and the observation it sees)."""
    base = _midgame(answers=20)
    n = 30

    def run():
        g = base.clone()
        seats = (RandomSeat(1), RandomSeat(2))
        done = 0
        while done < n and (p := g.current()) is not None:
            if isinstance(p, Chance):
                g.resolve_chance()
            else:
                g.apply(seats[p.player].choose(g.observe(p.player), p))
            done += 1
        return done

    assert run() == n
    benchmark(run)
    check(benchmark, "decision", per=n)


def test_bench_random_game(benchmark):
    def run():
        g = _new(0)
        _play(g, 0)

    benchmark.pedantic(run, rounds=5, iterations=1)
    check(benchmark, "random_game")
