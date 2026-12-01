import random

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from armada.data.cards import load_ship_card
from armada.data.config import PlayArea, load_measurements, load_obstacles, load_ship_geometry
from armada.geometry.overlap import components_overlap, in_deployment_zone, in_setup_area, inside_play_area
from armada.geometry.ranges import distance_band
from armada.geometry.shapes import Obstacle, PlacedShip, ShipShape
from armada.scenarios import random_scenario as rs_mod
from armada.scenarios.random_scenario import random_scenario
from armada.scenarios.scenario import load_scenario
from armada.engine.setup import new_game
from armada.rules.compiler import load_ruleset
from armada.seats.random_seat import RandomSeat
from armada.seats.runner import play

RS = "amg-1.6.0"
M = load_measurements()
PA = PlayArea.from_preset(M, "core")
BASE = load_scenario("core_learn")
FLEETS = tuple(tuple(p.card_id for p in f) for f in BASE.fleets)
KINDS = tuple(o[0] for o in BASE.obstacles)
SETTINGS = settings(max_examples=25, deadline=None, derandomize=True)


def _obstacles(s):
    specs = load_obstacles()
    return [Obstacle.place(specs[n], p) for n, p in s.obstacles]


def _ships(s):
    return [[(p, PlacedShip(ShipShape.build(load_ship_geometry(p.card_id), M), p.pose)) for p in f] for f in s.fleets]


def _check(s):
    eps = M.epsilon_mm
    obs = _obstacles(s)
    assert tuple(n for n, _ in s.obstacles) == KINDS
    edge_k, gap_k = M.distance.obstacle_edge_distance, M.distance.obstacle_spacing_distance
    for o in obs:
        assert in_setup_area(o, PA, eps)
        for edge in _edges(o):
            assert edge > M.distance.band_end_mm[edge_k - 1]
    for i, a in enumerate(obs):
        for b in obs[i + 1:]:
            band = distance_band(a, b, M)
            assert band is None or band > gap_k
    placed = _ships(s)
    everything = list(obs)
    for player, fleet in enumerate(placed):
        for placement, ship in fleet:
            assert in_deployment_zone(ship, PA, player, M) and inside_play_area(ship, PA, eps)
            assert placement.speed in load_ship_card(placement.card_id).speed_chart
            assert not any(components_overlap(ship, o, eps) for o in everything)
            everything.append(ship)
    assert s.first_player in (0, 1)


def _edges(o):
    from armada.geometry.overlap import _bounds
    x0, y0, x1, y1 = _bounds(o)
    return x0, y0, PA.width_mm - x1, PA.depth_mm - y1


@given(st.integers(0, 2**32))
@SETTINGS
def test_every_scenario_is_legal(seed):
    s = random_scenario(RS, FLEETS, PA, random.Random(seed), KINDS)
    _check(s)
    assert tuple(tuple(p.card_id for p in f) for f in s.fleets) == FLEETS
    assert s.ruleset == RS and s.play_area == PA


@given(st.integers(0, 2**32))
@SETTINGS
def test_same_seed_same_scenario(seed):
    a = random_scenario(RS, FLEETS, PA, random.Random(seed), KINDS)
    assert a == random_scenario(RS, FLEETS, PA, random.Random(seed), KINDS)


def test_varies_with_seed():
    seen = {random_scenario(RS, FLEETS, PA, random.Random(s), KINDS) for s in range(5)}
    assert len(seen) > 1


def test_impossible_placement_raises(monkeypatch):
    monkeypatch.setattr(rs_mod, "MAX_PLACEMENT_ATTEMPTS", 3)
    tiny = PlayArea.custom(300.0, 300.0)
    with pytest.raises(ValueError, match="obstacle"):
        random_scenario(RS, FLEETS, tiny, random.Random(0), KINDS)


def test_random_vs_random_completes():
    for seed in (0, 1):
        s = random_scenario(RS, FLEETS, PA, random.Random(seed), KINDS)
        new_game(load_ruleset(RS), s, seed)
        rec = play(RS, s, [RandomSeat(seed), RandomSeat(seed + 100)], seed)
        assert rec.answers and rec.result.winner in (0, 1)
