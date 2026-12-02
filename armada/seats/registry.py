"""Seats by name, from ``seats.toml``; ``human`` is reserved and has no Seat object.

A table entry is ``"module:factory"`` or ``{ factory = "module:factory", styles = "module:function" }``. A styled seat
is also named ``base@style`` for each ``(style, label)`` its styles function returns; its factory then gets ``style=``.
"""

from __future__ import annotations

import importlib
import tomllib
from collections.abc import Callable, Mapping
from pathlib import Path

from armada.seats.base import Seat

HUMAN = "human"
STYLE_SEP = "@"
DEFAULT_TABLE = Path(__file__).with_name("seats.toml")

Entry = str | Mapping[str, str]


def _target(value: object) -> bool:
    module, sep, attr = value.partition(":") if isinstance(value, str) else ("", "", "")
    return bool(sep and module and attr)


def _validate(table: Mapping[str, Entry]) -> None:
    for name, entry in table.items():
        if name == HUMAN:
            raise ValueError(f"seat name {HUMAN!r} is reserved")
        if STYLE_SEP in name:
            raise ValueError(f"seat name {name!r} must not contain {STYLE_SEP!r}")
        if isinstance(entry, Mapping):
            unknown = set(entry) - {"factory", "styles"}
            if unknown or not _target(entry.get("factory")) or ("styles" in entry and not _target(entry["styles"])):
                raise ValueError(
                    f"seat {name!r}: {dict(entry)!r} must be {{ factory = 'module:name', styles = 'module:name' }}"
                )
        elif not _target(entry):
            raise ValueError(f"seat {name!r}: {entry!r} must be 'module:name'")


def load_seat_table(path: Path | None = None) -> dict[str, Entry]:
    """Read and validate the ``[seats]`` table (default: the packaged ``seats.toml``)."""
    with (path or DEFAULT_TABLE).open("rb") as f:
        table = dict(tomllib.load(f).get("seats", {}))
    _validate(table)
    return table


def _resolve(table: Mapping[str, Entry] | None) -> Mapping[str, Entry]:
    if table is None:
        return load_seat_table()
    _validate(table)
    return table


def _import(target: str) -> Callable:
    module, _, attr = target.partition(":")
    return getattr(importlib.import_module(module), attr)


def _factory_target(entry: Entry) -> str:
    return entry if isinstance(entry, str) else entry["factory"]


def split_seat(name: str) -> tuple[str, str | None]:
    """``"beginner@aggressive"`` -> ``("beginner", "aggressive")``; a plain name has style ``None``."""
    base, sep, style = name.partition(STYLE_SEP)
    return base, (style if sep else None)


def seat_names(*, table: Mapping[str, Entry] | None = None) -> list[str]:
    """``human`` first, then the table's bare names in file order."""
    return [HUMAN, *_resolve(table)]


def seat_styles(base: str, *, table: Mapping[str, Entry] | None = None) -> list[tuple[str, str]]:
    """The ``(style, label)`` choices of seat ``base`` in order; empty for unstyled seats and ``human``."""
    seats = _resolve(table)
    entry = seats.get(base)
    if not isinstance(entry, Mapping) or "styles" not in entry:
        return []
    return list(_import(entry["styles"])())


def validate_seat_name(name: str, *, table: Mapping[str, Entry] | None = None) -> None:
    """Raise ValueError unless ``name`` is a seat, or a styled seat ``base@style`` with a style that seat offers."""
    seats = _resolve(table)
    base, style = split_seat(name)
    if base != HUMAN and base not in seats:
        raise ValueError(f"unknown seat {base!r}; known seats: {', '.join([HUMAN, *seats])}")
    if style is None:
        return
    choices = [s for s, _ in seat_styles(base, table=seats)]
    if not choices:
        raise ValueError(f"seat {base!r} has no play styles, so {name!r} is not a seat name")
    if style not in choices:
        shown = "an empty style" if not style else f"unknown style {style!r}"
        raise ValueError(f"seat {name!r}: {shown} for {base!r}; known styles: {', '.join(choices)}")


def make_seat(name: str, seed: int, player: int, *, table: Mapping[str, Entry] | None = None) -> Seat | None:
    """Build the named seat (``None`` for ``human``); a styled name also passes ``style=`` to the factory."""
    seats = _resolve(table)
    base, style = split_seat(name)
    if base != HUMAN and base not in seats:
        raise KeyError(f"unknown seat {base!r}; known seats: {', '.join([HUMAN, *seats])}")
    validate_seat_name(name, table=seats)
    if base == HUMAN:
        return None
    factory = _import(_factory_target(seats[base]))
    return factory(seed=seed, player=player) if style is None else factory(seed=seed, player=player, style=style)
