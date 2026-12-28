"""Where a squadron may be put, why not elsewhere, and the spots suggested to it."""

from __future__ import annotations

import json
import math
import random
from dataclasses import replace

import pytest

from armada.data.config import load_measurements
from armada.data.squadrons import squadron_spots
from armada.engine.observation import determinize_from
from armada.engine.setup import new_game
from armada.geometry.primitives import Pose, point_polygon_distance
from armada.geometry.ranges import squadron_attack_distance
from armada.geometry.sight import line_of_sight
from armada.rules import placements, spots
from armada.rules.spots import (LEAVES_NO_ROOM, NOT_A_SPOT, NOT_TOUCHING, OFF_TABLE, OVERLAPS_SHIP, OVERLAPS_SQUADRON,
                                TOO_FAR, spot_of, spot_payload, suggested_moves, suggested_placements, why_not,
                                why_not_placed)
from armada.scenarios.scenario import ShipPlacement, SquadronPlacement, load_scenario
from tests.squadrons import squadron_scenario

M = load_measurements()
R = M.squadron_base.radius_mm
EPS = M.epsilon_mm
BANDS = M.distance.band_end_mm
SMALL = "cr90-corvette-a"
TIE, XWING = "tie-fighter-squadron", "x-wing-squadron"
FAR = 10_000.0  # a reach that no table limits
SETTINGS = squadron_spots()


def table(ships=(), squadrons=(), obstacles=(), over=()):
    """A game on the 914.4 mm table. ``ships``: (owner, card, pose); ``squadrons`` and ``over``: (owner, centre), the
    last ones moved there after the start, so that they may lie under a ship. Uids: ships by owner, then squadrons."""
    fleets = tuple(tuple(ShipPlacement(card, pose, 1) for owner, card, pose in ships if owner == side)
                   for side in (0, 1))
    flown = [(owner, centre) for owner, centre in squadrons] + [(owner, None) for owner, _ in over]
    parked = iter([(20.0 + 40 * i, 890.0) for i in range(len(over))])
    placed = [(owner, centre or next(parked), centre is None) for owner, centre in flown]
    sides = tuple(tuple(SquadronPlacement(TIE if side == 0 else XWING, *centre)
                        for owner, centre, _ in placed if owner == side) for side in (0, 1))
    scenario = replace(load_scenario("core_learn"), fleets=fleets, squadrons=sides, obstacles=tuple(obstacles))
    game = new_game("amg-1.6.0", scenario, 1)
    to = {centre: target for (_, centre, moved), (_, target) in zip(placed[len(squadrons):], over) if moved}
    for squadron in game.state.squadrons:
        squadron.centre = to.get(squadron.centre, squadron.centre)
    return game.state, game.ctx


def uid_at(g, centre):
    return next(s.uid for s in g.squadrons if s.centre == centre)


def base_of(g, ctx, uid=0):
    return g.ships[uid].placed(ctx.shapes).base


# A small ship lying along x in the middle of the table, its right side at y = 400 - 21.5, its front at x = 400 + 35.5.
SHIP = (0, SMALL, Pose(400.0, 400.0, 0.0))
FRONT, LEFT = 400.0 + 71.0 / 2, 400.0 + 43.0 / 2


# ---- payloads ----

def test_a_spot_payload_and_back():
    assert spot_payload((1.5, 0.1 + 0.2)) == ("spot", 1.5, 0.1 + 0.2)
    assert spot_of(spot_payload((1.5, 0.1 + 0.2))) == (1.5, 0.1 + 0.2)


@pytest.mark.parametrize("bad", [
    None, "spot", (), ("spot",), ("spot", 1.0), ("spot", 1.0, 2.0, 3.0), ("ship", 1.0, 2.0), ("spot", 1, 2.0),
    ("spot", 1.0, True), ("spot", math.nan, 1.0), ("spot", 1.0, math.inf), ("spot", "1", 2.0), ["spot", 1.0, 2.0],
    ("spot", (1.0, 2.0)), ("spot", None, 2.0),
])
def test_what_is_not_a_spot(bad):
    with pytest.raises(ValueError, match=f"^{NOT_A_SPOT}$"):
        spot_of(bad)


# ---- why_not ----

def test_each_reason_a_move_is_refused():
    g, ctx = table([SHIP], [(0, (300.0, 300.0)), (1, (300.0, 400.0))])
    me = uid_at(g, (300.0, 300.0))
    assert why_not(g, ctx, me, (300.0, 300.0), 0.0) is None  # staying
    assert why_not(g, ctx, me, (R - 0.01, 300.0), FAR) == OFF_TABLE
    assert why_not(g, ctx, me, (300.0, 914.4 - R + 0.01), FAR) == OFF_TABLE
    assert why_not(g, ctx, me, (R, 914.4 - R), FAR) is None
    assert why_not(g, ctx, me, (300.0, 200.0), 99.99) == TOO_FAR
    assert why_not(g, ctx, me, (300.0, 200.0), 100.0) is None
    assert why_not(g, ctx, me, (400.0, 400.0), FAR) == OVERLAPS_SHIP
    assert why_not(g, ctx, me, (300.0, 400.0 - 2 * R + 0.01), FAR) == OVERLAPS_SQUADRON
    assert why_not(g, ctx, me, (300.0, 300.0 + 1.0), FAR) is None  # its own old place is free


def test_what_is_destroyed_is_in_nobodys_way():
    g, ctx = table([SHIP, (1, SMALL, Pose(700.0, 700.0, 0.0))], [(0, (300.0, 300.0)), (1, (300.0, 400.0))])
    me = uid_at(g, (300.0, 300.0))
    g.ships[0].destroyed = True
    g.squadrons[1].destroyed = True
    assert why_not(g, ctx, me, (400.0, 400.0), FAR) is None
    assert why_not(g, ctx, me, (300.0, 400.0), FAR) is None


@pytest.mark.parametrize("speed", [1, 3, 5])
def test_reach_ends_with_the_distance_band_of_the_speed(speed):
    g, ctx = table([(0, SMALL, Pose(800.0, 800.0, 0.0))], [(0, (100.0, 100.0))])
    end = BANDS[speed - 1]
    assert why_not(g, ctx, 1, (100.0 + end, 100.0), end) is None
    assert why_not(g, ctx, 1, (100.0 + end + 0.001, 100.0), end) == TOO_FAR


def _touching_spots():
    """Bases touching a ship's side, a ship's corner and a squadron, the ship and the direction at an odd angle."""
    pose = Pose(400.0 + 1 / 3, 400.0 + 1 / 7, 0.7)
    corner = pose.apply((71.0 / 2, 43.0 / 2))
    out = pose.heading + math.pi / 5
    return pose, {
        "side": pose.apply((10.0, 43.0 / 2 + R)),
        "corner": (corner[0] + R * math.cos(out), corner[1] + R * math.sin(out)),
        "squadron": (200.0 + 2 * R * math.cos(1.1), 600.0 + 2 * R * math.sin(1.1)),
    }


@pytest.mark.parametrize("what", ["side", "corner", "squadron"])
def test_exactly_touching_is_legal_also_after_json(what):
    pose, touching = _touching_spots()
    g, ctx = table([(0, SMALL, pose)], [(0, (100.0, 100.0)), (1, (200.0, 600.0))])
    payload = spot_payload(touching[what])
    again = tuple(json.loads(json.dumps(payload)))
    assert again == payload
    for spot in (spot_of(payload), spot_of(again)):
        assert why_not(g, ctx, 1, spot, FAR) is None
    # A base put there stays there, and the one it touches can still be put where it is.
    g.squadrons[0].centre = spot_of(again)
    assert why_not(g, ctx, 1, spot_of(again), 0.0) is None and why_not(g, ctx, 2, (200.0, 600.0), 0.0) is None


def _rectangle_distance(pose, card_ctx, point):
    """The distance from ``point`` to a ship's rectangle, in the ship's own frame."""
    length, width = card_ctx.length_mm, card_ctx.width_mm
    dx, dy = point[0] - pose.x, point[1] - pose.y
    c, s = math.cos(pose.heading), math.sin(pose.heading)
    along, across = abs(c * dx + s * dy) - length / 2, abs(-s * dx + c * dy) - width / 2
    return math.hypot(max(along, 0.0), max(across, 0.0))


def test_why_not_agrees_with_plain_distances():
    """300 random positions against a check that shares nothing with the engine: a rectangle's distance in the ship's
    own frame, and distances between centres."""
    pick, seen = random.Random(4), []
    for _ in range(30):
        pose = Pose(pick.uniform(150, 760), pick.uniform(150, 760), pick.uniform(-math.pi, math.pi))
        other = Pose(pick.uniform(150, 760), pick.uniform(150, 760), pick.uniform(-math.pi, math.pi))
        g, ctx = table([(0, SMALL, Pose(80.0, 80.0, 0.0)), (1, "victory-ii-class-star-destroyer",
                                                          Pose(800.0, 800.0, 0.0))],
                       [(0, (300.0, 40.0)), (1, (340.0, 40.0)), (1, (380.0, 40.0))])
        g.ships[0].pose, g.ships[1].pose = pose, other
        for squadron in g.squadrons:
            squadron.centre = (pick.uniform(60, 850), pick.uniform(60, 850))
        me, others = g.squadrons[0], g.squadrons[1:]
        reach = pick.choice((*BANDS, FAR))
        crowded = [(s.pose.x, s.pose.y) for s in g.ships] + [s.centre for s in others]
        for i in range(10):  # half of them anywhere near its reach, half near something
            (x, y), far = (me.centre, reach * 1.1) if i % 2 else (pick.choice(crowded), 3 * R)
            angle, far = pick.uniform(0, math.tau), far * math.sqrt(pick.random())
            point = x + far * math.cos(angle), y + far * math.sin(angle)
            far = math.dist(me.centre, point)
            if min(point) < R or max(point) > 914.4 - R:
                expected = OFF_TABLE
            elif far > reach:
                expected = TOO_FAR
            elif any(_rectangle_distance(s.pose, ctx.shapes[s.card_id], point) < R for s in g.ships):
                expected = OVERLAPS_SHIP
            elif any(math.dist(point, s.centre) < 2 * R for s in others):
                expected = OVERLAPS_SQUADRON
            else:
                expected = None
            assert why_not(g, ctx, me.uid, point, reach) == expected
            seen.append(expected)
    assert len(seen) == 300
    assert {reason: seen.count(reason) >= 10 for reason in {OFF_TABLE, TOO_FAR, OVERLAPS_SHIP, OVERLAPS_SQUADRON, None}
            } == dict.fromkeys((OFF_TABLE, TOO_FAR, OVERLAPS_SHIP, OVERLAPS_SQUADRON, None), True)


# ---- suggested moves ----

def engages(g, ctx, spot, enemy):
    me = replace_centre(g, spot)
    placed = [s.placed(ctx.shapes) for s in g.ships if not s.destroyed]
    return (math.dist(spot, enemy.centre) - 2 * R <= BANDS[0]
            and line_of_sight(me, None, enemy.placed(M), placed, g.obstacles, EPS).status == "clear")


def replace_centre(g, spot):
    copy = g.squadrons[0].clone()
    copy.centre = spot
    return copy.placed(M)


def zone_distance(g, ctx, spot, ship, zone):
    return squadron_attack_distance(replace_centre(g, spot), (ship.placed(ctx.shapes), zone))


def check_suggestions(g, ctx, uid, reach):
    got = suggested_moves(g, ctx, uid, reach)
    me = next(s for s in g.squadrons if s.uid == uid)
    assert got[0] == me.centre
    assert len(set(got)) == len(got) <= SETTINGS.max_spots
    assert all(math.dist(a, b) > EPS for i, a in enumerate(got) for b in got[:i])
    assert all(why_not(g, ctx, uid, spot, reach) is None for spot in got)
    return got


def test_suggestions_of_the_shared_scenario():
    game = new_game("amg-1.6.0", squadron_scenario(), 1)
    g, ctx = game.state, game.ctx
    for squadron in g.squadrons:
        for reach in (0.0, BANDS[0], BANDS[2], BANDS[4]):
            got = check_suggestions(g, ctx, squadron.uid, reach)
            assert (len(got) == 1) == (reach == 0.0)


def test_suggestions_engage_every_reachable_enemy_the_nearest_way_and_alone():
    alone, pair = (300.0, 600.0), ((600.0, 420.0), (600.0, 460.0))
    g, ctx = table([(0, SMALL, Pose(60.0, 60.0, 0.0)), (1, SMALL, Pose(850.0, 850.0, 0.0))],
                   [(0, (300.0, 300.0)), (1, alone), (1, pair[0]), (1, pair[1]), (1, (880.0, 40.0))])
    me = uid_at(g, (300.0, 300.0))
    got = check_suggestions(g, ctx, me, BANDS[4])
    straight = (300.0, 600.0 - 2 * R - BANDS[0])
    assert min(math.dist(spot, straight) for spot in got) < 0.001  # on the straight line, at distance 1
    enemies = [s for s in g.squadrons if s.owner == 1]
    for enemy in enemies[:3]:
        assert any(engages(g, ctx, spot, enemy) for spot in got)
    assert not any(engages(g, ctx, spot, enemies[3]) for spot in got)  # out of reach
    near = [spot for spot in got if engages(g, ctx, spot, enemies[1])]
    assert any(engages(g, ctx, spot, enemies[2]) for spot in near)
    assert any(not engages(g, ctx, spot, enemies[2]) for spot in near)  # clear of the other


def test_an_enemy_behind_a_ship_is_engaged_from_where_it_is_seen():
    g, ctx = table([(0, SMALL, Pose(400.0, 400.0, 0.0))], [(0, (400.0, 340.0)), (1, (400.0, 450.0))])
    me = uid_at(g, (400.0, 340.0))
    enemy = g.squadrons[1]
    assert math.dist(g.squadrons[0].centre, enemy.centre) - 2 * R <= BANDS[0]
    assert not engages(g, ctx, g.squadrons[0].centre, enemy)  # the ship is between them
    assert any(engages(g, ctx, spot, enemy) for spot in check_suggestions(g, ctx, me, BANDS[2]))


def test_suggestions_reach_distance_1_of_enemy_hull_zones():
    g, ctx = table([(0, SMALL, Pose(60.0, 60.0, 0.0)), (1, SMALL, Pose(400.0, 600.0, 0.0))], [(0, (400.0, 300.0))])
    ship = g.ships[1]
    got = check_suggestions(g, ctx, 2, BANDS[4])
    placed = [s.placed(ctx.shapes) for s in g.ships]
    for zone in ("right", "front", "rear"):  # it comes from the ship's right side
        near = [spot for spot in got if zone_distance(g, ctx, spot, ship, zone) <= BANDS[0]]
        assert any(line_of_sight(replace_centre(g, spot), None, (placed[1], zone), placed, g.obstacles, EPS).status
                   != "blocked" for spot in near)
    edge = min(y for _, y in ship.placed(ctx.shapes).zones["right"])
    assert min(math.dist(spot, (400.0, edge - BANDS[0] - R)) for spot in got) < 0.001  # straight ahead


def test_suggestions_go_beside_a_friend_on_the_side_of_its_nearest_enemy():
    friend, enemy = (300.0, 500.0), (300.0, 800.0)
    g, ctx = table([SHIP], [(0, (200.0, 400.0)), (0, friend), (1, enemy)])
    got = check_suggestions(g, ctx, uid_at(g, (200.0, 400.0)), BANDS[4])
    assert min(math.dist(spot, (300.0, 500.0 + 2 * R)) for spot in got) < 0.001
    base = base_of(g, ctx)
    beside = [spot for spot in got if abs(point_polygon_distance(spot, base) - R) < 0.001]
    assert any(spot[1] > LEFT for spot in beside)


def test_a_ring_of_directions_at_full_speed():
    g, ctx = table([(0, SMALL, Pose(60.0, 60.0, 0.0)), (1, SMALL, Pose(850.0, 850.0, 0.0))], [(0, (450.0, 450.0))])
    got = check_suggestions(g, ctx, 2, BANDS[0])
    ring = [spot for spot in got if abs(math.dist(spot, (450.0, 450.0)) - BANDS[0]) < 0.001]
    assert len(got) == 1 + SETTINGS.ring_directions == 1 + len(ring)


def test_a_crowd_keeps_one_spot_for_each_reachable_enemy(monkeypatch):
    """Too few spots for two for each enemy: the ones that keep clear of the others go first."""
    around = [(450.0 + away * math.cos(math.tau * a / 3), 450.0 + away * math.sin(math.tau * a / 3))
              for a in range(3) for away in (230, 270)]
    g, ctx = table([(0, SMALL, Pose(60.0, 60.0, 0.0)), (1, SMALL, Pose(850.0, 850.0, 0.0))],
                   [(0, (450.0, 450.0)), *((1, centre) for centre in around)])
    whole = check_suggestions(g, ctx, 2, BANDS[4])
    monkeypatch.setattr(spots, "squadron_spots", lambda: replace(SETTINGS, max_spots=7))
    got = suggested_moves(g, ctx, 2, BANDS[4])
    assert len(got) == 7 and got == tuple(spot for spot in whole if spot in got) != whole[:7]
    for enemy in g.squadrons[1:]:
        assert any(engages(g, ctx, spot, enemy) for spot in got)


def test_no_more_than_the_real_most_are_suggested(monkeypatch):
    """Sixteen enemies all round, eight of them farther out: more spots than ``max_spots`` as the file has it."""
    ring = [(450.0 + (270 + 40 * (a % 2)) * math.cos(math.tau * a / 16),
             450.0 + (270 + 40 * (a % 2)) * math.sin(math.tau * a / 16)) for a in range(16)]
    g, ctx = table([(0, SMALL, Pose(60.0, 60.0, 0.0)), (1, SMALL, Pose(850.0, 850.0, 0.0))],
                   [(0, (450.0, 450.0)), *((1, centre) for centre in ring)])
    got = check_suggestions(g, ctx, 2, BANDS[4])
    assert len(got) == SETTINGS.max_spots
    with monkeypatch.context() as patch:
        patch.setattr(spots, "squadron_spots", lambda: replace(SETTINGS, max_spots=1000))
        assert len(suggested_moves(g, ctx, 2, BANDS[4])) > len(got)
    for enemy in g.squadrons[1:]:
        assert any(engages(g, ctx, spot, enemy) for spot in got)


def test_suggestions_do_not_change_in_a_determinized_copy():
    game = new_game("amg-1.6.0", squadron_scenario(), 1)
    game.current()
    for player in (0, 1):
        copy = determinize_from(game, player, random.Random(9))
        for uid in (s.uid for s in game.state.squadrons):
            reach = BANDS[3]
            assert (suggested_moves(copy.state, copy.ctx, uid, reach)
                    == suggested_moves(game.state, game.ctx, uid, reach))
        waiting = tuple(s.uid for s in game.state.squadrons)
        assert (suggested_placements(copy.state, copy.ctx, waiting[0], 0, waiting)
                == suggested_placements(game.state, game.ctx, waiting[0], 0, waiting))


# ---- placed beside a ship ----

def test_each_reason_a_placement_is_refused():
    g, ctx = table([SHIP], [(1, (600.0, 600.0))], over=[(0, (400.0, 400.0)), (0, (390.0, 400.0))])
    me, waiting = uid_at(g, (400.0, 400.0)), uid_at(g, (390.0, 400.0))
    args = (g, ctx, me, 0)
    assert why_not_placed(*args, (0.0, 0.0), (waiting,)) == OFF_TABLE
    assert why_not_placed(*args, (400.0, 400.0), (waiting,)) == OVERLAPS_SHIP
    assert why_not_placed(*args, (600.0, 610.0), (waiting,)) == OVERLAPS_SQUADRON
    assert why_not_placed(*args, (400.0, LEFT + R + 0.001), (waiting,)) == NOT_TOUCHING
    assert why_not_placed(*args, (600.0, 600.0 - 2 * R), (waiting,)) == NOT_TOUCHING  # that one does not touch the ship
    for spot in ((400.0, LEFT + R), (FRONT + R, 400.0)):
        assert why_not_placed(*args, spot, (waiting,)) is None
        assert why_not_placed(*args, spot, (waiting, me)) is None  # named among the waiting or not, it is one of them


def test_the_waiting_ones_are_off_the_table():
    g, ctx = table([SHIP], over=[(0, (400.0, 400.0)), (0, (400.0, LEFT + 5.0))])
    first, second = uid_at(g, (400.0, 400.0)), uid_at(g, (400.0, LEFT + 5.0))
    spot = (400.0, LEFT + R)
    assert why_not_placed(g, ctx, first, 0, spot, (first, second)) is None
    assert why_not_placed(g, ctx, first, 0, spot, (first,)) == OVERLAPS_SQUADRON


def _corner_table(count):
    """A small ship in the corner of the table with ``count`` squadrons under it. Its right side and its rear are too
    near the edges for a base, so only its front and its left side have room."""
    ship = (0, SMALL, Pose(71.0 / 2 + 5.0, 43.0 / 2 + 5.0, 0.0))
    return table([ship], over=[(i % 2, (20.0 + 8.0 * i, 26.0)) for i in range(count)])


def test_five_squadrons_under_a_small_ship_near_the_edge_all_get_placed():
    """Whichever suggestion each takes, the next still has one, and the ones the ship has room for touch it."""
    for choice in range(12):
        g, ctx = _corner_table(5)
        base, waiting, pick = base_of(g, ctx), [s.uid for s in g.squadrons], random.Random(choice)
        room = placements._Placement(g, ctx, waiting[0], 0, waiting).before
        assert 0 < room < 5  # the ship is full before they are all placed
        beside = 0
        while waiting:
            uid = waiting[0]
            offered = suggested_placements(g, ctx, uid, 0, tuple(waiting))
            assert offered and len(set(offered)) == len(offered) <= SETTINGS.max_spots
            assert all(why_not_placed(g, ctx, uid, 0, spot, tuple(waiting)) is None for spot in offered)
            spot = pick.choice(offered) if choice else offered[0]
            next(s for s in g.squadrons if s.uid == uid).centre = spot
            beside += point_polygon_distance(spot, base) <= R + EPS
            waiting.pop(0)
        assert beside == room
        assert all(why_not(g, ctx, s.uid, s.centre, 0.0) is None for s in g.squadrons)


def _one_gap(width):
    """A small ship whose left side has a gap for the centres of new bases, ``width`` mm long, and no other room:
    squadrons of player 1 stand all round it. Returns the game, the gap's left end and its height."""
    y = LEFT + R
    start = 400.0 - width / 2
    fixed = [(start - 2 * R, y), (start + width + 2 * R, y)]
    ring = [(FRONT + R, 400.0), (400.0 - 71.0 / 2 - R, 400.0), (380.0, 400.0 - 43.0 / 2 - R),
            (420.0, 400.0 - 43.0 / 2 - R)]
    return fixed + ring, start, y


def test_a_spot_that_would_shut_another_out_is_refused():
    fixed, start, y = _one_gap(3 * R)  # room for two, as their centres need 2 * R between them
    g, ctx = table([SHIP], [(1, centre) for centre in fixed], over=[(0, (400.0, 400.0)), (0, (410.0, 400.0))])
    me, other = uid_at(g, (400.0, 400.0)), uid_at(g, (410.0, 400.0))
    room = placements._Placement(g, ctx, me, 0, (me, other)).before
    assert room == 2
    middle = (start + 1.5 * R, y)
    assert why_not_placed(g, ctx, me, 0, middle, (me, other)) == LEAVES_NO_ROOM
    assert why_not_placed(g, ctx, me, 0, (start, y), (me, other)) is None
    assert why_not_placed(g, ctx, me, 0, (start + 3 * R, y), (me, other)) is None
    assert middle not in suggested_placements(g, ctx, me, 0, (me, other))


def test_a_gap_exactly_one_base_wide_is_suggested():
    fixed, start, y = _one_gap(0.0)
    g, ctx = table([SHIP], [(1, centre) for centre in fixed], over=[(0, (400.0, 400.0))])
    me = uid_at(g, (400.0, 400.0))
    got = suggested_placements(g, ctx, me, 0, (me,))
    assert got and all(math.dist(spot, (start, y)) < 0.01 for spot in got)


def test_a_full_ship_sends_the_rest_to_a_squadron_that_touches_it():
    fixed, start, y = _one_gap(0.0)
    g, ctx = table([SHIP], [(1, centre) for centre in (*fixed, (start, y))], over=[(0, (400.0, 400.0))])
    me = uid_at(g, (400.0, 400.0))
    outside = (start, y + 2 * R)
    assert why_not_placed(g, ctx, me, 0, outside, (me,)) is None
    assert why_not_placed(g, ctx, me, 0, (start, y + 2 * R + 0.001), (me,)) == NOT_TOUCHING
    got = suggested_placements(g, ctx, me, 0, (me,))
    assert got and all(why_not_placed(g, ctx, me, 0, spot, (me,)) is None for spot in got)


def _crowd(pick):
    """A small ship in the corner of the table, with one squadron under it (uid 2) and 24 others packed round it in
    rows, a little shifted, and an enemy ship beside them. Returns the game and that squadron's uid."""
    apart = 2 * R + pick.uniform(0.0, 6.0)
    pose = Pose(pick.uniform(45.0, 60.0), pick.uniform(45.0, 60.0), pick.uniform(-math.pi, math.pi))
    ships = [(0, SMALL, Pose(400.0, 400.0, 0.0)), (1, SMALL, Pose(800.0, 800.0, 0.0))]
    g, ctx = table(ships, [(1, (100.0 + 40 * (i % 12), 550.0 + 40 * (i // 12))) for i in range(24)],
                   over=[(0, (400.0, 400.0))])
    g.ships[0].pose = pose
    g.ships[1].pose = Pose(pose.x + pick.uniform(110, 170), pose.y + pick.uniform(-20, 60), pick.uniform(0, 3))
    bases = [base_of(g, ctx, uid) for uid in (0, 1)]
    left, below = R + pick.uniform(0, 5), R + pick.uniform(0, 5)
    rows = [(left + apart * i + apart / 2 * (j % 2), below + apart * math.sqrt(0.75) * j)
            for i in range(9) for j in range(9)]
    free = sorted((p for p in rows if all(point_polygon_distance(p, b) >= R for b in bases)),
                  key=lambda p: point_polygon_distance(p, bases[0]))
    me, *others = g.squadrons
    me.centre = pose.x, pose.y
    for squadron, centre in zip(others, free, strict=False):
        squadron.centre = centre
    return g, ctx, me.uid


def test_with_no_room_at_the_ship_nor_at_what_touches_it_a_squadron_goes_as_near_as_it_can():
    """Against a fine grid of the table: nothing on it is legal and nearer, and what is legal is as near as that."""
    pick, seen = random.Random(3), 0
    for _ in range(30):
        g, ctx, me = _crowd(pick)
        placement = placements._Placement(g, ctx, me, 0, (me,))
        got = suggested_placements(g, ctx, me, 0, (me,))
        assert got and all(why_not_placed(g, ctx, me, 0, spot, (me,)) is None for spot in got)
        if placement.nearest is None:
            continue
        seen += 1
        base, others = base_of(g, ctx), [s.centre for s in g.squadrons if s.uid != me]
        assert not placement.before
        nearest = point_polygon_distance(got[0], base)
        assert nearest > R + EPS
        assert all(math.dist(spot, c) > 2 * R + EPS for spot in got for c in others
                   if point_polygon_distance(c, base) <= R + EPS)  # it touches none of those that touch the ship
        grid = [(R + 1.5 * i, R + 1.5 * j) for i in range(200) for j in range(200)]
        free = [p for p in grid if R <= point_polygon_distance(p, base) < nearest + 10.0
                and all(math.dist(p, c) >= 2 * R for c in others)
                and point_polygon_distance(p, base_of(g, ctx, 1)) >= R]
        assert all(point_polygon_distance(p, base) >= nearest - EPS for p in free)
        assert {why_not_placed(g, ctx, me, 0, p, (me,)) for p in free} <= {NOT_TOUCHING}
    assert seen >= 5


def test_the_nearest_free_spot_may_lie_along_the_far_side_of_another_ship():
    """A second ship, a little askew, lies along the first, and squadrons (packed closer than real ones could be) fill
    everything as near as the spot behind it that is opposite the first one's corner."""
    g, ctx = table([SHIP, (1, SMALL, Pose(420.0, 445.0, -0.05))], [(1, (100.0, 100.0))], over=[(0, (400.0, 400.0))])
    me, other = uid_at(g, (400.0, 400.0)), g.squadrons.pop()
    mine, theirs = base_of(g, ctx), base_of(g, ctx, 1)
    corner, dx, dy = (FRONT, LEFT), math.cos(-0.05), math.sin(-0.05)
    side = 420.0 - (43.0 / 2 + R) * dy, 445.0 + (43.0 / 2 + R) * dx  # on the line behind it, opposite its middle
    along = (corner[0] - side[0]) * dx + (corner[1] - side[1]) * dy
    assert abs(along) < 71.0 / 2
    spot = side[0] + along * dx, side[1] + along * dy
    near = point_polygon_distance(spot, mine)
    for i in range(200):
        for j in range(200):
            p = 300.0 + i, 300.0 + j
            if (R <= point_polygon_distance(p, mine) < near + 1.0 and point_polygon_distance(p, theirs) >= R
                    and math.dist(p, spot) > 3.0
                    and all(math.dist(p, s.centre) >= 2 * R - 2.0 for s in g.squadrons[1:])):
                away = max(1.0, (2 * R + 0.1) / math.dist(p, spot))
                centre = spot[0] + (p[0] - spot[0]) * away, spot[1] + (p[1] - spot[1]) * away
                g.squadrons.append(replace(other, uid=100 + len(g.squadrons), centre=centre))
    got = suggested_placements(g, ctx, me, 0, (me,))
    assert len(got) == 1 and math.dist(got[0], spot) < 1e-3


def _sampled_room(ring, clear, clearance, step=0.5):
    """How many bases fit by trying: from every ``step`` mm of the ring, each next one at the first clear sample."""
    points = [ring.at(i * step) for i in range(int(ring.length / step))]
    free = [clear(p) for p in points]
    best = 0
    for start in range(0, len(points), 8):
        if not free[start]:
            continue
        placed = [points[start]]
        for i in range(start + 1, start + len(points)):
            p = points[i % len(points)]
            if free[i % len(points)] and all(math.dist(p, q) >= clearance for q in (placed[0], placed[-1])):
                placed.append(p)
        best = max(best, len(placed))
    return best


def test_no_crossing_is_lost_where_an_edge_meets_an_arc():
    ring = placements._Ring(((-10.0, -5.0), (10.0, -5.0), (10.0, 5.0), (-10.0, 5.0)), R, EPS)
    joints = [start for start, *_ in (*ring.edges, *ring.arcs)]
    assert len(joints) == 8 and ring.length == pytest.approx(60 + math.tau * R)
    for joint in joints:
        x, y = ring.at(joint)
        for i in range(48):
            angle = math.tau * i / 48
            nx, ny = math.cos(angle), math.sin(angle)
            crossed = {"circle": ring.meets_circle((x + 2 * R * nx, y + 2 * R * ny), 2 * R),
                       "line": ring.meets_line((x, y), nx, ny)}
            for what, positions in crossed.items():
                if abs(math.sin(angle)) > 0.1 and abs(math.cos(angle)) > 0.1:  # not where it only touches
                    assert any(math.dist(ring.at(p), (x, y)) < 1e-5 for p in positions), (what, joint, i)


def test_the_room_left_agrees_with_trying():
    """40 crowded ships against a dense walk round each, once with bases a little larger and once a little smaller:
    the count must lie between."""
    pick, counts = random.Random(11), set()
    for _ in range(40):
        pose = Pose(pick.uniform(45, 250), pick.uniform(45, 250), pick.uniform(-math.pi, math.pi))
        g, ctx = table([(0, SMALL, Pose(400.0, 400.0, 0.0)), (1, SMALL, Pose(800.0, 800.0, 0.0))],
                       [(1, (500.0 + 40 * i, 40.0)) for i in range(4)])
        g.ships[0].pose = pose
        base = base_of(g, ctx)
        turn, away = pick.uniform(0, math.tau), pick.uniform(80, 160)
        g.ships[1].pose = Pose(pose.x + away * math.cos(turn), pose.y + away * math.sin(turn), pick.uniform(0, 3))
        for squadron in g.squadrons:
            turn, away = pick.uniform(0, math.tau), pick.uniform(45, 110)
            squadron.centre = pose.x + away * math.cos(turn), pose.y + away * math.sin(turn)
        exact = placements._Placement(g, ctx, -1, 0, ()).before
        near = [s.placed(ctx.shapes).base for s in g.ships[1:]]

        def clear(p, extra):
            return (R + extra <= min(p) and max(p) <= 914.4 - R - extra
                    and all(point_polygon_distance(p, b) >= R + extra for b in near)
                    and all(math.dist(p, s.centre) >= 2 * R + extra for s in g.squadrons))

        ring = placements._Ring(base, R, EPS)
        low = _sampled_room(ring, lambda p: clear(p, 0.0), 2 * R)
        high = _sampled_room(ring, lambda p: clear(p, -1.0), 2 * R - 1.0)
        assert low <= exact <= high
        counts.add(exact)
    assert len(counts) >= 4
