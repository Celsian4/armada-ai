from __future__ import annotations

import math
import random
from dataclasses import replace

import pytest

from armada.bots.escape import SIDES, Escape, escape_level, navigate_ready
from armada.bots.habits import (
    KIND_RANKINGS,
    RULES,
    _course_penalty,
    _edge_gap,
    _straight_escape,
    _wanted_dial,
    course_ranking,
    course_safety_ranking,
    expected_damage,
    habit_choice,
    nearest_enemy_distance,
)
from armada.bots.profiles import load_habits
from armada.data.cards import BATTERY_COLORS
from armada.engine.steps import Chance, Decision, Option
from armada.geometry.maneuver import final_pose
from armada.geometry.overlap import inside_play_area
from armada.geometry.ranges import distance_band_of
from armada.rules.attack import ATTACK
from armada.rules.blocks import CHOOSE_NONE
from armada.rules.flow.activation import BOTH, DIAL, NOT_NOW, TOKEN
from armada.rules.flow.attack import NO_CRITICAL, STANDARD
from armada.rules.flow.maneuver import ShipOverlap
from armada.rules.flow.ship_phase import PASS
from armada.rules.windows import DONE

CFG = load_habits()


def ask(g, d, seed=0):
    answer = habit_choice(g, d, CFG, random.Random(seed))
    assert answer in [o.payload for o in d.options]
    return answer


def ship_of(g, d):
    return next(s for s in g.state.ships if s.uid == dict(d.context)["ship"])


def pool_of(g, *faces_by_color):
    """Replace the running attack's pool with (color, face) pairs and return the attack."""
    g.state.bindings[ATTACK] = replace(g.state.bindings[ATTACK], pool=tuple(faces_by_color), spent_dice=(), damage=None)


def faces_with(ctx, hits, crits=0):
    """A face of the ruleset's dice showing exactly the given hit and crit icons: (color, face)."""
    for color, spec in ctx.ruleset.dice.dice.items():
        for face in spec.faces:
            icons = ctx.ruleset.dice.icons[face]
            if icons.get("hit", 0) == hits and icons.get("crit", 0) == crits and not icons.get("accuracy", 0):
                return color, face
    raise AssertionError("no such face")


# ---- helpers ----

def test_nearest_enemy_distance_matches_geometry(game_at):
    g, d = game_at("set_dial", 0)
    uid = dict(d.context)["ship"]
    distance = nearest_enemy_distance(g, uid)
    assert 0 < distance < math.inf
    for s in g.state.ships:
        if s.owner != ship_of(g, d).owner:
            s.destroyed = True
    assert nearest_enemy_distance(g, uid) == math.inf


def test_expected_damage_reads_dice_data(game_at, ruleset):
    g, _ = game_at("set_dial", 0)
    dice = ruleset.dice
    for i, color in enumerate(BATTERY_COLORS):
        faces = dice.dice[color].faces
        mean = sum(dice.icons[f].get("hit", 0) + dice.icons[f].get("crit", 0) for f in faces) / len(faces)
        one = tuple(int(i == j) for j in range(3))
        assert expected_damage(g.ctx, one) == pytest.approx(mean)
    assert expected_damage(g.ctx, (0, 0, 0)) == 0
    assert expected_damage(g.ctx, (2, 1, 3)) == pytest.approx(
        2 * expected_damage(g.ctx, (1, 0, 0)) + expected_damage(g.ctx, (0, 1, 0))
        + 3 * expected_damage(g.ctx, (0, 0, 1)))


# ---- command phase ----

def test_set_dial_far_navigates(game_at):
    g, d = game_at("set_dial", seed=0)  # opening: fleets far apart
    band = distance_band_of(nearest_enemy_distance(g, dict(d.context)["ship"]), g.ctx.measurements)
    assert band is None or band > CFG.engage_distance_band  # the test's premise
    assert ask(g, d) == CFG.dial_far


def test_set_dial_repairs_when_shields_low(game_at):
    g, d = game_at("set_dial", seed=0)
    ship = ship_of(g, d)
    zone = next(z for z, n in g.ctx.cards[ship.card_id].shields.items() if n > 0)
    ship.shields[zone] = math.floor(CFG.repair_shield_fraction * g.ctx.cards[ship.card_id].shields[zone])
    assert ask(g, d) == CFG.dial_repair


def test_set_dial_engages_when_enemy_in_range(game_at):
    g, d = game_at("set_dial", seed=0)
    ship = ship_of(g, d)
    enemy = next(s for s in g.state.ships if s.owner != ship.owner)
    enemy.pose = ship.pose  # on top of each other: distance 0
    assert ask(g, d) == CFG.dial_near


def test_set_dial_falls_back_to_first_option_when_command_missing(game_at):
    g, d = game_at("set_dial", seed=0)
    other = Decision(d.player, d.kind, d.prompt, tuple(o for o in d.options if o.payload != CFG.dial_far),
                     d.context)
    assert ask(g, other) == other.options[0].payload


# ---- activation ----

def test_activate_ship_picks_closest_to_an_enemy(game_at):
    g, d = game_at("activate_ship", seed=0)
    ships = [o.payload for o in d.options if o.payload != PASS]
    nearest = min(ships, key=lambda p: nearest_enemy_distance(g, p[1]))
    assert ask(g, d) == nearest


def test_activate_ship_passes_only_when_nothing_useful(game_at):
    g, d = game_at("activate_ship", seed=0)
    with_pass = Decision(d.player, d.kind, d.prompt, d.options + (Option(PASS, "pass"),), d.context)
    assert ask(g, with_pass) != PASS  # ships can still move
    for s in g.state.ships:
        s.speed = 0
        s.pose = s.pose._replace(x=-1e6 if s.owner == 0 else 1e6)  # nobody in anybody's range
    assert ask(g, with_pass) == PASS
    never = replace(CFG, pass_when_nothing_useful=False)
    assert habit_choice(g, with_pass, never, random.Random(0)) != PASS
    assert ask(g, d) != PASS  # no pass offered: a ship is activated


def test_dial_or_token_keeps_useful_dial_and_banks_the_rest(game_at):
    g, d = game_at("dial_or_token", seed=0)
    ship = ship_of(g, d)
    ship.command_tokens.clear()
    useful = Decision(d.player, d.kind, CFG.dial_far, d.options, d.context)  # far: the far dial is the useful one
    assert ask(g, useful) == DIAL
    useless = Decision(d.player, d.kind, CFG.dial_near, d.options, d.context)
    assert any(o.payload == TOKEN for o in d.options)
    assert ask(g, useless) == TOKEN


def test_use_command_uses_both_halves_when_it_can(game_at):
    g, d = game_at("use_command", seed=0)
    both = Decision(d.player, d.kind, d.prompt, (Option(DIAL, DIAL), Option(TOKEN, TOKEN), Option(BOTH, BOTH),
                                                 Option(NOT_NOW, NOT_NOW)), d.context)
    assert ask(g, both) == BOTH
    one = Decision(d.player, d.kind, d.prompt, (Option(TOKEN, TOKEN), Option(NOT_NOW, NOT_NOW)), d.context)
    assert ask(g, one) == TOKEN


def test_discard_command_token_keeps_the_useful_one(game_at):
    g, d = game_at("discard_command_token", seed=2)
    band = distance_band_of(nearest_enemy_distance(g, dict(d.context)["ship"]), g.ctx.measurements)
    useful = CFG.dial_near if band is not None and band <= CFG.engage_distance_band else CFG.dial_far
    commands = [o.payload for o in d.options]
    assert useful in commands or len(commands) > 1
    answer = ask(g, d)
    if useful in commands and len(commands) > 1:
        assert answer != useful


# ---- attack ----

def test_defense_token_spent_over_threshold(game_at):
    g, d = game_at("spend_defense_token", seed=0)
    names = {o.label for o in d.options if o.payload != DONE}
    big = faces_with(g.ctx, 1)
    pool_of(g, *([big] * CFG.brace_damage_threshold))
    expected = next(n for n in CFG.token_order if n in names)
    assert next(o.label for o in d.options if o.payload == ask(g, d)) == expected


def test_defense_token_declined_under_threshold(game_at):
    g, d = game_at("spend_defense_token", seed=0)
    pool_of(g, faces_with(g.ctx, 1))
    names = {o.label for o in d.options if o.payload != DONE}
    eager = [n for n in CFG.token_order if n in names and n in CFG.eager_tokens]
    answer = ask(g, d)
    if CFG.brace_damage_threshold > 1:
        assert (answer == DONE) == (not eager)
        if eager:
            assert next(o.label for o in d.options if o.payload == answer) == eager[0]
    pool_of(g, ("black", "blank"))
    assert ask(g, d) == DONE  # no damage coming: nothing worth spending


def test_defense_token_uses_total_once_made(game_at):
    g, d = game_at("spend_defense_token", seed=0)
    pool_of(g, ("black", "blank"))
    g.state.bindings[ATTACK] = replace(g.state.bindings[ATTACK], damage=CFG.brace_damage_threshold)
    assert ask(g, d) != DONE


def test_accuracy_locks_in_configured_order(game_at):
    g, d = game_at("spend_accuracy", seed=0)
    defender = next(s for s in g.state.ships if s.uid == g.state.bindings[ATTACK].defender)
    locks = {defender.tokens[o.payload[1]][0]: o.payload for o in d.options if o.payload != DONE}
    expected = next((locks[n] for n in CFG.accuracy_order if n in locks), d.options[0].payload)
    assert ask(g, d) == expected
    assert ask(g, d) != DONE


def test_critical_effect_takes_the_standard_one(game_at):
    g, d = game_at("critical_effect", seed=0)
    assert {o.payload for o in d.options} == {STANDARD, NO_CRITICAL}
    assert ask(g, d) == STANDARD


def test_remove_obstructed_die_drops_the_weakest(game_at):
    g, d = game_at("remove_obstructed_die", seed=0)
    value = {o.payload: expected_damage(g.ctx, tuple(int(c == o.payload[1]) for c in BATTERY_COLORS))
             for o in d.options}
    assert value[ask(g, d)] == min(value.values())


def test_redirect_amount_takes_as_much_as_allowed(game_at):
    g, d = game_at("redirect_amount", seed=0)
    assert ask(g, d) == max(o.payload for o in d.options)


# ---- block choices and other options ----

def block(game_at, prompt, seeds=range(40)):
    for seed in seeds:
        try:
            for skip in range(6):
                g, d = game_at("block_choice", seed, skip)
                if d.prompt == prompt:
                    return g, d
        except AssertionError:
            continue
    pytest.skip(f"no seed reaches {prompt!r}")


def test_redirect_zone_has_the_most_shields(game_at):
    g, d = block(game_at, "adjacent_hull_zone")
    defender = next(s for s in g.state.ships if s.uid == g.state.bindings[ATTACK].defender)
    answer = ask(g, d)
    assert defender.shields[answer] == max(defender.shields[o.payload] for o in d.options)


def test_attack_die_attacker_rerolls_worst_defender_cancels_best(game_at):
    g, d = block(game_at, "attack_die")
    a = g.state.bindings[ATTACK]
    hit, none = faces_with(g.ctx, 1), ("black", "blank")
    pool = (hit, none, hit, none)
    pool_of(g, *pool)
    options = tuple(Option(i, str(i)) for i in range(len(pool)))
    attacker = next(s for s in g.state.ships if s.uid == a.attacker).owner
    mine = Decision(attacker, d.kind, d.prompt, options, d.context)
    theirs = Decision(1 - attacker, d.kind, d.prompt, options, d.context)
    assert ask(g, mine) == 1  # a die showing nothing
    assert ask(g, theirs) == 0  # a die showing damage
    optional = Decision(1 - attacker, d.kind, d.prompt, options + (Option(CHOOSE_NONE, "none"),), d.context)
    assert ask(g, optional) == 0
    pool_of(g, none, none)
    assert ask(g, Decision(1 - attacker, d.kind, d.prompt, options[:2] + (Option(CHOOSE_NONE, "none"),), d.context)) \
        == CHOOSE_NONE


def test_color_in_pool_prefers_the_strongest_die(game_at):
    g, d = block(game_at, "color_in_pool")
    value = {o.payload: expected_damage(g.ctx, tuple(int(c == o.payload) for c in BATTERY_COLORS)) for o in d.options}
    best = ask(g, d)
    assert value[best] == max(value.values())


def test_discard_damage_card_prefers_faceup(game_at):
    g, d = block(game_at, "discard_damage_card")
    answer = ask(g, d)
    if any(o.payload[0] == "faceup" for o in d.options):
        assert answer[0] == "faceup"


def test_spend_points_follows_repair_order(game_at):
    g, d = game_at("spend_points", seed=0)
    items = {o.payload[1]: o.payload for o in d.options if o.payload != DONE}
    assert items
    expected = next((items[n] for n in CFG.repair_order if n in items), d.options[0].payload)
    assert ask(g, d) == expected


def test_spend_points_stops_when_nothing_is_wanted(game_at):
    g, d = game_at("spend_points", seed=0)
    cfg = replace(CFG, repair_order=())
    assert habit_choice(g, d, cfg, random.Random(0)) == d.options[0].payload


def test_use_effect_takes_an_offered_effect(game_at):
    g, d = game_at("use_effect", seed=1)
    answer = ask(g, d)
    assert answer != DONE or all(o.payload == DONE for o in d.options)


# ---- the policy as a whole ----

def test_unknown_kind_answers_legally(game_at):
    g, _ = game_at("set_dial", 0)
    d = Decision(0, "made_up_kind", "?", (Option("a", "a"), Option("b", "b")))
    assert habit_choice(g, d, CFG, random.Random(1)) in ("a", "b")


def test_unknown_kind_uses_the_given_generator(game_at):
    g, _ = game_at("set_dial", 0)
    d = Decision(0, "made_up_kind", "?", tuple(Option(i, str(i)) for i in range(20)))
    picks = [habit_choice(g, d, CFG, random.Random(s)) for s in range(30)]
    assert len(set(picks)) > 1
    assert picks == [habit_choice(g, d, CFG, random.Random(s)) for s in range(30)]


def test_every_rule_names_a_registered_kind(ruleset):
    from armada.rules import registry

    assert set(RULES) <= set(registry.DECISION_KINDS)


def play_with_habits(ruleset, seed, rng_seed, limit=None):
    from armada.engine.setup import new_game
    from armada.scenarios.scenario import load_scenario

    g = new_game(ruleset, load_scenario("core_learn"), seed)
    rng, made, kinds = random.Random(rng_seed), [], set()
    while (p := g.current()) is not None and (limit is None or len(made) < limit):
        if isinstance(p, Chance):
            g.resolve_chance()
            continue
        answer = habit_choice(g, p, CFG, rng)
        assert answer in [o.payload for o in p.options], (p.kind, p.prompt, answer)
        made.append(answer)
        kinds.add(p.kind)
        g.apply(answer)
    return made, kinds, g


@pytest.mark.parametrize("seed", range(6))
def test_whole_games_finish_with_legal_answers(ruleset, seed):
    _, kinds, g = play_with_habits(ruleset, seed, seed)
    assert g.is_over()
    assert set(RULES) & kinds  # the rules were actually consulted


def test_choice_is_deterministic_given_rng(ruleset):
    first, _, _ = play_with_habits(ruleset, 3, 7)
    again, _, _ = play_with_habits(ruleset, 3, 7)
    assert len(first) >= 50
    assert first == again


# ---- movement and attacks ----

def test_course_moves_toward_enemy(game_at):
    from tests.bots.conftest import advance_past_move

    for seed in range(3):
        g, d = game_at("course", seed=seed)
        uid = dict(d.context)["ship"]
        before = nearest_enemy_distance(g, uid)
        p = ask(g, d)
        c = g.clone()
        c.apply(p)
        advance_past_move(c, uid)
        assert nearest_enemy_distance(c, uid) <= before


def test_course_ranking_first_is_course_choice(game_at):
    cfg = load_habits()
    for seed in range(3):
        g, d = game_at("course", seed=seed)
        ranking = course_ranking(g, d, cfg)
        assert sorted(map(repr, ranking)) == sorted(repr(o.payload) for o in d.options)
        assert len(ranking) == len(d.options)
        assert ranking[0] == ask(g, d)


def test_course_all_bad_still_answers(game_at):
    g, d = game_at("course", seed=0)
    ship = ship_of(g, d)
    area = g.ctx.play_area
    ship.pose = ship.pose._replace(x=1.0, y=area.depth_mm / 2, heading=math.pi)  # on the edge, facing out
    g._pending = None
    d2 = g.current()
    assert d2.kind == "course"
    assert ask(g, d2) in [o.payload for o in d2.options]


def test_course_avoids_the_table_edge(game_at):
    g, d = game_at("course", seed=0)
    ship = ship_of(g, d)
    chosen = ask(g, d)
    c = g.clone()
    c.apply(chosen)
    c.state.stack.pop().run(c.state, c.ctx)
    area = c.ctx.play_area
    x, y = ship_by(c, ship.uid).pose.x, ship_by(c, ship.uid).pose.y
    assert CFG.edge_margin_mm < x < area.width_mm - CFG.edge_margin_mm
    assert CFG.edge_margin_mm < y < area.depth_mm - CFG.edge_margin_mm


def ship_by(g, uid):
    return next(s for s in g.state.ships if s.uid == uid)


def test_course_scores_do_not_touch_the_game(game_at):
    g, d = game_at("course", seed=1)
    before = (g.state.history[:], [s.pose for s in g.state.ships], len(g.state.stack))
    ask(g, d)
    assert (g.state.history, [s.pose for s in g.state.ships], len(g.state.stack)) == before


def test_change_speed_follows_distance(game_at):
    g, d = game_at("change_speed", seed=0)
    speeds = [o.payload for o in d.options]
    uid = dict(d.context)["ship"]
    band = distance_band_of(nearest_enemy_distance(g, uid), g.ctx.measurements)
    in_range = band is not None and band <= CFG.engage_distance_band
    assert ask(g, d) == (min(speeds) if in_range else max(speeds))


def test_add_yaw_none_unless_configured(game_at):
    g, d = game_at("add_yaw", seed=0)
    assert ask(g, d) == ("none",)
    on = replace(CFG, use_yaw=True)
    assert habit_choice(g, d, on, random.Random(0)) == ("joint", 0)


def test_attack_zone_picks_most_dice(game_at):
    g, d = game_at("attack_zone", seed=0)
    ship = ship_of(g, d)
    battery = g.ctx.cards[ship.card_id].battery
    zones = [o.payload[1] for o in d.options if o.payload != ("none",)]
    best = max(expected_damage(g.ctx, battery[z]) for z in zones)
    assert expected_damage(g.ctx, battery[ask(g, d)[1]]) == best


def test_attack_target_fewest_hull_then_lowest_uid(game_at):
    g, d = game_at("attack_target", seed=0)
    uids = [o.payload[1] for o in d.options]
    left = {u: g.ctx.cards[ship_by(g, u).card_id].hull - len(ship_by(g, u).faceup) - len(ship_by(g, u).facedown)
            for u in uids}
    assert ask(g, d)[1] == min(uids, key=lambda u: (left[u], u))
    ship_by(g, uids[-1]).faceup.extend(["x"] * left[uids[-1]])  # the last target is nearly dead, so it wins
    assert ask(g, d)[1] == uids[-1]


def test_defending_zone_lowest_shields(game_at):
    g, d = game_at("defending_zone", seed=0)
    defender = ship_by(g, dict(d.context)["defender"])
    zones = [o.payload[1] for o in d.options]
    defender.shields[zones[-1]] = 0
    assert ask(g, d)[1] == zones[-1]
    assert defender.shields[ask(g, d)[1]] == min(defender.shields[z] for z in zones)


@pytest.mark.parametrize("kind", ["overlap_closest", "obstacle_order"])
def test_questions_without_preference_take_the_first(kind):
    d = Decision(0, kind, "q", (Option(("ship", 5), "a"), Option(("ship", 6), "b")))
    assert RULES[kind](None, d, CFG, random.Random(0)) == ("ship", 5)


def test_die_damage_is_cached_per_ruleset(game_at):
    from armada.bots.habits import _DIE_DAMAGE, die_expected_damage

    g, _ = game_at("set_dial", 0)
    first = die_expected_damage(g.ctx, "red")
    assert id(g.ctx.ruleset.dice) in _DIE_DAMAGE
    assert die_expected_damage(g.ctx, "red") == first


def test_course_lookahead_rejects_a_top_step_that_is_not_the_move(game_at):
    from armada.bots.habits import _course_score
    g, d = game_at("course", seed=0)
    uid = dict(d.context)["ship"]
    real_clone = g.clone

    def clone_with_other_top_step():
        c = real_clone()
        c.apply = lambda payload: c.state.stack.append(object())  # a step that is not the Move
        return c

    g.clone = clone_with_other_top_step
    with pytest.raises(RuntimeError, match="Move"):
        _course_score(g, uid, d.options[0].payload, CFG)


# ---- escape check: course and dial ----

# Course scenes, as (speed, heading in radians, x in mm, y in mm) of the ship's centre on the 914.4 mm table, with the
# enemies on the far side. Every course end is on the table. In TRAPPED_SCENE one end is TRAPPED and the rest
# NEEDS_NAVIGATE (no course of this ship's short chart ends FREE beside a TRAPPED one); in NAVIGATE_SCENE one is
# NEEDS_NAVIGATE and the rest FREE.
TRAPPED_SCENE = (2, 0.0, 690.0, 90.0)
NAVIGATE_SCENE = (1, math.pi / 8, 750.0, 120.0)
SPEED = 1  # the speed of the straight maneuver in the dial scenes
ENEMY_OFFSET_MM = 400.0  # the enemy stands this far beyond the end of the course the old rule should pick


def place_ship(g, ship, x, speed, heading=0.0, y=None):
    ship.pose = ship.pose._replace(x=x, y=g.ctx.play_area.depth_mm / 2 if y is None else y, heading=heading)
    ship.speed = speed
    g._pending = None
    return g.current()


def end_of(g, uid, payload):
    c = g.clone()
    c.apply(payload)
    c.state.stack.pop().run(c.state, c.ctx)
    return ship_by(c, uid), c


def level_after(g, uid, payload, command=CFG.escape_command):
    ship, c = end_of(g, uid, payload)
    return escape_level(c.ctx, ship, command)


def edge_scene(game_at, scene):
    """``(game, course decision, uid)`` with the ship at ``scene`` and no command to navigate with."""
    speed, heading, x, y = scene
    g, d = game_at("course", seed=0)
    uid = dict(d.context)["ship"]
    ship = ship_by(g, uid)
    ship.command_tokens.clear()
    ship.dials.clear()
    for other in g.state.ships:
        if other.uid != uid:
            area = g.ctx.play_area
            other.pose = other.pose._replace(x=area.width_mm - x, y=area.depth_mm - y)  # the far side of the table
    d = place_ship(g, ship, x, speed, heading, y)
    assert d.kind == "course"
    return g, d, uid


def put_enemies_beyond(g, uid, payload):
    """Move every enemy ship ENEMY_OFFSET_MM past the end of ``payload``, on the line from the ship's start to it,
    so that course ends nearest the enemy."""
    end, _ = end_of(g, uid, payload)
    start = ship_by(g, uid).pose
    run = math.hypot(end.pose.x - start.x, end.pose.y - start.y)
    for s in g.state.ships:
        if s.owner != ship_by(g, uid).owner:
            s.pose = end.pose._replace(x=end.pose.x + ENEMY_OFFSET_MM * (end.pose.x - start.x) / run,
                                       y=end.pose.y + ENEMY_OFFSET_MM * (end.pose.y - start.y) / run)


def test_course_avoids_trapped_end_position(game_at):
    g, d, uid = edge_scene(game_at, TRAPPED_SCENE)
    levels = {o.payload: level_after(g, uid, o.payload) for o in d.options}
    trapped = next(p for p, lv in levels.items() if lv is Escape.TRAPPED)
    assert any(lv is not Escape.TRAPPED for lv in levels.values())  # the test's premise
    put_enemies_beyond(g, uid, trapped)
    flat = replace(CFG, escape_course=False, edge_margin_mm=0.0)
    assert habit_choice(g, d, flat, random.Random(0)) == trapped  # the old rule is drawn to it
    on = replace(flat, escape_course=True)
    ship_by(g, uid).command_tokens.append(on.escape_command)  # a navigate in hand: the other ends cost nothing
    assert level_after(g, uid, habit_choice(g, d, on, random.Random(0))) is not Escape.TRAPPED


def test_course_needs_navigate_ok_when_navigate_ready(game_at):
    g, d, uid = edge_scene(game_at, NAVIGATE_SCENE)
    levels = {o.payload: level_after(g, uid, o.payload) for o in d.options}
    needing = next(p for p, lv in levels.items() if lv is Escape.NEEDS_NAVIGATE)
    assert Escape.FREE in levels.values() and Escape.TRAPPED not in levels.values()  # the test's premise
    put_enemies_beyond(g, uid, needing)
    cfg = replace(CFG, escape_course=True, edge_margin_mm=0.0)
    ship = ship_by(g, uid)
    assert not navigate_ready(ship, cfg.escape_command)
    assert level_after(g, uid, habit_choice(g, d, cfg, random.Random(0))) is Escape.FREE  # penalized: a free one wins
    ship.command_tokens.append(cfg.escape_command)
    assert navigate_ready(ship, cfg.escape_command)
    assert habit_choice(g, d, cfg, random.Random(0)) == needing  # not penalized: the nearest wins again


def straight_level(ctx, ship):
    """The worst escape level, over both sides, of the ship's end after a straight maneuver at its speed."""
    placed = ship.placed(ctx.shapes)
    worst = Escape.FREE
    for side in SIDES:
        moved = ship.clone()
        moved.pose = final_pose(placed, ship.speed, (0,) * ship.speed, side, ctx.measurements.tool)
        worst = max(worst, escape_level(ctx, moved, CFG.escape_command))
    return worst


def dial_game(game_at, level):
    """A set_dial decision whose ship, enemy in range, goes straight to an end of ``level``."""
    g, d = game_at("set_dial", seed=0)
    ship = ship_of(g, d)
    ship.dials.clear()
    ship.command_tokens.clear()
    width = g.ctx.play_area.width_mm
    ship.speed = SPEED
    for step in range(int(width)):
        ship.pose = ship.pose._replace(x=width - step, y=g.ctx.play_area.depth_mm / 2, heading=0.0)
        if straight_level(g.ctx, ship) is level:
            break
    else:
        raise AssertionError(f"no pose on the table ends a straight course {level.name}")
    enemy = next(s for s in g.state.ships if s.owner != ship.owner)
    enemy.pose = ship.pose  # on top of each other: in range
    return g, d


def test_set_dial_navigates_when_escape_needs_it(game_at):
    g, d = dial_game(game_at, Escape.NEEDS_NAVIGATE)
    assert _enemy_in_range_of(g, d)
    assert ask(g, d) == CFG.escape_command
    off = replace(CFG, escape_dial=False)
    assert habit_choice(g, d, off, random.Random(0)) == CFG.dial_near


def _enemy_in_range_of(g, d):
    band = distance_band_of(nearest_enemy_distance(g, dict(d.context)["ship"]), g.ctx.measurements)
    return band is not None and band <= CFG.engage_distance_band


def test_set_dial_keeps_old_rule_when_the_straight_course_is_free(game_at):
    g, d = dial_game(game_at, Escape.FREE)
    assert ask(g, d) == CFG.dial_near


def test_set_dial_navigates_when_the_straight_end_is_already_off_the_table(game_at):
    g, d = game_at("set_dial", seed=0)
    ship = ship_of(g, d)
    ship.dials.clear()
    ship.command_tokens.clear()
    ship.speed = SPEED
    placed = ship.placed(g.ctx.shapes)
    tool, area = g.ctx.measurements.tool, g.ctx.play_area
    for step in range(int(area.width_mm)):  # a pose whose straight end is off the table yet grades FREE from there
        ship.pose = ship.pose._replace(x=float(step), y=area.depth_mm / 2, heading=math.pi / 2)
        placed = ship.placed(g.ctx.shapes)
        ends = []
        for side in SIDES:
            moved = ship.clone()
            moved.pose = final_pose(placed, SPEED, (0,) * SPEED, side, tool)
            ends.append(moved)
        if all(not inside_play_area(m.placed(g.ctx.shapes), area, g.ctx.measurements.epsilon_mm) for m in ends) and all(
                escape_level(g.ctx, m, CFG.escape_command) is Escape.FREE for m in ends):
            break
    else:
        raise AssertionError("no pose with a straight end off the table that grades FREE")
    assert _straight_escape(g.ctx, ship, CFG.escape_command) >= Escape.NEEDS_NAVIGATE
    assert ask(g, d) == CFG.escape_command


def test_set_dial_stationary_ship_is_not_asked_to_escape(game_at):
    g, d = dial_game(game_at, Escape.NEEDS_NAVIGATE)
    ship_of(g, d).speed = 0
    assert ask(g, d) == CFG.dial_near


def test_set_dial_without_the_escape_command_offered_falls_back(game_at):
    g, d = dial_game(game_at, Escape.NEEDS_NAVIGATE)
    other = Decision(d.player, d.kind, d.prompt, tuple(o for o in d.options if o.payload != CFG.escape_command),
                     d.context)
    assert ask(g, other) == CFG.dial_near


def old_course_score(g, uid, payload, cfg):
    """The course score as it was before the escape check: the end near the edge or on a ship, and the distance."""
    c = g.clone()
    c.apply(payload)
    c.state.stack.pop().run(c.state, c.ctx)
    ship = ship_by(c, uid)
    penalty = cfg.offboard_penalty * (ship.destroyed or _edge_gap(c, ship) < cfg.edge_margin_mm)
    penalty += cfg.offboard_penalty * isinstance(c.state.stack[-1] if c.state.stack else None, ShipOverlap)
    d = nearest_enemy_distance(c, uid)
    return -penalty - (d if d != math.inf else 0.0)


@pytest.mark.parametrize("seed", range(3))
def test_escape_switches_off_restores_old_choices(game_at, seed):
    off = replace(CFG, escape_dial=False, escape_course=False)
    g, d = game_at("set_dial", seed=seed)
    assert habit_choice(g, d, off, random.Random(0)) == _wanted_dial(g, ship_of(g, d), off)
    g, d = game_at("course", seed=seed)
    uid = dict(d.context)["ship"]
    scores = [old_course_score(g, uid, o.payload, off) for o in d.options]
    assert habit_choice(g, d, off, random.Random(0)) == d.options[scores.index(max(scores))].payload


def test_escape_switches_off_ignore_a_trapped_end(game_at):
    g, d, uid = edge_scene(game_at, TRAPPED_SCENE)
    off = replace(CFG, escape_dial=False, escape_course=False, edge_margin_mm=0.0)
    trapped = next(o.payload for o in d.options if level_after(g, uid, o.payload) is Escape.TRAPPED)
    put_enemies_beyond(g, uid, trapped)
    assert habit_choice(g, d, off, random.Random(0)) == trapped


# ---- leaving the table, and the safety ranking ----

EDGE_SCENE = (2, math.pi / 2, 60.0, None)  # (speed, heading, x, y): one course ends on the table near the edge, the rest off it


def on_table(g, uid, payload):
    ship, c = end_of(g, uid, payload)
    return inside_play_area(ship.placed(c.ctx.shapes), c.ctx.play_area, c.ctx.measurements.epsilon_mm)


def leaving_scene(game_at):
    """A course decision with on-table and off-table ends, all carrying the edge penalty, and the enemies placed
    beyond an off-table end so that the distance term favours it."""
    speed, heading, x, y = EDGE_SCENE
    g, d = game_at("course", seed=0)
    uid = dict(d.context)["ship"]
    ship = ship_by(g, uid)
    ship.command_tokens.clear()  # no navigate ready: only its next dial counts
    ship.dials.clear()
    d = place_ship(g, ship, x, speed, heading, y)
    inside = [o.payload for o in d.options if on_table(g, uid, o.payload)]
    outside = [o.payload for o in d.options if not on_table(g, uid, o.payload)]
    assert inside and outside  # the test's premise
    put_enemies_beyond(g, uid, outside[0])
    return g, d, uid, inside, outside


def test_leaving_the_table_ranks_below_every_on_table_course(game_at):
    g, d, uid, inside, outside = leaving_scene(game_at)
    assert ask(g, d) in inside
    free = replace(CFG, leave_table_penalty=0.0)  # without the new term the nearer, off-table end ties and wins
    assert habit_choice(g, d, free, random.Random(0)) in outside
    worst_inside = max(_course_penalty(g, uid, p, CFG) for p in inside)
    assert worst_inside > 0  # the on-table ends carry the other penalties
    assert worst_inside <= 3 * CFG.offboard_penalty < CFG.leave_table_penalty  # the dominance inequality
    assert all(_course_penalty(g, uid, p, CFG) >= CFG.leave_table_penalty > worst_inside for p in outside)


def test_safety_ranking_is_every_course_lowest_penalty_first_in_option_order(game_at):
    for seed in range(3):
        g, d = game_at("course", seed=seed)
        uid = dict(d.context)["ship"]
        ranking = course_safety_ranking(g, d, CFG)
        assert sorted(map(repr, ranking)) == sorted(repr(o.payload) for o in d.options)
        penalties = {o.payload: _course_penalty(g, uid, o.payload, CFG) for o in d.options}
        assert [penalties[p] for p in ranking] == sorted(penalties.values())
        zero = [o.payload for o in d.options if penalties[o.payload] == 0]
        assert ranking[:len(zero)] == zero  # the safe ones come first, in option order


def test_safety_ranking_ignores_the_enemy_distance(game_at):
    g, d, uid, _, outside = leaving_scene(game_at)
    free = replace(CFG, leave_table_penalty=0.0)  # the off-table end's only extra cost is gone: distance can decide
    near = course_safety_ranking(g, d, free)
    put_enemies_beyond(g, uid, outside[0])
    assert course_safety_ranking(g, d, free) == near
    assert course_ranking(g, d, free)[0] in outside  # the habit's own order does follow the distance


def test_search_orders_courses_by_safety():
    assert KIND_RANKINGS["course"] is course_safety_ranking
