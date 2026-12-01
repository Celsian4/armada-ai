"""Steps, decisions and chance: the vocabulary of the engine's stack."""

from __future__ import annotations

from collections.abc import Hashable
from dataclasses import dataclass
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from armada.engine.game import EngineContext
    from armada.engine.state import GameState


@dataclass(frozen=True)
class Option:
    payload: Hashable
    label: str


@dataclass(frozen=True)
class Decision:
    player: int
    kind: str
    prompt: str
    options: tuple[Option, ...]  # canonical order
    context: tuple[tuple[str, Hashable], ...] = ()
    hidden_from_opponent: bool = False


@dataclass(frozen=True)
class Chance:
    kind: str
    outcomes: tuple[Hashable, ...] | None  # listed when finite and small
    sampler: str  # key into EngineContext.samplers: (GameState, rng) -> outcome


RunResult = Decision | Chance | None


@dataclass(frozen=True)
class Step:
    """Base for stack entries. Subclasses are frozen dataclasses: no closures, no generators.

    ``run`` either changes state (optionally pushing child steps onto ``g.stack``) and returns
    None, or returns a Decision/Chance to ask. A step that returns a Decision/Chance must NOT
    also push children: it stays on top as the pending step, and ``answer`` (which runs after
    the step is popped) is where it changes state and pushes any follow-up steps. ``answer`` may
    reject a payload by raising ValueError before changing anything; the step then stays pending.
    """

    def run(self, g: GameState, ctx: EngineContext) -> RunResult:
        raise NotImplementedError

    def answer(self, g: GameState, ctx: EngineContext, payload: Hashable) -> None:
        raise NotImplementedError(f"{type(self).__name__} asks nothing")
