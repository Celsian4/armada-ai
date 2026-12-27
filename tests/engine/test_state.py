import copy
import random

from armada.data.config import load_measurements
from armada.engine.state import DeckState, GameState, PlayerState, ShipState, SquadronState
from armada.geometry.primitives import Pose

from .conftest import CARD_ID


def make_ship(uid=1, owner=0, pose=Pose(0.0, 0.0, 0.0)):
    return ShipState(
        uid=uid, owner=owner, card_id=CARD_ID, pose=pose, speed=2,
        shields={"front": 3, "rear": 1}, tokens=[("defense", "ready")],
        dials=["navigate", "repair"], revealed_dial=None, command_tokens=["squadron"],
        faceup=["a"], facedown=["b"], resolved_commands=[], activated=False, destroyed=False,
        raid_tokens=["repair"],
    )


def make_squadron(uid=3, owner=0, centre=(10.0, 20.0)):
    return SquadronState(uid=uid, owner=owner, card_id="x-wing-squadron", centre=centre, hull=5,
                         tokens=[("brace", "ready")])


def make_state():
    return GameState(
        ruleset_id="test", round=1, phase="command", first_player=0, turn_player=0,
        players=[PlayerState(0, 0, 1, False), PlayerState(1, 0, 1, False)],
        ships=[make_ship(1, 0), make_ship(2, 1)], obstacles=(),
        decks=[DeckState(["x", "y", "z"], [], []), DeckState(["p"], [], [])],
        deck_of_player=(0, 1), stack=["step"], rng=random.Random(7),
        history=["h"], events=["e"], bindings={"k": 1},
        squadrons=[make_squadron(3, 0), make_squadron(4, 1)],
    )


def snapshot(s):
    return copy.deepcopy((s.ships, s.squadrons, s.players, s.decks, s.stack, s.rng.getstate(), s.history, s.events,
                          s.bindings))


def test_clone_equal():
    s = make_state()
    c = s.clone()
    assert c is not s
    assert c.squadrons == s.squadrons and c.ships == s.ships and c.players == s.players and c.decks == s.decks
    assert c.stack == s.stack and c.history == s.history and c.bindings == s.bindings
    assert c.obstacles is s.obstacles
    assert c.rng.getstate() == s.rng.getstate()
    assert c.rng.random() == s.rng.random()


def test_clone_independent():
    s = make_state()
    before = snapshot(s)
    c = s.clone()
    c.ships[0].shields["front"] = 0
    c.ships[0].tokens.append(("x", "ready"))
    c.ships[0].dials.pop()
    c.ships[0].command_tokens.clear()
    c.ships[0].faceup.append("q")
    c.ships[0].raid_tokens.append("navigate")
    c.squadrons[0].hull -= 1
    c.squadrons[0].centre = (0.0, 0.0)
    c.squadrons[0].tokens[0] = ("brace", "exhausted")
    c.squadrons[1].activated = c.squadrons[1].destroyed = True
    c.squadrons.pop()
    c.decks[0].draw.pop(0)
    c.decks[0].discard_faceup.append("y")
    c.players[0].score = 99
    c.stack.append("step2")
    c.history.append("h2")
    c.events.append("e2")
    c.bindings["j"] = 2
    c.rng.random()
    assert snapshot(s) == before
    s2 = make_state()
    assert s.rng.random() == s2.rng.random()


def test_placed_cached_per_pose(shapes):
    ship = make_ship()
    a = ship.placed(shapes)
    assert ship.placed(shapes) is a
    same = make_ship(uid=9, pose=Pose(0.0, 0.0, 0.0))
    assert same.placed(shapes) is a
    moved = make_ship(pose=Pose(10.0, 0.0, 0.5))
    b = moved.placed(shapes)
    assert b is not a and b.pose == Pose(10.0, 0.0, 0.5)


def test_a_squadron_starts_neither_activated_nor_destroyed():
    squadron = make_squadron()
    assert (squadron.activated, squadron.destroyed) == (False, False)
    assert squadron.clone() == squadron and squadron.clone() is not squadron


def test_a_squadrons_place_is_cached_per_centre():
    m = load_measurements()
    squadron = make_squadron()
    a = squadron.placed(m)
    assert (a.centre, a.radius, a.clip_sides) == (
        squadron.centre, m.squadron_base.radius_mm, m.squadron_base.clip_polygon_sides)
    assert squadron.placed(m) is a and make_squadron(uid=9).placed(m) is a
    squadron.centre = (11.0, 20.0)
    assert squadron.placed(m).centre == (11.0, 20.0)
