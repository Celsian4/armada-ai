"""Table geometry. Pure Python by default; an opt-in compiled build is used when present and current.

``python -m armada.build_fast`` compiles the geometry modules with mypyc into ``_build/`` next to this file.
At import, that build is put first on this package's path only if its manifest still matches the ``.py``
sources and this Python; otherwise pure Python runs and a ``StaleGeometryBuildWarning`` names the fix.
``ARMADA_PURE_GEOMETRY=1`` forces pure Python even when a current build exists.
"""

from __future__ import annotations

import hashlib
import importlib.machinery
import json
import os
import sys
import warnings
from pathlib import Path

_HERE = Path(__file__).resolve().parent


class StaleGeometryBuildWarning(UserWarning):
    """A compiled geometry build exists but no longer matches the sources or this Python; pure Python is used."""


def build_dir() -> Path:
    """Where the compiled build lives (``ARMADA_GEOMETRY_BUILD_DIR`` overrides it, for tests only)."""
    return Path(os.environ.get("ARMADA_GEOMETRY_BUILD_DIR") or _HERE / "_build")


def source_hash(path: Path) -> str:
    return hashlib.sha256(path.read_bytes()).hexdigest()


def _build_is_current(build: Path) -> bool:
    try:
        manifest = json.loads((build / "manifest.json").read_text())
        sources = manifest["sources"]
        if manifest["python"] != sys.version or not sources:
            return False
        return all(source_hash(_HERE / name) == digest for name, digest in sources.items())
    except (OSError, ValueError, KeyError, TypeError, AttributeError):
        return False


def _choose() -> None:
    build = build_dir()
    if os.environ.get("ARMADA_PURE_GEOMETRY") == "1" or not (build / "manifest.json").exists():
        return
    if _build_is_current(build):
        __path__.insert(0, str(build))  # the compiled module files shadow the .py sources
        sys.path.append(str(build))  # mypyc's shared group library is a top-level module
    else:
        warnings.warn(
            f"compiled geometry in {build} is stale (sources or Python changed); using pure Python. "
            "Run python -m armada.build_fast (or python -m armada.build_fast --clean)",
            StaleGeometryBuildWarning,
            stacklevel=2,
        )


def compiled() -> bool:
    """True when the compiled geometry modules are the ones loaded."""
    from armada.geometry import primitives

    return str(primitives.__file__).endswith(tuple(importlib.machinery.EXTENSION_SUFFIXES))


_choose()
