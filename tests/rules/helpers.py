"""Shared builders for tests/rules."""

import random

from armada.engine.state import GameState
from armada.rules import registry
from armada.rules.compiler import CompiledRuleset, compile_ruleset
from armada.rulesets.loader import RawRuleset


def bare_state(*, stack=(), ships=(), first_player=0, decks=(), deck_of_player=(0, 0), bindings=None) -> GameState:
    """A GameState with nothing in it but the given steps (run in order), ships and decks."""
    return GameState(
        ruleset_id="toy", round=1, phase="toy", first_player=first_player, turn_player=0,
        players=[], ships=list(ships), obstacles=(), decks=list(decks), deck_of_player=deck_of_player,
        stack=list(reversed(stack)), rng=random.Random(1), history=[], events=[], bindings=dict(bindings or {}),
    )


def compile_with_stub_flow(raw: RawRuleset) -> CompiledRuleset:
    """Compile ``raw``, registering a stub for each flow module not registered yet (restored afterwards)."""
    with registry.isolated():
        for name in raw.flow:
            if name not in registry.FLOW_MODULES:
                registry.flow_module(name)(lambda ctx, name=name: registry.FlowModule(name))
        return compile_ruleset(raw)
