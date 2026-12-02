"""Display settings from ``display.toml``."""

from __future__ import annotations

import tomllib
from dataclasses import dataclass, fields
from pathlib import Path
from typing import Any

DEFAULT_CONFIG = Path(__file__).with_name("display.toml")


@dataclass(frozen=True)
class DisplayConfig:
    port: int
    snapshot_every: int  # the session keeps a Game.clone() every this many answers
    playback_speeds: tuple[float, ...]  # answers per second
    follow_deciding_human: bool
    page: dict[str, Any]  # colours, widths, opacity, overlay defaults: passed to the page untouched


def load_display_config(path: Path | None = None) -> DisplayConfig:
    """Read ``path`` (default: the packaged ``display.toml``); unknown or missing keys are errors."""
    with (path or DEFAULT_CONFIG).open("rb") as f:
        raw = tomllib.load(f)
    names = [f.name for f in fields(DisplayConfig)]
    unknown = sorted(set(raw) - set(names))
    if unknown:
        raise ValueError(f"unknown display settings: {', '.join(unknown)}")
    missing = [n for n in names if n not in raw]
    if missing:
        raise ValueError(f"missing display settings: {', '.join(missing)}")
    if not isinstance(raw["snapshot_every"], int) or raw["snapshot_every"] < 1:
        raise ValueError("snapshot_every must be a positive integer")
    return DisplayConfig(int(raw["port"]), raw["snapshot_every"],
                         tuple(float(v) for v in raw["playback_speeds"]),
                         bool(raw["follow_deciding_human"]), dict(raw["page"]))
