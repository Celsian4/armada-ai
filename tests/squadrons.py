"""Scenarios with squadrons for tests: the learning game with some on both sides, any scenario with random ones, and a
game of given ships and squadrons in the middle of something, such as a ship's move over squadrons."""

from __future__ import annotations

import math
import random
from collections.abc import Callable, Sequence
from dataclasses import replace

from armada.data.cards import load_ship_card
from armada.data.config import load_measurements, load_ship_geometry
from armada.data.squadrons import load_squadron_card, squadron_ids
from armada.engine.game import Game
from armada.engine.setup import new_game
from armada.geometry.maneuver import final_pose
from armada.geometry.overlap import components_overlap
from armada.geometry.primitives import Pose
from armada.geometry.shapes import PlacedShip, PlacedSquadron, ShipShape
from armada.rules.attack import ATTACK, AttackState
from armada.rules.compiler import load_ruleset
from armada.rules.flow import enter
from armada.scenarios.scenario import Scenario, ShipPlacement, SquadronPlacement, load_scenario

# Clear of the learning game's ships and of each other. Two of player 0's are of one card, and some places are floats
# that no short decimal gives back. Corran Horn has defense tokens.
SQUADRONS = (
    (SquadronPlacement("tie-fighter-squadron", 250.0, 100.0),
     SquadronPlacement("tie-fighter-squadron", 0.1 + 0.2 + 300, 100.0),
     SquadronPlacement("black-squadron", 2000 / 3, 90.0)),
    (SquadronPlacement("x-wing-squadron", 455.1, 1000 / 1.3), SquadronPlacement("corran-horn", 700.0, 800.0)),
)


def squadron_scenario(squadrons: tuple = SQUADRONS) -> Scenario:
    return replace(load_scenario("core_learn"), squadrons=squadrons)


def scatter_squadrons(scenario: Scenario, sizes: tuple[int, int], rng: random.Random) -> Scenario:
    """``scenario`` with ``sizes`` random squadrons of each side's faction, anywhere on the table where they fit."""
    sides = []
    for fleet in scenario.fleets:
        faction = load_ship_card(fleet[0].card_id).faction
        sides.append([i for i in squadron_ids() if load_squadron_card(i).faction == faction])
    return _scatter(scenario, sizes, rng, lambda side, placed: rng.choice(sides[side]))


def crowd_cards(scenario: Scenario, cards: tuple[Sequence[str], Sequence[str]], rng: random.Random) -> Scenario:
    """``scenario`` with one squadron of each of ``cards``, by side, where they fit in the middle of the table, half as
    wide and as deep: there they soon engage each other."""
    return _scatter(scenario, tuple(map(len, cards)), rng, lambda side, placed: cards[side][placed], margin=0.25)


def _scatter(scenario: Scenario, sizes: tuple[int, ...], rng: random.Random,
             card: Callable[[int, int], str], margin: float = 0.0) -> Scenario:
    """``card`` names the next squadron of a side that has so many. None is in the outer ``margin``, a share of the
    table's width and depth."""
    m, area = load_measurements(), scenario.play_area
    radius = m.squadron_base.radius_mm
    taken = [PlacedShip(ShipShape.build(load_ship_geometry(p.card_id), m), p.pose)
             for fleet in scenario.fleets for p in fleet]
    sides = []
    for player, size in enumerate(sizes):
        side = []
        while len(side) < size:
            centre = tuple(rng.uniform(margin * side_mm + radius, (1 - margin) * side_mm - radius)
                           for side_mm in (area.width_mm, area.depth_mm))
            base = PlacedSquadron.at(centre, m)
            if not any(components_overlap(base, other, m.epsilon_mm) for other in taken):
                taken.append(base)
                side.append(SquadronPlacement(card(player, len(side)), *centre))
        sides.append(tuple(side))
    return replace(scenario, squadrons=tuple(sides))


def table_scenario(ships, squadrons, obstacles=()) -> Scenario:
    """The learning game's table with these ``ships``, (owner, card, pose), at speed 1, and ``squadrons``, (owner, card,
    centre). Uids: ships by owner, then squadrons by owner, each in the order given."""
    fleets = tuple(tuple(ShipPlacement(card, pose, 1) for owner, card, pose in ships if owner == side)
                   for side in (0, 1))
    sides = tuple(tuple(SquadronPlacement(card, *centre) for owner, card, centre in squadrons if owner == side)
                  for side in (0, 1))
    return replace(load_scenario("core_learn"), fleets=fleets, squadrons=sides, obstacles=tuple(obstacles))


def table_game(ships, squadrons, *steps, features=None, obstacles=(), dials=None, tokens=None) -> Game:
    """A game with these ``steps`` to run, first one first; by default the Squadron phase and nothing after it.

    ``ships``, ``squadrons`` and ``obstacles`` are those of ``table_scenario``, the uids too. ``features`` are the
    switches of the ruleset that are not as they come. ``dials`` and ``tokens`` give ships, by uid, the command dials
    and command tokens they have."""
    scenario = table_scenario(ships, squadrons, obstacles)
    game = new_game(load_ruleset("amg-1.6.0", features=features), scenario, 1)
    game.state.stack = list(reversed(steps or [enter(game.ctx, "squadron_phase")]))
    for uid, given in (dials or {}).items():
        game.state.ships[uid].dials = list(given)
    for uid, given in (tokens or {}).items():
        game.state.ships[uid].command_tokens = list(given)
    return Game.from_state(game.state, game.ctx, auto_single=False)


# ---- a ship about to move over squadrons ----

SMALL = "cr90-corvette-a"
END = Pose(400.0, 400.0, math.pi / 2)  # where the ship ends its move
FAR = (1, SMALL, Pose(800.0, 800.0, 0.0))  # an enemy out of the way (uid 1)


def shape(card):
    return ShipShape.build(load_ship_geometry(card), load_measurements())


def before(card, end, speed=1):
    """Where a ship starts that ends at ``end`` when it goes straight ahead at ``speed``."""
    start = PlacedShip(shape(card), Pose(0.0, 0.0, 0.0))
    moved = final_pose(start, speed, (0,) * speed, "left", load_measurements().tool)
    c, s = math.cos(end.heading), math.sin(end.heading)
    return Pose(end.x - moved.x * c + moved.y * s, end.y - moved.x * s - moved.y * c, end.heading)


def flying(squadrons, card=SMALL, end=END, *, more=(FAR,), speed=1, obstacles=(), pose=None) -> Game:
    """A game in which ship 0, of player 0, is about to choose a course; straight ahead it ends at ``end``. (It comes
    there after the setup, which would refuse squadrons its start is over, as a slow ship's is.)"""
    game = table_game([(0, card, Pose(650.0, 600.0, 0.0)), *more], squadrons, obstacles=obstacles)
    game.state.stack = [enter(game.ctx, "maneuver", ship=0)]
    game.state.ships[0].pose = pose or before(card, end, speed)
    game.state.ships[0].speed = speed
    return game


# ---- an attack at some point of its steps ----

def in_attack(game, attacker, defender, *dice, zone=None, kind="squadron", obstructed=False, **changes) -> Game:
    """``game`` in the middle of an attack of ``attacker`` on ``defender`` (uids; ``zone`` of a ship), with ``dice``,
    (color, face) pairs, rolled. ``changes`` are other fields of the attack state."""
    game.state.bindings[ATTACK] = replace(AttackState(
        attacker=attacker, defender=defender, attacking_zone=None, defending_zone=zone, range="close",
        obstructed=obstructed, pool=tuple(dice), locked=(), spent_types=(), damage=None, redirects=(), deferred=(),
        kind=kind), **changes)
    return game


def die(game, color, *, hit=0, crit=0, accuracy=0) -> tuple[str, str]:
    """A (color, face) of the ruleset's dice that shows exactly these icons."""
    dice, wanted = game.ctx.ruleset.dice, {"hit": hit, "crit": crit, "accuracy": accuracy}
    return color, next(f for f in dice.dice[color].faces
                       if all(dice.icons[f].get(i, 0) == n for i, n in wanted.items()))


def every_card_scenario(half: int) -> Scenario:
    """The learning game's table with squadrons of all four factions crowding its middle: between them the scenarios of
    ``half`` 0 and 1 hold every squadron card once. (A side has cards of two factions, which no real fleet may.)"""
    cards = squadron_ids()[half::2]
    return crowd_cards(load_scenario("core_learn"), (cards[::2], cards[1::2]), random.Random(half))


def crowded_corner_scenario() -> Scenario:
    """Ship 0 (player 0's, at speed 3) flies straight into a corner of the table that enemy squadrons fill, over the
    one TIE fighter (player 0's, uid 2) that stands where it ends. Neither the ship nor what touches it has room for the
    TIE: only the nearest free place is legal for it. Ship 1 is player 1's, far off."""
    m = load_measurements()
    radius, speed = m.squadron_base.radius_mm, 3
    end = Pose(35.5 + 1.0, 21.5 + 1.0, math.pi)
    start = before(SMALL, end, speed)
    there, here = PlacedShip(shape(SMALL), end), PlacedShip(shape(SMALL), start)
    under, apart = (36.0, 22.0), 2 * radius + 0.5
    rows = [(radius + 0.1 + apart * i, radius + 0.1 + apart * j) for i in range(8) for j in range(6)]
    crowd = [p for p in rows if not any(components_overlap(PlacedSquadron.at(p, m), base, m.epsilon_mm)
                                        for base in (there, here))]
    return replace(load_scenario("core_learn"), obstacles=(),
                   fleets=((ShipPlacement(SMALL, start, speed),), (ShipPlacement(SMALL, FAR[2], 1),)),
                   squadrons=((SquadronPlacement("tie-fighter-squadron", *under),),
                              tuple(SquadronPlacement("x-wing-squadron", *p) for p in crowd)))
