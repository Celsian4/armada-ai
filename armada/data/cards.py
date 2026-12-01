"""Load ship cards from the vendored rkbodenner/star-wars-armada-data JSON."""

from __future__ import annotations

import json
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path

CARD_DIR = Path(__file__).resolve().parents[2] / "vendor" / "star-wars-armada-data" / "data"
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

    def __hash__(self) -> int:
        return hash(self.ship_id)


@lru_cache(maxsize=None)
def _ship_index() -> dict[str, Path]:
    return {p.stem: p for p in (CARD_DIR / "ship-card").rglob("*.json")}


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
        battery={z: tuple(int(x) for x in card["attack"][z]) for z in ZONES},
        anti_squadron=tuple(int(x) for x in card["squadron-attack"]),
        speed_chart={
            int(speed): tuple(_YAW_SYMBOLS[s] for s in joints) for speed, joints in card["speed-chart"].items()
        },
        # Lower case, as the rules name token types (``defense_token.brace``); the card data capitalises them.
        defense_tokens=tuple(t.lower() for t in card["defense-tokens"]),
        slots=tuple(card.get("slots", ())),
        points=int(card["points"]),
    )
