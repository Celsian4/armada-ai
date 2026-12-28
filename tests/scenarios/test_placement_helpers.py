"""The public placement helpers, and ``random_scenario`` still giving what it gave before it used them."""

import random
from dataclasses import replace

import pytest

from armada.data.config import PlayArea, load_measurements, load_obstacles
from armada.geometry.overlap import components_overlap, in_deployment_zone, in_setup_area
from armada.geometry.primitives import Pose
from armada.geometry.ranges import distance_band
from armada.geometry.shapes import Obstacle, PlacedShip
from armada.scenarios.random_scenario import (
    place_obstacles,
    random_scenario,
    random_ship_placement,
    random_squadron_placements,
)
from armada.scenarios.scenario import Scenario, ShipPlacement

M = load_measurements()
PA = PlayArea.from_preset(M, "core")
RS = "amg-1.6.0"
FLEETS = (("victory-ii-class-star-destroyer",), ("cr90-corvette-a", "nebulon-b-escort-frigate"))
KINDS = ("asteroid_field_1", "debris_field_1", "station")

# What random_scenario(RS, FLEETS, PA, random.Random(0), KINDS) returned before the placement functions became
# public (captured from the old code at 233a562). It moves only if the measurement data or the sampling does.
SEED_0 = Scenario(
    ruleset=RS,
    play_area=PA,
    fleets=(
        (ShipPlacement("victory-ii-class-star-destroyer",
                       Pose(x=465.06395892927173, y=105.57041318175398, heading=1.472069683784442), speed=2),),
        (ShipPlacement("cr90-corvette-a",
                       Pose(x=601.3242532182695, y=842.3068639547665, heading=-1.75226897557321), speed=1),
         ShipPlacement("nebulon-b-escort-frigate",
                       Pose(x=72.30507287950883, y=829.4494952234473, heading=-1.4456477811059458), speed=3)),
    ),
    obstacles=(
        ("asteroid_field_1", Pose(x=658.0979652477756, y=364.68424700987134, heading=5.182653841118659)),
        ("debris_field_1", Pose(x=504.0787698252, y=646.0797531822839, heading=3.439672690607755)),
        ("station", Pose(x=229.2285030423061, y=545.7060501884295, heading=2.7791410376973893)),
    ),
    first_player=1,
)


def test_random_scenario_unchanged():
    assert random_scenario(RS, FLEETS, PA, random.Random(0), KINDS) == SEED_0


def test_helpers_rebuild_random_scenario():
    """Calling the helpers in random_scenario's order with the same rng gives the same scenario."""
    rng = random.Random(0)
    taken, obstacles = place_obstacles(KINDS, PA, rng, M)
    fleets = []
    for player, fleet in enumerate(FLEETS):
        mine = []
        for card_id in fleet:
            placement, ship = random_ship_placement(card_id, player, PA, rng, M, taken)
            taken.append(ship)
            mine.append(placement)
        fleets.append(tuple(mine))
    assert (tuple(fleets), obstacles) == (SEED_0.fleets, SEED_0.obstacles)


def test_place_obstacles_returns_shapes_and_poses():
    specs = load_obstacles()
    placed, poses = place_obstacles(KINDS, PA, random.Random(1), M)
    assert tuple(name for name, _ in poses) == KINDS
    assert [repr(o) for o in placed] == [repr(Obstacle.place(specs[name], pose)) for name, pose in poses]


def test_place_obstacles_unknown_kind():
    with pytest.raises(ValueError, match="unknown obstacle"):
        place_obstacles(("moon",), PA, random.Random(0), M)


@pytest.mark.parametrize("player", range(len(FLEETS)))
def test_random_ship_placement_avoids_taken(player):
    rng = random.Random(2)
    taken = []
    for _ in range(3):
        placement, ship = random_ship_placement(FLEETS[1][0], player, PA, rng, M, taken)
        assert isinstance(ship, PlacedShip) and ship.pose == placement.pose
        assert in_deployment_zone(ship, PA, player, M)
        assert not any(components_overlap(ship, other, M.epsilon_mm) for other in taken)
        taken.append(ship)


# ---- squadrons ----

FLOWN = (("tie-fighter-squadron",) * 6, ("x-wing-squadron", "corran-horn"))


@pytest.mark.parametrize("player", range(len(FLEETS)))
def test_random_squadrons_stand_at_distance_1_to_2_of_a_friendly_ship(player):
    rng = random.Random(4)
    taken, _ = place_obstacles(KINDS, PA, rng, M)
    ships = []
    for card_id in FLEETS[player]:
        _, ship = random_ship_placement(card_id, player, PA, rng, M, taken)
        ships.append(ship)
        taken.append(ship)
    placements, bases = random_squadron_placements(FLOWN[player], player, PA, rng, M, ships, taken)
    assert [p.card_id for p in placements] == list(FLOWN[player])
    assert [b.centre for b in bases] == [(p.x, p.y) for p in placements]
    for i, base in enumerate(bases):
        assert in_setup_area(base, PA, M.epsilon_mm)
        assert min(distance_band(base, ship, M) or 9 for ship in ships) <= 2
        assert not any(components_overlap(base, other, M.epsilon_mm) for other in [*taken, *bases[:i]])


def test_random_squadrons_need_a_ship_and_room():
    with pytest.raises(ValueError, match="x-wing-squadron.*player 1"):
        random_squadron_placements(("x-wing-squadron",), 1, PA, random.Random(0), M, [], [])
    _, ship = random_ship_placement(FLEETS[1][0], 0, PA, random.Random(0), M, [])
    with pytest.raises(ValueError, match="x-wing-squadron.*player 0"):
        random_squadron_placements(("x-wing-squadron",) * 200, 0, PA, random.Random(0), M, [ship], [ship])


def test_random_scenario_with_squadrons_moves_nothing_else():
    """The same ships, obstacles and first player as without; then the squadrons, the same for the same seed."""
    with_, again = (random_scenario(RS, FLEETS, PA, random.Random(0), KINDS, FLOWN) for _ in range(2))
    assert with_ == again
    assert replace(with_, squadrons=((), ())) == SEED_0
    assert tuple(tuple(s.card_id for s in fleet) for fleet in with_.squadrons) == FLOWN
