"""Mutable game state. ``clone()`` is explicit and cheap: search clones state constantly."""

from __future__ import annotations

import random
from collections.abc import Hashable, Mapping
from dataclasses import dataclass, field
from functools import lru_cache
from typing import TYPE_CHECKING, Literal

from armada.geometry.primitives import Pose
from armada.geometry.shapes import Obstacle, PlacedShip, PlacedSquadron, ShipShape

if TYPE_CHECKING:
    from armada.data.config import Measurements
    from armada.engine.events import Event
    from armada.engine.steps import Step

TokenState = Literal["ready", "exhausted", "discarded"]

# Performance knob (not a game number): bound on distinct (shape, pose) placements kept, and as many of squadrons.
PLACEMENT_CACHE_SIZE = 65536


@lru_cache(maxsize=PLACEMENT_CACHE_SIZE)
def _placed(shape: ShipShape, pose: Pose) -> PlacedShip:
    return PlacedShip(shape, pose)


@lru_cache(maxsize=PLACEMENT_CACHE_SIZE)
def _placed_squadron(centre: tuple[float, float], m: Measurements) -> PlacedSquadron:
    return PlacedSquadron.at(centre, m)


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
    raid_tokens: list[str] = field(default_factory=list)  # commands the ship cannot resolve

    def clone(self) -> ShipState:
        return ShipState(
            self.uid, self.owner, self.card_id, self.pose, self.speed,
            dict(self.shields), list(self.tokens), list(self.dials), self.revealed_dial,
            list(self.command_tokens), list(self.faceup), list(self.facedown),
            list(self.resolved_commands), self.activated, self.destroyed, list(self.raid_tokens),
        )

    def placed(self, shapes: Mapping[str, ShipShape]) -> PlacedShip:
        # One shape object exists per card id, so keying by shape equals keying by card_id.
        return _placed(shapes[self.card_id], self.pose)


@dataclass(slots=True)
class SquadronState:
    uid: int  # in one number space with the ships', after them
    owner: int
    card_id: str
    centre: tuple[float, float]
    hull: int  # points left
    tokens: list[tuple[str, TokenState]]
    activated: bool = False
    destroyed: bool = False

    def clone(self) -> SquadronState:
        return SquadronState(self.uid, self.owner, self.card_id, self.centre, self.hull, list(self.tokens),
                             self.activated, self.destroyed)

    def placed(self, m: Measurements) -> PlacedSquadron:
        return _placed_squadron(self.centre, m)


Unit = ShipState | SquadronState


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
    squadrons: list[SquadronState] = field(default_factory=list)  # by uid, destroyed ones included

    def clone(self) -> GameState:
        rng = random.Random()
        rng.setstate(self.rng.getstate())
        return GameState(
            self.ruleset_id, self.round, self.phase, self.first_player, self.turn_player,
            [p.clone() for p in self.players], [s.clone() for s in self.ships],
            self.obstacles, [d.clone() for d in self.decks], self.deck_of_player,
            list(self.stack), rng, list(self.history), list(self.events), dict(self.bindings),
            [s.clone() for s in self.squadrons],
        )
