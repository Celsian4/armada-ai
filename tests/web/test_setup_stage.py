"""The setup stage: seeded obstacles, alternating ship placement with its refusals, and the resulting scenario."""

from __future__ import annotations

import json
import math
from dataclasses import replace

import pytest

from armada.data.cards import load_ship_card
from armada.data.config import PlayArea, load_measurements, load_obstacles, load_ship_geometry
from armada.engine.setup import new_game
from armada.geometry.overlap import components_overlap, in_deployment_zone, in_setup_area, inside_play_area
from armada.geometry.primitives import Pose
from armada.geometry.shapes import Obstacle, PlacedShip, ShipShape
from armada.scenarios.scenario import PLAYERS, Scenario, scenario_from_text, scenario_to_toml
from armada.web.config import load_web_config
from armada.web.fleets import catalog
from armada.web.lobby import LobbyError
from armada.web.setup_stage import SetupState, auto_place, place, start_setup, to_scenario

M = load_measurements()
SEED = 11
ZONE_DEPTH = M.distance.band_end_mm[M.distance.deployment_distance - 1]


@pytest.fixture
def cfg():
    return load_web_config()


@pytest.fixture
def pa(cfg) -> PlayArea:
    return PlayArea.from_preset(M, cfg.play_area_presets[0])


def _by_size() -> list[str]:
    """Card ids from the smallest base to the largest."""
    return [c.id for c in sorted(catalog(), key=lambda c: c.base_mm[0] * c.base_mm[1])]


SMALL, LARGE = _by_size()[0], _by_size()[-1]


def _start(cfg, pa, fleets=((SMALL, LARGE), (LARGE, SMALL)), seed=SEED) -> SetupState:
    return start_setup(cfg.default_ruleset, pa, fleets, seed, cfg)


def _obstacles(state: SetupState) -> list[Obstacle]:
    specs = load_obstacles()
    return [Obstacle.place(specs[name], pose) for name, pose in state.obstacles]


def _ships(state: SetupState) -> list[PlacedShip]:
    return [PlacedShip(ShipShape.build(load_ship_geometry(p.card_id), M), p.pose)
            for fleet in state.placed for p in fleet]


def _speed(card_id: str) -> int:
    return min(load_ship_card(card_id).speed_chart)


def _facing_deg(player: int) -> float:
    return 90.0 if player == 0 else -90.0


def _free_spot(state: SetupState, player: int) -> tuple[float, float]:
    """A legal centre for ``player``'s next ship, facing the opponent: found by scanning the zone."""
    card_id = state.fleets[player][len(state.placed[player])]
    shape = ShipShape.build(load_ship_geometry(card_id), M)
    taken = [*_obstacles(state), *_ships(state)]
    near = shape.length_mm / 2 + state.play_area.setup_y0 + M.epsilon_mm
    y = near if player == 0 else state.play_area.depth_mm - near
    x = state.play_area.setup_x0 + shape.width_mm
    while x < state.play_area.setup_x1:
        ship = PlacedShip(shape, Pose(x, y, math.radians(_facing_deg(player))))
        if (in_deployment_zone(ship, state.play_area, player, M)
                and not any(components_overlap(ship, o, M.epsilon_mm) for o in taken)):
            return x, y
        x += shape.width_mm / 2
    raise AssertionError("no free spot in the zone")


def _place_next(state: SetupState) -> SetupState:
    player = state.to_place
    x, y = _free_spot(state, player)
    card_id = state.fleets[player][len(state.placed[player])]
    return place(state, player, x, y, _facing_deg(player), _speed(card_id))


def _place_all(state: SetupState) -> SetupState:
    while state.to_place is not None:
        state = _place_next(state)
    return state


def test_obstacles_legal_and_seeded(cfg, pa):
    state = _start(cfg, pa)
    assert [name for name, _ in state.obstacles] == list(cfg.obstacle_kinds)
    obstacles = _obstacles(state)
    for i, o in enumerate(obstacles):
        assert in_setup_area(o, pa, M.epsilon_mm)
        assert not any(components_overlap(o, other, M.epsilon_mm) for other in obstacles[i + 1:])
    assert _start(cfg, pa) == state  # the same seed gives the same table and first player
    others = [_start(cfg, pa, seed=s) for s in range(SEED + 1, SEED + 20)]
    assert any(o.obstacles != state.obstacles for o in others)
    assert {o.first_player for o in others} | {state.first_player} == set(range(PLAYERS))


def test_obstacles_that_do_not_fit_are_refused(cfg):
    tiny = PlayArea.custom(ZONE_DEPTH, ZONE_DEPTH)  # nowhere on it is far enough from the edges for an obstacle
    with pytest.raises(LobbyError, match="obstacles do not fit"):
        _start(cfg, tiny)


def test_unknown_obstacle_kind_is_a_config_error_not_a_player_message(cfg, pa):
    typo = replace(cfg, obstacle_kinds=(*cfg.obstacle_kinds, "no_such_obstacle"))
    with pytest.raises(ValueError, match="no_such_obstacle") as error:
        _start(typo, pa)
    assert not isinstance(error.value, LobbyError)


def test_unknown_ship_refused(cfg, pa):
    with pytest.raises(LobbyError, match="not a ship"):
        _start(cfg, pa, fleets=((SMALL,), ("no-such-ship",)))


def test_alternation_starts_with_first_player(cfg, pa):
    state = _start(cfg, pa)
    first = state.first_player
    assert state.to_place == first and state.next_card == (first, 0)
    turns = []
    while state.to_place is not None:
        turns.append(state.next_card)
        state = _place_next(state)
    assert turns == [(first, 0), (1 - first, 0), (first, 1), (1 - first, 1)]
    assert state.next_card is None


def test_not_your_turn_refused(cfg, pa):
    state = _start(cfg, pa)
    other = 1 - state.first_player
    x, y = _free_spot(state, other)
    with pytest.raises(LobbyError, match="not your turn"):
        place(state, other, x, y, _facing_deg(other), _speed(state.fleets[other][0]))
    with pytest.raises(LobbyError, match="not your turn"):
        auto_place(state, other, SEED)
    done = _place_all(state)
    with pytest.raises(LobbyError, match="already placed"):
        place(done, other, x, y, _facing_deg(other), _speed(state.fleets[other][0]))


def test_skip_player_with_no_ships_left(cfg, pa):
    state = _start(cfg, pa, fleets=((SMALL, SMALL, SMALL), (SMALL,)))
    first = state.first_player
    turns = []
    while state.to_place is not None:
        turns.append(state.to_place)
        state = _place_next(state)
    assert turns == ([0, 1, 0, 0] if first == 0 else [1, 0, 0, 0])


def test_place_outside_zone_refused(cfg, pa):
    state = _start(cfg, pa)
    player = state.to_place
    speed = _speed(state.fleets[player][0])
    x, y = _free_spot(state, player)
    with pytest.raises(LobbyError, match="outside your deployment zone"):
        place(state, player, x, pa.depth_mm / 2, _facing_deg(player), speed)
    with pytest.raises(LobbyError, match="outside your deployment zone"):  # the opponent's zone
        place(state, player, x, pa.depth_mm - y, _facing_deg(player), speed)
    with pytest.raises(LobbyError, match="off the table"):
        place(state, player, x, 0.0 if player == 0 else pa.depth_mm, _facing_deg(player), speed)
    with pytest.raises(LobbyError, match="off the table"):
        place(state, player, -pa.width_mm, y, _facing_deg(player), speed)
    assert place(state, player, x, y, _facing_deg(player), speed).placed[player][0].pose == Pose(
        x, y, math.radians(_facing_deg(player)))


def test_overlap_refused(cfg, pa):
    state = _start(cfg, pa, fleets=((SMALL, SMALL), (SMALL, SMALL)))
    first = state.first_player
    x, y = _free_spot(state, first)
    state = _place_next(state)
    state = _place_next(state)
    name = load_ship_card(SMALL).name
    with pytest.raises(LobbyError, match=f"overlaps {name}"):
        place(state, first, x, y, _facing_deg(first), _speed(SMALL))


def test_overlapping_an_obstacle_refused(cfg, pa):
    # The setup rules keep obstacles out of the deployment zones, so this table is made by hand.
    state = _start(cfg, pa)
    player = state.to_place
    x, y = _free_spot(state, player)
    kind = cfg.obstacle_kinds[0]
    blocked = replace(state, obstacles=((kind, Pose(x, y, 0.0)),))
    with pytest.raises(LobbyError, match="overlaps the " + kind.replace("_", " ")):
        place(blocked, player, x, y, _facing_deg(player), _speed(state.fleets[player][0]))


def test_bad_speed_refused(cfg, pa):
    state = _start(cfg, pa)
    player = state.to_place
    x, y = _free_spot(state, player)
    chart = load_ship_card(state.fleets[player][0]).speed_chart
    for speed in (max(chart) + 1, -1, 1.5, "2", None, True):
        with pytest.raises(LobbyError, match="speed"):
            place(state, player, x, y, _facing_deg(player), speed)


@pytest.mark.parametrize("bad", [math.nan, math.inf, -math.inf, pytest.param(10**400, id="huge"),
                                 pytest.param(-10**400, id="-huge"), "12", None, True, [1.0]])
def test_bad_numbers_refused(cfg, pa, bad):
    state = _start(cfg, pa)
    player = state.to_place
    x, y = _free_spot(state, player)
    speed = _speed(state.fleets[player][0])
    for args in ((bad, y, _facing_deg(player)), (x, bad, _facing_deg(player)), (x, y, bad)):
        with pytest.raises(LobbyError, match="must be a number"):
            place(state, player, *args, speed)


def test_auto_place_legal(cfg, pa):
    state = _start(cfg, pa)
    while state.to_place is not None:
        player, before = state.to_place, state
        state = auto_place(state, player, SEED)
        assert auto_place(before, player, SEED) == state  # reproducible
        assert sum(len(f) for f in state.placed) == sum(len(f) for f in before.placed) + 1  # one ship at a time
        assert len(state.placed[player]) == len(before.placed[player]) + 1
    ships, obstacles = _ships(state), _obstacles(state)
    owners = [owner for owner, fleet in enumerate(state.placed) for _ in fleet]
    for i, (ship, owner) in enumerate(zip(ships, owners)):
        assert in_deployment_zone(ship, pa, owner, M) and inside_play_area(ship, pa, M.epsilon_mm)
        assert not any(components_overlap(ship, o, M.epsilon_mm) for o in [*obstacles, *ships[i + 1:]])
    for fleet in state.placed:
        for p in fleet:
            assert p.speed in load_ship_card(p.card_id).speed_chart
    assert tuple(tuple(p.card_id for p in fleet) for fleet in state.placed) == state.fleets


def test_auto_place_with_no_room_left(cfg, pa):
    base = M.bases[load_ship_geometry(LARGE).base_size]
    zone_area = (pa.setup_x1 - pa.setup_x0) * ZONE_DEPTH
    too_many = int(zone_area // (base.width_mm * base.length_mm)) + 1  # more bases than the zone has area for
    state = _start(cfg, pa, fleets=((LARGE,) * too_many, (SMALL,)))
    name = load_ship_card(LARGE).name
    with pytest.raises(LobbyError) as refusal:
        while state.to_place is not None:
            state = auto_place(state, state.to_place, SEED)
    assert str(refusal.value) == f"there is no room left in your deployment zone for {name}"
    assert state.to_place == 0 and 0 < len(state.placed[0]) < too_many


def test_to_json(cfg, pa):
    state = _start(cfg, pa)
    first = state.first_player
    state = _place_next(state)
    data = json.loads(json.dumps(state.to_json()))
    assert data["play_area"] == {"width_mm": pa.width_mm, "depth_mm": pa.depth_mm}
    assert data["first_player"] == first and data["to_place"] == 1 - first and data["done"] is False
    for player, zone in enumerate(data["zones"]):
        xs, ys = [p[0] for p in zone], [p[1] for p in zone]
        assert (min(xs), max(xs)) == (pa.setup_x0, pa.setup_x1)
        low, high = (pa.setup_y0, ZONE_DEPTH) if player == 0 else (pa.depth_mm - ZONE_DEPTH, pa.setup_y1)
        assert (min(ys), max(ys)) == (low, high)
    assert [o["name"] for o in data["obstacles"]] == list(cfg.obstacle_kinds)
    for shown, real in zip(data["obstacles"], _obstacles(state)):
        assert shown["kind"] == real.kind
        assert shown["pieces"] == [[list(p) for p in piece] for piece in real.pieces]
        assert shown["circle"] == (None if real.circle is None else [list(real.circle[0]), real.circle[1]])
    (ship,) = data["ships"]
    placement = state.placed[first][0]
    assert (ship["card_id"], ship["owner"], ship["speed"]) == (placement.card_id, first, placement.speed)
    assert ship["name"] == load_ship_card(placement.card_id).name
    assert (ship["x"], ship["y"]) == (placement.pose.x, placement.pose.y)
    assert ship["heading_deg"] == pytest.approx(_facing_deg(first))
    assert ship["base"] == [list(p) for p in _ships(state)[0].base]
    nxt, card_id = data["next"], state.fleets[1 - first][0]
    size = M.bases[load_ship_geometry(card_id).base_size]
    assert (nxt["player"], nxt["index"], nxt["card_id"]) == (1 - first, 0, card_id)
    assert nxt["name"] == load_ship_card(card_id).name
    assert nxt["base_size"] == load_ship_geometry(card_id).base_size
    assert (nxt["base_mm"]) == {"width_mm": size.width_mm, "length_mm": size.length_mm}
    assert nxt["speeds"] == sorted(load_ship_card(card_id).speed_chart)
    assert data["unplaced"][first] == list(state.fleets[first][1:])
    assert data["unplaced"][1 - first] == list(state.fleets[1 - first])
    done = json.loads(json.dumps(_place_all(state).to_json()))
    assert done["done"] is True and done["to_place"] is None and done["next"] is None
    assert done["unplaced"] == [[], []]


def test_storage_round_trip(cfg, pa):
    state = _start(cfg, pa)
    state = auto_place(state, state.to_place, SEED)  # a jittered heading: no whole number of degrees
    state = _place_next(state)
    for s in (state, _place_all(state), _start(cfg, PlayArea.custom(pa.width_mm, pa.depth_mm))):
        assert SetupState.from_storage(json.loads(json.dumps(s.to_storage()))) == s


def test_to_scenario_round_trips_through_text(cfg, pa):
    state = _start(cfg, pa)
    with pytest.raises(ValueError, match="not every ship is placed"):
        to_scenario(state)
    while state.to_place is not None:
        state = auto_place(state, state.to_place, SEED)
    scenario = to_scenario(state)
    assert isinstance(scenario, Scenario)
    assert (scenario.ruleset, scenario.play_area, scenario.first_player) == (
        cfg.default_ruleset, pa, state.first_player)
    assert scenario.obstacles == state.obstacles and scenario.fleets == state.placed
    assert scenario_from_text(scenario_to_toml(scenario), "setup") == scenario


def test_new_game_starts(cfg, pa):
    state = _start(cfg, pa)
    while state.to_place is not None:
        state = auto_place(state, state.to_place, SEED)
    game = new_game(cfg.default_ruleset, to_scenario(state), SEED)
    assert game.current() is not None
    assert (game.state.round, game.state.phase) == (1, "command")
    assert game.state.first_player == state.first_player
