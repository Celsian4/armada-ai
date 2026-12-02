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
    with pytest.raises(ValueError, match="unknown seat"):
        arena("nobody", "random", games=1, seed=0)


@pytest.mark.parametrize("bad", ["human", "beginner@nope", "random@passive"])
def test_arena_rejects_unplayable_seats(bad):
    with pytest.raises(ValueError):
        arena(bad, "random", games=1, seed=0)


def test_arena_cli_accepts_styled_names(capsys):
    assert main(["habit@aggressive", "habit", "--games", "1", "--seed", "0"]) == 0
    assert "habit@aggressive vs habit" in capsys.readouterr().out


def test_arena_cli_rejects_human(capsys):
    with pytest.raises(SystemExit):
        main(["human", "habit", "--games", "1"])
    assert "display" in capsys.readouterr().err


def test_arena_neutral_style_equals_plain():
    assert arena("habit@neutral", "random", 2, 0).wins == arena("habit", "random", 2, 0).wins
    assert arena("habit@neutral", "random", 2, 0).mean_margin_a == arena("habit", "random", 2, 0).mean_margin_a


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
