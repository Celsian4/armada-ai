import json
from dataclasses import replace

import pytest

from armada.engine.records import GameRecord, replay
from armada.engine.setup import new_game
from armada.rules.compiler import load_ruleset
from armada.rulesets.loader import list_features
from armada.scenarios.scenario import load_scenario
from armada.seats.random_seat import RandomSeat
from armada.seats.runner import play

RS = "amg-1.6.0"
SCENARIO = "core_learn"
OFF = {"damage_effects": False}


def _record(features=None):
    return play(RS, SCENARIO, [RandomSeat(1), RandomSeat(2)], 5, features=features)


def test_record_keeps_switches_and_replays_with_them():
    record = _record(OFF)
    assert record.features == (("damage_effects", False),)
    again = GameRecord.from_json(record.to_json())
    assert again == record
    assert json.loads(record.to_json())["features"] == OFF
    game = replay(again)
    assert game.ctx.ruleset.raw.features == (("damage_effects", False),)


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
        new_game(load_ruleset(RS, features={"damage_effects": True}), scenario, 1)
    new_game(load_ruleset(RS, features=OFF), scenario, 1)
