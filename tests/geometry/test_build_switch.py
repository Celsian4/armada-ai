"""The opt-in compiled geometry: which build is loaded, stale detection, and the build command's refusals.

Each switch test imports ``armada.geometry`` in a fresh subprocess, because the choice is made at import.
"""
import json
import os
import shlex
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


def _matching_manifest(**overrides: object) -> dict[str, object]:
    import armada.geometry as g

    return {"sources": g.source_hashes(), **g.build_facts(), **overrides}


def test_matching_manifest_is_accepted(tmp_path):
    # Control for the mismatch tests below: a fully matching manifest gives no warning (and, with no
    # extension files in the folder, the .py modules still load).
    (tmp_path / "manifest.json").write_text(json.dumps(_matching_manifest()))
    out = _probe(ARMADA_GEOMETRY_BUILD_DIR=str(tmp_path))
    assert json.loads(out.stdout) is False
    assert "StaleGeometryBuildWarning" not in out.stderr


@pytest.mark.parametrize("field, value", [
    ("python", "other"),
    ("platform", "other-arch"),
    ("extra_compile_args", ["-O0"]),
    ("mypy", "0.0.0"),
    ("modules", ["primitives", "shapes"]),
])
def test_foreign_build_falls_back_to_pure(tmp_path, field, value):
    import armada.geometry as g

    if field == "mypy" and g.mypy_version() is None:
        pytest.skip("mypy is not installed, so its version is not compared")
    (tmp_path / "manifest.json").write_text(json.dumps(_matching_manifest(**{field: value})))
    out = _probe(ARMADA_GEOMETRY_BUILD_DIR=str(tmp_path))
    assert json.loads(out.stdout) is False
    assert "StaleGeometryBuildWarning" in out.stderr
    assert field in out.stderr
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


def test_build_refuses_unparsable_cflags(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("ARMADA_GEOMETRY_BUILD_DIR", str(tmp_path / "_build"))
    monkeypatch.setenv("CFLAGS", "-O2 '-unterminated")
    assert build_fast.main([]) == 1
    assert "CFLAGS" in capsys.readouterr().out
    assert not (tmp_path / "_build").exists()


def test_failed_compile_leaves_build_untouched(tmp_path, monkeypatch, capsys):
    build = tmp_path / "_build"
    build.mkdir()
    (build / "manifest.json").write_text("{}")
    before = _snapshot(build)
    monkeypatch.setenv("ARMADA_GEOMETRY_BUILD_DIR", str(build))
    monkeypatch.delenv("CFLAGS", raising=False)
    monkeypatch.delenv("CPPFLAGS", raising=False)
    monkeypatch.setattr(build_fast, "_mypyc_available", lambda: True)
    monkeypatch.setattr(build_fast, "_setuptools_available", lambda: True)
    monkeypatch.setattr(build_fast, "_compiler_env", lambda: build_fast.Toolchain({}, "cc"))

    def boom(perf, work):
        raise RuntimeError("compiler exploded")

    monkeypatch.setattr(build_fast, "_compile", boom)
    assert build_fast.main([]) == 1
    assert "compiler exploded" in capsys.readouterr().out
    assert _snapshot(build) == before
    assert not (tmp_path / "_build.tmp").exists()


def test_clean_removes_leftover_staging(tmp_path, monkeypatch):
    build = tmp_path / "_build"
    for d in (build, tmp_path / "_build.tmp"):
        d.mkdir()
        (d / "x.so").write_text("")
    monkeypatch.setenv("ARMADA_GEOMETRY_BUILD_DIR", str(build))
    assert build_fast.main(["--clean"]) == 0
    assert list(tmp_path.iterdir()) == []


def test_refused_platform_is_never_loaded(tmp_path, monkeypatch):
    import dataclasses

    import armada.data.config as config
    import armada.geometry as g

    (tmp_path / "manifest.json").write_text(json.dumps(_matching_manifest()))
    assert g._stale_reason(tmp_path) is None
    refused = dataclasses.replace(config.load_performance(), refuse_platforms=(g.platform_tag(),))
    monkeypatch.setattr(config, "load_performance", lambda: refused)
    reason = g._stale_reason(tmp_path)
    assert reason is not None and "compiling is disabled for this platform" in reason


def test_dependency_set_covers_uncompiled_modules_and_config():
    import armada.geometry as g

    names = set(g.source_hashes())
    assert {"geometry/shapes.py", "geometry/primitives.py", "geometry/maneuver.py", "data/config.py"} <= names
    assert "geometry/__init__.py" not in names and "geometry/batch.py" not in names


@pytest.mark.parametrize("name", ["geometry/shapes.py", "data/config.py"])
def test_edited_dependency_marks_build_stale(tmp_path, name):
    import armada.geometry as g

    manifest = _matching_manifest()
    manifest["sources"] = {**manifest["sources"], name: "0" * 64}
    (tmp_path / "manifest.json").write_text(json.dumps(manifest))
    reason = g._stale_reason(tmp_path)
    assert reason is not None and name in reason


def test_build_refuses_windows(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("ARMADA_GEOMETRY_BUILD_DIR", str(tmp_path / "_build"))
    monkeypatch.setattr(build_fast, "_on_windows", lambda: True)
    assert build_fast.main([]) == 1
    out = capsys.readouterr().out
    assert "not supported on Windows" in out and "pure Python" in out
    assert "gcc" not in out
    assert not (tmp_path / "_build").exists()


def test_build_without_setuptools_says_so(tmp_path, monkeypatch, capsys):
    monkeypatch.setenv("ARMADA_GEOMETRY_BUILD_DIR", str(tmp_path / "_build"))
    monkeypatch.delenv("CFLAGS", raising=False)
    monkeypatch.delenv("CPPFLAGS", raising=False)
    monkeypatch.setattr(build_fast, "_mypyc_available", lambda: True)
    monkeypatch.setattr(build_fast, "_setuptools_available", lambda: False)
    assert build_fast.main([]) == 1
    out = capsys.readouterr().out
    assert "setuptools" in out and ".[fast]" in out
    assert "compiler" not in out
    assert not (tmp_path / "_build").exists()


ANACONDA_CC = "arm64-apple-darwin20.0.0-clang"


def _fake_toolchain(monkeypatch, on_path: set[str], ldshared_follows_cc: bool = True) -> None:
    """Stand in for this Python's recorded compiler settings (an Anaconda-style CC) and for PATH."""
    def toolchain(env: dict[str, str]) -> tuple[list[str], list[str]]:
        merged = {**os.environ, **env}
        cc = merged.get("CC", ANACONDA_CC)
        recorded_ld = ANACONDA_CC if ldshared_follows_cc else "/opt/conda/bin/" + ANACONDA_CC
        ld = merged.get("LDSHARED") or (cc if ldshared_follows_cc else recorded_ld)
        return shlex.split(cc) + ["-O2"], shlex.split(ld) + ["-bundle"]

    monkeypatch.setattr(build_fast, "_toolchain", toolchain)
    monkeypatch.setattr(build_fast, "_which", lambda name: f"/usr/bin/{name}" if name in on_path else None)
    monkeypatch.delenv("CC", raising=False)
    monkeypatch.delenv("LDSHARED", raising=False)


def test_recorded_compiler_used_when_installed(monkeypatch):
    _fake_toolchain(monkeypatch, {ANACONDA_CC, "clang"})
    assert build_fast._compiler_env() == build_fast.Toolchain({}, ANACONDA_CC)


def test_missing_recorded_compiler_falls_back_to_clang(monkeypatch):
    _fake_toolchain(monkeypatch, {"clang", "cc"})
    assert build_fast._compiler_env() == build_fast.Toolchain({"CC": "clang"}, "clang", replaces=ANACONDA_CC)


def test_fallback_also_fixes_a_linker_not_named_after_the_compiler(monkeypatch):
    _fake_toolchain(monkeypatch, {"cc"}, ldshared_follows_cc=False)
    tc = build_fast._compiler_env()
    assert tc.env["CC"] == "cc"
    assert shlex.split(tc.env["LDSHARED"])[0] == "cc"


def test_user_cc_is_respected(monkeypatch):
    _fake_toolchain(monkeypatch, {"clang"})
    monkeypatch.setenv("CC", "gcc-13")
    with pytest.raises(build_fast.CompilerMissing, match="gcc-13"):
        build_fast._compiler_env()


def test_no_compiler_names_the_missing_one(monkeypatch):
    _fake_toolchain(monkeypatch, set())
    with pytest.raises(build_fast.CompilerMissing) as e:
        build_fast._compiler_env()
    assert ANACONDA_CC in str(e.value) and "CC=clang" in str(e.value)


def test_build_uses_fallback_compiler_and_reports_it(tmp_path, monkeypatch, capsys):
    build = tmp_path / "_build"
    monkeypatch.setenv("ARMADA_GEOMETRY_BUILD_DIR", str(build))
    monkeypatch.delenv("CFLAGS", raising=False)
    monkeypatch.delenv("CPPFLAGS", raising=False)
    monkeypatch.setattr(build_fast, "_mypyc_available", lambda: True)
    monkeypatch.setattr(build_fast, "_setuptools_available", lambda: True)
    _fake_toolchain(monkeypatch, {"clang"})
    seen = {}

    def fake_compile(perf, work):
        seen["CC"] = os.environ.get("CC")
        out = work / "out"
        out.mkdir()
        return out

    monkeypatch.setattr(build_fast, "_compile", fake_compile)
    assert build_fast.main([]) == 0
    out = capsys.readouterr().out
    assert seen["CC"] == "clang"
    assert "clang" in out and ANACONDA_CC in out
    assert "CC" not in os.environ
    manifest = json.loads((build / "manifest.json").read_text())
    assert manifest["modules"] == list(build_fast.load_performance().modules)
