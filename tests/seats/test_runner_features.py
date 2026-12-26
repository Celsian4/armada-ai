import json

import pytest

from armada.bots.arena import arena_games
from armada.engine.records import replay
from armada.rulesets.loader import list_features
from armada.seats.runner import main

FEATURE = "damage_effects"
DEFAULTS = {f.name: f.default for f in list_features("amg-1.6.0")}


def test_runner_without_flag_records_switch(tmp_path):
    path = tmp_path / "game.json"
    assert main(["--seats", "random", "random", "--without", FEATURE, "--record", str(path)]) == 0
    assert json.loads(path.read_text())["features"] == {**DEFAULTS, FEATURE: False}


def test_runner_with_flag_records_switch(tmp_path):
    path = tmp_path / "game.json"
    assert main(["--seats", "random", "random", "--with", FEATURE, "--record", str(path)]) == 0
    assert json.loads(path.read_text())["features"] == {**DEFAULTS, FEATURE: True}


def test_runner_unknown_switch_is_a_usage_error(capsys):
    with pytest.raises(SystemExit) as e:
        main(["--with", "no_such_feature"])
    assert e.value.code == 2
    assert "no_such_feature" in capsys.readouterr().err


def test_arena_passes_switches():
    games = list(arena_games("random", "random", 2, 0, without=[FEATURE]))
    assert len(games) == 2
    for _, record in games:
        assert dict(replay(record).ctx.ruleset.raw.features)[FEATURE] is False


def test_runner_unknown_ruleset_is_a_usage_error(capsys):
    with pytest.raises(SystemExit) as e:
        main(["--ruleset", "no-such-ruleset"])
    assert e.value.code == 2
    err = capsys.readouterr().err
    assert "no-such-ruleset" in err and "Traceback" not in err


def test_arena_unknown_ruleset_is_a_usage_error(capsys, monkeypatch):
    from dataclasses import replace

    from armada.bots import arena as arena_module

    real = arena_module.load_scenario
    monkeypatch.setattr(arena_module, "load_scenario", lambda name: replace(real(name), ruleset="no-such-ruleset"))
    with pytest.raises(SystemExit) as e:
        arena_module.main(["random", "random", "--games", "1"])
    assert e.value.code == 2
    assert "no-such-ruleset" in capsys.readouterr().err
