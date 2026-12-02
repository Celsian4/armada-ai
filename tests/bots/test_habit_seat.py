"""The habit seat plays whole games, reproducibly, from its observation alone."""

from __future__ import annotations

import random

import pytest

from armada.bots.seats import HabitSeat, habit_seat
from armada.data.config import PlayArea, load_measurements
from armada.scenarios.random_scenario import random_scenario
from armada.scenarios.scenario import load_scenario
from armada.seats.random_seat import RandomSeat
from armada.seats.runner import main, play

RS = "amg-1.6.0"
BASE = load_scenario("core_learn")
FLEETS = tuple(tuple(p.card_id for p in f) for f in BASE.fleets)
KINDS = tuple(o[0] for o in BASE.obstacles)
PA = PlayArea.from_preset(load_measurements(), "core")


@pytest.mark.parametrize("seed", range(5))
@pytest.mark.parametrize("habit_first", (True, False))
def test_habit_vs_random_completes(seed, habit_first):
    habit, rand = habit_seat(seed=seed, player=0 if habit_first else 1), RandomSeat(seed + 100)
    record = play(RS, "core_learn", [habit, rand] if habit_first else [rand, habit], seed)
    assert record.result.winner in (0, 1)


@pytest.mark.parametrize("seed", range(5))
def test_habit_on_random_scenarios(seed):
    scenario = random_scenario(RS, FLEETS, PA, random.Random(seed), KINDS)
    record = play(RS, scenario, [HabitSeat(seed), HabitSeat(seed + 1)], seed)
    assert record.result.winner in (0, 1)


def test_habit_games_reproducible():
    def answers(seed):
        return play(RS, "core_learn", [HabitSeat(seed), RandomSeat(seed + 100)], seed).answers

    for seed in range(3):
        assert answers(seed) == answers(seed)


def test_choose_before_begin_game_raises():
    with pytest.raises(RuntimeError, match="begin_game was not called"):
        HabitSeat(0).choose(None, None)


def test_runner_cli_accepts_habit():
    assert main(["--seats", "habit", "random", "--seed", "0"]) == 0


def test_habit_seat_style_changes_habits():
    from armada.bots.profiles import load_habits
    from armada.bots.styles import styled_habits

    assert HabitSeat(0, style="neutral").cfg == load_habits() == HabitSeat(0).cfg
    assert habit_seat(seed=0, player=0, style="aggressive").cfg == styled_habits("aggressive")
