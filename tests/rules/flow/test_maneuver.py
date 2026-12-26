"""Maneuver: determine course, move, ship overlaps, obstacles and the play area (spec 8.4, 18; RRG Maneuver Tool,
Ship Movement, Overlapping, Obstacles, Play Area), driven through Game.

Every built-in flow module runs for real. Ships use the core ships' geometry and obstacles the obstacle data; the
geometry measurements are placeholders, so each test builds positions that make its overlaps unambiguous and
checks them with the geometry module first. Expected numbers come from the card, ruleset and obstacle data.
"""

import math
import random
from dataclasses import replace

import pytest

from armada.data.cards import load_ship_card
from armada.data.config import PlayArea, load_measurements, load_obstacles
from armada.engine.setup import new_game
from armada.engine.steps import Chance, Decision
from armada.geometry.maneuver import final_pose, legal_clicks, tool_overlaps_final
from armada.geometry.overlap import components_overlap, inside_play_area
from armada.geometry.primitives import Pose
from armada.geometry.ranges import component_distance
from armada.geometry.shapes import PlacedShip
from armada.rules.compiler import load_ruleset
from armada.rules.entries import entries_for
from armada.rules.flow import maneuver
from armada.rules.flow.end import OVER, result
from armada.scenarios import Scenario, ShipPlacement
from armada.scenarios.scenario import load_scenario
from tests.rules.flow.test_phases import BASE, CR90, NEBULON, VICTORY, _find

UP, DOWN = math.pi / 2, -math.pi / 2
X, Y = 300.0, 200.0  # the moving ship's start (player 0, uid 0, facing +y)
FAR = Pose(800.0, 800.0, DOWN)  # somewhere out of the way for a ship that must exist
NONE, DONE = ("none",), ("done",)
SIDES = ("left", "right")
MID_GAME_ANSWERS = 60  # answers that take a core_learn game to its middle (a whole game is about 115 decisions)
QUIET = "concentrate_fire"  # a dial that never asks during a maneuver with no attack


# ---- building games ----

def place(card_id, pose, speed=None):
    return ShipPlacement(card_id, pose, min(load_ship_card(card_id).speed_chart) if speed is None else speed)


def start(fleet0, fleet1, obstacles=(), dials=None, tokens=None, seed=1, ruleset=BASE):
    """A game at the first activate_ship decision. Ship ``uid``'s dials (top first) are ``dials[uid]`` (default:
    a dial that never asks during the maneuver) and its command tokens ``tokens[uid]``."""
    s = Scenario(BASE, PlayArea.from_preset(load_measurements(), "core"), (tuple(fleet0), tuple(fleet1)),
                 tuple(obstacles), 0)
    g = new_game(ruleset, s, seed, auto_single=False)
    dials = dials or {}
    while isinstance(p := g.current(), Decision) and p.kind == "set_dial":
        uid = dict(p.context)["ship"]
        n, plan = len(_find(g.state, uid).dials), dials.get(uid, ())
        g.apply(plan[n] if n < len(plan) else QUIET)
    for uid, held in (tokens or {}).items():
        _find(g.state, uid).command_tokens = list(held)
    return g


def to_maneuver(g, uid=0):
    """Activate ship ``uid``, keep its dial and decline every attack: the next decision is the maneuver's."""
    answer(g, "activate_ship", ("ship", uid))
    answer(g, "dial_or_token", "dial")
    while isinstance(p := g.current(), Decision) and p.kind == "attack_zone":
        g.apply(NONE)


def ask(g, kind):
    p = g.current()
    assert isinstance(p, Decision) and p.kind == kind, p
    return p


def payloads(p):
    return tuple(o.payload for o in p.options)


def answer(g, kind, payload):
    ask(g, kind)
    g.apply(payload)


def course(clicks, side):
    return ("course", tuple(clicks), side)


def steer(g, clicks, side):
    """Answer the course decision and run on to the next decision (or the end of the game)."""
    answer(g, "course", course(clicks, side))
    return g.current()


# ---- geometry ----

def m():
    return load_measurements()


def placed(g, card_id, pose):
    return PlacedShip(g.ctx.shapes[card_id], pose)


def destination(g, uid, speed, clicks, side):
    s = _find(g.state, uid)
    return final_pose(s.placed(g.ctx.shapes), speed, tuple(clicks), side, m().tool)


def ahead(pose, mm, sideways=0.0):
    """The pose ``mm`` ahead of ``pose`` (and ``sideways`` to its left), same heading."""
    c, s = math.cos(pose.heading), math.sin(pose.heading)
    return Pose(pose.x + mm * c - sideways * s, pose.y + mm * s + sideways * c, pose.heading)


def overlaps(a, b):
    return components_overlap(a, b, m().epsilon_mm)


def chart(card_id):
    return load_ship_card(card_id).speed_chart


def expected_courses(g, uid, speed_chart, speed):
    """The course options the rules allow: the chart's clicks on either side, minus sides overlapping the tool."""
    s = _find(g.state, uid).placed(g.ctx.shapes)
    eps = m().epsilon_mm
    return tuple(course(c, side) for c in legal_clicks(speed_chart, speed) for side in SIDES
                 if not tool_overlaps_final(s, speed, c, side, m().tool, eps))


def entry_arg(g, entry_id, block, arg):
    """A block argument of a ruleset entry, such as the damage an obstacle deals."""
    calls = g.ctx.ruleset.entries[entry_id].steps
    return next(c.args.get(arg) for c in calls if c.name == block)


# ---- determine course ----

def test_course_options_match_yaw_chart():
    speed = max(chart(CR90))
    g = start([place(CR90, Pose(X, Y, UP), speed)], [place(CR90, FAR)])
    to_maneuver(g)
    p = ask(g, "course")
    assert p.player == 0
    assert payloads(p) == expected_courses(g, 0, chart(CR90), speed)
    clicks = {c for _, c, _ in payloads(p)}
    assert clicks == set(legal_clicks(chart(CR90), speed))  # one side always fits at this speed and pose


def test_side_overlapping_tool_removed():
    speed = min(chart(CR90))
    g = start([place(CR90, Pose(X, Y, UP), speed)], [place(CR90, FAR)])
    to_maneuver(g)
    p = ask(g, "course")
    s = _find(g.state, 0).placed(g.ctx.shapes)
    hard = legal_clicks(chart(CR90), speed)[-1]  # the hardest turn: the ship ends over the tool on one side
    over = [side for side in SIDES if tool_overlaps_final(s, speed, hard, side, m().tool, m().epsilon_mm)]
    assert len(over) == 1
    assert course(hard, over[0]) not in payloads(p)
    assert course(hard, next(x for x in SIDES if x not in over)) in payloads(p)


def test_course_with_both_sides_overlapping_the_tool_is_dropped(monkeypatch):
    """Spec 8.4 / 18: a course whose both sides overlap the tool is illegal."""
    speed = min(chart(CR90))
    straight = (0,) * speed
    real = maneuver.tool_overlaps_final
    monkeypatch.setattr(maneuver, "tool_overlaps_final",
                        lambda placed, sp, clicks, side, tool, eps: clicks == straight or real(placed, sp, clicks,
                                                                                               side, tool, eps))
    g = start([place(CR90, Pose(X, Y, UP), speed)], [place(CR90, FAR)])
    to_maneuver(g)
    p = ask(g, "course")
    assert not any(c == straight for _, c, _ in payloads(p))
    assert payloads(p) == tuple(o for o in expected_courses(g, 0, chart(CR90), speed) if o[1] != straight)


def test_no_legal_course_offers_every_course_ignoring_the_tool(monkeypatch):
    """Review Focus 2: when every side of every course overlaps the tool, every course is offered anyway."""
    monkeypatch.setattr(maneuver, "tool_overlaps_final", lambda *args: True)
    speed = min(chart(CR90))
    g = start([place(CR90, Pose(X, Y, UP), speed)], [place(CR90, FAR)])
    to_maneuver(g)
    p = ask(g, "course")
    assert payloads(p) == tuple(course(c, side) for c in legal_clicks(chart(CR90), speed) for side in SIDES)


def test_speed_zero_has_one_course_that_does_not_move():
    g = start([place(CR90, Pose(X, Y, UP))], [place(CR90, FAR)])
    _find(g.state, 0).speed = g.ctx.ruleset.rules.min_speed
    to_maneuver(g)
    p = ask(g, "course")
    assert payloads(p) == (course((), None),)
    steer(g, (), None)
    assert _find(g.state, 0).pose == Pose(X, Y, UP)
    assert ask(g, "activate_ship").player == 1


def test_navigate_dial_adds_one_yaw():
    speed = 2
    assert speed in chart(CR90)
    g = start([place(CR90, Pose(X, Y, UP), speed)], [place(CR90, FAR)], dials={0: ("navigate",)})
    to_maneuver(g)
    answer(g, "use_command", "dial")
    p = ask(g, "change_speed")
    assert speed in payloads(p)
    g.apply(speed)
    p = ask(g, "add_yaw")
    assert payloads(p) == tuple(("joint", j) for j in range(speed)) + (NONE,)
    joint = 0
    g.apply(("joint", joint))
    extra = dict(chart(CR90))
    extra[speed] = tuple(n + (j == joint) for j, n in enumerate(chart(CR90)[speed]))
    p = ask(g, "course")
    assert payloads(p) == expected_courses(g, 0, extra, speed)
    turned = tuple(n + (j == joint) for j, n in enumerate(chart(CR90)[speed]))
    assert any(c == turned for _, c, _ in payloads(p))  # a click beyond the chart at that joint
    side = next(o[2] for o in payloads(p) if o[1] == turned)
    end = destination(g, 0, speed, turned, side)
    steer(g, turned, side)
    assert _find(g.state, 0).pose == end
    assert ("added_yaw", 0) not in g.state.bindings  # the activation's yaw is forgotten when it ends


def test_navigate_none_keeps_the_chart():
    speed = 2
    g = start([place(CR90, Pose(X, Y, UP), speed)], [place(CR90, FAR)], dials={0: ("navigate",)})
    to_maneuver(g)
    answer(g, "use_command", "dial")
    answer(g, "change_speed", speed)
    answer(g, "add_yaw", NONE)
    assert payloads(ask(g, "course")) == expected_courses(g, 0, chart(CR90), speed)


def test_navigate_both_changes_speed_by_two():
    low = min(chart(CR90))
    high = low + 2
    assert high <= max(chart(CR90))
    g = start([place(CR90, Pose(X, Y, UP), low)], [place(CR90, FAR)], dials={0: ("navigate",)},
              tokens={0: ("navigate",)})
    to_maneuver(g)
    answer(g, "use_command", "both")
    p = ask(g, "change_speed")  # the dial's change
    assert max(payloads(p)) == low + 1
    g.apply(low + 1)
    p = ask(g, "change_speed")  # the token's change
    assert max(payloads(p)) == high
    g.apply(high)
    answer(g, "add_yaw", NONE)
    assert payloads(ask(g, "course")) == expected_courses(g, 0, chart(CR90), high)
    assert _find(g.state, 0).speed == high


def test_change_speed_never_above_the_charts_top_speed():
    top = max(chart(CR90))
    g = start([place(CR90, Pose(X, Y, UP), top)], [place(CR90, FAR)], dials={0: ("navigate",)})
    to_maneuver(g)
    answer(g, "use_command", "dial")
    assert max(payloads(ask(g, "change_speed"))) == top


# ---- moving and overlapping ships ----

def blocked_start(speed=2, *, others, dials=None):
    """Player 0's CR90 (uid 0) at ``speed`` and the CR90s of player 1 (uids 1..), each placed at an offset
    (ahead, sideways) from player 0's straight final pose at that speed."""
    probe = start([place(CR90, Pose(X, Y, UP), speed)], [place(CR90, FAR)])
    end = destination(probe, 0, speed, (0,) * speed, "left")
    fleet1 = [place(CR90, ahead(end, a, b)) for a, b in others]
    return start([place(CR90, Pose(X, Y, UP), speed)], fleet1, dials=dials), end


def test_overlap_reduces_speed_and_deals_two_cards():
    speed = 2
    length = load_measurements().bases[load_ship_card(CR90).size].length_mm
    g, end = blocked_start(speed, others=[(length * 0.75, 0.0)])
    straight = (0,) * speed
    mover, other = _find(g.state, 0), _find(g.state, 1)
    reduced = destination(g, 0, speed - 1, straight[:speed - 1], "left")
    assert overlaps(placed(g, CR90, end), other.placed(g.ctx.shapes))
    assert not overlaps(placed(g, CR90, reduced), other.placed(g.ctx.shapes))
    deck = g.state.decks[g.state.deck_of_player[0]]
    before = len(deck.draw)
    to_maneuver(g)
    steer(g, straight, "left")
    p = g.current()
    n = g.ctx.ruleset.rules.overlap_damage_cards
    assert mover.pose == reduced
    assert mover.speed == speed  # the dial's speed is unchanged: only the movement was reduced
    assert (len(mover.facedown), len(mover.faceup)) == (n, 0)
    assert (len(other.facedown), len(other.faceup)) == (n, 0)
    assert len(deck.draw) == before - 2 * n
    assert isinstance(p, Decision) and p.kind == "activate_ship"


def test_overlap_down_to_speed_zero_stays_put():
    speed = 2
    probe = start([place(CR90, Pose(X, Y, UP), speed)], [place(CR90, FAR)])
    first = destination(probe, 0, 1, (0,), "left")
    g = start([place(CR90, Pose(X, Y, UP), speed)], [place(CR90, first)])
    assert overlaps(placed(g, CR90, destination(g, 0, speed, (0, 0), "left")), _find(g.state, 1).placed(g.ctx.shapes))
    to_maneuver(g)
    steer(g, (0, 0), "left")
    assert _find(g.state, 0).pose == Pose(X, Y, UP)
    n = g.ctx.ruleset.rules.overlap_damage_cards
    assert len(_find(g.state, 0).facedown) == len(_find(g.state, 1).facedown) == n


def test_overlap_closest_ship_takes_the_card():
    length = load_measurements().bases[load_ship_card(CR90).size].length_mm
    width = load_measurements().bases[load_ship_card(CR90).size].width_mm
    g, end = blocked_start(others=[(length * 0.85, width * 0.9), (length * 0.7, -width * 0.9)])
    a, b = _find(g.state, 1), _find(g.state, 2)
    assert not overlaps(a.placed(g.ctx.shapes), b.placed(g.ctx.shapes))
    assert all(overlaps(placed(g, CR90, end), s.placed(g.ctx.shapes)) for s in (a, b))
    to_maneuver(g)
    steer(g, (0, 0), "left")
    mover = _find(g.state, 0).placed(g.ctx.shapes)
    assert component_distance(mover, b.placed(g.ctx.shapes)) < component_distance(mover, a.placed(g.ctx.shapes))
    n = g.ctx.ruleset.rules.overlap_damage_cards
    assert (len(a.facedown), len(b.facedown)) == (0, n)
    assert ask(g, "activate_ship").player == 1


def test_overlap_tie_for_closest_is_the_movers_owners_choice():
    length = load_measurements().bases[load_ship_card(CR90).size].length_mm
    width = load_measurements().bases[load_ship_card(CR90).size].width_mm
    g, end = blocked_start(others=[(length * 0.8, width * 0.9), (length * 0.8, -width * 0.9)])
    a, b = _find(g.state, 1), _find(g.state, 2)
    assert all(overlaps(placed(g, CR90, end), s.placed(g.ctx.shapes)) for s in (a, b))
    to_maneuver(g)
    steer(g, (0, 0), "left")
    p = ask(g, "overlap_closest")
    assert p.player == 0 and payloads(p) == (("ship", 1), ("ship", 2))
    g.apply(("ship", 2))
    g.current()
    n = g.ctx.ruleset.rules.overlap_damage_cards
    assert (len(_find(g.state, 0).facedown), len(a.facedown), len(b.facedown)) == (n, 0, n)


def test_overlap_opens_ship_overlaps_ship_after_the_cards():
    length = load_measurements().bases[load_ship_card(CR90).size].length_mm
    g, _ = blocked_start(others=[(length * 0.75, 0.0)])
    opened = []

    def record(state, ctx, moment, bindings):
        if moment.startswith(("maneuver.", "ship.")):
            opened.append((moment, dict(bindings), len(_find(state, 1).facedown)))
        return entries_for(state, ctx, moment, bindings)

    g.ctx = replace(g.ctx, entries_for=record)
    to_maneuver(g)
    steer(g, (0, 0), "left")
    g.current()
    moments = [o[0] for o in opened]
    assert moments == ["maneuver.determine_course", "ship.overlaps_ship", "maneuver.executed"]
    assert opened[1][1] == {"ship": 0, "owner": 0, "other_ship": 1}
    assert opened[1][2] == g.ctx.ruleset.rules.overlap_damage_cards


# ---- flotillas ----

FLOTILLA = "gr-75-medium-transports"


@pytest.mark.parametrize("on", [True, False], ids=["flotillas_on", "flotillas_off"])
@pytest.mark.parametrize("mover_id,other_id", [(FLOTILLA, CR90), (CR90, FLOTILLA), (FLOTILLA, FLOTILLA), (CR90, CR90)],
                         ids=["flotilla_into_ship", "ship_into_flotilla", "flotilla_into_flotilla", "ship_into_ship"])
def test_overlap_cards_spare_the_non_flotilla(mover_id, other_id, on):
    """RRG Flotillas: of two overlapping ships, when either is a flotilla only the flotillas are dealt the card."""
    speed = 2
    ruleset = load_ruleset(BASE, features={"flotillas": on})
    probe = start([place(mover_id, Pose(X, Y, UP), speed)], [place(other_id, FAR)], ruleset=ruleset)
    end = destination(probe, 0, speed, (0,) * speed, "left")
    g = start([place(mover_id, Pose(X, Y, UP), speed)], [place(other_id, end)], ruleset=ruleset)
    mover, other = _find(g.state, 0), _find(g.state, 1)
    assert overlaps(placed(g, mover_id, end), other.placed(g.ctx.shapes))
    deck = g.state.decks[g.state.deck_of_player[0]]
    before = len(deck.draw)
    to_maneuver(g)
    steer(g, (0,) * speed, "left")
    g.current()
    flotillas = [load_ship_card(c).flotilla for c in (mover_id, other_id)]
    dealt = flotillas if on and any(flotillas) else [True, True]
    n = g.ctx.ruleset.rules.overlap_damage_cards
    assert [len(s.facedown) for s in (mover, other)] == [n if d else 0 for d in dealt]
    assert len(deck.draw) == before - sum(dealt) * n


# ---- obstacles ----

def onto(name, speed=2, **kw):
    """Player 0's CR90 (uid 0) at ``speed`` and obstacle ``name`` centred on its straight final pose."""
    probe = start([place(CR90, Pose(X, Y, UP), speed)], [place(CR90, FAR)])
    end = destination(probe, 0, speed, (0,) * speed, "left")
    g = start([place(CR90, Pose(X, Y, UP), speed)], [place(CR90, FAR)], obstacles=[(name, end)], **kw)
    o = g.state.obstacles[0]
    assert overlaps(placed(g, CR90, end), o) and not overlaps(_find(g.state, 0).placed(g.ctx.shapes), o)
    return g


def test_speed_zero_still_resolves_obstacles():
    g = start([place(CR90, Pose(X, Y, UP))], [place(CR90, FAR)], obstacles=[("asteroid_field_1", Pose(X, Y, 0.0))])
    _find(g.state, 0).speed = g.ctx.ruleset.rules.min_speed
    to_maneuver(g)
    steer(g, (), None)
    n = entry_arg(g, "obstacle.asteroid", "deal_damage_card", "count")
    assert len(_find(g.state, 0).faceup) == n
    assert ask(g, "activate_ship").player == 1


def test_asteroid_faceup_card():
    g = onto("asteroid_field_1")
    assert g.state.obstacles[0].kind == "asteroid"
    to_maneuver(g)
    steer(g, (0, 0), "left")
    n = entry_arg(g, "obstacle.asteroid", "deal_damage_card", "count")
    assert entry_arg(g, "obstacle.asteroid", "deal_damage_card", "faceup") is True
    s = _find(g.state, 0)
    assert (len(s.faceup), len(s.facedown)) == (n, 0)
    assert ask(g, "activate_ship").player == 1


def test_debris_two_damage_chosen_zone():
    g = onto("debris_field_1")
    assert g.state.obstacles[0].kind == "debris"
    to_maneuver(g)
    steer(g, (0, 0), "left")
    p = ask(g, "block_choice")
    zones = g.ctx.ruleset.rules.hull_zones
    assert p.player == 0 and payloads(p) == zones
    s = _find(g.state, 0)
    zone = min(zones, key=lambda z: s.shields[z])  # the weakest zone, so damage reaches the cards
    shields = s.shields[zone]
    amount = entry_arg(g, "obstacle.debris", "suffer_damage", "amount")
    g.apply(zone)
    g.current()
    assert s.shields[zone] == max(0, shields - amount)
    assert len(s.facedown) == max(0, amount - shields) and s.faceup == []
    assert ask(g, "activate_ship").player == 1


@pytest.mark.parametrize("use", [True, False])
def test_station_discards_optional(use):
    g = onto("station")
    s = _find(g.state, 0)
    deck = g.state.decks[g.state.deck_of_player[0]]
    s.facedown = [deck.draw.pop(0)]
    card = s.facedown[0]
    to_maneuver(g)
    steer(g, (0, 0), "left")
    p = ask(g, "use_effect")
    assert p.player == 0 and payloads(p) == ((("obstacle.station", ("station", 0))), DONE)
    if use:
        g.apply(p.options[0].payload)
        answer(g, "block_choice", ("facedown", 0))
        assert s.facedown == [] and deck.discard_facedown == [card]
    else:
        g.apply(DONE)
        assert s.facedown == [card]
    assert ask(g, "activate_ship").player == 1


def test_obstacle_order_is_the_owners_choice():
    speed = 2
    probe = start([place(CR90, Pose(X, Y, UP), speed)], [place(CR90, FAR)])
    end = destination(probe, 0, speed, (0,) * speed, "left")
    width = load_measurements().bases[load_ship_card(CR90).size].width_mm
    obstacles = [("asteroid_field_1", ahead(end, 0.0, width * 0.9)),
                 ("debris_field_1", ahead(end, 0.0, -width * 0.9))]
    g = start([place(CR90, Pose(X, Y, UP), speed)], [place(CR90, FAR)], obstacles=obstacles)
    asteroid, debris = g.state.obstacles
    assert all(overlaps(placed(g, CR90, end), o) for o in (asteroid, debris))
    assert not any(overlaps(_find(g.state, 0).placed(g.ctx.shapes), o) for o in (asteroid, debris))
    to_maneuver(g)
    steer(g, (0, 0), "left")
    p = ask(g, "obstacle_order")
    assert p.player == 0 and payloads(p) == (("obstacle", 0), ("obstacle", 1))  # scenario order
    g.apply(("obstacle", 1))  # debris first
    s = _find(g.state, 0)
    assert s.faceup == []
    zone = g.ctx.ruleset.rules.hull_zones[0]
    answer(g, "block_choice", zone)
    assert ask(g, "activate_ship").player == 1
    assert len(s.faceup) == entry_arg(g, "obstacle.asteroid", "deal_damage_card", "count")  # then the asteroid


# ---- the play area and destruction mid-activation ----

def edge_start(fleet0_extra=(), speed=2):
    """Player 0's CR90 (uid 0) at ``speed`` facing the far edge, close enough that a straight move leaves the
    table."""
    depth = PlayArea.from_preset(load_measurements(), "core").depth_mm
    length = load_measurements().bases[load_ship_card(CR90).size].length_mm
    return start([place(CR90, Pose(X, depth - length, UP), speed), *fleet0_extra],
                 [place(CR90, Pose(X + 300, 300, UP))])


def test_leaving_table_destroys():
    g = edge_start(fleet0_extra=[place(NEBULON, Pose(700.0, 200.0, UP))])
    end = destination(g, 0, 2, (0, 0), "left")
    assert not inside_play_area(placed(g, CR90, end), g.ctx.play_area, m().epsilon_mm)
    to_maneuver(g)
    steer(g, (0, 0), "left")
    s = _find(g.state, 0)
    p = g.current()
    assert s.destroyed
    assert g.state.players[1].score == load_ship_card(CR90).points
    # Not the last ship: play goes on with the other player's turn.
    assert isinstance(p, Decision) and p.kind == "activate_ship" and p.player == 1


def test_destroyed_mid_activation_ends_game_if_last_ship():
    g = edge_start()
    to_maneuver(g)
    steer(g, (0, 0), "left")
    assert _find(g.state, 0).destroyed
    assert g.current() is None and g.state.phase == OVER and g.state.stack == []
    assert result(g.state, g.ctx).winner == 1


@pytest.mark.parametrize("last", [True, False])
def test_overlap_card_destroys_the_mover_and_drops_the_rest(last):
    """Review Focus 3: destroyed by its overlap card, the mover resolves nothing more (here: the asteroid at its
    final position); with its fleet gone the game ends at once, otherwise play continues."""
    speed = 2
    length = load_measurements().bases[load_ship_card(CR90).size].length_mm
    probe = start([place(CR90, Pose(X, Y, UP), speed)], [place(CR90, FAR)])
    end = destination(probe, 0, speed, (0, 0), "left")
    reduced = destination(probe, 0, 1, (0,), "left")
    extra = () if last else (place(NEBULON, Pose(700.0, 200.0, UP)),)
    g = start([place(CR90, Pose(X, Y, UP), speed), *extra], [place(VICTORY, ahead(end, length))],
              obstacles=[("asteroid_field_1", reduced)])
    blocker = _find(g.state, len(extra) + 1)
    assert overlaps(placed(g, CR90, end), blocker.placed(g.ctx.shapes))
    assert overlaps(placed(g, CR90, reduced), g.state.obstacles[0])
    s = _find(g.state, 0)
    deck = g.state.decks[g.state.deck_of_player[0]]
    hull = load_ship_card(CR90).hull
    s.facedown = [deck.draw.pop(0) for _ in range(hull - g.ctx.ruleset.rules.overlap_damage_cards)]
    to_maneuver(g)
    before = len(deck.draw)
    steer(g, (0, 0), "left")
    p = g.current()
    assert s.destroyed and s.faceup == [] and s.facedown == []
    if last:
        assert p is None and g.state.phase == OVER
        assert len(deck.draw) == before - g.ctx.ruleset.rules.overlap_damage_cards  # the blocker's card never dealt
    else:
        n = g.ctx.ruleset.rules.overlap_damage_cards
        assert len(deck.draw) == before - 2 * n  # both overlap cards; no asteroid card
        assert len(blocker.facedown) == n
        assert not s.activated  # the destroyed ship's end-of-activation effects are dropped
        assert isinstance(p, Decision) and p.kind == "activate_ship" and p.player == 1


# ---- data and a whole game ----

def test_obstacle_entries():
    g = start([place(CR90, Pose(X, Y, UP))], [place(CR90, FAR)])
    kinds = sorted({spec.kind for spec in load_obstacles().values()})
    for kind in kinds:
        t = g.ctx.ruleset.entries[f"obstacle.{kind}"]
        assert t.when == "ship.overlaps_obstacle"
    assert g.ctx.ruleset.entries["obstacle.station"].optional
    assert not g.ctx.ruleset.entries["obstacle.asteroid"].optional
    assert not g.ctx.ruleset.entries["obstacle.debris"].optional


def test_core_learn_plays_to_the_end():
    """Whole games of the learning scenario, every decision answered at random and chance sampled: each ends."""
    for seed in range(3):
        g = new_game(BASE, load_scenario("core_learn"), seed=seed)
        pick = random.Random(seed)
        while (p := g.current()) is not None:
            if isinstance(p, Chance):
                g.resolve_chance()
            else:
                g.apply(pick.choice(p.options).payload)
        assert g.state.phase == OVER and g.state.round <= g.ctx.ruleset.rules.rounds
        result(g.state, g.ctx)


@pytest.mark.parametrize("seed", range(2))
def test_move_end_matches_move_run(seed):
    """For every course of every ship of a mid-game position, ``move_end`` names the pose Move leaves the ship at and
    the ships its ShipOverlap carries, and changes nothing."""
    g = new_game(BASE, load_scenario("core_learn"), seed=seed)
    pick = random.Random(seed)
    for _ in range(MID_GAME_ANSWERS):
        if isinstance(p := g.current(), Chance):
            g.resolve_chance()
        else:
            g.apply(pick.choice(p.options).payload)
    assert g.current() is not None  # the game is still running
    before = g.state.clone()
    ends = []
    for ship in g.state.ships:
        for _, clicks, side in maneuver.course_options(g.state, g.ctx, ship, None):
            pose, overlapped = maneuver.move_end(g.state, g.ctx, ship, clicks, side)
            c = g.clone()
            c.state.stack.clear()
            assert maneuver.Move(ship.uid, clicks, side).run(c.state, c.ctx) is None
            assert pose == _find(c.state, ship.uid).pose
            assert c.state.stack == ([maneuver.ShipOverlap(ship.uid, overlapped)] if overlapped else [])
            ends.append(overlapped)
    assert any(ends) and not all(ends)  # courses that overlap a ship and courses that do not are both checked
    assert (g.state.ships, g.state.stack, g.state.history) == (before.ships, before.stack, before.history)
