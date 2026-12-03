from __future__ import annotations

import math

import pytest

from armada.bots.escape import Escape, escape_level
from armada.bots.evaluate import (
    EVALUATOR_WEIGHTS,
    EVALUATORS,
    check_weights,
    earned,
    get_evaluator,
    material,
    material_rating,
    threat,
)
from armada.bots.habits import die_expected_damage
from armada.bots.ismcts import _reward
from armada.bots.profiles import load_profile
from armada.engine.setup import new_game
from armada.geometry.primitives import Pose
from armada.scenarios.scenario import load_scenario

W = load_profile("beginner").search.weights
COMMAND = load_profile("beginner").habits.escape_command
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


def test_registry(game):
    assert EVALUATORS["material"] is material_rating
    assert get_evaluator("material") is material_rating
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


def _place(g, ship, gap_mm, speed, level):
    """Put ``ship`` heading +x with its nose ``gap_mm`` short of the +x edge, at ``speed``; check it grades ``level``."""
    ctx = g.ctx
    x = ctx.play_area.width_mm - gap_mm - ctx.shapes[ship.card_id].length_mm / 2
    ship.pose = ship.pose._replace(x=x, y=ctx.play_area.depth_mm / 2, heading=0.0)
    ship.speed = speed
    assert escape_level(ctx, ship, COMMAND) is level


def _trapped(g, owner):
    ship = _ship(g, owner)
    _place(g, ship, 10.0, max(g.ctx.cards[ship.card_id].speed_chart), Escape.TRAPPED)
    return ship


def _needs_navigate(g, owner):
    ship = _ship(g, owner)
    _place(g, ship, 200.0, max(g.ctx.cards[ship.card_id].speed_chart),
           Escape.NEEDS_NAVIGATE)
    return ship


def _with(weights, **kw):
    return {**weights, **kw}


def test_trapped_ship_costs_its_owner(game):
    g = game.clone()
    ship = _trapped(g, 0)
    off, on = _with(W, trapped=0.0, needs_navigate=0.0), _with(W, needs_navigate=0.0)
    cost = W["trapped"] * _pts(g, ship)
    assert cost > 0
    assert earned(g, on, escape_command=COMMAND)[0] == pytest.approx(earned(g, off, escape_command=COMMAND)[0])
    assert earned(g, on, escape_command=COMMAND)[1] - earned(g, off, escape_command=COMMAND)[1] == pytest.approx(cost)
    assert material(g, 0, off, escape_command=COMMAND) - material(g, 0, on, escape_command=COMMAND) == pytest.approx(cost)
    assert material(g, 1, on, escape_command=COMMAND) - material(g, 1, off, escape_command=COMMAND) == pytest.approx(cost)
    assert earned(g, on)[0] == earned(g, off)[0]  # no command: the escape terms are skipped


@pytest.mark.parametrize("aggression", [-1.0, 0.0, 0.5])
def test_own_trapped_ship_lowers_reward_at_any_aggression(game, aggression):
    g = game.clone()
    _trapped(g, 0)
    off, on = _with(W, trapped=0.0, needs_navigate=0.0), _with(W, needs_navigate=0.0)
    diff_off, total_off = material_rating(g, 0, off, escape_command=COMMAND)
    diff_on, total_on = material_rating(g, 0, on, escape_command=COMMAND)
    assert _reward(diff_on, total_on, aggression) < _reward(diff_off, total_off, aggression)


def test_needs_navigate_penalty_skipped_with_navigate_ready(game):
    g = game.clone()
    ship = _needs_navigate(g, 1)
    off, on = _with(W, trapped=0.0, needs_navigate=0.0), _with(W, trapped=0.0)
    cost = W["needs_navigate"] * _pts(g, ship)
    assert cost > 0
    assert earned(g, on, escape_command=COMMAND)[0] - earned(g, off, escape_command=COMMAND)[0] == pytest.approx(cost)
    ship.command_tokens.append(COMMAND)
    assert earned(g, off, escape_command=COMMAND) == pytest.approx(earned(g, on, escape_command=COMMAND))


def test_destroyed_ship_has_no_escape_penalty(game):
    g = game.clone()
    ship = _trapped(g, 0)
    ship.destroyed = True
    off = _with(W, trapped=0.0, needs_navigate=0.0)
    assert earned(g, W, escape_command=COMMAND) == earned(g, off, escape_command=COMMAND)
    assert material(g, 0, W, escape_command=COMMAND) == material(g, 0, off, escape_command=COMMAND)


def test_zero_escape_weights_match_old_values(game):
    g = game.clone()
    _trapped(g, 0)
    _needs_navigate(g, 1)
    off = _with(W, trapped=0.0, needs_navigate=0.0)
    assert material_rating(g, 0, off, escape_command=COMMAND) == material_rating(g, 0, off)
    assert material_rating(g, 0, off)[0] == pytest.approx(material(g, 0, off))
    assert material_rating(g, 0, W)[0] != material_rating(g, 0, W, escape_command=COMMAND)[0]


def test_evaluator_declares_escape_weights():
    assert EVALUATOR_WEIGHTS["material"][-2:] == ("trapped", "needs_navigate")
