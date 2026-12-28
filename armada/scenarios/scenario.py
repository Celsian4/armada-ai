"""Scenario files (spec 14): the ruleset, play area, fleets with starting poses and speeds, obstacles, first player.

A scenario file is TOML::

    ruleset = "amg-1.6.0"
    first_player = 0
    play_area = "core"                    # a preset name, or { width_mm = ..., depth_mm = ... }
                                          # (optionally setup_margin_x_mm / setup_margin_y_mm)
    [[fleet]]                             # player 0, then player 1
    ships = [ { card = "<ship card id>", x = 457.2, y = 80.0, heading_deg = 90.0, speed = 1 } ]
    squadrons = [ { card = "<squadron card id>", x = 400.0, y = 90.0 } ]    # optional
    [features]                            # optional: pin feature switches (name = true/false)
    damage_effects = false
    [[obstacle]]
    name = "station"                      # an obstacle in armada/data/obstacles.toml
    x = 457.2
    y = 457.2
    heading_deg = 0.0

Positions are in mm (a squadron's is the centre of its base), headings in degrees anticlockwise from +x; player 0 sits
at the y = 0 edge.
A ship or obstacle may give ``heading_rad`` (radians) in place of ``heading_deg``: written scenarios use it
for the headings that no number of degrees gives back exactly.
Errors are ``RulesetError`` naming the file and the field.

``scenario_to_toml`` writes a scenario as such a file and ``scenario_from_text`` reads one from text; a
scenario that is written and read back is equal to the original, poses included.
"""

from __future__ import annotations

import math
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from armada.data.cards import load_ship_card
from armada.data.config import PlayArea, load_measurements, load_obstacles, playable_ship_ids
from armada.data.squadrons import squadron_ids
from armada.geometry.primitives import Pose
from armada.rulesets.loader import RulesetError

SCENARIO_DIR = Path(__file__).resolve().parent
TOP_KEYS = frozenset({"title", "description", "hand_made", "ruleset", "first_player", "play_area", "fleet",
                      "obstacle", "features"})
HEADING_KEYS = frozenset({"heading_deg", "heading_rad"})  # a pose gives exactly one of these
SHIP_KEYS = frozenset({"card", "x", "y", "speed"}) | HEADING_KEYS
SQUADRON_KEYS = frozenset({"card", "x", "y"})  # a squadron faces no way and has the speed of its card
OBSTACLE_KEYS = frozenset({"name", "x", "y"}) | HEADING_KEYS
PLAY_AREA_KEYS = frozenset({"width_mm", "depth_mm", "setup_margin_x_mm", "setup_margin_y_mm"})
FLEET_KEYS = frozenset({"ships", "squadrons"})
PLAYERS = 2  # fleets in a scenario: one per player


@dataclass(frozen=True)
class ShipPlacement:
    card_id: str
    pose: Pose
    speed: int


@dataclass(frozen=True)
class SquadronPlacement:
    card_id: str
    x: float
    y: float


@dataclass(frozen=True)
class Scenario:
    ruleset: str
    play_area: PlayArea
    fleets: tuple[tuple[ShipPlacement, ...], tuple[ShipPlacement, ...]]
    obstacles: tuple[tuple[str, Pose], ...]
    first_player: int
    # Feature switches the scenario pins (``[features]``); a feature not named here is free.
    features: Mapping[str, bool] = field(default_factory=dict, hash=False)
    squadrons: tuple[tuple[SquadronPlacement, ...], tuple[SquadronPlacement, ...]] = ((), ())  # fleet by fleet

    def card_ids(self) -> tuple[str, ...]:
        """The card of every ship, fleet by fleet (a card two ships share is named twice)."""
        return tuple(ship.card_id for fleet in self.fleets for ship in fleet)

    def squadron_ids(self) -> tuple[str, ...]:
        """The card of every squadron, fleet by fleet (a card two squadrons share is named twice)."""
        return tuple(squadron.card_id for fleet in self.squadrons for squadron in fleet)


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
        given = sorted(HEADING_KEYS & t.keys())
        if len(given) != 1:
            raise self.err(f"needs exactly one of {sorted(HEADING_KEYS)}, got {given}", field)
        heading = self.number(t[given[0]], f"{field}.{given[0]}")
        return Pose(self.number(t["x"], f"{field}.x"), self.number(t["y"], f"{field}.y"),
                    math.radians(heading) if given[0] == "heading_deg" else heading)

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
        t = self.table(value, field, SHIP_KEYS, SHIP_KEYS - HEADING_KEYS)
        card_id = t["card"]
        if card_id not in playable_ship_ids():
            raise self.err(f"unknown ship card {card_id!r}: no hull lists it", f"{field}.card")
        speed = self.integer(t["speed"], f"{field}.speed")
        chart = load_ship_card(card_id).speed_chart
        if speed not in chart:
            raise self.err(f"speed {speed} is not on {card_id}'s speed chart {sorted(chart)}", f"{field}.speed")
        return ShipPlacement(card_id, self.pose(t, field), speed)

    def squadron(self, value: Any, field: str) -> SquadronPlacement:
        t = self.table(value, field, SQUADRON_KEYS, SQUADRON_KEYS)
        if t["card"] not in squadron_ids():
            raise self.err(f"unknown squadron card {t['card']!r}", f"{field}.card")
        return SquadronPlacement(t["card"], self.number(t["x"], f"{field}.x"), self.number(t["y"], f"{field}.y"))

    def obstacle(self, value: Any, field: str) -> tuple[str, Pose]:
        t = self.table(value, field, OBSTACLE_KEYS, OBSTACLE_KEYS - HEADING_KEYS)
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
        fleets, squadrons = [], []
        for p, fleet in enumerate(fleets_raw):
            f = self.table(fleet, f"fleet[{p}]", FLEET_KEYS, frozenset({"ships"}))
            ships = self.items(f["ships"], f"fleet[{p}].ships")
            if not ships:
                raise self.err("a fleet needs at least one ship", f"fleet[{p}].ships")
            fleets.append(tuple(self.ship(s, f"fleet[{p}].ships[{i}]") for i, s in enumerate(ships)))
            squadrons.append(tuple(self.squadron(s, f"fleet[{p}].squadrons[{i}]") for i, s in enumerate(
                self.items(f.get("squadrons", []), f"fleet[{p}].squadrons"))))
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
                        dict(pins), (squadrons[0], squadrons[1]))


def load_scenario(path_or_name: str | Path) -> Scenario:
    path = scenario_path(path_or_name)
    try:
        text = path.read_text(encoding="utf-8")
    except (OSError, UnicodeDecodeError) as e:
        raise RulesetError(f"cannot read scenario: {e}", file=str(path)) from e
    return scenario_from_text(text, str(path))


def scenario_from_text(text: str, name: str) -> Scenario:
    """The scenario in ``text`` (a scenario file's content), with ``load_scenario``'s checks; errors name ``name``."""
    try:
        raw = tomllib.loads(text)
    except tomllib.TOMLDecodeError as e:
        raise RulesetError(f"invalid TOML: {e}", file=name) from e
    return _Reader(name).scenario(raw)


def _toml_string(value: str) -> str:
    """``value`` as a TOML basic string."""
    out = []
    for ch in value:
        if ch in '"\\':
            out.append("\\" + ch)
        elif ch < " " or ch == "\x7f":  # the control characters TOML does not allow unescaped
            out.append(f"\\u{ord(ch):04X}")
        else:
            out.append(ch)
    return '"' + "".join(out) + '"'


def _toml_number(value: float) -> str:
    """``value`` as a TOML float that reads back as the same float."""
    return repr(float(value))


def _pose_items(pose: Pose) -> list[tuple[str, str]]:
    """A pose's key/value pairs: the heading in degrees when that reads back exactly, in radians otherwise."""
    degrees = math.degrees(pose.heading)
    heading = (("heading_deg", degrees) if math.radians(degrees) == pose.heading else ("heading_rad", pose.heading))
    return [("x", _toml_number(pose.x)), ("y", _toml_number(pose.y)), (heading[0], _toml_number(heading[1]))]


def _play_area_value(pa: PlayArea) -> str:
    """A play area as its preset's name, or as its sizes; ``ValueError`` if neither gives the same play area back."""
    m = load_measurements()
    if pa.name in m.play_areas and PlayArea.from_preset(m, pa.name) == pa:
        return _toml_string(pa.name)
    sizes = {"width_mm": pa.width_mm, "depth_mm": pa.depth_mm,
             "setup_margin_x_mm": pa.setup_x0, "setup_margin_y_mm": pa.setup_y0}
    try:
        same = PlayArea.custom(**sizes) == pa
    except ValueError:
        same = False
    if not same:
        raise ValueError(f"play area {pa!r} is neither a preset nor a custom size with centred setup margins, "
                         "so a scenario file cannot hold it")
    return "{ " + ", ".join(f"{k} = {_toml_number(v)}" for k, v in sizes.items()) + " }"


def _toml_key(name: str) -> str:
    """``name`` as a TOML key: bare when TOML allows it, otherwise quoted."""
    return name if name and all(c.isascii() and (c.isalnum() or c in "_-") for c in name) else _toml_string(name)


def scenario_to_toml(s: Scenario, title: str = "") -> str:
    """``s`` as scenario file text that ``scenario_from_text`` reads back equal to ``s``; ``title`` is kept if given."""
    lines = []
    if title:
        lines.append(f"title = {_toml_string(title)}")
    lines += [f"ruleset = {_toml_string(s.ruleset)}", f"first_player = {s.first_player}",
              f"play_area = {_play_area_value(s.play_area)}"]
    for fleet, squadrons in zip(s.fleets, s.squadrons, strict=True):
        lines += ["", "[[fleet]]", "ships = ["]
        for ship in fleet:
            items = [("card", _toml_string(ship.card_id)), *_pose_items(ship.pose), ("speed", str(ship.speed))]
            lines.append("  { " + ", ".join(f"{k} = {v}" for k, v in items) + " },")
        lines.append("]")
        if squadrons:
            lines.append("squadrons = [")
            lines += [f"  {{ card = {_toml_string(q.card_id)}, x = {_toml_number(q.x)}, y = {_toml_number(q.y)} }},"
                      for q in squadrons]
            lines.append("]")
    for name, pose in s.obstacles:
        lines += ["", "[[obstacle]]", f"name = {_toml_string(name)}"]
        lines += [f"{k} = {v}" for k, v in _pose_items(pose)]
    if s.features:
        lines += ["", "[features]"] + [f"{_toml_key(name)} = {'true' if on else 'false'}"
                                          for name, on in sorted(s.features.items())]
    return "\n".join(lines) + "\n"
