from dataclasses import dataclass

import pytest

from armada.engine.steps import Decision, Option, Step
from armada.rules import compiler, registry
from armada.rulesets.loader import load_raw_ruleset

BASE = "amg-1.6.0"


@dataclass(frozen=True)
class ToyStart(Step):
    """The stub first flow module's start step: asks player 0 a toy question so the game waits."""

    def run(self, g, ctx):
        return Decision(0, "toy", "toy", (Option("a", "a"), Option("b", "b")))

    def answer(self, g, ctx, payload):
        pass


@pytest.fixture
def stub_flow():
    """Every flow module of the base ruleset replaced by a stub (restored afterwards); the first one starts ToyStart."""
    flow = load_raw_ruleset(BASE).flow
    compiler.clear_cache()
    with registry.isolated():
        for i, name in enumerate(flow):
            registry.FLOW_MODULES.pop(name, None)
            start = ToyStart() if i == 0 else None
            registry.flow_module(name)(lambda ctx, name=name, start=start: registry.FlowModule(name, start))
        yield flow
    compiler.clear_cache()
