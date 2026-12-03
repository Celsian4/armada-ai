"""The geometry modules must type-check cleanly so mypyc can compile them."""
from pathlib import Path

import pytest

MODULES = ("primitives", "shapes", "arcs", "ranges", "sight", "overlap", "maneuver")


def test_geometry_modules_typecheck():
    api = pytest.importorskip("mypy.api")
    root = Path(__file__).resolve().parents[2] / "armada" / "geometry"
    paths = [str(root / f"{m}.py") for m in MODULES]
    stdout, stderr, status = api.run([*paths, "--no-incremental"])
    assert status == 0 and "error" not in stdout, stdout + stderr
