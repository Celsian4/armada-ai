"""Load the squadron cards, the table of their keywords and the settings of the spots suggested to them.

One JSON file per card in ``squadron_cards/<faction>/``, named by the card's id. The values started from
``squadronFactory.ts`` of Flagship (https://github.com/videege/flagship, MIT, notice in ``ship_cards/SOURCES.md``)
and were checked against pictures of the cards (``docs/reference/squadron-card-check.md``).

Every key of a file is checked: an unknown one, a value no card can have, a keyword the table does not have or
ability text, which has no rules yet, is a ValueError that names the file, as is a file that is not JSON or TOML.
"""

from __future__ import annotations

import json
import math
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from types import MappingProxyType

from armada.data.cards import BATTERY_COLORS, folder_index

SQUADRON_CARD_DIR = Path(__file__).resolve().parent / "squadron_cards"
KEYWORD_FILE = Path(__file__).resolve().parent / "squadron_keywords.toml"
SPOTS_FILE = Path(__file__).resolve().parent / "squadron_spots.toml"
FACTIONS = ("Galactic Empire", "Rebel Alliance", "Galactic Republic", "Separatist Alliance")
DEFENSE_TOKENS = ("brace", "evade", "scatter")  # the types a squadron card may have


@dataclass(frozen=True)
class SquadronCard:
    squadron_id: str
    name: str
    faction: str
    type: str  # the drawing, and which cards count as the same type of squadron
    unique: bool
    irregular: bool  # one model on a single peg
    speed: int
    hull: int
    anti_squadron: tuple[int, int, int]  # dice counts in BATTERY_COLORS order
    battery: tuple[int, int, int]
    defense_tokens: tuple[str, ...]
    keywords: tuple[tuple[str, int], ...]  # (name, value) sorted by name; the value is 1 for one without a number
    points: int
    text: str  # empty: a card with an ability of its own is refused


@dataclass(frozen=True)
class Keyword:
    name: str
    title: str
    numbered: bool  # printed with a number
    help: str
    works: bool  # False for one that has no effect in this game yet


@dataclass(frozen=True)
class SpotSettings:
    """How spots are suggested, and where a squadron may be deployed (``squadron_spots.toml`` explains each value)."""

    max_spots: int
    ring_directions: int
    contact_gap_mm: float
    search_angles_deg: tuple[float, ...]
    placement_step_mm: float
    deployment_distance: int  # the distance band of a friendly ship within which a squadron is placed at setup


# What each file holds, by key: the fields of the class but the id or name, which the file's or table's name gives.
_CARD_KEYS = {
    "name": str, "faction": str, "type": str, "unique": bool, "irregular": bool, "speed": int, "hull": int,
    "anti_squadron": list, "battery": list, "defense_tokens": list, "keywords": dict, "points": int, "text": str,
}
_KEYWORD_KEYS = {"title": str, "numbered": bool, "help": str, "works": bool}
_SPOT_KEYS = {
    "max_spots": int, "ring_directions": int, "contact_gap_mm": float, "search_angles_deg": list,
    "placement_step_mm": float, "deployment_distance": int,
}


def _check_keys(raw: dict, kinds: Mapping[str, type], where: str) -> None:
    for key in raw:
        if key not in kinds:
            raise ValueError(f"{where}: unknown key {key!r}")
    for key, kind in kinds.items():
        if key not in raw:
            raise ValueError(f"{where}: missing key {key!r}")
        if type(raw[key]) is not kind:  # not isinstance: a bool is no number
            raise ValueError(f"{where}: {key!r} must be {kind.__name__}, got {raw[key]!r}")


def _read_toml(path: Path) -> dict:
    with path.open("rb") as f:
        try:
            return tomllib.load(f)
        except ValueError as e:
            raise ValueError(f"{path}: {e}") from e


def _read_card(path: Path) -> dict:
    try:
        raw = json.loads(path.read_text())
    except ValueError as e:
        raise ValueError(f"{path}: {e}") from e
    if not isinstance(raw, dict):
        raise ValueError(f"{path}: a card file must hold a JSON object, got {raw!r}")
    return raw


def _check_least(raw: dict, key: str, least: int, where: str) -> None:
    if raw[key] < least:
        raise ValueError(f"{where}: {key!r} must be {least} or more, got {raw[key]}")


def _dice(raw: dict, key: str, path: Path) -> tuple[int, int, int]:
    counts = raw[key]
    if len(counts) != len(BATTERY_COLORS) or any(type(n) is not int or n < 0 for n in counts):
        raise ValueError(f"{path}: {key!r} needs {len(BATTERY_COLORS)} dice counts, got {counts!r}")
    red, blue, black = counts
    return red, blue, black


def _keywords(raw: dict, path: Path) -> tuple[tuple[str, int], ...]:
    known = squadron_keywords()
    for name, value in raw["keywords"].items():
        if name not in known:
            raise ValueError(f"{path}: unknown keyword {name!r}")
        if type(value) is not int or value < 1:
            raise ValueError(f"{path}: keyword {name!r} must be a whole number from 1, got {value!r}")
        if value != 1 and not known[name].numbered:
            raise ValueError(f"{path}: keyword {name!r} takes no number, got {value!r} (write 1)")
    return tuple(sorted(raw["keywords"].items()))


@lru_cache(maxsize=None)
def squadron_keywords() -> Mapping[str, Keyword]:
    """Every squadron keyword, by name."""
    raw = _read_toml(KEYWORD_FILE)
    for name, table in raw.items():
        _check_keys(table, _KEYWORD_KEYS, f"{KEYWORD_FILE}: [{name}]")
    return MappingProxyType({name: Keyword(name=name, **table) for name, table in raw.items()})


@lru_cache(maxsize=None)
def squadron_spots() -> SpotSettings:
    """How spots are suggested to a squadron that moves or is placed."""
    raw, where = _read_toml(SPOTS_FILE), str(SPOTS_FILE)
    _check_keys(raw, _SPOT_KEYS, where)
    _check_least(raw, "max_spots", 1, where)
    _check_least(raw, "ring_directions", 0, where)
    _check_least(raw, "deployment_distance", 1, where)
    for key in ("contact_gap_mm", "placement_step_mm"):
        if not 0 < raw[key] < math.inf:
            raise ValueError(f"{where}: {key!r} must be a number above 0, got {raw[key]}")
    angles = tuple(raw["search_angles_deg"])
    if (any(type(a) is not float or not 0 < a <= 180 for a in angles)
            or any(a >= b for a, b in zip(angles, angles[1:]))):
        raise ValueError(f"{where}: 'search_angles_deg' must be rising numbers above 0 and up to 180, got {angles}")
    return SpotSettings(**raw | {"search_angles_deg": angles})


@lru_cache(maxsize=None)
def _squadron_index() -> dict[str, Path]:
    return folder_index(SQUADRON_CARD_DIR, "squadron card")


def squadron_ids() -> list[str]:
    return sorted(_squadron_index())


@lru_cache(maxsize=None)
def load_squadron_card(squadron_id: str) -> SquadronCard:
    path = _squadron_index()[squadron_id]
    raw = _read_card(path)
    _check_keys(raw, _CARD_KEYS, str(path))
    if not raw["name"].strip():
        raise ValueError(f"{path}: 'name' is empty")
    if raw["faction"] not in FACTIONS:
        raise ValueError(f"{path}: 'faction' must be one of {', '.join(FACTIONS)}, got {raw['faction']!r}")
    for key in ("speed", "hull", "points"):
        _check_least(raw, key, 1, str(path))
    for token in raw["defense_tokens"]:
        if token not in DEFENSE_TOKENS:
            raise ValueError(f"{path}: a squadron has no defense token {token!r}, only {', '.join(DEFENSE_TOKENS)}")
    if raw["text"]:
        raise ValueError(f"{path}: 'text' must be empty: a card with an ability of its own has no rules yet")
    return SquadronCard(squadron_id=squadron_id, **raw | {
        "anti_squadron": _dice(raw, "anti_squadron", path),
        "battery": _dice(raw, "battery", path),
        "defense_tokens": tuple(raw["defense_tokens"]),
        "keywords": _keywords(raw, path),
    })
