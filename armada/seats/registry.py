"""Seats by name, from ``seats.toml``; ``human`` is reserved and has no Seat object."""

from __future__ import annotations

import importlib
import tomllib
from collections.abc import Mapping
from pathlib import Path

from armada.seats.base import Seat

HUMAN = "human"
DEFAULT_TABLE = Path(__file__).with_name("seats.toml")


def _validate(table: Mapping[str, str]) -> None:
    for name, target in table.items():
        if name == HUMAN:
            raise ValueError(f"seat name {HUMAN!r} is reserved")
        module, sep, attr = target.partition(":") if isinstance(target, str) else ("", "", "")
        if not (sep and module and attr):
            raise ValueError(f"seat {name!r}: {target!r} must be 'module:name'")


def load_seat_table(path: Path | None = None) -> dict[str, str]:
    """Read and validate the ``[seats]`` table (default: the packaged ``seats.toml``)."""
    with (path or DEFAULT_TABLE).open("rb") as f:
        table = dict(tomllib.load(f).get("seats", {}))
    _validate(table)
    return table


def _resolve(table: Mapping[str, str] | None) -> Mapping[str, str]:
    if table is None:
        return load_seat_table()
    _validate(table)
    return table


def seat_names(*, table: Mapping[str, str] | None = None) -> list[str]:
    """``human`` first, then the table's names in file order."""
    return [HUMAN, *_resolve(table)]


def make_seat(name: str, seed: int, player: int, *, table: Mapping[str, str] | None = None) -> Seat | None:
    """Build the named seat (``None`` for ``human``); the factory gets ``seed=`` and ``player=``."""
    seats = _resolve(table)
    if name == HUMAN:
        return None
    if name not in seats:
        raise KeyError(f"unknown seat {name!r}; known seats: {', '.join([HUMAN, *seats])}")
    module, _, attr = seats[name].partition(":")
    return getattr(importlib.import_module(module), attr)(seed=seed, player=player)
