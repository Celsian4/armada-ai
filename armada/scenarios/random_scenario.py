"""Random scenarios for self-play (spec 14): obstacles and ships placed legally by rejection sampling.

All randomness comes from the passed ``random.Random``. Obstacles go in the setup area, beyond the
measured edge distance from every table edge and beyond the measured spacing distance from each other;
ships go in their deployment zones facing the opponent, clear of everything already placed.
"""

from __future__ import annotations

import math
import random
from collections.abc import Sequence

from armada.data.cards import load_ship_card
from armada.data.config import Measurements, PlayArea, load_measurements, load_obstacles, load_ship_geometry
from armada.geometry.overlap import components_overlap, in_deployment_zone, in_setup_area, inside_play_area
from armada.geometry.primitives import Pose
from armada.geometry.ranges import distance_band
from armada.geometry.shapes import Component, Obstacle, PlacedShip, ShipShape, component_parts
from armada.scenarios.scenario import PLAYERS, Scenario, ShipPlacement

# Performance knobs for the generator, not game numbers.
MAX_PLACEMENT_ATTEMPTS = 2000  # tries per component before giving up with a ValueError
HEADING_JITTER_DEG = 15.0  # ships face the opponent's edge, give or take this much


def _extents(c: Component) -> tuple[float, float, float, float]:
    xs: list[float] = []
    ys: list[float] = []
    for part in component_parts(c):
        if part[0] == "poly":
            xs.extend(p[0] for p in part[1])
            ys.extend(p[1] for p in part[1])
        else:
            (cx, cy), r = part[1], part[2]
            xs.extend((cx - r, cx + r))
            ys.extend((cy - r, cy + r))
    return min(xs), min(ys), max(xs), max(ys)


def _obstacle_ok(o: Obstacle, placed: Sequence[Obstacle], pa: PlayArea, m: Measurements) -> bool:
    if not in_setup_area(o, pa, m.epsilon_mm):
        return False
    x0, y0, x1, y1 = _extents(o)
    edge_end = m.distance.band_end_mm[m.distance.obstacle_edge_distance - 1]
    if min(x0, y0, pa.width_mm - x1, pa.depth_mm - y1) <= edge_end + m.epsilon_mm:
        return False
    for other in placed:
        band = distance_band(o, other, m)
        if band is not None and band <= m.distance.obstacle_spacing_distance:
            return False
    return True


def place_obstacles(kinds: Sequence[str], play_area: PlayArea, rng: random.Random,
                    m: Measurements) -> tuple[list[Obstacle], tuple[tuple[str, Pose], ...]]:
    """Each of ``kinds`` at a random legal pose: the placed obstacles, and their (name, pose) pairs for a scenario.

    ``ValueError`` for an unknown kind, or if one cannot be placed within the attempt bound.
    """
    pa = play_area
    specs = load_obstacles()
    placed: list[Obstacle] = []
    out: list[tuple[str, Pose]] = []
    for kind in kinds:
        if kind not in specs:
            raise ValueError(f"unknown obstacle {kind!r}; obstacles are {sorted(specs)}")
        for _ in range(MAX_PLACEMENT_ATTEMPTS):
            pose = Pose(rng.uniform(pa.setup_x0, pa.setup_x1), rng.uniform(pa.setup_y0, pa.setup_y1),
                        rng.uniform(0.0, 2 * math.pi))
            obstacle = Obstacle.place(specs[kind], pose)
            if _obstacle_ok(obstacle, placed, pa, m):
                placed.append(obstacle)
                out.append((kind, pose))
                break
        else:
            raise ValueError(f"no legal place for obstacle {kind!r} in {MAX_PLACEMENT_ATTEMPTS} attempts")
    return placed, tuple(out)


def random_ship_placement(card_id: str, player: int, play_area: PlayArea, rng: random.Random, m: Measurements,
                          taken: Sequence[Component]) -> tuple[ShipPlacement, PlacedShip]:
    """A random legal placement (pose and speed) of one ship in ``player``'s deployment zone, clear of ``taken``.

    Returns the placement and the placed ship, for the caller to add to ``taken``; ``ValueError`` if no legal
    place is found within the attempt bound.
    """
    pa = play_area
    shape = ShipShape.build(load_ship_geometry(card_id), m)
    chart = sorted(load_ship_card(card_id).speed_chart)
    facing = math.pi / 2 if player == 0 else -math.pi / 2
    jitter = math.radians(HEADING_JITTER_DEG)
    zone_depth = m.distance.band_end_mm[m.distance.deployment_distance - 1]  # the deployment zone's depth
    for _ in range(MAX_PLACEMENT_ATTEMPTS):
        near = rng.uniform(0.0, zone_depth)
        y = near if player == 0 else pa.depth_mm - near
        pose = Pose(rng.uniform(pa.setup_x0, pa.setup_x1), y, facing + rng.uniform(-jitter, jitter))
        ship = PlacedShip(shape, pose)
        if not (in_deployment_zone(ship, pa, player, m) and inside_play_area(ship, pa, m.epsilon_mm)):
            continue
        if any(components_overlap(ship, o, m.epsilon_mm) for o in taken):
            continue
        return ShipPlacement(card_id, pose, rng.choice(chart)), ship
    raise ValueError(f"no legal place for ship {card_id!r} of player {player} in {MAX_PLACEMENT_ATTEMPTS} attempts")


def random_scenario(ruleset: str, fleets: tuple[tuple[str, ...], tuple[str, ...]], play_area: PlayArea,
                    rng: random.Random, obstacle_kinds: Sequence[str]) -> Scenario:
    """A legal random scenario; ``ValueError`` if a component cannot be placed within the attempt bound."""
    if len(fleets) != PLAYERS:
        raise ValueError(f"needs one fleet per player ({PLAYERS}), got {len(fleets)}")
    m = load_measurements()
    taken: list[Component]
    taken, obstacles = place_obstacles(obstacle_kinds, play_area, rng, m)
    placements: list[tuple[ShipPlacement, ...]] = []
    for player, fleet in enumerate(fleets):
        mine = []
        for card_id in fleet:
            placement, ship = random_ship_placement(card_id, player, play_area, rng, m, taken)
            taken.append(ship)
            mine.append(placement)
        placements.append(tuple(mine))
    first = rng.randrange(PLAYERS)
    return Scenario(ruleset, play_area, (placements[0], placements[1]), obstacles, first)
