"""Starting a game: the engine context for a ruleset, and ``new_game`` from a scenario (spec 14)."""

from __future__ import annotations

import random
from collections.abc import Iterable, Sequence
from functools import lru_cache
from types import MappingProxyType

import armada.rules.blocks  # noqa: F401  (registers the blocks rule entries call)
import armada.rules.damage_cards  # noqa: F401  (registers the damage card entry kind and its blocks)
import armada.rules.flow  # noqa: F401  (registers the built-in flow modules)
from armada.data.cards import load_ship_card
from armada.data.config import Measurements, PlayArea, load_measurements, load_obstacles, load_ship_geometry
from armada.data.squadrons import load_squadron_card
from armada.engine.deck import RESHUFFLE, sample_reshuffle
from armada.engine.game import EngineContext, Game
from armada.engine.state import DeckState, GameState, PlayerState, ShipState, SquadronState
from armada.geometry.overlap import components_overlap, inside_play_area
from armada.geometry.shapes import Obstacle, ShipShape
from armada.rules import registry
from armada.rules.attack import dice_samplers
from armada.rules.compiler import CompiledRuleset, load_ruleset
from armada.rules.entries import entries_for
from armada.rulesets.data import GameRules
from armada.scenarios.scenario import Scenario, SquadronPlacement

SETUP_PHASE = "setup"  # the phase name before the first flow module starts the game


@lru_cache(maxsize=1)
def _measurements() -> Measurements:
    return load_measurements()


@lru_cache(maxsize=None)
def _shape(card_id: str) -> ShipShape:
    # One shape object per card id for the whole process, so placement caches keyed by shape stay warm.
    return ShipShape.build(load_ship_geometry(card_id), _measurements())


def build_context(compiled: CompiledRuleset, card_ids: Iterable[str] = (),
                  play_area: PlayArea | None = None, squadron_ids: Iterable[str] = ()) -> EngineContext:
    """The shared, read-only context for games of ``compiled`` with ships of ``card_ids`` and squadrons of
    ``squadron_ids``."""
    ids = sorted(set(card_ids))
    return EngineContext(
        ruleset=compiled,
        measurements=_measurements(),
        shapes=MappingProxyType({i: _shape(i) for i in ids}),
        samplers=MappingProxyType({**dice_samplers(compiled.dice), RESHUFFLE: sample_reshuffle}),
        entries_for=entries_for,
        cards=MappingProxyType({i: load_ship_card(i) for i in ids}),
        play_area=play_area,
        squadron_cards=MappingProxyType({i: load_squadron_card(i) for i in sorted(set(squadron_ids))}),
    )


def pass_tokens(fleet_sizes: tuple[int, int], first_player: int, rules: GameRules) -> tuple[int, int]:
    """Pass tokens per player (RRG: Pass Tokens): the player with fewer ships gets the difference, less
    ``rules.first_player_pass_token_reduction`` if that player is the first player."""
    a, b = fleet_sizes
    out = [0, 0]
    if a != b:
        fewer = 0 if a < b else 1
        n = abs(a - b) - (rules.first_player_pass_token_reduction if fewer == first_player else 0)
        out[fewer] = max(0, n)
    return out[0], out[1]


def _ship(uid: int, owner: int, card_id: str, pose, speed: int, ctx: EngineContext) -> ShipState:
    card = ctx.cards[card_id]
    return ShipState(
        uid=uid, owner=owner, card_id=card_id, pose=pose, speed=speed, shields=dict(card.shields),
        tokens=[(t, "ready") for t in card.defense_tokens], dials=[], revealed_dial=None, command_tokens=[],
        faceup=[], facedown=[], resolved_commands=[], activated=False, destroyed=False,
    )


def _squadron(uid: int, owner: int, placement: SquadronPlacement, ctx: EngineContext) -> SquadronState:
    card = ctx.squadron_cards[placement.card_id]
    return SquadronState(uid=uid, owner=owner, card_id=placement.card_id, centre=(placement.x, placement.y),
                         hull=card.hull, tokens=[(t, "ready") for t in card.defense_tokens])


def _check_places(squadrons: Sequence[SquadronState], ships: Sequence[ShipState], ctx: EngineContext) -> None:
    """ValueError for the first squadron that is not wholly on the table or overlaps a ship or an earlier squadron."""
    eps = ctx.measurements.epsilon_mm
    taken = [(ctx.cards[s.card_id].name, s.placed(ctx.shapes)) for s in ships]
    for squadron in squadrons:
        name, base = ctx.squadron_cards[squadron.card_id].name, squadron.placed(ctx.measurements)
        x, y = squadron.centre
        if not inside_play_area(base, ctx.play_area, eps):
            raise ValueError(f"{name} at ({x:g}, {y:g}) is not wholly on the table.")
        for other, component in taken:
            if components_overlap(base, component, eps):
                raise ValueError(f"{name} at ({x:g}, {y:g}) overlaps {other}.")
        taken.append((name, base))


def new_game(ruleset: CompiledRuleset | str, scenario: Scenario, seed: int, *, auto_single: bool = True) -> Game:
    """A game of ``scenario`` under ``ruleset``, with the first flow module's start step on the stack.

    Ships get uids 0.. in order, player 0's fleet first; each starts with maximum shields and ready defense
    tokens. Squadrons get the uids after the last ship's, player 0's first; each starts with full hull and ready
    defense tokens. ValueError for squadrons under rules that have none, and for one that is not wholly on the table
    or overlaps a ship or another squadron. Each damage deck (one shared deck, or one per player when the ruleset's
    deck is not shared) is shuffled with the game's own rng, seeded with ``seed``.
    """
    compiled = load_ruleset(ruleset) if isinstance(ruleset, str) else ruleset
    switched = dict(compiled.raw.features)
    for name, pinned in sorted(scenario.features.items()):
        if switched.get(name) != pinned:
            raise ValueError(f"scenario pins feature {name!r} {'on' if pinned else 'off'} but the ruleset "
                             f"{compiled.raw.id!r} was loaded with it {'on' if switched.get(name) else 'off'}")
    if any(scenario.squadrons) and not compiled.rules.squadrons_per_turn:
        raise ValueError("this game's rules have no squadrons, so its fleets may hold only ships.")
    ctx = build_context(compiled, scenario.card_ids(), scenario.play_area, scenario.squadron_ids())
    rng = random.Random(seed)
    placements = [(owner, p) for owner, fleet in enumerate(scenario.fleets) for p in fleet]
    ships = [_ship(uid, owner, p.card_id, p.pose, p.speed, ctx) for uid, (owner, p) in enumerate(placements)]
    flown = [(owner, p) for owner, fleet in enumerate(scenario.squadrons) for p in fleet]
    squadrons = [_squadron(uid, owner, p, ctx) for uid, (owner, p) in enumerate(flown, len(ships))]
    _check_places(squadrons, ships, ctx)
    tokens = pass_tokens((len(scenario.fleets[0]), len(scenario.fleets[1])), scenario.first_player, compiled.rules)
    players = [PlayerState(i, 0, n, False) for i, n in enumerate(tokens)]
    deck_of_player = (0, 0) if compiled.deck.shared else (0, 1)
    decks = []
    for _ in range(max(deck_of_player) + 1):
        cards = list(compiled.deck.cards)
        rng.shuffle(cards)
        decks.append(DeckState(cards, [], []))
    specs = load_obstacles()
    obstacles = tuple(Obstacle.place(specs[name], pose) for name, pose in scenario.obstacles)
    first = compiled.flow[0] if compiled.flow else None
    start = registry.FLOW_MODULES[first](ctx).start if first in registry.FLOW_MODULES else None
    if start is None:
        raise ValueError(f"the first flow module {first!r} of {compiled.raw.id!r} has no start step")
    state = GameState(
        ruleset_id=compiled.raw.id, round=0, phase=SETUP_PHASE, first_player=scenario.first_player,
        turn_player=scenario.first_player, players=players, ships=ships, obstacles=obstacles, decks=decks,
        deck_of_player=deck_of_player, stack=[start], rng=rng, history=[], events=[], bindings={},
        squadrons=squadrons,
    )
    return Game(state, ctx, auto_single)
