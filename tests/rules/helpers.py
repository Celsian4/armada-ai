"""Shared builders for tests/rules."""

import random

from armada.engine.state import GameState


def bare_state(*, stack=(), ships=(), first_player=0) -> GameState:
    """A GameState with nothing in it but the given steps (run in order) and ships."""
    return GameState(
        ruleset_id="toy", round=1, phase="toy", first_player=first_player, turn_player=0,
        players=[], ships=list(ships), obstacles=(), decks=[], deck_of_player=(0, 0),
        stack=list(reversed(stack)), rng=random.Random(1), history=[], events=[], bindings={},
    )
