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
import contextlib
import importlib.machinery
import importlib.util
import json
import os
import shlex
import shutil
import sys
import tempfile
from collections.abc import Iterator, Mapping, Sequence
from dataclasses import dataclass
from pathlib import Path

from armada.data.config import Performance, load_performance
from armada.geometry import build_dir, build_facts, platform_tag, source_hashes

GEOMETRY_DIR = Path(__file__).resolve().parent / "geometry"
INSTALL_HINT = "pip install -e '.[fast]'"
FALLBACK_COMPILERS = ("clang", "cc")  # tried in order when this Python's recorded compiler is not installed


def _on_windows() -> bool:
    return sys.platform == "win32"


def _mypyc_available() -> bool:
    return importlib.util.find_spec("mypyc") is not None


def _setuptools_available() -> bool:
    return importlib.util.find_spec("setuptools") is not None


class CompilerMissing(Exception):
    """No usable C compiler (or linker) was found; the message says what is missing and how to fix it."""


@dataclass(frozen=True)
class Toolchain:
    """The C compiler the build will use, and the environment additions that select it (empty: as recorded)."""

    env: dict[str, str]
    compiler: str
    replaces: str | None = None  # the recorded compiler or linker that is not on PATH, when a fallback is used


@contextlib.contextmanager
def _environ(overrides: Mapping[str, str]) -> Iterator[None]:
    saved = {k: os.environ.get(k) for k in overrides}
    os.environ.update(overrides)
    try:
        yield
    finally:
        for k, v in saved.items():
            if v is None:
                os.environ.pop(k, None)
            else:
                os.environ[k] = v


def _toolchain(env: Mapping[str, str]) -> tuple[list[str], list[str]]:
    """The compile and link commands setuptools would run with ``env`` added to the environment."""
    from setuptools._distutils.ccompiler import new_compiler
    from setuptools._distutils.sysconfig import customize_compiler

    with _environ(env):
        cc = new_compiler()
        customize_compiler(cc)
    return list(getattr(cc, "compiler", [])), list(getattr(cc, "linker_so", []))


def _which(name: str) -> str | None:
    return shutil.which(name)


def _runs(command: Sequence[str]) -> bool:
    return bool(command) and _which(command[0]) is not None


def _with_linker(env: dict[str, str], cc: str) -> dict[str, str]:
    """``env`` plus an LDSHARED led by ``cc`` when the recorded linker does not start with the compiler name
    (setuptools only rewrites LDSHARED itself when it does); a user-set LDSHARED is left alone."""
    _, linker = _toolchain(env)
    if _runs(linker) or "LDSHARED" in os.environ:
        return env
    _, bare = _toolchain({**env, "LDFLAGS": "", "CFLAGS": "", "CPPFLAGS": ""})  # without the appended flags
    return {**env, "LDSHARED": shlex.join([*shlex.split(cc), *bare[1:]])}


def _compiler_env() -> Toolchain:
    """The compiler to build with: the one this Python records, else the first of FALLBACK_COMPILERS on PATH
    (Anaconda Pythons can record a cross-compiler name that is not installed). A user-set CC is never replaced."""
    try:
        compiler, linker = _toolchain({})
    except Exception as e:
        raise CompilerMissing(f"cannot read this Python's compiler settings ({type(e).__name__}: {e})") from e
    if _runs(compiler) and _runs(linker):
        return Toolchain({}, compiler[0])
    hint = "xcode-select --install" if sys.platform == "darwin" else "install gcc or clang (e.g. build-essential)"
    user_cc = os.environ.get("CC")
    if user_cc is not None:
        if _runs(compiler):
            env = _with_linker({}, user_cc)
            if _runs(_toolchain(env)[1]):
                return Toolchain(env, compiler[0])
        missing = ", ".join(dict.fromkeys(c[0] for c in (compiler, linker) if c and not _runs(c)))
        raise CompilerMissing(f"no C compiler found: CC={user_cc} is set but {missing or 'it'} is not on PATH; "
                              f"set CC to an installed compiler, or {hint}")
    recorded = next((c[0] for c in (compiler, linker) if c and not _runs(c)), "(none)")
    for name in FALLBACK_COMPILERS:
        if _which(name) is None:
            continue
        env = _with_linker({"CC": name}, name)
        if all(_runs(c) for c in _toolchain(env)):
            return Toolchain(env, name, replaces=recorded)
    raise CompilerMissing(f"no C compiler found: this Python was built with {recorded}, which is not on PATH, "
                          f"and neither is {' nor '.join(FALLBACK_COMPILERS)}; {hint}, "
                          f"or name an installed compiler with CC=clang")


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
    if _on_windows():
        return "the compiled build is not supported on Windows; pure Python is used"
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
    if not _setuptools_available():
        return f"setuptools is not installed (mypyc needs it to build); install it with: {INSTALL_HINT}"
    return None


def source_paths(perf: Performance) -> list[str]:
    """The files the build compiles; mypyc also type-checks everything they import."""
    return [str(GEOMETRY_DIR / f"{m}.py") for m in perf.modules]


def _compile(perf: Performance, work: Path) -> Path:
    """Compile into ``work`` and return a directory holding just the built extension files."""
    from mypyc.build import mypycify
    from setuptools import Distribution
    from setuptools.command.build_ext import build_ext

    sources = source_paths(perf)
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
    try:
        toolchain = _compiler_env()
    except CompilerMissing as e:
        print(e)
        return 1
    if toolchain.replaces:
        settings = shlex.join(f"{k}={v}" for k, v in toolchain.env.items())
        print(f"this Python records {toolchain.replaces}, which is not on PATH; "
              f"building with {toolchain.compiler} instead ({settings})")
    else:
        print(f"C compiler: {toolchain.compiler}")
    target = build_dir()
    hashes = source_hashes()
    staging = _staging_dir(target)
    try:
        with tempfile.TemporaryDirectory(prefix="armada-build-fast-") as tmp, _environ(toolchain.env):
            out = _compile(perf, Path(tmp))
            shutil.rmtree(staging, ignore_errors=True)
            shutil.copytree(out, staging)
    except (Exception, SystemExit) as e:  # mypyc exits on compile errors
        shutil.rmtree(staging, ignore_errors=True)
        print(f"build failed, existing build left as it was: {type(e).__name__}: {e}")
        return 1
    shutil.rmtree(target, ignore_errors=True)
    staging.rename(target)
    manifest = {"sources": hashes, **build_facts(), "modules": list(perf.modules),
                "extra_compile_args": list(perf.extra_compile_args)}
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
