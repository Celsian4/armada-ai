"""What ``python -m armada.build_fast`` compiles must type-check, imports (``shapes`` and the data modules) included, or
the build fails."""
from __future__ import annotations

import pytest

from armada import build_fast
from armada.data.config import load_performance


def test_build_modules_type_check() -> None:
    pytest.importorskip("mypy")
    from mypy import api

    stdout, stderr, status = api.run([*build_fast.source_paths(load_performance()), "--no-incremental"])
    assert status == 0, stdout + stderr
