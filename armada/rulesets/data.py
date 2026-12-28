"""Typed views over a loaded ruleset's data tables."""

from __future__ import annotations

import json
import re
from collections.abc import Collection
from dataclasses import dataclass, fields
from pathlib import Path

from armada.data.config import _check_confirmed
from armada.data.squadrons import squadron_keywords
from armada.rulesets.loader import RawRuleset, RulesetError

REPO_ROOT = Path(__file__).resolve().parents[2]
ICON_NAMES = ("hit", "crit", "accuracy")


@dataclass(frozen=True)
class AttackKind:
    """A kind with a ``keyword`` is for attacks on squadrons: it rolls the attacking squadron's value of that keyword in
    dice of ``color``. Any other kind rolls the attacker's armament."""

    add_dice: bool  # whether effects can add dice to an attack of this kind
    distance: int | None = None  # how far away a squadron may declare it; None: not declared by an activating squadron
    color: str | None = None
    keyword: str | None = None


@dataclass(frozen=True)
class GameRules:
    rounds: int
    attacks_per_activation: int
    max_command_tokens: str
    size_classes: tuple[str, ...]  # smallest first
    hull_zones: tuple[str, ...]  # cyclic order: each zone is adjacent to its neighbours (wrapping)
    min_speed: int
    first_player_pass_token_reduction: int  # pass tokens the first player loses when they have fewer ships
    commands: tuple[str, ...]  # the commands a dial can be set to, in Rules Reference order
    overlap_damage_cards: int  # face-down cards dealt to a ship that overlapped another, and to the closest one
    attack_kinds: dict[str, AttackKind]  # by name, the ``kind`` of an attack
    overlap_spares_non_flotillas: bool  # an overlap with a flotilla deals cards to the flotillas only
    squadrons_per_turn: int  # squadrons a player activates in one turn of the Squadron phase; 0: no squadrons


@dataclass(frozen=True)
class DieSpec:
    color: str
    faces: tuple[str, ...]
    max_range: str


@dataclass(frozen=True)
class DiceSpec:
    dice: dict[str, DieSpec]
    icons: dict[str, dict[str, int]]


@dataclass(frozen=True)
class DamageDeckSpec:
    cards: tuple[str, ...]
    shared: bool  # one deck for both players; otherwise one deck per player


@dataclass(frozen=True)
class ScoringSpec:
    tie_winner: str
    mov_table: tuple[tuple[int, int, int, int], ...]  # (low, high, winner_tp, loser_tp); empty: no tournament points
    mov_cap: int | None = None  # the margin of victory never exceeds this; None: uncapped
    mov_floor: int = 0  # ... and never falls below this
    fleet_wipe_floor: int | None = None  # a destroyed fleet counts as at least this many points destroyed
    mutual_destruction_winner: str | None = None  # "first_player"/"second_player" wins with margin 0 when both fleets
    # are destroyed at once; None: the higher score wins as usual
    flotillas_hold_fleet: bool = True  # False: a fleet with only flotillas left is destroyed


# Who wins a tie or a mutual destruction (``ScoringSpec``); ``end.standard`` resolves these names.
WINNER_RULES = ("first_player", "second_player")


def _table(raw: RawRuleset, name: str, file: str) -> dict:
    t = raw.data.get(name)
    if t is None:
        raise RulesetError(f"missing table [{name}]", file=file, entry=name)
    if not isinstance(t, dict):
        raise RulesetError(f"[{name}] must be a table, got {t!r}", file=file, entry=name)
    return t


class _Fields:
    """Typed reads from one data table; every error is a RulesetError naming the file, entry and field."""

    _MISSING = object()

    def __init__(self, table: dict, file: str, entry: str | None = None):
        self.table, self.file, self.entry = table, file, entry

    def err(self, message: str, field: str) -> RulesetError:
        return RulesetError(message, file=self.file, entry=self.entry, field=field)

    def get(self, key: str, default: object = _MISSING) -> object:
        if key in self.table:
            return self.table[key]
        if default is _Fields._MISSING:
            raise self.err(f"missing field {key!r}", key)
        return default

    def integer(self, key: str, default: object = _MISSING) -> int | None:
        v = self.get(key, default)
        if v is None and default is None:
            return None
        if isinstance(v, bool) or not isinstance(v, int):
            raise self.err(f"{key} must be an integer, got {v!r}", key)
        return v

    def string(self, key: str, default: object = _MISSING) -> str | None:
        v = self.get(key, default)
        if v is None and default is None:
            return None
        if not isinstance(v, str):
            raise self.err(f"{key} must be a string, got {v!r}", key)
        return v

    def boolean(self, key: str, default: object = _MISSING) -> bool:
        v = self.get(key, default)
        if not isinstance(v, bool):
            raise self.err(f"{key} must be true or false, got {v!r}", key)
        return v

    def strs(self, key: str) -> tuple[str, ...]:
        v = self.get(key)
        if not isinstance(v, list) or not all(isinstance(x, str) for x in v):
            raise self.err(f"{key} must be a list of strings, got {v!r}", key)
        return tuple(v)

    def table_of(self, key: str) -> dict:
        v = self.get(key)
        if not isinstance(v, dict):
            raise self.err(f"{key} must be a table, got {v!r}", key)
        return v


def _count(value: object, f: _Fields, field: str) -> int:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        raise f.err(f"expected a count (a whole number, 0 or more), got {value!r}", field)
    return value


def _attack_kinds(raw: RawRuleset) -> dict[str, AttackKind]:
    f = _Fields(_table(raw, "attack_kinds", "game.toml"), "game.toml", "attack_kinds")
    colors = _table(raw, "dice", "dice.toml").get("color", {})
    return {name: _attack_kind(_Fields(f.table_of(name), "game.toml", f"attack_kinds.{name}"), colors)
            for name in sorted(f.table)}


def _attack_kind(f: _Fields, colors: Collection[str]) -> AttackKind:
    known = [field.name for field in fields(AttackKind)]
    for key in f.table:
        if key not in known:
            raise f.err(f"unknown key {key!r}", key)
    kind = AttackKind(f.boolean("add_dice"), f.integer("distance", None), f.string("color", None),
                      f.string("keyword", None))
    if kind.distance is not None and kind.distance < 1:
        raise f.err(f"distance must be 1 or more, got {kind.distance}", "distance")
    if (kind.color is None) != (kind.keyword is None):
        raise f.err("color and keyword belong together: that many dice of that color", "keyword")
    if kind.color is not None and kind.color not in colors:
        raise f.err(f"unknown die color {kind.color!r}", "color")
    if kind.keyword is not None and kind.keyword not in squadron_keywords():
        raise f.err(f"unknown keyword {kind.keyword!r}", "keyword")
    return kind


def _squadrons_per_turn(raw: RawRuleset) -> int:
    """``per_turn`` of the ``[squadrons]`` table; 0 for a ruleset without the table, which has no squadrons."""
    file = "squadron_attacks.toml"
    if "squadrons" not in raw.data:
        return 0
    f = _Fields(_table(raw, "squadrons", file), file, "squadrons")
    for key in f.table:
        if key != "per_turn":
            raise f.err(f"unknown key {key!r}", key)
    per_turn = f.integer("per_turn")
    if per_turn < 1:
        raise f.err(f"per_turn must be 1 or more, got {per_turn}", "per_turn")
    return per_turn


def game_rules(raw: RawRuleset) -> GameRules:
    f = _Fields(_table(raw, "game", "game.toml"), "game.toml", "game")
    return GameRules(f.integer("rounds"), f.integer("attacks_per_activation"), f.string("max_command_tokens"),
                     f.strs("size_classes"), f.strs("hull_zones"), f.integer("min_speed"),
                     f.integer("first_player_pass_token_reduction"), f.strs("commands"), f.integer("overlap_damage_cards"),
                     _attack_kinds(raw), f.boolean("overlap_spares_non_flotillas"), _squadrons_per_turn(raw))


def dice_spec(raw: RawRuleset) -> DiceSpec:
    t = _table(raw, "dice", "dice.toml")
    _check_confirmed(t, "dice")
    f = _Fields(t, "dice.toml", "dice")
    icons = {}
    for face, counts in sorted(f.table_of("icons").items()):
        if not isinstance(counts, dict):
            raise f.err(f"icons.{face} must be a table of icon counts, got {counts!r}", "icons")
        icons[face] = {n: _count(counts.get(n, 0), f, "icons") for n in ICON_NAMES}
    dice = {}
    for color, spec in sorted(f.table_of("color").items()):
        if not isinstance(spec, dict):
            raise RulesetError(f"color.{color} must be a table, got {spec!r}", file="dice.toml", entry=color)
        c = _Fields(spec, "dice.toml", color)
        faces = []
        for face, count in sorted(c.table_of("faces").items()):
            if face not in icons:
                raise c.err(f"face {face!r} has no icon entry", "faces")
            faces.extend([face] * _count(count, c, "faces"))
        dice[color] = DieSpec(color, tuple(faces), c.string("max_range"))
    return DiceSpec(dice, icons)


def _slug(title: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", title.lower()).strip("_")


def damage_deck_spec(raw: RawRuleset) -> DamageDeckSpec:
    f = _Fields(_table(raw, "damage_deck", "damage_deck.toml"), "damage_deck.toml", "damage_deck")
    path = REPO_ROOT / f.string("source")
    try:
        entries = json.loads(path.read_text())
    except (OSError, ValueError) as e:
        raise f.err(f"cannot read damage deck: {e}", "source") from e
    cards: list[str] = []
    if not isinstance(entries, list):
        raise f.err(f"the damage deck {path} must be a list of cards", "source")
    for entry in entries:
        if (not isinstance(entry, dict) or not isinstance(entry.get("title"), str)
                or isinstance(entry.get("amount"), bool) or not isinstance(entry.get("amount"), int)):
            raise f.err(f"a damage deck card needs a title and an amount, got {entry!r} in {path}", "source")
        cards.extend([_slug(entry["title"])] * entry["amount"])
    shared = f.get("shared", None)
    if not isinstance(shared, bool):
        raise f.err(f"shared must be true or false, got {shared!r}", "shared")
    return DamageDeckSpec(tuple(cards), shared)


def _winner_rule(f: _Fields, key: str, required: bool) -> str | None:
    rule = f.string(key) if required else f.string(key, None)
    if rule is not None and rule not in WINNER_RULES:
        raise f.err(f"{key} must be one of {WINNER_RULES}, got {rule!r}", key)
    return rule


def _mov_rows(f: _Fields, floor: int, cap: int | None) -> tuple[tuple[int, int, int, int], ...]:
    """The margin-of-victory rows, checked to cover every margin from ``floor`` to ``cap`` exactly once."""
    table = f.get("mov_table", [])
    if not isinstance(table, list):
        raise f.err(f"mov_table must be a list of [low, high, winner_tp, loser_tp] rows, got {table!r}", "mov_table")
    rows = []
    for row in table:
        if (not isinstance(row, list) or len(row) != 4
                or any(isinstance(x, bool) or not isinstance(x, int) for x in row)):
            raise f.err(f"a mov_table row is [low, high, winner_tp, loser_tp] integers, got {row!r}", "mov_table")
        rows.append(tuple(row))
    if not rows:
        return ()
    if cap is None:
        raise f.err("a mov_table needs mov_cap: an uncapped margin cannot be covered", "mov_table")
    expected = floor
    for low, high, _, _ in rows:
        if low != expected or high < low:
            raise f.err(f"mov_table rows must run from mov_floor {floor} to mov_cap {cap} without gaps or "
                        f"overlaps; row [{low}, {high}, ...] should start at {expected}", "mov_table")
        expected = high + 1
    if expected - 1 != cap:
        raise f.err(f"mov_table ends at {expected - 1}, not at mov_cap {cap}", "mov_table")
    return tuple(rows)


def scoring_spec(raw: RawRuleset) -> ScoringSpec:
    f = _Fields(_table(raw, "scoring", "scoring.toml"), "scoring.toml", "scoring")
    cap, floor = f.integer("mov_cap", None), f.integer("mov_floor", 0)
    return ScoringSpec(_winner_rule(f, "tie_winner", True), _mov_rows(f, floor, cap), cap, floor,
                       f.integer("fleet_wipe_floor", None), _winner_rule(f, "mutual_destruction_winner", False),
                       f.boolean("flotillas_hold_fleet", True))
