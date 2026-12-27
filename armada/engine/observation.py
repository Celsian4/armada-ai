"""What one player may know (spec 9), and full games that match it.

``observe(game, player)`` returns an ``Observation``: a frozen, hashable view holding only what ``player`` may
know, plus the public engine position a ``Game`` needs to go on (the step stack, the pending decision or chance,
the bindings). Hidden from it:

- the opponent's command dials until revealed (only how many each ship has);
- the damage deck order and the identity of every face-down damage card, on a ship or discarded, from everyone,
  their owner included (only how many);
- the game's history of answers and chance outcomes (it holds the opponent's dial choices and deck orders) and
  its random generator;
- in the event log, every event ``player`` may not see, which appears in its redacted form or not at all.

Nothing else holds hidden data: steps, bindings and decisions name face-down cards by position, never identity,
and hold no dial contents (``tests/engine/test_observation.py`` checks this over whole games).

``determinize(observation, ctx, rng)`` builds a ``Game`` that matches the observation: the opponent's unrevealed
dials are drawn uniformly from the ruleset's commands (or by ``dial_sampler``), and the unknown damage cards (each
deck's full list less the cards this player can see) are shuffled into the hidden slots. Bots hold only
observations (spec 10), so this never needs the true game.
"""

from __future__ import annotations

import random
from collections import Counter
from collections.abc import Callable, Hashable, Mapping, Sequence
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from armada.engine.events import Event
from armada.engine.game import EngineContext, Game
from armada.engine.state import (
    DeckState, GameState, PlayerState, ShipState, SquadronState, TokenState, _placed, _placed_squadron,
)
from armada.engine.steps import Chance, Decision, Step
from armada.geometry.primitives import Pose
from armada.geometry.shapes import Obstacle, PlacedShip, PlacedSquadron, ShipShape

if TYPE_CHECKING:
    from armada.data.config import Measurements

DialSampler = Callable[["Observation", "ShipView", random.Random], Sequence[str]]


@dataclass(frozen=True)
class ShipView:
    uid: int
    owner: int
    card_id: str
    pose: Pose
    speed: int
    shields: tuple[tuple[str, int], ...]  # in the ship's own zone order
    tokens: tuple[tuple[str, TokenState], ...]
    dial_count: int
    dials: tuple[str, ...] | None  # the dial stack, top first, for its owner; None for the opponent
    revealed_dial: str | None
    command_tokens: tuple[str, ...]
    faceup: tuple[str, ...]
    facedown_count: int
    resolved_commands: tuple[str, ...]
    activated: bool
    destroyed: bool
    raid_tokens: tuple[str, ...]

    def placed(self, shapes: Mapping[str, ShipShape]) -> PlacedShip:
        return _placed(shapes[self.card_id], self.pose)


@dataclass(frozen=True)
class SquadronView:
    """A squadron. Everything about it is public."""

    uid: int
    owner: int
    card_id: str
    centre: tuple[float, float]
    hull: int
    tokens: tuple[tuple[str, TokenState], ...]
    activated: bool
    destroyed: bool

    def placed(self, m: Measurements) -> PlacedSquadron:
        return _placed_squadron(self.centre, m)


@dataclass(frozen=True)
class PlayerView:
    index: int
    score: int
    pass_tokens: int
    passed_with_token_last_turn: bool


@dataclass(frozen=True)
class Observation:
    player: int
    ruleset_id: str
    round: int
    phase: str
    first_player: int
    turn_player: int
    ships: tuple[ShipView, ...]  # in the game's ship order (by uid)
    squadrons: tuple[SquadronView, ...]  # by uid
    players: tuple[PlayerView, ...]
    # Fixed by the scenario for the whole game; obstacles compare by identity, so they are left out of equality.
    obstacles: tuple[Obstacle, ...] = field(compare=False)
    deck_of_player: tuple[int, int]
    deck_counts: tuple[int, ...]  # cards left in each draw pile
    discard_faceup: tuple[tuple[str, ...], ...]  # per deck
    discard_facedown_counts: tuple[int, ...]  # per deck
    stack: tuple[Step, ...]  # bottom first
    bindings: tuple[tuple[Hashable, Hashable], ...]  # sorted by the key's repr
    events: tuple[Event, ...]  # the whole log, as this player sees it
    pending: Decision | Chance | None


def _ship_view(s: ShipState, player: int) -> ShipView:
    return ShipView(
        uid=s.uid, owner=s.owner, card_id=s.card_id, pose=s.pose, speed=s.speed,
        shields=tuple(s.shields.items()), tokens=tuple(s.tokens), dial_count=len(s.dials),
        dials=tuple(s.dials) if s.owner == player else None, revealed_dial=s.revealed_dial,
        command_tokens=tuple(s.command_tokens), faceup=tuple(s.faceup), facedown_count=len(s.facedown),
        resolved_commands=tuple(s.resolved_commands), activated=s.activated, destroyed=s.destroyed,
        raid_tokens=tuple(s.raid_tokens),
    )


def _squadron_view(s: SquadronState) -> SquadronView:
    return SquadronView(s.uid, s.owner, s.card_id, s.centre, s.hull, tuple(s.tokens), s.activated, s.destroyed)


def observe(g: Game, player: int) -> Observation:
    """What ``player`` may know of ``g`` now. Runs the game up to its next decision or chance first
    (``g.current()``), as the game loop does before asking."""
    pending = g.current()
    s = g.state
    events = tuple(e for e in (ev.seen_by(player) for ev in s.events) if e is not None)
    return Observation(
        player=player, ruleset_id=s.ruleset_id, round=s.round, phase=s.phase, first_player=s.first_player,
        turn_player=s.turn_player, ships=tuple(_ship_view(x, player) for x in s.ships),
        squadrons=tuple(_squadron_view(x) for x in s.squadrons),
        players=tuple(PlayerView(p.index, p.score, p.pass_tokens, p.passed_with_token_last_turn) for p in s.players),
        obstacles=s.obstacles, deck_of_player=s.deck_of_player,
        deck_counts=tuple(len(d.draw) for d in s.decks),
        discard_faceup=tuple(tuple(d.discard_faceup) for d in s.decks),
        discard_facedown_counts=tuple(len(d.discard_facedown) for d in s.decks),
        stack=tuple(s.stack), bindings=tuple(sorted(s.bindings.items(), key=lambda kv: repr(kv[0]))),
        events=events, pending=pending,
    )


def _dials(obs: Observation, view: ShipView, ctx: EngineContext, rng: random.Random,
           dial_sampler: DialSampler | None) -> list[str]:
    if view.dials is not None:
        return list(view.dials)
    commands = ctx.ruleset.rules.commands
    if dial_sampler is None:
        return [rng.choice(commands) for _ in range(view.dial_count)]
    dials = list(dial_sampler(obs, view, rng))
    if len(dials) != view.dial_count or any(d not in commands for d in dials):
        raise ValueError(f"dial sampler gave {dials!r} for ship {view.uid}: "
                         f"want {view.dial_count} of {commands}")
    return dials


def _unknown_cards(obs: Observation, deck: int, cards: tuple[str, ...]) -> list[str]:
    """The deck's cards this player cannot see, in canonical (sorted) order."""
    seen = Counter(obs.discard_faceup[deck])
    for v in obs.ships:
        if obs.deck_of_player[v.owner] == deck:
            seen.update(v.faceup)
    full = Counter(cards)
    if seen - full:
        raise ValueError(f"deck {deck}: visible cards {sorted((seen - full).elements())} are not in the deck list")
    return sorted((full - seen).elements())


def determinize(obs: Observation, ctx: EngineContext, rng: random.Random, dial_sampler: DialSampler | None = None,
                *, auto_single: bool = True) -> Game:
    """A full ``Game`` matching ``obs``: ``observe(determinize(obs, ...), obs.player) == obs``.

    The opponent's unrevealed dials are drawn uniformly from ``ctx``'s ruleset commands with ``rng``, or by
    ``dial_sampler(obs, ship_view, rng)``, which returns the ship's dials top first. Each deck's unknown cards
    (the ruleset's deck list less every card this player sees: face up on ships and face-up discards) are
    shuffled with ``rng`` into its hidden slots: the draw pile, face-down cards on ships, face-down discards.
    The game's own generator is seeded from ``rng``; its history starts empty.
    """
    if obs.ruleset_id != ctx.ruleset.raw.id:
        raise ValueError(f"observation of ruleset {obs.ruleset_id!r} with a context for {ctx.ruleset.raw.id!r}")
    dials = [_dials(obs, v, ctx, rng, dial_sampler) for v in obs.ships]
    facedown: list[list[str]] = [[] for _ in obs.ships]
    decks = []
    for d, count in enumerate(obs.deck_counts):
        cards = _unknown_cards(obs, d, ctx.ruleset.deck.cards)
        mine = [i for i, v in enumerate(obs.ships) if obs.deck_of_player[v.owner] == d]
        slots = count + sum(obs.ships[i].facedown_count for i in mine) + obs.discard_facedown_counts[d]
        if len(cards) != slots:
            raise ValueError(f"deck {d}: {len(cards)} unknown cards for {slots} hidden slots")
        rng.shuffle(cards)
        draw, rest = cards[:count], cards[count:]
        for i in mine:
            n = obs.ships[i].facedown_count
            facedown[i], rest = rest[:n], rest[n:]
        decks.append(DeckState(draw, list(obs.discard_faceup[d]), rest))
    ships = [
        ShipState(v.uid, v.owner, v.card_id, v.pose, v.speed, dict(v.shields), list(v.tokens), dials[i],
                  v.revealed_dial, list(v.command_tokens), list(v.faceup), facedown[i], list(v.resolved_commands),
                  v.activated, v.destroyed, list(v.raid_tokens))
        for i, v in enumerate(obs.ships)
    ]
    squadrons = [SquadronState(v.uid, v.owner, v.card_id, v.centre, v.hull, list(v.tokens), v.activated, v.destroyed)
                 for v in obs.squadrons]
    state = GameState(
        ruleset_id=obs.ruleset_id, round=obs.round, phase=obs.phase, first_player=obs.first_player,
        turn_player=obs.turn_player, players=[PlayerState(p.index, p.score, p.pass_tokens, p.passed_with_token_last_turn)
                                         for p in obs.players], ships=ships,
        obstacles=obs.obstacles, decks=decks, deck_of_player=obs.deck_of_player, stack=list(obs.stack),
        rng=random.Random(rng.getrandbits(64)), history=[], events=list(obs.events), bindings=dict(obs.bindings),
        squadrons=squadrons,
    )
    game = Game(state, ctx, auto_single)
    game._pending = obs.pending  # the step on top of the stack already asked it
    return game


def determinize_from(base: Game, player: int, rng: random.Random, dial_sampler: DialSampler | None = None) -> Game:
    """``determinize(observe(base, player), ...)``: a convenience for tests and tools that hold the true game."""
    return determinize(observe(base, player), base.ctx, rng, dial_sampler, auto_single=base.auto_single)
