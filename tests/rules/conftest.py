import pytest

from armada.rules import registry


@pytest.fixture
def scratch_registry():
    """Register toy names freely: every registry is restored when the test ends."""
    with registry.isolated():
        yield registry
