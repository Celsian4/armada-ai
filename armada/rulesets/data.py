"""Typed views over a loaded ruleset's data tables."""

from __future__ import annotations

import json
import re
from dataclasses import dataclass
from pathlib import Path

from armada.data.config import _check_confirmed
from armada.rulesets.loader import RawRuleset, RulesetError

REPO_ROOT = Path(__file__).resolve().parents[2]
ICON_NAMES = ("hit", "crit", "accuracy")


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
    fleet_wipe_floor: int | None = None  # a fleet with all ships destroyed counts as at least this many points destroyed
    mutual_destruction_winner: str | None = None  # "first_player"/"second_player" wins with margin 0 when both fleets
    # are destroyed at once; None: the higher score wins as usual


def _table(raw: RawRuleset, name: str, file: str) -> dict:
    try:
        return raw.data[name]
    except KeyError:
        raise RulesetError(f"missing table [{name}]", file=file, entry=name) from None


def game_rules(raw: RawRuleset) -> GameRules:
    t = _table(raw, "game", "game.toml")
    return GameRules(int(t["rounds"]), int(t["attacks_per_activation"]), str(t["max_command_tokens"]),
                     tuple(str(n) for n in t["size_classes"]), tuple(str(z) for z in t["hull_zones"]),
                     int(t["min_speed"]), int(t["first_player_pass_token_reduction"]),
                     tuple(str(c) for c in t["commands"]), int(t["overlap_damage_cards"]))


def dice_spec(raw: RawRuleset) -> DiceSpec:
    t = _table(raw, "dice", "dice.toml")
    _check_confirmed(t, "dice")
    icons = {face: {n: int(counts.get(n, 0)) for n in ICON_NAMES} for face, counts in sorted(t["icons"].items())}
    dice = {}
    for color, spec in sorted(t["color"].items()):
        faces = []
        for face, count in sorted(spec["faces"].items()):
            if face not in icons:
                raise RulesetError(f"face {face!r} has no icon entry", file="dice.toml", entry=color, field="faces")
            faces.extend([face] * int(count))
        dice[color] = DieSpec(color, tuple(faces), str(spec["max_range"]))
    return DiceSpec(dice, icons)


def _slug(title: str) -> str:
    return re.sub(r"[^a-z0-9]+", "_", title.lower()).strip("_")


def damage_deck_spec(raw: RawRuleset) -> DamageDeckSpec:
    t = _table(raw, "damage_deck", "damage_deck.toml")
    path = REPO_ROOT / t["source"]
    try:
        entries = json.loads(path.read_text())
    except (OSError, ValueError) as e:
        raise RulesetError(f"cannot read damage deck: {e}", file="damage_deck.toml", field="source") from e
    cards: list[str] = []
    for entry in entries:
        cards.extend([_slug(entry["title"])] * int(entry["amount"]))
    shared = t.get("shared")
    if not isinstance(shared, bool):
        raise RulesetError(f"shared must be true or false, got {shared!r}", file="damage_deck.toml", field="shared")
    return DamageDeckSpec(tuple(cards), shared)


def scoring_spec(raw: RawRuleset) -> ScoringSpec:
    t = _table(raw, "scoring", "scoring.toml")
    rows = tuple((int(a), int(b), int(c), int(d)) for a, b, c, d in t.get("mov_table", ()))
    cap, wipe, mutual = t.get("mov_cap"), t.get("fleet_wipe_floor"), t.get("mutual_destruction_winner")
    return ScoringSpec(str(t["tie_winner"]), rows, None if cap is None else int(cap), int(t.get("mov_floor", 0)),
                       None if wipe is None else int(wipe), None if mutual is None else str(mutual))
