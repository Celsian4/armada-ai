"""Load ship cards: our own JSON files over the vendored rkbodenner/star-wars-armada-data ones."""

from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

CARD_DIR = Path(__file__).resolve().parents[2] / "vendor" / "star-wars-armada-data" / "data"
OWN_CARD_DIR = Path(__file__).resolve().parent / "ship_cards"  # our additions and corrections; vendor/ is not edited
ZONES = ("front", "left", "right", "rear")
_YAW_SYMBOLS = {"-": 0, "|": 1, "||": 2}
BATTERY_COLORS = ("red", "blue", "black")  # the die color of each count in a battery or anti-squadron armament


@dataclass(frozen=True)
class ShipCard:
    ship_id: str
    name: str
    faction: str
    size: str
    hull: int
    command: int
    squadron: int
    engineering: int
    shields: dict[str, int]
    battery: dict[str, tuple[int, int, int]]  # dice counts in BATTERY_COLORS order
    anti_squadron: tuple[int, int, int]
    speed_chart: dict[int, tuple[int, ...]]  # speed -> max clicks per joint
    defense_tokens: tuple[str, ...]
    slots: tuple[str, ...]
    points: int
    flotilla: bool = False

    def __hash__(self) -> int:
        return hash(self.ship_id)


def _triple(counts: list[str | int]) -> tuple[int, int, int]:
    """One armament's dice counts, in BATTERY_COLORS order."""
    if len(counts) != len(BATTERY_COLORS):
        raise ValueError(f"an armament needs {len(BATTERY_COLORS)} dice counts, got {counts!r}")
    red, blue, black = (int(x) for x in counts)
    return red, blue, black


def folder_index(folder: Path, what: str) -> dict[str, Path]:
    """The JSON files in ``folder`` and below, by name without ending. ``what`` is what each holds ("ship card"), for
    the ValueError when a name is there twice."""
    index: dict[str, Path] = {}
    for path in sorted(folder.rglob("*.json")):
        if path.stem in index:
            raise ValueError(f"{what} {path.stem!r} is in two files: {index[path.stem]} and {path}")
        index[path.stem] = path
    return index


@lru_cache(maxsize=None)
def _ship_index() -> dict[str, Path]:
    return folder_index(CARD_DIR / "ship-card", "ship card") | folder_index(OWN_CARD_DIR, "ship card")


def card_sources() -> dict[str, Path]:
    """The file each ship card is read from, by ship id."""
    return dict(_ship_index())


def ship_ids() -> list[str]:
    return sorted(_ship_index())


@lru_cache(maxsize=None)
def load_ship_card(ship_id: str) -> ShipCard:
    raw = json.loads(_ship_index()[ship_id].read_text())
    card = raw[0] if isinstance(raw, list) else raw
    return ShipCard(
        ship_id=ship_id,
        name=card["name"],
        faction=card["faction"],
        size=card["size"],
        hull=int(card["hull"]),
        command=int(card["command"]),
        squadron=int(card["squadron"]),
        engineering=int(card["engineering"]),
        shields={z: int(card["shield"][z]) for z in ZONES},
        battery={z: _triple(card["attack"][z]) for z in ZONES},
        anti_squadron=_triple(card["squadron-attack"]),
        speed_chart={
            int(speed): tuple(_YAW_SYMBOLS[s] for s in joints) for speed, joints in card["speed-chart"].items()
        },
        # Lower case, as the rules name token types (``defense_token.brace``); the card data capitalises them.
        defense_tokens=tuple(t.lower() for t in card["defense-tokens"]),
        slots=tuple(card.get("slots", ())),
        points=int(card["points"]),
        flotilla=bool(card.get("flotilla", False)),
    )
