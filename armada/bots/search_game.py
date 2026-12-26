"""What the search core needs from a game: ``EngineSearchGame`` adapts the engine; the toy games in tests implement
it too."""

from __future__ import annotations

from collections.abc import Hashable
from dataclasses import replace
from typing import TYPE_CHECKING, Protocol

from armada.engine.steps import Chance, Decision, Option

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
    ``game.current()``, so single-option decisions are answered as the game's ``auto_single`` says.

    With ``root_options`` the decision pending now, until it is answered, offers only those of its options."""

    def __init__(self, game: Game, root_options: tuple[Option, ...] | None = None) -> None:
        self.game = game
        self.root_options = root_options

    def clone(self) -> EngineSearchGame:
        return EngineSearchGame(self.game.clone(), self.root_options)

    def pending(self) -> Decision | Chance | None:
        pending = self.game.current()
        if self.root_options is None or not isinstance(pending, Decision):
            return pending
        return replace(pending, options=self.root_options)

    def apply(self, payload: Hashable) -> None:
        self.game.apply(payload)
        self.root_options = None

    def resolve_chance(self) -> None:
        self.game.resolve_chance()

    def scores(self) -> tuple[float, float]:
        s = self.game.result().scores
        return float(s[0]), float(s[1])

    def round(self) -> int:
        return self.game.state.round
