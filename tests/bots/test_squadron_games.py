"""Every bot plays whole games with squadrons, on fleets that hold every squadron card between them. Squadrons fight in
each, and its record replays exactly."""

from __future__ import annotations

from dataclasses import replace

import pytest

from armada.bots.planner import PlannerSeat
from armada.bots.profiles import load_planner_profile, load_profile
from armada.bots.seats import HabitSeat, SearchSeat
from armada.data.squadrons import squadron_ids
from armada.engine.records import GameRecord, replay
from armada.rules.flow.squadron_activation import ATTACK
from armada.seats.runner import play
from tests.bots.conftest import RULESET
from tests.squadrons import every_card_scenario, squadron_scenario

# The bots' budgets here, so that whole games stay quick. The games marked slow have the profiles' own.
TEST_ITERATIONS = 4  # of the beginner's search
TEST_COURSES = 12  # that the planners try in one decision, besides the habits' choice
TEST_NODES = 300  # of the planners' table check
SCENARIOS = {"learning": squadron_scenario(), "cards-0": every_card_scenario(0), "cards-1": every_card_scenario(1)}


def seat_of(name, seed, full=False):
    """A bot of level ``name``; the planners without their clock, so that a game does not depend on the machine."""
    if name == "habit":
        return HabitSeat(seed)
    if name == "beginner":
        profile = load_profile(name)
        iterations = profile.search.iterations if full else TEST_ITERATIONS
        return SearchSeat(seed, replace(profile, search=replace(profile.search, iterations=iterations)))
    profile = load_planner_profile(name)
    profile = replace(profile, planner=replace(profile.planner, time_cap_s=None))
    if not full:
        profile = replace(profile, planner=replace(profile.planner, course_cap=TEST_COURSES),
                          habits=replace(profile.habits, table_safety_node_budget=TEST_NODES))
    return PlannerSeat(seed, profile)


def play_and_replay(name, scenario, full=False, seed=0):
    record = play(RULESET, SCENARIOS[scenario], [seat_of(name, seed, full), seat_of(name, seed + 1, full)], seed)
    again = replay(GameRecord.from_json(record.to_json()), SCENARIOS[scenario])
    assert again.is_over() and again.result() == record.result
    return again


def assert_squadrons_fought(game):
    """Some squadron attacked, by the answers of the game, or lost hull."""
    g = game.state
    damaged = any(s.hull < game.ctx.squadron_cards[s.card_id].hull for s in g.squadrons)
    assert (ATTACK,) in g.history or damaged


def test_the_fleets_hold_every_squadron_card():
    cards = [s.card_id for name in ("cards-0", "cards-1") for side in SCENARIOS[name].squadrons for s in side]
    assert sorted(cards) == squadron_ids()


@pytest.mark.parametrize("scenario", SCENARIOS)
@pytest.mark.parametrize("name", ("habit", "beginner", "medium", "hard"))
def test_a_bot_plays_a_game_with_squadrons_to_its_end(name, scenario):
    assert_squadrons_fought(play_and_replay(name, scenario))


@pytest.mark.slow
@pytest.mark.parametrize("name", ("beginner", "medium", "hard"))
def test_a_bot_plays_a_game_with_squadrons_on_its_full_budget(name):
    assert_squadrons_fought(play_and_replay(name, "cards-0", full=True))
