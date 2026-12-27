from __future__ import annotations

import math
import random

import pytest

from armada.bots.evaluate import (
    EVALUATOR_WEIGHTS,
    EVALUATORS,
    check_weights,
    earned,
    get_evaluator,
    material,
    material_capped_rating,
    material_rating,
    threat,
)
from armada.bots.habits import die_expected_damage, habit_choice
from armada.bots.profiles import load_habits, load_profile
from armada.engine.setup import new_game
from armada.engine.steps import Chance
from armada.geometry.primitives import Pose
from armada.scenarios.scenario import load_scenario

W = load_profile("beginner").search.weights
SEED = 3


@pytest.fixture
def game(ruleset):
    return new_game(ruleset, load_scenario("core_learn"), SEED)


def _ship(g, owner):
    return next(s for s in g.state.ships if s.owner == owner)


def _pts(g, ship):
    return g.ctx.cards[ship.card_id].points


def test_start_is_even(game):
    assert material(game, 0, W) == pytest.approx(0.0)
    assert material(game, 1, W) == pytest.approx(0.0)


def test_damage_helps_the_attacker_and_is_zero_sum(game):
    g = game.clone()
    enemy = _ship(g, 1)
    card = g.ctx.cards[enemy.card_id]
    enemy.facedown.append("c1")
    enemy.faceup.append("c2")
    expected = W["damage"] * card.points * 2 / card.hull
    assert material(g, 0, W) == pytest.approx(expected)
    assert material(g, 1, W) == pytest.approx(-expected)
    assert material(game, 0, W) == pytest.approx(0.0)  # the original is untouched


def test_shield_loss_counts(game):
    g = game.clone()
    own = _ship(g, 0)
    zone = min(own.shields)
    own.shields[zone] -= 1
    assert material(g, 0, W) == pytest.approx(-W["shields"])
    assert material(g, 1, W) == pytest.approx(W["shields"])


def test_destroyed_ship_scores_its_points_instead_of_damage(game):
    g = game.clone()
    enemy = _ship(g, 1)
    card = g.ctx.cards[enemy.card_id]
    enemy.facedown.extend(f"c{i}" for i in range(card.hull))
    before = material(g, 0, W)
    assert before == pytest.approx(W["damage"] * card.points)
    enemy.destroyed = True
    assert material(g, 0, W) == pytest.approx(card.points)
    assert material(g, 0, W) - before == pytest.approx(card.points - W["damage"] * card.points)


def test_rating_is_old_material_and_earned_total(game):
    g = game.clone()
    enemy, own = _ship(g, 1), _ship(g, 0)
    enemy.facedown.append("c1")
    own.shields[min(own.shields)] -= 1
    e = earned(g, W)
    assert e[0] - e[1] == pytest.approx(material(g, 0, W))
    for p in (0, 1):
        assert material_rating(g, p, W) == (material(g, p, W), e[0] + e[1])  # the old difference, to the last bit
    card = g.ctx.cards[enemy.card_id]
    assert e[0] == pytest.approx(W["damage"] * card.points / card.hull)  # player 0 earns from the enemy's damage
    assert e[1] == pytest.approx(W["shields"])  # player 1 earns from player 0's shield loss


def _face_off(g, gap_mm):
    """Player 0's ship faces player 1's first ship ``gap_mm`` ahead (centre to centre); the other enemy goes far
    away, behind player 0."""
    own = _ship(g, 0)
    enemies = [s for s in g.state.ships if s.owner == 1]
    x, y, heading = own.pose
    enemies[0].pose = Pose(x + gap_mm * math.cos(heading), y + gap_mm * math.sin(heading), heading + math.pi)
    for far in enemies[1:]:
        far.destroyed = True
    return own, enemies[0]


def test_threat_is_zero_out_of_range(game):
    assert threat(game) == (0.0, 0.0)  # the fleets deploy beyond long range


def test_threat_counts_expected_damage_on_an_enemy_in_range(game):
    g = game.clone()
    own, enemy = _face_off(g, 250.0)
    t0, t1 = threat(g)
    card, target = g.ctx.cards[own.card_id], g.ctx.cards[enemy.card_id]
    front = sum(n * die_expected_damage(g.ctx, c) for c, n in zip(("red", "blue", "black"), card.battery["front"]))
    assert t0 > 0 and t1 > 0
    assert t0 <= 2 * front * target.points / target.hull  # at most two attacks, each at most the full front battery
    assert threat(game) == (0.0, 0.0)  # the original is untouched


def test_threat_weight_adds_to_earned_and_difference(game):
    g = game.clone()
    _face_off(g, 250.0)
    t0, t1 = threat(g)
    w = {**W, "threat": 2.0}
    plain = {**W, "threat": 0.0}
    assert earned(g, w)[0] - earned(g, plain)[0] == pytest.approx(2.0 * t0)
    assert earned(g, w)[1] - earned(g, plain)[1] == pytest.approx(2.0 * t1)
    assert material(g, 0, w) - material(g, 0, plain) == pytest.approx(2.0 * (t0 - t1))
    e = earned(g, w)
    assert material_rating(g, 0, w) == (pytest.approx(e[0] - e[1]), pytest.approx(e[0] + e[1]))


def _mid_game(ruleset, seed, round_):
    """A learning game played by the habits to the first course decision of ``round_``."""
    g = new_game(ruleset, load_scenario("core_learn"), seed)
    habits, rng = load_habits(), random.Random(seed)
    while (d := g.current()) is not None:
        if isinstance(d, Chance):
            g.resolve_chance()
        elif d.kind == "course" and g.state.round == round_:
            return g
        else:
            g.apply(habit_choice(g, d, habits, rng))
    raise AssertionError("the game ended first")


# (seed, round): threat, and material_rating for player 0, as they were before the capped variant existed (2026-12-26).
BEFORE_THE_CAP = {
    (0, 3): ((76.05, 55.78125), (51.037499999999994, 276.6625)),
    (1, 4): ((67.8, 55.78125), (5.187499999999993, 359.3125)),
    (2, 5): ((42.75, 31.875), (35.725, 316.475)),
    (3, 4): ((51.3, 39.84375), (23.662499999999994, 271.5375)),
    (5, 3): ((24.75, 55.78125), (-61.1875, 184.6875)),
    (7, 5): ((42.75, 31.875), (47.725, 285.475)),
}


@pytest.mark.parametrize("at", BEFORE_THE_CAP)
def test_material_is_unchanged_by_the_capped_variant(ruleset, at):
    g = _mid_game(ruleset, *at)
    assert (threat(g), material_rating(g, 0, W)) == BEFORE_THE_CAP[at]


def test_capped_threat_equals_threat_against_healthy_targets(game):
    g = game.clone()
    _face_off(g, 250.0)
    assert min(threat(g)) > 0
    assert threat(g, capped=True) == threat(g)
    for p in (0, 1):
        assert material_capped_rating(g, p, W) == material_rating(g, p, W)


def test_capped_threat_counts_no_more_than_hull_and_shields_left(game):
    g = game.clone()
    own, enemy = _face_off(g, 250.0)
    card = g.ctx.cards[enemy.card_id]
    plain = threat(g)
    enemy.facedown = ["c"] * (card.hull - 1)
    enemy.shields = {zone: 0 for zone in enemy.shields}
    per_hull = card.points / card.hull
    assert plain[0] > per_hull
    assert threat(g, capped=True)[0] == pytest.approx(per_hull)  # one attack reaches it, with one hull point left
    enemy.shields = {zone: 1 for zone in enemy.shields}
    assert threat(g, capped=True)[0] == pytest.approx(min(2 * per_hull, plain[0]))
    assert threat(g) == plain  # without the cap neither hull nor shields count
    assert threat(g, capped=True)[1] == plain[1]


def test_registry(game):
    assert EVALUATORS["material"] is material_rating
    assert get_evaluator("material") is material_rating
    assert get_evaluator("material_capped") is material_capped_rating
    with pytest.raises(ValueError, match="material"):
        get_evaluator("nope")


def test_every_evaluator_declares_its_weights():
    assert set(EVALUATOR_WEIGHTS) == set(EVALUATORS)
    for name in EVALUATORS:
        check_weights(name, {k: 1.0 for k in EVALUATOR_WEIGHTS[name]})


def test_check_weights_names_missing_and_unknown_keys():
    keys = EVALUATOR_WEIGHTS["material"]
    with pytest.raises(ValueError, match=f"missing.*{keys[0]}"):
        check_weights("material", {k: 1.0 for k in keys[1:]})
    with pytest.raises(ValueError, match="unknown.*bogus"):
        check_weights("material", {**{k: 1.0 for k in keys}, "bogus": 1.0})
