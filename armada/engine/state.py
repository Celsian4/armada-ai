"""Mutable game state. ``clone()`` is explicit and cheap: search clones state constantly."""

from __future__ import annotations

import random
from collections.abc import Hashable, Mapping
from dataclasses import dataclass
from functools import lru_cache
from typing import TYPE_CHECKING, Literal

from armada.geometry.primitives import Pose
from armada.geometry.shapes import Obstacle, PlacedShip, ShipShape

if TYPE_CHECKING:
    from armada.engine.events import Event
    from armada.engine.steps import Step

TokenState = Literal["ready", "exhausted", "discarded"]

# Performance knob (not a game number): bound on distinct (shape, pose) placements kept.
PLACEMENT_CACHE_SIZE = 65536


@lru_cache(maxsize=PLACEMENT_CACHE_SIZE)
def _placed(shape: ShipShape, pose: Pose) -> PlacedShip:
    return PlacedShip(shape, pose)


@dataclass(slots=True)
class ShipState:
    uid: int
    owner: int
    card_id: str
    pose: Pose
    speed: int
    shields: dict[str, int]
    tokens: list[tuple[str, TokenState]]
    dials: list[str]
    revealed_dial: str | None
    command_tokens: list[str]
    faceup: list[str]
    facedown: list[str]
    resolved_commands: list[str]
    activated: bool
    destroyed: bool

    def clone(self) -> ShipState:
        return ShipState(
            self.uid, self.owner, self.card_id, self.pose, self.speed,
            dict(self.shields), list(self.tokens), list(self.dials), self.revealed_dial,
            list(self.command_tokens), list(self.faceup), list(self.facedown),
            list(self.resolved_commands), self.activated, self.destroyed,
        )

    def placed(self, shapes: Mapping[str, ShipShape]) -> PlacedShip:
        # One shape object exists per card id, so keying by shape equals keying by card_id.
        return _placed(shapes[self.card_id], self.pose)


@dataclass(slots=True)
class PlayerState:
    index: int
    score: int
    pass_tokens: int
    passed_with_token_last_turn: bool

    def clone(self) -> PlayerState:
        return PlayerState(self.index, self.score, self.pass_tokens, self.passed_with_token_last_turn)


@dataclass(slots=True)
class DeckState:
    draw: list[str]  # draw[0] is the top
    discard_faceup: list[str]
    discard_facedown: list[str]

    def clone(self) -> DeckState:
        return DeckState(list(self.draw), list(self.discard_faceup), list(self.discard_facedown))


@dataclass(slots=True)
class GameState:
    ruleset_id: str
    round: int
    phase: str
    first_player: int
    turn_player: int
    players: list[PlayerState]
    ships: list[ShipState]
    obstacles: tuple[Obstacle, ...]
    decks: list[DeckState]
    deck_of_player: tuple[int, int]
    stack: list[Step]  # steps are immutable, so clones share them
    rng: random.Random
    history: list[Hashable]
    events: list[Event]
    bindings: dict  # values are treated as immutable

    def clone(self) -> GameState:
        rng = random.Random()
        rng.setstate(self.rng.getstate())
        return GameState(
            self.ruleset_id, self.round, self.phase, self.first_player, self.turn_player,
            [p.clone() for p in self.players], [s.clone() for s in self.ships],
            self.obstacles, [d.clone() for d in self.decks], self.deck_of_player,
            list(self.stack), rng, list(self.history), list(self.events), dict(self.bindings),
        )
