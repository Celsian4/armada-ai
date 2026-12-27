import json
from dataclasses import replace

import pytest

from armada.data.cards import load_ship_card
from armada.engine.deck import RESHUFFLE, sample_reshuffle
from armada.engine.game import EngineContext, Game
from armada.engine.state import DeckState, ShipState
from armada.engine.steps import Chance, Decision
from armada.geometry.primitives import Pose
from armada.rules import blocks, registry
from armada.rules.attack import ROLL, RollPool
from armada.rules.blocks import AttackState, RunBlocks, dice_samplers, run_deferred
from armada.rules.entries import entries_for
from armada.rules.registry import ParamType
from armada.rules.windows import DONE, MomentEntry, OpenMoment
from armada.rulesets.data import dice_spec, game_rules
from armada.rulesets.loader import RulesetError, load_raw_ruleset
from tests.rules.helpers import bare_state, compile_with_stub_flow
from tests.rules.test_compiler import SPEC_EXAMPLES, raw_with

# A test-owned ship card, so expectations below follow from these values, not from vendored card data.
TOY = replace(load_ship_card("cr90-corvette-a"), ship_id="toy-ship", engineering=2,
              shields={"front": 2, "right": 2, "rear": 1, "left": 2},
              speed_chart={1: (2,), 2: (1, 2), 3: (0, 1, 2), 4: (0, 1, 1, 2)})
# Ruleset data (dice faces, hull zone order, minimum speed): expectations derive from these, never restate them.
_BASE = load_raw_ruleset("amg-1.6.0")
RULES = game_rules(_BASE)
DICE = dice_spec(_BASE).dice


def in_zone_order(*zones):
    """``zones`` in the ruleset's hull zone order (the canonical option order)."""
    return tuple(z for z in RULES.hull_zones if z in zones)


def in_dice_order(*colors):
    return tuple(c for c in DICE if c in colors)


def faces(color):
    """The distinct faces of a die, as a Chance lists them."""
    return tuple(sorted(set(DICE[color].faces)))


SLICE_1 = ("choose", "if", "at", "change_speed", "add_yaw", "add_dice", "reroll_die", "cancel_die", "halve_damage",
           "redirect_damage", "suffer_damage", "deal_damage_card", "discard_damage_card", "gain_points",
           "spend_points", "move_shield", "recover_shield")
# Sorted by name, as RunBlocks keeps them.
ATTACK = (("attacker", 2), ("attacking_zone", "rear"), ("defender", 1), ("defending_zone", "front"),
          ("pool", "pool"), ("range", "long"))
OBSTACLE = (("obstacle", 0), ("owner", 0), ("ship", 1))
SHIP = (("owner", 0), ("ship", 1))


def ship(uid=1, owner=0, speed=2, shields=None, faceup=(), facedown=()):
    return ShipState(uid=uid, owner=owner, card_id=TOY.ship_id, pose=Pose(0.0, 0.0, 0.0), speed=speed,
                     shields=dict(shields or TOY.shields), tokens=[], dials=[], revealed_dial=None,
                     command_tokens=[], faceup=list(faceup), facedown=list(facedown), resolved_commands=[],
                     activated=False, destroyed=False)


def attack(**kw):
    base = dict(attacker=2, defender=1, attacking_zone="rear", defending_zone="front", range="long",
                obstructed=False, pool=(), locked=(), spent_types=(), damage=None, redirects=(), deferred=())
    return AttackState(**{**base, **kw})


def compiled(tmp_path, rules):
    """The rules compiled with the base ruleset's flow, so damage blocks reach the damage module by slot."""
    return compile_with_stub_flow(raw_with(tmp_path, rules, flow=json.dumps(list(_BASE.flow))))


def game(tmp_path, rules, *, stack=(), ships=None, atk=None, draw=("a", "b", "c"), discards=((), ()), bindings=None):
    rs = compiled(tmp_path, rules)
    ctx = EngineContext(ruleset=rs, cards={TOY.ship_id: TOY},
                        samplers={**dice_samplers(rs.dice), RESHUFFLE: sample_reshuffle}, entries_for=entries_for)
    b = dict(bindings or {})
    if atk is not None:
        b["attack"] = atk
    ships = ships if ships is not None else [ship(1, owner=1 if atk else 0), ship(2, owner=0)]
    g = bare_state(stack=stack, ships=ships, decks=[DeckState(list(draw), *map(list, discards))],
                   bindings=b)
    return Game(g, ctx)


def entry(kind, when, steps):
    return f'[{kind}.t]\nwhen = "{when}"\nsteps = [ {steps} ]\n'


def run(kind, when, steps, binds, tmp_path, **kw):
    return game(tmp_path, entry(kind, when, steps), stack=[RunBlocks(f"{kind}.t", "steps", 0, binds)], **kw)


def payloads(p):
    return tuple(o.payload for o in p.options)


def the_ship(gm, uid=1):
    return next(s for s in gm.state.ships if s.uid == uid)


# ---- registration and compiling against real blocks ----

def test_slice_1_blocks_registered_with_schemas():
    assert set(SLICE_1) <= set(registry.BLOCKS)
    assert registry.BLOCKS["halve_damage"].params == {"round": ParamType.STR}
    assert registry.BLOCKS["redirect_damage"].params == {"to": ParamType.NAME}
    assert registry.BLOCKS["suffer_damage"].params == {"zone": ParamType.NAME, "amount": ParamType.VALUE}
    assert registry.BLOCKS["deal_damage_card"].params == {"faceup": ParamType.BOOL, "count": ParamType.INT}
    assert registry.BLOCKS["spend_points"].params == {"pool": ParamType.STR, "menu": ParamType.MENU}
    assert registry.BLOCKS["reroll_die"].params == {"die": ParamType.NAME}


def test_spec_examples_compile_against_real_blocks(tmp_path):
    out = compiled(tmp_path, SPEC_EXAMPLES)
    assert list(out.entries) == ["command.repair", "defense_token.brace", "defense_token.redirect", "obstacle.debris"]
    assert out.entries["obstacle.debris"].steps[1].name == "suffer_damage"


def test_hull_zones_are_data(tmp_path):
    rules = compiled(tmp_path, "").rules
    assert (rules.hull_zones, rules.min_speed) == (("front", "right", "rear", "left"), 0)


def test_dice_samplers_draw_faces_from_game_rng(tmp_path):
    rs = compiled(tmp_path, "")
    samplers = dice_samplers(rs.dice)
    assert sorted(samplers) == sorted([f"die:{c}" for c in rs.dice.dice] + [ROLL])
    gm = game(tmp_path, "")
    faces = {samplers["die:red"](gm.state, gm.state.rng) for _ in range(200)}
    assert faces == set(rs.dice.dice["red"].faces)


def test_roll_sampler_rolls_the_pending_pool_in_order(tmp_path):
    colors = tuple(DICE)
    gm = game(tmp_path, "", stack=[RollPool(colors)], atk=attack())
    p = gm.current()
    assert (p.kind, p.outcomes, p.sampler) == (ROLL, None, ROLL)
    gm.resolve_chance()
    pool = gm.state.bindings["attack"].pool
    assert tuple(c for c, _ in pool) == colors and all(f in DICE[c].faces for c, f in pool)
    with pytest.raises(ValueError, match="no attack roll"):
        dice_samplers(gm.ctx.ruleset.dice)[ROLL](gm.state, gm.state.rng)


def test_roll_outcome_must_be_a_face_of_each_die(tmp_path):
    gm = game(tmp_path, "", stack=[RollPool(("red",))], atk=attack())
    gm.current()
    with pytest.raises(ValueError, match="roll outcome"):
        gm.resolve_chance((faces("blue")[0], faces("blue")[0]))


# ---- choose ----

def test_choose_adjacent_hull_zone_from_front(tmp_path):
    gm = run("defense_token", "attack.spend_defense_tokens",
             '{ choose = "adjacent_hull_zone", who = "defender", save_as = "zone" }', ATTACK, tmp_path, atk=attack())
    d = gm.current()
    assert isinstance(d, Decision) and d.kind == "block_choice" and d.player == 1
    assert set(payloads(d)) == {"left", "right"}
    assert payloads(d) == in_zone_order("left", "right")


def test_choose_continues_with_saved_name_across_decision(tmp_path):
    steps = ('{ choose = "hull_zone", who = "owner", save_as = "zone" }, '
             '{ suffer_damage = { zone = "zone", amount = 2 } }')
    gm = run("obstacle", "ship.overlaps_obstacle", steps, OBSTACLE, tmp_path)
    d = gm.current()
    assert (d.player, payloads(d)) == (0, RULES.hull_zones)
    gm.apply("rear")
    assert gm.current() is None
    s = the_ship(gm)
    assert s.shields["rear"] == 0 and s.facedown == ["a"]
    assert gm.state.decks[0].draw == ["b", "c"]


@pytest.mark.parametrize(("zone", "shields", "facedown"), [("front", 0, []), ("rear", 0, ["a"])])
def test_suffer_damage_takes_shields_first_then_facedown_cards(tmp_path, zone, shields, facedown):
    gm = run("obstacle", "ship.overlaps_obstacle", '{ choose = "hull_zone", who = "owner", save_as = "zone" }, '
             '{ suffer_damage = { zone = "zone", amount = 2 } }', OBSTACLE, tmp_path)
    gm.current()
    gm.apply(zone)
    gm.current()
    assert the_ship(gm).shields[zone] == shields and the_ship(gm).facedown == facedown


def test_choose_attack_die_skips_locked_and_color_in_pool(tmp_path):
    pool = (("red", "hit"), ("black", "blank"), ("red", "blank"))
    steps = ('{ choose = "attack_die", who = "attacker", save_as = "die" }, '
             '{ choose = "color_in_pool", who = "attacker", save_as = "color" }')
    gm = run("defense_token", "attack.resolve_attack_effects", steps, ATTACK, tmp_path,
             atk=attack(pool=pool, locked=(1,)))
    d = gm.current()
    assert (d.player, payloads(d)) == (0, (0, 2))
    gm.apply(2)
    assert payloads(gm.current()) == in_dice_order("black", "red")


def test_choose_with_nothing_to_choose_skips_the_rest_of_its_list(tmp_path):
    """Review Focus 2: no decision without options. The rest of the branch is skipped; the outer list goes on."""
    steps = ('{ if = { range = "long" }, then = [ { choose = "attack_die", who = "defender", save_as = "die" }, '
             '{ cancel_die = "die" }, { halve_damage = "up" } ] }, { halve_damage = "down" }')
    gm = run("defense_token", "attack.spend_defense_tokens", steps, ATTACK, tmp_path,
             atk=attack(pool=(("red", "hit"),), locked=(0,), damage=5))
    assert gm.current() is None
    a = gm.state.bindings["attack"]
    assert (a.pool, a.damage) == ((("red", "hit"),), 2)  # only the outer halve_damage (down) ran


def test_choose_attack_die_skips_spent_accuracy_dice(tmp_path):
    gm = run("defense_token", "attack.spend_defense_tokens",
             '{ choose = "attack_die", who = "defender", save_as = "die" }', ATTACK, tmp_path,
             atk=attack(pool=(("red", "accuracy"), ("red", "hit"), ("red", "hit")), spent_dice=(0,)))
    assert payloads(gm.current()) == (1, 2)


def test_choose_excludes_a_saved_choice(tmp_path):
    steps = ('{ choose = "hull_zone", who = "owner", save_as = "a" }, '
             '{ choose = "hull_zone", who = "owner", save_as = "b", exclude = "a" }')
    gm = run("obstacle", "ship.overlaps_obstacle", steps, OBSTACLE, tmp_path)
    first = RULES.hull_zones[0]
    gm.apply(first)
    assert payloads(gm.current()) == tuple(z for z in RULES.hull_zones if z != first)


def test_choose_exclude_must_be_bound(tmp_path):
    bad = entry("obstacle", "ship.overlaps_obstacle",
                '{ choose = "hull_zone", who = "owner", save_as = "b", exclude = "nope" }')
    with pytest.raises(RulesetError) as e:
        compiled(tmp_path, bad)
    assert (e.value.entry, e.value.field) == ("obstacle.t", "steps[0].exclude")


def test_choose_damage_card_and_joint(tmp_path):
    steps = ('{ choose = "damage_card", who = "owner", save_as = "card" }, '
             '{ choose = "joint", who = "owner", save_as = "joint" }')
    gm = run("obstacle", "activation.after_reveal", steps, SHIP, tmp_path,
             ships=[ship(speed=3, faceup=["x"], facedown=["y", "z"])])
    assert payloads(gm.current()) == (("faceup", 0, "x"), ("facedown", 0), ("facedown", 1))
    gm.apply(("facedown", 1))
    assert payloads(gm.current()) == (0, 1, 2)


# ---- if / at ----

@pytest.mark.parametrize(("speed", "points"), [(2, 11), (3, 15)])
def test_if_runs_chosen_branch_then_continues(tmp_path, speed, points):
    steps = ('{ if = { speed = 2 }, then = [ { gain_points = { pool = "p", amount = 1 } } ], '
             'else = [ { gain_points = { pool = "p", amount = 5 } } ] }, { gain_points = { pool = "p", amount = 10 } }')
    gm = run("obstacle", "ship.overlaps_obstacle", steps, OBSTACLE, tmp_path, ships=[ship(speed=speed)])
    assert gm.current() is None
    assert gm.state.bindings[("points", "p")] == points


def test_at_defers_with_saved_names_to_later_moment(tmp_path):
    gm = game(tmp_path, SPEC_EXAMPLES, atk=attack(damage=4),
              stack=[RunBlocks("defense_token.redirect", "steps", 0, ATTACK)])
    gm.current()
    gm.apply("left")
    assert gm.current() is None
    saved = tuple(sorted(ATTACK + (("zone", "left"),)))
    assert gm.state.bindings["attack"].deferred == (
        ("attack.apply_damage", "defense_token.redirect", "steps[1].do", saved),)
    assert run_deferred(gm.state, gm.ctx, "attack.damage_totaled", ATTACK) == ()
    later = run_deferred(gm.state, gm.ctx, "attack.apply_damage", ATTACK)
    assert later == (RunBlocks("defense_token.redirect", "steps[1].do", 0, saved),)
    assert gm.state.bindings["attack"].deferred == ()
    gm.state.stack.extend(reversed(later))
    d = gm.current()
    assert (d.kind, d.player, payloads(d)) == ("redirect_amount", 1, (0, 1, 2))
    gm.apply(1)
    assert gm.state.bindings["attack"].redirects == (("left", 1),)


def test_at_outside_an_attack_raises(tmp_path):
    # The compiler only lets attack-moment entries defer to attack moments; at run time the attack must exist.
    gm = run("defense_token", "attack.spend_defense_tokens",
             '{ at = "attack.apply_damage", do = [ { halve_damage = "up" } ] }', ATTACK, tmp_path)
    with pytest.raises(ValueError, match="attack"):
        gm.current()


# ---- ship blocks ----

@pytest.mark.parametrize(("speed", "options"), [
    (2, (1, 2, 3)),
    (4, (3, 4)),  # 4 is the toy chart's top speed
    (RULES.min_speed, (RULES.min_speed, RULES.min_speed + 1)),  # never below the ruleset's minimum
])
def test_change_speed_offers_speeds_within_by_on_the_chart(tmp_path, speed, options):
    gm = run("obstacle", "activation.after_reveal", "{ change_speed = 1 }", SHIP, tmp_path, ships=[ship(speed=speed)])
    d = gm.current()
    assert (d.kind, d.player, payloads(d)) == ("change_speed", 0, options)
    gm.apply(options[-1])
    assert the_ship(gm).speed == options[-1]


def test_add_yaw_accumulates_for_the_maneuver(tmp_path):
    gm = run("obstacle", "activation.after_reveal", "{ add_yaw = 1 }, { add_yaw = 1 }", SHIP, tmp_path)
    assert gm.current() is None
    assert gm.state.bindings[("added_yaw", 1)] == 2


# ---- dice ----

def test_add_dice_rolls_one_chance_per_die(tmp_path):
    gm = run("defense_token", "attack.resolve_attack_effects", '{ add_dice = { count = 2, color = "blue" } }',
             ATTACK, tmp_path, atk=attack(pool=(("red", "hit"),)))
    c = gm.current()
    assert isinstance(c, Chance) and c.sampler == "die:blue" and c.outcomes == faces("blue")
    face = faces("blue")[-1]
    gm.resolve_chance(face)
    assert isinstance(gm.current(), Chance)
    gm.resolve_chance()
    assert gm.current() is None
    pool = gm.state.bindings["attack"].pool
    assert pool[:2] == (("red", "hit"), ("blue", face)) and pool[2][0] == "blue" and len(pool) == 3


def test_add_dice_of_a_chosen_color(tmp_path):
    steps = ('{ choose = "color_in_pool", who = "attacker", save_as = "color" }, '
             '{ add_dice = { count = 1, color = "color" } }')
    gm = run("defense_token", "attack.resolve_attack_effects", steps, ATTACK, tmp_path,
             atk=attack(pool=(("red", "hit"), ("black", "blank"))))
    gm.current()
    gm.apply("black")
    assert gm.current().sampler == "die:black"
    gm.resolve_chance(faces("black")[-1])
    assert gm.state.bindings["attack"].pool[-1] == ("black", faces("black")[-1])


def test_add_dice_takes_a_value(tmp_path):
    gm = run("defense_token", "attack.resolve_attack_effects",
             '{ add_dice = { count = { half = 3, round = "up" }, color = "red" } }', ATTACK, tmp_path, atk=attack())
    while isinstance(gm.current(), Chance):
        gm.resolve_chance()
    assert [c for c, _ in gm.state.bindings["attack"].pool] == ["red", "red"]


def rerolling(tmp_path, count, **kw):
    """The defender (player 1) may reroll up to ``count`` dice of a pool of three."""
    pool = (("red", "hit"), ("blue", "crit"), ("black", "hit"))
    return run("defense_token", "attack.spend_defense_tokens",
               f'{{ reroll_dice = {{ count = {count}, who = "defender" }} }}', ATTACK, tmp_path,
               atk=attack(pool=pool, **kw))


def test_reroll_dice_asks_for_one_at_a_time_and_then_rolls_all_of_them(tmp_path):
    gm = rerolling(tmp_path, 2)
    d = gm.current()
    assert (d.kind, d.player, payloads(d)) == ("reroll_dice", 1, (0, 1, 2, DONE))
    assert dict(d.context) == {**dict(ATTACK), "chosen": (), "left": 2}
    gm.apply(2)
    d = gm.current()
    assert payloads(d) == (0, 1, DONE)  # no die twice
    assert dict(d.context) == {**dict(ATTACK), "chosen": (2,), "left": 1}
    assert gm.state.bindings["attack"].pool[2] == ("black", "hit")  # nothing is rolled before the last is chosen
    gm.apply(0)
    rolled = []
    for color in ("black", "red"):
        assert gm.current().sampler == f"die:{color}"
        rolled.append((color, faces(color)[0]))
        gm.resolve_chance(faces(color)[0])
    assert gm.current() is None
    assert gm.state.bindings["attack"].pool == (rolled[1], ("blue", "crit"), rolled[0])


def test_reroll_dice_stops_when_the_player_is_done(tmp_path):
    gm = rerolling(tmp_path, 3)
    gm.current()
    gm.apply(1)
    gm.current()
    gm.apply(DONE)
    assert gm.current().sampler == "die:blue"
    gm.resolve_chance()
    assert gm.current() is None
    gm = rerolling(tmp_path, 3)
    gm.current()
    gm.apply(DONE)
    assert gm.current() is None


def test_reroll_dice_offers_no_locked_or_spent_die_and_asks_nothing_without_one(tmp_path):
    gm = rerolling(tmp_path, 3, locked=(0,), spent_dice=(1,))
    assert payloads(gm.current()) == (2, DONE)
    gm.apply(2)
    assert gm.current().sampler == "die:black"  # none is left, so no more is asked
    assert rerolling(tmp_path, 1, locked=(0, 1, 2)).current() is None
    assert rerolling(tmp_path, 0).current() is None


def test_reroll_die_replaces_the_face(tmp_path):
    steps = '{ choose = "attack_die", who = "defender", save_as = "die" }, { reroll_die = "die" }'
    gm = run("defense_token", "attack.spend_defense_tokens", steps, ATTACK, tmp_path,
             atk=attack(pool=(("red", "hit"), ("blue", "crit"), ("black", "hit")), locked=(0,)))
    d = gm.current()
    assert (d.player, payloads(d)) == (1, (1, 2))
    gm.apply(1)
    assert gm.current().sampler == "die:blue"
    gm.resolve_chance(faces("blue")[0])
    assert gm.state.bindings["attack"].pool == (("red", "hit"), ("blue", faces("blue")[0]), ("black", "hit"))


def test_cancel_die_removes_it_and_shifts_locks(tmp_path):
    steps = '{ choose = "attack_die", who = "defender", save_as = "die" }, { cancel_die = "die" }'
    gm = run("defense_token", "attack.spend_defense_tokens", steps, ATTACK, tmp_path,
             atk=attack(pool=(("red", "hit"), ("blue", "crit"), ("black", "hit")), locked=(2,)))
    assert payloads(gm.current()) == (0, 1)
    gm.apply(0)
    assert gm.current() is None
    a = gm.state.bindings["attack"]
    assert (a.pool, a.locked) == ((("blue", "crit"), ("black", "hit")), (1,))


def test_cancel_die_shifts_spent_dice(tmp_path):
    steps = '{ choose = "attack_die", who = "defender", save_as = "die" }, { cancel_die = "die" }'
    gm = run("defense_token", "attack.spend_defense_tokens", steps, ATTACK, tmp_path,
             atk=attack(pool=(("red", "hit"), ("blue", "accuracy")), spent_dice=(1,)))
    assert gm.current() is None  # the only choosable die (0) is chosen automatically
    assert gm.state.bindings["attack"].spent_dice == (0,)


def test_cancel_all_dice_empties_the_pool(tmp_path):
    gm = run("defense_token", "attack.spend_defense_tokens", "{ cancel_all_dice = {} }", ATTACK, tmp_path,
             atk=attack(pool=(("red", "hit"), ("blue", "accuracy"), ("black", "hit")), locked=(2,), spent_dice=(1,)))
    assert gm.current() is None
    a = gm.state.bindings["attack"]
    assert (a.pool, a.locked, a.spent_dice) == ((), (), ())


def test_prevent_critical_records_the_effect(tmp_path):
    gm = run("defense_token", "attack.spend_defense_tokens", '{ prevent_critical = { effect = "standard" } }',
             ATTACK, tmp_path, atk=attack())
    assert gm.current() is None
    assert gm.state.bindings["attack"].prevented_criticals == ("standard",)


def test_prevent_critical_needs_an_effect(tmp_path):
    with pytest.raises(RulesetError, match="effect"):
        compiled(tmp_path, entry("defense_token", "attack.spend_defense_tokens", "{ prevent_critical = {} }"))


def test_locked_die_cannot_be_rerolled(tmp_path):
    gm = game(tmp_path, entry("defense_token", "attack.spend_defense_tokens", '{ reroll_die = "defending_zone" }'),
              atk=attack(pool=(("red", "hit"),), locked=(0,)),
              stack=[RunBlocks("defense_token.t", "steps", 0, (*ATTACK[:3], ("defending_zone", 0), *ATTACK[4:]))])
    with pytest.raises(ValueError, match="locked"):
        gm.current()


# ---- damage ----

@pytest.mark.parametrize(("rounding", "damage"), [("up", 3), ("down", 2)])
def test_halve_damage(tmp_path, rounding, damage):
    gm = run("defense_token", "attack.damage_totaled", f'{{ halve_damage = {{ round = "{rounding}" }} }}', ATTACK,
             tmp_path, atk=attack(damage=5))
    assert gm.current() is None
    assert gm.state.bindings["attack"].damage == damage


@pytest.mark.parametrize(("damage", "redirects", "options"), [
    (5, (), (0, 1, 2)),  # capped by the toy card's 2 left shields
    (1, (), (0, 1)),  # capped by the damage
    (2, (("right", 1),), (0, 1)),  # capped by the damage not yet redirected
    (5, (("left", 1),), (0, 1)),  # capped by the left shields less the damage already redirected there
])
def test_redirect_damage_caps_at_shields_and_remaining_damage(tmp_path, damage, redirects, options):
    steps = ('{ choose = "adjacent_hull_zone", who = "defender", save_as = "zone" }, '
             '{ redirect_damage = { to = "zone" } }')
    gm = run("defense_token", "attack.apply_damage", steps, ATTACK, tmp_path,
             atk=attack(damage=damage, redirects=redirects))
    gm.current()
    gm.apply("left")
    d = gm.current()
    assert (d.kind, d.player, payloads(d)) == ("redirect_amount", 1, options)
    gm.apply(options[-1])
    assert gm.state.bindings["attack"].redirects == redirects + (("left", options[-1]),)


def test_deal_damage_card_faceup_draws_the_top_card(tmp_path):
    steps = '{ deal_damage_card = { faceup = true, count = 1 } }, { deal_damage_card = { faceup = false, count = 2 } }'
    gm = run("obstacle", "ship.overlaps_obstacle", steps, OBSTACLE, tmp_path)
    assert gm.current() is None
    s = the_ship(gm)
    assert (s.faceup, s.facedown, gm.state.decks[0].draw) == (["a"], ["b", "c"], [])


def test_damage_blocks_use_defender_in_an_attack(tmp_path):
    gm = run("defense_token", "attack.apply_damage", "{ deal_damage_card = { faceup = true, count = 1 } }", ATTACK,
             tmp_path, atk=attack())
    gm.current()
    assert the_ship(gm, 1).faceup == ["a"] and the_ship(gm, 2).faceup == []


def test_deal_from_the_owners_deck(tmp_path):
    gm = run("obstacle", "ship.overlaps_obstacle", "{ deal_damage_card = { faceup = false, count = 1 } }",
             OBSTACLE, tmp_path, ships=[ship(owner=1)])
    gm.state.decks.append(DeckState(["p1"], [], []))
    gm.state.deck_of_player = (0, 1)
    gm.current()
    assert the_ship(gm).facedown == ["p1"] and gm.state.decks[0].draw == ["a", "b", "c"]


def test_deal_damage_card_reshuffles_first_when_the_deck_runs_out(tmp_path):
    """The rest of the deal and the rest of the block list wait for the reshuffle (Review Focus 4)."""
    steps = '{ deal_damage_card = { faceup = false, count = 2 } }, { deal_damage_card = { faceup = true, count = 1 } }'
    gm = run("obstacle", "ship.overlaps_obstacle", steps, OBSTACLE, tmp_path, draw=("a",), discards=(("d",), ("e",)))
    p = gm.current()
    assert p.kind == RESHUFFLE and the_ship(gm).facedown == ["a"]
    gm.resolve_chance(("e", "d"))
    assert gm.current() is None
    s = the_ship(gm)
    assert (s.facedown, s.faceup, gm.state.decks[0]) == (["a", "e"], ["d"], DeckState([], [], []))


def test_suffer_damage_reshuffles_then_draws(tmp_path):
    zone = RULES.hull_zones[0]
    steps = ('{ choose = "hull_zone", who = "owner", save_as = "zone" }, '
             f'{{ suffer_damage = {{ zone = "zone", amount = {TOY.shields[zone] + 1} }} }}')
    gm = run("obstacle", "ship.overlaps_obstacle", steps, OBSTACLE, tmp_path, draw=(), discards=(("d",), ()))
    gm.current()
    gm.apply(zone)
    p = gm.current()
    assert p.kind == RESHUFFLE and the_ship(gm).shields[zone] == 0
    gm.resolve_chance()
    assert gm.current() is None and the_ship(gm).facedown == ["d"]


def test_damage_with_no_cards_anywhere_raises(tmp_path):
    gm = run("obstacle", "ship.overlaps_obstacle", "{ deal_damage_card = { faceup = true, count = 1 } }",
             OBSTACLE, tmp_path, draw=())
    with pytest.raises(ValueError, match="no damage cards"):
        gm.current()


@pytest.mark.parametrize(("pick", "faceup", "facedown", "pile"), [
    (("faceup", 0, "x"), [], ["y", "z"], ("discard_faceup", ["x"])),
    (("facedown", 1), ["x"], ["y"], ("discard_facedown", ["z"])),
])
def test_discard_damage_card(tmp_path, pick, faceup, facedown, pile):
    gm = run("obstacle", "activation.after_reveal", "{ discard_damage_card = {} }", SHIP, tmp_path,
             ships=[ship(faceup=["x"], facedown=["y", "z"])])
    d = gm.current()
    assert (d.player, payloads(d)) == (0, (("faceup", 0, "x"), ("facedown", 0), ("facedown", 1)))
    gm.apply(pick)
    assert gm.current() is None
    s = the_ship(gm)
    assert (s.faceup, s.facedown, getattr(gm.state.decks[0], pile[0])) == (faceup, facedown, pile[1])


# ---- points, shields ----

@pytest.mark.parametrize(("half", "points"), [("dial", 2), ("token", 1)])
def test_gain_points_from_repair(tmp_path, half, points):
    gm = game(tmp_path, SPEC_EXAMPLES, stack=[RunBlocks("command.repair", half, 0, SHIP)])
    assert gm.current() is None
    assert gm.state.bindings[("points", "repair")] == points


def test_spend_points_offers_affordable_items_and_loops_until_done(tmp_path):
    gm = game(tmp_path, SPEC_EXAMPLES, stack=[RunBlocks("command.repair", "then", 0, SHIP)],
              ships=[ship(shields={**TOY.shields, "left": 1}, facedown=["y"])], bindings={("points", "repair"): 3})
    d = gm.current()
    assert (d.kind, d.player) == ("spend_points", 0)
    assert payloads(d) == ((1, "move_shield"), (2, "recover_shield"), (3, "discard_damage_card"), DONE)
    gm.apply((2, "recover_shield"))  # only left is below max: recovered without asking
    d = gm.current()
    assert the_ship(gm).shields["left"] == 2 and gm.state.bindings[("points", "repair")] == 1
    assert payloads(d) == ((1, "move_shield"), DONE)
    gm.apply(DONE)
    assert gm.current() is None and gm.state.bindings[("points", "repair")] == 1


def test_spend_points_stops_when_nothing_is_affordable(tmp_path):
    gm = game(tmp_path, SPEC_EXAMPLES, stack=[RunBlocks("command.repair", "then", 0, SHIP)],
              ships=[ship(shields={**TOY.shields, "rear": 0})], bindings={("points", "repair"): 1})
    assert payloads(gm.current()) == ((1, "move_shield"), DONE)
    gm.apply((1, "move_shield"))
    gm.current()
    gm.apply("left")  # from left; rear is the only neighbour below max
    assert gm.current() is None
    assert the_ship(gm).shields == {"front": 2, "right": 2, "rear": 1, "left": 1}
    assert gm.state.bindings[("points", "repair")] == 0


def test_move_shield_from_then_to_an_adjacent_zone_below_max(tmp_path):
    gm = run("obstacle", "activation.after_reveal", "{ move_shield = {} }", SHIP, tmp_path,
             ships=[ship(shields={"front": 2, "right": 2, "rear": 0, "left": 1})])
    d = gm.current()
    assert (d.kind, d.player, payloads(d)) == ("block_choice", 0, in_zone_order("front", "right", "left"))
    gm.apply("front")  # right is at max, so left is the only place to move it to
    assert gm.current() is None
    assert the_ship(gm).shields == {"front": 1, "right": 2, "rear": 0, "left": 2}


def test_recover_shield_offers_zones_below_max(tmp_path):
    gm = run("obstacle", "activation.after_reveal", "{ recover_shield = {} }", SHIP, tmp_path,
             ships=[ship(shields={"front": 1, "right": 2, "rear": 0, "left": 2})])
    assert payloads(gm.current()) == in_zone_order("front", "rear")
    gm.apply("rear")
    assert gm.current() is None and the_ship(gm).shields["rear"] == 1


# ---- entries_for ----

GATHER_RULES = """
[obstacle.debris]
when  = "ship.overlaps_obstacle"
steps = [ { choose = "hull_zone", who = "owner", save_as = "zone" },
          { suffer_damage = { zone = "zone", amount = 2 } } ]
[obstacle.mine]
when = "ship.overlaps_obstacle"
if = { speed = 3 }
optional = true
limit = "once_per_attack"
steps = [ { gain_points = { pool = "p", amount = 1 } } ]
[obstacle.paid]
when = "ship.overlaps_obstacle"
cost = [ { choose = "hull_zone", who = "owner", save_as = "zone" } ]
steps = [ { suffer_damage = { zone = "zone", amount = 1 } } ]
[obstacle.other]
when = "ship.overlaps_ship"
"""


@pytest.fixture
def gatherer(scratch_registry):
    """A toy gatherer in place of the real obstacle one (the scratch registry restores it)."""
    found = []
    scratch_registry.GATHERERS.pop("obstacle", None)

    @registry.entry_gatherer("obstacle")
    def gather(g, ctx, moment, bindings):
        return tuple(found)
    return found


def test_entries_for_builds_moment_entries_and_respects_if(tmp_path, gatherer):
    gatherer.extend([(0, ("debris", 7)), (1, ("mine", 8)), (0, ("other", 9)), (0, ("missing", 1))])
    gm = game(tmp_path, GATHER_RULES, ships=[ship(speed=2)])
    assert entries_for(gm.state, gm.ctx, "ship.overlaps_obstacle", OBSTACLE) == (
        MomentEntry(key=("obstacle.debris", ("debris", 7)), owner=0, optional=False, limit=None,
                    label="obstacle.debris", steps=(RunBlocks("obstacle.debris", "steps", 0, OBSTACLE),)),
    )
    the_ship(gm).speed = 3
    out = entries_for(gm.state, gm.ctx, "ship.overlaps_obstacle", OBSTACLE)
    assert [e.key for e in out] == [("obstacle.debris", ("debris", 7)), ("obstacle.mine", ("mine", 8))]
    assert (out[1].owner, out[1].optional, out[1].limit) == (1, True, "once_per_attack")
    other = entries_for(gm.state, gm.ctx, "ship.overlaps_ship", (("other_ship", 2), *SHIP))
    assert [e.key for e in other] == [("obstacle.other", ("other", 9))]


def test_entries_for_unregistered_kind_gives_nothing(tmp_path, scratch_registry):
    scratch_registry.GATHERERS.pop("obstacle", None)
    gm = game(tmp_path, GATHER_RULES)
    assert entries_for(gm.state, gm.ctx, "ship.overlaps_obstacle", OBSTACLE) == ()


def test_entries_for_uses_the_kinds_step_builder(tmp_path, gatherer):
    """An entry kind may register how its entries become steps; others run their blocks (RunBlocks)."""
    gatherer.extend([(0, ("debris", 7))])
    gm = game(tmp_path, GATHER_RULES)
    built = []

    @registry.entry_steps("obstacle")
    def build(t, key, bindings):
        built.append((t.id, key, bindings))
        return (RunBlocks(t.id, "steps", 1, bindings),)

    (e,) = entries_for(gm.state, gm.ctx, "ship.overlaps_obstacle", OBSTACLE)
    assert built == [("obstacle.debris", ("debris", 7), OBSTACLE)]
    assert e.steps == (RunBlocks("obstacle.debris", "steps", 1, OBSTACLE),)


def test_commands_register_their_step_builder():
    from armada.rules.flow import activation
    assert registry.ENTRY_STEPS[activation.COMMAND] is activation.command_steps


def test_open_moment_runs_gathered_entry_and_cost_names_carry_into_steps(tmp_path, gatherer):
    gatherer.extend([(0, ("paid", 3))])
    gm = game(tmp_path, GATHER_RULES, stack=[OpenMoment("ship.overlaps_obstacle", OBSTACLE)])
    d = gm.current()
    assert d.kind == "block_choice"
    gm.apply("front")
    assert gm.current() is None
    assert the_ship(gm).shields["front"] == 1


def test_runblocks_is_frozen_and_hashable():
    step = RunBlocks("obstacle.t", "steps", 0, OBSTACLE)
    hash(step)
    with pytest.raises(Exception):
        step.pc = 1  # type: ignore[misc]
    assert replace(step, pc=1).pc == 1


def test_resolve_seq_paths(tmp_path):
    rs = compiled(tmp_path, SPEC_EXAMPLES)
    repair, redirect = rs.entries["command.repair"], rs.entries["defense_token.redirect"]
    assert [c.name for c in blocks.resolve_seq(repair, "then[0].menu[2].do")] == ["discard_damage_card"]
    assert [c.name for c in blocks.resolve_seq(redirect, "steps[1].do")] == ["redirect_damage"]
    assert blocks.resolve_seq(repair, "dial") == repair.dial
    for bad in ("nope", "steps[9].do", "then[0].menu", "steps[0", "python"):
        with pytest.raises(ValueError):
            blocks.resolve_seq(repair if "menu" in bad else redirect, bad)


def test_bool_param_is_checked(tmp_path):
    bad = entry("obstacle", "ship.overlaps_obstacle", "{ deal_damage_card = { faceup = 1, count = 1 } }")
    with pytest.raises(RulesetError) as e:
        compiled(tmp_path, bad)
    assert (e.value.entry, e.value.field) == ("obstacle.t", "steps[0].faceup")
