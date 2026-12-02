from __future__ import annotations

import pytest

from armada.bots.evaluate import (
    EVALUATOR_WEIGHTS,
    EVALUATORS,
    check_weights,
    earned,
    get_evaluator,
    material,
    material_rating,
)
from armada.bots.profiles import load_profile
from armada.engine.setup import new_game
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
