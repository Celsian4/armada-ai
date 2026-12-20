"""The web server's settings: ``armada/web/web.toml`` read into a ``WebConfig``."""

from __future__ import annotations

import dataclasses
import tomllib
from pathlib import Path

import pytest

from armada.data.config import load_measurements, load_obstacles
from armada.rulesets.loader import BUILTIN_DIR
from armada.web.config import DATA_DIR_ENV, DEFAULT_CONFIG, WebConfig, load_web_config

INT_FIELDS = ("port", "passcode_length", "name_max_chars", "join_attempts_per_minute", "create_attempts_per_minute",
              "bot_workers",
              "finished_games_kept", "points_min", "points_max", "custom_area_min_in", "custom_area_max_in",
              "fleet_max_cards", "max_message_bytes", "ws_send_queue")
STR_FIELDS = ("host", "public_origin", "passcode_alphabet", "default_ruleset")
EASILY_CONFUSED = "0O1IL"


@pytest.fixture(autouse=True)
def _no_data_dir_env(monkeypatch):
    monkeypatch.delenv(DATA_DIR_ENV, raising=False)


def _raw() -> dict:
    with DEFAULT_CONFIG.open("rb") as f:
        return tomllib.load(f)


def _toml_value(value) -> str:
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, str):
        return '"' + value.replace("\\", "\\\\").replace('"', '\\"') + '"'
    if isinstance(value, list):
        return "[" + ", ".join(_toml_value(v) for v in value) + "]"
    return str(value)


def _write(tmp_path: Path, **changes) -> Path:
    """A copy of the packaged config in ``tmp_path`` with ``changes`` applied (``None`` removes the key)."""
    raw = {**_raw(), **changes}
    path = tmp_path / "web.toml"
    path.write_text("".join(f"{k} = {_toml_value(v)}\n" for k, v in raw.items() if v is not None))
    return path


def test_loads_defaults():
    cfg = load_web_config()
    assert dataclasses.is_dataclass(cfg) and cfg.__dataclass_params__.frozen
    assert {f.name for f in dataclasses.fields(WebConfig)} == set(_raw())
    for name in INT_FIELDS:
        assert type(getattr(cfg, name)) is int, name
    for name in STR_FIELDS:
        assert type(getattr(cfg, name)) is str, name
    assert isinstance(cfg.data_dir, Path)
    for name in ("points_presets", "play_area_presets", "obstacle_kinds"):
        assert isinstance(getattr(cfg, name), tuple) and getattr(cfg, name), name
    assert all(type(p) is int for p in cfg.points_presets)
    assert all(type(n) is str for n in cfg.play_area_presets + cfg.obstacle_kinds)


def test_defaults_are_consistent():
    cfg = load_web_config()
    assert cfg.public_origin == ""
    assert len(set(cfg.passcode_alphabet)) == len(cfg.passcode_alphabet)
    assert not set(cfg.passcode_alphabet) & set(EASILY_CONFUSED)
    assert cfg.passcode_alphabet == cfg.passcode_alphabet.upper()
    assert cfg.points_min <= cfg.points_max
    assert all(cfg.points_min <= p <= cfg.points_max for p in cfg.points_presets)
    assert cfg.custom_area_min_in <= cfg.custom_area_max_in


def test_unknown_key_refused(tmp_path):
    with pytest.raises(ValueError, match="surprise_setting"):
        load_web_config(_write(tmp_path, surprise_setting=1))


def test_missing_key_refused(tmp_path):
    with pytest.raises(ValueError, match="bot_workers"):
        load_web_config(_write(tmp_path, bot_workers=None))


def test_data_dir_relative_to_config_file(tmp_path):
    assert load_web_config().data_dir == DEFAULT_CONFIG.parent / _raw()["data_dir"]
    assert load_web_config(_write(tmp_path, data_dir="games")).data_dir == tmp_path / "games"
    elsewhere = tmp_path / "elsewhere"
    assert load_web_config(_write(tmp_path, data_dir=str(elsewhere))).data_dir == elsewhere


def test_data_dir_env_override(tmp_path, monkeypatch):
    monkeypatch.setenv(DATA_DIR_ENV, str(tmp_path / "from-env"))
    assert load_web_config().data_dir == tmp_path / "from-env"
    assert load_web_config(_write(tmp_path, data_dir="games")).data_dir == tmp_path / "from-env"


def test_play_area_presets_exist():
    known = load_measurements().play_areas
    for name in load_web_config().play_area_presets:
        assert name in known, name


def test_obstacle_kinds_exist():
    cfg = load_web_config()
    known = load_obstacles()
    for kind in cfg.obstacle_kinds:
        assert kind in known, kind
    assert len(set(cfg.obstacle_kinds)) == len(cfg.obstacle_kinds)


def test_default_ruleset_exists():
    assert (BUILTIN_DIR / load_web_config().default_ruleset).is_dir()


@pytest.mark.parametrize("key", INT_FIELDS)
@pytest.mark.parametrize("bad", [0, -1, "3", 1.5, True])
def test_whole_numbers_must_be_positive(tmp_path, key, bad):
    with pytest.raises(ValueError, match=key):
        load_web_config(_write(tmp_path, **{key: bad}))


def test_trust_proxy_is_off_unless_asked_and_must_be_yes_or_no(tmp_path):
    assert load_web_config().trust_proxy is False  # a forwarded address is believed only when the config says so
    assert load_web_config(_write(tmp_path, trust_proxy=True)).trust_proxy is True
    for bad in (0, 1, "true", "", []):
        with pytest.raises(ValueError, match="trust_proxy"):
            load_web_config(_write(tmp_path, trust_proxy=bad))


def test_points_presets_must_be_positive_whole_numbers(tmp_path):
    for bad in ([], [0], ["400"], 400):
        with pytest.raises(ValueError, match="points_presets"):
            load_web_config(_write(tmp_path, points_presets=bad))


def test_points_preset_outside_bounds_refused(tmp_path):
    cfg = load_web_config()
    with pytest.raises(ValueError, match="points_presets"):
        load_web_config(_write(tmp_path, points_presets=[cfg.points_max + 1]))


def test_min_above_max_refused(tmp_path):
    cfg = load_web_config()
    with pytest.raises(ValueError, match="points_min"):
        load_web_config(_write(tmp_path, points_min=cfg.points_max + 1, points_presets=[cfg.points_max]))
    with pytest.raises(ValueError, match="custom_area_min_in"):
        load_web_config(_write(tmp_path, custom_area_min_in=cfg.custom_area_max_in + 1))


def test_alphabet_must_be_non_empty_without_repeats(tmp_path):
    for bad in ("", "ABCA", 7):
        with pytest.raises(ValueError, match="passcode_alphabet"):
            load_web_config(_write(tmp_path, passcode_alphabet=bad))


def test_text_and_name_lists_checked(tmp_path):
    for key in ("host", "data_dir", "default_ruleset"):
        with pytest.raises(ValueError, match=key):
            load_web_config(_write(tmp_path, **{key: ""}))
    with pytest.raises(ValueError, match="public_origin"):
        load_web_config(_write(tmp_path, public_origin=5))
    for key in ("play_area_presets", "obstacle_kinds"):
        for bad in ([], [1], "core", ["a", "a"]):
            with pytest.raises(ValueError, match=key):
                load_web_config(_write(tmp_path, **{key: bad}))


def test_unknown_names_refused(tmp_path):
    raw = _raw()
    for key in ("play_area_presets", "obstacle_kinds"):
        with pytest.raises(ValueError, match=f"{key}.*no_such_name"):
            load_web_config(_write(tmp_path, **{key: [*raw[key], "no_such_name"]}))
    with pytest.raises(ValueError, match="default_ruleset.*no_such_name"):
        load_web_config(_write(tmp_path, default_ruleset="no_such_name"))


def test_making_games_is_limited_like_joining_them(tmp_path):
    assert load_web_config().create_attempts_per_minute > 0
    with pytest.raises(ValueError, match="create_attempts_per_minute"):
        load_web_config(_write(tmp_path, create_attempts_per_minute=None))
