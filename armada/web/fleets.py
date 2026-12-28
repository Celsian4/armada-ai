"""The fleet catalog (the ships and squadrons a player can pick, with their stats), fleet legality and bots' fleets.

Fleet rules come from ``fleet_rules.toml``; legality is the website's call until the engine has
fleet-building rules of its own.
"""

from __future__ import annotations

import math
import tomllib
from collections import Counter
from collections.abc import Iterable, Mapping, Sequence
from dataclasses import asdict, dataclass, field, fields, replace
from functools import lru_cache
from pathlib import Path
from types import MappingProxyType
from typing import Any

import armada.rules.flow  # noqa: F401  (registers the built-in flow modules a ruleset names)
from armada.data.cards import BATTERY_COLORS, load_ship_card
from armada.data.config import load_measurements, load_ship_geometry, playable_ship_ids
from armada.data.squadrons import load_squadron_card, squadron_ids, squadron_keywords
from armada.rules.compiler import load_ruleset
from armada.rulesets.loader import BUILTIN_DIR

RULES_FILE = Path(__file__).with_name("fleet_rules.toml")
DEFAULT_RULES = "default"  # the table every ruleset starts from
FROM_SCORING = "flotillas_hold_fleet"  # the field of FleetRules the rules file does not set


@dataclass(frozen=True)
class CardInfo:
    """One ship card of the catalog, with everything the fleet-building screen shows."""

    id: str
    name: str
    kind: str  # "ship"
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


@dataclass(frozen=True)
class SquadronInfo:
    """One squadron card of the catalog, with everything the fleet-building screen shows."""

    id: str
    name: str
    kind: str  # "squadron"
    faction: str
    type: str  # which cards count as the same type of squadron, and the drawing
    unique: bool
    irregular: bool  # one model on a single peg
    speed: int
    hull: int
    anti_squadron: list[int]  # dice counts in BATTERY_COLORS order
    battery: list[int]  # dice counts in BATTERY_COLORS order
    defense_tokens: list[str]
    keywords: list[dict[str, Any]]  # name, title, value (None for one without a number), help, works
    points: int

    def __hash__(self) -> int:  # list fields make the default hash fail
        return hash((self.kind, self.id))

    def to_json(self) -> dict[str, Any]:
        """Plain JSON data; ``dice_colors`` names the die colour of each count in a battery."""
        return {**asdict(self), "dice_colors": list(BATTERY_COLORS)}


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


def _squadron_info(squadron_id: str) -> SquadronInfo:
    card, known = load_squadron_card(squadron_id), squadron_keywords()
    return SquadronInfo(
        id=squadron_id,
        name=card.name,
        kind="squadron",
        faction=card.faction,
        type=card.type,
        unique=card.unique,
        irregular=card.irregular,
        speed=card.speed,
        hull=card.hull,
        anti_squadron=list(card.anti_squadron),
        battery=list(card.battery),
        defense_tokens=list(card.defense_tokens),
        keywords=[{"name": name, "title": known[name].title, "value": value if known[name].numbered else None,
                   "help": known[name].help, "works": known[name].works} for name, value in card.keywords],
        points=card.points,
    )


@lru_cache(maxsize=None)
def _catalog() -> tuple[CardInfo | SquadronInfo, ...]:
    return (*(_ship_info(ship_id) for ship_id in playable_ship_ids()),  # the engine can only place these
            *(_squadron_info(squadron_id) for squadron_id in squadron_ids()))


def catalog() -> list[CardInfo | SquadronInfo]:
    """Every card a player can put in a fleet: the ships by id, then the squadrons by id. Whether a game has squadrons
    is its settings' to say."""
    return list(_catalog())


def _ships() -> dict[str, CardInfo]:
    return {card.id: card for card in _catalog() if isinstance(card, CardInfo)}


def _squadrons() -> dict[str, SquadronInfo]:
    return {card.id: card for card in _catalog() if isinstance(card, SquadronInfo)}


@dataclass(frozen=True)
class FleetRules:
    one_faction: bool  # every card belongs to the side the player chose
    factions: tuple[str, ...]  # the sides a player can choose
    max_flotillas: int  # the most flotillas a fleet may hold; 0: no limit
    squadron_share: tuple[int, int]  # the most of the point limit squadrons may cost, as a fraction, rounded up
    points_per_ace: int  # one unique squadron with defense tokens for every so many points of the limit
    unique_squadrons: bool  # a unique squadron once in a fleet, and one unique squadron of an irregular type
    squadrons_per_setup_turn: int  # squadrons placed in one turn of setup, in place of one ship
    setup_scan_step_mm: float  # how far apart the places are where setup looks for room for a squadron
    setup_scan_heading_deg: float  # how far apart the headings are at which it looks for room for a ship
    bot_squadron_share: float  # the part of the point limit a bot's ships leave for its squadrons
    bot_squadrons: Mapping[str, tuple[str, ...]] = field(hash=False)  # by side: the cards a bot takes, in turn
    # From the ruleset's scoring, not from the rules file: False when a fleet of only flotillas is destroyed.
    flotillas_hold_fleet: bool = True

    def to_json(self) -> dict[str, Any]:
        """What the fleet-building screen needs; how bots choose is not part of it."""
        return {"one_faction": self.one_faction, "factions": list(self.factions), "max_flotillas": self.max_flotillas,
                "squadron_share": list(self.squadron_share), "points_per_ace": self.points_per_ace,
                "unique_squadrons": self.unique_squadrons}


def _bot_squadrons(lists: Any, factions: Sequence[str], where: str) -> Mapping[str, tuple[str, ...]]:
    """The squadrons bots take, by side; ``ValueError`` unless every side has some, all of them its own."""
    if not isinstance(lists, dict) or not set(factions) <= set(lists):
        raise ValueError(f"{where}: bot_squadrons must be a table with a list for each of: {', '.join(factions)}")
    known = _squadrons()
    for faction, cards in lists.items():
        if (not isinstance(cards, list) or not cards
                or not all(isinstance(card, str) and card in known and known[card].faction == faction
                           for card in cards)):
            raise ValueError(f"{where}: bot_squadrons {faction!r} must be a non-empty list of that side's "
                             "squadrons")
    return MappingProxyType({faction: tuple(cards) for faction, cards in lists.items()})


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
    share = table["squadron_share"]
    if (not isinstance(share, list) or len(share) != 2 or not all(type(n) is int and n > 0 for n in share)
            or share[0] > share[1]):
        raise ValueError(f"fleet rules [{name}]: squadron_share must be two whole numbers above 0, the first not the "
                         "larger: [1, 3] is a third")
    for key in ("points_per_ace", "squadrons_per_setup_turn"):
        if type(table[key]) is not int or table[key] < 1:
            raise ValueError(f"fleet rules [{name}]: {key} must be a whole number, 1 or more")
    if type(table["unique_squadrons"]) is not bool:
        raise ValueError(f"fleet rules [{name}]: unique_squadrons must be true or false")
    for key in ("setup_scan_step_mm", "setup_scan_heading_deg"):
        if type(table[key]) not in (int, float) or not 0 < table[key] < math.inf:
            raise ValueError(f"fleet rules [{name}]: {key} must be a number above 0")
    bot_share = table["bot_squadron_share"]
    if type(bot_share) not in (int, float) or not 0 <= bot_share < 1:
        raise ValueError(f"fleet rules [{name}]: bot_squadron_share must be a number from 0 up to, but not, 1")
    return FleetRules(one_faction=table["one_faction"], factions=tuple(factions), max_flotillas=most,
                      squadron_share=(share[0], share[1]), points_per_ace=table["points_per_ace"],
                      unique_squadrons=table["unique_squadrons"],
                      squadrons_per_setup_turn=table["squadrons_per_setup_turn"],
                      setup_scan_step_mm=table["setup_scan_step_mm"],
                      setup_scan_heading_deg=table["setup_scan_heading_deg"],
                      bot_squadron_share=bot_share,
                      bot_squadrons=_bot_squadrons(table["bot_squadrons"], factions, f"fleet rules [{name}]"))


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


def squadron_points(points_limit: int, rules: FleetRules) -> int:
    """The most points squadrons may cost in a fleet of ``points_limit``: their share of it, rounded up."""
    part, whole = rules.squadron_share
    return -(-points_limit * part // whole)


def _listed(names: Sequence[str]) -> str:
    """``names`` (two or more) as a sentence lists them: "A, B and C"."""
    return f"{', '.join(names[:-1])} and {names[-1]}"


def _wrong_side(cards: Iterable[CardInfo | SquadronInfo], faction: str, rules: FleetRules) -> list[str]:
    """A sentence for each card that belongs to another side than ``faction``."""
    if not rules.one_faction or faction not in rules.factions:
        return []
    return [f"{card.name} belongs to the {card.faction}, not the {faction}."
            for card in dict.fromkeys(card for card in cards if card.faction != faction)]


def _squadron_problems(cards: Sequence[SquadronInfo], points_limit: int, rules: FleetRules) -> list[str]:
    """What is wrong with a fleet's squadrons among themselves: their share of the points, unique ones, aces."""
    problems: list[str] = []
    cost, most = sum(card.points for card in cards), squadron_points(points_limit, rules)
    if cost > most:
        problems.append(f"The squadrons cost {cost} points; at most {most} of a fleet's {points_limit} points may be "
                        "squadrons.")
    unique = [card for card in cards if card.unique]
    if rules.unique_squadrons:
        for name, count in Counter(card.name for card in unique).items():
            if count > 1:
                problems.append(f"{name} is unique: a fleet may hold 1 of it; this one has {count}.")
        for kind in dict.fromkeys(card.type for card in unique if card.irregular):
            names = list(dict.fromkeys(card.name for card in unique if card.irregular and card.type == kind))
            if len(names) > 1:
                problems.append(f"{_listed(names)} are unique squadrons of one irregular type: a fleet may hold 1 of "
                                f"them; this one has {len(names)}.")
    aces, allowed = sum(bool(card.defense_tokens) for card in unique), points_limit // rules.points_per_ace
    if aces > allowed:
        problems.append(f"This fleet has {aces} unique squadrons with defense tokens; with {points_limit} points it "
                        f"may have {allowed}, one for every {rules.points_per_ace} points.")
    return problems


def check_fleet(card_ids: Sequence[str], faction: str, points_limit: int, rules: FleetRules,
                squadrons: Sequence[str] = ()) -> list[str]:
    """What is wrong with a fleet of the ships ``card_ids`` and ``squadrons``, as plain sentences; an empty list means
    it is legal."""
    problems: list[str] = []
    if faction not in rules.factions:
        problems.append(f"{faction!r} is not a side in this game; choose one of: {', '.join(rules.factions)}.")
    known_ships, known_squadrons = _ships(), _squadrons()
    ships = [known_ships[i] for i in card_ids if i in known_ships]
    flown = [known_squadrons[i] for i in squadrons if i in known_squadrons]
    for unknown in dict.fromkeys(i for i in card_ids if i not in known_ships):
        problems.append(f"{unknown!r} is not a card you can play.")
    for unknown in dict.fromkeys(i for i in squadrons if i not in known_squadrons):
        problems.append(f"{unknown!r} is not a squadron you can play.")
    if not ships:
        problems.append("A fleet needs at least one ship.")
    elif not rules.flotillas_hold_fleet and all(card.flotilla for card in ships):
        problems.append("A fleet needs at least one ship that is not a flotilla.")
    problems += _wrong_side([*ships, *flown], faction, rules)
    flotillas = sum(card.flotilla for card in ships)
    if rules.max_flotillas and flotillas > rules.max_flotillas:
        problems.append(f"A fleet may hold at most {rules.max_flotillas} flotillas; this one has {flotillas}.")
    problems += _squadron_problems(flown, points_limit, rules)
    total = sum(card.points for card in [*ships, *flown])
    if total > points_limit:
        problems.append(f"The fleet costs {total} points; the limit is {points_limit}.")
    return problems


def _auto_ships(faction: str, points: int, rules: FleetRules) -> tuple[str, ...]:
    """The ships of ``auto_fleet`` within ``points``; none when no legal fleet fits."""
    fleet: list[str] = []
    # A free card would never stop fitting.
    costed = (card for card in _ships().values() if card.faction == faction and card.points > 0)

    def late(card: CardInfo) -> bool:
        return card.flotilla and not rules.flotillas_hold_fleet

    for card in sorted(costed, key=lambda c: (late(c), -c.points, c.id)):
        while not check_fleet([*fleet, card.id], faction, points, rules):
            fleet.append(card.id)
    return tuple(fleet)


def auto_fleet(faction: str, points_limit: int, rules: FleetRules, squadrons: bool = False) -> tuple[str, ...]:
    """The ships of a legal fleet for a bot seat, the same ones every time.

    Takes the faction's ships most expensive first (ties by id), adding copies of each while the
    fleet stays legal. Where flotillas alone are no fleet, they are taken after the other cards.
    With ``squadrons`` the rules' ``bot_squadron_share`` of the points is left for them (``auto_squadrons``), unless no
    legal fleet fits beside it. Raises ``ValueError`` when no legal fleet fits.
    """
    left_over = math.floor(points_limit * rules.bot_squadron_share) if squadrons else 0
    fleet = _auto_ships(faction, points_limit - left_over, rules)
    if not fleet and left_over:
        fleet = _auto_ships(faction, points_limit, rules)
    if not fleet:
        raise ValueError(f"no legal fleet for the {faction} within {points_limit} points")
    return fleet


def auto_squadrons(faction: str, points_limit: int, points_left: int, rules: FleetRules) -> tuple[str, ...]:
    """The squadrons of a bot whose ships leave ``points_left`` of ``points_limit``, the same ones every time.

    Goes round the side's list in the rules, taking each card that still fits and keeps the fleet legal, until none
    does.
    """
    known = _squadrons()
    taken: list[SquadronInfo] = []
    added = True
    while added:
        added = False
        for card in (known[card_id] for card_id in rules.bot_squadrons[faction]):
            more = [*taken, card]
            if sum(c.points for c in more) <= points_left and not _squadron_problems(more, points_limit, rules):
                taken, added = more, True
    return tuple(card.id for card in taken)
