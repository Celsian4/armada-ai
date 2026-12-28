"""The setup stage: seeded obstacles, alternating ship placement with its refusals, and the resulting scenario."""

from __future__ import annotations

import json
import math
import random
import re
from dataclasses import replace

import pytest

from armada.data.cards import load_ship_card
from armada.data.config import PlayArea, load_measurements, load_obstacles, load_ship_geometry
from armada.data.squadrons import load_squadron_card, squadron_spots
from armada.engine.setup import new_game
from armada.geometry.overlap import components_overlap, in_deployment_zone, in_setup_area, inside_play_area
from armada.geometry.primitives import Pose
from armada.geometry.ranges import component_distance, distance_band
from armada.geometry.shapes import Obstacle, PlacedShip, PlacedSquadron, ShipShape, component_parts
from armada.scenarios.random_scenario import random_ship_placement
from armada.scenarios.scenario import (PLAYERS, Scenario, ShipPlacement, SquadronPlacement, scenario_from_text,
                                       scenario_to_toml)
from armada.view.scene import game_scene, ship_geometry
from armada.web.config import load_web_config
from armada.web.fleets import catalog
from armada.web.lobby import LobbyError
from armada.web import setup_stage
from armada.web.setup_stage import SetupState, auto_place, place, place_squadron, start_setup, to_scenario
from armada.web.ship_scan import _Shadow
from tests.web.sentences import is_sentence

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
    return [c.id for c in sorted((c for c in catalog() if c.kind == "ship"),
                                  key=lambda c: c.base_mm[0] * c.base_mm[1])]


SMALL, LARGE = _by_size()[0], _by_size()[-1]


def _start(cfg, pa, fleets=((SMALL, LARGE), (LARGE, SMALL)), seed=SEED, squadrons=((), ())) -> SetupState:
    return start_setup(cfg.default_ruleset, pa, fleets, seed, cfg, squadrons)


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
    taken = [*_obstacles(state), *_ships(state), *_bases(state)]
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
    with pytest.raises(LobbyError, match="The obstacles do not fit on this table; choose a larger one\\.$"):
        _start(cfg, tiny)


def test_unknown_obstacle_kind_is_a_config_error_not_a_player_message(cfg, pa):
    typo = replace(cfg, obstacle_kinds=(*cfg.obstacle_kinds, "no_such_obstacle"))
    with pytest.raises(ValueError, match="no_such_obstacle") as error:
        _start(typo, pa)
    assert not isinstance(error.value, LobbyError)


def test_unknown_ship_refused(cfg, pa):
    with pytest.raises(LobbyError, match="^'no-such-ship' is not a ship that can be placed\\.$"):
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
    with pytest.raises(LobbyError, match="^It is not your turn to place a ship\\.$"):
        place(state, other, x, y, _facing_deg(other), _speed(state.fleets[other][0]))
    with pytest.raises(LobbyError, match="^It is not your turn to place a ship\\.$"):
        auto_place(state, other, SEED)
    done = _place_all(state)
    with pytest.raises(LobbyError, match="^Every ship is already placed\\.$"):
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
    with pytest.raises(LobbyError, match="^That is outside your deployment zone\\.$"):
        place(state, player, x, pa.depth_mm / 2, _facing_deg(player), speed)
    with pytest.raises(LobbyError, match="^That is outside your deployment zone\\.$"):  # the opponent's zone
        place(state, player, x, pa.depth_mm - y, _facing_deg(player), speed)
    with pytest.raises(LobbyError, match="^That is off the table\\.$"):
        place(state, player, x, 0.0 if player == 0 else pa.depth_mm, _facing_deg(player), speed)
    with pytest.raises(LobbyError, match="^That is off the table\\.$"):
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
    with pytest.raises(LobbyError, match=f"^That overlaps {name}\\.$"):
        place(state, first, x, y, _facing_deg(first), _speed(SMALL))


def test_a_refusal_calls_a_named_ship_by_its_name(cfg, pa):
    """The state knows no names: ``place`` and ``auto_place`` are given them, in fleet order, as ``to_json`` is."""
    state = _start(cfg, pa, fleets=((SMALL, SMALL), (SMALL, SMALL)))
    first = state.first_player
    x, y = _free_spot(state, first)
    state = _place_next(_place_next(state))
    names = [["", ""], ["", ""]]
    names[first] = ["Tantive IV", "{name} <b>"]
    names[1 - first] = ["Not This One", ""]
    with pytest.raises(LobbyError) as refusal:
        place(state, first, x, y, _facing_deg(first), _speed(SMALL), names=names)
    assert str(refusal.value) == "That overlaps Tantive IV."
    with pytest.raises(LobbyError) as refusal:
        place(state, first, x, y, _facing_deg(first), 99, names=names)
    assert str(refusal.value) == "That speed is not on {name} <b>'s speed chart."
    names[first] = ["", "Tantive IV"]  # the ship in the way has no name: it is its card's, as without names
    with pytest.raises(LobbyError) as refusal:
        place(state, first, x, y, _facing_deg(first), _speed(SMALL), names=names)
    assert str(refusal.value) == f"That overlaps {load_ship_card(SMALL).name}."


def test_overlapping_an_obstacle_refused(cfg, pa):
    # The setup rules keep obstacles out of the deployment zones, so this table is made by hand.
    state = _start(cfg, pa)
    player = state.to_place
    x, y = _free_spot(state, player)
    kind = cfg.obstacle_kinds[0]
    blocked = replace(state, obstacles=((kind, Pose(x, y, 0.0)),))
    with pytest.raises(LobbyError, match="^That overlaps the " + kind.replace("_", " ") + "\\.$"):
        place(blocked, player, x, y, _facing_deg(player), _speed(state.fleets[player][0]))


def test_bad_speed_refused(cfg, pa):
    state = _start(cfg, pa)
    player = state.to_place
    x, y = _free_spot(state, player)
    chart = load_ship_card(state.fleets[player][0]).speed_chart
    for speed in (max(chart) + 1, -1, 1.5, "2", None, True):
        with pytest.raises(LobbyError, match="^That speed is not on .+'s speed chart\\.$"):
            place(state, player, x, y, _facing_deg(player), speed)


@pytest.mark.parametrize("bad", [math.nan, math.inf, -math.inf, pytest.param(10**400, id="huge"),
                                 pytest.param(-10**400, id="-huge"), "12", None, True, [1.0]])
def test_bad_numbers_refused(cfg, pa, bad):
    state = _start(cfg, pa)
    player = state.to_place
    x, y = _free_spot(state, player)
    speed = _speed(state.fleets[player][0])
    for args in ((bad, y, _facing_deg(player)), (x, bad, _facing_deg(player)), (x, y, bad)):
        with pytest.raises(LobbyError, match="^The ship's .+ must be a number\\.$"):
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
    assert str(refusal.value) == f"There is no room left in your deployment zone for {name}."
    assert state.to_place == 0 and 0 < len(state.placed[0]) < too_many
    names = [[f"Ship {index}" for index in range(too_many)], [""]]
    with pytest.raises(LobbyError) as refusal:
        auto_place(state, 0, SEED, names=names)
    assert str(refusal.value) == f"There is no room left in your deployment zone for Ship {len(state.placed[0])}."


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


def test_to_json_names_the_ships_it_is_given_names_for(cfg, pa):
    state = _start(cfg, pa)
    first = state.first_player
    names = [["", ""], ["", ""]]
    names[first] = ["Tantive IV", ""]
    names[1 - first] = ["", "Home One"]
    assert state.to_json(names=names)["next"]["given_name"] == "Tantive IV"
    data = json.loads(json.dumps(_place_next(state).to_json(names=names)))
    assert [ship["given_name"] for ship in data["ships"]] == ["Tantive IV"]
    assert data["ships"][0]["name"] == load_ship_card(state.fleets[first][0]).name  # its class, as before
    assert data["next"]["given_name"] is None
    assert data["unplaced_names"][first] == [""] and data["unplaced_names"][1 - first] == ["", "Home One"]
    placed = _place_all(state).to_json(names=names)
    assert {(s["owner"], s["given_name"]) for s in placed["ships"]} == {
        (first, "Tantive IV"), (first, None), (1 - first, None), (1 - first, "Home One")}
    assert placed["unplaced_names"] == [[], []]


def test_to_json_without_names_has_only_unnamed_ships(cfg, pa):
    data = _place_next(_start(cfg, pa)).to_json()
    assert [ship["given_name"] for ship in data["ships"]] == [None] and data["next"]["given_name"] is None
    assert data["unplaced_names"] == [[""] * len(cards) for cards in data["unplaced"]]


def test_storage_round_trip(cfg, pa):
    state = _start(cfg, pa)
    state = auto_place(state, state.to_place, SEED)  # a jittered heading: no whole number of degrees
    state = _place_next(state)
    for s in (state, _place_all(state), _start(cfg, PlayArea.custom(pa.width_mm, pa.depth_mm))):
        assert SetupState.from_storage(json.loads(json.dumps(s.to_storage()))) == s


def test_to_scenario_round_trips_through_text(cfg, pa):
    state = _start(cfg, pa)
    with pytest.raises(ValueError, match="not every ship and squadron is placed"):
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


def test_every_refusal_is_a_whole_sentence(cfg, pa):
    """The page shows a refusal as it is: no capital or full stop is added there."""
    templates = {name: value for name, value in vars(setup_stage).items() if name.isupper() and isinstance(value, str)
                 and value not in (setup_stage.SHIP, setup_stage.SQUADRON)}
    filled = {name: text.format(what="x position", card="a-card", name="A Ship", piece="ship", distance=2, count=2)
              for name, text in templates.items()}
    assert len(filled) >= 10 and all(is_sentence(text) for text in filled.values()), filled
    state = _start(cfg, pa)
    player = state.to_place
    x, y = _free_spot(state, player)
    card = state.fleets[player][0]
    speed = _speed(card)
    refused = [
        lambda: place(state, 1 - player, x, y, 0.0, speed),  # not their turn
        lambda: place(state, player, "x", y, 0.0, speed),  # not a number
        lambda: place(state, player, x, y, 0.0, None),  # not a speed
        lambda: place(state, player, -pa.width_mm, y, 0.0, speed),  # off the table
        lambda: place(state, player, x, pa.depth_mm / 2, 0.0, speed),  # outside the zone
        lambda: _start(cfg, pa, fleets=((SMALL,), ("no-such-ship",))),
        lambda: place(_place_all(state), player, x, y, 0.0, speed),  # nothing left to place
    ]
    for attempt in refused:
        with pytest.raises(LobbyError) as refusal:
            attempt()
        assert is_sentence(str(refusal.value)), str(refusal.value)


GEOMETRY = ("base", "zones", "arcs", "targeting")  # what a ship's token is drawn from, in setup as in the game


def test_placed_ships_carry_the_geometry_the_game_scene_sends(cfg, pa):
    """A setup token is drawn from the same shapes as the game's: the page needs no second way of drawing."""
    state = _start(cfg, pa)
    while state.to_place is not None:
        state = auto_place(state, state.to_place, SEED)
    shown = json.loads(json.dumps(state.to_json()))["ships"]
    scene = json.loads(json.dumps(game_scene(new_game(cfg.default_ruleset, to_scenario(state), SEED), 0)))
    assert len(shown) == len(scene["ships"]) == sum(len(fleet) for fleet in state.fleets)
    for ship, in_game in zip(shown, scene["ships"]):
        assert (ship["card_id"], ship["owner"]) == (in_game["card_id"], in_game["owner"])
        assert {key: ship[key] for key in GEOMETRY} == {key: in_game[key] for key in GEOMETRY}
        assert sorted(zone for zone, _ in ship["zones"]) == ["front", "left", "rear", "right"]
        assert len(ship["base"]) == 4


def _moved(point: list[float], pose: Pose) -> tuple[float, float]:
    """A point of a ship's own frame on the table, for a ship at ``pose``: turned by its heading, then moved."""
    cos, sin = math.cos(pose.heading), math.sin(pose.heading)
    return pose.x + cos * point[0] - sin * point[1], pose.y + sin * point[0] + cos * point[1]


def test_next_ship_comes_with_its_shapes_in_its_own_frame(cfg, pa):
    """``next.local``: origin at the base's centre, +x forward, +y to the ship's left, millimetres. Turned by a
    heading and moved to a spot it is exactly what the server sends for the ship once it is placed there."""
    state = _start(cfg, pa)
    player = state.to_place
    card_id = state.fleets[player][0]
    local = json.loads(json.dumps(state.to_json()))["next"]["local"]
    assert sorted(local) == sorted(GEOMETRY)
    shape = ShipShape.build(load_ship_geometry(card_id), M)
    assert local == json.loads(json.dumps(ship_geometry(PlacedShip(shape, Pose(0.0, 0.0, 0.0)))))
    assert max(x for x, _ in local["base"]) == pytest.approx(shape.length_mm / 2)  # its length lies along +x
    assert max(y for _, y in local["base"]) == pytest.approx(shape.width_mm / 2)
    front = dict(local["zones"])["front"]
    assert sum(x for x, _ in front) > 0  # the front hull zone is toward +x
    assert dict(local["targeting"])["left"][1] > 0  # and the left one toward +y

    pose = Pose(pa.width_mm / 3, pa.depth_mm / 2, math.radians(_facing_deg(player) + 30.0))  # nowhere special
    there = [(ShipPlacement(card_id, pose, _speed(card_id)),) if seat == player else () for seat in range(PLAYERS)]
    (placed,) = json.loads(json.dumps(replace(state, placed=(there[0], there[1])).to_json()))["ships"]
    assert [_moved(p, pose) for p in local["base"]] == [pytest.approx(p) for p in placed["base"]]
    for (zone, outline), (placed_zone, placed_outline) in zip(local["zones"], placed["zones"], strict=True):
        assert zone == placed_zone
        assert [_moved(p, pose) for p in outline] == [pytest.approx(p) for p in placed_outline]
    for (zone, point), (placed_zone, placed_point) in zip(local["targeting"], placed["targeting"], strict=True):
        assert zone == placed_zone and _moved(point, pose) == pytest.approx(placed_point)


# ---- squadrons ----

TIE, INTERCEPTOR, X_WING, Y_WING = ("tie-fighter-squadron", "tie-interceptor-squadron", "x-wing-squadron",
                                    "y-wing-squadron")
RADIUS = M.squadron_base.radius_mm
REACH = M.distance.band_end_mm[squadron_spots().deployment_distance - 1]


def _bases(state: SetupState) -> list[PlacedSquadron]:
    return [PlacedSquadron.at((p.x, p.y), M) for fleet in state.placed_squadrons for p in fleet]


def _squadron_spot(state: SetupState, player: int) -> tuple[float, float]:
    """A legal centre for a squadron of ``player``: found by scanning round their first ship."""
    ship = PlacedShip(ShipShape.build(load_ship_geometry(state.placed[player][0].card_id), M),
                      state.placed[player][0].pose)
    taken = [*_obstacles(state), *_ships(state), *_bases(state)]
    for ring in range(3):
        for degrees in range(0, 360, 5):
            away, turn = ship.bounding_radius + RADIUS + 1 + ring * 2 * RADIUS, math.radians(degrees)
            x, y = ship.pose.x + away * math.cos(turn), ship.pose.y + away * math.sin(turn)
            base = PlacedSquadron.at((x, y), M)
            if (in_setup_area(base, state.play_area, M.epsilon_mm)
                    and distance_band(base, ship, M) in range(1, squadron_spots().deployment_distance + 1)
                    and not any(components_overlap(base, other, M.epsilon_mm) for other in taken)):
                return x, y
    raise AssertionError("no free spot round the ship")


def _put_squadron(state: SetupState) -> SetupState:
    player = state.to_place
    return place_squadron(state, player, state.unplaced_squadrons(player)[0], *_squadron_spot(state, player))


def _with_first(state: SetupState, first: int) -> SetupState:
    return replace(state, first_player=first, turn=first)


def _refused(state: SetupState, act) -> str:
    """The sentence ``act`` is refused with; the state has not changed."""
    before = json.dumps(state.to_storage())
    with pytest.raises(LobbyError) as refusal:
        act()
    assert is_sentence(str(refusal.value)) and json.dumps(state.to_storage()) == before
    return str(refusal.value)


def _sequence(cfg, pa, ships, squadrons, script) -> SetupState:
    """Play a setup in which player 0 is first and has ``ships[0]`` ships and ``squadrons[0]`` squadrons, against the
    other's. ``script`` is one word for each piece put down: whose (A or B), what (S a ship, q a squadron), and after a
    slash what they might have put down instead (``AS/S``, ``Bq/Sq``)."""
    state = _with_first(_start(cfg, pa, fleets=((SMALL,) * ships[0], (SMALL,) * ships[1]),
                               squadrons=((TIE,) * squadrons[0], (X_WING,) * squadrons[1])), 0)
    for step, word in enumerate(script.split()):
        put, allowed = word.split("/")
        assert "AB"[state.to_place] == put[0], (step, word)
        assert state.may_place == tuple({"S": "ship", "q": "squadron"}[letter] for letter in allowed), (step, word)
        assert (state.next_card is None) == ("S" not in allowed)
        player = state.to_place
        if "S" not in allowed:
            assert _refused(state, lambda: place(state, player, 0, 0, 0, 1))
        if "q" not in allowed and state.unplaced_squadrons(player):
            assert _refused(state, lambda: _put_squadron(state) if state.placed[player] else place_squadron(
                state, player, state.unplaced_squadrons(player)[0], 100, 100))
        assert _refused(state, lambda: auto_place(state, 1 - player, SEED))
        state = _place_next(state) if put[1] == "S" else _put_squadron(state)
        assert SetupState.from_storage(json.loads(json.dumps(state.to_storage()))) == state
    assert state.to_place is None and state.may_place == () and state.next_card is None
    return state


@pytest.mark.parametrize("ships,squadrons,script", [
    # A ship, B ship, A two squadrons, B ship, A two squadrons, B ship, B its one squadron.
    ((1, 3), (4, 1), "AS/S BS/S Aq/q Aq/q BS/S Aq/q Aq/q BS/S Bq/q"),
    # No squadrons against five, the fifth alone at the end.
    ((2, 1), (0, 5), "AS/S BS/S AS/S Bq/q Bq/q Bq/q Bq/q Bq/q"),
    # Two ships and three squadrons against two and two: squadrons when a player likes, once a ship is down.
    ((2, 2), (3, 2), "AS/S BS/S Aq/Sq Aq/q BS/Sq AS/S Bq/q Bq/q Aq/q"),
    ((2, 2), (3, 2), "AS/S BS/S AS/Sq Bq/Sq Bq/q Aq/q Aq/q BS/S Aq/q"),
    # One squadron waits for the last ship.
    ((3, 1), (1, 0), "AS/S BS/S AS/S AS/S Aq/q"),
    # Ships only: the turns there were before there were squadrons.
    ((1, 3), (0, 0), "AS/S BS/S BS/S BS/S"),
])
def test_setup_turn_by_turn(cfg, pa, ships, squadrons, script):
    state = _sequence(cfg, pa, ships, squadrons, script)
    assert tuple(map(len, state.placed)) == ships and tuple(map(len, state.placed_squadrons)) == squadrons


def _turn_before(state: SetupState) -> int | None:
    """Whose turn it was before there were squadrons, worked out from the counts of ships alone."""
    first = state.first_player
    left = [len(fleet) - len(done) for fleet, done in zip(state.fleets, state.placed)]
    if left[first] and (len(state.placed[first]) <= len(state.placed[1 - first]) or not left[1 - first]):
        return first
    return 1 - first if left[1 - first] else None


@pytest.mark.parametrize("first", range(PLAYERS))
@pytest.mark.parametrize("ships", [(1, 1), (2, 1), (1, 3), (3, 2)])
def test_ships_alone_take_the_turns_they_took_before(cfg, pa, first, ships):
    state = _with_first(_start(cfg, pa, fleets=((SMALL,) * ships[0], (SMALL,) * ships[1])), first)
    for _ in range(sum(ships)):
        assert state.to_place == _turn_before(state)
        state = _place_next(state)
    assert state.to_place is None and _turn_before(state) is None


# A table as it was stored before there were squadrons, with every ship down. Never made anew from ``to_storage``.
OLD_TABLE = """{"ruleset": "amg-1.6.0",
 "play_area": {"name": "core", "width_mm": 914.4, "depth_mm": 914.4,
               "setup_x0": 0.0, "setup_x1": 914.4, "setup_y0": 0.0, "setup_y1": 914.4},
 "obstacles": [{"name": "station", "pose": [571.25, 326.5, 3.97]},
               {"name": "asteroid_field_1", "pose": [255.0, 493.2, 0.6434748300331559]},
               {"name": "debris_field_1", "pose": [564.6, 642.7, 5.598]}],
 "fleets": [["arquitens-class-command-cruiser", "cr90-corvette-a"], ["victory-ii-class-star-destroyer"]],
 "placed": [[{"card": "arquitens-class-command-cruiser", "pose": [43.0, 35.500001, 1.5707963267948966], "speed": 1},
             {"card": "cr90-corvette-a", "pose": [186.0, 60.5, 1.5], "speed": 2}],
            [{"card": "victory-ii-class-star-destroyer", "pose": [143.0, 828.9, -1.5707963267948966], "speed": 1}]],
 "first_player": 0}"""


@pytest.mark.parametrize("first,down,turn", [
    (0, (0, 0), 0), (0, (1, 0), 1), (0, (1, 1), 0), (0, (2, 1), None),
    (1, (0, 0), 1), (1, (0, 1), 0), (1, (1, 1), 0), (1, (2, 1), None),
])
def test_a_table_stored_before_squadrons_goes_on_from_where_it_was(cfg, first, down, turn):
    old = json.loads(OLD_TABLE)
    old["first_player"] = first
    old["placed"] = [fleet[:count] for fleet, count in zip(old["placed"], down)]
    state = SetupState.from_storage(old)
    assert (state.to_place, state.first_player, state.turn_squadrons) == (turn, first, 0)
    assert state.may_place == (() if turn is None else ("ship",))
    assert state.squadrons == state.placed_squadrons == state.nearest_free == state.left_out == ((), ())
    assert state.obstacles[1] == ("asteroid_field_1", Pose(255.0, 493.2, 0.6434748300331559))
    assert state.fleets == (("arquitens-class-command-cruiser", "cr90-corvette-a"),
                            ("victory-ii-class-star-destroyer",))
    assert tuple(map(len, state.placed)) == down
    while state.to_place is not None:
        state = auto_place(state, state.to_place, SEED)
    assert state.placed[0][:down[0]] == (ShipPlacement("arquitens-class-command-cruiser", Pose(
        43.0, 35.500001, 1.5707963267948966), 1), ShipPlacement("cr90-corvette-a", Pose(186.0, 60.5, 1.5), 2))[:down[0]]
    assert to_scenario(state).squadrons == ((), ())


def test_ships_alone_are_placed_where_they_were(cfg, pa):
    """``auto_place`` draws the same places for ships as before there were squadrons."""
    state = _start(cfg, pa)
    first = state.to_place
    placed = auto_place(state, first, SEED)
    rng = random.Random(f"{SEED}:auto:0")
    assert placed.placed[first][0] == random_ship_placement(state.fleets[first][0], first, pa, rng, M,
                                                            _obstacles(state))[0]


def _one_ship_each(cfg, pa, squadrons=((TIE, TIE, INTERCEPTOR), (X_WING, Y_WING))) -> SetupState:
    """One ship of each player is down and player 0, who has none left, is to place."""
    state = _with_first(_start(cfg, pa, fleets=((SMALL,), (SMALL,)), squadrons=squadrons), 0)
    return _place_next(_place_next(state))


def test_place_squadron(cfg, pa):
    state = _one_ship_each(cfg, pa)
    x, y = _squadron_spot(state, 0)
    after = place_squadron(state, 0, INTERCEPTOR, x, y)  # any of them, not the first of the list
    assert after.placed_squadrons == ((SquadronPlacement(INTERCEPTOR, x, y),), ())
    assert after.unplaced_squadrons(0) == [TIE, TIE] and after.unplaced_squadrons(1) == [X_WING, Y_WING]
    assert (after.to_place, after.turn_squadrons) == (0, 1)
    after = place_squadron(after, 0, TIE, *_squadron_spot(after, 0))
    assert (after.to_place, after.turn_squadrons) == (1, 0)
    assert type(place_squadron(state, 0, TIE, round(x), round(y)).placed_squadrons[0][0].x) is float


def test_squadron_refusals(cfg, pa):
    state = _one_ship_each(cfg, pa)
    x, y = _squadron_spot(state, 0)
    ship = state.placed[0][0].pose
    say = lambda *args: _refused(state, lambda: place_squadron(state, *args))  # noqa: E731
    assert say(1, X_WING, x, y) == "It is not your turn to place a squadron."
    assert say(0, X_WING, x, y) == "'x-wing-squadron' is not one of your squadrons still to be placed."
    assert say(0, "no-such-card", x, y) == "'no-such-card' is not one of your squadrons still to be placed."
    assert say(0, TIE, pa.setup_x0 + RADIUS - 1, y) == "That is outside the setup area."
    assert say(0, TIE, -500.0, y) == "That is outside the setup area."
    assert say(0, TIE, ship.x, pa.depth_mm / 2 + 50) == "That is not within distance 1 to 2 of one of your ships."
    theirs = _squadron_spot(state, 1)  # near a ship, but not one's own
    assert say(0, TIE, *theirs) == "That is not within distance 1 to 2 of one of your ships."
    assert say(0, TIE, ship.x, ship.y) == f"That overlaps {load_ship_card(SMALL).name}."
    state = place_squadron(state, 0, TIE, x, y)
    say = lambda *args: _refused(state, lambda: place_squadron(state, *args))  # noqa: E731
    assert say(0, TIE, x, y) == "That overlaps TIE Fighter Squadron."  # the same message twice
    done = place_squadron(state, 0, TIE, *_squadron_spot(state, 0))
    assert _refused(done, lambda: place_squadron(done, 0, TIE, x, y)) == "It is not your turn to place a squadron."


def test_a_squadron_reaches_to_the_end_of_the_deployment_distance(cfg, pa):
    """``squadron_reach_mm`` is from edge to edge, as the random scenarios measure it."""
    state = _one_ship_each(cfg, pa)
    front = max(y for _, y in _ships(state)[0].base)
    x = state.placed[0][0].pose.x
    clear = replace(state, obstacles=())
    assert place_squadron(clear, 0, TIE, x, front + REACH + RADIUS - 0.5).turn_squadrons == 1
    assert _refused(clear, lambda: place_squadron(clear, 0, TIE, x, front + REACH + RADIUS + 0.5)) == (
        "That is not within distance 1 to 2 of one of your ships.")
    assert place_squadron(clear, 0, TIE, x, front + RADIUS).turn_squadrons == 1  # touching is not overlapping


def test_a_squadron_on_an_obstacle_is_refused(cfg, pa):
    state = _one_ship_each(cfg, pa)
    x, y = _squadron_spot(state, 0)
    kind = cfg.obstacle_kinds[0]
    blocked = replace(state, obstacles=((kind, Pose(x, y, 0.0)),))
    assert _refused(blocked, lambda: place_squadron(blocked, 0, TIE, x, y)) == f"That overlaps the {kind}."


def test_a_ship_may_not_be_put_on_a_squadron(cfg, pa):
    state = _with_first(_start(cfg, pa, fleets=((SMALL, SMALL), (SMALL,)), squadrons=((TIE, TIE), ())), 0)
    x, y = _free_spot(state, 0)
    state = _place_next(_place_next(state))
    ship_x, _ = _free_spot(state, 0)
    state = replace(state, placed_squadrons=((SquadronPlacement(TIE, ship_x, y),), ()))
    assert _refused(state, lambda: place(state, 0, ship_x, y, 90.0, _speed(SMALL))) == (
        "That overlaps TIE Fighter Squadron.")


def test_what_waits_for_what(cfg, pa):
    state = _with_first(_start(cfg, pa, fleets=((SMALL, SMALL), (SMALL,)), squadrons=((TIE, TIE, TIE), ())), 0)
    assert _refused(state, lambda: place_squadron(state, 0, TIE, 400, 100)) == (
        "Place a ship first: a squadron starts near one of your ships.")
    state = _place_next(_place_next(state))
    begun = _put_squadron(state)
    x, y = _free_spot(begun, 0)
    assert _refused(begun, lambda: place(begun, 0, x, y, 90.0, _speed(SMALL))) == (
        "Place your next squadron first: a turn is one ship or 2 squadrons.")
    last = _put_squadron(begun)  # the other player has nothing left, so it is player 0's turn again
    assert (last.to_place, last.may_place) == (0, ("ship",))
    spot = _squadron_spot(last, 0)
    assert _refused(last, lambda: place_squadron(last, 0, TIE, *spot)) == (
        "Your last squadron waits until all your ships are placed.")
    alone = _place_next(last)
    assert _refused(alone, lambda: place(alone, 0, x, y, 90.0, _speed(SMALL))) == "Your ships are all placed."
    none_left = replace(alone, squadrons=((TIE, TIE), (X_WING,)), turn=0)
    assert _refused(none_left, lambda: place_squadron(none_left, 0, TIE, x, y)) == "Your squadrons are all placed."
    done = _put_squadron(alone)
    assert done.to_place is None
    assert _refused(done, lambda: place_squadron(done, 0, TIE, x, y)) == "Every squadron is already placed."


@pytest.mark.parametrize("bad", [math.nan, math.inf, -math.inf, pytest.param(10**400, id="huge"), "12", None, True,
                                 [1.0], {}])
def test_hostile_squadron_places_change_nothing(cfg, pa, bad):
    state = _one_ship_each(cfg, pa)
    x, y = _squadron_spot(state, 0)
    for at in ((bad, y), (x, bad)):
        assert re.fullmatch("The squadron's . position must be a number\\.",
                            _refused(state, lambda: place_squadron(state, 0, TIE, *at)))
    assert _refused(state, lambda: place_squadron(state, 0, bad, x, y)) == (
        "'12' is not one of your squadrons still to be placed." if bad == "12"
        else "A squadron is chosen by the name of its card.")
    for far in (1e308, -1e308, 10**300):
        assert _refused(state, lambda: place_squadron(state, 0, TIE, far, y)) == "That is outside the setup area."


def test_auto_place_with_squadrons(cfg, pa):
    """Ships first, then two squadrons at a time; every place is one the rules allow, and the same every time."""
    state = _with_first(_start(cfg, pa, fleets=((SMALL,), (SMALL, SMALL)),
                               squadrons=((TIE, TIE, INTERCEPTOR), (X_WING, Y_WING))), 0)
    put = []
    while state.to_place is not None:
        player, before = state.to_place, state
        state = auto_place(state, player, SEED)
        assert auto_place(before, player, SEED) == state
        put.append((player, len(state.placed[player]) - len(before.placed[player]),
                    len(state.placed_squadrons[player]) - len(before.placed_squadrons[player])))
    assert put == [(0, 1, 0), (1, 1, 0), (0, 0, 2), (1, 1, 0), (0, 0, 1), (1, 0, 2)]
    assert [tuple(p.card_id for p in fleet) for fleet in state.placed_squadrons] == [*state.squadrons]
    bases, others = _bases(state), [*_obstacles(state), *_ships(state)]
    for i, base in enumerate(bases):
        assert in_setup_area(base, pa, M.epsilon_mm)
        assert not any(components_overlap(base, other, M.epsilon_mm) for other in [*others, *bases[i + 1:]])
    game = new_game(cfg.default_ruleset, to_scenario(state), SEED)
    assert [squadron.card_id for squadron in game.state.squadrons] == [TIE, TIE, INTERCEPTOR, X_WING, Y_WING]


def test_auto_place_finishes_a_begun_pair(cfg, pa):
    state = _with_first(_start(cfg, pa, fleets=((SMALL, SMALL), (SMALL,)), squadrons=((TIE,) * 4, ())), 0)
    begun = _put_squadron(_place_next(_place_next(state)))
    after = auto_place(begun, 0, SEED)
    assert (len(after.placed[0]), len(after.placed_squadrons[0]), after.turn_squadrons) == (1, 2, 0)


def _near(state: SetupState, player: int) -> set[int]:
    """Which of ``player``'s ships have one of their squadrons within the deployment distance."""
    ships = [PlacedShip(ShipShape.build(load_ship_geometry(p.card_id), M), p.pose) for p in state.placed[player]]
    bases = [PlacedSquadron.at((p.x, p.y), M) for p in state.placed_squadrons[player]]
    return {i for i, ship in enumerate(ships) for base in bases
            if (distance_band(base, ship, M) or 9) <= squadron_spots().deployment_distance}


def test_auto_place_prefers_ships_with_a_squadron_value(cfg, pa, monkeypatch):
    plain, carrier = SMALL, LARGE
    cards = {plain: replace(load_ship_card(plain), squadron=0), carrier: load_ship_card(carrier)}
    assert cards[carrier].squadron > 0
    monkeypatch.setattr(setup_stage, "load_ship_card", cards.__getitem__)
    apart = (ShipPlacement(plain, Pose(pa.setup_x0 + 60, 80, math.pi / 2), 1),
             ShipPlacement(carrier, Pose(pa.setup_x1 - 80, 80, math.pi / 2), 1))
    start = _start(cfg, pa, fleets=((plain, carrier), (plain,)), squadrons=((TIE,) * 4, ()))
    state = replace(start, placed=(apart, ()), first_player=0, turn=0)
    for seed in range(5):
        assert 1 in _near(auto_place(state, 0, seed), 0)
    only_plain = replace(state, fleets=((plain,), (plain,)), placed=(apart[:1], ()))
    assert _near(auto_place(only_plain, 0, SEED), 0) == {0}  # with no such ship, any


def test_to_json_with_squadrons(cfg, pa):
    state = _one_ship_each(cfg, pa)
    data = json.loads(json.dumps(state.to_json()))
    assert (data["squadrons"], data["unplaced_squadrons"]) == ([], [[TIE, TIE, INTERCEPTOR], [X_WING, Y_WING]])
    assert (data["to_place"], data["may_place"], data["next"], data["done"]) == (0, ["squadron"], None, False)
    assert data["squadron_reach_mm"] == REACH and data["squadron_radius_mm"] == RADIUS
    x, y = _squadron_spot(state, 0)
    data = json.loads(json.dumps(place_squadron(state, 0, INTERCEPTOR, x, y).to_json()))
    card = load_squadron_card(INTERCEPTOR)
    assert data["squadrons"] == [{"card_id": INTERCEPTOR, "name": card.name, "type": card.type, "owner": 0,
                                  "x": x, "y": y, "nearest_free": False}]
    assert data["unplaced_squadrons"][0] == [TIE, TIE] and data["left_out_squadrons"] == [[], []]


def test_an_unknown_squadron_is_refused_at_the_start(cfg, pa):
    for card in ("no-such-squadron", SMALL):
        with pytest.raises(LobbyError, match=f"^'{card}' is not a squadron that can be placed\\.$"):
            _start(cfg, pa, squadrons=((card,), ()))


def test_the_scenario_holds_the_squadrons(cfg, pa):
    state = _with_first(_start(cfg, pa, squadrons=((TIE, TIE, TIE), (X_WING,))), 0)
    while state.to_place is not None:
        with pytest.raises(ValueError):
            to_scenario(state)
        state = auto_place(state, state.to_place, SEED)
    scenario = to_scenario(state)
    assert scenario.squadrons == state.placed_squadrons
    assert scenario_from_text(scenario_to_toml(scenario), "setup") == scenario


# ---- no room near the ships ----

GRID = 2.0  # mm between the places the tests try; as fine as the server's own scan


def _box(pa: PlayArea, ship: PlacedShip, reach: float):
    """The places of a grid over the setup area at most ``reach`` from ``ship``, from edge to edge, clear of it."""
    around = ship.bounding_radius + reach + RADIUS
    x0, y0 = pa.setup_x0 + RADIUS, pa.setup_y0 + RADIUS
    for i in range(int((pa.setup_x1 - RADIUS - x0) // GRID) + 1):
        x = x0 + i * GRID
        if abs(x - ship.pose.x) > around:
            continue
        for j in range(int((pa.setup_y1 - RADIUS - y0) // GRID) + 1):
            y = y0 + j * GRID
            if abs(y - ship.pose.y) <= around:
                base = PlacedSquadron.at((x, y), M)
                distance = component_distance(base, ship)
                if distance <= reach + M.epsilon_mm and not components_overlap(base, ship, M.epsilon_mm):
                    yield distance, (x, y)


def _pack(pa: PlayArea, ship: PlacedShip) -> list[tuple[float, float]]:
    """Places at random round ``ship`` until none is left near it: the last one takes the last room."""
    rng, spots, packed = random.Random(SEED), [spot for _, spot in _box(pa, ship, REACH)], []
    while spots:
        packed.append(rng.choice(spots))
        spots = [spot for spot in spots if math.dist(spot, packed[-1]) >= 2 * RADIUS]
    return packed


def _crowded(cfg, pa, ships: int = 1, more: int = 5, theirs: int = 3) -> tuple[SetupState, tuple[float, float]]:
    """Player 0, whose first ship is in the corner of their zone, is to place; ``ships`` is how many they have. Round
    that ship there is room for one more squadron, which is the place returned, and ``more`` are to come after it. The
    other player has their ship down and ``theirs`` squadrons to place."""
    shape = ShipShape.build(load_ship_geometry(SMALL), M)
    corner = ShipPlacement(SMALL, Pose(pa.setup_x0 + shape.width_mm / 2, pa.setup_y0 + shape.length_mm / 2,
                                       math.pi / 2), _speed(SMALL))
    ship = PlacedShip(shape, corner.pose)
    *packed, last = _pack(pa, ship)
    state = _start(cfg, pa, fleets=((SMALL,) * ships, (SMALL,)),
                   squadrons=((TIE,) * (len(packed) + 1 + more), (X_WING,) * theirs))
    state = replace(_with_first(state, 1), obstacles=(), placed=((corner,), ()))
    _, y = _free_spot(state, 1)
    away = ShipPlacement(SMALL, Pose(pa.setup_x1 - 200, y, math.radians(_facing_deg(1))), _speed(SMALL))
    down = tuple(SquadronPlacement(TIE, *spot) for spot in packed)
    return replace(state, placed=((corner,), (away,)), placed_squadrons=(down, ()), turn=0), last


def _reloads(state: SetupState) -> SetupState:
    loaded = SetupState.from_storage(json.loads(json.dumps(state.to_storage())))
    assert loaded == state and loaded.may_place == state.may_place and loaded.to_json() == state.to_json()
    return state


def _assert_clear(state: SetupState) -> None:
    """Every squadron is in the setup area and overlaps nothing."""
    bases, others = _bases(state), [*_obstacles(state), *_ships(state)]
    for i, base in enumerate(bases):
        assert in_setup_area(base, state.play_area, M.epsilon_mm)
        assert not any(components_overlap(base, other, M.epsilon_mm) for other in [*others, *bases[i + 1:]])


def test_a_pair_ends_where_there_is_no_room_and_the_next_ship_makes_some(cfg, pa):
    state, last = _crowded(cfg, pa, ships=2)
    assert state.may_place == ("ship", "squadron")
    half = _reloads(place_squadron(state, 0, TIE, *last))
    assert (half.to_place, half.turn_squadrons) == (1, 0)  # the pair is over after one
    theirs = _reloads(_put_squadron(_put_squadron(half)))
    assert (theirs.to_place, theirs.may_place) == (0, ("ship",))
    assert _refused(theirs, lambda: place_squadron(theirs, 0, TIE, *last)) == (
        "There is no room for a squadron near your ships: place your next ship first.")
    x, y = _free_spot(theirs, 0)
    by_hand = place(theirs, 0, x, y, 90.0, _speed(SMALL))
    for after in (by_hand, auto_place(theirs, 0, SEED)):
        assert len(after.placed[0]) == 2 and after.nearest_free == ((), ()) and after.left_out == ((), ())
        after = _reloads(auto_place(_reloads(after), 1, SEED))  # the other player's last squadron
        assert (after.to_place, after.may_place) == (0, ("squadron",))
        while after.to_place is not None:
            after = _reloads(auto_place(after, after.to_place, SEED))
        _assert_clear(after)
        assert after.nearest_free == ((), ()) and new_game(cfg.default_ruleset, to_scenario(after), SEED).current()


def test_with_no_ship_left_the_server_puts_squadrons_as_near_as_they_fit(cfg, pa):
    state, last = _crowded(cfg, pa, more=4)
    down = len(state.placed_squadrons[0])
    after = _reloads(place_squadron(state, 0, TIE, *last))
    assert place_squadron(state, 0, TIE, *last) == after
    # The second of the pair at once; then it is the other player's turn, as after any pair.
    assert (after.to_place, after.turn_squadrons) == (1, 0)
    assert len(after.placed_squadrons[0]) == down + 2 and after.nearest_free == ((down + 1,), ())
    after = _reloads(auto_place(after, 1, SEED))
    assert len(after.placed_squadrons[0]) == down + 4 and after.to_place == 1
    after = _reloads(auto_place(after, 1, SEED))  # their last; the rest of player 0's follows by itself
    assert after.to_place is None and not after.unplaced_squadrons(0)
    assert after.nearest_free == (tuple(range(down + 1, down + 5)), ()) and after.left_out == ((), ())
    _assert_clear(after)

    ship = _ships(after)[0]
    for index in after.nearest_free[0]:
        put = after.placed_squadrons[0][index]
        distance = component_distance(PlacedSquadron.at((put.x, put.y), M), ship)
        assert distance > REACH
        before = [(p.x, p.y) for p in after.placed_squadrons[0][:index]]
        nearer = [spot for d, spot in _box(pa, ship, distance - M.epsilon_mm * 2)
                  if all(math.dist(spot, other) >= 2 * RADIUS for other in before)]
        assert not nearer
    shown = [entry["nearest_free"] for entry in after.to_json()["squadrons"]]
    assert shown == [index > down for index in range(down + 5)] + [False] * 3
    scenario = to_scenario(after)
    assert scenario_from_text(scenario_to_toml(scenario), "setup") == scenario
    game = new_game(cfg.default_ruleset, scenario, SEED)
    assert len(game.state.squadrons) == down + 5 + 3 and game.current() is not None


@pytest.mark.parametrize("ships", [1, 2])
def test_auto_place_finds_the_last_room_where_random_tries_do_not(cfg, pa, monkeypatch, ships):
    def no_luck(*args):
        raise ValueError("no legal place in so many attempts")

    monkeypatch.setattr(setup_stage, "random_squadron_placements", no_luck)
    state, _ = _crowded(cfg, pa, ships=ships, more=0)
    state = replace(state, placed=(state.placed[0] * ships, state.placed[1]))  # no ship is left to place
    after = auto_place(state, 0, SEED)
    assert len(after.placed_squadrons[0]) == len(state.placed_squadrons[0]) + 1
    put = after.placed_squadrons[0][-1]
    assert after.nearest_free == ((), ()) and place_squadron(state, 0, TIE, put.x, put.y) == after


def test_squadrons_without_any_free_place_are_left_out(cfg, pa):
    """A setup area that the first ship nearly fills: the rest of the turns are over at once."""
    shape = ShipShape.build(load_ship_geometry(SMALL), M)
    x0, y0 = pa.setup_x0, pa.setup_y0
    tiny = replace(pa, setup_x1=x0 + shape.width_mm + RADIUS, setup_y1=y0 + shape.length_mm + RADIUS)
    theirs = ShipPlacement(SMALL, Pose(pa.width_mm / 2, pa.depth_mm - 100, -math.pi / 2), _speed(SMALL))
    state = replace(_start(cfg, pa, fleets=((SMALL,), (SMALL,)), squadrons=((TIE, INTERCEPTOR, TIE), (X_WING,))),
                    play_area=tiny, obstacles=(), placed=((), (theirs,)), first_player=0, turn=0)
    at = x0 + shape.width_mm / 2, y0 + shape.length_mm / 2
    after = _reloads(place(state, 0, *at, 90.0, _speed(SMALL)))
    assert after.to_place is None and after.placed_squadrons == ((), ())
    assert after.left_out == ((TIE, INTERCEPTOR, TIE), (X_WING,))
    data = after.to_json()
    assert (data["done"], data["squadrons"], data["unplaced_squadrons"]) == (True, [], [[], []])
    assert data["left_out_squadrons"] == [[TIE, INTERCEPTOR, TIE], [X_WING]]
    scenario = to_scenario(after)
    assert scenario.squadrons == ((), ()) and new_game(cfg.default_ruleset, scenario, SEED).current()


# ---- no room for a ship ----

BIG = "mc75-armored-cruiser"  # on a large base


def _full_zone(cfg, pa, player: int = 0, hole: bool = False) -> SetupState:
    """``player`` places their second ship, a large one, in a zone that their squadrons fill in rows, too close for it
    to stand between them at any heading. With ``hole`` one squadron less: there is just room where it would be."""
    shape = ShipShape.build(load_ship_geometry(BIG), M)
    apart = 2 * RADIUS + shape.width_mm * 0.7
    cards, first = ((SMALL, BIG), (SMALL,)), ShipShape.build(load_ship_geometry(SMALL), M)
    spots = [(x, y) for x in _steps(pa.setup_x0 + first.length_mm + RADIUS, pa.setup_x1 - RADIUS, apart)
             for y in _steps(RADIUS, ZONE_DEPTH, apart)]
    if hole:
        spots.remove(min(spots, key=lambda spot: math.dist(spot, (pa.width_mm / 2, ZONE_DEPTH / 2))))
    corners = [Pose(pa.setup_x0 + first.width_mm / 2, first.length_mm / 2, math.pi / 2),
               Pose(pa.setup_x1 - first.width_mm / 2, pa.depth_mm - first.length_mm / 2, -math.pi / 2)]
    down = [tuple(SquadronPlacement(TIE, *spot) for spot in spots), ()]
    if player == 1:  # the same, seen from the other side of the table
        cards = cards[::-1]
        down = [(), tuple(SquadronPlacement(TIE, x, pa.depth_mm - y) for x, y in spots)]
        corners = [Pose(p.x, pa.depth_mm - p.y, -p.heading) for p in corners[::-1]]
    state = _start(cfg, pa, fleets=cards, squadrons=[(TIE,) * len(side) for side in down])
    ships = tuple((ShipPlacement(SMALL, pose, _speed(SMALL)),) for pose in corners)
    return replace(_with_first(state, player), obstacles=(), placed=ships, placed_squadrons=tuple(down))


def _steps(low: float, high: float, step: float) -> list[float]:
    return [low + i * step for i in range(int((high - low) // step) + 1)]


def _no_luck(*args):
    raise ValueError("no legal place in so many attempts")


@pytest.mark.parametrize("player", range(PLAYERS))
def test_auto_place_says_there_is_no_room_only_when_there_is_none(cfg, pa, player):
    state = _full_zone(cfg, pa, player)
    assert (state.to_place, state.may_place) == (player, ("ship",))
    shape, taken = ShipShape.build(load_ship_geometry(BIG), M), [*_ships(state), *_bases(state)]
    low = 0.0 if player == 0 else pa.depth_mm - ZONE_DEPTH
    for degrees in range(0, 180, 15):  # a turn of half a circle gives the same base
        for x in _steps(pa.setup_x0, pa.setup_x1, 8):
            for y in _steps(low, low + ZONE_DEPTH, 8):
                ship = PlacedShip(shape, Pose(x, y, math.radians(degrees)))
                assert (not in_deployment_zone(ship, pa, player, M)
                        or any(components_overlap(ship, other, M.epsilon_mm) for other in taken))
    with pytest.raises(setup_stage.NoRoomForShip) as refusal:
        auto_place(state, player, SEED)
    assert str(refusal.value) == "There is no room left in your deployment zone for MC75 Armored Cruiser."
    assert (refusal.value.player, refusal.value.ship) == (player, "MC75 Armored Cruiser")


@pytest.mark.parametrize("player", range(PLAYERS))
def test_auto_place_finds_the_last_room_for_a_ship_where_random_tries_do_not(cfg, pa, monkeypatch, player):
    monkeypatch.setattr(setup_stage, "random_ship_placement", _no_luck)
    state = _full_zone(cfg, pa, player, hole=True)
    after = auto_place(state, player, SEED)
    assert auto_place(state, player, SEED) == after
    put = after.placed[player][-1]
    assert put.card_id == BIG and put.speed in load_ship_card(BIG).speed_chart
    # A legal place by the rules for placing by hand.
    assert place(state, player, put.pose.x, put.pose.y, math.degrees(put.pose.heading), put.speed).placed[
        player][-1].pose[:2] == put.pose[:2]


def test_the_scan_knows_where_a_ship_overlaps(cfg, pa):
    """What it keeps a ship out of is what ``components_overlap`` says, for squadrons, ships and obstacles alike."""
    state, rng = _full_zone(cfg, pa), random.Random(SEED)
    placed = [Obstacle.place(spec, Pose(300, 300, 0.7)) for spec in load_obstacles().values()]
    shape, seen = ShipShape.build(load_ship_geometry(BIG), M), set()
    for part_of in (*placed, _ships(state)[0], _bases(state)[0]):
        for _ in range(12):
            heading = rng.uniform(0, math.pi)
            base = PlacedShip(shape, Pose(0.0, 0.0, heading)).base
            shadows = [_Shadow(part, base) for part in component_parts(part_of)]
            about = component_parts(part_of)[0][1]
            at = about if component_parts(part_of)[0][0] == "circle" else about[0]
            for _ in range(40):
                x, y = at[0] + rng.uniform(-150, 150), at[1] + rng.uniform(-150, 150)
                stretches = [shadow.on_row(y) for shadow in shadows]
                inside = any(stretch is not None and stretch[0] < x < stretch[1] for stretch in stretches)
                assert inside == components_overlap(PlacedShip(shape, Pose(x, y, heading)), part_of, M.epsilon_mm)
                seen.add(inside)
    assert seen == {True, False}


def test_the_scan_goes_round_obstacles_and_ships_and_faces_the_opponent(cfg, pa, monkeypatch):
    monkeypatch.setattr(setup_stage, "random_ship_placement", _no_luck)
    state = _start(cfg, pa, fleets=((LARGE, SMALL, LARGE), (LARGE, SMALL)))
    while state.to_place is not None:
        state = auto_place(state, state.to_place, SEED)
    ships, obstacles = _ships(state), _obstacles(state)
    for i, ship in enumerate(ships):
        player = 0 if i < 3 else 1
        assert in_deployment_zone(ship, pa, player, M)
        assert not any(components_overlap(ship, other, M.epsilon_mm) for other in [*obstacles, *ships[i + 1:]])
    assert state.placed[0][0].pose.heading == math.pi / 2 and state.placed[1][0].pose.heading == -math.pi / 2
