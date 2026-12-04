"""Table geometry. Pure Python by default; an opt-in compiled build is used when present and current.

``python -m armada.build_fast`` compiles the geometry modules with mypyc into ``_build/`` next to this file.
At import, that build is put first on this package's path only if its manifest still matches the ``.py``
sources it depends on (see ``dependency_files``), the module list and this Python; otherwise pure Python runs
and a ``StaleGeometryBuildWarning`` names the fix.
``ARMADA_PURE_GEOMETRY=1`` forces pure Python even when a current build exists.
"""

from __future__ import annotations

import hashlib
import importlib.machinery
import json
import os
import platform
import sys
import warnings
from pathlib import Path

_HERE = Path(__file__).resolve().parent
_ARMADA = _HERE.parent
_NOT_DEPENDENCIES = ("__init__.py", "batch.py")  # never compiled, and no compiled module imports them


class StaleGeometryBuildWarning(UserWarning):
    """A compiled geometry build exists but no longer matches the sources or this Python; pure Python is used."""


def build_dir() -> Path:
    """Where the compiled build lives (``ARMADA_GEOMETRY_BUILD_DIR`` overrides it, for tests only)."""
    return Path(os.environ.get("ARMADA_GEOMETRY_BUILD_DIR") or _HERE / "_build")


def source_hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def dependency_files() -> list[Path]:
    """The sources a compiled build depends on: every geometry module (compiled or not, since compiled
    modules use the classes of interpreted ones such as shapes) plus the config types they import."""
    modules = sorted(p for p in _HERE.glob("*.py") if p.name not in _NOT_DEPENDENCIES)
    return [*modules, _ARMADA / "data" / "config.py"]


def source_hashes() -> dict[str, str]:
    """``dependency_files`` hashed, keyed by path relative to the armada package (as in manifest.json)."""
    return {p.relative_to(_ARMADA).as_posix(): source_hash(p) for p in dependency_files()}


_REFUSED = "compiling is disabled for this platform"


def platform_tag() -> str:
    return f"{sys.platform}-{platform.machine()}"


def mypy_version() -> str | None:
    """The installed mypy (which provides mypyc), or None when it is not installed."""
    import importlib.metadata  # lazy: costs ~20 ms, paid only when a manifest exists

    try:
        return importlib.metadata.version("mypy")
    except importlib.metadata.PackageNotFoundError:
        return None


def build_facts() -> dict[str, object]:
    """What a build depends on besides its sources; recorded in manifest.json and checked at load."""
    from armada.data.config import load_performance

    perf = load_performance()
    return {
        "modules": list(perf.modules),
        "platform": platform_tag(),
        "python": sys.version,
        "extra_compile_args": list(perf.extra_compile_args),
        "mypy": mypy_version(),
    }


def _stale_reason(build: Path) -> str | None:
    """None when the build matches this checkout and interpreter, else why it must not be loaded."""
    from armada.data.config import load_performance

    if platform_tag() in load_performance().refuse_platforms:
        return f"{_REFUSED} ({platform_tag()}, see armada/data/performance.toml)"
    try:
        manifest = json.loads((build / "manifest.json").read_text())
        sources = manifest["sources"]
        if not sources:
            return "manifest lists no sources"
        current_sources = source_hashes()
        changed = sorted(name for name in sources.keys() | current_sources.keys()
                         if sources.get(name) != current_sources.get(name))
        if changed:
            return "sources changed since the build: " + ", ".join(changed)
        for key, current in build_facts().items():
            if key == "mypy" and current is None:
                continue  # mypy is only needed to build; without it we cannot compare
            if manifest.get(key) != current:
                return f"built for {key} {manifest.get(key)!r}, now {current!r}"
    except (OSError, ValueError, KeyError, TypeError, AttributeError) as e:
        return f"unreadable manifest ({e})"
    return None


def _build_is_current(build: Path) -> bool:
    return _stale_reason(build) is None


def _choose() -> None:
    build = build_dir()
    if os.environ.get("ARMADA_PURE_GEOMETRY") == "1" or not (build / "manifest.json").exists():
        return
    reason = _stale_reason(build)
    if reason is None:
        __path__.insert(0, str(build))  # the compiled module files shadow the .py sources
        sys.path.append(str(build))  # mypyc's shared group library is a top-level module
    else:
        warnings.warn(
            f"compiled geometry in {build} is stale or not usable here ({reason}); using pure Python. "
            "Run python -m armada.build_fast --clean"
            + ("" if reason.startswith(_REFUSED) else " (or python -m armada.build_fast to rebuild)"),
            StaleGeometryBuildWarning,
            stacklevel=2,
        )


def compiled() -> bool:
    """True when the compiled geometry modules are the ones loaded."""
    from armada.geometry import primitives

    return str(primitives.__file__).endswith(tuple(importlib.machinery.EXTENSION_SUFFIXES))


_choose()
