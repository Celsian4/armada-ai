from __future__ import annotations

import math
import random
from dataclasses import replace

import pytest

from armada.bots.habits import (
    RULES,
    _attack_damage,
    _course_score,
    _is_useful,
    expected_damage,
    habit_choice,
    nearest_enemy_distance,
)
from armada.bots.profiles import load_habits
from armada.data.cards import BATTERY_COLORS
from armada.engine.game import Game
from armada.engine.setup import new_game
from armada.engine.steps import Chance, Decision, Option
from armada.geometry.ranges import distance_band_of
from armada.rules.attack import ATTACK
from armada.rules.blocks import BLOCK_CHOICE, CHOOSE_NONE
from armada.rules.flow.activation import BOTH, DIAL, NOT_NOW, TOKEN
from armada.rules.flow.attack import NO_CRITICAL, STANDARD, SpendDefenseToken
from armada.rules.flow.maneuver import Move, ShipOverlap
from armada.rules.flow.ship_phase import PASS
from armada.rules.registry import TOKEN_OPTION
from armada.rules.windows import DONE
from armada.scenarios.scenario import load_scenario
from tests.bots.conftest import SCENARIO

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
    g, d = game_at("attack_target", seed=1)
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
    from armada.bots.dice_value import _DIE_DAMAGE, die_expected_damage

    g, _ = game_at("set_dial", 0)
    first = die_expected_damage(g.ctx, "red")
    assert id(g.ctx.ruleset.dice) in _DIE_DAMAGE
    assert die_expected_damage(g.ctx, "red") == first


COURSE_DECISIONS = 30


def course_score_on_a_clone(g, uid, payload, cfg):
    """The course score as it was before ``move_end``: play the payload and its Move on a clone, then measure there."""
    c = g.clone()
    c.apply(payload)
    step = c.state.stack.pop()
    assert isinstance(step, Move)
    assert step.run(c.state, c.ctx) is None
    ship = ship_by(c, uid)
    area = c.ctx.play_area
    gap = min(min(x, y, area.width_mm - x, area.depth_mm - y) for x, y in ship.placed(c.ctx.shapes).base)
    penalty = cfg.offboard_penalty * (ship.destroyed or gap < cfg.edge_margin_mm)
    penalty += cfg.offboard_penalty * isinstance(c.state.stack[-1] if c.state.stack else None, ShipOverlap)
    return -penalty - (d if (d := nearest_enemy_distance(c, uid)) != math.inf else 0.0)


def course_decisions(ruleset, limit):
    """The first ``limit`` course decisions of seeded games whose every decision is answered at random (random
    courses lead ships to the table edge and onto each other, which the habits avoid)."""
    found, seed = 0, 0
    while True:
        g, rng = new_game(ruleset, load_scenario(SCENARIO), seed), random.Random(seed)
        while (p := g.current()) is not None:
            if isinstance(p, Chance):
                g.resolve_chance()
                continue
            if p.kind == "course":
                yield g, p
                found += 1
                if found == limit:
                    return
            g.apply(rng.choice(p.options).payload)
        seed += 1


def test_course_score_does_not_clone(game_at, monkeypatch):
    g, d = game_at("course", seed=0)

    def no_clone(self):
        raise AssertionError("scoring a course copied the game")

    monkeypatch.setattr(Game, "clone", no_clone)
    ask(g, d)


def test_course_choice_unchanged(ruleset):
    penalties = set()
    for g, d in course_decisions(ruleset, COURSE_DECISIONS):
        uid = dict(d.context)["ship"]
        scores = [course_score_on_a_clone(g, uid, o.payload, CFG) for o in d.options]
        assert [_course_score(g, uid, o.payload, CFG) for o in d.options] == scores
        assert ask(g, d) == d.options[scores.index(max(scores))].payload
        penalties |= {round(-s / CFG.offboard_penalty) for s in scores}  # distances are far below one penalty
    assert {0, 1} <= penalties  # clear and penalised courses are both compared


# ---- damage card choices (built decisions: a ship of a live game, the card's choice asked of the right player) ----

def card_choice(game_at, prompt, options, player=None):
    """A ``prompt`` block choice about the first ship of a live game; returns (game, ship, decision)."""
    g, d = game_at("set_dial", 0)
    ship = ship_of(g, d)
    return g, ship, Decision(ship.owner if player is None else player, BLOCK_CHOICE, prompt,
                             tuple(Option(p, str(p)) for p in options), context=(("ship", ship.uid),))


def test_comm_noise_reduces_speed_at_top_speed_else_changes_dial(game_at):
    g, ship, d = card_choice(game_at, "comm_noise", ("speed", "dial"))
    top = max(g.ctx.cards[ship.card_id].speed_chart)
    ship.speed = top
    assert ask(g, d) == "speed"
    ship.speed = top - 1
    assert ask(g, d) == "dial"
    one = replace(d, options=d.options[:1])  # only what is on offer can be answered
    assert ask(g, one) == "speed"


def test_command_is_one_the_ship_has_no_use_for(game_at):
    g, ship, d = card_choice(game_at, "command", ("navigate", "squadron", "repair", "concentrate_fire"))
    assert set(o.payload for o in d.options) <= set(g.ctx.ruleset.rules.commands)
    useful = [o.payload for o in d.options if _is_useful(g, ship, o.payload, CFG)]
    assert useful and ask(g, d) not in useful
    ship.shields = {z: 0 for z in ship.shields}  # shields low: repair is useful too
    assert _is_useful(g, ship, "repair", CFG) and not _is_useful(g, ship, ask(g, d), CFG)
    assert ask(g, replace(d, options=tuple(Option(c, c) for c in useful))) in useful  # nothing else on offer


def test_shield_failure_takes_the_zones_with_most_shields(game_at):
    g, ship, d = card_choice(game_at, "shielded_hull_zone", ())
    zones = list(ship.shields)
    ship.shields = {z: i + 1 for i, z in enumerate(zones)}
    d = replace(d, options=tuple(Option(z, z) for z in zones) + (Option(CHOOSE_NONE, "none"),))
    assert ask(g, d) == zones[-1]
    d2 = replace(d, options=tuple(o for o in d.options if o.payload != zones[-1]))
    assert ask(g, d2) == zones[-2]
    assert ask(g, replace(d, options=d.options[-1:])) == CHOOSE_NONE


def test_crew_panic_takes_damage_while_shields_hold(game_at):
    g, ship, d = card_choice(game_at, "crew_panic", ("damage", "discard_dial"))
    zone = next(iter(ship.shields))
    ship.shields = {z: 0 for z in ship.shields}
    ship.shields[zone] = CFG.crew_panic_discard_when_shields_below
    assert ask(g, d) == "damage"
    ship.shields[zone] = CFG.crew_panic_discard_when_shields_below - 1
    assert ask(g, d) == "discard_dial"


def test_injured_crew_discards_the_least_valued_token_held(game_at):
    g, ship, d = card_choice(game_at, "own_defense_token", ())
    order = CFG.injured_crew_token_order
    ship.tokens = [(order[-1], "ready"), (order[1], "ready"), (order[0], "exhausted")]
    d = replace(d, options=tuple(Option(i, str(i)) for i in range(3)))
    assert ask(g, d) == 2  # order[0] is discarded before order[1] and order[-1]
    ship.tokens = [(order[-1], "ready"), (order[-1], "ready")]
    assert ask(g, replace(d, options=d.options[:2])) == 0  # the first of equal tokens


def test_projector_tie_zone_follows_the_order(game_at):
    g, ship, d = card_choice(game_at, "lose_most_shielded_zone", ())
    order = CFG.projector_tie_zone_order
    zones = [z for z in order if z in ship.shields]
    assert set(zones) == set(ship.shields)
    d = replace(d, options=tuple(Option(z, z) for z in reversed(order)))
    assert ask(g, d) == order[0]
    assert ask(g, replace(d, options=tuple(o for o in d.options if o.payload != order[0]))) == order[1]


def test_remove_die_to_roll_drops_the_weakest_color(game_at):
    g, d = game_at("set_dial", 0)
    colors = tuple(g.ctx.ruleset.dice.dice)
    d = Decision(d.player, BLOCK_CHOICE, "remove_die_to_roll", tuple(Option(c, c) for c in colors))
    mean = {c: expected_damage(g.ctx, tuple(int(c == k) for k in BATTERY_COLORS)) for c in colors}
    assert mean[ask(g, d)] == min(mean.values())


def test_damage_card_habits_are_named_in_the_ruleset(ruleset):
    zones = set(ruleset.rules.hull_zones)
    assert set(CFG.projector_tie_zone_order) == zones
    assert CFG.crew_panic_discard_when_shields_below > 0
    tokens = {k.removeprefix("defense_token.") for k in ruleset.entries if k.startswith("defense_token.")}
    assert set(CFG.injured_crew_token_order) == tokens


# ---- defense tokens of the larger catalog ----

def defense(game_at, *tokens):
    """A live spend_defense_token decision whose defender holds exactly ``tokens``, all ready and all offered
    (built, so that each token's own condition does not depend on the position)."""
    g, d = game_at("spend_defense_token", seed=0)
    defender = ship_by(g, g.state.bindings[ATTACK].defender)
    defender.tokens = [(t, "ready") for t in tokens]
    options = tuple(Option((TOKEN_OPTION, i), t) for i, t in enumerate(tokens)) + (Option(DONE, "done"),)
    return g, replace(d, options=options)


def spent(d, answer):
    return next(o.label for o in d.options if o.payload == answer)


def test_scatter_is_spent_before_brace_and_ends_the_spending(game_at):
    g, d = game_at("spend_defense_token", seed=0)
    defender = ship_by(g, g.state.bindings[ATTACK].defender)
    defender.tokens = [("brace", "ready"), ("scatter", "ready")]
    pool_of(g, *([faces_with(g.ctx, 1)] * CFG.brace_damage_threshold))
    g.state.bindings[ATTACK] = replace(g.state.bindings[ATTACK], locked_tokens=())
    g.state.stack.append(SpendDefenseToken())  # ask again, for the changed tokens
    g._pending = None
    d = g.current()
    answer = ask(g, d)
    assert spent(d, answer) == "scatter"
    g.apply(answer)
    d = g.current()
    assert d.kind == "spend_defense_token"  # brace is still on offer
    assert ask(g, d) == DONE


def test_scatter_waits_for_the_brace_threshold(game_at):
    g, d = defense(game_at, "scatter")
    pool_of(g, *([faces_with(g.ctx, 1)] * (CFG.brace_damage_threshold - 1)))
    assert ask(g, d) == DONE


def test_salvo_is_spent_whenever_damage_is_coming(game_at):
    g, d = defense(game_at, "salvo")
    pool_of(g, faces_with(g.ctx, 1))
    assert spent(d, ask(g, d)) == "salvo"
    pool_of(g, ("black", "blank"))
    assert ask(g, d) == DONE


def test_no_token_is_spent_without_damage_even_at_a_zero_threshold(game_at):
    g, d = defense(game_at, *CFG.token_order)
    pool_of(g)
    assert habit_choice(g, d, replace(CFG, brace_damage_threshold=0), random.Random(0)) == DONE


def test_contain_is_spent_only_against_a_critical_icon(game_at):
    g, d = defense(game_at, "contain")
    hit, crit = faces_with(g.ctx, 1), faces_with(g.ctx, 0, 1)
    pool_of(g, *([hit] * CFG.brace_damage_threshold))
    assert ask(g, d) == DONE
    pool_of(g, crit, *([hit] * CFG.brace_damage_threshold))
    assert spent(d, ask(g, d)) == "contain"
    g.state.bindings[ATTACK] = replace(g.state.bindings[ATTACK], spent_dice=(0,))  # the critical icon is spent
    assert ask(g, d) == DONE
    pool_of(g, *([hit] * CFG.brace_damage_threshold))
    any_pool = replace(CFG, contain_only_against_critical=False)
    assert spent(d, habit_choice(g, d, any_pool, random.Random(0))) == "contain"


def test_contain_is_spent_on_a_single_critical_die_below_the_brace_threshold(game_at):
    g, d = defense(game_at, "contain")
    pool_of(g, faces_with(g.ctx, 0, 1))  # one critical die: damage 1, below the brace threshold
    assert _attack_damage(g, g.state.bindings[ATTACK]) == 1 < CFG.brace_damage_threshold
    assert spent(d, ask(g, d)) == "contain"


def test_contain_is_kept_when_the_attacker_cannot_resolve_a_critical(game_at, monkeypatch):
    g, d = defense(game_at, "contain")
    pool_of(g, *([faces_with(g.ctx, 0, 1)] * CFG.brace_damage_threshold))
    monkeypatch.setattr("armada.rules.checks.may_resolve_critical", lambda *a: False)
    assert ask(g, d) == DONE
