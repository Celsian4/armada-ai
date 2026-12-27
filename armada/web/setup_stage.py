"""The setup stage: the server places the obstacles at random, then the players take turns placing one ship each.

Pure model, no networking. ``start_setup`` makes the table, ``place`` and ``auto_place`` each put one ship
down for the player whose turn it is, and ``to_scenario`` turns the finished table into the engine's
``Scenario``. Players alternate from the first player; a player with no ships left is skipped, and a
player's ships go down in fleet order. The state knows nothing of the names players give their ships: ``to_json``,
``place`` and ``auto_place`` are given them (``Names``). Every refusal is a ``LobbyError`` whose text is a whole
sentence a player can read: the page shows it as it is.
"""

from __future__ import annotations

import math
import random
from collections.abc import Sequence
from dataclasses import dataclass, replace
from typing import Any

from armada.data.cards import load_ship_card
from armada.data.config import Measurements, PlayArea, load_measurements, load_obstacles, load_ship_geometry
from armada.geometry.overlap import components_overlap, in_deployment_zone, inside_play_area
from armada.geometry.primitives import Polygon, Pose
from armada.geometry.shapes import Obstacle, PlacedShip, ShipShape
from armada.scenarios.random_scenario import place_obstacles, random_ship_placement
from armada.scenarios.scenario import PLAYERS, Scenario, ShipPlacement
# The page's one encoding of shapes, shared with the game scene.
from armada.view.scene import obstacle_shape, poly, ship_geometry
from armada.web.config import WebConfig
from armada.web.fleets import catalog
from armada.web.lobby import LobbyError

# The refusals, each a whole sentence; the braces are filled in where it is raised.
EVERY_SHIP_PLACED = "Every ship is already placed."
NOT_YOUR_TURN = "It is not your turn to place a ship."
NOT_A_NUMBER = "The ship's {what} must be a number."
NOT_A_SHIP = "{card!r} is not a ship that can be placed."
OBSTACLES_DO_NOT_FIT = "The obstacles do not fit on this table; choose a larger one."
SPEED_NOT_ON_CHART = "That speed is not on {name}'s speed chart."
OFF_THE_TABLE = "That is off the table."
OUTSIDE_ZONE = "That is outside your deployment zone."
OVERLAPS = "That overlaps {what}."
NO_ROOM_LEFT = "There is no room left in your deployment zone for {name}."

OWN_FRAME = Pose(0.0, 0.0, 0.0)  # the pose at which a ship's shapes on the table are its shapes in its own frame

Fleets = tuple[tuple[str, ...], tuple[str, ...]]  # each player's ship card ids, in the order they are placed
Names = Sequence[Sequence[str]]  # each player's ship names, one for each card of their fleet; "" for an unnamed ship
Placed = tuple[tuple[ShipPlacement, ...], tuple[ShipPlacement, ...]]  # each player's ships on the table so far


@dataclass(frozen=True)
class SetupState:
    """The table during setup. A player's ``placed`` ships are the first cards of their fleet, in order."""

    ruleset: str
    play_area: PlayArea
    obstacles: tuple[tuple[str, Pose], ...]  # (name in obstacles.toml, pose)
    fleets: Fleets
    placed: Placed
    first_player: int

    @property
    def to_place(self) -> int | None:
        """The player whose turn it is to place a ship; ``None`` when every ship is placed."""
        first = self.first_player
        other = (first + 1) % PLAYERS
        left = [len(fleet) - len(done) for fleet, done in zip(self.fleets, self.placed)]
        if left[first] and (len(self.placed[first]) <= len(self.placed[other]) or not left[other]):
            return first
        return other if left[other] else None

    @property
    def next_card(self) -> tuple[int, int] | None:
        """(player, index in that player's fleet) of the ship placed next; ``None`` when every ship is placed."""
        player = self.to_place
        return None if player is None else (player, len(self.placed[player]))

    def to_json(self, names: Names | None = None) -> dict[str, Any]:
        """The table for the page. Nothing here is hidden: both players watch the same setup.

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
            "unplaced": [list(fleet[len(done):]) for fleet, done in zip(self.fleets, self.placed)],
            "unplaced_names": [list(called[len(done):]) for called, done in zip(names, self.placed)],
            "done": nxt is None,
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
        }

    @classmethod
    def from_storage(cls, data: dict[str, Any]) -> SetupState:
        fleets = [tuple(fleet) for fleet in data["fleets"]]
        placed = [tuple(ShipPlacement(p["card"], Pose(*p["pose"]), p["speed"]) for p in fleet)
                  for fleet in data["placed"]]
        return cls(ruleset=data["ruleset"], play_area=PlayArea(**data["play_area"]),
                   obstacles=tuple((o["name"], Pose(*o["pose"])) for o in data["obstacles"]),
                   fleets=(fleets[0], fleets[1]), placed=(placed[0], placed[1]), first_player=data["first_player"])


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


def _taken(state: SetupState, m: Measurements, names: Names | None) -> list[tuple[str, Obstacle | PlacedShip]]:
    """Everything on the table a new ship may not overlap, each with the name a refusal gives it."""
    obstacles = [(_obstacle_label(o), o) for o in _placed_obstacles(state)]
    ships = [(_ship_label(state, player, index, names), _placed_ship(p, m))
             for player, fleet in enumerate(state.placed) for index, p in enumerate(fleet)]
    return [*obstacles, *ships]


def _with_ship(state: SetupState, player: int, placement: ShipPlacement) -> SetupState:
    placed = [*state.placed]
    placed[player] = (*placed[player], placement)
    return replace(state, placed=(placed[0], placed[1]))


def _card_to_place(state: SetupState, player: int) -> str:
    """The card ``player`` places now; ``LobbyError`` when it is not their turn."""
    nxt = state.next_card
    if nxt is None:
        raise LobbyError(EVERY_SHIP_PLACED)
    if nxt[0] != player:
        raise LobbyError(NOT_YOUR_TURN)
    return state.fleets[player][nxt[1]]


def _number(value: object, what: str) -> float:
    """A finite number from a browser's message."""
    refusal = LobbyError(NOT_A_NUMBER.format(what=what))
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
                cfg: WebConfig) -> SetupState:
    """The table before any ship is placed: ``cfg.obstacle_kinds`` at random legal places, and a first player.

    Both come from ``seed`` alone. ``LobbyError`` when a fleet holds a card that is not a playable ship, or
    the obstacles do not fit on the table. ``ValueError`` for an obstacle kind that does not exist: a mistake
    in the settings (``load_web_config`` refuses it), not something a player can put right.
    """
    if len(fleets) != PLAYERS:
        raise ValueError(f"needs one fleet per player ({PLAYERS}), got {len(fleets)}")
    ships = {card.id for card in catalog() if card.kind == "ship"}
    for fleet in fleets:
        for card_id in fleet:
            if card_id not in ships:
                raise LobbyError(NOT_A_SHIP.format(card=card_id))
    unknown = sorted(set(cfg.obstacle_kinds) - set(load_obstacles()))
    if unknown:
        raise ValueError(f"unknown obstacle kinds in the web settings: {', '.join(unknown)}")
    try:
        _, obstacles = place_obstacles(cfg.obstacle_kinds, play_area, random.Random(f"{seed}:setup"),
                                       load_measurements())
    except ValueError:  # every kind exists, so this is ``place_obstacles`` finding no legal place
        raise LobbyError(OBSTACLES_DO_NOT_FIT) from None
    first = random.Random(f"{seed}:first").randrange(PLAYERS)
    return SetupState(ruleset, play_area, obstacles, (tuple(fleets[0]), tuple(fleets[1])), ((), ()), first)


def place(state: SetupState, player: int, x: object, y: object, heading_deg: object, speed: object, *,
          names: Names | None = None) -> SetupState:
    """``state`` with ``player``'s next ship at the given pose (mm, degrees anticlockwise from +x) and speed.

    The values come from a browser, so anything is possible; ``LobbyError`` says what is wrong, calling the ships
    by their ``names`` (None when no ship has one).
    """
    card_id = _card_to_place(state, player)
    m = load_measurements()
    pose = Pose(_number(x, "x position"), _number(y, "y position"), math.radians(_number(heading_deg, "heading")))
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


def auto_place(state: SetupState, player: int, seed: int, *, names: Names | None = None) -> SetupState:
    """``state`` with ``player``'s next ship at a random legal place: one ship, as the players still alternate.

    The same state and seed give the same place. ``LobbyError`` when it is not ``player``'s turn, or no
    room is found for the ship, which it calls by its name in ``names`` (None when no ship has one).
    """
    card_id = _card_to_place(state, player)
    m = load_measurements()
    rng = random.Random(f"{seed}:auto:{sum(len(fleet) for fleet in state.placed)}")
    taken = [component for _, component in _taken(state, m, names)]
    try:
        placement, _ = random_ship_placement(card_id, player, state.play_area, rng, m, taken)
    except ValueError:
        name = _ship_label(state, player, len(state.placed[player]), names)
        raise LobbyError(NO_ROOM_LEFT.format(name=name)) from None
    return _with_ship(state, player, placement)


def to_scenario(state: SetupState) -> Scenario:
    """The finished table as the engine's scenario; ``ValueError`` while a ship is still to be placed."""
    if state.to_place is not None:
        raise ValueError("not every ship is placed yet")
    return Scenario(state.ruleset, state.play_area, state.placed, state.obstacles, state.first_player)
