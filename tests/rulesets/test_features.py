import pytest

from armada.rules.compiler import load_ruleset
from armada.rulesets.loader import FeatureInfo, RulesetError, list_features, load_raw_ruleset
from tests.rulesets.test_loader import make

FEATURE = '[features.extra]\ndefault = true\nrules = ["extra.toml"]\nflow_add = ["end.extra"]\n'
FILES = {
    "rules.toml": "[defense_token.plain]\nkind = 1\n",
    "extra.toml": "[defense_token.extra_thing]\nkind = 2\n",
}
BASE = 'rules = ["rules.toml"]\nflow = ["attack.a"]\n'


def feature_base(root, manifest=FEATURE):
    return make(root, "fb", BASE + manifest, **FILES)


def test_feature_on_by_default_merges_its_rules(tmp_path):
    feature_base(tmp_path)
    raw = load_raw_ruleset("fb", search=[tmp_path])
    assert "extra_thing" in raw.rules["defense_token"]
    assert raw.flow == ("attack.a", "end.extra")
    assert raw.features == (("extra", True),)


def test_feature_off_skips_its_files_and_flow(tmp_path):
    feature_base(tmp_path)
    raw = load_raw_ruleset("fb", search=[tmp_path], features={"extra": False})
    assert "extra_thing" not in raw.rules["defense_token"]
    assert "end.extra" not in raw.flow
    assert raw.features == (("extra", False),)


def test_all_features_off_hash_equals_plain_ruleset(tmp_path):
    feature_base(tmp_path)
    make(tmp_path, "plain", BASE, **FILES)
    off = load_raw_ruleset("fb", search=[tmp_path], features={"extra": False})
    assert off.content_hash == load_raw_ruleset("plain", search=[tmp_path]).content_hash


def test_builtin_hash_unchanged_with_all_features_off():
    # Recorded when game.toml gained ``overlap_spares_non_flotillas`` and scoring.toml ``flotillas_hold_fleet``
    # (before that: the ``attack_kinds`` table; first, main at 328c9c7). Adding a feature must not move it.
    expected = "f6baaa9341cc742835de149efa03766db536fd7e451850da664b2fc851422a0e"
    off = {f.name: False for f in list_features("amg-1.6.0")}
    assert load_raw_ruleset("amg-1.6.0", features=off).content_hash == expected


def test_unknown_feature_name_raises(tmp_path):
    feature_base(tmp_path)
    with pytest.raises(RulesetError, match="nope"):
        load_raw_ruleset("fb", search=[tmp_path], features={"nope": False})


def test_requires_off_raises(tmp_path):
    make(tmp_path, "rq", BASE + '[features.a]\ndefault = true\n[features.b]\ndefault = true\nrequires = ["a"]\n',
         **FILES)
    with pytest.raises(RulesetError) as e:
        load_raw_ruleset("rq", search=[tmp_path], features={"a": False})
    assert "a" in e.value.message and "b" in e.value.message
    assert e.value.entry == "b"


def test_overlay_inherits_and_overrides_default(tmp_path):
    feature_base(tmp_path)
    make(tmp_path, "ov", 'extends = "fb"\n[features.extra]\ndefault = false\n')
    off = load_raw_ruleset("ov", search=[tmp_path])
    assert "extra_thing" not in off.rules["defense_token"]
    assert off.features == (("extra", False),)
    on = load_raw_ruleset("ov", search=[tmp_path], features={"extra": True})
    assert "extra_thing" in on.rules["defense_token"]
    assert on.sources["defense_token.extra_thing"].startswith(str(tmp_path / "fb"))


def test_overlay_feature_files_relative_to_overlay(tmp_path):
    feature_base(tmp_path)
    make(tmp_path, "ov", 'extends = "fb"\n[features.extra]\nrules = ["more.toml"]\n',
         **{"more.toml": "[defense_token.more_thing]\nkind = 3\n"})
    raw = load_raw_ruleset("ov", search=[tmp_path])
    assert "more_thing" in raw.rules["defense_token"]
    assert "extra_thing" not in raw.rules["defense_token"]  # lists replace, as everywhere in a manifest
    assert raw.sources["defense_token.more_thing"].startswith(str(tmp_path / "ov"))


def test_overlay_remove_of_entry_in_off_feature_is_skipped(tmp_path):
    feature_base(tmp_path)
    make(tmp_path, "ov", 'extends = "fb"\nremove = ["defense_token.extra_thing"]\n')
    raw = load_raw_ruleset("ov", search=[tmp_path], features={"extra": False})
    assert "extra_thing" not in raw.rules["defense_token"]
    make(tmp_path, "ov2", 'extends = "fb"\nremove = ["defense_token.ghost"]\n')
    with pytest.raises(RulesetError):  # still an error for an id no feature defines
        load_raw_ruleset("ov2", search=[tmp_path], features={"extra": False})


def test_unknown_feature_key_raises(tmp_path):
    make(tmp_path, "bad", BASE + "[features.extra]\ncolour = 1\n", **FILES)
    with pytest.raises(RulesetError) as e:
        load_raw_ruleset("bad", search=[tmp_path])
    assert e.value.field == "colour"


def test_compile_cache_separates_switches():
    off = load_ruleset("amg-1.6.0", features={"damage_effects": False})
    on = load_ruleset("amg-1.6.0")
    assert off is not on
    assert off is load_ruleset("amg-1.6.0", features={"damage_effects": False})
    assert on is load_ruleset("amg-1.6.0")


def test_list_features_builtin():
    infos = list_features("amg-1.6.0")
    desc = "Face-up damage cards apply their printed effects. Off: they only count as damage."
    assert FeatureInfo("damage_effects", "Damage card effects", desc, True, ()) in infos


@pytest.mark.parametrize("token", ["scatter", "contain", "salvo"])
def test_builtin_token_features(token):
    name = f"{token}_token"
    assert {f.name: f.default for f in list_features("amg-1.6.0")}[name] is True
    assert token in load_raw_ruleset("amg-1.6.0").rules["defense_token"]
    assert token not in load_raw_ruleset("amg-1.6.0", features={name: False}).rules["defense_token"]


def test_builtin_flotillas_feature():
    assert {f.name: f.default for f in list_features("amg-1.6.0")}["flotillas"] is True
    assert load_ruleset("amg-1.6.0").rules.overlap_spares_non_flotillas is True
    assert load_ruleset("amg-1.6.0", features={"flotillas": False}).rules.overlap_spares_non_flotillas is False


def test_raw_ruleset_is_hashable():
    raw = load_raw_ruleset("amg-1.6.0")
    assert hash(raw) == hash(raw.content_hash)
