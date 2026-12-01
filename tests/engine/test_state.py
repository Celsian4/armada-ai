import copy
import random

from armada.engine.state import DeckState, GameState, PlayerState, ShipState
from armada.geometry.primitives import Pose

from .conftest import CARD_ID


def make_ship(uid=1, owner=0, pose=Pose(0.0, 0.0, 0.0)):
    return ShipState(
        uid=uid, owner=owner, card_id=CARD_ID, pose=pose, speed=2,
        shields={"front": 3, "rear": 1}, tokens=[("defense", "ready")],
        dials=["navigate", "repair"], revealed_dial=None, command_tokens=["squadron"],
        faceup=["a"], facedown=["b"], resolved_commands=[], activated=False, destroyed=False,
    )


def make_state():
    return GameState(
        ruleset_id="test", round=1, phase="command", first_player=0, turn_player=0,
        players=[PlayerState(0, 0, 1, False), PlayerState(1, 0, 1, False)],
        ships=[make_ship(1, 0), make_ship(2, 1)], obstacles=(),
        decks=[DeckState(["x", "y", "z"], [], []), DeckState(["p"], [], [])],
        deck_of_player=(0, 1), stack=["step"], rng=random.Random(7),
        history=["h"], events=["e"], bindings={"k": 1},
    )


def snapshot(s):
    return copy.deepcopy((s.ships, s.players, s.decks, s.stack, s.rng.getstate(), s.history, s.events, s.bindings))


def test_clone_equal():
    s = make_state()
    c = s.clone()
    assert c is not s
    assert c.ships == s.ships and c.players == s.players and c.decks == s.decks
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
