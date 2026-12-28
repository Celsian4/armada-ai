"""The habit seat plays whole games, reproducibly, from its observation alone."""

from __future__ import annotations

import random
from dataclasses import replace

import pytest

from armada.bots.profiles import load_habits
from armada.bots.seats import HabitSeat, habit_seat
from armada.bots.squadron_habits import about_squadrons
from armada.data.config import PlayArea, load_measurements
from armada.engine.observation import observe
from armada.engine.setup import new_game
from armada.engine.steps import Chance
from armada.rules.compiler import load_ruleset
from armada.scenarios.random_scenario import random_scenario
from armada.scenarios.scenario import load_scenario
from armada.seats.random_seat import RandomSeat
from armada.seats.registry import make_seat
from armada.seats.runner import main, play
from armada.web.config import load_web_config
from tests.bots.placed_ships import ONE_COURSE, leaves_the_table, near_the_edge, no_way_out
from tests.squadrons import squadron_scenario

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


def test_habit_seat_takes_no_play_style():
    with pytest.raises(TypeError, match="style"):
        habit_seat(seed=0, player=0, style="aggressive")
    with pytest.raises(TypeError, match="style"):
        HabitSeat(0, style="aggressive")


def _choice(seat, g, d):
    seat.begin_game(g.ctx, d.player)
    return seat.choose(observe(g, d.player), d)


def test_habit_seat_avoids_the_course_that_dooms_the_ship(ruleset):
    g, d = near_the_edge(ruleset, ONE_COURSE)
    unfiltered = HabitSeat(0, replace(load_habits(), table_safety_enabled=False))
    assert leaves_the_table(g, _choice(unfiltered, g, d))
    seat = HabitSeat(0)
    assert not leaves_the_table(g, _choice(seat, g, d))
    assert seat.forced_losses == 0


def test_habit_seat_counts_forced_losses_per_game(ruleset):
    g, d = no_way_out(ruleset)
    seat = HabitSeat(0)
    seat.begin_game(g.ctx, d.player)
    for count in (1, 2):
        assert seat.choose(observe(g, d.player), d) in {o.payload for o in d.options}
        assert seat.forced_losses == count
    seat.begin_game(g.ctx, d.player)
    assert seat.forced_losses == 0


# ---- the yardstick for squadrons: the habits with squadron decisions at random ----

RANDOM_SQUADRONS = "habit_random_squadrons"


def test_the_yardstick_seat_is_registered_and_labelled_but_not_offered():
    seat = make_seat(RANDOM_SQUADRONS, 3, 1)
    assert isinstance(seat, HabitSeat) and seat.cfg == load_habits()
    web = load_web_config()
    assert web.bot_labels[RANDOM_SQUADRONS]
    assert RANDOM_SQUADRONS not in web.bots_offered


def test_only_its_squadron_decisions_are_random():
    """Asked the same as the habit bot in every decision of a game: about squadrons it answers now this now that,
    everything else as the habits do."""
    game = new_game(load_ruleset(RS), squadron_scenario(), 0)
    habit, seat = HabitSeat(0), make_seat(RANDOM_SQUADRONS, 0, 0)
    habit.begin_game(game.ctx, 0), seat.begin_game(game.ctx, 0)
    differ, same = set(), set()
    while (d := game.current()) is not None:
        if isinstance(d, Chance):
            game.resolve_chance()
            continue
        obs = game.observe(d.player)
        answer, other = habit.choose(obs, d), seat.choose(obs, d)
        assert other in [o.payload for o in d.options]
        if about_squadrons(obs, d):
            (same if other == answer else differ).add(d.kind)
        else:
            assert other == answer, d
        game.apply(answer)
    assert "squadron_move" in differ and "activate_squadron" in differ | same


def test_without_squadrons_it_plays_as_the_habit_bot():
    def answers(seat):
        return play(RS, "core_learn", [seat, RandomSeat(100)], 0).answers

    assert answers(make_seat(RANDOM_SQUADRONS, 0, 0)) == answers(make_seat("habit", 0, 0))
