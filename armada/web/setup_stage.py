"""The setup stage: the server places the obstacles at random, then the players take turns placing their fleets.

Pure model, no networking. ``start_setup`` makes the table; ``place`` puts down a ship and ``place_squadron`` a
squadron of the player whose turn it is, ``auto_place`` what is left of their turn at places of its own; and
``to_scenario`` turns the finished table into the engine's ``Scenario``.

A turn is one ship or two squadrons (``squadrons_per_setup_turn`` of the fleet rules). Players alternate from the first
player; one with nothing left is skipped. A player's ships go down in fleet order, their squadrons in any order. A
squadron starts near a friendly ship on the table, so none comes before its player's first ship, and one left over (a
turn needs two) waits until all their ships are down.

Setup never stops for lack of room. Whether a squadron has a legal place is decided by a scan of the setup area
(``_legal_places``), every time a turn goes on (``_settled``). When the player to place has none for their next
squadron:

- with a ship still to place, their turn offers only the ship, and a begun pair ends with its first squadron;
- with no ship left, the server puts the squadron itself at the free place nearest to one of their ships
  (``nearest_free``), or, when nothing in the setup area is free, leaves it out of the game (``left_out``). It counts
  as placed in their turn. The same table always gives the same places.

A ship has to stand in its deployment zone, so for one without room there is nothing like that. ``auto_place`` says so
(``NoRoomForShip``) only after a search of the zone, and the hub then takes the lobby back to fleet building. By hand a
player is only refused: ``may_place`` does not say whether the ship has room.

The state knows nothing of the names players give their ships: ``to_json``, ``place``, ``place_squadron`` and
``auto_place`` are given them (``Names``). Every refusal is a ``LobbyError`` whose text is a whole
sentence a player can read: the page shows it as it is.
"""

from __future__ import annotations

import math
import random
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass, replace
from functools import cached_property
from typing import Any

from armada.data.cards import load_ship_card
from armada.data.config import Measurements, PlayArea, load_measurements, load_obstacles, load_ship_geometry
from armada.data.squadrons import load_squadron_card, squadron_spots
from armada.geometry.overlap import components_overlap, in_deployment_zone, in_setup_area, inside_play_area
from armada.geometry.primitives import Polygon, Pose
from armada.geometry.ranges import component_distance, distance_band
from armada.geometry.shapes import Component, Obstacle, PlacedShip, PlacedSquadron, ShipShape
from armada.scenarios.random_scenario import place_obstacles, random_ship_placement, random_squadron_placements
from armada.scenarios.scenario import PLAYERS, Scenario, ShipPlacement, SquadronPlacement
# The page's one encoding of shapes, shared with the game scene.
from armada.view.scene import obstacle_shape, poly, ship_geometry
from armada.web.config import WebConfig
from armada.web.fleets import catalog, fleet_rules
from armada.web.lobby import LobbyError
from armada.web.ship_scan import free_pose

# The refusals, each a whole sentence; the braces are filled in where it is raised.
EVERY_ONE_PLACED = "Every {piece} is already placed."
NOT_YOUR_TURN = "It is not your turn to place a {piece}."
NOT_A_NUMBER = "The {piece}'s {what} must be a number."
NOT_PLAYABLE = "{card!r} is not a {piece} that can be placed."
OBSTACLES_DO_NOT_FIT = "The obstacles do not fit on this table; choose a larger one."
SPEED_NOT_ON_CHART = "That speed is not on {name}'s speed chart."
OFF_THE_TABLE = "That is off the table."
OUTSIDE_ZONE = "That is outside your deployment zone."
OVERLAPS = "That overlaps {what}."
NO_ROOM_LEFT = "There is no room left in your deployment zone for {name}."
YOUR_SHIPS_PLACED = "Your ships are all placed."
YOUR_SQUADRONS_PLACED = "Your squadrons are all placed."
FINISH_THE_TURN = "Place your next squadron first: a turn is one ship or {count} squadrons."
SHIP_FIRST = "Place a ship first: a squadron starts near one of your ships."
LAST_SQUADRON_WAITS = "Your last squadron waits until all your ships are placed."
NOT_A_SQUADRON = "A squadron is chosen by the name of its card."
NOT_WAITING = "{card!r} is not one of your squadrons still to be placed."
OUTSIDE_SETUP_AREA = "That is outside the setup area."
TOO_FAR = "That is not within distance 1 to {distance} of one of your ships."
NO_ROOM_NEAR_SHIPS = "There is no room for a squadron near your ships: place your next ship first."

SHIP, SQUADRON = "ship", "squadron"  # what a turn may put down: ``SetupState.may_place`` and the refusals' ``piece``
OWN_FRAME = Pose(0.0, 0.0, 0.0)  # the pose at which a ship's shapes on the table are its shapes in its own frame


class NoRoomForShip(LobbyError):
    """``player``'s next ship, called ``ship``, has no legal place left, so the setup cannot be finished."""

    def __init__(self, player: int, ship: str) -> None:
        super().__init__(NO_ROOM_LEFT.format(name=ship))
        self.player = player
        self.ship = ship


Fleets = tuple[tuple[str, ...], tuple[str, ...]]  # each player's card ids; ships in the order they are placed
Names = Sequence[Sequence[str]]  # each player's ship names, one for each card of their fleet; "" for an unnamed ship
Placed = tuple[tuple[ShipPlacement, ...], tuple[ShipPlacement, ...]]  # each player's ships on the table so far
PlacedSquadrons = tuple[tuple[SquadronPlacement, ...], tuple[SquadronPlacement, ...]]  # and squadrons, as they came
NearestFree = tuple[tuple[int, ...], tuple[int, ...]]  # each player's, as indexes into their ``PlacedSquadrons``
Place = tuple[float, float, float]  # for a squadron: how far its base is from a ship's, and the x and y of its centre


@dataclass(frozen=True)
class SetupState:
    """The table during setup. A player's ``placed`` ships are the first cards of their fleet, in order; their
    ``placed_squadrons`` are any of their ``squadrons``, in the order they were placed. A state is settled: the player
    to place can place something, squadrons without room being dealt with (see the module's docstring)."""

    ruleset: str
    play_area: PlayArea
    obstacles: tuple[tuple[str, Pose], ...]  # (name in obstacles.toml, pose)
    fleets: Fleets
    placed: Placed
    first_player: int
    squadrons: Fleets
    placed_squadrons: PlacedSquadrons
    turn: int | None  # the player who places now; None when everything is placed
    turn_squadrons: int  # squadrons already placed in this turn: the turn goes on until it has its number of them
    nearest_free: NearestFree = ((), ())  # those the server put as near as they fit, for want of a legal place
    left_out: Fleets = ((), ())  # squadrons that are not in the game, as the setup area had no free place for them

    @property
    def to_place(self) -> int | None:
        """The player whose turn it is to place something; ``None`` when everything is placed."""
        return self.turn

    @property
    def may_place(self) -> tuple[str, ...]:
        """What the player to place may put down now: ``SHIP``, ``SQUADRON``, or either; none when all is placed."""
        if self.turn is None:
            return ()
        ships = self._ships_left(self.turn) and not self.turn_squadrons
        return (*((SHIP,) if ships else ()), *((SQUADRON,) if self._squadron_waits_for(self.turn) is None else ()))

    @property
    def next_card(self) -> tuple[int, int] | None:
        """(player, index in that player's fleet) of the ship that can be placed now; ``None`` when none can."""
        return (self.turn, len(self.placed[self.turn])) if self.turn is not None and SHIP in self.may_place else None

    def unplaced_squadrons(self, player: int) -> list[str]:
        """The cards of ``player``'s squadrons that are still to be placed, in fleet order."""
        left = list(self.squadrons[player])
        for card_id in (*(placed.card_id for placed in self.placed_squadrons[player]), *self.left_out[player]):
            left.remove(card_id)
        return left

    @cached_property
    def _has_room(self) -> bool:
        """Whether a squadron of the player to place has a legal place; worked out once for a state."""
        assert self.turn is not None
        m = load_measurements()
        ships = [_placed_ship(p, m) for p in self.placed[self.turn]]
        return next(_legal_places(self, m, ships), None) is not None

    def _ships_left(self, player: int) -> int:
        return len(self.fleets[player]) - len(self.placed[player])

    def _squadrons_left(self, player: int) -> int:
        return len(self.squadrons[player]) - len(self.placed_squadrons[player]) - len(self.left_out[player])

    def _squadron_waits_for(self, player: int) -> str | None:
        """Why ``player``, whose turn it is, cannot place a squadron now, as a sentence; None when they can."""
        left = self._squadrons_left(player)
        if not left:
            return YOUR_SQUADRONS_PLACED
        if not self.placed[player]:
            return SHIP_FIRST
        if self._ships_left(player) and self.turn_squadrons + left < _squadrons_in_a_turn(self):
            return LAST_SQUADRON_WAITS
        if not self._has_room:
            return NO_ROOM_NEAR_SHIPS
        return None

    def to_json(self, names: Names | None = None) -> dict[str, Any]:
        """The table for the page. Nothing here is hidden: both players watch the same setup.

        ``may_place`` says what the player to place may put down; ``next`` is their next ship, or None when they may
        not place a ship now. ``squadrons`` are those on the table, by the centres of their bases, of
        ``squadron_radius_mm``; a squadron may start where its base is within ``squadron_reach_mm`` of one of its
        player's ships' bases, from edge to edge. One with ``nearest_free`` was put down by the server, where it fits
        nearest to its player's ships, since there was no such place left; ``left_out_squadrons`` are each player's
        cards that had no free place at all and are not in the game.

        ``names`` is None when no ship has one. A ship's ``given_name`` is its name or None, its ``name`` always
        its card's; ``unplaced_names`` goes with ``unplaced``, as ``names`` spells them.

        Each placed ship carries ``base``, ``zones``, ``arcs`` and ``targeting`` exactly as the game scene sends
        them (``ship_geometry``), in table coordinates. ``next.local`` is the same four for the ship to place
        next, in the ship's own frame: millimetres, origin at the centre of its base, +x toward its front, +y
        to its left. A point of it is on the table, for a ship at ``(x, y)`` heading ``h`` (anticlockwise from
        +x), at ``(x + px cos h - py sin h, y + px sin h + py cos h)``: turn by the heading, then move."""
        m = load_measurements()
        pa = self.play_area
        nxt = self.next_card
        if names is None:
            names = [[""] * len(fleet) for fleet in self.fleets]
        return {
            "play_area": {"width_mm": pa.width_mm, "depth_mm": pa.depth_mm},
            "zones": [poly(_zone(pa, player, m)) for player in range(PLAYERS)],
            "obstacles": [obstacle_shape(o) for o in _placed_obstacles(self)],
            "ships": [{"card_id": p.card_id, "art": load_ship_geometry(p.card_id).art,
                       "name": load_ship_card(p.card_id).name, "given_name": names[owner][index] or None,
                       "owner": owner,
                       "x": p.pose.x, "y": p.pose.y, "heading_deg": math.degrees(p.pose.heading), "speed": p.speed,
                       **ship_geometry(_placed_ship(p, m))}
                      for owner, fleet in enumerate(self.placed) for index, p in enumerate(fleet)],
            "first_player": self.first_player,
            "to_place": self.to_place,
            "next": None if nxt is None else {**_next_json(self.fleets[nxt[0]][nxt[1]], nxt, m),
                                              "given_name": names[nxt[0]][nxt[1]] or None},
            "squadrons": [{"card_id": p.card_id, "name": load_squadron_card(p.card_id).name,
                           "type": load_squadron_card(p.card_id).type, "owner": owner, "x": p.x, "y": p.y,
                           "nearest_free": index in self.nearest_free[owner]}
                          for owner, fleet in enumerate(self.placed_squadrons) for index, p in enumerate(fleet)],
            "may_place": list(self.may_place),
            "squadron_reach_mm": _deployment_reach(m),
            "squadron_radius_mm": m.squadron_base.radius_mm,
            "unplaced": [list(fleet[len(done):]) for fleet, done in zip(self.fleets, self.placed)],
            "unplaced_names": [list(called[len(done):]) for called, done in zip(names, self.placed)],
            "unplaced_squadrons": [self.unplaced_squadrons(player) for player in range(PLAYERS)],
            "left_out_squadrons": [list(cards) for cards in self.left_out],
            "done": self.turn is None,
        }

    def to_storage(self) -> dict[str, Any]:
        """Everything as JSON data for the server's data dir; headings in radians, so poses read back exactly."""
        pa = self.play_area
        return {
            "ruleset": self.ruleset,
            "play_area": {"name": pa.name, "width_mm": pa.width_mm, "depth_mm": pa.depth_mm, "setup_x0": pa.setup_x0,
                          "setup_x1": pa.setup_x1, "setup_y0": pa.setup_y0, "setup_y1": pa.setup_y1},
            "obstacles": [{"name": name, "pose": list(pose)} for name, pose in self.obstacles],
            "fleets": [list(fleet) for fleet in self.fleets],
            "placed": [[{"card": p.card_id, "pose": list(p.pose), "speed": p.speed} for p in fleet]
                       for fleet in self.placed],
            "first_player": self.first_player,
            "squadrons": [list(cards) for cards in self.squadrons],
            "placed_squadrons": [[{"card": p.card_id, "x": p.x, "y": p.y} for p in fleet]
                                 for fleet in self.placed_squadrons],
            "turn": self.turn,
            "turn_squadrons": self.turn_squadrons,
            "nearest_free": [list(indexes) for indexes in self.nearest_free],
            "left_out": [list(cards) for cards in self.left_out],
        }

    @classmethod
    def from_storage(cls, data: dict[str, Any]) -> SetupState:
        """The table ``to_storage`` wrote. One stored before there were squadrons has none, and its turn follows from
        its ships: the players alternated from the first player, one with none left being skipped."""
        fleets = [tuple(fleet) for fleet in data["fleets"]]
        placed = [tuple(ShipPlacement(p["card"], Pose(*p["pose"]), p["speed"]) for p in fleet)
                  for fleet in data["placed"]]
        first = data["first_player"]
        turn = data["turn"] if "turn" in data else _turn_by_ships(fleets, placed, first)
        squadrons = [tuple(cards) for cards in data.get("squadrons", ((), ()))]
        flown = [tuple(SquadronPlacement(p["card"], p["x"], p["y"]) for p in fleet)
                 for fleet in data.get("placed_squadrons", ((), ()))]
        nearest = [tuple(indexes) for indexes in data.get("nearest_free", ((), ()))]
        left_out = [tuple(cards) for cards in data.get("left_out", ((), ()))]
        # Settled again, in case it was stored by a server whose scan was another.
        return _settled(cls(
            ruleset=data["ruleset"], play_area=PlayArea(**data["play_area"]),
            obstacles=tuple((o["name"], Pose(*o["pose"])) for o in data["obstacles"]),
            fleets=(fleets[0], fleets[1]), placed=(placed[0], placed[1]), first_player=first,
            squadrons=(squadrons[0], squadrons[1]), placed_squadrons=(flown[0], flown[1]), turn=turn,
            turn_squadrons=data.get("turn_squadrons", 0), nearest_free=(nearest[0], nearest[1]),
            left_out=(left_out[0], left_out[1])))


def _squadrons_in_a_turn(state: SetupState) -> int:
    """How many squadrons are placed in one turn, in place of one ship."""
    return fleet_rules(state.ruleset).squadrons_per_setup_turn


def _turn_by_ships(fleets: Sequence[Sequence[str]], placed: Sequence[Sequence[ShipPlacement]],
                   first: int) -> int | None:
    """Whose turn it is on a table where every turn was one ship; ``None`` when every ship is placed."""
    other = (first + 1) % PLAYERS
    left = [len(fleet) - len(done) for fleet, done in zip(fleets, placed)]
    if left[first] and (len(placed[first]) <= len(placed[other]) or not left[other]):
        return first
    return other if left[other] else None


def _zone(pa: PlayArea, player: int, m: Measurements) -> Polygon:
    """``player``'s deployment zone: the part of the setup area ``in_deployment_zone`` accepts a base in."""
    depth = m.distance.band_end_mm[m.distance.deployment_distance - 1]
    y0, y1 = (pa.setup_y0, depth) if player == 0 else (pa.depth_mm - depth, pa.setup_y1)
    return ((pa.setup_x0, y0), (pa.setup_x1, y0), (pa.setup_x1, y1), (pa.setup_x0, y1))


def _next_json(card_id: str, nxt: tuple[int, int], m: Measurements) -> dict[str, Any]:
    """What the page needs to draw the next ship's ghost at any pose and offer its speeds; ``local`` is its
    shapes in its own frame (see ``SetupState.to_json``): the ship as it stands at the origin, heading along +x."""
    card, geometry = load_ship_card(card_id), load_ship_geometry(card_id)
    size = geometry.base_size
    base = m.bases[size]
    own_frame = PlacedShip(ShipShape.build(geometry, m), OWN_FRAME)
    return {"player": nxt[0], "index": nxt[1], "card_id": card_id, "art": geometry.art, "name": card.name,
            "base_size": size,
            "base_mm": {"width_mm": base.width_mm, "length_mm": base.length_mm}, "speeds": sorted(card.speed_chart),
            "local": ship_geometry(own_frame)}


def _placed_obstacles(state: SetupState) -> list[Obstacle]:
    specs = load_obstacles()
    return [Obstacle.place(specs[name], pose) for name, pose in state.obstacles]


def _placed_ship(p: ShipPlacement, m: Measurements) -> PlacedShip:
    return PlacedShip(ShipShape.build(load_ship_geometry(p.card_id), m), p.pose)


def _obstacle_label(o: Obstacle) -> str:
    return "the " + o.name.replace("_", " ")


def _ship_label(state: SetupState, player: int, index: int, names: Names | None) -> str:
    """What a refusal calls a ship of ``player``'s fleet: the name its player gave it, or else its card's."""
    given = names[player][index] if names is not None else ""
    return given or load_ship_card(state.fleets[player][index]).name


def _taken(state: SetupState, m: Measurements, names: Names | None) -> list[tuple[str, Component]]:
    """Everything on the table a new ship or squadron may not overlap, each with the name a refusal gives it."""
    obstacles = [(_obstacle_label(o), o) for o in _placed_obstacles(state)]
    ships = [(_ship_label(state, player, index, names), _placed_ship(p, m))
             for player, fleet in enumerate(state.placed) for index, p in enumerate(fleet)]
    squadrons = [(load_squadron_card(p.card_id).name, PlacedSquadron.at((p.x, p.y), m))
                 for fleet in state.placed_squadrons for p in fleet]
    return [*obstacles, *ships, *squadrons]


def _turn_over(state: SetupState) -> SetupState:
    """``state``, in which the player to place has just finished their turn, with the turn passed on: to the other
    player, back to the same one when the other has nothing left, or to nobody."""
    assert state.turn is not None
    other = (state.turn + 1) % PLAYERS
    left = [player for player in (other, state.turn)
            if state._ships_left(player) or state._squadrons_left(player)]
    return replace(state, turn=left[0] if left else None, turn_squadrons=0)


def _with_ship(state: SetupState, player: int, placement: ShipPlacement) -> SetupState:
    placed = [*state.placed]
    placed[player] = (*placed[player], placement)
    return _settled(_turn_over(replace(state, placed=(placed[0], placed[1]))))


def _with_squadron(state: SetupState, player: int, placement: SquadronPlacement) -> SetupState:
    return _settled(_after_squadron(_put_down(state, player, placement), player))


def _put_down(state: SetupState, player: int, placement: SquadronPlacement) -> SetupState:
    flown = [*state.placed_squadrons]
    flown[player] = (*flown[player], placement)
    return replace(state, placed_squadrons=(flown[0], flown[1]))


def _after_squadron(state: SetupState, player: int) -> SetupState:
    """The turn goes on after the first squadron, unless it was the player's last."""
    state = replace(state, turn_squadrons=state.turn_squadrons + 1)
    more = state.turn_squadrons < _squadrons_in_a_turn(state) and state._squadrons_left(player)
    return state if more else _turn_over(state)


def _settled(state: SetupState) -> SetupState:
    """``state`` with everything done that follows when the player to place has no legal place for their next squadron
    (see the module's docstring), so that whoever is to place then can. It ends: each step puts a squadron down,
    leaves one out, or ends a turn in which a squadron was placed."""
    m = load_measurements()
    # What is left to try for each player whose squadrons the server puts down. Only squadrons come to the table while
    # this goes on, so a place that was not free stays so, and a player without a legal place gets none.
    nearest: dict[int, Iterator[Place]] = {}
    while (player := state.turn) is not None:
        if not state._squadrons_left(player) or not state.placed[player]:
            break
        if player not in nearest and state._has_room:
            break
        if state._ships_left(player):
            if not state.turn_squadrons:
                break  # they place a ship
            state = _turn_over(state)
            continue
        if player not in nearest:
            nearest[player] = _places_by_distance(state, m, [_placed_ship(p, m) for p in state.placed[player]])
        state = _after_squadron(_at_nearest_place(state, player, nearest[player], m), player)
    return state


def _at_nearest_place(state: SetupState, player: int, places: Iterator[Place], m: Measurements) -> SetupState:
    """``player``'s next squadron in fleet order at the first of ``places`` that is free, or left out when none is."""
    card_id = state.unplaced_squadrons(player)[0]
    spot = next(_free(places, state, m), None)
    if spot is None:
        out = [*state.left_out]
        out[player] = (*out[player], card_id)
        return replace(state, left_out=(out[0], out[1]))
    marked = [*state.nearest_free]
    marked[player] = (*marked[player], len(state.placed_squadrons[player]))
    return replace(_put_down(state, player, SquadronPlacement(card_id, *spot[1:])),
                   nearest_free=(marked[0], marked[1]))


def _deployment_reach(m: Measurements) -> float:
    """How far a squadron may start from a ship of its player, from edge to edge."""
    return m.distance.band_end_mm[squadron_spots().deployment_distance - 1]


def _legal_places(state: SetupState, m: Measurements, ships: Sequence[PlacedShip]) -> Iterator[Place]:
    """The scan: the places of the grid where ``place_squadron`` takes a squadron of the player with ``ships``."""
    reach = _deployment_reach(m)
    return _free((spot for ship in ships for spot in _places(state, m, ship, 0.0, reach)), state, m)


def _places_by_distance(state: SetupState, m: Measurements, ships: Sequence[PlacedShip]) -> Iterator[Place]:
    """Every place of the grid farther than the deployment distance from one of ``ships``, those nearest to a ship
    first, whatever is on them. A place comes once for each ship, so first by its distance to the nearest."""
    step, widest = _deployment_reach(m), math.hypot(state.play_area.width_mm, state.play_area.depth_mm)
    reach = step
    while reach < widest:  # wider and wider, so that the whole area is only searched when it must be
        yield from sorted(spot for ship in ships for spot in _places(state, m, ship, reach, reach + step))
        reach += step


def _free(places: Iterable[Place], state: SetupState, m: Measurements) -> Iterator[Place]:
    """Those of ``places`` where a squadron's base is clear of everything on the table."""
    taken = [component for _, component in _taken(state, m, None)]
    blocker: Component | None = None  # what the last place overlapped: the next one is likely to as well
    for spot in places:
        base = PlacedSquadron.at(spot[1:], m)
        if blocker is not None and components_overlap(base, blocker, m.epsilon_mm):
            continue
        blocker = next((other for other in taken if components_overlap(base, other, m.epsilon_mm)), None)
        if blocker is None:
            yield spot


def _places(state: SetupState, m: Measurements, ship: PlacedShip, beyond: float, reach: float) -> Iterator[Place]:
    """The places for a squadron from ``beyond`` to ``reach`` from ``ship``, from edge to edge, whatever is on them:
    those of a grid over the setup area, every ``setup_scan_step_mm`` from its corner and along its far sides."""
    area, radius = state.play_area, m.squadron_base.radius_mm
    step = fleet_rules(state.ruleset).setup_scan_step_mm
    around = ship.bounding_radius + reach + radius
    rows = _grid(area.setup_y0 + radius, area.setup_y1 - radius, step, ship.pose.y, around)
    for x in _grid(area.setup_x0 + radius, area.setup_x1 - radius, step, ship.pose.x, around):
        for y in rows:
            # From centre to centre first: it is quick, and settles it for most of the places.
            if not beyond + radius <= math.hypot(x - ship.pose.x, y - ship.pose.y) <= around + m.epsilon_mm:
                continue
            distance = component_distance(PlacedSquadron.at((x, y), m), ship)
            if beyond <= distance <= reach + m.epsilon_mm:
                yield distance, x, y


def _grid(low: float, high: float, step: float, centre: float, around: float) -> list[float]:
    """``low``, every ``step`` from it, and ``high``: those within ``around`` of ``centre``."""
    if high < low:
        return []
    first = max(0, math.ceil((centre - around - low) / step))
    last = math.floor((min(high, centre + around) - low) / step)
    places = [low + step * i for i in range(first, last + 1)]
    return [*places, high] if abs(high - centre) <= around else places


def _check_turn(state: SetupState, player: int, piece: str) -> None:
    """``LobbyError`` unless it is ``player``'s turn; the refusal is about placing a ``piece``."""
    if state.turn is None:
        raise LobbyError(EVERY_ONE_PLACED.format(piece=piece))
    if state.turn != player:
        raise LobbyError(NOT_YOUR_TURN.format(piece=piece))


def _ship_to_place(state: SetupState, player: int) -> str:
    """The card of the ship ``player`` places now; ``LobbyError`` when they may not place one."""
    _check_turn(state, player, SHIP)
    if state.turn_squadrons:
        raise LobbyError(FINISH_THE_TURN.format(count=_squadrons_in_a_turn(state)))
    if not state._ships_left(player):
        raise LobbyError(YOUR_SHIPS_PLACED)
    return state.fleets[player][len(state.placed[player])]


def _number(value: object, what: str, piece: str) -> float:
    """A finite number from a browser's message; ``what`` it is of the ``piece`` being placed."""
    refusal = LobbyError(NOT_A_NUMBER.format(piece=piece, what=what))
    if isinstance(value, bool) or not isinstance(value, (int, float)):
        raise refusal
    try:
        number = float(value)
    except OverflowError:  # a whole number too large for a float
        raise refusal from None
    if not math.isfinite(number):
        raise refusal
    return number


def start_setup(ruleset: str, play_area: PlayArea, fleets: Sequence[Sequence[str]], seed: int,
                cfg: WebConfig, squadrons: Sequence[Sequence[str]] = ((), ())) -> SetupState:
    """The table before anything of the fleets is placed: ``cfg.obstacle_kinds`` at random legal places, and a first
    player. ``fleets`` are the players' ships, ``squadrons`` their squadrons.

    Both come from ``seed`` alone. ``LobbyError`` when a card is not a playable ship, or a squadron, or
    the obstacles do not fit on the table. ``ValueError`` for an obstacle kind that does not exist: a mistake
    in the settings (``load_web_config`` refuses it), not something a player can put right.
    """
    known = {(card.kind, card.id) for card in catalog()}
    for piece, sides in ((SHIP, fleets), (SQUADRON, squadrons)):
        if len(sides) != PLAYERS:
            raise ValueError(f"needs the {piece}s as one list per player ({PLAYERS}), got {len(sides)}")
        for card_id in (card_id for cards in sides for card_id in cards):
            if (piece, card_id) not in known:
                raise LobbyError(NOT_PLAYABLE.format(card=card_id, piece=piece))
    unknown = sorted(set(cfg.obstacle_kinds) - set(load_obstacles()))
    if unknown:
        raise ValueError(f"unknown obstacle kinds in the web settings: {', '.join(unknown)}")
    try:
        _, obstacles = place_obstacles(cfg.obstacle_kinds, play_area, random.Random(f"{seed}:setup"),
                                       load_measurements())
    except ValueError:  # every kind exists, so this is ``place_obstacles`` finding no legal place
        raise LobbyError(OBSTACLES_DO_NOT_FIT) from None
    first = random.Random(f"{seed}:first").randrange(PLAYERS)
    ships = (tuple(fleets[0]), tuple(fleets[1]))
    return SetupState(ruleset=ruleset, play_area=play_area, obstacles=obstacles, fleets=ships, placed=((), ()),
                      first_player=first, squadrons=(tuple(squadrons[0]), tuple(squadrons[1])),
                      placed_squadrons=((), ()), turn=_turn_by_ships(ships, ((), ()), first), turn_squadrons=0)


def place(state: SetupState, player: int, x: object, y: object, heading_deg: object, speed: object, *,
          names: Names | None = None) -> SetupState:
    """``state`` with ``player``'s next ship at the given pose (mm, degrees anticlockwise from +x) and speed.

    The values come from a browser, so anything is possible; ``LobbyError`` says what is wrong, calling the ships
    by their ``names`` (None when no ship has one).
    """
    card_id = _ship_to_place(state, player)
    m = load_measurements()
    pose = Pose(_number(x, "x position", SHIP), _number(y, "y position", SHIP),
                math.radians(_number(heading_deg, "heading", SHIP)))
    if type(speed) is not int or speed not in load_ship_card(card_id).speed_chart:
        raise LobbyError(SPEED_NOT_ON_CHART.format(name=_ship_label(state, player, len(state.placed[player]), names)))
    placement = ShipPlacement(card_id, pose, speed)
    ship = _placed_ship(placement, m)
    if not inside_play_area(ship, state.play_area, m.epsilon_mm):
        raise LobbyError(OFF_THE_TABLE)
    if not in_deployment_zone(ship, state.play_area, player, m):
        raise LobbyError(OUTSIDE_ZONE)
    for label, other in _taken(state, m, names):
        if components_overlap(ship, other, m.epsilon_mm):
            raise LobbyError(OVERLAPS.format(what=label))
    return _with_ship(state, player, placement)


def place_squadron(state: SetupState, player: int, card_id: object, x: object, y: object, *,
                   names: Names | None = None) -> SetupState:
    """``state`` with one of ``player``'s squadrons, a ``card_id``, with the centre of its base at ``x``, ``y`` (mm).

    The values come from a browser, so anything is possible; ``LobbyError`` says what is wrong, calling the ships by
    their ``names`` (None when no ship has one). It is measured as ``random_squadron_placements`` measures.
    """
    _check_turn(state, player, SQUADRON)
    waits = state._squadron_waits_for(player)
    if waits is not None:
        raise LobbyError(waits)
    if not isinstance(card_id, str):
        raise LobbyError(NOT_A_SQUADRON)
    if card_id not in state.unplaced_squadrons(player):
        raise LobbyError(NOT_WAITING.format(card=card_id))
    m = load_measurements()
    placement = SquadronPlacement(card_id, _number(x, "x position", SQUADRON), _number(y, "y position", SQUADRON))
    base = PlacedSquadron.at((placement.x, placement.y), m)
    if not in_setup_area(base, state.play_area, m.epsilon_mm):
        raise LobbyError(OUTSIDE_SETUP_AREA)
    distance = squadron_spots().deployment_distance
    bands = [distance_band(base, _placed_ship(p, m), m) for p in state.placed[player]]
    if not any(band is not None and band <= distance for band in bands):
        raise LobbyError(TOO_FAR.format(distance=distance))
    for label, other in _taken(state, m, names):
        if components_overlap(base, other, m.epsilon_mm):
            raise LobbyError(OVERLAPS.format(what=label))
    return _with_squadron(state, player, placement)


def auto_place(state: SetupState, player: int, seed: int, *, names: Names | None = None) -> SetupState:
    """``state`` with the rest of ``player``'s turn at random legal places: the second squadron of a turn begun with
    one, else their next ship, else two squadrons (or their last one), near ships that can command squadrons.

    The same state and seed give the same places. ``LobbyError`` when it is not ``player``'s turn; ``NoRoomForShip``
    when the ship has no legal place, which calls it by its name in ``names`` (None when no ship has one).
    """
    _check_turn(state, player, SHIP if state._ships_left(player) else SQUADRON)
    m = load_measurements()
    rng = random.Random(f"{seed}:auto:{sum(len(side) for side in (*state.placed, *state.placed_squadrons))}")
    if SHIP not in state.may_place:
        while True:
            state = _with_squadron(state, player, _random_squadron(state, player, rng, m))
            if state.turn != player or not state.turn_squadrons:
                return state
    taken = [component for _, component in _taken(state, m, names)]
    card_id = _ship_to_place(state, player)
    try:
        placement, _ = random_ship_placement(card_id, player, state.play_area, rng, m, taken)
    except ValueError:
        rules, shape = fleet_rules(state.ruleset), ShipShape.build(load_ship_geometry(card_id), m)
        pose = free_pose(shape, player, state.play_area, m, taken, rules.setup_scan_step_mm,
                         rules.setup_scan_heading_deg)
        if pose is None:
            raise NoRoomForShip(player, _ship_label(state, player, len(state.placed[player]), names)) from None
        placement = ShipPlacement(card_id, pose, rng.choice(sorted(load_ship_card(card_id).speed_chart)))
    return _with_ship(state, player, placement)


def _random_squadron(state: SetupState, player: int, rng: random.Random, m: Measurements) -> SquadronPlacement:
    """A random legal place for ``player``'s next squadron in fleet order: near a ship with a squadron value if one is
    found there, else near any of their ships. When random tries find none, the first that the scan finds: there is
    one, as the turn would not offer a squadron otherwise."""
    card_id = state.unplaced_squadrons(player)[0]
    taken = [component for _, component in _taken(state, m, None)]
    ships = [(load_ship_card(p.card_id).squadron, _placed_ship(p, m)) for p in state.placed[player]]
    everywhere, carriers = [ship for _, ship in ships], [ship for value, ship in ships if value]
    for near in (carriers, everywhere) if len(carriers) < len(everywhere) else (everywhere,):
        try:
            (placement,), _ = random_squadron_placements([card_id], player, state.play_area, rng, m, near, taken)
        except ValueError:
            continue
        return placement
    _, x, y = next(_legal_places(state, m, everywhere))
    return SquadronPlacement(card_id, x, y)


def to_scenario(state: SetupState) -> Scenario:
    """The finished table as the engine's scenario; ``ValueError`` while something is still to be placed."""
    if state.turn is not None:
        raise ValueError("not every ship and squadron is placed yet")
    return Scenario(state.ruleset, state.play_area, state.placed, state.obstacles, state.first_player,
                    squadrons=state.placed_squadrons)
