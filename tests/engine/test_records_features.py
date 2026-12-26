import json
from dataclasses import replace

import pytest

from armada.engine.records import GameRecord, record_switches, replay
from armada.engine.setup import new_game
from armada.rules.compiler import load_ruleset
from armada.rulesets.loader import list_features
from armada.scenarios.scenario import load_scenario
from armada.seats.random_seat import RandomSeat
from armada.seats.runner import play

RS = "amg-1.6.0"
SCENARIO = "core_learn"
OFF = {f.name: False for f in list_features(RS)}  # every switch off: what a record without switches replays as


def _record(features=None):
    return play(RS, SCENARIO, [RandomSeat(1), RandomSeat(2)], 5, features=features)


def test_record_keeps_switches_and_replays_with_them():
    record = _record(OFF)
    assert record.features == tuple(sorted(OFF.items()))
    again = GameRecord.from_json(record.to_json())
    assert again == record
    assert json.loads(record.to_json())["features"] == OFF
    game = replay(again)
    assert game.ctx.ruleset.raw.features == record.features


def test_record_of_default_switches_replays_with_them():
    record = _record()
    defaults = tuple((f.name, f.default) for f in list_features(RS))
    assert record.features == defaults
    assert replay(record).ctx.ruleset.raw.features == defaults


def test_old_record_replays_all_off():
    d = json.loads(_record(OFF).to_json())
    del d["features"]
    record = GameRecord.from_json(json.dumps(d))
    assert record.features is None
    game = replay(record)
    assert game.ctx.ruleset.raw.features == tuple((f.name, False) for f in list_features(RS))


def test_replay_uses_a_compiled_ruleset_as_given():
    record = _record(OFF)
    compiled = load_ruleset(RS, features=OFF)
    assert replay(replace(record, features=None), ruleset=compiled).ctx.ruleset is compiled


def test_new_game_rejects_ruleset_against_pin():
    scenario = replace(load_scenario(SCENARIO), features=OFF)
    with pytest.raises(ValueError, match="damage_effects"):
        new_game(load_ruleset(RS, features={**OFF, "damage_effects": True}), scenario, 1)
    new_game(load_ruleset(RS, features=OFF), scenario, 1)


def _overlay(folder, extra_feature: bool):
    """An overlay of the built-in ruleset; with ``extra_feature`` it declares a default-on feature that changes the
    content, as if added after a record was made."""
    folder.mkdir(exist_ok=True)
    manifest = f'id = "overlay-test"\nextends = "{RS}"\n'
    if extra_feature:
        manifest += '[features.later]\ntitle = "Later"\ndefault = true\ndata = ["later.toml"]\n'
        (folder / "later.toml").write_text("[later_note]\nadded = 1\n")
    (folder / "ruleset.toml").write_text(manifest)
    return folder


@pytest.mark.parametrize("features", [{"damage_effects": False}, None], ids=["names_only_damage_effects", "no_features"])
def test_a_feature_added_after_the_record_replays_off(tmp_path, features):
    folder = _overlay(tmp_path / "overlay", extra_feature=False)
    record = play(str(folder), SCENARIO, [RandomSeat(1), RandomSeat(2)], 5, features=OFF)
    record = replace(record, features=None if features is None else tuple(sorted(features.items())))
    _overlay(folder, extra_feature=True)
    assert {f.name: f.default for f in list_features(str(folder))}["later"] is True
    assert load_ruleset(str(folder), features=OFF).raw.content_hash != record.ruleset_hash
    assert record_switches(record, str(folder)) == {**OFF, "later": False}
    game = replay(record)
    assert game.result() == record.result
    assert dict(game.ctx.ruleset.raw.features) == {**OFF, "later": False}
