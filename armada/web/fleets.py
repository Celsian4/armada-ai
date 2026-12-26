"""The fleet catalog (the cards a player can pick, with their stats) and fleet legality.

Fleet rules come from ``fleet_rules.toml``; legality is the website's call until the engine has
fleet-building rules of its own.
"""

from __future__ import annotations

import tomllib
from collections.abc import Sequence
from dataclasses import asdict, dataclass, fields, replace
from functools import lru_cache
from pathlib import Path
from typing import Any

import armada.rules.flow  # noqa: F401  (registers the built-in flow modules a ruleset names)
from armada.data.cards import BATTERY_COLORS, load_ship_card
from armada.data.config import load_measurements, load_ship_geometry, playable_ship_ids
from armada.rules.compiler import load_ruleset
from armada.rulesets.loader import BUILTIN_DIR

RULES_FILE = Path(__file__).with_name("fleet_rules.toml")
DEFAULT_RULES = "default"  # the table every ruleset starts from
FROM_SCORING = "flotillas_hold_fleet"  # the field of FleetRules the rules file does not set


@dataclass(frozen=True)
class CardInfo:
    """One card of the catalog, with everything the fleet-building screen shows."""

    id: str
    name: str
    kind: str  # "ship" or "squadron"
    faction: str
    points: int
    size: str
    hull: int
    command: int
    squadron: int
    engineering: int
    shields: dict[str, int]  # by hull zone
    battery: dict[str, list[int]]  # by hull zone: dice counts in BATTERY_COLORS order
    anti_squadron: list[int]  # dice counts in BATTERY_COLORS order
    speed_chart: dict[int, list[int]]  # speed -> most clicks at each joint
    defense_tokens: list[str]
    base_mm: tuple[float, float]  # width, length
    hull_id: str  # the model the card is (``hull`` is the card's hull points)
    art: str  # the hull whose drawing the page shows
    flotilla: bool

    def __hash__(self) -> int:  # dict fields make the default hash fail
        return hash((self.kind, self.id))

    def to_json(self) -> dict[str, Any]:
        """Plain JSON data; ``dice_colors`` names the die colour of each count in a battery."""
        data = asdict(self)
        data["speed_chart"] = {str(speed): joints for speed, joints in self.speed_chart.items()}
        data["base_mm"] = list(self.base_mm)
        data["dice_colors"] = list(BATTERY_COLORS)
        return data


def _ship_info(ship_id: str) -> CardInfo:
    card = load_ship_card(ship_id)
    geometry = load_ship_geometry(ship_id)
    base = load_measurements().bases[geometry.base_size]
    return CardInfo(
        id=ship_id,
        name=card.name,
        kind="ship",
        faction=card.faction,
        points=card.points,
        size=card.size,
        hull=card.hull,
        command=card.command,
        squadron=card.squadron,
        engineering=card.engineering,
        shields=dict(card.shields),
        battery={zone: list(dice) for zone, dice in card.battery.items()},
        anti_squadron=list(card.anti_squadron),
        speed_chart={speed: list(joints) for speed, joints in card.speed_chart.items()},
        defense_tokens=list(card.defense_tokens),
        base_mm=(base.width_mm, base.length_mm),
        hull_id=geometry.hull,
        art=geometry.art,
        flotilla=card.flotilla,
    )


@lru_cache(maxsize=None)
def _catalog() -> tuple[CardInfo, ...]:
    return tuple(_ship_info(ship_id) for ship_id in playable_ship_ids())  # the engine can only place these


def catalog() -> list[CardInfo]:
    """Every card a player can put in a fleet, by id. Ships only until the engine has squadrons."""
    return list(_catalog())


@dataclass(frozen=True)
class FleetRules:
    one_faction: bool  # every card belongs to the side the player chose
    factions: tuple[str, ...]  # the sides a player can choose
    max_flotillas: int  # the most flotillas a fleet may hold; 0: no limit
    # From the ruleset's scoring, not from the rules file: False when a fleet of only flotillas is destroyed.
    flotillas_hold_fleet: bool = True

    def to_json(self) -> dict[str, Any]:
        return {"one_faction": self.one_faction, "factions": list(self.factions), "max_flotillas": self.max_flotillas}


def _rules_from(table: dict[str, Any], name: str) -> FleetRules:
    if type(table["one_faction"]) is not bool:
        raise ValueError(f"fleet rules [{name}]: one_faction must be true or false")
    factions = table["factions"]
    if (not isinstance(factions, list) or not factions or len(set(factions)) != len(factions)
            or not all(isinstance(f, str) and f for f in factions)):
        raise ValueError(f"fleet rules [{name}]: factions must be a non-empty list of different names")
    most = table["max_flotillas"]
    if type(most) is not int or most < 0:
        raise ValueError(f"fleet rules [{name}]: max_flotillas must be a whole number, 0 or more")
    return FleetRules(one_faction=table["one_faction"], factions=tuple(factions), max_flotillas=most)


def load_fleet_rules(path: Path | None = None) -> dict[str, FleetRules]:
    """Read ``path`` (default: the packaged ``fleet_rules.toml``) into rules by table name.

    Each ruleset table is laid over ``[default]``. Unknown or senseless settings are errors.
    """
    with (path or RULES_FILE).open("rb") as f:
        raw = tomllib.load(f)
    names = {f.name for f in fields(FleetRules)} - {FROM_SCORING}
    for name, table in raw.items():
        unknown = sorted(set(table) - names) if isinstance(table, dict) else [name]
        if unknown:
            raise ValueError(f"fleet rules [{name}]: unknown settings: {', '.join(unknown)}")
    default = raw.get(DEFAULT_RULES)
    if default is None or set(default) != names:
        raise ValueError(f"fleet rules need a [{DEFAULT_RULES}] table with: {', '.join(sorted(names))}")
    return {name: _rules_from({**default, **table}, name) for name, table in raw.items()}


@lru_cache(maxsize=None)
def _packaged_rules() -> dict[str, FleetRules]:
    return load_fleet_rules()


@lru_cache(maxsize=None)
def _flotillas_hold_fleet(ruleset_id: str) -> bool:
    return load_ruleset(ruleset_id).scoring.flotillas_hold_fleet


def fleet_rules(ruleset_id: str) -> FleetRules:
    """The fleet rules of a ruleset: its own table when it has one, otherwise the default; for a builtin ruleset,
    also what its scoring says about a fleet of only flotillas."""
    tables = _packaged_rules()
    rules = tables.get(ruleset_id, tables[DEFAULT_RULES])
    if not (BUILTIN_DIR / ruleset_id).is_dir():
        return rules
    return replace(rules, flotillas_hold_fleet=_flotillas_hold_fleet(ruleset_id))


def check_fleet(card_ids: Sequence[str], faction: str, points_limit: int, rules: FleetRules) -> list[str]:
    """What is wrong with a fleet, as plain sentences; an empty list means it is legal."""
    problems: list[str] = []
    if faction not in rules.factions:
        problems.append(f"{faction!r} is not a side in this game; choose one of: {', '.join(rules.factions)}.")
    by_id = {card.id: card for card in _catalog()}
    cards = [by_id[i] for i in card_ids if i in by_id]
    for unknown in dict.fromkeys(i for i in card_ids if i not in by_id):
        problems.append(f"{unknown!r} is not a card you can play.")
    if not any(card.kind == "ship" for card in cards):
        problems.append("A fleet needs at least one ship.")
    elif not rules.flotillas_hold_fleet and all(card.flotilla for card in cards if card.kind == "ship"):
        problems.append("A fleet needs at least one ship that is not a flotilla.")
    if rules.one_faction and faction in rules.factions:
        for card in dict.fromkeys(c for c in cards if c.faction != faction):
            problems.append(f"{card.name} belongs to the {card.faction}, not the {faction}.")
    flotillas = sum(card.flotilla for card in cards)
    if rules.max_flotillas and flotillas > rules.max_flotillas:
        problems.append(f"A fleet may hold at most {rules.max_flotillas} flotillas; this one has {flotillas}.")
    total = sum(card.points for card in cards)
    if total > points_limit:
        problems.append(f"The fleet costs {total} points; the limit is {points_limit}.")
    return problems


def auto_fleet(faction: str, points_limit: int, rules: FleetRules) -> tuple[str, ...]:
    """A legal fleet for a bot seat, the same one every time.

    Takes the faction's cards most expensive first (ties by id), adding copies of each while the
    fleet stays legal. Where flotillas alone are no fleet, they are taken after the other cards.
    Raises ``ValueError`` when no legal fleet fits.
    """
    fleet: list[str] = []
    costed = (c for c in _catalog() if c.faction == faction and c.points > 0)  # a free card would never stop fitting

    def late(c) -> bool:
        return c.flotilla and not rules.flotillas_hold_fleet

    for card in sorted(costed, key=lambda c: (late(c), -c.points, c.id)):
        while not check_fleet([*fleet, card.id], faction, points_limit, rules):
            fleet.append(card.id)
    if not fleet:
        raise ValueError(f"no legal fleet for the {faction} within {points_limit} points")
    return tuple(fleet)
