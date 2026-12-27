"""Scenarios with squadrons for tests: the learning game with some on both sides, and any scenario with random ones."""

from __future__ import annotations

import random
from dataclasses import replace

from armada.data.cards import load_ship_card
from armada.data.config import load_measurements, load_ship_geometry
from armada.data.squadrons import load_squadron_card, squadron_ids
from armada.geometry.overlap import components_overlap
from armada.geometry.shapes import PlacedShip, PlacedSquadron, ShipShape
from armada.scenarios.scenario import Scenario, SquadronPlacement, load_scenario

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
    m, area = load_measurements(), scenario.play_area
    radius = m.squadron_base.radius_mm
    taken = [PlacedShip(ShipShape.build(load_ship_geometry(p.card_id), m), p.pose)
             for fleet in scenario.fleets for p in fleet]
    sides = []
    for fleet, size in zip(scenario.fleets, sizes):
        faction = load_ship_card(fleet[0].card_id).faction
        cards = [i for i in squadron_ids() if load_squadron_card(i).faction == faction]
        side = []
        while len(side) < size:
            centre = rng.uniform(radius, area.width_mm - radius), rng.uniform(radius, area.depth_mm - radius)
            base = PlacedSquadron.at(centre, m)
            if not any(components_overlap(base, other, m.epsilon_mm) for other in taken):
                taken.append(base)
                side.append(SquadronPlacement(rng.choice(cards), *centre))
        sides.append(tuple(side))
    return replace(scenario, squadrons=tuple(sides))
