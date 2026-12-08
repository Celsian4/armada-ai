"""Scenario files (spec 14): the ruleset, play area, fleets with starting poses and speeds, obstacles, first player.

A scenario file is TOML::

    ruleset = "amg-1.6.0"
    first_player = 0
    play_area = "core"                    # a preset name, or { width_mm = ..., depth_mm = ... }
                                          # (optionally setup_margin_x_mm / setup_margin_y_mm)
    [[fleet]]                             # player 0, then player 1
    ships = [ { card = "<ship card id>", x = 457.2, y = 80.0, heading_deg = 90.0, speed = 1 } ]
    [features]                            # optional: pin feature switches (name = true/false)
    damage_effects = false
    [[obstacle]]
    name = "station"                      # an obstacle in armada/data/obstacles.toml
    x = 457.2
    y = 457.2
    heading_deg = 0.0

Positions are in mm, headings in degrees anticlockwise from +x; player 0 sits at the y = 0 edge.
Errors are ``RulesetError`` naming the file and the field.
"""

from __future__ import annotations

import math
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from armada.data.cards import load_ship_card, ship_ids
from armada.data.config import PlayArea, load_measurements, load_obstacles
from armada.geometry.primitives import Pose
from armada.rulesets.loader import RulesetError

SCENARIO_DIR = Path(__file__).resolve().parent
TOP_KEYS = frozenset({"title", "description", "hand_made", "ruleset", "first_player", "play_area", "fleet",
                      "obstacle", "features"})
SHIP_KEYS = frozenset({"card", "x", "y", "heading_deg", "speed"})
OBSTACLE_KEYS = frozenset({"name", "x", "y", "heading_deg"})
PLAY_AREA_KEYS = frozenset({"width_mm", "depth_mm", "setup_margin_x_mm", "setup_margin_y_mm"})
PLAYERS = 2  # fleets in a scenario: one per player


@dataclass(frozen=True)
class ShipPlacement:
    card_id: str
    pose: Pose
    speed: int


@dataclass(frozen=True)
class Scenario:
    ruleset: str
    play_area: PlayArea
    fleets: tuple[tuple[ShipPlacement, ...], tuple[ShipPlacement, ...]]
    obstacles: tuple[tuple[str, Pose], ...]
    first_player: int
    # Feature switches the scenario pins (``[features]``); a feature not named here is free.
    features: Mapping[str, bool] = field(default_factory=dict, hash=False)


def scenario_path(path_or_name: str | Path) -> Path:
    """A bare name (no folder, no suffix) is ``armada/scenarios/<name>.toml``; anything else is a path."""
    p = Path(path_or_name)
    if isinstance(path_or_name, str) and len(p.parts) == 1 and not p.suffix:
        return SCENARIO_DIR / f"{path_or_name}.toml"
    return p


class _Reader:
    def __init__(self, file: str):
        self.file = file

    def err(self, message: str, field: str) -> RulesetError:
        return RulesetError(message, file=self.file, field=field)

    def table(self, value: Any, field: str, keys: frozenset[str], required: frozenset[str]) -> dict:
        if not isinstance(value, dict):
            raise self.err(f"must be a table, got {value!r}", field)
        for k in sorted(value):
            if k not in keys:
                raise self.err(f"unknown key {k!r}", f"{field}.{k}" if field else k)
        for k in sorted(required - value.keys()):
            raise self.err(f"missing key {k!r}", f"{field}.{k}" if field else k)
        return value

    def number(self, value: Any, field: str) -> float:
        if isinstance(value, bool) or not isinstance(value, (int, float)):
            raise self.err(f"must be a number, got {value!r}", field)
        return float(value)

    def integer(self, value: Any, field: str) -> int:
        if isinstance(value, bool) or not isinstance(value, int):
            raise self.err(f"must be an integer, got {value!r}", field)
        return value

    def items(self, value: Any, field: str) -> list:
        if not isinstance(value, list):
            raise self.err(f"must be a list, got {value!r}", field)
        return value

    def pose(self, t: dict, field: str) -> Pose:
        return Pose(self.number(t["x"], f"{field}.x"), self.number(t["y"], f"{field}.y"),
                    math.radians(self.number(t["heading_deg"], f"{field}.heading_deg")))

    def play_area(self, value: Any) -> PlayArea:
        if isinstance(value, str):
            m = load_measurements()
            if value not in m.play_areas:
                raise self.err(f"unknown play area preset {value!r}; presets are {sorted(m.play_areas)}", "play_area")
            return PlayArea.from_preset(m, value)
        t = self.table(value, "play_area", PLAY_AREA_KEYS, frozenset({"width_mm", "depth_mm"}))
        sizes = {k: self.number(t[k], f"play_area.{k}") for k in sorted(t)}
        try:
            return PlayArea.custom(**sizes)
        except ValueError as e:
            raise self.err(str(e), "play_area") from None

    def ship(self, value: Any, field: str) -> ShipPlacement:
        t = self.table(value, field, SHIP_KEYS, SHIP_KEYS)
        card_id = t["card"]
        if card_id not in ship_ids():
            raise self.err(f"unknown ship card {card_id!r}", f"{field}.card")
        speed = self.integer(t["speed"], f"{field}.speed")
        chart = load_ship_card(card_id).speed_chart
        if speed not in chart:
            raise self.err(f"speed {speed} is not on {card_id}'s speed chart {sorted(chart)}", f"{field}.speed")
        return ShipPlacement(card_id, self.pose(t, field), speed)

    def obstacle(self, value: Any, field: str) -> tuple[str, Pose]:
        t = self.table(value, field, OBSTACLE_KEYS, OBSTACLE_KEYS)
        known = load_obstacles()
        if t["name"] not in known:
            raise self.err(f"unknown obstacle {t['name']!r}; obstacles are {sorted(known)}", f"{field}.name")
        return t["name"], self.pose(t, field)

    def scenario(self, raw: dict) -> Scenario:
        t = self.table(raw, "", TOP_KEYS, frozenset({"ruleset", "first_player", "play_area", "fleet"}))
        if not isinstance(t["ruleset"], str):
            raise self.err(f"must be a ruleset id, got {t['ruleset']!r}", "ruleset")
        fleets_raw = self.items(t["fleet"], "fleet")
        if len(fleets_raw) != PLAYERS:
            raise self.err(f"needs one [[fleet]] per player ({PLAYERS}), got {len(fleets_raw)}", "fleet")
        fleets = []
        for p, fleet in enumerate(fleets_raw):
            f = self.table(fleet, f"fleet[{p}]", frozenset({"ships"}), frozenset({"ships"}))
            ships = self.items(f["ships"], f"fleet[{p}].ships")
            if not ships:
                raise self.err("a fleet needs at least one ship", f"fleet[{p}].ships")
            fleets.append(tuple(self.ship(s, f"fleet[{p}].ships[{i}]") for i, s in enumerate(ships)))
        first = self.integer(t["first_player"], "first_player")
        if first not in range(PLAYERS):
            raise self.err(f"must be a player index below {PLAYERS}, got {first}", "first_player")
        obstacles = tuple(self.obstacle(o, f"obstacle[{i}]")
                          for i, o in enumerate(self.items(t.get("obstacle", []), "obstacle")))
        pins = t.get("features", {})
        if not isinstance(pins, dict):
            raise self.err(f"must be a table, got {pins!r}", "features")
        for name, value in pins.items():
            if not isinstance(value, bool):
                raise self.err(f"must be true or false, got {value!r}", f"features.{name}")
        return Scenario(t["ruleset"], self.play_area(t["play_area"]), (fleets[0], fleets[1]), obstacles, first,
                        dict(pins))


def load_scenario(path_or_name: str | Path) -> Scenario:
    path = scenario_path(path_or_name)
    try:
        with path.open("rb") as f:
            raw = tomllib.load(f)
    except tomllib.TOMLDecodeError as e:
        raise RulesetError(f"invalid TOML: {e}", file=str(path)) from e
    except OSError as e:
        raise RulesetError(f"cannot read scenario: {e}", file=str(path)) from e
    return _Reader(str(path)).scenario(raw)
