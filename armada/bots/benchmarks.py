"""Named test sets for the arena: lists of match-ups from ``armada/data/bots/benchmarks.toml``.

An entry is a scenario by name, or a recipe for a generated one (ruleset, play area, fleets, obstacles, placement
seed). A recipe always gives the same scenario, so a set is the same every run.
"""

from __future__ import annotations

import random
import tomllib
from dataclasses import dataclass
from typing import Any

from armada.bots.profiles import BOTS_DIR
from armada.data.config import PlayArea, load_measurements, playable_ship_ids
from armada.rulesets.loader import RulesetError, list_features
from armada.scenarios.random_scenario import random_scenario
from armada.scenarios.scenario import Scenario, load_scenario

BENCHMARKS_FILE = BOTS_DIR / "benchmarks.toml"
NAMED_KEYS = frozenset({"label", "scenario"})
RECIPE_KEYS = frozenset({"label", "ruleset", "play_area", "fleets", "obstacles", "placement_seed"})


@dataclass(frozen=True)
class Matchup:
    label: str
    scenario: Scenario | str  # a generated scenario, or the name of a scenario file


def load_benchmark(name: str) -> tuple[Matchup, ...]:
    """The match-ups of test set ``name``. ``ValueError`` for an unknown set, or an entry that is not a playable
    match-up; the message then names the set and the entry."""
    with BENCHMARKS_FILE.open("rb") as f:
        sets = tomllib.load(f).get("sets", {})
    if name not in sets:
        raise ValueError(f"unknown benchmark {name!r}; benchmarks are {sorted(sets)}")
    if not sets[name]:
        raise ValueError(f"benchmark {name!r} has no match-ups")
    matchups = []
    for i, entry in enumerate(sets[name]):
        label = entry.get("label", f"#{i}")
        try:
            matchups.append(Matchup(label, _scenario(entry)))
        except (ValueError, TypeError, RulesetError) as e:  # TypeError: a value of the wrong type
            raise ValueError(f"benchmark {name!r}, entry {label!r}: {e}") from e
    return tuple(matchups)


def _scenario(entry: dict[str, Any]) -> Scenario | str:
    keys = NAMED_KEYS if "scenario" in entry else RECIPE_KEYS
    if set(entry) != keys:
        raise ValueError(f"needs exactly the keys {sorted(keys)}, got {sorted(entry)}")
    if "scenario" in entry:
        load_scenario(entry["scenario"])  # refuse a missing or broken file now, not in the middle of a run
        return entry["scenario"]
    return _generate(entry)


def _generate(recipe: dict[str, Any]) -> Scenario:
    list_features(recipe["ruleset"])  # refuses an unknown ruleset
    m = load_measurements()
    if recipe["play_area"] not in m.play_areas:
        raise ValueError(f"unknown play area {recipe['play_area']!r}; play areas are {sorted(m.play_areas)}")
    fleets = tuple(tuple(fleet) for fleet in recipe["fleets"])
    if not all(fleets):
        raise ValueError("a fleet needs at least one ship")
    if unknown := sorted({card for fleet in fleets for card in fleet} - set(playable_ship_ids())):
        raise ValueError(f"unknown ship cards: {', '.join(unknown)}")
    return random_scenario(recipe["ruleset"], fleets, PlayArea.from_preset(m, recipe["play_area"]),
                           random.Random(recipe["placement_seed"]), recipe["obstacles"])
