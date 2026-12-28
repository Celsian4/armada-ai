import hashlib
import itertools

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


# Content hashes of every built-in under every combination of the five switches below, recorded from the loader before
# it gained ``rules_with``: the digest of all 32 (in ``itertools.product`` order, off before on) and both ends.
SWITCHES = ("contain_token", "damage_effects", "flotillas", "salvo_token", "scatter_token")
RECORDED_HASHES = {
    "amg-1.6.0": (
        "22e9e7951a035bc50c92fa8d02df8d5414ae4461d5c13e18ab27f340f874b64f",
        "f6baaa9341cc742835de149efa03766db536fd7e451850da664b2fc851422a0e",
        "45643473bbe0d10d4824b011b95f30e740e36297b2333639fcbbd16de5814964",
    ),
    "tournament-2025": (
        "f732100d069abfb40112851fccd48938be5d50e962d86a1b6f455f3e51bb821b",
        "273baf5cce73c565d57aa0b32186db4cff440cafe36ea996685b4e53948ec9df",
        "a314d2f972e631af7939e867c4d33ee9ab09efe7044afa84b1f7b32e702b1330",
    ),
}


@pytest.mark.parametrize("ruleset", sorted(RECORDED_HASHES))
def test_builtin_hashes_unchanged_under_every_switch_combination(ruleset):
    declared = {f.name for f in list_features(ruleset)}
    # A ruleset that has the later ``squadrons`` feature is asked for with it off: these hashes predate it.
    fixed = {"squadrons": False} if "squadrons" in declared else {}
    assert declared - set(fixed) == set(SWITCHES)
    hashes = [
        load_raw_ruleset(ruleset, features={**dict(zip(SWITCHES, values)), **fixed}).content_hash
        for values in itertools.product((False, True), repeat=len(SWITCHES))
    ]
    digest = hashlib.sha256("".join(hashes).encode()).hexdigest()
    assert (digest, hashes[0], hashes[-1]) == RECORDED_HASHES[ruleset]


WITH = (
    '[features.extra]\ndefault = true\nrules = ["extra.toml"]\n'
    'rules_with = { late = ["with_late.toml"], early = ["with_early.toml", "with_early_2.toml"] }\n'
    '[features.early]\ndefault = true\n[features.late]\ndefault = true\n'
)
# Each file overwrites ``defense_token.shared.kind``, so the value shows which file was merged last.
WITH_FILES = {
    "extra.toml": "[defense_token.shared]\nkind = 1\n",
    "with_late.toml": "[defense_token.shared]\nkind = 2\nlate = 1\n",
    "with_early.toml": "[defense_token.shared]\nkind = 3\n[defense_token.early_a]\nkind = 1\n",
    "with_early_2.toml": "[defense_token.shared]\nkind = 4\n[defense_token.early_b]\nkind = 1\n",
}


def with_base(root, manifest=WITH):
    return make(root, "w", BASE + manifest, **FILES | WITH_FILES)


def test_rules_with_loads_when_both_features_are_on(tmp_path):
    folder = with_base(tmp_path)
    raw = load_raw_ruleset("w", search=[tmp_path])
    assert {"shared", "early_a", "early_b"} <= set(raw.rules["defense_token"])
    assert raw.sources["defense_token.early_a"] == str((folder / "with_early.toml").resolve())


def test_rules_with_merges_after_own_rules_in_table_order(tmp_path):
    with_base(tmp_path)
    raw = load_raw_ruleset("w", search=[tmp_path])
    assert raw.rules["defense_token"]["shared"] == {"kind": 4, "late": 1}  # own, late, early, early_2
    assert raw.sources["defense_token.shared"].endswith("with_early_2.toml")


@pytest.mark.parametrize(("off", "present"), [
    ({"extra": False}, set()),
    ({"early": False}, {"shared"}),
    ({"early": False, "late": False}, {"shared"}),
    ({"late": False}, {"shared", "early_a", "early_b"}),
])
def test_rules_with_skipped_unless_both_on(tmp_path, off, present):
    with_base(tmp_path)
    raw = load_raw_ruleset("w", search=[tmp_path], features=off)
    assert set(raw.rules["defense_token"]) == {"plain"} | present


def test_rules_with_of_owner_listed_after_named_feature(tmp_path):
    with_base(tmp_path, '[features.early]\ndefault = true\n'
                        '[features.extra]\ndefault = true\nrules_with = { early = ["with_early.toml"] }\n')
    assert "early_a" in load_raw_ruleset("w", search=[tmp_path]).rules["defense_token"]


@pytest.mark.parametrize("extra", [True, False])
def test_a_later_features_rules_win_over_an_earlier_features_rules_with(tmp_path, extra):
    """``rules_with`` files are merged in the turn of the feature that lists them, not after all features."""
    late = 'default = true\nrules = ["late.toml"]\n'
    with_base(tmp_path, WITH.replace("[features.late]\ndefault = true\n", "[features.late]\n" + late))
    (tmp_path / "w" / "late.toml").write_text("[defense_token.shared]\nkind = 9\n")
    raw = load_raw_ruleset("w", search=[tmp_path], features={"extra": extra})
    assert raw.rules["defense_token"]["shared"] == ({"kind": 9, "late": 1} if extra else {"kind": 9})
    assert raw.sources["defense_token.shared"].endswith("/late.toml")


@pytest.mark.parametrize("ruleset", ["amg-1.6.0", "tournament-2025"])
def test_the_damage_cards_about_squadrons_need_both_features(ruleset):
    def cards(**features):
        return load_raw_ruleset(ruleset, features=features).rules.get("damage_card", {})

    munitions, defense = "damaged_munitions", "point_defense_failure"
    both, ships_only = cards(), cards(squadrons=False)
    assert "if" not in ships_only[munitions] and defense not in ships_only
    assert both[munitions] == ships_only[munitions] | {"if": {"defender_is": "ship"}}
    assert both[defense] == ships_only[munitions] | {"if": {"defender_is": "squadron"}}
    assert {k: v for k, v in both.items() if k not in (munitions, defense)} == {
        k: v for k, v in ships_only.items() if k != munitions}
    assert cards(damage_effects=False) == cards(damage_effects=False, squadrons=False) == {}


def test_overlay_rules_with_replaces_and_is_relative_to_overlay(tmp_path):
    with_base(tmp_path)
    ov = make(tmp_path, "ov", 'extends = "w"\n[features.extra]\nrules_with = { early = ["mine.toml"] }\n',
              **{"mine.toml": "[defense_token.mine]\nkind = 5\n"})
    raw = load_raw_ruleset("ov", search=[tmp_path])
    assert set(raw.rules["defense_token"]) == {"plain", "shared", "mine"}
    assert raw.sources["defense_token.mine"] == str((ov / "mine.toml").resolve())


@pytest.mark.parametrize("off", [{"extra": False}, {"early": False}])
def test_overlay_remove_of_entry_in_unloaded_rules_with_is_skipped(tmp_path, off):
    with_base(tmp_path)
    make(tmp_path, "ov", 'extends = "w"\nremove = ["defense_token.early_a"]\n')
    assert "early_a" not in load_raw_ruleset("ov", search=[tmp_path], features=off).rules["defense_token"]
    assert "early_a" not in load_raw_ruleset("ov", search=[tmp_path]).rules["defense_token"]  # removed when loaded


ALL_SWITCHES = [{}, {"extra": False}, {"early": False}, {"extra": False, "early": False}]


@pytest.mark.parametrize("off", ALL_SWITCHES)
@pytest.mark.parametrize(("value", "offender"), [
    ('{ nope = ["with_early.toml"] }', "nope"),
    ('{ extra = ["with_early.toml"] }', "extra"),
    ('{ early = ["gone.toml"] }', "gone.toml"),
    ('{ early = ["../outside.toml"] }', "outside.toml"),
    ('{ early = "with_early.toml" }', "with_early.toml"),
    ('{ early = [1] }', "[1]"),
    ('["with_early.toml"]', "with_early.toml"),
])
def test_bad_rules_with_raises_whatever_the_switches(tmp_path, off, value, offender):
    with_base(tmp_path, f'[features.early]\ndefault = true\n[features.extra]\ndefault = true\nrules_with = {value}\n')
    with pytest.raises(RulesetError) as e:
        load_raw_ruleset("w", search=[tmp_path], features=off)
    assert (e.value.entry, e.value.field) == ("extra", "rules_with"), str(e.value)
    assert offender in str(e.value)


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
