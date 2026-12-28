"""How the habits play squadrons: attacks with a squadron on a side, and the decisions about squadrons themselves."""

from __future__ import annotations

import math
import random
from dataclasses import replace
from itertools import count

import pytest

from armada.bots.dice_value import expected_damage
from armada.bots.habits import RULES, habit_choice
from armada.bots.profiles import load_habits
from armada.bots.squadron_habits import (
    about_squadrons,
    any_ready,
    attack_in_reach,
    best_attack_value,
    ready_squadrons,
    short_look,
    spot_score,
)
from armada.data.config import load_measurements
from armada.engine.observation import observe
from armada.engine.setup import new_game
from armada.engine.steps import Chance, Decision, Option
from armada.geometry.primitives import Pose
from armada.rules import registry
from armada.rules.attack import ATTACK
from armada.rules.blocks import BLOCK_CHOICE, CHOOSE_NONE
from armada.rules.compiler import load_ruleset
from armada.rules.engagement import engaged_with, held
from armada.rules.flow.activation import BOTH, DIAL, NOT_NOW, TOKEN
from armada.rules.flow.attack import NO_MORE
from armada.rules.flow.attack_targets import squadron_targets, targets
from armada.rules.flow.squadron_activation import ActivateSquadron
from armada.rules.flow.squadron_command import commandable, in_command_range
from armada.rules.windows import DONE
from tests.bots.conftest import RULESET
from tests.squadrons import die, every_card_scenario, flying, in_attack, table_game

CFG = load_habits()
SHIPS = ((0, "cr90-corvette-a", Pose(100.0, 100.0, math.pi / 2)), (1, "cr90-corvette-a", Pose(800.0, 800.0, 0.0)))
C = (450.0, 450.0)
RADIUS = load_measurements().squadron_base.radius_mm
HIT, CRIT, ACCURACY = {"hit": 1}, {"crit": 1}, {"accuracy": 1}


def ask(g, d, cfg=CFG):
    """The habits' answer: one of the options, found without a random draw and without a change to the game."""
    rng = random.Random(0)
    before, history = rng.getstate(), len(g.state.history)
    answer = habit_choice(g, d, cfg, rng)
    assert answer in [o.payload for o in d.options]
    assert rng.getstate() == before and len(g.state.history) == history
    return answer


def decision(player, kind, prompt, *payloads, **context):
    return Decision(player, kind, prompt, tuple(Option(p, str(p)) for p in payloads), tuple(context.items()))


# ---- an attack with a squadron on a side ----

def fight(mine, theirs, *dice, ships=SHIPS, target=3, **changes):
    """Uid 2, a squadron of player 0, attacks ``target``: uid 3, a squadron of player 1, or ship 1."""
    g = table_game(ships, [(0, mine, C), (1, theirs, (C[0] + 60.0, C[1]))])
    rolled = [die(g, color, **icons) for color, icons in dice]
    return in_attack(g, 2, target, *rolled, zone="front" if target < 2 else None, **changes)


def tokens(g, uid, *names):
    unit = next(u for u in (*g.state.ships, *g.state.squadrons) if u.uid == uid)
    unit.tokens = [(name, "ready") for name in names]
    return decision(1, "spend_defense_token", "spend", *(("token", i) for i in range(len(names))), DONE)


@pytest.mark.parametrize("squadron, spent", [("y-wing-squadron", ("token", 0)), ("tie-fighter-squadron", DONE)])
def test_contain_is_spent_only_against_a_squadron_whose_criticals_count(squadron, spent):
    g = fight(squadron, "x-wing-squadron", ("black", {"hit": 1, "crit": 1}), target=1)
    assert ask(g, tokens(g, 1, "contain")) == spent


def test_a_ship_spends_tokens_against_a_squadron_as_against_a_ship():
    few, enough = CFG.brace_damage_threshold - 1, CFG.brace_damage_threshold
    for hits, spent in ((few, DONE), (enough, ("token", 0))):
        g = fight("y-wing-squadron", "x-wing-squadron", *[("blue", HIT)] * hits, target=1)
        assert ask(g, tokens(g, 1, "brace")) == spent


def test_a_squadron_spends_a_token_on_an_attack_that_would_destroy_it():
    g = fight("tie-fighter-squadron", "corran-horn", ("blue", HIT), ("blue", HIT))
    asked = tokens(g, 3, "brace")
    assert ask(g, asked) == DONE
    g.state.squadrons[1].hull = 2
    assert ask(g, asked) == ("token", 0)
    g = fight("tie-fighter-squadron", "corran-horn", ("blue", CRIT), ("blue", CRIT))  # no damage to a squadron
    g.state.squadrons[1].hull = 1
    assert ask(g, tokens(g, 3, "brace")) == DONE


def test_accuracy_locks_a_squadrons_token():
    g = fight("tie-fighter-squadron", "corran-horn", ("blue", ACCURACY))
    g.state.squadrons[1].tokens = [("evade", "ready"), ("brace", "ready")]
    assert ask(g, decision(0, "spend_accuracy", "spend", ("token", 0), ("token", 1), DONE)) == ("token", 1)


def test_evade_takes_the_die_that_hurts_most():
    crit_and_hits = ("blue", CRIT), ("blue", ACCURACY), ("blue", HIT)
    asked = decision(1, BLOCK_CHOICE, "attack_die", 0, 1, 2)
    assert ask(fight("tie-fighter-squadron", "x-wing-squadron", *crit_and_hits), asked) == 2
    assert ask(fight("y-wing-squadron", "x-wing-squadron", *crit_and_hits, target=1), asked) == 0  # the first of equals
    assert ask(fight("tie-fighter-squadron", "x-wing-squadron", *crit_and_hits, target=1), asked) == 2


def test_an_added_die_is_of_the_best_color_offered():
    g = fight("vulture-class-droid-fighter-squadron", "x-wing-squadron", ("blue", HIT), ("black", HIT))
    asked = decision(0, BLOCK_CHOICE, "color_in_pool", "blue", "black", CHOOSE_NONE, own=2)
    assert ask(g, asked) == "black"


def test_an_obstructed_attack_loses_its_weakest_die():
    g = fight("wat-tambor", "x-wing-squadron", to_roll=("blue", "black"))
    assert ask(g, decision(0, "remove_obstructed_die", "remove", ("die", "blue"), ("die", "black"))) == ("die", "blue")


# ---- moving and attacking ----

def active(ships, squadrons, uid=2, by_command=True, **options):
    """Squadron ``uid`` activates; nothing comes after it."""
    return table_game(ships, squadrons, ActivateSquadron(uid, by_command), **options)


def by_habit(g, *kinds):
    """The habits' answers to the first questions of ``g``, which must be of these ``kinds``."""
    out = []
    for kind in kinds:
        d = g.current()
        assert d.kind == kind
        out.append(ask(g, d))
        g.apply(out[-1])
    return out


def far(x, y):
    return Pose(x, y, math.pi / 2)


def right_of(distance, of=C):
    """Where a base stands whose edge is ``distance`` from that of one at ``of``."""
    return of[0] + 2 * RADIUS + distance, of[1]


def test_a_bomber_goes_for_the_damaged_ship_in_its_reach():
    ships = (SHIPS[0], (1, "cr90-corvette-a", far(300.0, 550.0)), (1, "cr90-corvette-a", far(600.0, 550.0)))
    for damaged in (1, 2):
        g = active(ships, [(0, "y-wing-squadron", C)], uid=3)
        ship = g.state.ships[damaged]
        ship.shields = dict.fromkeys(ship.shields, 0)
        ship.facedown = ["x"] * (g.ctx.cards[ship.card_id].hull - 1)
        action, move, then, target = by_habit(g, "squadron_action", "squadron_move", "squadron_action", "attack_target")
        assert (action, then, target) == (("move",), ("attack",), ("ship", damaged)) and move[1:] != C


def test_a_fighter_engages_an_enemy_bomber_rather_than_fly_past_it():
    ships = (SHIPS[0], (1, "cr90-corvette-a", far(450.0, 850.0)))
    bomber = (450.0, 650.0)
    g = active(ships, [(0, "tie-interceptor-squadron", C), (1, "y-wing-squadron", bomber)], by_command=False)
    assert {o.payload for o in g.current().options} == {("move",), ("done",)}
    _, move = by_habit(g, "squadron_action", "squadron_move")
    assert engaged_with(g.state, g.ctx, 2) == (3,), move
    # It is the bonus that decides, against the ship behind.
    look = active(ships, [(0, "tie-interceptor-squadron", C), (1, "y-wing-squadron", bomber)])
    engaging = (450.0, 550.0)
    without = replace(CFG, squadrons_hold_bomber_bonus=0.0)
    assert (spot_score(look, 2, engaging, CFG) - spot_score(look, 2, engaging, without)
            == pytest.approx(CFG.squadrons_hold_bomber_bonus))


def test_an_engaged_squadron_with_a_target_acts_before_the_others():
    squadrons = [(0, "y-wing-squadron", (750.0, 600.0)), (0, "tie-fighter-squadron", C),
                 (1, "tie-fighter-squadron", right_of(20.0))]
    g = table_game(SHIPS, squadrons)
    assert attack_in_reach(g, 2) > attack_in_reach(g, 3) > 0  # the bomber has the better target after a move
    asked = decision(0, "activate_squadron", "activate", ("squadron", 2), ("squadron", 3))
    assert ask(g, asked) == ("squadron", 3)
    g.state.squadrons[2].centre = (450.0, 700.0)  # nobody is engaged now
    assert ask(g, asked) == ("squadron", 2)


@pytest.mark.parametrize("by_command", (True, False))
def test_a_held_squadron_attacks(by_command):
    g = active(SHIPS, [(0, "tie-fighter-squadron", C), (1, "x-wing-squadron", right_of(20.0))], by_command=by_command)
    assert held(g.state, g.ctx, 2)
    assert by_habit(g, "squadron_action", "attack_target") == [("attack",), ("squadron", 3)]


def test_a_squadron_that_attacks_in_the_squadron_phase_does_not_move_instead():
    near = (SHIPS[0], (1, "cr90-corvette-a", far(C[0] + 80.0, C[1])))
    g = active(near, [(0, "x-wing-squadron", C)], by_command=False)
    assert {("move",), ("attack",)} <= {o.payload for o in g.current().options}
    assert by_habit(g, "squadron_action") == [("attack",)]


def test_no_squadron_stops_where_the_return_fire_is_worth_more_than_its_attack():
    """A lone X-wing goes to attack one JumpMaster, but not where three of them would attack it for more than its own
    attack is worth. If their fire counted for nothing, it would go there too."""
    enemies = [(500.0, 700.0), (535.0, 700.0), (570.0, 700.0)]
    away, close = ("spot", 450.0, 330.0), ("spot", 535.0, 620.0)
    cfg = replace(CFG, squadrons_hold_bomber_bonus=0.0)
    unafraid = replace(cfg, squadrons_return_fire_weight=0.0)
    d = decision(0, "squadron_move", "move", away, close, squadron=2)

    def attack_and_fire(count):
        g = active(SHIPS, [(0, "x-wing-squadron", away[1:]), *((1, "jumpmaster-5000", at) for at in enemies[:count])])
        attack = best_attack_value(g, 2, close[1:])
        return g, attack, attack - spot_score(g, 2, close[1:], cfg)

    g, attack, fire = attack_and_fire(1)
    assert 0 < fire < attack and ask(g, d, cfg) == close
    g, attack, fire = attack_and_fire(3)
    assert fire > attack and ask(g, d, cfg) == away
    assert ask(g, d, unafraid) == close


def test_a_place_worth_less_than_nothing_is_left():
    enemies = [(1, "x-wing-squadron", (450.0 + 40.0 * i, 700.0)) for i in range(-1, 2)]
    g = active(SHIPS, [(0, "tie-fighter-squadron", (450.0, 330.0)), *enemies], by_command=False)
    fight, stay = ("spot", 450.0, 615.0), ("spot", 450.0, 330.0)
    cfg = replace(CFG, squadrons_hold_bomber_bonus=0.0)
    assert best_attack_value(g, 2, fight[1:]) > 0 > spot_score(g, 2, fight[1:], cfg)
    assert ask(g, decision(0, "squadron_move", "move", stay, fight, squadron=2), cfg) == stay


def test_a_squadron_waits_between_its_ship_and_a_bomber():
    ships = ((0, "cr90-corvette-a", far(450.0, 250.0)), (1, "cr90-corvette-a", far(1400.0, 800.0)))
    g = active(ships, [(0, "hwk-290", (380.0, 250.0)), (1, "y-wing-squadron", (450.0, 540.0))])
    without = replace(CFG, squadrons_shield_friend_bonus=0.0)
    between, behind = (450.0, 320.0), (450.0, 180.0)
    gained = [spot_score(g, 2, at, CFG) - spot_score(g, 2, at, without) for at in (between, behind)]
    assert gained == pytest.approx([CFG.squadrons_shield_friend_bonus, 0.0])


def test_equal_spots_go_to_the_shorter_move():
    g = active(SHIPS, [(0, "vt-49-decimator", C)])
    for s in g.state.ships:
        s.destroyed = s.owner == 1
    spots = [("spot", C[0] + x, C[1]) for x in (50.0, 0.0, 20.0)]
    assert ask(g, decision(0, "squadron_move", "move", *spots, squadron=2)) == spots[1]


def test_a_playout_weighs_staying_and_the_first_suggestions_only():
    g = active(SHIPS, [(0, "x-wing-squadron", C), (1, "y-wing-squadron", (450.0, 600.0)),
                       (1, "y-wing-squadron", (300.0, 500.0)), (1, "y-wing-squadron", (600.0, 500.0))])
    g.apply(("move",))
    d = g.current()
    assert len(d.options) > 1 + CFG.squadrons_playout_spots and d.options[0].payload == ("spot", *C)
    short = short_look(d, CFG)
    assert short.options == d.options[:1 + CFG.squadrons_playout_spots]
    ask(g, short)
    other = decision(0, "activate_squadron", "a", *(("squadron", i) for i in range(9)))
    assert short_look(other, CFG) is other


def test_an_attack_is_worth_no_more_than_the_target_has_left():
    g = table_game(SHIPS, [(0, "tie-fighter-squadron", C), (1, "x-wing-squadron", right_of(20.0))])
    card = g.ctx.squadron_cards["x-wing-squadron"]
    dice = g.ctx.squadron_cards["tie-fighter-squadron"].anti_squadron
    mean = expected_damage(g.ctx, dice, criticals=False)
    assert mean > 1 and best_attack_value(g, 2) == pytest.approx(mean * card.points / card.hull)
    g.state.squadrons[1].hull = 1
    assert best_attack_value(g, 2) == pytest.approx(card.points / card.hull)
    assert best_attack_value(g, 2, (100.0, 700.0)) == 0  # nothing there
    assert g.state.squadrons[0].centre == C


# ---- the Squadron command ----

def carrier(*squadrons, card="victory-i-class-star-destroyer", enemy=far(450.0, 700.0)):
    return table_game([(0, card, far(450.0, 300.0)), (1, "cr90-corvette-a", enemy)],
                      [(0, "y-wing-squadron", at) for at in squadrons])


NEAR = [(360.0, 420.0), (450.0, 420.0), (540.0, 420.0)]
DIALS = ("navigate", "squadron", "concentrate_fire", "repair")


def dial(g, cfg=CFG):
    return ask(g, decision(0, "set_dial", "set", *DIALS, ship=0), cfg)


def test_the_squadron_dial_is_set_for_enough_squadrons_with_work():
    least = CFG.squadrons_dial_min_ready
    assert dial(carrier(*NEAR[:least])) == "squadron"
    assert dial(carrier(*NEAR[:least - 1])) != "squadron"
    assert dial(carrier()) != "squadron"
    assert dial(carrier(*NEAR, enemy=far(1700.0, 800.0))) != "squadron"  # nothing in their reach
    small = "cr90-corvette-a"  # its dial activates one squadron
    assert dial(carrier(*NEAR, card=small)) != "squadron"
    assert dial(carrier(*NEAR, card=small), replace(CFG, squadrons_dial_min_ready=1)) == "squadron"
    g = carrier(*NEAR)
    g.state.ships[0].shields["front"] = 0
    assert dial(g) == CFG.dial_repair


def test_the_command_is_kept_for_squadrons_with_work():
    asked = decision(0, "use_command", "squadron", DIAL, TOKEN, BOTH, NOT_NOW, ship=0)
    g = carrier(*NEAR)
    assert g.ctx.cards[g.state.ships[0].card_id].squadron == 3
    assert ask(g, asked) == DIAL
    assert ask(carrier(*NEAR, (450.0, 460.0)), asked) == BOTH
    assert ask(carrier(*NEAR, enemy=far(1700.0, 800.0)), asked) == NOT_NOW
    assert ask(g, replace(asked, options=asked.options[1:2] + asked.options[3:])) == TOKEN


def test_the_command_activates_only_squadrons_with_work():
    g = carrier((450.0, 420.0), (380.0, 200.0))
    asked = decision(0, "command_squadron", "activate", ("squadron", 3), ("squadron", 2), NO_MORE, ship=0, left=2)
    assert ask(g, asked) == ("squadron", 2)
    assert attack_in_reach(g, 3) == 0
    assert ask(g, replace(asked, options=(asked.options[0], asked.options[2]))) == NO_MORE


def test_ready_squadrons_are_the_commandable_ones_with_an_enemy_in_reach():
    """Held to the rule's own list, for every ship at every eighth question of games with every squadron card; some of
    the squadrons are reached only through a relay, and some have no enemy in reach."""
    relayed = idle = 0
    for half in (0, 1):
        game, rng = new_game(load_ruleset(RULESET), every_card_scenario(half), half), random.Random(half)
        for n in count():
            pending = game.current()
            if pending is None:
                break
            if isinstance(pending, Chance):
                game.resolve_chance()
                continue
            if n % 8 == 0:
                g, ctx = game.state, game.ctx
                for ship in g.ships:
                    reached = commandable(g, ctx, ship.uid)
                    ready = tuple(uid for uid in reached if attack_in_reach(game, uid) > 0)
                    assert tuple(ready_squadrons(game, ship)) == ready
                    assert any_ready(game, ship) == bool(ready)
                    relayed += any(not in_command_range(g, ctx, ship.uid, uid) for uid in ready)
                    idle += len(ready) < len(reached)
            game.apply(rng.choice(pending.options).payload)
    assert relayed and idle


# ---- squadrons under a ship ----

def test_squadrons_a_ship_moved_over():
    """Player 1 places them. Its own comes first and goes where it can attack; the other's goes out of the way."""
    g = flying([(0, "y-wing-squadron", (400.0, 380.0)), (1, "tie-interceptor-squadron", (400.0, 420.0)),
                (0, "y-wing-squadron", (530.0, 400.0))])
    g.apply(ask(g, g.current()) if g.current().kind != "course" else next(
        o.payload for o in g.current().options if o.payload[1] == (0,)))
    assert by_habit(g, "overlapped_squadron") == [("squadron", 4)]
    assert best_attack_value(g, 4, by_habit(g, "place_squadron")[0][1:]) > 0
    d = g.current()
    assert (d.kind, dict(d.context)["squadron"]) == ("place_squadron", 2)
    scores = {o.payload: spot_score(g, 2, o.payload[1:], CFG) for o in d.options}
    assert scores[ask(g, d)] == min(scores.values()) < max(scores.values())


# ---- targets of ships ----

def test_a_zone_with_only_squadrons_counts_for_its_anti_squadron_dice():
    """The front of a Victory has its best battery but only a squadron before it; a ship is beside it."""
    ships = ((0, "victory-i-class-star-destroyer", far(450.0, 300.0)), (1, "cr90-corvette-a", far(600.0, 300.0)))
    g = table_game(ships, [(1, "x-wing-squadron", (450.0, 430.0))])
    zones = [z for z in ("front", "left", "right") if targets(g.state, g.ctx, 0, z) or
             squadron_targets(g.state, g.ctx, 0, z)]
    assert "front" in zones and not targets(g.state, g.ctx, 0, "front")
    asked = decision(0, "attack_zone", "attack", *(("zone", z) for z in zones), NO_MORE, ship=0)
    assert targets(g.state, g.ctx, 0, ask(g, asked)[1])


def zone_target(g, *payloads):
    return ask(g, decision(0, "attack_target", "target", *payloads, attacker=0, attacking_zone="front"))


def test_a_ships_target_is_the_one_worth_most_with_squadrons_counted_together():
    ships = ((0, "nebulon-b-escort-frigate", far(450.0, 300.0)), (1, "cr90-corvette-a", far(450.0, 550.0)))
    g = table_game(ships, [(1, "tie-fighter-squadron", (450.0, 400.0)),
                           *((1, "x-wing-squadron", at) for at in ((412.0, 400.0), (488.0, 400.0), (450.0, 440.0)))])
    squadrons = [("squadron", uid) for uid in (2, 3, 4, 5)]
    assert zone_target(g, ("ship", 1), *squadrons) == ("ship", 1)
    for s in g.state.squadrons:
        s.hull = 1
    assert zone_target(g, *squadrons[:2], NO_MORE) == squadrons[1]  # the dearer of two to finish
    assert zone_target(g, squadrons[0], NO_MORE) == squadrons[0]
    assert zone_target(g, ("ship", 1), squadrons[1]) == ("ship", 1)  # one is not worth the ship; all of them are
    assert zone_target(g, ("ship", 1), *squadrons)[0] == "squadron"


# ---- dice ----

def reroll(g, player, *extra):
    count = len(g.state.bindings[ATTACK].pool)
    return ask(g, decision(player, "reroll_dice", "reroll", *range(count), DONE, *extra))


def test_the_attacker_rerolls_only_dice_below_their_average():
    blank_like = ("blue", ACCURACY)  # no damage: below the average of any die
    assert reroll(fight("dagger-squadron", "x-wing-squadron", ("blue", HIT), blank_like), 0) == 1
    assert reroll(fight("dagger-squadron", "x-wing-squadron", ("blue", HIT), ("black", HIT)), 0) == DONE
    # A critical icon alone is nothing against a squadron, and damage from a bomber against a ship.
    assert reroll(fight("dagger-squadron", "x-wing-squadron", ("blue", HIT), ("blue", CRIT)), 0) == 1
    assert reroll(fight("dagger-squadron", "x-wing-squadron", ("blue", HIT), ("blue", CRIT), target=1), 0) == DONE


def test_dodge_rerolls_the_attackers_best_die():
    g = fight("tie-fighter-squadron", "delta-7-aethersprite-squadron", ("blue", ACCURACY), ("red", {"hit": 2}),
              ("blue", HIT))
    assert reroll(g, 1) == 1
    g = fight("tie-fighter-squadron", "delta-7-aethersprite-squadron", ("blue", ACCURACY), ("blue", CRIT))
    assert reroll(g, 1) == DONE


# ---- keywords that are offered, and raid tokens ----

COUNTER = ("keyword.counter", ("counter", 3))
ASSAULT = ("keyword.assault", ("assault", 2))


def offer(player, *payloads):
    return decision(player, "use_effect", "attack", *payloads, DONE, attacker=2, defender=3 if player else 1)


def test_counter_is_always_used():
    assert ask(fight("tie-fighter-squadron", "x-wing-squadron"), offer(1, COUNTER)) == COUNTER


def assault(raid=()):
    g = fight("mandalorian-gauntlet-fighter", "x-wing-squadron", ("red", {"hit": 2}), ("blue", ACCURACY), ("blue", HIT),
              target=1)
    g.state.ships[1].raid_tokens = list(raid)
    return g


def test_assault_blocks_the_command_the_ship_most_needs():
    g = assault()
    needed = habit_choice(g, decision(1, "set_dial", "set", *DIALS, ship=1), CFG, random.Random(0))
    assert ask(g, offer(0, ASSAULT)) == ASSAULT
    assert ask(g, decision(0, BLOCK_CHOICE, "spend_die_for_raid", 0, 2)) == 2  # the die with the least damage
    assert ask(g, decision(0, "raid_command", "block", *DIALS, defender=1)) == needed
    assert ask(assault(raid=(needed,)), offer(0, ASSAULT)) == DONE  # it has that one, so the die is worth more


def raided(dial_, raid, command_tokens=()):
    g = table_game(SHIPS, [(1, "y-wing-squadron", C)])
    ship = g.state.ships[0]
    ship.revealed_dial, ship.raid_tokens, ship.command_tokens = dial_, list(raid), list(command_tokens)
    offered = [("token", c) for c in DIALS if c in raid and c in command_tokens]
    return ask(g, decision(0, "clear_raid_tokens", "clear", ("dial",), *offered, DONE, ship=0))


def test_raid_tokens_are_cleared_when_they_block_the_dial():
    assert raided("repair", ["repair", "squadron"]) == ("dial",)
    assert raided("repair", ["squadron"]) == DONE
    assert raided("repair", ["repair"], ["repair"]) == ("token", "repair")  # the token goes and the dial stays
    assert raided("repair", ["squadron"], ["squadron"]) == DONE
    needed = CFG.dial_far  # nobody is near
    assert raided("repair", [needed], [needed]) == ("token", needed)


# ---- every kind of decision ----

def test_every_decision_kind_of_the_ruleset_has_a_rule():
    load_ruleset("amg-1.6.0")  # registers them all
    assert set(RULES) == set(registry.DECISION_KINDS)


@pytest.mark.parametrize("options, context, about", [
    ([("squadron", 5), NO_MORE], {"attacker": 0}, True),
    ([("squadron", 2), ("ship", 1)], {"attacker": 0}, False),
    ([("ship", 1)], {"attacker": 2}, True),
    ([("token", 0), DONE], {"attacker": 1, "defender": 2}, True),  # the squadron's own tokens
    ([("token", 0), DONE], {"attacker": 3, "defender": 0}, False),  # a ship's, against a squadron
    (["blue"], {"attacker": 3, "defender": 0, "own": 3}, True),
    ([("x",), DONE], {"squadron": 2, "obstacle": 0}, True),
    ([DONE], {"ship": 0}, False),
])
def test_what_counts_as_a_decision_about_squadrons(options, context, about):
    g = table_game(SHIPS, [(0, "x-wing-squadron", C), (1, "x-wing-squadron", (600.0, 450.0))])
    d = decision(0, "any", "any", *options, **context)
    assert about_squadrons(g.state, d) is about
    assert about_squadrons(observe(g, 0), d) is about
