"""The opt-in compiled geometry: which build is loaded, stale detection, and the build command's refusals.

Each switch test imports ``armada.geometry`` in a fresh subprocess, because the choice is made at import.
"""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

from armada import build_fast

REPO = Path(__file__).resolve().parents[2]
DEFAULT_BUILD = REPO / "armada" / "geometry" / "_build"
PROBE = "import armada.geometry as g, json; print(json.dumps(g.compiled()))"


def _probe(**env_overrides: str | None) -> subprocess.CompletedProcess[str]:
    env = dict(os.environ)
    for key in ("ARMADA_PURE_GEOMETRY", "ARMADA_GEOMETRY_BUILD_DIR"):
        env.pop(key, None)
    for key, value in env_overrides.items():
        if value is not None:
            env[key] = value
    return subprocess.run([sys.executable, "-c", PROBE], cwd=REPO, env=env, capture_output=True, text=True,
                          check=True)


def test_pure_when_no_build(tmp_path):
    out = _probe(ARMADA_GEOMETRY_BUILD_DIR=str(tmp_path))
    assert json.loads(out.stdout) is False


def test_stale_manifest_falls_back_to_pure(tmp_path):
    manifest = {"sources": {"primitives.py": "0" * 64}, "platform": "x", "python": sys.version}
    (tmp_path / "manifest.json").write_text(json.dumps(manifest))
    out = _probe(ARMADA_GEOMETRY_BUILD_DIR=str(tmp_path))
    assert json.loads(out.stdout) is False
    assert "StaleGeometryBuildWarning" in out.stderr
    assert "armada.build_fast" in out.stderr


def test_env_forces_pure():
    import armada.geometry as g

    if not g._build_is_current(DEFAULT_BUILD):
        pytest.skip("no fresh compiled build; run python -m armada.build_fast")
    assert json.loads(_probe(ARMADA_PURE_GEOMETRY="1").stdout) is False
    assert json.loads(_probe().stdout) is True


def _snapshot(d: Path) -> dict[str, bytes]:
    return {str(p.relative_to(d)): p.read_bytes() for p in sorted(d.rglob("*")) if p.is_file()}


def test_build_refuses_fast_math_env(tmp_path, monkeypatch, capsys):
    build = tmp_path / "_build"
    build.mkdir()
    (build / "manifest.json").write_text("{}")
    before = _snapshot(build)
    monkeypatch.setenv("ARMADA_GEOMETRY_BUILD_DIR", str(build))
    monkeypatch.setenv("CFLAGS", "-O2 -ffast-math")
    assert build_fast.main([]) == 1
    assert "-ffast-math" in capsys.readouterr().out
    assert _snapshot(build) == before


def test_build_without_mypy_exits_cleanly(tmp_path, monkeypatch, capsys):
    build = tmp_path / "_build"
    monkeypatch.setenv("ARMADA_GEOMETRY_BUILD_DIR", str(build))
    monkeypatch.delenv("CFLAGS", raising=False)
    monkeypatch.delenv("CPPFLAGS", raising=False)
    monkeypatch.setattr(build_fast, "_mypyc_available", lambda: False)
    assert build_fast.main([]) == 1
    assert ".[fast]" in capsys.readouterr().out
    assert not build.exists()
