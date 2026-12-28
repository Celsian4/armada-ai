"""Web server settings from ``web.toml``."""

from __future__ import annotations

import os
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass, fields
from pathlib import Path
from types import MappingProxyType
from typing import Any

from armada.data.config import load_measurements, load_obstacles
from armada.rulesets.data import game_rules
from armada.rulesets.loader import BUILTIN_DIR, MANIFEST_NAME, load_raw_ruleset
from armada.seats.registry import HUMAN, seat_names, seat_styles

DEFAULT_CONFIG = Path(__file__).with_name("web.toml")
DATA_DIR_ENV = "ARMADA_WEB_DATA"  # when set, replaces ``data_dir``


@dataclass(frozen=True)
class WebConfig:
    host: str
    port: int
    public_origin: str  # the site's address; empty = any localhost origin
    trust_proxy: bool  # the server is behind a proxy on this machine: a visitor's address is the one it forwards
    max_message_bytes: int  # the largest request body or WebSocket message taken from a browser
    ws_send_queue: int  # messages that may wait for one browser before it is disconnected
    data_dir: Path  # saved lobbies and games
    finished_games_kept: int
    unfinished_games_idle_days: int  # an unfinished game nobody has touched for this long is deleted
    passcode_length: int
    passcode_alphabet: str
    name_max_chars: int
    ship_name_max_chars: int  # a longer ship name is cut to this
    fleet_max_cards: int  # a longer list of a fleet's ships is refused outright
    fleet_max_squadrons: int  # a longer list of a fleet's squadrons is refused outright
    join_attempts_per_minute: int  # passcode attempts per visitor's address: joins, replays, refused sockets
    create_attempts_per_minute: int  # lobbies one address may make
    replay_cache_games: int  # finished games whose replay is kept built
    replay_cache_seconds: int  # how long a built replay is kept
    bot_workers: int
    points_presets: tuple[int, ...]
    points_min: int
    points_max: int
    play_area_presets: tuple[str, ...]  # names in armada/data/measurements.toml
    custom_area_min_in: int  # bounds of a custom table's width and length
    custom_area_max_in: int
    obstacle_kinds: tuple[str, ...]  # names in armada/data/obstacles.toml
    default_ruleset: str
    move_timer_presets_s: tuple[int, ...]
    move_timer_min_s: int  # bounds of a custom move timer
    move_timer_max_s: int
    default_move_timer_s: int  # 0: off
    move_timer_grace_seconds: int  # past zero, before a person's move is made for them
    move_timer_warn_seconds: int  # the page draws attention to a clock with less than this left
    timeout_dial: str  # the command dial set for a person who is out of time
    default_points: int  # what a new game starts from on the home screen
    default_play_area: str  # one of ``play_area_presets``
    bots_offered: tuple[str, ...]  # seats of the registry the lobby offers, in this order
    default_bot: str  # one of ``bots_offered``, chosen at first when a seat is filled with a bot
    default_bot_style: str  # one of that bot's play styles; empty when it has none
    bot_labels: Mapping[str, str]  # the name shown for each bot of the registry
    play_area_labels: Mapping[str, str]  # the name shown for each of ``play_area_presets``


_WHOLE_NUMBERS = ("port", "finished_games_kept", "unfinished_games_idle_days", "passcode_length", "name_max_chars",
                  "ship_name_max_chars", "fleet_max_cards", "fleet_max_squadrons",
                  "join_attempts_per_minute", "create_attempts_per_minute", "replay_cache_games",
                  "replay_cache_seconds", "bot_workers", "points_min", "points_max",
                  "custom_area_min_in", "custom_area_max_in",
                  "max_message_bytes", "ws_send_queue", "default_points",
                  "move_timer_min_s", "move_timer_max_s", "move_timer_grace_seconds", "move_timer_warn_seconds")
_NAMES = ("host", "data_dir", "default_ruleset", "default_play_area", "default_bot",
          "timeout_dial")  # text that may not be empty
_YES_NO = ("trust_proxy",)
_NAME_LISTS = ("play_area_presets", "obstacle_kinds", "bots_offered")
_LABELS = ("bot_labels", "play_area_labels")  # tables of name = "what the page calls it"
_BOUNDS = (("points_min", "points_max"), ("custom_area_min_in", "custom_area_max_in"),
           ("move_timer_min_s", "move_timer_max_s"))
# Lists of numbers offered as buttons, each with the bounds they lie between.
_PRESETS = {"points_presets": ("points_min", "points_max"),
            "move_timer_presets_s": ("move_timer_min_s", "move_timer_max_s")}


def _is_positive_int(value: Any) -> bool:
    return type(value) is int and value > 0  # ``type is``: true/false are not numbers here


def _check(raw: dict[str, Any]) -> None:
    """Raise ``ValueError`` naming the first setting whose value makes no sense."""
    for key in _WHOLE_NUMBERS:
        if not _is_positive_int(raw[key]):
            raise ValueError(f"{key} must be a positive whole number")
    for key in _NAMES:
        if not isinstance(raw[key], str) or not raw[key]:
            raise ValueError(f"{key} must be non-empty text")
    for key in _YES_NO:
        if type(raw[key]) is not bool:
            raise ValueError(f"{key} must be true or false")
    if not isinstance(raw["public_origin"], str):
        raise ValueError("public_origin must be text (empty for any localhost origin)")
    alphabet = raw["passcode_alphabet"]
    if not isinstance(alphabet, str) or not alphabet or len(set(alphabet)) != len(alphabet):
        raise ValueError("passcode_alphabet must be non-empty text with no repeated characters")
    for key in _NAME_LISTS:
        names = raw[key]
        if (not isinstance(names, list) or not names or len(set(names)) != len(names)
                or not all(isinstance(n, str) and n for n in names)):
            raise ValueError(f"{key} must be a non-empty list of different names")
    for low, high in _BOUNDS:
        if raw[low] > raw[high]:
            raise ValueError(f"{low} must not be greater than {high}")
    for key, (low, high) in _PRESETS.items():
        presets = raw[key]
        if not isinstance(presets, list) or not presets or not all(_is_positive_int(p) for p in presets):
            raise ValueError(f"{key} must be a non-empty list of positive whole numbers")
        if not all(raw[low] <= p <= raw[high] for p in presets):
            raise ValueError(f"{key} must lie between {low} and {high}")
    if not raw["points_min"] <= raw["default_points"] <= raw["points_max"]:
        raise ValueError("default_points must lie between points_min and points_max")
    timer = raw["default_move_timer_s"]
    if type(timer) is not int or (timer != 0 and not raw["move_timer_min_s"] <= timer <= raw["move_timer_max_s"]):
        raise ValueError("default_move_timer_s must be 0 (off) or a whole number between move_timer_min_s and "
                         "move_timer_max_s")
    if not isinstance(raw["default_bot_style"], str):
        raise ValueError("default_bot_style must be text (empty for a bot without play styles)")
    for key in _LABELS:
        labels = raw[key]
        if not isinstance(labels, dict) or not all(isinstance(label, str) and label for label in labels.values()):
            raise ValueError(f"{key} must be a table of names, each with the non-empty text shown for it")


def _commands(ruleset: str) -> tuple[str, ...]:
    """The commands a dial can be set to under a built-in ruleset."""
    return game_rules(load_raw_ruleset(ruleset)).commands


def _check_names_exist(raw: dict[str, Any]) -> None:
    """Raise ``ValueError`` naming the setting that names a table, obstacle, ruleset, command, bot or play style the
    game does not have, or that leaves a bot or table preset without a label."""
    known = {"play_area_presets": load_measurements().play_areas, "obstacle_kinds": load_obstacles()}
    for key, names in known.items():
        unknown = [n for n in raw[key] if n not in names]
        if unknown:
            raise ValueError(f"{key} has unknown names: {', '.join(unknown)}; known are {', '.join(sorted(names))}")
    ruleset = raw["default_ruleset"]
    if not (BUILTIN_DIR / ruleset / MANIFEST_NAME).is_file():
        raise ValueError(f"default_ruleset must be a built-in ruleset, not {ruleset!r}")
    for built_in in sorted(manifest.parent.name for manifest in BUILTIN_DIR.glob(f"*/{MANIFEST_NAME}")):
        commands = _commands(built_in)
        if raw["timeout_dial"] not in commands:
            raise ValueError(f"timeout_dial must be a command of every ruleset ({built_in} has {', '.join(commands)}), "
                             f"not {raw['timeout_dial']!r}")
    if raw["default_play_area"] not in raw["play_area_presets"]:
        raise ValueError(f"default_play_area must be one of play_area_presets, not {raw['default_play_area']!r}")
    bots = [name for name in seat_names() if name != HUMAN]
    unknown = [name for name in raw["bots_offered"] if name not in bots]
    if unknown:
        raise ValueError(f"bots_offered has unknown bots: {', '.join(unknown)}; known are {', '.join(bots)}")
    bot, style = raw["default_bot"], raw["default_bot_style"]
    if bot not in raw["bots_offered"]:
        raise ValueError(f"default_bot must be one of bots_offered ({', '.join(raw['bots_offered'])}), not {bot!r}")
    styles = [name for name, _ in seat_styles(bot)]
    if style not in (styles or [""]):
        offered = f"one of {bot}'s play styles ({', '.join(styles)})" if styles else f"empty: {bot} has no play styles"
        raise ValueError(f"default_bot_style must be {offered}, not {style!r}")
    for key, labelled in (("bot_labels", bots), ("play_area_labels", raw["play_area_presets"])):
        missing = [name for name in labelled if name not in raw[key]]
        if missing:
            raise ValueError(f"{key} has no label for: {', '.join(missing)}")
        unknown = [name for name in raw[key] if name not in labelled]
        if unknown:
            raise ValueError(f"{key} has labels for unknown names: {', '.join(unknown)}")


def load_web_config(path: Path | None = None) -> WebConfig:
    """Read ``path`` (default: the packaged ``web.toml``); unknown, missing or senseless settings are errors,
    and so is a table preset, obstacle kind, command, default or label for something the game does not have.

    A relative ``data_dir`` is resolved against the config file's folder; the environment variable
    ``ARMADA_WEB_DATA`` replaces it.
    """
    path = path or DEFAULT_CONFIG
    with path.open("rb") as f:
        raw = tomllib.load(f)
    names = [f.name for f in fields(WebConfig)]
    unknown = sorted(set(raw) - set(names))
    if unknown:
        raise ValueError(f"unknown web settings: {', '.join(unknown)}")
    missing = [n for n in names if n not in raw]
    if missing:
        raise ValueError(f"missing web settings: {', '.join(missing)}")
    _check(raw)
    _check_names_exist(raw)
    override = os.environ.get(DATA_DIR_ENV)
    data_dir = Path(override) if override else path.parent / raw["data_dir"]
    values = {**raw, "data_dir": data_dir, **{k: tuple(raw[k]) for k in (*_PRESETS, *_NAME_LISTS)},
              **{k: MappingProxyType(dict(raw[k])) for k in _LABELS}}
    return WebConfig(**values)
