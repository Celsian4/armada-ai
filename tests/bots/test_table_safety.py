"""The table safety check: grades on hand-placed ships, paths replayed on the engine, and the option filter."""

from __future__ import annotations

import math
import random
from dataclasses import replace
from pathlib import Path

import pytest

from armada.bots.arena import off_table
from armada.bots.habits import habit_choice
from armada.bots.profiles import load_habits
from armada.bots.table_safety import GRADED, Grade, _Planner, _start, grade_ship, has_moved, safe_options
from armada.engine.records import GameRecord, apply_answers
from armada.engine.setup import new_game
from armada.engine.steps import Chance, Option
from armada.geometry.overlap import components_overlap, inside_play_area
from armada.geometry.primitives import Pose
from armada.geometry.shapes import PlacedShip
from armada.rules.blocks import CREW_PANIC_DAMAGE, CREW_PANIC_DISCARD, no_reveal
from armada.rules.compiler import load_ruleset
from armada.rules.flow.activation import BOTH, DIAL, NOT_NOW, TOKEN, ActivateShip, RevealDial
from armada.rules.flow.command_phase import CommandPhase
from armada.rules.flow.maneuver import NO_YAW, added_yaw, course_options, move_end
from armada.rules.flow.ship_phase import PASS
from armada.scenarios.scenario import load_scenario
from armada.seats.registry import make_seat
from tests.bots.conftest import RULESET, SCENARIO, advance_past_move
from tests.bots.placed_ships import (
    NAV,
    OTHER,
    activate,
    alone,
    face_edge,
    heads_for,
    last_rounds,
    on_table,
    one_way_out,
    ship_of,
    ship_turn,
    top_speed,
    travel,
)

CFG = load_habits()
BUDGET = CFG.table_safety_node_budget
LIFE_SUPPORT_FAILURE, THRUST_CONTROL = "life_support_failure", "thrust_control_malfunction"
CREW_PANIC = "crew_panic"


# ---- hand-placed ships ----

@pytest.fixture
def game(ruleset):
    """core_learn at its first decision, the ship under test ``alone``."""
    g = new_game(ruleset, load_scenario(SCENARIO), 0)
    g.current()
    return alone(g)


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


def test_navigate_that_a_raid_token_blocks_is_no_way_out(game):
    """Neither the dial nor the token counts while the ship has the raid token, in this round or a later one."""
    last_rounds(game, 1)
    ship = ship_of(game)
    face_edge(game, travel(game, top_speed(game)) / 2, top_speed(game))
    ship.dials, ship.command_tokens = [NAV], [NAV]
    assert grade(game) is Grade.SAFE
    ship.raid_tokens = [NAV]
    assert grade(game) is Grade.DOOMED
    ship.raid_tokens = [OTHER]
    assert grade(game) is Grade.SAFE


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
    held = {t.token for t in p.round_turns(1, False, True, p.may_bank(p.tokens)) if t.yaw == 0}
    assert held == {True}
    ship_of(game).command_tokens = [OTHER] * game.ctx.cards[ship_of(game).card_id].command  # no room for another
    p = _Planner(game, ship_of(game), BUDGET)
    assert not any(t.token for t in p.round_turns(1, False, True, p.may_bank(p.tokens)))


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


def test_on_the_table_is_what_the_engine_says_at_every_distance_from_the_edge(game):
    """``on_table`` settles most poses by their distance to the edges alone; it must never differ from the engine."""
    planner, area, rng = _Planner(game, ship_of(game), BUDGET), game.ctx.play_area, random.Random(0)
    base, eps = planner.shape.base, planner.eps
    inner, outer = min(abs(y) for _, y in base), max(math.hypot(*corner) for corner in base)
    margins = [d + nudge for d in (0.0, inner, outer) for nudge in (-1.0, -eps, -eps / 2, 0.0, eps / 2, eps, 1.0)]
    margins += [rng.uniform(-5.0, outer + 5.0) for _ in range(300)]
    seen = set()
    for margin in margins:
        for x, y in ((margin, area.depth_mm / 2), (area.width_mm - margin, area.depth_mm / 2),
                     (area.width_mm / 2, margin), (area.width_mm / 2, area.depth_mm - margin), (margin, margin)):
            for heading in (0.0, math.pi / 2, math.atan2(base[2][1], base[2][0]), rng.uniform(-math.pi, math.pi)):
                pose = Pose(x, y, heading)
                expected = inside_play_area(PlacedShip(planner.shape, pose), area, eps)
                assert planner.on_table(pose) == expected, pose
                seen.add(expected)
    assert seen == {True, False}


def test_running_out_of_budget_is_unknown_never_safe(game):
    last_rounds(game, 2)
    face_edge(game, travel(game, 1), 1)
    assert grade(game, dials=(OTHER, OTHER), budget=1) == Grade.UNKNOWN
    assert grade(game, dials=(OTHER,), budget=1) == Grade.UNKNOWN


def test_the_budget_is_shared_by_both_passes(game):
    last_rounds(game, 2)
    face_edge(game, travel(game, 1), 1)

    def needed(dials):
        return next(b for b in range(1, BUDGET) if grade(game, dials=dials, budget=b) != Grade.UNKNOWN)

    # With the last dial unset, the pass that finds no way without navigate is followed by one with it.
    assert needed((OTHER,)) > needed((OTHER, OTHER))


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
    assert _Planner(g, ship_of(g), BUDGET).may_bank(0)
    ship_of(g).faceup.append(LIFE_SUPPORT_FAILURE)
    assert not _Planner(g, ship_of(g), BUDGET).may_bank(0)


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


# ---- discarding a command token over the cap ----

def bank_over_the_cap(g):
    """Activate the ship holding navigate and a full set of tokens, and keep its dial as one more; returns the
    discard it then has to make."""
    ship = ship_of(g)
    *others, dial = [c for c in g.ctx.ruleset.rules.commands if c != NAV]
    ship.command_tokens = [NAV, *others]
    assert len(ship.command_tokens) == g.ctx.cards[ship.card_id].command
    ship.dials.insert(0, dial)
    g.state.stack[:] = [ActivateShip(ship.uid)]
    g._pending = None
    assert g.current().kind == "dial_or_token"
    g.apply(TOKEN)
    d = g.current()
    assert d.kind == "discard_command_token" and NAV in payloads(d)
    return d


def test_discard_keeps_the_navigate_token_the_ship_needs_now(game):
    last_rounds(game, 1)
    face_edge(game, 0.0, 1)
    d = bank_over_the_cap(game)
    assert filtered(game, d) == ([p for p in payloads(d) if p != NAV], False)


def test_discard_keeps_the_navigate_token_the_ship_needs_later(game):
    last_rounds(game, 2)
    face_edge(game, travel(game, 1), 1)
    ship_of(game).dials = [OTHER]
    d = bank_over_the_cap(game)
    assert filtered(game, d) == ([p for p in payloads(d) if p != NAV], False)


def test_discard_is_free_when_navigate_is_not_needed_or_does_not_help(game):
    area, ship = game.ctx.play_area, ship_of(game)
    last_rounds(game, 1)
    ship.pose, ship.speed = Pose(area.width_mm / 2, area.depth_mm / 2, 0.0), 1
    d = bank_over_the_cap(game)
    assert safe_options(game, d, CFG) == (d.options, False)
    face_edge(game, 0.0, top_speed(game))  # one token does not stop it
    assert safe_options(game, d, CFG) == (d.options, True)


def test_room_to_bank_is_counted_after_the_discard(game):
    """The tokens left, not the ones held at the decision, say whether a later navigate dial may be banked."""
    d = bank_over_the_cap(game)
    p = _Planner(game, ship_of(game), BUDGET)
    assert not p.may_bank(p.tokens)
    room = {o: p.may_bank(GRADED[d.kind](game, p, o).tokens) for o in payloads(d)}
    assert room == {o: o != NAV for o in payloads(d)}  # with another token gone, there is room beside those left


@pytest.mark.parametrize("seed", range(12))
def test_a_ship_saved_by_its_token_never_discards_it_and_leaves(game, seed):
    """Regression: a ship graded SAFE on its navigate token banked another dial over the cap, discarded navigate and
    had only courses off the table left."""
    last_rounds(game, 1)
    face_edge(game, 0.0, 1)
    ship, rng = ship_of(game), random.Random(seed)
    bank_over_the_cap(game)
    while (d := game.current()) is not None:  # the activation is all that is left on the stack
        if isinstance(d, Chance):
            game.resolve_chance()
            continue
        kept, forced = safe_options(game, d, CFG)
        assert not forced
        game.apply(rng.choice(kept).payload)
    assert ship.activated and not ship.destroyed and on_table(game, ship.pose)


# ---- Crew Panic: suffer damage or lose the dial ----

def crew_panic(*dials, rounds=1, room=0.0, copies=1):
    """The ship, Crew Panic face up, activates at speed 1 with ``room`` moves of space ahead of it and is asked."""
    g = alone(with_damage_cards())
    ship = ship_of(g)
    last_rounds(g, rounds)
    face_edge(g, room * travel(g, 1), 1)
    ship.dials, ship.faceup = list(dials), [CREW_PANIC] * copies
    g.state.stack[:] = [ActivateShip(ship.uid)]
    g._pending = None
    d = g.current()
    assert (d.kind, d.prompt) == ("block_choice", CREW_PANIC)
    assert payloads(d) == [CREW_PANIC_DAMAGE, CREW_PANIC_DISCARD]
    return g, d


def test_crew_panic_does_not_discard_the_navigate_the_ship_needs():
    g, d = crew_panic(NAV)
    assert filtered(g, d) == ([CREW_PANIC_DAMAGE], False)


def test_crew_panic_discard_does_not_reveal_the_next_dial_instead():
    g, d = crew_panic(NAV, NAV, rounds=2)
    assert filtered(g, d) == ([CREW_PANIC_DAMAGE], False)


def test_crew_panic_discard_leaves_the_later_dials():
    g, d = crew_panic(NAV, NAV, rounds=2, room=1)
    assert safe_options(g, d, CFG) == (d.options, False)
    g, d = crew_panic(NAV, OTHER, rounds=2, room=1)
    assert filtered(g, d) == ([CREW_PANIC_DAMAGE], False)


def test_crew_panic_is_free_when_the_dial_makes_no_difference():
    g, d = crew_panic(OTHER)
    assert safe_options(g, d, CFG) == (d.options, True)
    ship_of(g).command_tokens = [NAV]
    assert safe_options(g, d, CFG) == (d.options, False)


def test_crew_panic_damage_that_must_destroy_the_ship_is_no_way_out():
    g, d = crew_panic(NAV, rounds=2, room=1)  # without the dial it needs a navigate set later
    ship = ship_of(g)
    assert filtered(g, d) == ([CREW_PANIC_DAMAGE], False)
    ship.shields = dict.fromkeys(ship.shields, 0)
    ship.facedown = ["structural_damage"] * (g.ctx.cards[ship.card_id].hull - 1 - len(ship.faceup))
    assert filtered(g, d) == ([CREW_PANIC_DISCARD], False)
    ship.shields[next(iter(ship.shields))] = 1  # a zone that can take it
    assert filtered(g, d) == ([CREW_PANIC_DAMAGE], False)


def test_only_the_crew_panic_block_choice_is_filtered():
    g, d = crew_panic(NAV)
    assert len(filtered(g, d)[0]) < len(d.options)  # the premise
    for other in (replace(d, prompt="hull_zone"), replace(d, prompt="comm_noise"), replace(d, player=1 - d.player)):
        kept, forced = safe_options(g, other, CFG)
        assert kept is d.options and not forced
    g.apply(CREW_PANIC_DAMAGE)
    d = g.current()
    assert (d.kind, d.prompt) == ("block_choice", "hull_zone")
    assert safe_options(g, d, CFG) == (d.options, False)


# ---- what grade_ship takes for the ship's own at each moment ----

def test_a_discarded_dial_leaves_none_to_reveal_this_round():
    g, d = crew_panic(NAV, NAV)
    ship = ship_of(g)
    assert grade(g) == Grade.SAFE
    g._answer(CREW_PANIC_DISCARD)
    while not g.state.bindings.get(no_reveal(ship.uid)):
        g.state.stack.pop().run(g.state, g.ctx)
    assert ship.dials == [NAV] and any(isinstance(s, RevealDial) for s in g.state.stack)
    assert grade(g) == Grade.DOOMED  # the dial left is the next round's


def test_a_pending_dial_may_still_be_kept_as_a_token(game):
    ship = ship_of(game)
    last_rounds(game, 2)
    face_edge(game, travel(game, 1), 1)

    def held(g):
        """The speeds at which the coming move can leave the ship holding a navigate token."""
        s = ship_of(g)
        start = _start(g, _Planner(g, s, BUDGET), pose=None, speed=None, moved_this_round=False, dials=None,
                       navigate_token=None)
        return {t.speed for t in start.turns if t.token}

    asked, spent = game.clone(), game.clone()
    activate(asked, NAV, "dial_or_token")
    assert held(asked) == {ship.speed}
    activate(spent, NAV, "use_command", DIAL)
    assert held(spent) == set()  # the choice is made: the dial was kept
    other = game.clone()
    ship_of(other).dials = [OTHER]
    g = other.clone()
    ship_of(g).dials.insert(0, OTHER)
    g.state.stack[:] = [ActivateShip(ship.uid)]
    g._pending = None
    assert g.current().prompt == OTHER and held(g) == set()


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


def test_the_budget_is_shared_by_the_options_of_a_decision(game, monkeypatch):
    planners = []
    init = _Planner.__init__
    monkeypatch.setattr(_Planner, "__init__", lambda self, *a: (init(self, *a), planners.append(self))[0])
    last_rounds(game, 2)
    face_edge(game, 1.5 * travel(game, 1), 1)  # every course ends on the table, with no room for a second
    ship_of(game).dials = [OTHER]
    d = activate(game, OTHER, "course")
    assert filtered(game, d) == (payloads(d), True)
    needed = planners[-1].nodes  # over all the options
    assert needed > 1

    def with_budget(n):
        return filtered(game, d, replace(CFG, table_safety_node_budget=n))

    assert with_budget(needed) == (payloads(d), True)
    kept, forced = with_budget(needed - 1)
    assert not forced and 0 < len(kept) < len(d.options)  # those not graded in time are unknown, better than doomed
    assert planners[-1].nodes == needed - 1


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


# ---- the owner's other ships: whose turn it is, and boxing one in ----

SHIP_A, SHIP_B = ("ship", 1), ("ship", 2)  # player 1's ships in ``one_way_out``: the mate, and the one with one way out
FRAGILE = replace(CFG, table_safety_fragile_courses=1)
HEAD_ON = math.pi  # straight away from the edge the ship of ``one_way_out`` heads for


def blocked(ruleset):
    """The mate stands where the only way out ends, and can fly off it."""
    g, end = one_way_out(ruleset)
    g.state.ships[1].pose = end._replace(heading=HEAD_ON)
    return g


def test_a_ship_whose_way_out_is_blocked_waits_for_its_mate(ruleset):
    g = blocked(ruleset)
    d = ship_turn(g)
    assert payloads(d) == [SHIP_A, SHIP_B]
    assert filtered(g, d) == ([SHIP_A], False)


def test_any_ship_may_go_first_when_nothing_is_blocked(ruleset):
    g, _ = one_way_out(ruleset)
    d = ship_turn(g)
    assert safe_options(g, d, CFG) == (d.options, False)


def test_a_pass_is_never_removed(ruleset):
    g = blocked(ruleset)
    d = ship_turn(g)
    d = replace(d, options=(*d.options, Option(PASS, "pass")))
    assert filtered(g, d) == ([SHIP_A, PASS], False)
    d = replace(d, options=d.options[1:])  # the blocked ship or a pass: nothing is forced yet
    assert filtered(g, d) == ([SHIP_B, PASS], False)


def test_only_doomed_ships_to_activate_is_a_forced_loss(ruleset):
    g = blocked(ruleset)
    d = ship_turn(g)
    d = replace(d, options=d.options[1:])
    assert filtered(g, d) == ([SHIP_B], True)


def test_the_activation_counts_the_navigate_the_ship_has_this_round(ruleset):
    g = blocked(ruleset)
    ship, d = g.state.ships[2], ship_turn(g)
    ship.pose = ship.pose._replace(x=g.ctx.play_area.width_mm - 160.0)  # closer to the edge: it must slow down now
    ship.dials = [OTHER, NAV]
    assert filtered(g, d) == ([SHIP_A], False)
    ship.dials = [NAV, OTHER]
    assert filtered(g, d) == ([SHIP_A, SHIP_B], False)


def test_other_players_activations_and_a_disabled_check_are_untouched(ruleset):
    g = blocked(ruleset)
    d = ship_turn(g)
    for decision, cfg in ((replace(d, player=0), CFG), (d, replace(CFG, table_safety_enabled=False))):
        kept, forced = safe_options(g, decision, cfg)
        assert kept is decision.options and not forced


def on_exit(g, d, end):
    """The courses of the pending decision that end on the spot where the mate's one way out ends."""
    ship, shape = g.state.ships[1], g.ctx.shapes[g.state.ships[2].card_id]
    ends = {p: move_end(g.state, g.ctx, ship, *p[1:])[0] for p in payloads(d)}
    return [p for p, e in ends.items() if components_overlap(
        PlacedShip(g.ctx.shapes[ship.card_id], e), PlacedShip(shape, end), g.ctx.measurements.epsilon_mm)]


def dooms_the_mate(g, payload):
    """Whether, after this course, the ship with one way out has none (graded as if it activated next)."""
    g = g.clone()
    ship = g.state.ships[1]
    ship.pose = move_end(g.state, g.ctx, ship, *payload[1:])[0]
    d = ship_turn(g)
    return filtered(g, replace(d, options=d.options[1:])) == ([SHIP_B], True)


def beside_the_exit(ruleset):
    """The mate has courses that end on the only way out and courses that do not; all are safe for itself."""
    g, end = one_way_out(ruleset)
    d = heads_for(g, g.state.ships[1], end, 1, HEAD_ON, aside=60.0)
    taken = on_exit(g, d, end)
    assert 0 < len(taken) < len(d.options)
    return g, d, taken


def test_a_course_onto_a_mates_only_way_out_is_removed(ruleset):
    g, d, taken = beside_the_exit(ruleset)
    kept, forced = filtered(g, d, FRAGILE)
    assert kept == [p for p in payloads(d) if p not in taken] and not forced
    assert {p for p in payloads(d) if dooms_the_mate(g, p)} == set(taken)  # it really is lost then, and only then


def test_a_ship_takes_its_only_safe_course_even_if_it_dooms_a_mate(ruleset):
    g, end = one_way_out(ruleset)
    d = heads_for(g, g.state.ships[1], end, 2, -math.pi / 4)
    kept, forced = filtered(g, d, FRAGILE)
    assert kept == filtered(g, d, replace(CFG, table_safety_fragile_courses=0))[0]  # as without mates
    assert 0 < len(kept) < len(d.options) and set(kept) <= set(on_exit(g, d, end)) and not forced


@pytest.mark.parametrize("change", ("moved", "destroyed", "enemy", "not fragile", "can stop", "switched off"))
def test_courses_are_free_when_no_mate_is_boxed_in(ruleset, change):
    g, d, _ = beside_the_exit(ruleset)
    ship, cfg = g.state.ships[2], FRAGILE
    if change == "moved":
        ship.activated = True
    elif change == "destroyed":
        ship.destroyed = True
    elif change == "enemy":
        ship.owner = 0
    elif change == "not fragile":
        ship.dials = [OTHER]  # next round's dial is not set: it may be navigate, and then more courses do
    elif change == "can stop":
        ship.speed, ship.dials = 1, [NAV, OTHER]
    else:
        cfg = replace(CFG, table_safety_fragile_courses=0)
    assert safe_options(g, d, cfg) == (d.options, False)


def test_the_mates_share_the_budget_of_the_decision(ruleset, monkeypatch):
    planners = []
    init = _Planner.__init__
    monkeypatch.setattr(_Planner, "__init__", lambda self, *a, **k: (init(self, *a, **k), planners.append(self))[0])
    g, d, taken = beside_the_exit(ruleset)
    planners.clear()
    assert len(filtered(g, d, FRAGILE)[0]) == len(d.options) - len(taken)
    needed = sum(p.nodes for p in planners)
    assert len(planners) == 2 and all(p.nodes for p in planners)
    planners.clear()
    cfg = replace(FRAGILE, table_safety_node_budget=needed - 1)
    assert safe_options(g, d, cfg) == (d.options, False)  # the mate's ways out are not known: nothing is removed for it
    assert sum(p.nodes for p in planners) == needed - 1

    g = blocked(ruleset)
    d = ship_turn(g)
    planners.clear()
    filtered(g, d)
    needed = sum(p.nodes for p in planners)
    planners.clear()
    safe_options(g, d, replace(CFG, table_safety_node_budget=needed - 1))
    assert len(planners) == 2 and sum(p.nodes for p in planners) == needed - 1


# ---- the four games in which a ship was lost to its own fleet mate (Task 8) ----

LOST = Path(__file__).parent / "data" / "own_fleet_block"  # the games' records and scenarios


@pytest.mark.parametrize(("name", "answers", "seats", "activations"), [
    # how many answers come before the activation that decided it; the ships the owner could activate
    ("core-seed0", 131, ("beginner@hyperpassive", "beginner"), (SHIP_A, SHIP_B)),
    ("empire-rebels-seed28", 465, ("habit", "habit"), (("ship", 0), ("ship", 1))),
    ("empire-rebels-seed109", 463, ("habit", "habit"), (("ship", 0), ("ship", 1))),
    ("empire-rebels-seed190", 464, ("habit", "habit"), (("ship", 0), ("ship", 1))),
])
def test_a_ship_once_lost_to_its_own_fleet_mate_is_not_lost_again(name, answers, seats, activations):
    record = GameRecord.from_json((LOST / f"{name}.json").read_text())
    scenario = load_scenario(LOST / f"{name}.scenario.toml")
    # Fed to a new game, not to ``replay``, which refuses a record made with other data files.
    g = new_game(load_ruleset(record.ruleset_id, features=dict(record.features)), scenario, record.seed,
                 auto_single=False)
    for _ in apply_answers(g, record.answers[:answers], partial=True):
        pass
    d = g.current()
    assert d.kind == "activate_ship" and tuple(payloads(d)) == activations
    players = [make_seat(seat, record.seed, player) for player, seat in enumerate(seats)]
    for player, seat in enumerate(players):
        seat.begin_game(g.ctx, player)
    while (d := g.current()) is not None:
        if isinstance(d, Chance):
            g.resolve_chance()
        else:
            g.apply(players[d.player].choose(g.observe(d.player), d))
    assert [off_table(g, player) for player in (0, 1)] == [0, 0]
