"""Ships placed by hand near a table edge, for tests of the table safety check and of the seats that use it."""

from __future__ import annotations

import math

from armada.bots.table_safety import has_moved
from armada.engine.setup import new_game
from armada.geometry.maneuver import final_pose
from armada.geometry.overlap import inside_play_area
from armada.geometry.primitives import Pose
from armada.geometry.shapes import PlacedShip
from armada.rules.flow.activation import DIAL, NOT_NOW, ActivateShip
from armada.scenarios.scenario import load_scenario
from tests.bots.conftest import SCENARIO, advance_past_move

NAV, OTHER = "navigate", "repair"


def alone(g):
    """The Victory (uid 0) alone in the open and the other ships out of its way in a corner."""
    for s in g.state.ships[1:]:
        shape = g.ctx.shapes[s.card_id]
        s.pose = Pose(shape.length_mm, shape.length_mm, 0.0)
    return g


def ship_of(g):
    return g.state.ships[0]


def top_speed(g):
    return max(g.ctx.cards[ship_of(g).card_id].speed_chart)


def last_rounds(g, n):
    """Leave ``n`` rounds, the current one included."""
    g.state.round = g.ctx.ruleset.rules.rounds - n + 1


def travel(g, speed):
    """How far a straight move at ``speed`` takes the ship."""
    at = PlacedShip(g.ctx.shapes[ship_of(g).card_id], Pose(0.0, 0.0, 0.0))
    return final_pose(at, speed, (0,) * speed, "left", g.ctx.measurements.tool).x


def face_edge(g, room, speed):
    """Point the ship straight at the right table edge, its front ``room`` mm from it."""
    ship, area = ship_of(g), g.ctx.play_area
    ship.pose = Pose(area.width_mm - g.ctx.shapes[ship.card_id].length_mm / 2 - room, area.depth_mm / 2, 0.0)
    ship.speed = speed


def on_table(g, pose):
    placed = PlacedShip(g.ctx.shapes[ship_of(g).card_id], pose)
    return inside_play_area(placed, g.ctx.play_area, g.ctx.measurements.epsilon_mm)


def activate(g, dial, kind, *answers):
    """Start the ship's activation with ``dial`` on top, give ``answers`` to its navigate decisions in order (another
    command's dial is kept and never resolved), and return the pending decision, which must be a ``kind``."""
    ship = ship_of(g)
    ship.dials.insert(0, dial)
    g.state.stack[:] = [ActivateShip(ship.uid)]
    g._pending = None
    left = list(answers)
    while (d := g.current()).kind != kind or left or (d.kind == "use_command" and d.prompt != NAV):
        if d.kind in ("dial_or_token", "use_command") and d.prompt != NAV:
            g.apply(DIAL if d.kind == "dial_or_token" else NOT_NOW)
        else:
            g.apply(left.pop(0))
    assert not has_moved(g, ship)
    return d


# ---- positions for the seats: each returns the game and the course decision pending in it ----

def _at_the_edge(ruleset, rounds):
    g = new_game(ruleset, load_scenario(SCENARIO), 0)
    g.current()
    g.state.obstacles = ()
    last_rounds(alone(g), rounds)
    return g


ONE_COURSE, SOME_COURSES = 1.5, 1.7  # room to the edge, in straight moves, that leaves one safe course or several


def near_the_edge(ruleset, room):
    """Two rounds left, heading slantwise for the edge, no navigate to come: every course ends this round on the
    table, but after some of them every course of the next round leaves it."""
    g = _at_the_edge(ruleset, 2)
    face_edge(g, room * travel(g, 1), 1)
    ship_of(g).pose = ship_of(g).pose._replace(heading=math.pi / 4)
    ship_of(g).dials = [OTHER]
    return g, activate(g, OTHER, "course")


def no_way_out(ruleset):
    """The last round, at top speed with its front at the edge: every course leaves the table."""
    g = _at_the_edge(ruleset, 1)
    face_edge(g, 0.0, top_speed(g))
    return g, activate(g, OTHER, "course")


def leaves_the_table(g, payload):
    """Whether the ship of ``near_the_edge`` is off the table a round after answering ``payload``, whatever it does."""
    g = g.clone()
    g.apply(payload)
    advance_past_move(g, ship_of(g).uid)
    assert not ship_of(g).destroyed
    g.state.round += 1
    ship_of(g).activated = False
    lost = []
    for option in activate(g, ship_of(g).dials.pop(0), "course").options:
        after = g.clone()
        after.apply(option.payload)
        advance_past_move(after, ship_of(after).uid)
        lost.append(ship_of(after).destroyed)
    return all(lost)
