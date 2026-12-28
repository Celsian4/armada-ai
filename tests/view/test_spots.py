"""What a spot of the pending decision would do: legal or why not, whom the squadron would engage and could attack.
Asking changes nothing."""

from __future__ import annotations

import json
import math

import pytest

from armada.engine.game import Game
from armada.geometry.primitives import Pose
from armada.rules.engagement import engaged_with
from armada.rules.flow.squadron_activation import MoveSquadron
from armada.rules.flow.squadron_overlap import PlaceSquadron
from armada.rules.spots import (
    LEAVES_NO_ROOM, NOT_A_SPOT, NOT_TOUCHING, OFF_TABLE, OVERLAPS_SHIP, OVERLAPS_SQUADRON, TOO_FAR,
)
from armada.view.spots import NOT_ASKED, preview_spot
from tests.engine.test_random_games import snapshot
from tests.rules.flow.test_squadron_overlap import STRAIGHT
from tests.rules.test_spots import SHIP, R, _one_gap, table, uid_at
from tests.squadrons import SMALL, flying, table_game

TIE, XWING, YWING = "tie-fighter-squadron", "x-wing-squadron", "y-wing-squadron"


def moving(more=(), ships=(SHIP,)):
    """A game in which squadron uid ``len(ships)``, a TIE fighter of player 0 at (200, 600), is asked where it goes."""
    game = table_game(list(ships), [(0, TIE, (200.0, 600.0)), *more])
    game.state.stack = [MoveSquadron(len(ships))]
    return Game.from_state(game.state, game.ctx, auto_single=False)


def told(game, x, y):
    """The preview, checked to be plain JSON and to have changed nothing."""
    before, asked = snapshot(game), game.current()
    out = preview_spot(game, x, y)
    assert snapshot(game) == before and game.current() == asked
    assert json.loads(json.dumps(out)) == out
    assert set(out) == {"legal", "reason", "engages", "attacks"}
    if not out["legal"]:
        assert out["reason"] and out["engages"] == [] and out["attacks"] == []
    return out


@pytest.mark.parametrize("spot, reason", [
    ((R - 1.0, 600.0), OFF_TABLE), ((200.0, 100.0), TOO_FAR), ((400.0, 400.0), OVERLAPS_SHIP),
    ((250.0, 601.0), OVERLAPS_SQUADRON),
])
def test_a_move_that_is_not_legal_says_why(spot, reason):
    ship = (0, SMALL, Pose(400.0, 400.0, 0.0))
    game = moving([(1, XWING, (250.0, 600.0))], [ship])
    if reason == OVERLAPS_SHIP:  # within its reach
        game.state.ships[0].pose = Pose(300.0, 600.0, 0.0)
        spot = (300.0, 610.0)
    assert told(game, *map(float, spot))["reason"] == reason


@pytest.mark.parametrize("x, y", [(math.nan, 1.0), (1.0, math.inf), (True, 1.0), ("1", 1.0), (None, None), ([1.0], 2.0),
                                  (400, 600.0)])
def test_what_is_no_spot_is_told_so(x, y):
    """Only floats: whoever has a browser's numbers makes them so (the room does)."""
    assert preview_spot(moving(), x, y) == {"legal": False, "reason": NOT_A_SPOT, "engages": [], "attacks": []}


def test_a_placement_that_is_not_legal_says_why():
    game = flying([(0, TIE, (400.0, 410.0))])
    game.apply(STRAIGHT)
    assert told(game, 500.0, 400.0)["reason"] == NOT_TOUCHING
    assert told(game, 400.0, 400.0)["reason"] == OVERLAPS_SHIP


def test_a_place_that_shuts_another_out_is_told_so():
    fixed, start, y = _one_gap(3 * R)
    g, ctx = table([SHIP], [(1, centre) for centre in fixed], over=[(0, (400.0, 400.0)), (0, (410.0, 400.0))])
    me, other = uid_at(g, (400.0, 400.0)), uid_at(g, (410.0, 400.0))
    g.stack = [PlaceSquadron(0, me, (me, other))]
    game = Game.from_state(g, ctx, auto_single=False)
    assert told(game, start + 1.5 * R, y)["reason"] == LEAVES_NO_ROOM
    assert told(game, start, y)["legal"]


def test_a_spot_that_engages_one_and_could_attack_a_ship():
    """Beside an enemy ship, with an enemy squadron near that does not hold it there (Heavy)."""
    enemy = (1, SMALL, Pose(330.0, 600.0, 0.0))
    game = moving([(1, YWING, (250.0, 660.0))], [enemy])
    uid, other = 1, 2
    assert told(game, 200.0, 600.0)["legal"]
    spot = (270.0, 600.0)
    out = told(game, *spot)
    assert out["legal"] and out["reason"] is None and out["engages"] == [other]
    assert out["attacks"] == [0, other]
    # and it is what comes true
    game.apply(("spot", *spot))
    assert list(engaged_with(game.state, game.ctx, uid)) == [other]


def test_a_spot_far_from_everyone_engages_nobody():
    assert told(moving(), 210.0, 600.0) == {"legal": True, "reason": None, "engages": [], "attacks": []}


def test_squadrons_that_wait_to_be_placed_are_no_ones_opponents():
    """They are under the ship, off the table: the one being placed is not engaged with them."""
    game = flying([(0, TIE, (400.0, 425.0)), (1, XWING, (400.0, 385.0))])
    game.apply(STRAIGHT)
    game.apply(("squadron", 2))
    out = told(game, 400.0 + 21.5 + R, 400.0)
    assert out["legal"] and out["engages"] == []
    # the next one is told of the one that was placed
    game.apply(("spot", 400.0 + 21.5 + R, 400.0))
    assert told(game, 400.0 + 21.5 + R, 400.0 + 2 * R)["engages"] == [2]


def test_a_base_that_exactly_touches_is_legal():
    game = moving([(1, XWING, (300.0, 600.0))])
    assert told(game, 300.0 - 2 * R, 600.0)["legal"]
    game = flying([(0, TIE, (400.0, 410.0))])
    game.apply(STRAIGHT)
    assert told(game, 400.0 + 21.5 + R, 400.0)["legal"]


def test_nothing_is_asked():
    game = flying([])
    assert preview_spot(game, 400.0, 400.0) == {"legal": False, "reason": NOT_ASKED, "engages": [], "attacks": []}
    over = moving()
    over.state.stack = []
    assert preview_spot(Game.from_state(over.state, over.ctx, auto_single=False), 1.0, 1.0)["reason"] == NOT_ASKED
