"""Play styles: small TOML files that override a bot profile's search and habit values.

A style file holds ``label``, ``order`` and optional ``[search]`` and ``[habits]`` tables. A style may only override
keys that already exist in the profile or habits files, at any depth; the merged tables are validated by the profile
loaders.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType

from armada.bots.profiles import (
    BOTS_DIR,
    BotProfile,
    HabitConfig,
    _check_keys,
    _read,
    _typed,
    build_habits,
    build_profile,
    read_profile_raw,
)

STYLES_DIR = BOTS_DIR / "styles"
NEUTRAL = "neutral"


@dataclass(frozen=True)
class Style:
    name: str
    label: str
    order: int
    search: Mapping  # overrides of the profile's [search] table
    habits: Mapping  # overrides of the habits table


def _freeze(value: object) -> object:
    return MappingProxyType({k: _freeze(v) for k, v in value.items()}) if isinstance(value, dict) else value


def _thaw(value: object) -> object:
    return {k: _thaw(v) for k, v in value.items()} if isinstance(value, Mapping) else value


def _parse(path: Path) -> Style:
    raw = _read(path)
    _check_keys(raw, path, "", {"label", "order"}, frozenset({"search", "habits"}))
    _typed(raw, path, "label", str)
    _typed(raw, path, "order", int)
    for table in ("search", "habits"):
        if not isinstance(raw.get(table, {}), dict):
            raise ValueError(f"{path}: key {table!r} must be a table")
    return Style(
        name=path.stem,
        label=raw["label"],
        order=raw["order"],
        search=_freeze(raw.get("search", {})),
        habits=_freeze(raw.get("habits", {})),
    )


def _all(styles_dir: Path | None) -> list[Style]:
    return sorted((_parse(p) for p in (styles_dir or STYLES_DIR).glob("*.toml")), key=lambda s: (s.order, s.name))


def style_names(styles_dir: Path | None = None) -> list[str]:
    return [s.name for s in _all(styles_dir)]


def style_choices(styles_dir: Path | None = None) -> list[tuple[str, str]]:
    """``(name, label)`` of every style, in order; the registry's ``styles`` function for the bot seats."""
    return [(s.name, s.label) for s in _all(styles_dir)]


def load_style(name: str, styles_dir: Path | None = None) -> Style:
    path = (styles_dir or STYLES_DIR) / f"{name}.toml"
    if not path.is_file():
        raise ValueError(f"unknown style {name!r}; known styles: {', '.join(style_names(styles_dir))}")
    return _parse(path)


def _merge(base: dict, over: Mapping, style: str, where: str = "") -> dict:
    """Deep-merge ``over`` onto ``base``; a key absent from ``base`` (or a table/value mismatch) is an error."""
    merged = dict(base)
    for key, value in over.items():
        dotted = f"{where}{key}"
        if key not in base:
            raise ValueError(f"style {style!r}: unknown key {dotted!r}")
        if isinstance(base[key], dict) != isinstance(value, Mapping):
            need = "be a table" if isinstance(base[key], dict) else "not be a table"
            raise ValueError(f"style {style!r}: key {dotted!r} must {need}")
        merged[key] = _merge(base[key], value, style, f"{dotted}.") if isinstance(value, Mapping) else value
    return merged


def styled_profile(profile: str | Path, style: str | None, styles_dir: Path | None = None) -> BotProfile:
    """The profile with ``style`` laid over it; ``None`` and neutral give the plain profile."""
    path, raw, habits_path, raw_habits = read_profile_raw(profile)
    search, habits = raw["search"], raw_habits
    if style is not None:
        chosen = load_style(style, styles_dir)
        search = _merge_checked(search, chosen.search, chosen, "search.", styles_dir)
        habits = _merge_checked(habits, chosen.habits, chosen, "habits.", styles_dir)
    return _validated(lambda: build_profile(path, search, habits_path, habits), style, styles_dir)


def styled_habits(style: str | None, styles_dir: Path | None = None) -> HabitConfig:
    """The habit thresholds with the style's habit overrides applied (the styled beginner's own habits)."""
    habits_path = BOTS_DIR / "habits.toml"
    habits = _read(habits_path)
    if style is not None:
        chosen = load_style(style, styles_dir)
        habits = _merge_checked(habits, chosen.habits, chosen, "habits.", styles_dir)
    return _validated(lambda: build_habits(habits, habits_path), style, styles_dir)


def _style_path(style: str, styles_dir: Path | None) -> Path:
    return (styles_dir or STYLES_DIR) / f"{style}.toml"


def _merge_checked(base: dict, over: Mapping, style: Style, prefix: str, styles_dir: Path | None) -> dict:
    try:
        return _merge(base, _thaw(over), style.name, prefix)
    except ValueError as e:
        raise ValueError(f"{_style_path(style.name, styles_dir)}: {e}") from None


def _validated(build, style: str | None, styles_dir: Path | None):  # noqa: ANN001, ANN202
    try:
        return build()
    except ValueError as e:
        if style is None:
            raise
        raise ValueError(f"{_style_path(style, styles_dir)}: style {style!r} gives an invalid setting: {e}") from None
