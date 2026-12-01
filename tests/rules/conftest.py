import pytest

from armada.rules import compiler, registry


@pytest.fixture
def scratch_registry():
    """Register toy names freely: every registry (and the compiled-ruleset cache) is restored when the test ends."""
    compiler.clear_cache()
    with registry.isolated():
        yield registry
    compiler.clear_cache()
