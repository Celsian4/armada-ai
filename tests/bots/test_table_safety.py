"""The table safety check: grades on hand-placed ships, paths replayed on the engine, and the option filter."""

from __future__ import annotations

import math
import random
from dataclasses import replace

import pytest

from armada.bots.habits import habit_choice
from armada.bots.profiles import load_habits
from armada.bots.table_safety import Grade, _Planner, _start, grade_ship, has_moved, safe_options
from armada.engine.setup import new_game
from armada.engine.steps import Chance
from armada.geometry.maneuver import final_pose
from armada.geometry.overlap import inside_play_area
from armada.geometry.primitives import Pose
from armada.geometry.shapes import PlacedShip
from armada.rules.compiler import load_ruleset
from armada.rules.flow.activation import BOTH, DIAL, NOT_NOW, TOKEN, ActivateShip
from armada.rules.flow.command_phase import CommandPhase
from armada.rules.flow.maneuver import NO_YAW, added_yaw, course_options, move_end
from armada.scenarios.scenario import load_scenario
from tests.bots.conftest import RULESET, SCENARIO, advance_past_move

CFG = load_habits()
BUDGET = CFG.table_safety_node_budget
NAV, OTHER = "navigate", "repair"
LIFE_SUPPORT_FAILURE, THRUST_CONTROL = "life_support_failure", "thrust_control_malfunction"


# ---- hand-placed ships ----

@pytest.fixture
def game(ruleset):
    """core_learn with the Victory (uid 0) alone in the open and the other ships out of its way in a corner."""
    g = new_game(ruleset, load_scenario(SCENARIO), 0)
    g.current()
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


def grade(g, moved=False, budget=BUDGET, **kw):
    return grade_ship(g, ship_of(g).uid, moved_this_round=moved, budget=budget, **kw)


# ---- grades ----

def test_top_speed_at_a_near_edge_is_doomed_unless_navigate_is_in_hand(game):
    last_rounds(game, 1)
    face_edge(game, travel(game, top_speed(game) - 1), top_speed(game))
    assert grade(game, dials=(OTHER,)) == Grade.DOOMED
    assert grade(game, dials=(NAV,)) == Grade.SAFE
    assert grade(game, dials=(OTHER,), navigate_token=True) == Grade.SAFE
    ship_of(game).dials = [NAV]
    assert grade(game) == Grade.SAFE  # its own dials by default
    ship_of(game).dials = [OTHER]
    assert grade(game) == Grade.DOOMED
    ship_of(game).command_tokens = [NAV]
    assert grade(game) == Grade.SAFE  # its own token by default


def test_an_unset_dial_that_could_be_navigate_is_needs_navigate(game):
    last_rounds(game, 2)
    face_edge(game, travel(game, 1), 1)
    assert grade(game, dials=(OTHER,)) == Grade.NEEDS_NAVIGATE
    assert grade(game, dials=(OTHER, NAV)) == Grade.SAFE
    assert grade(game, dials=(OTHER, OTHER)) == Grade.DOOMED


def test_dials_are_revealed_in_order(game):
    last_rounds(game, 2)
    face_edge(game, 0.0, 1)  # no room at all: the first dial has to stop the ship
    assert grade(game, dials=(NAV, OTHER)) == Grade.SAFE
    assert grade(game, dials=(OTHER, NAV)) == Grade.DOOMED


def test_dial_and_token_together_add_up(game):
    last_rounds(game, 1)
    face_edge(game, 0.0, 2)  # each half changes speed by 1, and both are needed to stop
    assert grade(game, dials=(NAV,)) == Grade.DOOMED
    assert grade(game, dials=(OTHER,), navigate_token=True) == Grade.DOOMED
    assert grade(game, dials=(NAV,), navigate_token=True) == Grade.SAFE


def test_a_dial_may_be_banked_as_a_token_for_a_later_round(game):
    last_rounds(game, 2)
    p = _Planner(game, ship_of(game), BUDGET)
    held = {t.token for t in p.round_turns(1, False, True) if t.yaw == 0}
    assert held == {True}
    ship_of(game).command_tokens = [OTHER] * game.ctx.cards[ship_of(game).card_id].command  # no room for another
    assert not any(t.token for t in _Planner(game, ship_of(game), BUDGET).round_turns(1, False, True))


def test_open_water_is_safe_within_a_few_nodes(game):
    area, ship = game.ctx.play_area, ship_of(game)
    ship.pose, ship.speed = Pose(area.width_mm / 2, area.depth_mm / 2, 0.0), 1
    assert grade(game, dials=(), budget=game.ctx.ruleset.rules.rounds) == Grade.SAFE


def test_a_stopped_ship_is_safe_and_a_finished_one_is_safe(game):
    face_edge(game, 0.0, 0)
    assert grade(game, dials=()) == Grade.SAFE
    last_rounds(game, 1)
    face_edge(game, 0.0, top_speed(game))
    assert grade(game, moved=True) == Grade.SAFE
    assert grade(game, moved=False, dials=(OTHER,)) == Grade.DOOMED


def test_running_out_of_budget_is_unknown_never_safe(game):
    last_rounds(game, 2)
    face_edge(game, travel(game, 1), 1)
    assert grade(game, dials=(OTHER, OTHER), budget=1) == Grade.UNKNOWN
    assert grade(game, dials=(OTHER,), budget=1) == Grade.UNKNOWN


def test_off_the_table_or_destroyed_is_doomed(game):
    face_edge(game, -1.0, 0)
    assert grade(game, moved=True) == Grade.DOOMED
    face_edge(game, 0.0, 0)
    ship_of(game).destroyed = True
    assert grade(game) == Grade.DOOMED


def with_damage_cards():
    g = new_game(load_ruleset(RULESET, features={"damage_effects": True}), load_scenario(SCENARIO), 0)
    g.current()
    return g


def test_yaw_limits_of_a_face_up_card_count_at_the_speed_of_each_round():
    g = with_damage_cards()
    ship = ship_of(g)
    charts = g.ctx.cards[ship.card_id].speed_chart

    def courses(speed):
        p = _Planner(g, ship, BUDGET)
        return {c.clicks for c in p.courses(p.spend(speed, False, ())[0])}

    before = {s: courses(s) for s in charts}
    ship.faceup.append(THRUST_CONTROL)
    ship.speed = min(charts)
    assert all(courses(s) < before[s] for s in charts)  # fewer at every speed, not only the ship's own


def test_a_ship_that_cannot_hold_tokens_cannot_bank():
    g = with_damage_cards()
    assert _Planner(g, ship_of(g), BUDGET).may_bank
    ship_of(g).faceup.append(LIFE_SUPPORT_FAILURE)
    assert not _Planner(g, ship_of(g), BUDGET).may_bank


# ---- the paths are real ----

def _reachable(g, speed, token, dial):
    """(speed, yaw, token after) a round allows, worked out here from the rules rather than by the planner."""
    entry = g.ctx.ruleset.entries["command.navigate"]
    by = {h: sum(b.args.get("by") for b in getattr(entry, h) if b.name == "change_speed") for h in ("dial", "token")}
    yaw = sum(b.args.get("by") for b in entry.dial if b.name == "add_yaw")
    cap = g.ctx.cards[ship_of(g).card_id].command
    out = {(speed, 0, token)}
    if dial:
        out |= {(v, yaw, token) for v in range(speed - by["dial"], speed + by["dial"] + 1)}
        if not token and cap > 0:
            out.add((speed, 0, True))
    if token:
        out |= {(v, 0, False) for v in range(speed - by["token"], speed + by["token"] + 1)}
    if dial and token:
        reach = by["dial"] + by["token"]
        out |= {(v, yaw, False) for v in range(speed - reach, speed + reach + 1)}
    return {t for t in out if 0 <= t[0] <= top_speed(g)}


def _legal(g, ship, course, yaw):
    """The engine offers this course at the ship's pose and speed, with ``yaw`` added to some joint."""
    g.state.bindings["added_yaw", ship.uid] = yaw
    joints = (None, *range(ship.speed)) if yaw else (None,)
    found = any((course.clicks, course.side) in [o[1:] for o in course_options(g.state, g.ctx, ship, j)]
                for j in joints)
    del g.state.bindings["added_yaw", ship.uid]
    return found


def _replay(g, path, dials, token, rounds):
    """Fly ``path`` with the engine's own move, checking every speed, course and end."""
    ship = ship_of(g)
    states = {(ship.speed, token)}  # what the ship may be holding, at the speed of its last move
    for i in range(rounds):
        dial = i < len(dials) and dials[i] == NAV
        nexts = {t for speed, held in states for t in _reachable(g, speed, held, dial)}
        if i >= len(path):  # the path ends early: the ship stops
            assert any(v == 0 for v, _, _ in nexts)
            return
        course = path[i]
        ship.speed = len(course.clicks)
        states = {(v, held) for v, yaw, held in nexts if v == ship.speed and _legal(g, ship, course, yaw)}
        assert states, (i, course, nexts)
        ship.pose, _ = move_end(g.state, g.ctx, ship, course.clicks, course.side)
        assert on_table(g, ship.pose)


def test_safe_path_replays_on_engine(game):
    rng = random.Random(5)
    ship, area = ship_of(game), game.ctx.play_area
    for s in game.state.ships[1:]:
        s.destroyed = True  # rounds to come are planned without other ships
    seen = {g: 0 for g in Grade}
    poses = 0
    while poses < 50:
        ship.pose = Pose(rng.uniform(0, area.width_mm), rng.uniform(0, area.depth_mm), rng.uniform(-math.pi, math.pi))
        if not on_table(game, ship.pose):
            continue
        poses += 1
        ship.speed = rng.randint(1, top_speed(game))
        rounds = rng.randint(1, game.ctx.ruleset.rules.rounds)
        last_rounds(game, rounds)
        dials = tuple(rng.choice((NAV, OTHER)) for _ in range(rng.randint(0, rounds)))
        token = rng.random() < 0.5
        ship.command_tokens = [NAV] * token
        planner = _Planner(game, ship, BUDGET)
        start = _start(game, planner, pose=None, speed=None, moved_this_round=False, dials=dials, navigate_token=None)
        found = planner.grade(start)
        seen[found] += 1
        assert found == grade(game, dials=dials)
        if found == Grade.SAFE:
            _replay(game, planner.path(start, False), dials, token, rounds)
        elif found == Grade.NEEDS_NAVIGATE:
            _replay(game, planner.path(start, True), dials + (NAV,) * (rounds - len(dials)), token, rounds)
    assert seen[Grade.SAFE] and seen[Grade.DOOMED]  # the poses are not all one case


# ---- the option filter ----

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


def filtered(g, d, cfg=CFG):
    kept, forced = safe_options(g, d, cfg)
    assert set(kept) <= set(d.options) and kept
    return [o.payload for o in kept], forced


def payloads(d):
    return [o.payload for o in d.options]


def test_course_keeps_only_courses_that_stay_on(game):
    last_rounds(game, 1)
    face_edge(game, travel(game, 1), 1)
    ship_of(game).pose = ship_of(game).pose._replace(heading=math.pi / 4)  # one way leads off, the other along
    d = activate(game, OTHER, "course")
    ends = {p: on_table(game, move_end(game.state, game.ctx, ship_of(game), *p[1:])[0]) for p in payloads(d)}
    assert set(ends.values()) == {True, False}
    kept, forced = filtered(game, d)
    assert kept == [p for p in payloads(d) if ends[p]] and not forced


def test_a_course_is_graded_from_where_ships_in_the_way_stop_it(game):
    last_rounds(game, 1)
    face_edge(game, 0.0, 1)
    d = activate(game, OTHER, "course")
    assert filtered(game, d) == (payloads(d), True)  # every course leaves the table
    ship, other = ship_of(game), game.state.ships[1]
    straight = next(p for p in payloads(d) if not any(p[1]))
    other.pose = move_end(game.state, game.ctx, ship, *straight[1:])[0]
    kept, forced = filtered(game, d)  # a ship there blocks the move, so the ship stays where it is
    assert straight in kept and not forced
    # Its slower decisions see the same way out.
    assert grade(game) == Grade.SAFE


def test_add_yaw_keeps_the_joint_that_saves_the_ship(game):
    ship, area, speed = ship_of(game), game.ctx.play_area, top_speed(game)
    last_rounds(game, 1)
    half = game.ctx.shapes[ship.card_id].length_mm / 2
    found = None
    for tenth in range(1, 10):  # turn towards the edge until only the added yaw keeps the ship on
        face_edge(game, 0.0, speed)
        ship.pose = Pose(area.width_mm - half, area.depth_mm / 2, tenth / 10 * math.pi / 2)
        g = game.clone()
        d = activate(g, NAV, "add_yaw", DIAL, DIAL, speed)
        kept, forced = filtered(g, d)
        if len(kept) < len(d.options):
            found = g, kept, forced
    assert found is not None
    g, kept, forced = found
    assert NO_YAW not in kept and not forced
    ship = ship_of(g)
    for payload in kept:
        ends = [move_end(g.state, g.ctx, ship, *o[1:])[0] for o in course_options(g.state, g.ctx, ship, payload[1])]
        assert any(on_table(g, p) for p in ends)
    assert not any(on_table(g, move_end(g.state, g.ctx, ship, *o[1:])[0])
                   for o in course_options(g.state, g.ctx, ship, None))


def test_change_speed_keeps_the_speeds_that_stay_on(game):
    last_rounds(game, 1)
    face_edge(game, travel(game, 1), 1)
    d = activate(game, NAV, "change_speed", DIAL, DIAL)
    kept, forced = filtered(game, d)
    assert payloads(d) == [0, 1, 2] and kept == [0, 1] and not forced


def test_change_speed_counts_the_half_still_to_resolve(game):
    last_rounds(game, 1)
    face_edge(game, 0.0, 2)
    ship_of(game).command_tokens = [NAV]
    d = activate(game, NAV, "change_speed", BOTH)
    assert filtered(game, d) == ([1], False)  # 1 now, then 0 with the token's half
    game.apply(1)
    d = game.current()
    assert d.kind == "change_speed" and filtered(game, d) == ([0], False)


def test_use_command_must_spend_what_stops_the_ship(game):
    last_rounds(game, 1)
    face_edge(game, 0.0, 1)
    d = activate(game, NAV, "use_command", DIAL)
    assert payloads(d) == [DIAL, NOT_NOW]
    assert filtered(game, d) == ([DIAL], False)


def test_use_command_needs_both_halves(game):
    last_rounds(game, 1)
    face_edge(game, 0.0, 2)
    ship_of(game).command_tokens = [NAV]
    d = activate(game, NAV, "use_command")
    assert payloads(d) == [DIAL, TOKEN, BOTH, NOT_NOW]
    assert filtered(game, d) == ([BOTH], False)


def test_use_command_keeps_a_token_needed_next_round(game):
    last_rounds(game, 2)
    face_edge(game, travel(game, 1), 1)
    ship_of(game).dials = [OTHER]
    ship_of(game).command_tokens = [NAV]
    d = activate(game, OTHER, "use_command")
    assert payloads(d) == [TOKEN, NOT_NOW]
    assert filtered(game, d)[0] == [TOKEN, NOT_NOW]  # stop now, or go on and stop with it next round


def test_dial_or_token_keeps_the_dial_that_is_needed_in_full(game):
    # Yaw comes with the dial only: find a heading at which the ship needs it, so the token does not do.
    ship, area = ship_of(game), game.ctx.play_area
    last_rounds(game, 1)
    face_edge(game, 0.0, 1)
    d = activate(game, NAV, "dial_or_token")
    assert filtered(game, d) == (payloads(d), False)  # either half stops it
    ship.speed = top_speed(game)
    half = game.ctx.shapes[ship.card_id].length_mm / 2
    kept = []
    for tenth in range(1, 10):
        for room in range(10):
            x = area.width_mm - half - room / 10 * travel(game, 1)
            ship.pose = Pose(x, area.depth_mm / 2, tenth / 10 * math.pi / 2)
            kept.append(filtered(game, d))
    assert ([DIAL], False) in kept and ([TOKEN], False) not in kept


def test_dial_or_token_does_not_count_on_a_token_there_is_no_room_for(game):
    last_rounds(game, 1)
    face_edge(game, 0.0, 1)
    command = game.ctx.cards[ship_of(game).card_id].command
    ship_of(game).command_tokens = [OTHER, "squadron", "concentrate_fire"][:command]
    d = activate(game, NAV, "dial_or_token")
    assert payloads(d) == [DIAL, TOKEN]
    assert filtered(game, d) == ([DIAL], False)


def set_dials(g):
    g.state.stack[:] = [CommandPhase()]
    g._pending = None
    g.state.first_player = ship_of(g).owner
    d = g.current()
    assert d.kind == "set_dial" and dict(d.context)["ship"] == ship_of(g).uid
    return d


def test_set_dial_puts_navigate_where_it_is_needed(game):
    last_rounds(game, 2)
    face_edge(game, travel(game, 1), 1)
    ship_of(game).dials = [OTHER]
    d = set_dials(game)
    assert filtered(game, d) == ([NAV], False)  # the new dial is the one for the last round


def test_set_dial_is_free_when_navigate_comes_too_late(game):
    last_rounds(game, 1)
    face_edge(game, 0.0, 1)
    ship_of(game).dials = [OTHER]  # revealed first: the ship goes off before the new dial's turn
    d = set_dials(game)
    assert filtered(game, d) == (payloads(d), True)
    ship_of(game).dials = [NAV]
    d = set_dials(game)
    assert filtered(game, d) == (payloads(d), False)


def test_all_doomed_keeps_every_option_and_counts_a_forced_loss(game):
    last_rounds(game, 1)
    face_edge(game, 0.0, top_speed(game))
    d = activate(game, OTHER, "course")
    kept, forced = safe_options(game, d, CFG)
    assert kept == d.options and forced
    game.apply(kept[0].payload)
    advance_past_move(game, ship_of(game).uid)
    assert ship_of(game).destroyed


def test_unfiltered_decisions_come_back_as_they_were(game):
    last_rounds(game, 1)
    face_edge(game, 0.0, 1)
    d = activate(game, NAV, "use_command", DIAL)
    assert safe_options(game, d, CFG)[0] != d.options  # the premise: this one is filtered

    def untouched(decision, cfg=CFG):
        kept, forced = safe_options(game, decision, cfg)
        return kept is decision.options and not forced

    assert untouched(d, replace(CFG, table_safety_enabled=False))
    assert untouched(replace(d, prompt=OTHER))  # another command
    assert untouched(replace(d, kind="activate_ship"))
    assert untouched(replace(d, player=1 - d.player))  # not the decider's ship
    assert untouched(replace(d, context=()))
    ship_of(game).destroyed = True
    assert untouched(d)
    ship_of(game).destroyed = False
    game.ctx = replace(game.ctx, play_area=None)
    assert untouched(d)


def test_a_stopped_ship_is_not_filtered(game):
    face_edge(game, 0.0, 0)
    d = set_dials(game)
    assert safe_options(game, d, CFG) == (d.options, False)


def test_has_moved_follows_the_activation(game):
    last_rounds(game, 1)
    game.state.obstacles = ()
    ship = ship_of(game)
    ship.pose, ship.speed = Pose(game.ctx.play_area.width_mm / 2, game.ctx.play_area.depth_mm / 2, 0.0), 1
    set_dials(game)
    assert not has_moved(game, ship)
    for kind, answers in (("dial_or_token", ()), ("use_command", (DIAL,)), ("change_speed", (DIAL, DIAL)),
                          ("add_yaw", (DIAL, DIAL, 1)), ("course", (DIAL, DIAL, 1, NO_YAW))):
        g = game.clone()
        activate(g, NAV, kind, *answers)
        assert added_yaw(g.state, ship.uid) == (kind in ("add_yaw", "course"))
    g.apply(g.current().options[0].payload)
    assert g.current() is None and has_moved(g, ship_of(g))


@pytest.mark.parametrize("seed", range(4))
def test_habits_with_the_filter_keep_every_ship_on_the_table(ruleset, seed):
    g, rng = new_game(ruleset, load_scenario(SCENARIO), seed), random.Random(seed)
    while (d := g.current()) is not None:
        if isinstance(d, Chance):
            g.resolve_chance()
            continue
        kept, forced = safe_options(g, d, CFG)
        assert not forced
        g.apply(habit_choice(g, replace(d, options=kept), CFG, rng))
    ends = [s.placed(g.ctx.shapes) for s in g.state.ships]
    assert all(inside_play_area(p, g.ctx.play_area, g.ctx.measurements.epsilon_mm) for p in ends)
