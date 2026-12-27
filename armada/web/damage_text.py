"""What each damage card says, and whether the rules give it an effect, as ``/api/catalog`` serves them.

The titles and text are the vendored cards' own, from the file the ruleset takes its damage deck from, with the
corrections of ``damage_text.toml``. A bracketed icon or token name ("[Redirect]") is written as a plain word.
Which cards do something, and which switch takes that away, is read from the compiled rules.
"""

from __future__ import annotations

import copy
import json
import re
import tomllib
from collections.abc import Mapping
from functools import lru_cache
from pathlib import Path
from typing import Any

import armada.rules.flow  # noqa: F401  (registers the built-in flow modules a ruleset names)
from armada.rules.compiler import load_ruleset
from armada.rulesets.data import REPO_ROOT, _slug
from armada.rulesets.loader import list_features

TEXT_FILE = Path(__file__).with_name("damage_text.toml")
ENTRY_KIND = "damage_card"  # the rules entry of a card's effect is [damage_card.<slug>]
_BRACKETED = re.compile(r"\[([^\]]+)\]")


def load_overrides(path: Path | None = None) -> dict[str, str]:
    """Read ``path`` (default: the packaged ``damage_text.toml``): the corrected text by card slug."""
    with (path or TEXT_FILE).open("rb") as f:
        raw = tomllib.load(f)
    for slug, table in raw.items():
        if not isinstance(table, dict) or set(table) != {"text"} or not isinstance(table["text"], str):
            raise ValueError(f"damage card text [{slug}] needs a text and nothing else")
    return {slug: table["text"] for slug, table in raw.items()}


def _cards(ruleset: str, overrides: Mapping[str, str]) -> dict[str, dict[str, Any]]:
    switches = [feature.name for feature in list_features(ruleset)]
    every_on = dict.fromkeys(switches, True)
    full = load_ruleset(ruleset, features=every_on)
    without = {name: load_ruleset(ruleset, features={**every_on, name: False}).entries for name in switches}
    source = REPO_ROOT / full.raw.data["damage_deck"]["source"]  # compiling checked the file
    cards = {}
    for card in json.loads(source.read_text()):
        slug = _slug(card["title"])
        entry = f"{ENTRY_KIND}.{slug}"
        works = entry in full.entries
        cards[slug] = {
            "title": card["title"],
            "text": _BRACKETED.sub(lambda m: m[1].lower(), overrides.get(slug, card["text"])),
            "switch": next((name for name in switches if works and entry not in without[name]), None),
            "works": works,
        }
    unknown = sorted(set(overrides) - set(cards))
    if unknown:
        raise ValueError(f"damage card text for cards that are not in the deck of {ruleset}: {', '.join(unknown)}")
    return cards


@lru_cache(maxsize=None)
def _packaged(ruleset: str) -> dict[str, dict[str, Any]]:
    return _cards(ruleset, load_overrides())


def damage_cards(ruleset: str, overrides: Mapping[str, str] | None = None) -> dict[str, dict[str, Any]]:
    """By card slug (what a scene's ``faceup`` holds): ``title``, ``text``, ``works`` (the rules, with every switch
    on, give the card an effect) and ``switch`` (the switch whose being off takes that effect away, or ``None``).
    ``overrides`` replaces the packaged corrections. The answer is the caller's own to change."""
    return copy.deepcopy(_packaged(ruleset)) if overrides is None else _cards(ruleset, overrides)
