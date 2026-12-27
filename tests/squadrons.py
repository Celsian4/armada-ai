"""A scenario with squadrons for tests: the learning game, with some on both sides."""

from __future__ import annotations

from dataclasses import replace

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
