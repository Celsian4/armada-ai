import pytest

from armada.data.config import UnconfirmedMeasurementWarning
from armada.rulesets.data import damage_deck_spec, dice_spec, game_rules, scoring_spec
from armada.rulesets.loader import load_raw_ruleset

BASE = "amg-1.6.0"


@pytest.fixture(scope="module")
def raw():
    return load_raw_ruleset(BASE)


def test_base_loads(raw):
    g = game_rules(raw)
    assert (g.rounds, g.attacks_per_activation) == (6, 2)
    assert g.max_command_tokens == "command"
    assert g.size_classes == ("small", "medium", "large")
    assert raw.flow[0] == "round.standard"
    s = scoring_spec(raw)
    assert s.tie_winner == "second_player"
    assert s.mov_table == ()


def test_dice_have_eight_faces_each(raw):
    with pytest.warns(UnconfirmedMeasurementWarning):
        spec = dice_spec(raw)
    assert set(spec.dice) == {"red", "blue", "black"}
    assert all(len(d.faces) == 8 for d in spec.dice.values())
    assert spec.dice["black"].max_range == "close"
    assert spec.dice["blue"].max_range == "medium"
    assert spec.dice["red"].max_range == "long"
    assert spec.dice["red"].faces == tuple(sorted(spec.dice["red"].faces))


def test_dice_warn_unconfirmed(raw):
    with pytest.warns(UnconfirmedMeasurementWarning):
        dice_spec(raw)


def test_icon_counts(raw):
    with pytest.warns(UnconfirmedMeasurementWarning):
        icons = dice_spec(raw).icons
    assert icons["hit_crit"] == {"hit": 1, "crit": 1, "accuracy": 0}
    assert icons["hit_hit"]["hit"] == 2
    assert icons["blank"] == {"hit": 0, "crit": 0, "accuracy": 0}


def test_damage_deck_52_cards_22_types(raw):
    cards = damage_deck_spec(raw).cards
    assert len(cards) == 52
    assert len(set(cards)) == 22
    assert "blinded_gunners" in cards


def test_damage_deck_is_shared_and_pass_token_reduction_is_data(raw):
    assert damage_deck_spec(raw).shared is True
    assert game_rules(raw).first_player_pass_token_reduction == raw.data["game"]["first_player_pass_token_reduction"]
