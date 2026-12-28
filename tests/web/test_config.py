"""The web server's settings: ``armada/web/web.toml`` read into a ``WebConfig``."""

from __future__ import annotations

import dataclasses
import tomllib
from pathlib import Path

import pytest

from armada.data.config import load_measurements, load_obstacles
from armada.data.squadrons import load_squadron_card, squadron_ids
from armada.rulesets.loader import BUILTIN_DIR
from armada.seats.registry import HUMAN, seat_names, seat_styles
from armada.web import config as config_module
from armada.web.config import DATA_DIR_ENV, DEFAULT_CONFIG, WebConfig, load_web_config
from armada.web.fleets import fleet_rules, squadron_points

INT_FIELDS = ("port", "passcode_length", "name_max_chars", "ship_name_max_chars", "join_attempts_per_minute",
              "create_attempts_per_minute", "bot_workers",
              "finished_games_kept", "unfinished_games_idle_days", "points_min", "points_max", "custom_area_min_in", "custom_area_max_in",
              "fleet_max_cards", "fleet_max_squadrons", "max_message_bytes", "ws_send_queue", "default_points",
              "move_timer_min_s", "move_timer_max_s", "move_timer_grace_seconds", "move_timer_warn_seconds")
STR_FIELDS = ("host", "public_origin", "passcode_alphabet", "default_ruleset", "default_play_area", "default_bot",
              "default_bot_style")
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
    if isinstance(value, dict):
        return "{ " + ", ".join(f"{_toml_value(k)} = {_toml_value(v)}" for k, v in value.items()) + " }"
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


# ---- the move timer ----

def test_the_packaged_move_timer_is_off_and_offers_times_within_its_bounds():
    cfg = load_web_config()
    assert cfg.default_move_timer_s == 0
    assert isinstance(cfg.move_timer_presets_s, tuple) and cfg.move_timer_presets_s
    assert all(cfg.move_timer_min_s <= seconds <= cfg.move_timer_max_s for seconds in cfg.move_timer_presets_s)


def test_move_timer_presets_and_bounds_are_checked(tmp_path):
    cfg = load_web_config()
    for bad in ([], [0], ["60"], 60, [True], [cfg.move_timer_min_s - 1], [cfg.move_timer_max_s + 1]):
        with pytest.raises(ValueError, match="move_timer_presets_s"):
            load_web_config(_write(tmp_path, move_timer_presets_s=bad))
    with pytest.raises(ValueError, match="move_timer_min_s"):
        load_web_config(_write(tmp_path, move_timer_min_s=cfg.move_timer_max_s + 1))


def test_default_move_timer_is_off_or_within_the_bounds(tmp_path):
    cfg = load_web_config()
    for good in (0, cfg.move_timer_min_s, cfg.move_timer_max_s):
        assert load_web_config(_write(tmp_path, default_move_timer_s=good)).default_move_timer_s == good
    for bad in (cfg.move_timer_min_s - 1, cfg.move_timer_max_s + 1, -1, "60", False, 60.0):
        with pytest.raises(ValueError, match="default_move_timer_s"):
            load_web_config(_write(tmp_path, default_move_timer_s=bad))


def test_the_dial_set_at_a_timeout_is_a_command_of_every_ruleset(tmp_path, monkeypatch):
    assert load_web_config(_write(tmp_path, timeout_dial="repair")).timeout_dial == "repair"
    for bad in ("no_such_command", "", 3):
        with pytest.raises(ValueError, match="timeout_dial"):
            load_web_config(_write(tmp_path, timeout_dial=bad))
    commands, first = config_module._commands, load_web_config().default_ruleset

    def without_repair_in_one(ruleset: str) -> tuple[str, ...]:
        found = commands(ruleset)
        return found if ruleset == first else tuple(c for c in found if c != "repair")

    with monkeypatch.context() as patch:
        patch.setattr(config_module, "_commands", without_repair_in_one)
        with pytest.raises(ValueError, match="timeout_dial.*repair"):
            load_web_config(_write(tmp_path, timeout_dial="repair"))


# ---- what a new game starts from, and the names shown for bots and tables ----

def _bots() -> list[str]:
    return [name for name in seat_names() if name != HUMAN]


def _offering(*bots: str) -> list[str]:
    """The packaged ``bots_offered`` with ``bots`` added: a default bot must be offered."""
    return list(dict.fromkeys([*_raw()["bots_offered"], *bots]))


def _styled_bot() -> str:
    return next(bot for bot in _bots() if seat_styles(bot))


def _plain_bot() -> str:
    return next(bot for bot in _bots() if not seat_styles(bot))


def test_defaults_of_a_new_game_are_things_the_game_offers():
    cfg = load_web_config()
    assert cfg.points_min <= cfg.default_points <= cfg.points_max
    assert cfg.default_play_area in cfg.play_area_presets
    assert cfg.default_bot in _bots()
    assert cfg.default_bot_style in [style for style, _ in seat_styles(cfg.default_bot)]


def test_every_bot_and_table_preset_has_a_label():
    cfg = load_web_config()
    assert set(cfg.bot_labels) == set(_bots())
    assert set(cfg.play_area_labels) == set(cfg.play_area_presets)
    assert all(isinstance(label, str) and label for label in [*cfg.bot_labels.values(), *cfg.play_area_labels.values()])
    with pytest.raises(TypeError):
        cfg.bot_labels["another"] = "Another"  # the settings cannot be changed once read


def test_default_points_must_lie_within_the_bounds(tmp_path):
    cfg = load_web_config()
    for bad in (cfg.points_min - 1, cfg.points_max + 1):
        with pytest.raises(ValueError, match="default_points"):
            load_web_config(_write(tmp_path, default_points=bad))
    assert load_web_config(_write(tmp_path, default_points=cfg.points_min)).default_points == cfg.points_min


def test_default_play_area_must_be_a_preset(tmp_path):
    raw = _raw()
    other = next(name for name in load_measurements().play_areas if name != raw["default_play_area"])
    kept = [raw["default_play_area"]]
    with pytest.raises(ValueError, match=f"default_play_area.*{other}"):
        load_web_config(_write(tmp_path, play_area_presets=kept, default_play_area=other,
                               play_area_labels={kept[0]: "Kept"}))
    for bad in ("", 3):
        with pytest.raises(ValueError, match="default_play_area"):
            load_web_config(_write(tmp_path, default_play_area=bad))


def test_default_bot_must_be_a_bot_and_its_style_one_of_its_own(tmp_path):
    for bad in ("no_such_bot", HUMAN, "", 3):
        with pytest.raises(ValueError, match="default_bot"):
            load_web_config(_write(tmp_path, default_bot=bad))
    with pytest.raises(ValueError, match="default_bot_style.*no_such_style"):
        load_web_config(_write(tmp_path, default_bot=_styled_bot(), default_bot_style="no_such_style"))
    with pytest.raises(ValueError, match="default_bot_style"):  # a bot with styles needs one of them named
        load_web_config(_write(tmp_path, default_bot=_styled_bot(), default_bot_style=""))
    style = seat_styles(_styled_bot())[0][0]
    with pytest.raises(ValueError, match="default_bot_style"):  # a bot without styles takes none
        load_web_config(_write(tmp_path, default_bot=_plain_bot(), bots_offered=_offering(_plain_bot()),
                               default_bot_style=style))
    plain = load_web_config(_write(tmp_path, default_bot=_plain_bot(), bots_offered=_offering(_plain_bot()),
                                   default_bot_style=""))
    assert (plain.default_bot, plain.default_bot_style) == (_plain_bot(), "")
    with pytest.raises(ValueError, match="default_bot_style"):
        load_web_config(_write(tmp_path, default_bot_style=3))


def test_the_lobby_offers_the_three_levels_in_order():
    cfg = load_web_config()
    assert cfg.bots_offered == ("beginner", "medium", "hard")
    assert [cfg.bot_labels[bot] for bot in cfg.bots_offered] == ["Beginner", "Medium", "Hard"]


def test_offered_bots_must_be_different_bots_with_the_default_among_them(tmp_path):
    offered = _raw()["bots_offered"]
    for bad in ([], "beginner", [3], [*offered, offered[0]], [*offered, "no_such_bot"], [*offered, HUMAN]):
        with pytest.raises(ValueError, match="bots_offered"):
            load_web_config(_write(tmp_path, bots_offered=bad))
    default = _raw()["default_bot"]
    with pytest.raises(ValueError, match="default_bot.*bots_offered"):
        load_web_config(_write(tmp_path, bots_offered=[bot for bot in offered if bot != default]))
    assert load_web_config(_write(tmp_path, bots_offered=[default])).bots_offered == (default,)


@pytest.mark.parametrize("key", ["bot_labels", "play_area_labels"])
def test_labels_name_exactly_what_is_offered(tmp_path, key):
    labels = _raw()[key]
    first = next(iter(labels))
    with pytest.raises(ValueError, match=f"{key}.*{first}"):  # one without a label
        load_web_config(_write(tmp_path, **{key: {k: v for k, v in labels.items() if k != first}}))
    with pytest.raises(ValueError, match=f"{key}.*no_such_name"):  # a label for nothing
        load_web_config(_write(tmp_path, **{key: {**labels, "no_such_name": "Nothing"}}))
    for bad in ({**labels, first: ""}, {**labels, first: 3}, ["a"], "label"):
        with pytest.raises(ValueError, match=key):
            load_web_config(_write(tmp_path, **{key: bad}))


def test_the_most_squadrons_hold_what_fits_in_the_largest_limits_share():
    cfg = load_web_config()
    cheapest = min(load_squadron_card(squadron).points for squadron in squadron_ids())
    share = squadron_points(cfg.points_max, fleet_rules(cfg.default_ruleset))
    assert share // cheapest <= cfg.fleet_max_squadrons
