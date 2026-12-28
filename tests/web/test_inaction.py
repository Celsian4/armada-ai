"""The answers for a player whose time is up: every row of the table, against the decisions of real games."""

from __future__ import annotations

import math
import random
from collections import defaultdict
from dataclasses import replace

import pytest

from armada.data.squadrons import squadron_ids
from armada.engine.game import Game
from armada.engine.setup import new_game
from armada.engine.steps import Chance, Decision, Option
from armada.geometry.overlap import inside_play_area
from armada.geometry.primitives import Pose
from armada.geometry.shapes import PlacedShip
from armada.rules.blocks import (BLOCK_CHOICE, CHANGE_SPEED, CHOOSE_NONE, CREW_PANIC_DAMAGE, CREW_PANIC_DISCARD,
                                 REDIRECT_AMOUNT, REROLL_DICE, SPEND_POINTS)
from armada.rules.compiler import load_ruleset
from armada.rules.flow.activation import DIAL, DIAL_OR_TOKEN, NOT_NOW, USE_COMMAND
from armada.rules.flow.attack import (ATTACK_TARGET, ATTACK_ZONE, CRITICAL_EFFECT, DEFENDING_ZONE, NO_CRITICAL, NO_MORE,
                                      SPEND_ACCURACY, SPEND_DEFENSE_TOKEN)
from armada.rules.flow.command_phase import SET_DIAL
from armada.rules.flow.maneuver import ADD_YAW, COURSE, NO_YAW, move_end
from armada.rules.flow.ship_phase import ACTIVATE_SHIP, PASS
from armada.rules.flow.squadron_activation import ACTIVE_SQUADRON, SQUADRON_ACTION, SQUADRON_MOVE
from armada.rules.flow.squadron_command import COMMAND_SQUADRON
from armada.rules.flow.squadron_overlap import OVERLAPPED_SQUADRON, PLACE_SQUADRON
from armada.rules.flow.squadron_phase import ACTIVATE_SQUADRON
from armada.rules.windows import DONE, USE_EFFECT
from armada.scenarios.scenario import load_scenario
from armada.web.inaction import inaction
from tests.rules.flow.test_raid_tokens import USE_ASSAULT, activating, assaulting
from tests.squadrons import every_card_scenario

COMPILED = load_ruleset("amg-1.6.0")
SCENARIO = load_scenario("core_learn")
GAMES = 20  # games between players who answer at random; between them every kind of decision below comes up
DIAL_AT_TIMEOUT = "squadron"

Asked = tuple[Game, Decision]  # a decision, and the game as it stood when it was asked


@pytest.fixture(scope="module")
def asked() -> dict[str, list[Asked]]:
    """Every decision of ``GAMES`` random games by its kind. The fleet of two goes first in every other game: only
    then has the fleet of one a pass token to spend."""
    found: dict[str, list[Asked]] = defaultdict(list)
    for seed in range(GAMES):
        game = new_game(COMPILED, replace(SCENARIO, first_player=seed % 2), seed, auto_single=False)
        pick = random.Random(seed)
        while (pending := game.current()) is not None:
            if isinstance(pending, Chance):
                game.resolve_chance()
                continue
            found[pending.kind].append((game.clone(), pending))
            game.apply(pick.choice(pending.options).payload)
    return found


def answers(asked: list[Asked]) -> list:
    assert asked, "no game asked this"
    return [inaction(game, decision, DIAL_AT_TIMEOUT) for game, decision in asked]


def payloads(decision: Decision) -> list:
    return [option.payload for option in decision.options]


def test_the_answer_is_always_one_that_is_offered_and_asking_changes_nothing(asked):
    decisions = 0
    for game, decision in (one for some in asked.values() for one in some):
        before = game.state.clone()
        answer = inaction(game, decision, DIAL_AT_TIMEOUT)
        assert answer in payloads(decision), decision
        before.rng = game.state.rng if before.rng.getstate() == game.state.rng.getstate() else None
        assert game.state == before and game.current() is decision
        decisions += 1
    assert decisions > GAMES


@pytest.mark.parametrize("kind, answer", [
    (ATTACK_ZONE, NO_MORE), (SPEND_ACCURACY, DONE), (SPEND_DEFENSE_TOKEN, DONE), (USE_EFFECT, DONE),
    (SPEND_POINTS, DONE), (ADD_YAW, NO_YAW), (CRITICAL_EFFECT, NO_CRITICAL), (USE_COMMAND, NOT_NOW),
    (DIAL_OR_TOKEN, DIAL), (SET_DIAL, DIAL_AT_TIMEOUT), (REDIRECT_AMOUNT, 0),
])
def test_what_can_be_declined_is_declined_and_nothing_is_spent(asked, kind, answer):
    assert set(answers(asked[kind])) == {answer}


def test_the_dial_set_is_the_one_asked_for(asked):
    game, decision = asked[SET_DIAL][0]
    for option in decision.options:
        assert inaction(game, decision, option.payload) == option.payload
    assert inaction(game, decision, "no such command") == decision.options[0].payload


def test_a_ship_is_activated_only_when_no_pass_can_be_spent(asked):
    passed = 0
    for (game, decision), answer in zip(asked[ACTIVATE_SHIP], answers(asked[ACTIVATE_SHIP])):
        if PASS in payloads(decision):
            assert answer == PASS
            passed += 1
        else:
            waiting = [s.uid for s in game.state.ships
                       if s.owner == decision.player and not s.activated and not s.destroyed]
            assert answer == ("ship", min(waiting))  # a fleet's uids are in fleet order
    assert 0 < passed < len(asked[ACTIVATE_SHIP])


def test_the_speed_is_kept(asked):
    speeds = set()
    for (game, decision), answer in zip(asked[CHANGE_SPEED], answers(asked[CHANGE_SPEED])):
        ship = next(s for s in game.state.ships if s.uid == dict(decision.context)["ship"])
        assert answer == ship.speed
        speeds.add((answer, len(decision.options)))
    assert len(speeds) > 1


def test_an_optional_card_choice_is_declined(asked):
    optional = [one for one in asked[BLOCK_CHOICE] if CHOOSE_NONE in payloads(one[1])]
    assert set(answers(optional)) == {CHOOSE_NONE}


def test_crew_panic_costs_the_dial_rather_than_damage(asked):
    game = asked[ACTIVATE_SHIP][0][0].clone()
    _, uid = game.current().options[0].payload
    next(s for s in game.state.ships if s.uid == uid).faceup.append("crew_panic")
    game.apply(("ship", uid))
    decision = game.current()
    assert decision.kind == BLOCK_CHOICE and payloads(decision) == [CREW_PANIC_DAMAGE, CREW_PANIC_DISCARD]
    assert inaction(game, decision, DIAL_AT_TIMEOUT) == CREW_PANIC_DISCARD


def test_anything_else_is_the_first_option(asked):
    must = [one for kind in (ATTACK_TARGET, DEFENDING_ZONE) for one in asked[kind]]
    must += [one for one in asked[BLOCK_CHOICE] if one[1].prompt == "hull_zone"]
    assert max(len(decision.options) for _, decision in must) > 1
    assert answers(must) == [decision.options[0].payload for _, decision in must]


def test_a_kind_it_does_not_know_is_declined_when_that_is_offered(asked):
    game, _ = asked[SET_DIAL][0]
    options = (Option("a", "a"), Option("b", "b"))
    assert inaction(game, Decision(0, "new_kind", "?", options), DIAL_AT_TIMEOUT) == "a"
    for no in (NO_MORE, DONE, PASS, NOT_NOW, NO_CRITICAL):
        assert inaction(game, Decision(0, "new_kind", "?", (*options, Option(no, "no"))), DIAL_AT_TIMEOUT) == no


# ---- squadrons ----

SQUADRON_GAMES = 200  # together they hold every squadron card a hundred times
GAMES_AT_ONCE = 50


def _played_at_random(seed: int, note) -> Game:
    """A game between players who answer at random, half of the squadron cards in it; ``note`` gets every decision."""
    game = new_game(COMPILED, every_card_scenario(seed % 2), seed, auto_single=False)
    pick = random.Random(seed)
    while (pending := game.current()) is not None:
        if isinstance(pending, Chance):
            game.resolve_chance()
            continue
        note(game, pending)
        game.apply(pick.choice(pending.options).payload)
    return game


@pytest.fixture(scope="module")
def flown() -> dict[str, list[Asked]]:
    """Every decision of some of these games by its kind."""
    found: dict[str, list[Asked]] = defaultdict(list)
    for seed in range(GAMES // 2):
        _played_at_random(seed, lambda game, decision: found[decision.kind].append((game.clone(), decision)))
    return found


@pytest.mark.parametrize("first", range(0, SQUADRON_GAMES, GAMES_AT_ONCE))
def test_with_every_squadron_card_the_answer_is_always_one_that_is_offered(first):
    kinds, cards = set(), set()

    def check(game: Game, decision: Decision) -> None:
        assert inaction(game, decision, DIAL_AT_TIMEOUT) in payloads(decision), decision
        kinds.add(decision.kind)

    for seed in range(first, first + GAMES_AT_ONCE):
        cards |= {squadron.card_id for squadron in _played_at_random(seed, check).state.squadrons}
    assert cards == set(squadron_ids())
    assert {ACTIVATE_SQUADRON, SQUADRON_ACTION, SQUADRON_MOVE, COMMAND_SQUADRON, OVERLAPPED_SQUADRON, PLACE_SQUADRON,
            REROLL_DICE, USE_EFFECT} <= kinds


@pytest.mark.parametrize("kind, answer", [
    (COMMAND_SQUADRON, NO_MORE), (SQUADRON_ACTION, DONE), (REROLL_DICE, DONE), (USE_EFFECT, DONE),
    (USE_COMMAND, NOT_NOW), (SPEND_DEFENSE_TOKEN, DONE),
])
def test_what_a_squadron_need_not_do_is_not_done(flown, kind, answer):
    assert set(answers(flown[kind])) == {answer}


def test_no_further_squadron_is_attacked(flown):
    further = [one for one in flown[ATTACK_TARGET] if NO_MORE in payloads(one[1])]
    assert set(answers(further)) == {NO_MORE}


@pytest.mark.parametrize("kind", [ACTIVATE_SQUADRON, OVERLAPPED_SQUADRON])
def test_a_squadron_that_must_be_chosen_is_the_first(flown, kind):
    assert max(len(decision.options) for _, decision in flown[kind]) > 1
    for (_, decision), answer in zip(flown[kind], answers(flown[kind])):
        assert answer == min(payloads(decision)) == decision.options[0].payload


def test_a_squadron_that_is_to_move_stays(flown):
    by_a_keyword = 0
    for (game, decision), answer in zip(flown[SQUADRON_MOVE], answers(flown[SQUADRON_MOVE])):
        uid = dict(decision.context)["squadron"]
        assert decision.open and answer == ("spot", *next(s for s in game.state.squadrons if s.uid == uid).centre)
        by_a_keyword += ACTIVE_SQUADRON not in game.state.bindings  # Cloak's move, at the end of the phase
    assert 0 < by_a_keyword < len(flown[SQUADRON_MOVE])


def test_a_squadron_that_is_to_be_placed_goes_to_the_first_suggested_spot(flown):
    assert all(decision.open for _, decision in flown[PLACE_SQUADRON])
    assert answers(flown[PLACE_SQUADRON]) == [decision.options[0].payload for _, decision in flown[PLACE_SQUADRON]]


def test_an_open_decision_with_no_suggestion_is_told_plainly(flown):
    game, decision = flown[SQUADRON_MOVE][0]
    with pytest.raises(ValueError, match="squadron_move"):
        inaction(game, replace(decision, options=()), DIAL_AT_TIMEOUT)


def test_assault_is_not_used_and_once_it_is_the_first_answers_are_legal():
    game, decision = assaulting("hit", "hit")
    assert inaction(game, decision, DIAL_AT_TIMEOUT) == DONE
    game.apply(USE_ASSAULT)
    for kind in (BLOCK_CHOICE, "raid_command"):
        asked = game.current()
        assert asked.kind == kind and inaction(game, asked, DIAL_AT_TIMEOUT) == asked.options[0].payload
        game.apply(asked.options[0].payload)


def test_raid_tokens_stay():
    game = activating("repair", ("repair",), tokens=("repair",))
    asked = game.current()
    assert asked.kind == "clear_raid_tokens" and len(asked.options) > 1
    assert inaction(game, asked, DIAL_AT_TIMEOUT) == DONE


# ---- courses ----

def _course(asked, x_from_edge: float, heading_deg: float) -> tuple[Game, Decision, int]:
    """A decision for a course at speed 2 with straight ahead on offer, the ship moved to ``x_from_edge`` mm from the
    table's right edge, halfway up it, heading ``heading_deg`` (0 is straight at that edge); every other ship is out
    of its way. Then the ship's uid."""
    game, decision = next((g, d) for g, d in asked[COURSE]
                          if ("course", (0, 0), "left") in payloads(d) and len(d.options) > 2)
    game = game.clone()
    uid = dict(decision.context)["ship"]
    area = game.ctx.play_area
    for n, ship in enumerate(game.state.ships):
        ship.pose = Pose(100.0, 100.0 + 200.0 * n, 0.0)
        if ship.uid == uid:
            ship.pose = Pose(area.width_mm - x_from_edge, area.depth_mm / 2, math.radians(heading_deg))
    return game, decision, uid


def _stays(game: Game, uid: int, payload) -> bool:
    ship = next(s for s in game.state.ships if s.uid == uid)
    pose, _ = move_end(game.state, game.ctx, ship, payload[1], payload[2])
    return inside_play_area(PlacedShip(game.ctx.shapes[ship.card_id], pose), game.ctx.play_area,
                            game.ctx.measurements.epsilon_mm)


def _clicks(payload) -> int:
    return sum(abs(click) for click in payload[1])


def test_a_ship_with_room_goes_straight(asked):
    game, decision, _ = _course(asked, 450.0, 0.0)
    assert inaction(game, decision, DIAL_AT_TIMEOUT) == ("course", (0, 0), "left")


def test_a_ship_about_to_leave_the_table_bends_as_little_as_keeps_it_on(asked):
    game, decision, uid = _course(asked, 60.0, 75.0)
    assert not _stays(game, uid, ("course", (0, 0), "left"))
    answer = inaction(game, decision, DIAL_AT_TIMEOUT)
    assert answer in payloads(decision) and _stays(game, uid, answer) and _clicks(answer) > 0
    assert not any(_stays(game, uid, other) for other in payloads(decision) if _clicks(other) < _clicks(answer))
    game.apply(answer)
    while isinstance(game.current(), Chance):
        game.resolve_chance()
    assert not next(s for s in game.state.ships if s.uid == uid).destroyed


def test_a_ship_nothing_can_save_goes_straight(asked):
    game, decision, uid = _course(asked, 45.0, 0.0)
    assert not any(_stays(game, uid, payload) for payload in payloads(decision))
    assert inaction(game, decision, DIAL_AT_TIMEOUT) == ("course", (0, 0), "left")


def test_a_ship_at_speed_0_stays_where_it_is(asked):
    still = [one for one in asked[COURSE] if payloads(one[1]) == [("course", (), None)]]
    assert set(answers(still)) == {("course", (), None)}
