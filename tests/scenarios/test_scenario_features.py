from dataclasses import replace

import pytest

from armada.rulesets.loader import RulesetError, list_features
from armada.rulesets.switches import resolve_switches
from armada.scenarios import SCENARIO_DIR, load_scenario

RS = "amg-1.6.0"


def _scenario(tmp_path, table):
    path = tmp_path / "pinned.toml"
    path.write_text((SCENARIO_DIR / "core_learn.toml").read_text() + "\n" + table)
    return load_scenario(path)


def test_scenario_features_table_parsed(tmp_path):
    assert load_scenario("core_learn").features == {}
    s = _scenario(tmp_path, "[features]\ndamage_effects = false\n")
    assert s.features == {"damage_effects": False}
    bogus = _scenario(tmp_path, "[features]\nnot_a_feature = true\n")
    assert bogus.features == {"not_a_feature": True}
    with pytest.raises(ValueError, match="not_a_feature"):
        resolve_switches(RS, bogus)


def test_scenario_features_must_be_booleans(tmp_path):
    with pytest.raises(RulesetError, match="features.damage_effects"):
        _scenario(tmp_path, "[features]\ndamage_effects = 1\n")


def test_resolve_switches_order():
    base = load_scenario("core_learn")
    defaults = {f.name: f.default for f in list_features(RS)}
    assert resolve_switches(RS) == {**defaults, "damage_effects": True}
    assert resolve_switches(RS, base, without=["damage_effects"]) == {**defaults, "damage_effects": False}
    pinned = replace(base, features={"damage_effects": False})
    assert resolve_switches(RS, pinned) == {**defaults, "damage_effects": False}
    assert resolve_switches(RS, pinned, without=["damage_effects"]) == {**defaults, "damage_effects": False}
    with pytest.raises(ValueError, match="damage_effects"):
        resolve_switches(RS, pinned, with_=["damage_effects"])
    with pytest.raises(ValueError, match="damage_effects"):
        resolve_switches(RS, with_=["damage_effects"], without=["damage_effects"])
    with pytest.raises(ValueError, match="nope"):
        resolve_switches(RS, with_=["nope"])
