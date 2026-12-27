"""Squadrons attack squadrons and ships, and a ship answers with a salvo (squadrons design 7.4), driven through Game.
Places come from the measurements, expected numbers from the cards and the ruleset."""

from __future__ import annotations

import math
from dataclasses import replace

import pytest

from armada.data.cards import BATTERY_COLORS, load_ship_card
from armada.data.squadrons import load_squadron_card
from armada.engine.steps import Chance
from armada.geometry.primitives import Pose, closest_point_on_polygon, point_polygon_distance
from armada.geometry.shapes import PlacedSquadron
from armada.geometry.sight import line_of_sight
from armada.rules.attack import ATTACK, attack_state
from armada.rules.conditions import _ship, _squadron
from armada.rules.engagement import engaged_with
from armada.rules.flow import enter
from armada.rules.flow.attack import pool_damage
from armada.rules.flow.attack_targets import (
    AttackChoice, squadron_attack_choices, squadron_attack_dice, squadron_targets,
)
from armada.rules.flow.damage import HOLD
from armada.rules.flow.end import OVER
from armada.rules.flow.squadron_activation import ACTIVE_SQUADRON, ActivateSquadron
from armada.rules.spots import suggested_moves
from armada.rulesets.data import AttackKind
from tests.rules.flow.test_attack import DONE, answer, ask, face, payloads, roll, to_tokens
from tests.rules.test_spots import BANDS, EPS, M, R, SMALL
from tests.squadrons import table_game

XWING, YWING, TIE = "x-wing-squadron", "y-wing-squadron", "tie-fighter-squadron"
CORRAN, WAT, SABER = "corran-horn", "wat-tambor", "saber-squadron"
CARRIER = "providence-class-carrier"  # has a salvo token
NEBULON = "nebulon-b-escort-frigate"  # two anti-squadron dice
MOVE, ATTACK_IT = ("move",), ("attack",)
SHIP = Pose(400.0, 400.0, 0.0)  # where the attacked ship lies: along x, its left side towards larger y
FAR_AWAY = (0, SMALL, Pose(60.0, 60.0, 0.0))  # player 0's ship, in nobody's reach


def beside(card=SMALL, gap=20.0):
    """A place ``gap`` mm from the middle of the left side of a ship at ``SHIP``."""
    game = table_game([FAR_AWAY, (1, card, SHIP)], ())
    top = max(y for _, y in game.state.ships[1].placed(game.ctx.shapes).zones["left"])
    return SHIP.x, top + R + gap


def at_ship(card=YWING, *more, ship=SMALL, steps=None, **options):
    """Player 0's squadron (uid 2) beside player 1's only ship (uid 1), activated by a command."""
    steps = steps or (ActivateSquadron(2, by_command=True),)
    return table_game([FAR_AWAY, (1, ship, SHIP)], [(0, card, beside(ship)), *more], *steps, **options)


def duel(mine=TIE, theirs=XWING, *more, by_command=True):
    """Two enemy squadrons (uids 2 and 3) that touch, far from the ships."""
    return table_game([FAR_AWAY, (1, SMALL, Pose(850.0, 850.0, 0.0))],
                      [(0, mine, (300.0, 600.0)), (1, theirs, (300.0 + 2 * R, 600.0)), *more],
                      ActivateSquadron(2, by_command))


def rearmed(g, card, **changes):
    """``g`` with ``changes`` to squadron card ``card``."""
    cards = g.ctx.squadron_cards
    g.ctx = replace(g.ctx, squadron_cards={**cards, card: replace(cards[card], **changes)})
    return g


BOMBER, NO_BOMBER = (("bomber", 1),), ()  # keywords of a card


def attack_ship(g, zone="left", ship=1):
    answer(g, "squadron_action", ATTACK_IT)
    answer(g, "attack_target", ("ship", ship))
    answer(g, "defending_zone", ("zone", zone))


def attack_squadron(g, uid=3):
    answer(g, "squadron_action", ATTACK_IT)
    answer(g, "attack_target", ("squadron", uid))


def dice(counts):
    return tuple(c for c, n in zip(BATTERY_COLORS, counts) for _ in range(n))


def events(g, kind):
    return [e.data for e in g.state.events if e.kind == kind]


def hits(g):
    return lambda color: face(g, color, hit=1)


def damage_cards(ship):
    return len(ship.facedown) + len(ship.faceup)


# ---- the four pairings ----

def test_each_pairing_rolls_its_armament_and_counts_what_it_should():
    """Section 7.4's table. The dice show a hit and a critical icon in turn; the damage is what is lost."""
    ship, front = load_ship_card(SMALL), (SHIP.x + 120.0, SHIP.y)
    in_front = (1, SMALL, Pose(SHIP.x + 150.0, SHIP.y, math.pi))
    ship_attack = [("attack_zone", ("zone", "front"))]
    rows = [
        (table_game([(0, SMALL, SHIP), in_front], ()), 0, ship.battery["front"], True,
         [*ship_attack, ("attack_target", ("ship", 1)), ("defending_zone", ("zone", "front"))]),
        (table_game([(0, SMALL, SHIP), (1, SMALL, Pose(850.0, 850.0, 0.0))], [(1, XWING, front)]), 0,
         ship.anti_squadron, False, [*ship_attack, ("attack_target", ("squadron", 2))]),
        (duel(), 2, load_squadron_card(TIE).anti_squadron, False,
         [("squadron_action", ATTACK_IT), ("attack_target", ("squadron", 3))]),
        *((rearmed(at_ship(YWING), YWING, battery=(0, 3, 0), keywords=words), 2, (0, 3, 0), words == BOMBER,
           [("squadron_action", ATTACK_IT), ("attack_target", ("ship", 1)), ("defending_zone", ("zone", "left"))])
          for words in (NO_BOMBER, BOMBER)),
    ]
    for g, attacker, counts, criticals_count, declaration in rows:
        if attacker == 0:
            g.state.stack = [enter(g.ctx, "attack", ship=0)]
        for kind, payload in declaration:
            answer(g, kind, payload)
        assert isinstance(g.current(), Chance) and g.state.stack[-1].colors == dice(counts)
        turn = iter(["hit", "crit"] * len(dice(counts)))
        faces = roll(g, lambda c: face(g, c, **{next(turn): 1}))
        icons = [g.ctx.ruleset.dice.icons[f] for f in faces]
        assert len(icons) == 1 or sum(i["crit"] for i in icons) > 0  # one that counts, or is seen not to
        asked = set()
        while (pending := g.current()) is not None and g.state.bindings.get(ATTACK) is not None:
            asked.add(pending.kind)
            g.apply(pending.options[-1].payload)  # done, or no critical effect
        assert ("critical_effect" in asked) == criticals_count
        wanted = sum(i["hit"] + (i["crit"] if criticals_count else 0) for i in icons)
        lost = sum(load_ship_card(s.card_id).shields[z] - n for s in g.state.ships for z, n in s.shields.items())
        lost += sum(damage_cards(s) for s in g.state.ships)
        lost += sum(load_squadron_card(s.card_id).hull - s.hull for s in g.state.squadrons)
        assert lost == wanted > 0


def test_the_attack_state_of_a_squadrons_attack():
    g = at_ship(YWING)
    assert payloads(ask(g, "squadron_action")) == (MOVE, ATTACK_IT, DONE)
    g.apply(ATTACK_IT)
    asked = ask(g, "attack_target")
    assert (asked.player, payloads(asked)) == (0, (("ship", 1),))
    assert dict(asked.context) == {"attacker": 2, "attacking_zone": None}
    g.apply(("ship", 1))
    asked = ask(g, "defending_zone")
    zones = [zone for _, zone in payloads(asked)]
    assert "left" in zones and dict(asked.context) == {
        "attacker": 2, "attacking_zone": None, "defender": 1, "ranges": tuple((z, "close") for z in zones)}
    g.apply(("zone", "left"))
    a = attack_state(g.state)
    assert (a.attacker, a.attacking_zone, a.defender, a.defending_zone, a.range, a.obstructed, a.kind) == (
        2, None, 1, "left", "close", False, "squadron")


def test_a_squadron_defender_has_no_zone_to_choose():
    g = duel()
    attack_squadron(g)
    a = attack_state(g.state)
    assert (a.attacking_zone, a.defending_zone, a.range, a.kind) == (None, None, "close", "squadron")
    roll(g, hits(g))
    assert g.current() is None  # it is still held and has attacked: nothing is left to do
    assert events(g, "squadron_damaged") == [(3, 3, load_squadron_card(XWING).hull - 3)]


# ---- damage and tokens ----

def hit_and_critical(keywords, tokens=()):
    """A squadron with ``keywords`` attacks a ship without shields there: one die, a hit and a critical icon."""
    g = rearmed(at_ship(YWING), YWING, battery=(0, 0, 1), keywords=keywords)
    ship = _ship(g.state, 1)
    ship.shields["left"], ship.tokens = 0, list(tokens)
    attack_ship(g)
    roll(g, lambda c: face(g, c, hit=1, crit=1))
    return g, ship


def test_without_bomber_a_critical_icon_does_nothing_to_a_ship():
    g, ship = hit_and_critical(NO_BOMBER)
    ask(g, "squadron_action")  # no critical effect was offered
    assert (len(ship.facedown), len(ship.faceup)) == (1, 0)


def test_with_bomber_it_counts_and_may_turn_the_first_card_face_up():
    for effect, faceup in (("standard", 1), ("none", 0)):
        g, ship = hit_and_critical(BOMBER)
        asked = ask(g, "critical_effect")
        assert (asked.player, payloads(asked)) == (0, ("standard", "none"))
        assert pool_damage(g.state, g.ctx, attack_state(g.state)) == 2
        g.apply(effect)
        dealt = [e for e in g.state.events if e.kind == "damage_card_dealt"]
        while not dealt:
            g.resolve_chance() if isinstance(g.current(), Chance) else g.apply(g.current().options[0].payload)
            dealt = [e for e in g.state.events if e.kind == "damage_card_dealt"]
        assert (dealt[0].data[1] == "faceup") == bool(faceup)


def test_contain_prevents_a_bombers_critical_effect_and_not_its_damage():
    g, ship = hit_and_critical(BOMBER, [("contain", "ready")])
    answer(g, "spend_defense_token", ("token", 0))
    ask(g, "squadron_action")
    assert (len(ship.facedown), len(ship.faceup)) == (2, 0)


def test_bomber_does_nothing_against_a_squadron():
    g = rearmed(duel(YWING), YWING, anti_squadron=(0, 0, 1), keywords=BOMBER)
    attack_squadron(g)
    roll(g, lambda c: face(g, c, hit=1, crit=1))
    g.current()
    assert _squadron(g.state, 3).hull == load_squadron_card(XWING).hull - 1


def test_shields_first_then_cards_face_down():
    g = at_ship(YWING, ship=SMALL)
    ship = _ship(g.state, 1)
    before = ship.shields["left"]
    assert before > 0
    rearmed(g, YWING, battery=(0, before + 2, 0))
    attack_ship(g)
    roll(g, hits(g))
    answer(g, "spend_defense_token", DONE)
    ask(g, "squadron_action")
    assert ship.shields["left"] == 0 and (len(ship.facedown), len(ship.faceup)) == (2, 0)


def test_evade_against_a_squadron_rerolls_a_die_as_at_close_range():
    g = at_ship(YWING)
    ship = _ship(g.state, 1)
    ship.tokens = [("evade", "ready")]
    attack_ship(g)
    roll(g, hits(g))
    answer(g, "spend_defense_token", ("token", 0))
    answer(g, "block_choice", 0)
    assert g.current().kind == "roll_die"  # rerolled, not cancelled
    g.resolve_chance(face(g, "black"))
    ask(g, "squadron_action")  # no further die for a larger attacker, and the token stays
    assert ship.tokens == [("evade", "exhausted")]
    assert ship.shields == load_ship_card(SMALL).shields and damage_cards(ship) == 0


def test_a_ship_braces_against_a_squadron():
    g = at_ship(YWING)
    card = replace(g.ctx.squadron_cards[YWING], battery=(0, 0, 3))
    g.ctx = replace(g.ctx, squadron_cards={**g.ctx.squadron_cards, YWING: card})
    ship = _ship(g.state, 1)
    ship.tokens, ship.shields["left"] = [("brace", "ready")], 0
    attack_ship(g)
    roll(g, hits(g))
    answer(g, "spend_defense_token", ("token", 0))
    ask(g, "squadron_action")
    assert damage_cards(ship) == 2


def test_a_squadron_braces_and_evades_against_a_squadron():
    g = duel(TIE, WAT)
    attack_squadron(g)
    roll(g, hits(g))
    assert ask(g, "spend_defense_token").player == 1
    g.apply(("token", 1))
    answer(g, "block_choice", 0)
    g.resolve_chance(face(g, "blue", hit=1))
    answer(g, "spend_defense_token", ("token", 0))
    g.current()
    wat = _squadron(g.state, 3)
    assert wat.hull == load_squadron_card(WAT).hull - 2  # three hits, halved and rounded up
    assert wat.tokens == [("brace", "exhausted"), ("evade", "exhausted")]


def test_a_destroyed_squadron_scores_and_the_attackers_activation_goes_on():
    g = duel()
    _squadron(g.state, 3).hull = 1
    assert payloads(ask(g, "squadron_action")) == (ATTACK_IT, DONE)  # held
    attack_squadron(g)
    roll(g, hits(g))
    assert payloads(ask(g, "squadron_action")) == (MOVE, DONE)  # nothing holds it any more
    assert _squadron(g.state, 3).destroyed and g.state.players[0].score == load_squadron_card(XWING).points


# ---- what a squadron may do ----

def test_in_the_phase_an_attack_ends_the_activation():
    g = at_ship(YWING, steps=(ActivateSquadron(2, by_command=False),))
    attack_ship(g)
    roll(g, hits(g))
    answer(g, "spend_defense_token", DONE)
    assert g.current() is None
    assert _squadron(g.state, 2).activated and ACTIVE_SQUADRON not in g.state.bindings


def test_by_a_command_it_moves_and_attacks_in_either_order_each_once():
    g = at_ship(YWING)
    answer(g, "squadron_action", MOVE)
    g.apply(ask(g, "squadron_move").options[0].payload)  # it stays
    assert payloads(ask(g, "squadron_action")) == (ATTACK_IT, DONE)
    g = at_ship(YWING)
    attack_ship(g)
    roll(g, hits(g))
    answer(g, "spend_defense_token", DONE)
    assert payloads(ask(g, "squadron_action")) == (MOVE, DONE)


def test_without_a_target_no_attack_is_offered():
    g = table_game([FAR_AWAY, (1, SMALL, Pose(850.0, 850.0, 0.0))], [(0, TIE, (300.0, 600.0))])
    answer(g, "activate_squadron", ("squadron", 2))
    assert payloads(ask(g, "squadron_action")) == (MOVE, DONE)


def test_its_own_side_is_no_target():
    x, y = beside()
    g = table_game([(0, SMALL, SHIP), (1, SMALL, Pose(850.0, 850.0, 0.0))],
                   [(0, TIE, (x, y)), (0, TIE, (x + 2 * R, y))])
    assert squadron_attack_choices(g.state, g.ctx, 2) == ()


# ---- engagement ----

def engaged_at_ship(**options):
    """The squadron beside the ship, with an enemy squadron (uid 3) touching it."""
    x, y = beside()
    return at_ship(YWING, (1, XWING, (x, y + 2 * R)), **options)


def test_an_engaged_squadron_is_offered_no_ship():
    g = engaged_at_ship()
    assert squadron_attack_choices(g.state, g.ctx, 2) == (AttackChoice("squadron", 3, None, False),)
    answer(g, "squadron_action", ATTACK_IT)
    assert payloads(ask(g, "attack_target")) == (("squadron", 3),)
    _squadron(g.state, 3).destroyed = True
    assert {c.defender for c in squadron_attack_choices(g.state, g.ctx, 2)} == {1}


def test_an_engaged_squadron_that_cannot_attack_squadrons_may_attack_ships():
    g = engaged_at_ship()
    card = replace(g.ctx.squadron_cards[YWING], anti_squadron=(0, 0, 0))
    ctx = replace(g.ctx, squadron_cards={**g.ctx.squadron_cards, YWING: card})
    assert {c.defender for c in squadron_attack_choices(g.state, ctx, 2)} == {1}
    ctx = replace(ctx, squadron_cards={**ctx.squadron_cards, YWING: replace(card, battery=(0, 0, 0))})
    assert squadron_attack_choices(g.state, ctx, 2) == ()


def obstructed_pair(*more):
    """Player 0's ship lies between its squadron (uid 2) and an enemy one (uid 3), and an enemy ship is near uid 2."""
    return table_game([(0, SMALL, SHIP), (1, SMALL, Pose(400.0, 250.0, 0.0))],
                      [(0, TIE, (400.0, 340.0)), (1, XWING, (400.0, 450.0)), *more], ActivateSquadron(2, True))


def test_an_obstructed_squadron_may_be_attacked_and_keeps_nobody_from_a_ship():
    g = obstructed_pair()
    assert engaged_with(g.state, g.ctx, 2) == ()
    found = squadron_attack_choices(g.state, g.ctx, 2)
    assert AttackChoice("squadron", 3, None, True) in found and AttackChoice("squadron", 1, "left", False) in found
    answer(g, "squadron_action", ATTACK_IT)
    assert payloads(ask(g, "attack_target")) == (("ship", 1), ("squadron", 3))
    g.apply(("squadron", 3))
    assert payloads(ask(g, "remove_obstructed_die")) == (("die", "blue"),)
    g.apply(("die", "blue"))
    assert len(roll(g, hits(g))) == sum(load_squadron_card(TIE).anti_squadron) - 1


def test_engaged_with_one_it_may_also_attack_the_obstructed_one():
    g = obstructed_pair((1, XWING, (400.0 + 2 * R, 340.0)))
    assert engaged_with(g.state, g.ctx, 2) == (4,)
    assert [(c.defender, c.obstructed) for c in squadron_attack_choices(g.state, g.ctx, 2)] == [(3, True), (4, False)]


def test_an_attack_that_rolls_no_die_is_over_and_was_its_attack():
    """Its battery is one die, and obstruction takes it."""
    x, y = beside(gap=0.0)
    g = table_game([(0, SMALL, Pose(x, y + 21.5, 0.0)), (1, SMALL, SHIP)], [(0, TIE, (x, y + 43.0 + 1.0 + R))],
                   ActivateSquadron(2, True))
    assert AttackChoice("squadron", 1, "left", True) in squadron_attack_choices(g.state, g.ctx, 2)
    attack_ship(g)
    answer(g, "remove_obstructed_die", ("die", "blue"))
    assert payloads(ask(g, "squadron_action")) == (MOVE, DONE)
    assert ATTACK not in g.state.bindings and _ship(g.state, 1).shields == load_ship_card(SMALL).shields


# ---- hull zones, and exactly how far ----

def test_the_zones_offered_are_those_at_distance_1_in_sight():
    corner = (SHIP.x + 45.0, SHIP.y + 45.0)
    g = table_game([FAR_AWAY, (1, SMALL, SHIP)], [(0, TIE, corner)], ActivateSquadron(2, True))
    ships = [s.placed(g.ctx.shapes) for s in g.state.ships]
    base = PlacedSquadron.at(corner, M)
    wanted = {z for z in g.ctx.ruleset.rules.hull_zones
              if point_polygon_distance(corner, ships[1].zones[z]) - R <= BANDS[0]
              and line_of_sight(base, None, (ships[1], z), ships, (), EPS).status != "blocked"}
    assert {c.zone for c in squadron_attack_choices(g.state, g.ctx, 2)} == wanted
    assert {"front", "left"} <= wanted and len(wanted) < 4


@pytest.mark.parametrize("heading", [0.0, 0.1, 2.0])
def test_a_spot_suggested_at_distance_1_of_a_hull_zone_can_attack_it_and_one_beyond_cannot(heading):
    pose = Pose(400.0, 400.0, heading)
    g = table_game([FAR_AWAY, (1, SMALL, pose)], [(0, TIE, pose.apply((10.0, 220.0)))], ActivateSquadron(2, True))
    placed, squadron = g.state.ships[1].placed(g.ctx.shapes), g.state.squadrons[0]
    tried = 0
    for spot in suggested_moves(g.state, g.ctx, 2, 400.0):
        for zone, polygon in placed.zones.items():
            far = point_polygon_distance(spot, polygon) - R
            if abs(far - BANDS[0]) > 1e-5:
                continue
            squadron.centre = spot
            sight = line_of_sight(squadron.placed(M), None, (placed, zone), (placed,), (), EPS)
            offered = zone in {c.zone for c in squadron_attack_choices(g.state, g.ctx, 2)}
            assert offered == (sight.status != "blocked")
            if offered:
                tried += 1
                near = closest_point_on_polygon(spot, polygon)
                length = math.dist(spot, near)
                # Past the end of distance 1 and the tolerance of the measurements.
                share = (length + BANDS[0] - far + EPS + 1e-6) / length
                squadron.centre = tuple(n + (s - n) * share for s, n in zip(spot, near))
                assert zone not in {c.zone for c in squadron_attack_choices(g.state, g.ctx, 2)}
    assert tried


@pytest.mark.parametrize("angle", [0.0, 0.1, 2.0])
def test_a_spot_suggested_at_distance_1_of_a_squadron_can_attack_it_and_one_beyond_cannot(angle):
    enemy, toward = (450.0, 500.0), (math.cos(angle), math.sin(angle))
    g = table_game([FAR_AWAY, (1, SMALL, Pose(850.0, 850.0, 0.0))],
                   [(0, TIE, (enemy[0] + 200 * toward[0], enemy[1] + 200 * toward[1])), (1, XWING, enemy)],
                   ActivateSquadron(2, True))
    squadron, end = g.state.squadrons[0], 2 * R + BANDS[0]
    spots = [p for p in suggested_moves(g.state, g.ctx, 2, 400.0) if abs(math.dist(p, enemy) - end) < 1e-5]
    assert spots
    for spot in spots:
        squadron.centre = spot
        assert [c.defender for c in squadron_attack_choices(g.state, g.ctx, 2)] == [3]
        far = (end + EPS + 1e-6) / math.dist(spot, enemy)
        squadron.centre = tuple(e + (s - e) * far for s, e in zip(spot, enemy))
        assert squadron_attack_choices(g.state, g.ctx, 2) == ()


@pytest.mark.parametrize("heading", [0.1, 1.0, 2.5])
def test_a_ships_range_to_a_squadron_is_as_exact(heading):
    pose = Pose(400.0, 400.0, heading)
    g = table_game([(0, SMALL, pose), (1, SMALL, Pose(850.0, 60.0, 0.0))], [(1, XWING, (60.0, 850.0))])
    front = max(x for x, _ in g.state.ships[0].placed(g.ctx.shapes).shape.zones["front"])
    for past, band in ((-5e-7, "close"), (EPS + 1e-6, "medium")):
        g.state.squadrons[0].centre = pose.apply((front + M.ruler.close_mm + R + past, 0.0))
        assert [t.range for t in squadron_targets(g.state, g.ctx, 0, "front")] == [band]


# ---- kinds of attack that roll a keyword's value ----

def test_a_kind_with_a_keyword_rolls_its_value_against_squadrons_at_its_distance():
    """No such kind is in the rules yet."""
    apart = 2 * R + (BANDS[0] + BANDS[1]) / 2
    g = table_game([FAR_AWAY, (1, SMALL, Pose(300.0, 600.0 - apart, 0.0))],
                   [(0, SABER, (300.0, 600.0)), (1, XWING, (300.0 + apart, 600.0))])
    rules = g.ctx.ruleset.rules
    far = AttackKind(add_dice=True, distance=2, color="blue", keyword="snipe")
    kinds = {**rules.attack_kinds, "far": far}
    ctx = replace(g.ctx, ruleset=replace(g.ctx.ruleset, rules=replace(rules, attack_kinds=kinds)))
    assert AttackChoice("far", 3, None, False) in squadron_attack_choices(g.state, ctx, 2)
    assert not [c for c in squadron_attack_choices(g.state, ctx, 2) if c.kind == "far" and c.defender == 1]
    saber = _squadron(g.state, 2)
    value = dict(load_squadron_card(SABER).keywords)["snipe"]
    assert squadron_attack_dice(g.state, ctx, saber, "far", at_squadron=True) == ("blue",) * value
    assert squadron_attack_choices(g.state, ctx, 3) == ()  # no such keyword


# ---- salvo ----

def test_a_salvo_answers_a_squadron_with_all_the_anti_squadron_dice():
    g = at_ship(YWING, ship=CARRIER)
    attack_ship(g)
    roll(g, hits(g))
    token = [t for t, _ in _ship(g.state, 1).tokens].index("salvo")
    answer(g, "spend_defense_token", ("token", token))
    answer(g, "spend_defense_token", DONE)
    assert g.current().kind == "roll"
    a = attack_state(g.state)
    assert (a.attacker, a.defender, a.defending_zone, a.range, a.kind) == (1, 2, None, "close", "salvo")
    anti = dice(load_ship_card(CARRIER).anti_squadron)
    assert g.state.stack[-1].colors == anti != ()
    roll(g, lambda c: face(g, c, crit=1) if c != "black" else face(g, c, hit=1, crit=1))
    assert payloads(ask(g, "squadron_action")) == (MOVE, DONE)
    # Critical icons do nothing to it.
    assert _squadron(g.state, 2).hull == load_squadron_card(YWING).hull - anti.count("black")
    assert (HOLD, 1) not in g.state.bindings and ATTACK not in g.state.bindings


def test_a_salvo_is_offered_for_the_anti_squadron_dice_not_the_rear_battery():
    g = at_ship(YWING, ship=CARRIER)
    card = load_ship_card(CARRIER)

    def offered(**changes):
        game = g.clone()
        game.ctx = replace(g.ctx, cards={**g.ctx.cards, CARRIER: replace(card, **changes)})
        attack_ship(game)
        roll(game, hits(game))
        tokens = _ship(game.state, 1).tokens
        return "salvo" in {tokens[p[1]][0] for p in payloads(ask(game, "spend_defense_token")) if p != DONE}

    assert offered(battery={**card.battery, "rear": (0, 0, 0)})
    assert not offered(anti_squadron=(0, 0, 0))


def salvo_kills(g, uid=2):
    """The squadron's attack and the salvo that destroys it."""
    _squadron(g.state, uid).hull = 1
    attack_ship(g)
    roll(g, hits(g))
    token = [t for t, _ in _ship(g.state, 1).tokens].index("salvo")
    answer(g, "spend_defense_token", ("token", token))
    answer(g, "spend_defense_token", DONE)
    roll(g, hits(g))


def test_a_salvo_that_destroys_the_squadron_before_its_move_ends_its_activation():
    """Review Focus 1: a command's activation, with the move still to come."""
    g = at_ship(YWING, ship=CARRIER)
    salvo_kills(g)
    assert g.current() is None and g.state.phase != OVER
    gone = _squadron(g.state, 2)
    assert gone.destroyed and gone.activated and ACTIVE_SQUADRON not in g.state.bindings
    assert events(g, "squadron_moved") == [] and events(g, "squadron_activated") == [(2, True)]
    assert g.state.players[1].score == load_squadron_card(YWING).points


@pytest.mark.parametrize("left", [0, 1])
def test_in_the_phase_the_turn_goes_on_without_the_squadron_a_salvo_destroyed(left):
    """Review Focus 1: it was the last its player has, or one is left for the same turn."""
    others = [(0, TIE, (60.0 + 60 * i, 800.0)) for i in range(left)] + [(1, XWING, (800.0, 700.0))]
    g = table_game([FAR_AWAY, (1, CARRIER, SHIP)], [(0, YWING, beside(CARRIER)), *others])
    answer(g, "activate_squadron", ("squadron", 2))
    salvo_kills(g)
    asked = []
    while (pending := g.current()) is not None:
        asked.append(pending)
        g.apply(pending.options[0].payload)
    turns = [(d.player, payloads(d)) for d in asked if d.kind == "activate_squadron"]
    assert turns == [(0, (("squadron", 3),))] * left + [(1, (("squadron", 3 + left),))]
    assert all(dict(d.context).get("squadron") != 2 for d in asked)


# ---- the end of the game ----

@pytest.mark.parametrize("salvo", [False, True])
def test_the_last_ship_destroyed_by_a_squadron_ends_the_game_at_once(salvo):
    """Review Focus 2, with squadrons left to activate; the ship may still answer with a salvo first."""
    more = [(0, TIE, (60.0, 800.0)), (1, XWING, (800.0, 700.0))]
    g = table_game([FAR_AWAY, (1, CARRIER, SHIP)], [(0, YWING, beside(CARRIER)), *more])
    ship = _ship(g.state, 1)
    ship.shields["left"] = 0
    deck = g.state.decks[g.state.deck_of_player[1]].draw
    ship.facedown = [deck.pop() for _ in range(load_ship_card(CARRIER).hull - 1)]
    answer(g, "activate_squadron", ("squadron", 2))
    if salvo:
        salvo_kills(g)
    else:
        attack_ship(g)
        roll(g, hits(g))
        answer(g, "spend_defense_token", DONE)
    assert g.current() is None and g.is_over() and g.state.phase == OVER and g.state.stack == []
    scores = (load_ship_card(CARRIER).points, load_squadron_card(YWING).points if salvo else 0)
    assert g.result().scores == scores == tuple(p.score for p in g.state.players) and g.result().winner == 0
    assert [s.destroyed for s in g.state.squadrons] == [salvo, False, False]


# ---- damage cards on the attacking ship ----

@pytest.mark.parametrize("damage_effects", [False, True])
@pytest.mark.parametrize("squadrons", [False, True])
@pytest.mark.parametrize("card, against", [("damaged_munitions", "ship"), ("point_defense_failure", "squadron")])
def test_each_card_takes_a_die_from_its_own_kind_of_attack_only(card, against, squadrons, damage_effects):
    features = {"squadrons": squadrons, "damage_effects": damage_effects}
    enemy = (1, SMALL, Pose(SHIP.x + 170.0, SHIP.y + 30.0, math.pi))
    flying = [(1, XWING, (SHIP.x + 100.0, SHIP.y - 20.0))] if squadrons else []
    for target in [("ship", 1)] + [("squadron", 2)] * squadrons:
        g = table_game([(0, NEBULON, SHIP), enemy], flying, features=features)
        g.state.stack = [enter(g.ctx, "attack", ship=0)]
        _ship(g.state, 0).faceup = [card]
        answer(g, "attack_zone", ("zone", "front"))
        answer(g, "attack_target", target)
        if target[0] == "ship":
            answer(g, "defending_zone", ("zone", "front"))
        gathered = attack_state(g.state).to_roll
        pending = g.current()
        # Without squadrons in the rules only Damaged Munitions has an effect, as before there were any.
        if damage_effects and target[0] == against:
            assert (pending.kind, pending.prompt, pending.player) == ("block_choice", "remove_die_to_roll", 0)
            g.apply(pending.options[0].payload)
            g.current()
            assert len(g.state.stack[-1].colors) == len(gathered) - 1
        else:
            assert pending.kind == "roll" and g.state.stack[-1].colors == gathered


def test_a_squadron_brings_no_card_of_a_ship():
    g = at_ship(YWING)
    for ship in g.state.ships:
        ship.faceup = ["damaged_munitions", "point_defense_failure"]
    attack_ship(g)
    assert g.current().kind == "roll"
    g = duel()
    for ship in g.state.ships:
        ship.faceup = ["damaged_munitions", "point_defense_failure"]
    attack_squadron(g)
    assert g.current().kind == "roll"


def test_the_attack_module_is_entered_for_one_ship_or_one_squadron():
    g = duel()
    for wrong in ({}, {"ship": 0, "squadron": 2}):
        with pytest.raises(ValueError, match="a ship or a squadron"):
            enter(g.ctx, "attack", **wrong)
