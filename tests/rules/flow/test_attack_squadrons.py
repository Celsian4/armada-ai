"""Ships attack squadrons (squadrons design 7.4), driven through Game with only the maneuver stubbed. Ships and
squadrons are placed so that arcs, ranges and line of sight come from the geometry module; expected numbers come from
the card data and the ruleset."""

from __future__ import annotations

from dataclasses import replace
from functools import lru_cache

import pytest

from armada.data.cards import BATTERY_COLORS, load_ship_card
from armada.data.config import load_measurements
from armada.data.squadrons import load_squadron_card
from armada.engine.game import Game
from armada.engine.steps import Decision
from armada.geometry.primitives import Pose
from armada.geometry.ranges import attack_range
from armada.geometry.shapes import PlacedShip, PlacedSquadron
from armada.rules import checks
from armada.rules.attack import ATTACK, AttackState, attack_state
from armada.rules.conditions import RANGE_BANDS, _squadron, _unit, eval_condition
from armada.rules.engagement import engaged_with
from armada.rules.flow import attack_targets
from armada.rules.flow.activation import gather_commands
from armada.rules.flow.attack import NO_MORE, counts_criticals, pool_damage, squadron_targets
from armada.rules.flow.damage import CheckDestroyed, ReleaseDestruction, damage_squadron, hold_destruction
from armada.rules.flow.end import OVER, GameResult, result
from armada.rules.damage_cards import gather_damage_cards
from armada.rules.spots import why_not
from armada.scenarios.scenario import SquadronPlacement
from armada.view.scene import game_scene
from tests.rules.flow.test_attack import (  # noqa: F401  (flow is a fixture)
    CR90, DONE, DOWN, NONE, UP, VICTORY, X, Y, _doomed, _shape, activate, answer, ask, damage_of, declare, face,
    finish_attack, flow, gap, payloads, place, roll, start, to_tokens,
)
from tests.rules.flow.test_phases import _find

NEBULON = "nebulon-b-escort-frigate"  # two blue anti-squadron dice
MUNIFICENT = "munificent-class-star-frigate"  # a red and a black one
XWING, TIE, CORRAN, WAT = "x-wing-squadron", "tie-fighter-squadron", "corran-horn", "wat-tambor"
M = load_measurements()
FRONT = ("zone", "front")


@lru_cache(maxsize=None)
def ahead(ship, band, dx=0.0):
    """A place in front of ``ship`` at (X, Y), ``dx`` to the side, that its front hull zone has at ``band``."""
    me = PlacedShip(_shape(ship), Pose(X, Y, UP))
    found = [(X + dx, Y + d) for d in range(60, 700)
             if attack_range(me, "front", PlacedSquadron.at((X + dx, Y + d), M), M)[0] == band]
    return tuple(map(float, found[len(found) // 2]))


def against(ship, *squadrons, extra0=(), enemy=None):
    """Player 0's ``ship`` (uid 0) facing these squadrons of player 1, (card, place), whose only ship is out of reach
    (or ``enemy``). The uids of the squadrons follow the ships'."""
    enemy = enemy or place(CR90, X, Y + 3 * gap(VICTORY, CR90, "long"), DOWN)
    placed = tuple(SquadronPlacement(card, *where) for card, where in squadrons)
    return start(((place(ship, X, Y, UP), *extra0), (enemy,)), squadrons=((), placed))


def fire_at(g, uid, zone=FRONT):
    answer(g, "attack_zone", zone)
    answer(g, "attack_target", ("squadron", uid))


def anti_squadron(g, ship, band):
    dice, rank = g.ctx.ruleset.dice.dice, RANGE_BANDS.index
    return tuple(c for c, n in zip(BATTERY_COLORS, load_ship_card(ship).anti_squadron) for _ in range(n)
                 if rank(dice[c].max_range) >= rank(band))


def hits(g):
    return lambda color: face(g, color, hit=1)


def events(g, kind):
    return [e.data for e in g.state.events if e.kind == kind]


# ---- declaring and rolling ----

@pytest.mark.parametrize("band", ["close", "medium", "long"])
def test_a_zone_with_only_squadrons_is_offered_and_rolls_the_anti_squadron_dice_of_that_range(flow, band):
    g = against(MUNIFICENT, (XWING, ahead(MUNIFICENT, band)))
    activate(g)
    assert payloads(ask(g, "attack_zone")) == (FRONT, NONE)
    g.apply(FRONT)
    asked = ask(g, "attack_target")
    assert payloads(asked) == (("squadron", 2),)
    assert dict(asked.context) == {"attacker": 0, "attacking_zone": "front"}
    g.apply(("squadron", 2))
    a = attack_state(g.state)  # no hull zone is asked about
    assert (a.attacker, a.attacking_zone, a.defender, a.defending_zone, a.range, a.obstructed, a.kind) == (
        0, "front", 2, None, band, False, "ship")
    dice = anti_squadron(g, MUNIFICENT, band)
    assert g.current().kind == "roll" and g.state.stack[-1].colors == dice
    assert dice == (("red", "black") if band == "close" else ("red",))  # the black die reaches no farther


def test_a_squadron_out_of_reach_or_out_of_arc_is_no_target(flow):
    beyond = X, Y + M.ruler.long_mm + 200
    g = against(NEBULON, (XWING, ahead(NEBULON, "long")), (XWING, beyond))  # blue dice reach medium range
    activate(g)
    assert payloads(ask(g, "attack_zone")) == (NONE,)
    g = against(NEBULON, (XWING, ahead(NEBULON, "close")))
    assert squadron_targets(g.state, g.ctx, 0, "rear") == ()


def test_own_squadrons_are_no_targets(flow):
    g = against(NEBULON, (XWING, ahead(NEBULON, "close")))
    assert [t.defender for t in squadron_targets(g.state, g.ctx, 0, "front")] == [2]
    g.state.squadrons[0].owner = 0
    assert squadron_targets(g.state, g.ctx, 0, "front") == ()


def test_ships_are_offered_before_squadrons(flow):
    enemy = place(CR90, X, Y + gap(NEBULON, CR90, "medium"), DOWN)
    g = against(NEBULON, (XWING, ahead(NEBULON, "close", -40.0)), (TIE, ahead(NEBULON, "close", 40.0)), enemy=enemy)
    activate(g)
    g.apply(FRONT)
    assert payloads(ask(g, "attack_target")) == (("ship", 1), ("squadron", 2), ("squadron", 3))
    g.apply(("ship", 1))
    assert ask(g, "defending_zone")
    g.apply(FRONT)
    finish_attack(g)  # a ship defended: no other squadron is offered from the same zone
    assert payloads(ask(g, "attack_zone")) == (NONE,)
    assert g.state.bindings[(checks.SHIP_ATTACKS, 0)] == 1


def test_hits_count_and_criticals_do_not(flow):
    g = against(NEBULON, (XWING, ahead(NEBULON, "close")))
    activate(g)
    fire_at(g, 2)
    pick = iter(["hit", "crit"])
    faces = roll(g, lambda c: face(g, c, **{next(pick): 1}))
    assert damage_of(g, faces) == 2
    # No critical effect is offered, and the squadron has no token to spend: the attack is over.
    assert ask(g, "attack_zone")
    squadron, card = _squadron(g.state, 2), load_squadron_card(XWING)
    assert squadron.hull == card.hull - 1 and not squadron.destroyed
    assert events(g, "squadron_damaged") == [(2, 1, card.hull - 1)]
    assert ATTACK not in g.state.bindings


def test_criticals_alone_do_no_damage(flow):
    g = against(NEBULON, (XWING, ahead(NEBULON, "close")))
    activate(g)
    fire_at(g, 2)
    roll(g, lambda c: face(g, c, crit=1))
    assert ask(g, "attack_zone")
    assert _squadron(g.state, 2).hull == load_squadron_card(XWING).hull and events(g, "squadron_damaged") == []


def test_the_scene_totals_what_the_engine_will(flow):
    """The page is told the damage of the pool as it counts: a critical icon does nothing to a squadron."""
    g = against(NEBULON, (CORRAN, ahead(NEBULON, "close")))
    activate(g)
    fire_at(g, 2)
    pick = iter(["hit", "crit"])
    roll(g, lambda c: face(g, c, **{next(pick): 1}))
    assert ask(g, "spend_defense_token")
    a = attack_state(g.state)
    assert not counts_criticals(g.state, g.ctx, a) and pool_damage(g.state, g.ctx, a) == 1
    for view in ("all", 0, 1):
        shown = game_scene(g, view, table=True)["attack"]
        assert (shown["pool_damage"], shown["defending_zone"]) == (1, None)


def between(ship, band):
    """A friendly ship across the line from ``ship`` to a squadron ``ahead`` at ``band``."""
    return place(CR90, X, (Y + ahead(ship, band)[1]) / 2 + 10, 0.0)


def test_obstruction_takes_a_die(flow):
    g = against(NEBULON, (XWING, ahead(NEBULON, "medium")), extra0=(between(NEBULON, "medium"),))
    activate(g)
    fire_at(g, 3)
    assert attack_state(g.state).obstructed
    dice = anti_squadron(g, NEBULON, "medium")
    p = ask(g, "remove_obstructed_die")
    assert (p.player, payloads(p)) == (0, (("die", "blue"),))
    g.apply(("die", "blue"))
    assert len(roll(g, hits(g))) == len(dice) - 1


# ---- more squadrons from the same zone ----

def pair(ship, band="close", **more):
    """Two squadrons side by side in the front arc, uids 2 and 3 (one more with a second friendly ship)."""
    return against(ship, (XWING, ahead(ship, band, -40.0)), (TIE, ahead(ship, band, 40.0)), **more)


def test_two_squadrons_are_attacked_in_one_of_the_two_attacks(flow):
    g = pair(NEBULON)
    activate(g)
    fire_at(g, 3)
    g.state.bindings[used := ("used", "once_per_attack", "toy")] = True
    roll(g, hits(g))
    p = ask(g, "attack_target")  # another target, from the same zone, and not the first again
    assert used not in g.state.bindings  # each is an attack of its own
    assert payloads(p) == (("squadron", 2), NO_MORE)
    assert (p.player, dict(p.context)) == (0, {"attacker": 0, "attacking_zone": "front"})
    g.apply(("squadron", 2))
    roll(g, hits(g))
    p = ask(g, "attack_zone")  # both are done: nothing is asked about a third
    assert payloads(p) == (NONE,)
    assert g.state.stack[-1].used == ("front",)  # one of the ship's attacks
    assert [_squadron(g.state, uid).hull for uid in (2, 3)] == [
        load_squadron_card(card).hull - 2 for card in (XWING, TIE)]
    assert (checks.SHIP_ATTACKS, 0) not in g.state.bindings


def test_no_more_ends_the_zones_attack(flow):
    g = pair(NEBULON)
    activate(g)
    fire_at(g, 2)
    roll(g, hits(g))
    answer(g, "attack_target", NO_MORE)
    assert payloads(ask(g, "attack_zone")) == (NONE,)
    assert _squadron(g.state, 3).hull == load_squadron_card(TIE).hull


def test_a_ship_is_not_offered_after_a_squadron(flow):
    enemy = place(CR90, X, Y + gap(NEBULON, CR90, "medium"), DOWN)
    g = pair(NEBULON, enemy=enemy)
    activate(g)
    fire_at(g, 2)
    roll(g, hits(g))
    assert payloads(ask(g, "attack_target")) == (("squadron", 3), NO_MORE)


def test_an_attack_without_dice_offers_no_further_squadron(flow):
    """At long range only the red die is usable, and obstruction takes it."""
    g = pair(MUNIFICENT, "long", extra0=(place(VICTORY, X, Y + 150, 0.0),))
    assert [t.obstructed for t in squadron_targets(g.state, g.ctx, 0, "front")] == [True, True]
    activate(g)
    fire_at(g, 3)
    answer(g, "remove_obstructed_die", ("die", "red"))
    p = ask(g, "attack_zone")
    assert FRONT not in payloads(p)  # and the zone has attacked
    assert ATTACK not in g.state.bindings and events(g, "squadron_damaged") == []


def test_scattered_dice_still_leave_the_next_squadron(flow):
    """An attack whose dice were cancelled after the roll was made: only one that rolls nothing ends the zone's."""
    g = pair(NEBULON)
    _squadron(g.state, 2).tokens = [("scatter", "ready")]
    activate(g)
    fire_at(g, 2)
    roll(g, hits(g))
    answer(g, "spend_defense_token", ("token", 0))
    assert payloads(ask(g, "attack_target")) == (("squadron", 3), NO_MORE)


# ---- effects ----

def test_a_dial_adds_its_die(flow):
    g = against(NEBULON, (XWING, ahead(NEBULON, "close")))
    _find(g.state, 0).dials[0] = "concentrate_fire"
    activate(g)
    fire_at(g, 2)
    roll(g, hits(g))
    answer(g, "use_command", "dial")
    answer(g, "block_choice", "blue")
    g.current()
    g.resolve_chance(face(g, "blue", hit=1))
    assert ask(g, "attack_zone")
    assert _squadron(g.state, 2).hull == load_squadron_card(XWING).hull - len(anti_squadron(g, NEBULON, "close")) - 1


def test_accuracy_locks_a_squadrons_token(flow):
    g = against(NEBULON, (WAT, ahead(NEBULON, "close")))
    activate(g)
    fire_at(g, 2)
    pick = iter(["accuracy", "hit"])
    roll(g, lambda c: face(g, c, **{next(pick): 1}))
    assert payloads(ask(g, "spend_accuracy")) == (("token", 0), ("token", 1), DONE)
    g.apply(("token", 0))
    p = ask(g, "spend_defense_token")
    assert (p.player, payloads(p)) == (1, (("token", 1), DONE))


def attack_on(card, band="close"):
    g = against(NEBULON, (card, ahead(NEBULON, band)))
    activate(g)
    fire_at(g, 2)
    return g, _squadron(g.state, 2)


def test_brace_halves_the_damage(flow):
    g, corran = attack_on(CORRAN)
    roll(g, hits(g))
    to_tokens(g)
    assert payloads(ask(g, "spend_defense_token")) == (("token", 0), ("token", 1), DONE)  # no speed to be 0
    g.apply(("token", 0))
    assert ask(g, "attack_zone")  # his other brace is of a type already spent
    assert corran.tokens == [("brace", "exhausted"), ("brace", "ready")]
    assert corran.hull == load_squadron_card(CORRAN).hull - 1


@pytest.mark.parametrize("band", ["close", "medium"])
def test_evade_rerolls_one_die_and_is_kept(flow, band):
    g, wat = attack_on(WAT, band)
    roll(g, hits(g))
    to_tokens(g)
    answer(g, "spend_defense_token", ("token", 1))
    answer(g, "block_choice", 0)
    g.current()
    g.resolve_chance(face(g, "blue", accuracy=1))
    answer(g, "spend_defense_token", DONE)  # no further die for a larger attacker: that is for ships
    assert ask(g, "attack_zone")
    assert wat.tokens == [("brace", "ready"), ("evade", "exhausted")]
    assert wat.hull == load_squadron_card(WAT).hull - 1


def test_evade_at_long_range_cancels_a_die(flow):
    g = against(MUNIFICENT, (WAT, ahead(MUNIFICENT, "long")))
    activate(g)
    fire_at(g, 2)
    assert len(roll(g, hits(g))) == 1  # the red die
    answer(g, "spend_defense_token", ("token", 1))
    answer(g, "block_choice", 0)
    answer(g, "spend_defense_token", DONE)
    assert ask(g, "attack_zone")
    wat = _squadron(g.state, 2)
    assert wat.hull == load_squadron_card(WAT).hull
    assert wat.tokens == [("brace", "ready"), ("evade", "exhausted")]  # kept, though the attacker is a ship


@pytest.mark.parametrize("card", [CORRAN, WAT])
def test_scatter_cancels_all_dice(flow, card):
    """No squadron card has the token yet."""
    g, squadron = attack_on(card)
    squadron.tokens = [("scatter", "ready")]
    roll(g, hits(g))
    to_tokens(g)
    answer(g, "spend_defense_token", ("token", 0))
    assert ask(g, "attack_zone")
    assert squadron.hull == load_squadron_card(card).hull and squadron.tokens == [("scatter", "exhausted")]


@pytest.mark.parametrize("relation", ["larger", "smaller", "same"])
def test_attacker_size_is_never_true_with_a_squadron_on_either_side(flow, relation):
    g = against(VICTORY, (XWING, ahead(VICTORY, "close")))
    for attacker, defender in ((0, 2), (2, 0), (2, 2)):
        env = {"attacker": attacker, "defender": defender}
        assert not eval_condition({"attacker_size": relation}, g.state, g.ctx, env)
    assert eval_condition({"attacker_size": "larger"}, g.state, g.ctx, {"attacker": 0, "defender": 1})


def test_has_token_reads_a_defending_squadron(flow):
    g = against(NEBULON, (WAT, ahead(NEBULON, "close")))
    env = {"attacker": 0, "defender": 2}
    assert eval_condition({"has_token": "evade"}, g.state, g.ctx, env)
    assert not eval_condition({"has_token": "scatter"}, g.state, g.ctx, env)


# ---- damage and destruction ----

def test_hull_to_0_destroys_scores_and_removes_it_everywhere(flow):
    g = pair(NEBULON)
    doomed, card = _squadron(g.state, 2), load_squadron_card(XWING)
    doomed.hull, doomed.tokens = 1, [("brace", "ready")]
    activate(g)
    fire_at(g, 2)
    roll(g, hits(g))
    answer(g, "spend_defense_token", DONE)
    assert payloads(ask(g, "attack_target")) == (("squadron", 3), NO_MORE)
    assert doomed.destroyed and doomed.hull == 0 and doomed.tokens == []
    assert events(g, "squadron_damaged") == [(2, 1, 0)] and events(g, "squadron_destroyed") == [(2, 1, card.points)]
    assert [p.score for p in g.state.players] == [card.points, 0]
    assert g.result().scores == (card.points, 0)
    assert [t.defender for t in squadron_targets(g.state, g.ctx, 0, "front")] == [3]
    # It engages nobody, is in nobody's way, and every player sees that it is gone.
    g.state.squadrons[1].owner = 0
    g.state.squadrons[1].centre = (doomed.centre[0] + 40.0, doomed.centre[1])
    assert engaged_with(g.state, g.ctx, 3) == () == engaged_with(g.state, g.ctx, 2)
    assert why_not(g.state, g.ctx, 3, doomed.centre, 100.0) is None
    assert [s.destroyed for s in g.observe(1).squadrons] == [True, False]


def test_a_destroyed_squadron_is_not_activated(flow):
    g = pair(NEBULON)
    _squadron(g.state, 2).hull = 1
    activate(g)
    fire_at(g, 2)
    roll(g, hits(g))
    answer(g, "attack_target", NO_MORE)
    answer(g, "attack_zone", NONE)
    while (p := g.current()).kind != "activate_squadron":
        g.apply(p.options[0].payload if p.kind != "attack_zone" else NONE)
    assert payloads(p) == (("squadron", 3),) and dict(p.context) == {"activation": 1, "of": 1}


def test_only_ships_keep_a_fleet_alive(flow):
    enemy = place(CR90, X, Y + gap(VICTORY, CR90, "close"), DOWN)
    g = against(VICTORY, (XWING, (60.0, 60.0)), enemy=enemy)
    _doomed(g)
    activate(g)
    declare(g)
    roll(g, hits(g))
    to_tokens(g)
    answer(g, "spend_defense_token", DONE)
    assert g.current() is None and g.state.phase == OVER
    points = load_ship_card(CR90).points
    assert result(g.state, g.ctx) == GameResult(scores=(points, 0), winner=0, margin=points)


def test_the_last_squadron_destroyed_does_not_end_the_game(flow):
    g = against(NEBULON, (XWING, ahead(NEBULON, "close")))
    _squadron(g.state, 2).hull = 1
    activate(g)
    fire_at(g, 2)
    roll(g, hits(g))
    assert ask(g, "attack_zone") and g.state.phase != OVER


def run_steps(g, *steps):
    g.state.stack.extend(reversed(steps))
    game = Game.from_state(g.state, g.ctx, auto_single=False)
    return game.current()


def test_damage_beyond_the_hull_is_not_counted(flow):
    g = against(NEBULON, (XWING, ahead(NEBULON, "close")))
    hull = _squadron(g.state, 2).hull
    assert damage_squadron(g.state, 2, 0) == () and events(g, "squadron_damaged") == []
    steps = damage_squadron(g.state, 2, hull + 3)
    assert steps == (CheckDestroyed(2),) and events(g, "squadron_damaged") == [(2, hull, 0)]
    run_steps(g, *steps)
    assert _squadron(g.state, 2).destroyed
    assert damage_squadron(g.state, 2, 1) == () and len(events(g, "squadron_damaged")) == 1


def test_a_squadrons_destruction_can_be_held(flow):
    g = against(NEBULON, (XWING, ahead(NEBULON, "close")))
    squadron = _squadron(g.state, 2)
    hold_destruction(g.state, 2)
    run_steps(g, *damage_squadron(g.state, 2, squadron.hull))
    assert squadron.hull == 0 and not squadron.destroyed and g.state.players[0].score == 0
    run_steps(g, ReleaseDestruction(2))
    assert squadron.destroyed and g.state.players[0].score == load_squadron_card(XWING).points
    assert events(g, "squadron_destroyed") == [(2, 1, load_squadron_card(XWING).points)]


# ---- damage cards and standing rules ----

def test_a_ship_that_may_attack_no_more_ships_is_still_offered_squadrons(flow):
    enemy = place(CR90, X, Y + gap(NEBULON, CR90, "medium"), DOWN)
    beside = (X + gap(NEBULON, CR90, "close"), Y)  # in the right arc
    g = against(NEBULON, (XWING, ahead(NEBULON, "close")), (TIE, beside), enemy=enemy)
    _find(g.state, 0).faceup = ["coolant_discharge"]
    activate(g)
    assert payloads(ask(g, "attack_zone")) == (FRONT, ("zone", "right"), NONE)
    g.state.bindings[(checks.SHIP_ATTACKS, 0)] = 1
    again = Game.from_state(g.state, g.ctx, auto_single=False)  # asked afresh
    assert payloads(ask(again, "attack_zone")) == (FRONT, ("zone", "right"), NONE)
    again.apply(FRONT)
    assert payloads(ask(again, "attack_target")) == (("squadron", 2),)  # not the ship, which is in reach too


@pytest.mark.parametrize("card, band", [("depowered_armament", "long"), ("disengaged_fire_control", "medium")])
def test_cards_that_limit_what_a_ship_may_attack_hold_for_squadrons(flow, card, band):
    ship = MUNIFICENT if band == "long" else NEBULON
    g = against(ship, (XWING, ahead(ship, band)), extra0=(between(ship, band),) if band == "medium" else ())
    assert squadron_targets(g.state, g.ctx, 0, "front")
    _find(g.state, 0).faceup = [card]
    assert squadron_targets(g.state, g.ctx, 0, "front") == ()


def test_the_checks_take_a_squadron(flow):
    g = against(NEBULON, (WAT, ahead(NEBULON, "close")))
    s, ctx, squadron = g.state, g.ctx, _unit(g.state, 2)
    assert not [r for r in checks.standing_rules(s, ctx, squadron) if r.get("cannot")]
    assert checks.may_spend_accuracy(s, ctx, squadron) and checks.may_attack_at(s, ctx, squadron, "close")
    assert checks.may_target(s, ctx, squadron, True) and checks.may_attack_ship(s, ctx, squadron)
    assert checks.may_resolve_critical(s, ctx, squadron) and checks.may_spend_defense_tokens(s, ctx, squadron)
    assert checks.may_spend_token(s, ctx, squadron, "brace", "exhausted", None)
    assert checks.may_ready_tokens(s, ctx, squadron)


def test_an_attacking_squadron_brings_no_cards_and_no_commands(flow):
    g = against(NEBULON, (XWING, ahead(NEBULON, "close")))
    bindings = (("attacker", 2), ("attacking_zone", None), ("defender", 0), ("defending_zone", "front"),
                ("pool", "pool"), ("range", "close"))
    assert gather_damage_cards(g.state, g.ctx, "attack.before_roll", bindings) == ()
    assert gather_commands(g.state, g.ctx, "attack.resolve_attack_effects", bindings) == ()


def test_criticals_count_against_ships_from_ships_and_from_squadrons_with_bomber(flow):
    """Every pairing, asked directly."""
    g = against(NEBULON, (XWING, ahead(NEBULON, "close")))
    crit = ("blue", face(g, "blue", crit=1))
    base = AttackState(attacker=0, defender=1, attacking_zone="front", defending_zone="front", range="close",
                       obstructed=False, pool=(crit,), locked=(), spent_types=(), damage=None, redirects=(),
                       deferred=())
    card = g.ctx.squadron_cards[XWING]
    assert "bomber" in dict(card.keywords)
    plain = replace(g.ctx, squadron_cards={**g.ctx.squadron_cards, XWING: replace(card, keywords=())})
    for attacker, defender, counted, without in ((0, 1, 1, 1), (0, 2, 0, 0), (2, 0, 1, 0), (2, 2, 0, 0)):
        a = replace(base, attacker=attacker, defender=defender)
        for ctx, wanted in ((g.ctx, counted), (plain, without)):
            assert (counts_criticals(g.state, ctx, a), pool_damage(g.state, ctx, a)) == (bool(wanted), wanted)


# ---- the squadron targets' cache ----

def test_answers_are_remembered_and_never_stale(flow, monkeypatch):
    attack_targets.clear_squadron_targets_cache()
    traced, real = [], attack_targets.line_of_sight
    monkeypatch.setattr(attack_targets, "line_of_sight", lambda *args: traced.append(1) or real(*args))
    g = against(NEBULON, (XWING, ahead(NEBULON, "medium")), extra0=(place(CR90, X + 300, Y, UP),))
    first = squadron_targets(g.state, g.ctx, 0, "front")
    assert [(t.defender, t.range, t.obstructed) for t in first] == [(3, "medium", False)]
    assert squadron_targets(g.clone().state, g.ctx, 0, "front") == first and len(traced) == 1
    blocker = _find(g.state, 1)
    there, blocker.pose = blocker.pose, between(NEBULON, "medium").pose
    assert squadron_targets(g.state, g.ctx, 0, "front")[0].obstructed
    blocker.pose = there
    squadron = _squadron(g.state, 3)
    squadron.centre = ahead(NEBULON, "close")
    assert squadron_targets(g.state, g.ctx, 0, "front")[0].range == "close"
    squadron.destroyed = True
    assert squadron_targets(g.state, g.ctx, 0, "front") == ()
    attack_targets.clear_squadron_targets_cache()


def test_nothing_is_worked_out_without_squadrons(flow, monkeypatch):
    g = against(NEBULON)
    monkeypatch.setattr(attack_targets, "in_arc", None)
    assert squadron_targets(g.state, g.ctx, 0, "front") == ()


def test_a_ship_only_attack_ends_without_asking_about_squadrons(flow):
    enemy = place(CR90, X, Y + gap(NEBULON, CR90, "medium"), DOWN)
    g = against(NEBULON, enemy=enemy)
    activate(g)
    declare(g)
    asked = []
    while not (isinstance(p := g.current(), Decision) and p.kind == "attack_zone"):
        asked.append(p.kind)
        g.resolve_chance() if not isinstance(p, Decision) else g.apply(p.options[-1].payload)
    assert "attack_target" not in asked and payloads(p) == (NONE,)
