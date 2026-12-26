"""Load the squadron cards and the table of their keywords.

One JSON file per card in ``squadron_cards/<faction>/``, named by the card's id. The values started from
``squadronFactory.ts`` of Flagship (https://github.com/videege/flagship, MIT, notice in ``ship_cards/SOURCES.md``)
and were checked against pictures of the cards (``docs/reference/squadron-card-check.md``).

Every key of a file is checked: an unknown one, a keyword the table does not have or ability text, which has no
rules yet, is a ValueError that names the file.
"""

from __future__ import annotations

import json
import tomllib
from collections.abc import Mapping
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from types import MappingProxyType

from armada.data.cards import BATTERY_COLORS

SQUADRON_CARD_DIR = Path(__file__).resolve().parent / "squadron_cards"
KEYWORD_FILE = Path(__file__).resolve().parent / "squadron_keywords.toml"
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


# What each file holds, by key: the fields of the class but the id or name, which the file's or table's name gives.
_CARD_KEYS = {
    "name": str, "faction": str, "type": str, "unique": bool, "irregular": bool, "speed": int, "hull": int,
    "anti_squadron": list, "battery": list, "defense_tokens": list, "keywords": dict, "points": int, "text": str,
}
_KEYWORD_KEYS = {"title": str, "numbered": bool, "help": str, "works": bool}


def _check_keys(raw: dict, kinds: Mapping[str, type], where: str) -> None:
    for key in raw:
        if key not in kinds:
            raise ValueError(f"{where}: unknown key {key!r}")
    for key, kind in kinds.items():
        if key not in raw:
            raise ValueError(f"{where}: missing key {key!r}")
        if type(raw[key]) is not kind:  # not isinstance: a bool is no number
            raise ValueError(f"{where}: {key!r} must be {kind.__name__}, got {raw[key]!r}")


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
    with KEYWORD_FILE.open("rb") as f:
        raw = tomllib.load(f)
    for name, table in raw.items():
        _check_keys(table, _KEYWORD_KEYS, f"{KEYWORD_FILE}: [{name}]")
    return MappingProxyType({name: Keyword(name=name, **table) for name, table in raw.items()})


@lru_cache(maxsize=None)
def _squadron_index() -> dict[str, Path]:
    index: dict[str, Path] = {}
    for path in sorted(SQUADRON_CARD_DIR.rglob("*.json")):
        if path.stem in index:
            raise ValueError(f"squadron card {path.stem!r} is in two files: {index[path.stem]} and {path}")
        index[path.stem] = path
    return index


def squadron_ids() -> list[str]:
    return sorted(_squadron_index())


@lru_cache(maxsize=None)
def load_squadron_card(squadron_id: str) -> SquadronCard:
    path = _squadron_index()[squadron_id]
    raw = json.loads(path.read_text())
    _check_keys(raw, _CARD_KEYS, str(path))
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
