"""Compile the geometry modules with mypyc (opt-in), or remove the compiled build with --clean.

    pip install -e '.[fast]'
    python -m armada.build_fast            # compile into armada/geometry/_build/
    python -m armada.build_fast --clean    # back to pure Python

The module list and compiler flags come from armada/data/performance.toml. The build runs in a temporary
directory; the result is moved into place in one rename and manifest.json is written last, so a failed build
never leaves a half build that would be loaded.
"""

from __future__ import annotations

import argparse
import importlib.machinery
import importlib.util
import json
import os
import shlex
import shutil
import sys
import sysconfig
import tempfile
from collections.abc import Sequence
from pathlib import Path

from armada.data.config import Performance, load_performance
from armada.geometry import build_dir, build_facts, platform_tag, source_hash

GEOMETRY_DIR = Path(__file__).resolve().parent / "geometry"
INSTALL_HINT = "pip install -e '.[fast]'"


def _mypyc_available() -> bool:
    return importlib.util.find_spec("mypyc") is not None


def _compiler_available() -> bool:
    try:
        from setuptools._distutils.ccompiler import new_compiler
        from setuptools._distutils.sysconfig import customize_compiler

        cc = new_compiler()
        customize_compiler(cc)
        exe = getattr(cc, "compiler", None) or shlex.split(sysconfig.get_config_var("CC") or "cc")
    except Exception:
        return False
    return bool(exe) and shutil.which(exe[0]) is not None


def _forbidden_env_flags(perf: Performance) -> list[str]:
    """Forbidden flags found in CFLAGS/CPPFLAGS; raises ValueError when a variable cannot be parsed."""
    found = []
    for var in ("CFLAGS", "CPPFLAGS"):
        try:
            words = shlex.split(os.environ.get(var, ""))
        except ValueError as e:
            raise ValueError(f"cannot parse {var} ({e})") from e
        found += [f"{flag} (in {var})" for flag in perf.forbidden_flags if flag in words]
    return found


def _refusal(perf: Performance) -> str | None:
    try:
        bad = _forbidden_env_flags(perf)
    except ValueError as e:
        return f"refusing to build: {e}; fix the variable so its flags can be checked"
    if bad:
        return "refusing to build: forbidden compiler flags would change float results: " + ", ".join(bad)
    if platform_tag() in perf.refuse_platforms:
        return (f"refusing to build on {platform_tag()}: compiled geometry does not match pure Python there "
                "(see armada/data/performance.toml refuse_platforms); pure Python stays in use")
    if not _mypyc_available():
        return f"mypyc is not installed; install it with: {INSTALL_HINT}"
    if not _compiler_available():
        hint = "xcode-select --install" if sys.platform == "darwin" else "install gcc or clang (e.g. build-essential)"
        return f"no C compiler found; {hint}, then rerun with {INSTALL_HINT} installed"
    return None


def _compile(perf: Performance, work: Path) -> Path:
    """Compile into ``work`` and return a directory holding just the built extension files."""
    from mypyc.build import mypycify
    from setuptools import Distribution
    from setuptools.command.build_ext import build_ext

    sources = [str(GEOMETRY_DIR / f"{m}.py") for m in perf.modules]
    cwd = Path.cwd()
    os.chdir(work)  # mypy's cache and mypyc's generated C land in the temp dir, not the repo
    try:
        extensions = mypycify(sources, target_dir=str(work / "c"))
        for ext in extensions:
            ext.extra_compile_args = [*ext.extra_compile_args, *perf.extra_compile_args]
        dist = Distribution({"name": "armada-geometry-fast", "ext_modules": extensions})
        cmd = build_ext(dist)
        cmd.build_lib = str(work / "lib")
        cmd.build_temp = str(work / "tmp")
        cmd.ensure_finalized()
        cmd.run()
    finally:
        os.chdir(cwd)
    out = work / "out"
    out.mkdir()
    suffixes = tuple(importlib.machinery.EXTENSION_SUFFIXES)
    for f in (work / "lib").rglob("*"):
        if f.is_file() and f.name.endswith(suffixes):
            shutil.copy2(f, out / f.name)  # flat: module files shadow the .py ones; group lib goes on sys.path
    return out


def build(perf: Performance) -> int:
    reason = _refusal(perf)
    if reason:
        print(reason)
        return 1
    target = build_dir()
    hashes = {f"{m}.py": source_hash(GEOMETRY_DIR / f"{m}.py") for m in perf.modules}
    staging = _staging_dir(target)
    try:
        with tempfile.TemporaryDirectory(prefix="armada-build-fast-") as tmp:
            out = _compile(perf, Path(tmp))
            shutil.rmtree(staging, ignore_errors=True)
            shutil.copytree(out, staging)
    except (Exception, SystemExit) as e:  # mypyc exits on compile errors
        shutil.rmtree(staging, ignore_errors=True)
        print(f"build failed, existing build left as it was: {type(e).__name__}: {e}")
        return 1
    shutil.rmtree(target, ignore_errors=True)
    staging.rename(target)
    manifest = {"sources": hashes, **build_facts(), "extra_compile_args": list(perf.extra_compile_args)}
    (target / "manifest.json").write_text(json.dumps(manifest, indent=2) + "\n")
    print(f"compiled {len(perf.modules)} modules into {target}")
    print(f"extra compile args: {' '.join(perf.extra_compile_args)}")
    return 0


def _staging_dir(target: Path) -> Path:
    return target.with_name(target.name + ".tmp")


def clean() -> int:
    target = build_dir()
    shutil.rmtree(_staging_dir(target), ignore_errors=True)
    if target.exists():
        shutil.rmtree(target)
        print(f"removed {target}; geometry is pure Python")
    else:
        print(f"no compiled geometry at {target}; geometry is pure Python")
    return 0


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="armada.build_fast", description=__doc__,
                                 formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--clean", action="store_true", help="remove the compiled build")
    args = ap.parse_args(argv)
    return clean() if args.clean else build(load_performance())


if __name__ == "__main__":
    raise SystemExit(main())
