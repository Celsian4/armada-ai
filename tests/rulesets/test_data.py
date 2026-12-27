import copy
import dataclasses
import warnings

import pytest

from armada.data.config import UnconfirmedMeasurementWarning
from armada.rulesets.data import AttackKind, damage_deck_spec, dice_spec, game_rules, scoring_spec
from armada.rulesets.loader import RulesetError, load_raw_ruleset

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


# ---- bad data fails with a RulesetError naming the file and field ----

def _with(raw, table, **changes):
    """``raw`` with ``changes`` applied to data table ``table`` (a value of ``DROP`` removes the key)."""
    data = copy.deepcopy(raw.data)
    for key, value in changes.items():
        if value is DROP:
            data[table].pop(key)
        else:
            data[table][key] = value
    return dataclasses.replace(raw, data=data)


DROP = object()


@pytest.mark.parametrize(("table", "changes", "file", "field"), [
    ("game", {"rounds": DROP}, "game.toml", "rounds"),
    ("game", {"rounds": "six"}, "game.toml", "rounds"),
    ("game", {"rounds": True}, "game.toml", "rounds"),
    ("game", {"hull_zones": "front"}, "game.toml", "hull_zones"),
    ("game", {"size_classes": [1, 2]}, "game.toml", "size_classes"),
    ("game", {"commands": DROP}, "game.toml", "commands"),
    ("dice", {"icons": DROP}, "dice.toml", "icons"),
    ("dice", {"color": {"red": {"faces": {"hit": "x"}, "max_range": "long"}}}, "dice.toml", "faces"),
    ("dice", {"color": {"red": {"faces": {"hit": 8}}}}, "dice.toml", "max_range"),
    ("dice", {"icons": {"hit": {"hit": "one"}}}, "dice.toml", "icons"),
    ("damage_deck", {"source": DROP}, "damage_deck.toml", "source"),
    ("scoring", {"tie_winner": DROP}, "scoring.toml", "tie_winner"),
    ("scoring", {"mov_cap": "lots"}, "scoring.toml", "mov_cap"),
    ("scoring", {"mov_table": [[0, "x", 1, 1]], "mov_cap": 1}, "scoring.toml", "mov_table"),
])
def test_bad_data_raises_ruleset_error(raw, table, changes, file, field):
    build = {"game": game_rules, "dice": dice_spec, "damage_deck": damage_deck_spec, "scoring": scoring_spec}[table]
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UnconfirmedMeasurementWarning)
        with pytest.raises(RulesetError) as e:
            build(_with(raw, table, **changes))
    assert (e.value.file, e.value.field) == (file, field), str(e.value)


def test_damage_deck_entries_checked(raw, tmp_path):
    bad = tmp_path / "deck.json"
    bad.write_text('[{"title": "Blinded Gunners"}]')
    with pytest.raises(RulesetError) as e:
        damage_deck_spec(_with(raw, "damage_deck", source=str(bad)))
    assert (e.value.file, e.value.field) == ("damage_deck.toml", "source")


def test_attack_kinds():
    raw = load_raw_ruleset("amg-1.6.0")
    assert game_rules(raw).attack_kinds == {
        "ship": AttackKind(add_dice=True), "salvo": AttackKind(add_dice=False),
        "squadron": AttackKind(add_dice=True, distance=1),
        "snipe": AttackKind(add_dice=True, distance=2, color="blue", keyword="snipe"),
        "counter": AttackKind(add_dice=True, color="blue", keyword="counter")}
    off = load_raw_ruleset("amg-1.6.0", features={"salvo_token": False, "squadrons": False})
    assert set(game_rules(off).attack_kinds) == {"ship"}


def test_an_attack_kind_may_roll_a_keywords_value():
    raw = load_raw_ruleset("amg-1.6.0")
    kind = {"add_dice": True, "distance": 2, "color": "blue", "keyword": "snipe"}
    kinds = game_rules(dataclasses.replace(raw, data={**raw.data, "attack_kinds": {"far": kind}})).attack_kinds
    assert kinds == {"far": AttackKind(True, 2, "blue", "snipe")}


@pytest.mark.parametrize("kind", [
    {}, {"add_dice": "no"}, 1, {"add_dice": True, "reach": 1}, {"add_dice": True, "distance": 0},
    {"add_dice": True, "distance": True}, {"add_dice": True, "color": "blue"}, {"add_dice": True, "keyword": "snipe"},
    {"add_dice": True, "color": "green", "keyword": "snipe"}, {"add_dice": True, "color": "blue", "keyword": "snip"},
])
def test_a_bad_attack_kind_is_an_error(kind):
    raw = load_raw_ruleset("amg-1.6.0")
    with pytest.raises(RulesetError) as e:
        game_rules(dataclasses.replace(raw, data={**raw.data, "attack_kinds": {"ship": kind}}))
    assert "attack_kinds" in e.value.entry


def test_squadrons_per_turn_is_data_of_the_feature(raw):
    assert game_rules(raw).squadrons_per_turn == 2
    assert game_rules(load_raw_ruleset(BASE, features={"squadrons": False})).squadrons_per_turn == 0


@pytest.mark.parametrize("table, field", [
    ({}, "per_turn"), ({"per_turn": 0}, "per_turn"), ({"per_turn": True}, "per_turn"),
    ({"per_turn": "two"}, "per_turn"), ({"per_turn": 2, "per_round": 4}, "per_round"),
])
def test_bad_squadrons_table_raises(raw, table, field):
    with pytest.raises(RulesetError) as e:
        game_rules(dataclasses.replace(raw, data={**raw.data, "squadrons": table}))
    assert (e.value.file, e.value.entry, e.value.field) == ("squadron_attacks.toml", "squadrons", field)
