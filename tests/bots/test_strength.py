"""The arena, and strength checks between seat kinds over fixed seeds (thresholds in data/strength.toml)."""

from __future__ import annotations

import tomllib
from pathlib import Path

import pytest

from armada.bots.arena import arena, main

with (Path(__file__).parent / "data" / "strength.toml").open("rb") as f:
    STRENGTH = tomllib.load(f)


def test_arena_counts_games():
    result = arena("random", "random", games=2, seed=0)
    assert sum(result.wins) == 2
    assert result.games == 2


def test_arena_reproducible():
    assert arena("random", "random", games=2, seed=3) == arena("random", "random", games=2, seed=3)


def test_arena_unknown_seat_kind_raises():
    with pytest.raises(ValueError, match="unknown seat kind"):
        arena("nobody", "random", games=1, seed=0)


def test_arena_cli(capsys):
    assert main(["random", "random", "--games", "2", "--seed", "0"]) == 0
    assert "random vs random" in capsys.readouterr().out


@pytest.mark.slow
def test_habit_beats_random():
    t = STRENGTH["habit_vs_random"]
    result = arena("habit", "random", games=t["games"], seed=t["seed"])
    assert result.wins[0] / result.games >= t["min_win_rate"], result


@pytest.mark.slow
def test_beginner_beats_random():
    t = STRENGTH["beginner_vs_random"]
    result = arena("beginner", "random", games=t["games"], seed=t["seed"])
    assert result.wins[0] / result.games >= t["min_win_rate"], result


@pytest.mark.slow
def test_beginner_matches_habit():
    t = STRENGTH["beginner_vs_habit"]
    result = arena("beginner", "habit", games=t["games"], seed=t["seed"])
    assert result.mean_margin_a >= t["min_mean_margin"], result
