"""Who engages whom: distance 1 with nothing between the centres. And that a remembered answer is never a stale one."""

from __future__ import annotations

import math
import random

import pytest

from armada.data.config import load_obstacles
from armada.engine.observation import determinize_from
from armada.engine.setup import new_game
from armada.geometry.primitives import Pose
from armada.geometry.shapes import Obstacle
from armada.rules import spots
from armada.rules.engagement import clear_engagement_cache, engaged_with, held
from tests.rules.test_spots import BANDS, EPS, R, SMALL, table, uid_at
from tests.squadrons import squadron_scenario

HERE = (300.0, 300.0)
END = 2 * R + BANDS[0]  # how far apart the centres are at the end of distance 1
CORNERS = ((0, SMALL, Pose(60.0, 60.0, 0.0)), (1, SMALL, Pose(850.0, 850.0, 0.0)))  # ships in nobody's way


@pytest.fixture(autouse=True)
def _nothing_remembered():
    clear_engagement_cache()


def pair(centre, owner=1):
    """A squadron of player 0 at ``HERE`` and one of ``owner`` at ``centre``: the state, context and their uids."""
    g, ctx = table(CORNERS, [(0, HERE), (owner, centre)])
    return g, ctx, uid_at(g, HERE), uid_at(g, centre)


@pytest.mark.parametrize("angle", [0.0, 0.7, 2.0])
def test_the_end_of_distance_1_still_engages_and_just_beyond_does_not(angle):
    def at(far):
        return HERE[0] + far * math.cos(angle), HERE[1] + far * math.sin(angle)

    g, ctx, me, enemy = pair(at(END))
    assert engaged_with(g, ctx, me) == (enemy,) and engaged_with(g, ctx, enemy) == (me,)
    assert held(g, ctx, me) and held(g, ctx, enemy)
    g.squadrons[1].centre = at(END + 0.001)
    assert engaged_with(g, ctx, me) == engaged_with(g, ctx, enemy) == ()
    assert not held(g, ctx, me) and not held(g, ctx, enemy)


def test_ships_and_friends_never_engage():
    g, ctx, me, friend = pair((HERE[0] + 2 * R, HERE[1]), owner=0)
    g.ships[1].pose = Pose(HERE[0], HERE[1] + 60.0, 0.0)  # an enemy ship, close by
    assert engaged_with(g, ctx, me) == engaged_with(g, ctx, friend) == ()


def test_a_ship_between_the_centres_prevents_it_until_it_is_destroyed():
    g, ctx = table([(0, SMALL, Pose(400.0, 400.0, 0.0))], [(0, (400.0, 340.0)), (1, (400.0, 450.0))])
    assert math.dist((400.0, 340.0), (400.0, 450.0)) < END
    assert engaged_with(g, ctx, 1) == engaged_with(g, ctx, 2) == ()
    g.ships[0].destroyed = True
    assert engaged_with(g, ctx, 1) == (2,) and engaged_with(g, ctx, 2) == (1,)


@pytest.mark.parametrize("kind", sorted(load_obstacles()))
def test_an_obstacle_between_the_centres_prevents_it(kind):
    g, ctx, me, enemy = pair((HERE[0] + END, HERE[1]))
    assert engaged_with(g, ctx, me) == (enemy,)
    g.obstacles = (Obstacle.place(load_obstacles()[kind], Pose(HERE[0] + END / 2, HERE[1], 0.0)),)
    assert engaged_with(g, ctx, me) == engaged_with(g, ctx, enemy) == ()


def test_a_squadron_between_the_centres_does_not():
    g, ctx = table(CORNERS, [(0, HERE), (0, (HERE[0] + 2 * R, HERE[1])), (1, (HERE[0] + 4 * R, HERE[1]))])
    assert engaged_with(g, ctx, 2) == (4,) and engaged_with(g, ctx, 4) == (2, 3)  # by uid


def test_a_destroyed_squadron_engages_nobody():
    g, ctx, me, enemy = pair((HERE[0] + 2 * R, HERE[1]))
    g.squadrons[1].destroyed = True
    assert engaged_with(g, ctx, me) == engaged_with(g, ctx, enemy) == ()


def test_only_a_squadron_can_be_asked_about():
    g, ctx, *_ = pair((HERE[0] + 2 * R, HERE[1]))
    with pytest.raises(ValueError, match="no squadron with uid 0"):
        engaged_with(g, ctx, 0)


# ---- a remembered answer ----

def test_a_position_reached_again_is_answered_as_before():
    """Move, ask, move back, ask: of the squadron, its enemy and the ship between them."""
    g, ctx = table([(0, SMALL, Pose(400.0, 600.0, 0.0))], [(0, (400.0, 340.0)), (1, (400.0, 450.0))])
    me, enemy, ship = *g.squadrons, g.ships[0]
    for _ in range(2):
        assert engaged_with(g, ctx, 1) == (2,)
        for moved, field, away in ((me, "centre", (100.0, 100.0)), (enemy, "centre", (700.0, 700.0)),
                                   (ship, "pose", Pose(400.0, 395.0, 0.0))):
            before = getattr(moved, field)
            setattr(moved, field, away)
            assert engaged_with(g, ctx, 1) == engaged_with(g, ctx, 2) == ()
            setattr(moved, field, before)
            assert engaged_with(g, ctx, 1) == (2,) and engaged_with(g, ctx, 2) == (1,)


def test_a_clone_and_a_determinized_copy_are_answered_for_their_own_position():
    game = new_game("amg-1.6.0", squadron_scenario(), 1)
    game.current()
    mine, theirs = game.state.squadrons[0], game.state.squadrons[-1]
    theirs.centre = (mine.centre[0], mine.centre[1] + 2 * R)
    assert engaged_with(game.state, game.ctx, mine.uid) == (theirs.uid,)
    copies = [game.clone(), *(determinize_from(game, player, random.Random(1)) for player in (0, 1))]
    for copy in copies:
        assert engaged_with(copy.state, copy.ctx, mine.uid) == (theirs.uid,)
        copy.state.squadrons[0].centre = (100.0, 500.0)
        assert engaged_with(copy.state, copy.ctx, mine.uid) == ()
        assert engaged_with(game.state, game.ctx, mine.uid) == (theirs.uid,)


def test_random_positions_are_answered_the_same_with_nothing_remembered():
    pick = random.Random(3)
    g, ctx = table([(0, SMALL, Pose(400.0, 400.0, 0.3))],
                   [(i % 2, (40.0 + 45 * i, 40.0)) for i in range(8)])
    spots_seen = [(pick.uniform(300, 500), pick.uniform(300, 500)) for _ in range(6)]
    engaged = 0
    for _ in range(200):
        pick.choice(g.squadrons).centre = pick.choice(spots_seen)
        warm = [engaged_with(g, ctx, s.uid) for s in g.squadrons]
        clear_engagement_cache()
        assert warm == [engaged_with(g, ctx, s.uid) for s in g.squadrons]
        engaged += any(warm)
    assert engaged > 20


@pytest.mark.parametrize("beyond", [-EPS / 2, 0.0, EPS / 2, 2 * EPS])
def test_the_suggested_spots_mean_the_same_by_engaging(beyond):
    """At the very end of distance 1, where two definitions would drift apart."""
    g, ctx, me, enemy = pair((HERE[0] + END + beyond, HERE[1]))
    suggests = spots._Moves(g, ctx, me, 0.0).engages(HERE, g.squadrons[1])
    assert suggests == (engaged_with(g, ctx, me) == (enemy,)) == (beyond < EPS)
