"""The game loop: runs the step stack, asking decisions and resolving chance."""

from __future__ import annotations

from collections.abc import Callable, Hashable, Mapping
from dataclasses import dataclass, field
from types import MappingProxyType
from typing import TYPE_CHECKING, Any

from armada.data.cards import ShipCard
from armada.data.squadrons import SquadronCard
from armada.engine.state import GameState
from armada.engine.steps import Chance, Decision, RunResult

if TYPE_CHECKING:
    from armada.engine.observation import Observation
    from armada.rules.flow.end import GameResult

_EMPTY: Mapping[str, Any] = MappingProxyType({})


def _no_entries(*_args: Any, **_kwargs: Any) -> tuple:
    return ()


@dataclass(frozen=True)
class EngineContext:
    """Immutable, shared (never cloned) data and registries the steps consult."""

    ruleset: Any = None
    measurements: Any = None
    shapes: Mapping[str, Any] = _EMPTY
    samplers: Mapping[str, Callable[..., Hashable]] = _EMPTY
    entries_for: Callable[..., tuple] = field(default=_no_entries)  # (g, ctx, moment, bindings)
    cards: Mapping[str, ShipCard] = _EMPTY
    play_area: Any = None  # the scenario's PlayArea
    squadron_cards: Mapping[str, SquadronCard] = _EMPTY


class Game:
    def __init__(self, state: GameState, ctx: EngineContext, auto_single: bool = True) -> None:
        self.state = state
        self.ctx = ctx
        self.auto_single = auto_single
        self._pending: Decision | Chance | None = None

    @classmethod
    def from_state(cls, state: GameState, ctx: EngineContext, auto_single: bool = True) -> Game:
        return cls(state, ctx, auto_single)

    def clone(self) -> Game:
        g = Game(self.state.clone(), self.ctx, self.auto_single)
        g._pending = self._pending  # frozen, so sharing is safe
        return g

    def result(self) -> GameResult:
        from armada.rules.flow.end import result  # deferred: the flow modules import the engine

        return result(self.state, self.ctx)

    def observe(self, player: int) -> Observation:
        from armada.engine.observation import observe  # deferred: observation imports this module

        return observe(self, player)

    def is_over(self) -> bool:
        return self.current() is None

    def current(self) -> Decision | Chance | None:
        """Run steps until one asks; None means the game is over. With ``auto_single`` a forced decision is answered
        on the way."""
        while True:
            if self._pending is None:
                self._pending = self._advance()
                if self._pending is None:
                    return None
            p = self._pending
            if self.auto_single and isinstance(p, Decision) and p.forced:
                self._answer(p.options[0].payload)
                continue
            return p

    def _advance(self) -> RunResult:
        stack = self.state.stack
        while stack:
            step = stack.pop()
            result = step.run(self.state, self.ctx)
            if result is not None:
                stack.append(step)
                return result
        return None

    def _answer(self, payload: Hashable) -> None:
        step = self.state.stack.pop()
        self._pending = None
        step.answer(self.state, self.ctx, payload)
        self.state.history.append(payload)

    def apply(self, payload: Hashable) -> None:
        """Answer the pending decision with one of its options or, when it is open, with any payload the asking step's
        ``validate`` accepts. ValueError otherwise, before anything changes."""
        pending = self.current()
        if isinstance(pending, Chance):
            raise ValueError("a chance event is pending; use resolve_chance")
        if pending is None:
            raise ValueError("the game is over")
        matched = next((o for o in pending.options if o.payload == payload), None)
        if matched is not None:
            self._answer(matched.payload)  # the option's own payload: True == 1, but the record must hold the 1
            return
        if not pending.open:
            raise ValueError(f"illegal payload {payload!r} for {pending.kind}")
        self.state.stack[-1].validate(self.state, self.ctx, payload)
        self._answer(payload)

    def resolve_chance(self, outcome: Hashable | None = None) -> None:
        pending = self.current()
        if isinstance(pending, Decision):
            raise ValueError("a decision is pending; use apply")
        if pending is None:
            raise ValueError("the game is over")
        if outcome is None:
            outcome = self.ctx.samplers[pending.sampler](self.state, self.state.rng)
        elif pending.outcomes is not None:
            if outcome not in pending.outcomes:
                raise ValueError(f"outcome {outcome!r} not possible for {pending.kind}")
        else:
            # Unlisted outcomes: the pending step checks a supplied outcome before anything changes.
            self.state.stack[-1].validate(self.state, self.ctx, outcome)
        self._answer(outcome)
