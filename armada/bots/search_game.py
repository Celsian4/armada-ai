"""What the search core needs from a game: the engine adapter (and the toy games in tests) implement this."""

from __future__ import annotations

from collections.abc import Hashable
from typing import Protocol

from armada.engine.steps import Chance, Decision


class SearchGame(Protocol):
    def clone(self) -> SearchGame: ...

    def pending(self) -> Decision | Chance | None:  # None when the game is over
        ...

    def apply(self, payload: Hashable) -> None: ...

    def resolve_chance(self) -> None:  # with the game's own generator
        ...

    def scores(self) -> tuple[float, float]:  # raw points per player, final or evaluated
        ...

    def round(self) -> int: ...
