"""The salvo defense token (RRG Defense Tokens): the defender shoots back after the attack, driven through Game.

The fixtures are ``test_attack``'s: a CR90 (player 0, uid 0) attacks a ship with a salvo token (player 1, uid 1) front
to front, so the attacker is outside the arc of the rear battery that answers it.
"""

import copy
from dataclasses import fields, replace

import pytest

from armada.data.cards import BATTERY_COLORS, load_ship_card
from armada.engine.steps import Chance, Decision
from armada.geometry.arcs import in_arc
from armada.rules import checks
from armada.rules.attack import ATTACK, attack_state
from armada.rules.compiler import load_ruleset
from armada.rules.entries import entries_for
from armada.rules.flow.damage import HOLD
from armada.rules.flow.end import OVER, result
from tests.rules.flow.test_attack import (  # noqa: F401  (flow is a fixture)
    BASE, DONE, NONE, UP, X, Y, _doomed, activate, answer, ask, best_face, dice_for, face, facing, finish_attack, flow,
    gap, declare, payloads, place, roll, start, to_tokens,
)
from tests.rules.flow.test_phases import CR90, _find

CARRIER = "providence-class-carrier"  # a rear battery with a die of each color
ACCLAMATOR = "acclamator-i-class-assault-ship"  # one rear die at long range
FLOTILLA = "gr-75-medium-transports"
REAR = "rear"


def token(g, uid, kind):
    return next(i for i, (t, _) in enumerate(_find(g.state, uid).tokens) if t == kind)


def offered(g, uid=1):
    """The defense token types the pending decision offers ship ``uid``."""
    tokens = _find(g.state, uid).tokens
    return {tokens[p[1]][0] for p in payloads(ask(g, "spend_defense_token")) if p != DONE}


def attacked(defender=CARRIER, band="close", *, uid=1, ruleset=BASE, prepare=None, **extra):
    """The first attack, rolled, at the defender's token decision."""
    g = start(facing(CR90, defender, band, **extra), ruleset=ruleset)
    if prepare:
        prepare(g)
    activate(g)
    declare(g, defender=uid)
    roll(g, lambda c: best_face(g, c))
    to_tokens(g)
    return g


def fire(g, uid=1):
    """Spend salvo and finish the first attack; the game is then at the salvo's first ask."""
    answer(g, "spend_defense_token", ("token", token(g, uid, "salvo")))
    answer(g, "spend_defense_token", DONE)
    p = g.current()
    assert attack_state(g.state).kind == "salvo", p


# ---- the attack ----

@pytest.mark.parametrize("band", ["close", "medium", "long"])
def test_the_defender_shoots_back_with_its_rear_dice_at_that_range(flow, band):
    g = attacked(band=band)
    first = attack_state(g.state)
    fire(g)
    a = attack_state(g.state)
    assert (a.attacker, a.attacking_zone, a.defender, a.defending_zone, a.range, a.obstructed) == (
        1, REAR, 0, first.attacking_zone, band, False)
    me, target = _find(g.state, 1).placed(g.ctx.shapes), _find(g.state, 0).placed(g.ctx.shapes)
    assert not in_arc(me, REAR, (target, "front"), g.ctx.measurements.epsilon_mm)
    roll(g, lambda c: best_face(g, c))
    assert tuple(c for c, _ in attack_state(g.state).pool) == dice_for(g, CARRIER, REAR, band) != ()
    assert _find(g.state, 1).tokens[token(g, 1, "salvo")] == ("salvo", "exhausted")


def test_both_attacks_do_their_damage(flow):
    g = attacked()
    defender, attacker = _find(g.state, 1), _find(g.state, 0)
    first = sum(g.ctx.ruleset.dice.icons[f]["hit"] for _, f in attack_state(g.state).pool)
    shields = defender.shields["front"]
    fire(g)
    assert defender.shields["front"] == max(0, shields - first)  # suffered before the salvo is rolled
    front = attacker.shields["front"]
    faces = roll(g, lambda c: best_face(g, c))
    total = sum(g.ctx.ruleset.dice.icons[f]["hit"] for f in faces)
    finish_attack(g)
    assert total > 0
    assert front - attacker.shields["front"] + len(attacker.facedown) + len(attacker.faceup) == total
    assert ATTACK not in g.state.bindings and (HOLD, 1) not in g.state.bindings


def _between(defender, band):
    return (place(CR90, X, Y + gap(CR90, defender, band) / 2, 0.0),)


def _obstructed_attack(defender, band):
    g = start(facing(CR90, defender, band, extra0=_between(defender, band)))
    activate(g)
    declare(g, defender=2)  # uid 1 is the friendly ship in between
    assert attack_state(g.state).obstructed
    g.apply(ask(g, "remove_obstructed_die").options[0].payload)
    roll(g, lambda c: best_face(g, c))
    to_tokens(g)
    return g


def test_an_obstructed_salvo_loses_a_die(flow):
    g = _obstructed_attack(CARRIER, "medium")
    fire(g, 2)
    gathered = dice_for(g, CARRIER, REAR, "medium")
    p = ask(g, "remove_obstructed_die")
    assert p.player == 1 and payloads(p) == tuple(("die", c) for c in BATTERY_COLORS if c in gathered)
    g.apply(("die", gathered[0]))
    roll(g, lambda c: best_face(g, c))
    assert tuple(c for c, _ in attack_state(g.state).pool) == gathered[1:] != ()


def test_the_first_attacker_may_spend_its_tokens(flow):
    g = attacked()
    fire(g)
    roll(g, lambda c: best_face(g, c))
    to_tokens(g)
    assert ask(g, "spend_defense_token").player == 0
    assert offered(g, 0) == {t for t, _ in _find(g.state, 0).tokens}


def test_critical_effect_of_a_salvo(flow):
    g = attacked(band="medium", prepare=lambda g: _find(g.state, 0).shields.update(front=0))
    fire(g)
    roll(g, lambda c: face(g, c, crit=1))
    to_tokens(g)
    answer(g, "spend_defense_token", DONE)
    assert ask(g, "critical_effect").player == 1
    g.apply("standard")
    finish_attack(g)
    assert len(_find(g.state, 0).faceup) == 1


# ---- when it is offered ----

def test_salvo_is_not_offered_during_a_salvo(flow):
    g = attacked(prepare=lambda g: _find(g.state, 0).tokens.append(("salvo", "ready")))
    fire(g)
    roll(g, lambda c: best_face(g, c))
    to_tokens(g)
    assert "salvo" not in offered(g, 0) and offered(g, 0)
    # The same ship could answer an ordinary attack: only the kind of attack forbids it.
    g.state.bindings[ATTACK] = replace(attack_state(g.state), kind="ship")
    assert "salvo" in {_find(g.state, 0).tokens[i][0] for i, _ in
                       g.state.stack[-1]._spendable(g.state, g.ctx, attack_state(g.state))}


def test_not_offered_when_no_rear_die_reaches(flow):
    def prepare(g):
        card = load_ship_card(CARRIER)
        dice = g.ctx.ruleset.dice.dice
        short = tuple(n if dice[c].max_range == "close" else 0 for c, n in zip(BATTERY_COLORS, card.battery[REAR]))
        assert any(short)
        card = replace(card, battery={**card.battery, REAR: short})
        g.ctx = replace(g.ctx, cards={**g.ctx.cards, CARRIER: card})
    assert "salvo" in offered(attacked(band="close", prepare=prepare))
    assert "salvo" not in offered(attacked(band="medium", prepare=prepare))


def test_not_offered_when_the_obstruction_takes_the_only_die(flow):
    g = attacked(ACCLAMATOR, "long")
    assert len(dice_for(g, ACCLAMATOR, REAR, "long")) == 1 and "salvo" in offered(g)
    assert "salvo" not in offered(_obstructed_attack(ACCLAMATOR, "long"), 2)


@pytest.mark.parametrize("card, band, stops", [("depowered_armament", "long", True),
                                               ("depowered_armament", "medium", False)])
def test_standing_rules_of_the_salvo_ship_apply(flow, card, band, stops):
    g = attacked(band=band, prepare=lambda g: _find(g.state, 1).faceup.append(card))
    assert ("salvo" in offered(g)) is not stops


def test_disengaged_fire_control_forbids_an_obstructed_salvo(flow):
    g = _obstructed_attack(CARRIER, "medium")
    assert "salvo" in offered(g, 2)
    _find(g.state, 2).faceup.append("disengaged_fire_control")
    assert token(g, 2, "salvo") not in {i for i, _ in
                                        g.state.stack[-1]._spendable(g.state, g.ctx, attack_state(g.state))}


def test_a_card_dealt_by_the_first_attack_can_stop_the_salvo(flow):
    g = attacked(band="long")
    answer(g, "spend_defense_token", ("token", token(g, 1, "salvo")))
    ask(g, "spend_defense_token")
    _find(g.state, 1).faceup.append("depowered_armament")
    g.apply(DONE)
    ask(g, "attack_zone")
    assert ATTACK not in g.state.bindings and (HOLD, 1) not in g.state.bindings


def test_never_offered_with_the_feature_off(flow):
    rs = load_ruleset(BASE, features={"salvo_token": False})
    assert "defense_token.salvo" not in rs.entries and "salvo" not in rs.rules.attack_kinds
    assert "salvo" in {t for t, _ in _find(attacked(ruleset=rs).state, 1).tokens}
    assert "salvo" not in offered(attacked(ruleset=rs))


# ---- dice and counts ----

def test_a_concentrate_fire_token_rerolls_in_a_salvo(flow):
    g = attacked(prepare=lambda g: _find(g.state, 1).command_tokens.append("concentrate_fire"))
    fire(g)
    faces = roll(g, lambda c: best_face(g, c))
    p = ask(g, "use_command")
    assert p.player == 1
    g.apply("token")
    answer(g, "block_choice", 0)
    assert isinstance(g.current(), Chance) and g.current().kind == "roll_die"
    g.resolve_chance(faces[0])
    assert len(attack_state(g.state).pool) == len(faces)


def test_dice_cannot_be_added_to_a_salvo(flow):
    g = attacked(prepare=lambda g: setattr(_find(g.state, 1), "revealed_dial", "concentrate_fire"))
    fire(g)
    roll(g, lambda c: best_face(g, c))
    pool = attack_state(g.state).pool
    answer(g, "use_command", "dial")
    g.apply(ask(g, "block_choice").options[0].payload)  # the color add_dice would add
    assert isinstance(g.current(), Decision) and attack_state(g.state).pool == pool


def test_the_salvo_uses_up_nobodys_attack(flow):
    beside = place(CR90, X + gap(CR90, CR90, "close"), Y, UP)  # a second target, in the attacker's right arc
    g = attacked(extra1=(beside,))
    n = g.ctx.ruleset.rules.attacks_per_activation
    fire(g)
    finish_attack(g)
    counts = {uid: g.state.bindings.get((checks.SHIP_ATTACKS, uid), 0) for uid in (0, 1)}
    assert counts == {0: 1, 1: 0}
    zones = [p for p in payloads(ask(g, "attack_zone")) if p != NONE]
    assert n > 1 and zones and ("zone", "front") not in zones


def test_a_salvo_answering_the_second_attack_leads_on_to_the_maneuver():
    """With the real maneuver module (no ``flow`` stub), the activating ship surviving the salvo."""
    beside = place(CR90, X + gap(CR90, CR90, "close"), Y, UP)  # the first attack's target, in the right arc
    g = start(facing(CR90, CARRIER, "close", extra1=(beside,)))
    opened = []

    def record(state, ctx, moment, bindings):
        opened.append(moment)
        return entries_for(state, ctx, moment, bindings)

    g.ctx = replace(g.ctx, entries_for=record)
    activate(g)
    declare(g, defender=2, zone="right", defending_zone="left")
    roll(g, lambda c: best_face(g, c))
    while g.current().kind != "attack_zone":
        g.apply(DONE)
    declare(g)
    roll(g, lambda c: best_face(g, c))
    to_tokens(g)
    fire(g)
    roll(g, lambda c: best_face(g, c))
    while (g.current(), g.state.bindings.get(ATTACK))[1] is not None:
        g.apply(DONE)
    assert not _find(g.state, 0).destroyed
    answer(g, "use_command", "not_now")  # the navigate dial: the maneuver has begun
    assert ask(g, "course").player == 0
    assert any(m.startswith("maneuver.") for m in opened)
    assert not [k for k in g.state.bindings if k == ATTACK or (isinstance(k, tuple) and k[0] == HOLD)]


# ---- destruction ----

def test_a_destroyed_last_ship_still_fires_then_the_game_ends(flow):
    g = attacked(prepare=_doomed)
    fire(g)
    defender, attacker = _find(g.state, 1), _find(g.state, 0)
    assert len(defender.facedown) + len(defender.faceup) >= load_ship_card(CARRIER).hull
    assert not defender.destroyed and g.state.players[0].score == 0 and g.state.phase != OVER
    shields = attacker.shields["front"]
    roll(g, lambda c: best_face(g, c))
    assert finish_attack(g) is None
    assert attacker.shields["front"] < shields and not attacker.destroyed
    assert defender.destroyed and g.state.phase == OVER and g.state.stack == []
    r = result(g.state, g.ctx)
    assert (r.scores, r.winner) == ((load_ship_card(CARRIER).points, 0), 0)


def test_a_destroyed_last_non_flotilla_still_fires_then_its_side_loses(flow):
    """Flotillas do not hold a fleet here, so the flotilla left beside the salvo ship does not keep the game going."""
    def prepare(g):
        _doomed(g)
        scoring = replace(g.ctx.ruleset.scoring, flotillas_hold_fleet=False)
        g.ctx = replace(g.ctx, ruleset=replace(g.ctx.ruleset, scoring=scoring))
    spare = place(FLOTILLA, X + 3 * gap(CR90, CR90, "long"), Y, UP)
    g = attacked(prepare=prepare, extra1=(spare,))
    fire(g)
    defender, attacker, flotilla = (_find(g.state, uid) for uid in (1, 0, 2))
    assert flotilla.owner == 1 and g.ctx.cards[FLOTILLA].flotilla
    assert not defender.destroyed and g.state.phase != OVER
    shields = attacker.shields["front"]
    roll(g, lambda c: best_face(g, c))
    assert finish_attack(g) is None
    assert attacker.shields["front"] < shields and not attacker.destroyed
    assert defender.destroyed and not flotilla.destroyed and g.state.phase == OVER and g.state.stack == []
    r = result(g.state, g.ctx)
    assert (r.scores, r.winner) == ((load_ship_card(CARRIER).points, 0), 0)


def test_both_last_ships_destroyed_are_both_scored(flow):
    def prepare(g):
        _doomed(g, 0)
        _doomed(g, 1)
    g = attacked(prepare=prepare)
    fire(g)
    roll(g, lambda c: best_face(g, c))
    assert finish_attack(g) is None
    assert all(s.destroyed for s in g.state.ships) and g.state.phase == OVER
    scores = (load_ship_card(CARRIER).points, load_ship_card(CR90).points)
    assert tuple(p.score for p in g.state.players) == scores == result(g.state, g.ctx).scores


def test_a_salvo_that_destroys_the_last_attacker_ends_the_game_with_the_defender_alive(flow):
    g = attacked(prepare=lambda g: _doomed(g, 0))
    fire(g)
    roll(g, lambda c: best_face(g, c))
    assert finish_attack(g) is None
    assert _find(g.state, 0).destroyed and not _find(g.state, 1).destroyed and g.state.phase == OVER
    assert result(g.state, g.ctx).winner == 1


def test_a_salvo_that_destroys_the_activating_ship_ends_its_activation():
    """With the real maneuver module (no ``flow`` stub): no more attacks, no maneuver, and the game goes on."""
    far = 3 * gap(CR90, CR90, "long")
    g = attacked(prepare=lambda g: _doomed(g, 0), uid=2, extra0=(place(CR90, X + far, Y, UP),))
    opened = []

    def record(state, ctx, moment, bindings):
        opened.append(moment)
        return entries_for(state, ctx, moment, bindings)

    g.ctx = replace(g.ctx, entries_for=record)
    pose = _find(g.state, 0).pose
    fire(g, 2)
    roll(g, lambda c: best_face(g, c))
    finish_attack(g)
    ship = _find(g.state, 0)
    assert ship.destroyed and ship.pose == pose
    assert ask(g, "activate_ship").player == 1 and g.state.phase != OVER
    assert not any(m.startswith("maneuver.") for m in opened)
    assert g.state.players[1].score == load_ship_card(CR90).points


# ---- clones ----

def _facts(state):
    """The state's fields, the random generator by its own state."""
    return {**{f.name: getattr(state, f.name) for f in fields(state)}, "rng": state.rng.getstate()}


def _play_on(g, answers=None):
    """Play to the end of the attack, noting each answer (or giving the noted ones); the final public facts."""
    noted = []
    given = iter(answers) if answers is not None else None
    while (p := g.current()) is not None and p.kind != "attack_zone":
        if isinstance(p, Chance):
            out = next(given) if given else tuple(best_face(g, c) for c in g.state.stack[-1].colors)
            g.resolve_chance(out)
        else:
            out = next(given) if given else (DONE if DONE in payloads(p) else p.options[0].payload)
            g.apply(out)
        noted.append(out)
    return noted


@pytest.mark.parametrize("rolled", [False, True])
def test_a_clone_made_mid_salvo_plays_on_identically(flow, rolled):
    spare = place(CARRIER, X + 3 * gap(CR90, CR90, "long"), Y, UP)
    g = attacked(prepare=lambda g: _doomed(g, 1), extra1=(spare,))
    fire(g)
    if rolled:
        roll(g, lambda c: best_face(g, c))
        g.current()
    twin = g.clone()
    before = copy.deepcopy(_facts(twin.state))
    noted = _play_on(g)
    assert noted and _find(g.state, 1).destroyed
    assert _facts(twin.state) == before  # the original's play did not touch the clone
    assert (HOLD, 1) in twin.state.bindings
    assert _play_on(twin, noted) == noted
    assert _facts(twin.state) == _facts(g.state)
