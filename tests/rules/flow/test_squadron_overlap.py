"""Ships that end their move on squadrons, and squadrons that end theirs on an obstacle."""

from __future__ import annotations

import math
from dataclasses import replace

import pytest

from armada.data.cards import load_ship_card
from armada.data.config import load_measurements, load_obstacles
from armada.engine.steps import Chance
from armada.geometry.maneuver import final_pose
from armada.geometry.overlap import components_overlap
from armada.geometry.primitives import Pose, point_polygon_distance
from armada.geometry.shapes import PlacedShip, PlacedSquadron
from armada.rules.compiler import load_ruleset
from armada.rules.flow.squadron_activation import MoveSquadron
from armada.rules.spots import NOT_A_SPOT, NOT_TOUCHING, OVERLAPS_SHIP, spot_payload
from armada.rules.windows import DONE
from tests.squadrons import END, FAR, SMALL, before, flying, shape, table_game

M = load_measurements()
R, EPS = M.squadron_base.radius_mm, M.epsilon_mm
LARGE = "imperial-i-class-star-destroyer"
TIE, XWING = "tie-fighter-squadron", "x-wing-squadron"
UP = END.heading
STRAIGHT = ("course", (0,), "left")
ASTEROID, DEBRIS, STATION = "asteroid_field_1", "debris_field_1", "station"


def answers(game, choose=lambda asked: asked.options[0].payload):
    """Every decision until nothing is asked, answered by its first option or by ``choose``."""
    asked = []
    while (pending := game.current()) is not None:
        if isinstance(pending, Chance):
            game.resolve_chance()
            continue
        asked.append(pending)
        straight = [o.payload for o in pending.options if pending.kind == "course" and not any(o.payload[1])]
        game.apply(straight[0] if straight else choose(pending))
    return asked


def kinds(asked):
    return [d.kind for d in asked]


def events(game, kind):
    return [e.data for e in game.state.events if e.kind == kind]


def base_of(game, uid=0):
    return game.state.ships[uid].placed(game.ctx.shapes).base


def touches(game, squadron, uid=0):
    return point_polygon_distance(squadron.centre, base_of(game, uid)) <= R + EPS


def check_clear(game):
    """Every base is on the table and overlaps nothing."""
    m, area = game.ctx.measurements, game.ctx.play_area
    placed = [s.placed(game.ctx.shapes) for s in game.state.ships if not s.destroyed]
    for squadron in game.state.squadrons:
        if not squadron.destroyed:
            x, y = squadron.centre
            assert R - EPS <= min(x, y) and x <= area.width_mm - R + EPS and y <= area.depth_mm - R + EPS
            assert not any(components_overlap(squadron.placed(m), other, EPS) for other in placed)
            placed.append(squadron.placed(m))


# ---- a ship moves over squadrons ----

def test_one_squadron_is_placed_beside_the_ship_by_the_opponent():
    game = flying([(0, TIE, (400.0, 410.0)), (0, TIE, (600.0, 200.0))])
    game.apply(STRAIGHT)
    asked = game.current()
    assert (asked.kind, asked.player, asked.open) == ("place_squadron", 1, True)
    assert dict(asked.context) == {"ship": 0, "squadron": 2}
    assert game.state.squadrons[0].centre == (400.0, 410.0)
    spot = asked.options[0].payload
    game.apply(spot)
    assert game.current() is None
    assert spot_payload(game.state.squadrons[0].centre) == spot and touches(game, game.state.squadrons[0])
    assert events(game, "squadron_placed") == [(2, 0, spot[1:])]
    assert game.state.squadrons[1].centre == (600.0, 200.0)
    check_clear(game)


def test_three_are_placed_one_at_a_time_in_the_order_the_opponent_chooses_whoever_owns_them():
    game = flying([(0, TIE, (385.0, 380.0)), (1, XWING, (385.0, 420.0)), (0, TIE, (420.0, 400.0))])
    asked = answers(game, lambda d: d.options[-1].payload)
    assert kinds(asked) == ["course", "overlapped_squadron", "place_squadron", "overlapped_squadron", "place_squadron",
                            "place_squadron"]  # with one left there is nothing to choose
    assert [d.player for d in asked] == [0, 1, 1, 1, 1, 1]
    choices = [[o.payload for o in d.options] for d in asked if d.kind == "overlapped_squadron"]
    assert choices == [[("squadron", 2), ("squadron", 3), ("squadron", 4)], [("squadron", 2), ("squadron", 3)]]
    assert all(d.context == (("ship", 0),) and not d.open for d in asked if d.kind == "overlapped_squadron")
    assert [uid for uid, *_ in events(game, "squadron_placed")] == [4, 3, 2]
    assert all(touches(game, s) for s in game.state.squadrons)
    check_clear(game)


def test_the_first_player_places_when_the_second_moves():
    game = flying([(1, XWING, (400.0, 410.0))], more=())
    ship = game.state.ships[0]
    ship.owner = 1
    asked = answers(game)
    assert [(d.kind, d.player) for d in asked] == [("course", 1), ("place_squadron", 0)]


@pytest.mark.parametrize("pick", [0, -1])
def test_more_than_fit_beside_a_large_ship_go_beside_those_that_touch_it(pick):
    """In the corner of the table only two sides of it have room."""
    half_length, half_width = shape(LARGE).length_mm / 2, shape(LARGE).width_mm / 2
    end = Pose(half_length + 2.0, half_width + 2.0, math.pi)
    placed = PlacedShip(shape(LARGE), end)
    spots = [(R + 1.0 + 35.0 * i, R + 1.0 + 35.0 * j) for i in range(5) for j in range(4)]
    under = [p for p in spots if components_overlap(PlacedSquadron.at(p, M), placed, EPS)]
    assert len(under) > 10
    game = flying([(i % 2, TIE if i % 2 == 0 else XWING, p) for i, p in enumerate(under)], LARGE, end)
    asked = answers(game, lambda d: d.options[pick].payload)
    assert kinds(asked).count("place_squadron") == len(under) == len(events(game, "squadron_placed"))
    beside = [s for s in game.state.squadrons if touches(game, s)]
    assert 0 < len(beside) < len(under)
    for squadron in game.state.squadrons:
        assert squadron in beside or any(math.dist(squadron.centre, s.centre) <= 2 * R + EPS for s in beside)
    check_clear(game)


def test_a_ship_with_no_room_round_it_or_what_touches_it_still_gets_every_squadron_placed():
    """The corner of the table is full, so the squadron goes to the nearest free place, and only there."""
    apart = 2 * R + 0.5
    end = Pose(35.5 + 1.0, 21.5 + 1.0, math.pi)
    placed = PlacedShip(shape(SMALL), end)
    rows = [(R + 0.1 + apart * i, R + 0.1 + apart * j) for i in range(8) for j in range(6)]
    taken = [p for p in rows if not components_overlap(PlacedSquadron.at(p, M), placed, EPS)]
    under = (36.0, 22.0)
    game = flying([(0, TIE, (800.0, 300.0)), *((1, XWING, p) for p in taken)], end=end)
    game.state.squadrons[0].centre = under
    game.apply(STRAIGHT)
    asked = game.current()
    assert asked.kind == "place_squadron" and asked.options
    with pytest.raises(ValueError, match=f"^{NOT_TOUCHING}$"):
        game.apply(("spot", 700.0, 700.0))
    game.apply(asked.options[0].payload)
    assert game.current() is None
    assert not touches(game, game.state.squadrons[0])
    check_clear(game)


@pytest.mark.parametrize("payload, reason", [
    (("spot", 400.0, 400.0), OVERLAPS_SHIP), (("spot", 500.0, 400.0), NOT_TOUCHING), (DONE, NOT_A_SPOT),
    (("squadron", 2), NOT_A_SPOT),
])
def test_an_illegal_place_is_refused_with_its_reason_and_changes_nothing(payload, reason):
    game = flying([(0, TIE, (400.0, 410.0))])
    game.apply(STRAIGHT)
    pending = game.current()
    with pytest.raises(ValueError, match=f"^{reason}$"):
        game.apply(payload)
    assert game.current() is pending and game.state.squadrons[0].centre == (400.0, 410.0)
    game.apply(("spot", 400.0 + 21.5 + R, 397.0))  # a legal one that is not listed
    assert game.current() is None and game.state.squadrons[0].centre == (400.0 + 21.5 + R, 397.0)


def test_a_ship_that_overlaps_no_squadron_asks_nothing_more():
    beside = 400.0 + 21.5 + R  # touching is not overlapping
    game = flying([(0, TIE, (beside, 400.0))])
    assert kinds(answers(game)) == ["course"]
    assert events(game, "squadron_placed") == [] and game.state.squadrons[0].centre == (beside, 400.0)


def test_a_ship_at_speed_0_over_nothing_asks_nothing_more():
    game = flying([(0, TIE, (400.0 + 21.5 + R, 400.0))], pose=END, speed=0)
    assert kinds(answers(game)) == ["course"] and events(game, "squadron_placed") == []


def test_destroyed_squadrons_are_not_placed():
    game = flying([(0, TIE, (400.0, 410.0))])
    game.state.squadrons[0].destroyed = True
    assert kinds(answers(game)) == ["course"]


def test_overlap_damage_comes_first_then_the_squadrons_then_the_executed_maneuver_and_the_obstacle():
    ahead = before(SMALL, END, 1)
    two = final_pose(PlacedShip(shape(SMALL), ahead), 2, (0, 0), "left", M.tool)
    game = flying([(0, TIE, (400.0, 390.0))], more=[(1, SMALL, Pose(two.x, two.y + 30.0, UP))], pose=ahead, speed=2,
                  obstacles=[(ASTEROID, END)])
    entries, opened = game.ctx.entries_for, {}

    def record(g, ctx, moment, bindings):
        if moment.startswith(("maneuver.executed", "ship.")):
            opened.setdefault(moment, (len(events(game, "squadron_placed")), len(g.ships[0].facedown)))
        return entries(g, ctx, moment, bindings)

    game.ctx = replace(game.ctx, entries_for=record)
    assert kinds(answers(game))[:2] == ["course", "place_squadron"]  # the asteroids' card may ask something after that
    assert game.state.ships[0].pose.y == pytest.approx(END.y)
    card = game.ctx.ruleset.rules.overlap_damage_cards
    assert list(opened.items()) == [("ship.overlaps_ship", (0, card)), ("maneuver.executed", (1, card)),
                                    ("ship.overlaps_obstacle", (1, card))]
    assert [data[1] for data in events(game, "damage_card_dealt") if data[0] == 0][:card + 1] == (
        ["facedown"] * card + ["faceup"])  # the asteroids' card is face up


def test_nothing_is_placed_when_the_overlap_destroys_the_ship():
    ahead = before(SMALL, END, 1)
    two = final_pose(PlacedShip(shape(SMALL), ahead), 2, (0, 0), "left", M.tool)
    game = flying([(0, TIE, (400.0, 390.0))], pose=ahead, speed=2,
                  more=[(0, SMALL, Pose(100.0, 800.0, 0.0)), (1, SMALL, Pose(two.x, two.y + 30.0, UP))])
    ship, deck = game.state.ships[0], game.state.decks[0]
    ship.facedown = [deck.draw.pop() for _ in range(load_ship_card(SMALL).hull - 1)]
    assert kinds(answers(game)) == ["course"]
    assert ship.destroyed and events(game, "squadron_placed") == []
    assert game.state.squadrons[0].centre == (400.0, 390.0)


def test_a_ship_that_leaves_the_table_first_has_its_squadrons_placed():
    end = Pose(400.0, 914.4 - 20.0, UP)
    game = flying([(0, TIE, (400.0, 890.0))], end=end, more=[(0, SMALL, Pose(100.0, 200.0, 0.0)), FAR])
    assert kinds(answers(game)) == ["course", "place_squadron"]
    assert game.state.ships[0].destroyed
    check_clear(game)


def test_an_obstacle_does_nothing_to_a_squadron_placed_on_it():
    game = flying([(0, TIE, (400.0, 410.0))], obstacles=[(STATION, Pose(440.0, 400.0, 0.0))])
    squadron = game.state.squadrons[0]
    squadron.hull = 1
    game.apply(STRAIGHT)
    spot = ("spot", 400.0 + 21.5 + R, 400.0)
    game.apply(spot)
    assert components_overlap(squadron.placed(M), game.state.obstacles[0], EPS)
    assert all(d.prompt != "squadron.overlaps_obstacle" for d in answers(game, lambda d: d.options[-1].payload))
    assert squadron.hull == 1


# ---- a squadron moves onto an obstacle ----

HERE = (400.0, 400.0)
CORNERS = [(0, SMALL, Pose(60.0, 850.0, 0.0)), (1, SMALL, Pose(850.0, 850.0, 0.0))]


def moving(kind, lost=2, centre=HERE):
    """A game in which squadron 2 (hull 5) is about to move, with an obstacle at ``HERE``."""
    game = table_game(CORNERS, [(1, XWING, centre)], MoveSquadron(2), obstacles=[(kind, Pose(*HERE, 0.0))])
    game.state.squadrons[0].hull -= lost
    return game


@pytest.mark.parametrize("centre", [HERE, (300.0, 400.0)], ids=["stays", "arrives"])
def test_a_station_gives_a_squadron_one_hull_once(centre):
    game = moving(STATION, centre=centre)
    squadron = game.state.squadrons[0]
    card = game.ctx.squadron_cards[XWING]
    game.apply(spot_payload(HERE))
    asked = game.current()
    assert (asked.kind, asked.player, asked.prompt) == ("use_effect", 1, "squadron.overlaps_obstacle")
    assert dict(asked.context) == {"owner": 1, "squadron": 2, "obstacle": 0}
    assert len(asked.options) == 2 and asked.options[-1].payload == DONE
    game.apply(asked.options[0].payload)
    assert game.current() is None
    assert squadron.hull == card.hull - 1
    assert events(game, "squadron_recovered") == [(2, 1, card.hull - 1)]


def test_the_station_may_be_declined():
    game = moving(STATION)
    game.apply(spot_payload(HERE))
    game.apply(DONE)
    assert game.current() is None
    assert game.state.squadrons[0].hull == game.ctx.squadron_cards[XWING].hull - 2
    assert events(game, "squadron_recovered") == []


def test_the_station_gives_nothing_above_the_cards_hull():
    game = moving(STATION, lost=0)
    game.apply(spot_payload(HERE))
    assert game.current() is None and events(game, "squadron_recovered") == []


def test_beside_the_station_nothing_is_offered():
    game = moving(STATION, centre=(300.0, 400.0))
    station = load_obstacles()[STATION]
    reach = max((math.hypot(*p) for piece in station.pieces for p in piece), default=0.0)
    away = max(reach, station.radius_mm or 0.0) + R + 1.0
    game.apply(("spot", 400.0 - away, 400.0))
    assert game.current() is None


@pytest.mark.parametrize("kind", [ASTEROID, DEBRIS])
def test_asteroids_and_debris_do_nothing_to_a_squadron(kind):
    game = moving(kind)
    hull = game.state.squadrons[0].hull
    game.apply(spot_payload(HERE))
    assert components_overlap(game.state.squadrons[0].placed(M), game.state.obstacles[0], EPS)
    assert game.current() is None and game.state.squadrons[0].hull == hull


def test_without_the_feature_the_station_has_no_effect_for_squadrons():
    on, off = (load_ruleset("amg-1.6.0", features={"squadrons": switch}).entries for switch in (True, False))
    assert "squadron_obstacle.station" in on and "squadron_obstacle.station" not in off
