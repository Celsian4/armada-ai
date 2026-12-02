"""What the search core needs from a game: ``EngineSearchGame`` adapts the engine; the toy games in tests implement
it too."""

from __future__ import annotations

from collections.abc import Hashable
from typing import TYPE_CHECKING, Protocol

from armada.engine.steps import Chance, Decision

if TYPE_CHECKING:
    from armada.engine.game import Game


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


class EngineSearchGame(SearchGame):
    """A ``SearchGame`` over an engine ``Game`` (usually a determinization): pending decisions come from
    ``game.current()``, so single-option decisions are answered as the game's ``auto_single`` says."""

    def __init__(self, game: Game) -> None:
        self.game = game

    def clone(self) -> EngineSearchGame:
        return EngineSearchGame(self.game.clone())

    def pending(self) -> Decision | Chance | None:
        return self.game.current()

    def apply(self, payload: Hashable) -> None:
        self.game.apply(payload)

    def resolve_chance(self) -> None:
        self.game.resolve_chance()

    def scores(self) -> tuple[float, float]:
        s = self.game.result().scores
        return float(s[0]), float(s[1])

    def round(self) -> int:
        return self.game.state.round
