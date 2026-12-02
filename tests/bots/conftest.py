from __future__ import annotations

import random

import pytest

from armada.engine.setup import new_game
from armada.engine.steps import Chance
from armada.rules.compiler import load_ruleset
from armada.scenarios.scenario import load_scenario

RULESET = "amg-1.6.0"
SCENARIO = "core_learn"
MAX_STEPS = 5000  # a whole game is about 115 decisions; this only stops a runaway driver


@pytest.fixture(scope="session")
def ruleset():
    return load_ruleset(RULESET)


@pytest.fixture
def game_at(ruleset):
    """``game_at(kind, seed)``: a core_learn game driven by a seeded random chooser to its first ``kind`` decision.

    Returns ``(game, decision)`` with the decision pending. ``skip`` ignores that many earlier decisions of the kind.
    """

    def reach(kind: str, seed: int, skip: int = 0):
        game = new_game(ruleset, load_scenario(SCENARIO), seed)
        rng = random.Random(seed)
        for _ in range(MAX_STEPS):
            pending = game.current()
            if pending is None:
                break
            if isinstance(pending, Chance):
                game.resolve_chance()
            elif pending.kind == kind and skip == 0:
                return game, pending
            else:
                skip -= pending.kind == kind
                game.apply(rng.choice(pending.options).payload)
        raise AssertionError(f"seed {seed} never reaches a {kind!r} decision")

    return reach


def advance_past_move(game, uid: int, limit: int = 200) -> None:
    """Drive ``game`` (random-free: first option, chance by its rng) until ship ``uid``'s maneuver has resolved."""
    from armada.rules.flow.maneuver import CheckPlayArea

    for _ in range(limit):
        pending = game.current()
        if pending is None or not any(isinstance(s, CheckPlayArea) and s.ship == uid for s in game.state.stack):
            return
        if isinstance(pending, Chance):
            game.resolve_chance()
        else:
            game.apply(pending.options[0].payload)
    raise AssertionError("the maneuver never finished")
