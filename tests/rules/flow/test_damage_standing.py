"""Standing damage cards (spec 5): ``standing = { cannot = ... }`` / ``{ modify = ... }`` entries on a ship's face-up
cards, read through the checks in ``armada.rules.checks`` at fixed points of the flow.

Each test puts a card face up on a ship directly (``ship.faceup``) and compares the flow with and without it.
Expected numbers come from the card entries' data and the ship card data.
"""

import math

import pytest

from armada.data.cards import load_ship_card
from armada.rules import checks
from armada.rules.attack import attack_state
from armada.rules.blocks import RunBlocks
from armada.engine.setup import new_game
from armada.engine.steps import Chance
from armada.rules.compiler import compile_ruleset, load_ruleset
from armada.rules.flow.activation import DialOrToken
from armada.rules.flow.attack import targets
from armada.rules.flow.maneuver import course_options, yaw_chart
from armada.rules.flow.status_phase import ReadyShips
from armada.rules.registry import FlowModule
from armada.rulesets.loader import RulesetError, load_raw_ruleset
from armada.scenarios.scenario import load_scenario
from tests.rules.flow.test_attack import (
    CR90, DONE, NONE, UP, VICTORY, StubManeuver, X, Y, activate, answer, ask, best_face, declare, face, facing,
    finish_attack, gap, payloads, place, roll, start, to_tokens,
)
from tests.rules.flow.test_damage_cards import game, uid_of
from tests.rules.flow.test_phases import BASE, _find
from tests.rules.test_compiler import raw_with


@pytest.fixture
def flow(scratch_registry):
    """The real attack flow with a stub maneuver (as in test_attack; restored afterwards)."""
    for name in load_raw_ruleset(BASE).flow:
        if name.startswith("maneuver."):
            scratch_registry.FLOW_MODULES.pop(name, None)
            scratch_registry.flow_module(name)(lambda ctx, name=name: FlowModule(name, begin=StubManeuver))
    return scratch_registry


def rules(g, card):
    """The standing rules of a card's entry, as plain tables."""
    return [dict(r) for r in g.ctx.ruleset.entries[f"damage_card.{card}"].standing]


def faceup(g, uid, *cards):
    _find(g.state, uid).faceup = list(cards)


# ---- modify: stats ----

def test_power_failure_halves_engineering_down():
    g = game()
    vsd = uid_of(g, VICTORY)
    ship = _find(g.state, vsd)
    e = load_ship_card(VICTORY).engineering
    assert checks.stat(g.state, g.ctx, ship, "engineering") == e
    faceup(g, vsd, "power_failure")
    (rule,) = rules(g, "power_failure")
    modify = dict(rule["modify"])
    assert (modify["stat"], modify["half"]) == ("engineering", "down")
    assert checks.stat(g.state, g.ctx, ship, "engineering") == e // 2
    assert checks.stat(g.state, g.ctx, ship, "command") == load_ship_card(VICTORY).command


def test_repair_discarding_power_failure_restores_engineering(flow):
    """Review Focus 4: Repair discards Power Failure mid-activation; engineering is whole again at once."""
    g = start(facing(VICTORY, CR90, "long"))
    ship = _find(g.state, 0)
    ship.dials[0] = "repair"
    ship.command_tokens = ["repair"]
    faceup(g, 0, "power_failure")
    e = load_ship_card(VICTORY).engineering
    activate(g)
    answer(g, "use_command", "both")
    menu = payloads(ask(g, "spend_points"))
    reduced = e // 2
    assert g.state.bindings[("points", "repair")] == reduced + math.ceil(reduced / 2)
    discard = next(p for p in menu if p != DONE and p[1] == "discard_damage_card")
    g.apply(discard)
    answer(g, "block_choice", ("faceup", 0, "power_failure"))
    assert ship.faceup == []
    assert checks.stat(g.state, g.ctx, ship, "engineering") == e


# ---- cannot: attacks ----

def test_depowered_armament_drops_long_range_targets(flow):
    g = start(facing(VICTORY, CR90, "long"))
    found = targets(g.state, g.ctx, 0, "front")
    assert found and {t.range for t in found} == {"long"}
    assert rules(g, "depowered_armament") == [{"cannot": "attack_at_range", "range": "long"}]
    faceup(g, 0, "depowered_armament")
    assert targets(g.state, g.ctx, 0, "front") == ()


def test_disengaged_fire_control_drops_obstructed_targets(flow):
    between = place(CR90, X, Y + gap(CR90, CR90, "medium") / 2, 0.0)  # a friendly ship across the line of sight
    g = start(facing(CR90, CR90, "medium", extra0=(between,)))
    found = targets(g.state, g.ctx, 0, "front")
    assert any(t.obstructed for t in found)
    faceup(g, 0, "disengaged_fire_control")
    assert targets(g.state, g.ctx, 0, "front") == tuple(t for t in found if not t.obstructed)


def _play_to_round_2_attack(g):
    """Answer everything (no more attacks, first options, sampled dice) until ship 0's first attack_zone in round 2."""
    while True:
        p = g.current()
        if isinstance(p, Chance):
            g.resolve_chance()
        elif p.kind == "attack_zone" and g.state.round == 2 and dict(p.context)["ship"] == 0:
            return p
        elif p.kind == "attack_zone":
            g.apply(NONE)
        elif p.kind == "activate_ship" and ("ship", 0) in payloads(p):
            g.apply(("ship", 0))
        else:
            g.apply(p.options[0].payload)


def test_coolant_discharge_second_ship_attack_not_offered(flow):
    beside = place(CR90, X + gap(CR90, CR90, "close"), Y, UP)  # in the attacker's right arc
    g = start(facing(CR90, CR90, "close", extra1=(beside,)))
    assert g.ctx.ruleset.rules.attacks_per_activation > 1
    (rule,) = rules(g, "coolant_discharge")
    assert rule["cannot"] == "more_ship_attacks_per_round"
    faceup(g, 0, "coolant_discharge")
    activate(g)
    for _ in range(rule["max"]):
        p = ask(g, "attack_zone")
        g.apply(p.options[0].payload)
        finish_attack(g)
    assert payloads(ask(g, "attack_zone")) == (NONE,)
    assert g.state.bindings[("ship_attacks", 0)] == rule["max"]
    p = _play_to_round_2_attack(g)  # the Status Phase clears the count
    assert ("ship_attacks", 0) not in g.state.bindings
    assert len(payloads(p)) > 1


def test_coolant_discharge_counts_without_the_card(flow):
    """The count runs for every ship; without the card a second attack is offered."""
    beside = place(CR90, X + gap(CR90, CR90, "close"), Y, UP)
    g = start(facing(CR90, CR90, "close", extra1=(beside,)))
    activate(g)
    g.apply(ask(g, "attack_zone").options[0].payload)
    finish_attack(g)
    assert g.state.bindings[("ship_attacks", 0)] == 1
    assert len(payloads(ask(g, "attack_zone"))) > 1


def _accuracy_then_hits(g):
    first = []

    def pick(c):
        if not first:
            first.append(c)
            return face(g, c, accuracy=1)
        return face(g, c, hit=1)
    return roll(g, pick)


def test_blinded_gunners_no_accuracy_decision(flow):
    g = start(facing(CR90, VICTORY, "medium"))
    assert rules(g, "blinded_gunners") == [{"cannot": "spend_icon", "icon": "accuracy"}]
    faceup(g, 0, "blinded_gunners")
    activate(g)
    declare(g)
    _accuracy_then_hits(g)
    assert ask(g, "spend_defense_token")  # no spend_accuracy decision first
    assert attack_state(g.state).locked_tokens == ()


def test_targeter_disruption_no_critical(flow):
    g = start(facing(CR90, CR90, "close"))
    defender = _find(g.state, 1)
    defender.shields["front"] = 0
    faceup(g, 0, "targeter_disruption")
    activate(g)
    declare(g)
    roll(g, lambda c: face(g, c, crit=1))
    to_tokens(g)
    answer(g, "spend_defense_token", DONE)
    assert g.current().kind != "critical_effect"
    finish_attack(g)
    assert defender.faceup == [] and defender.facedown


# ---- cannot: defense tokens ----

def test_faulty_countermeasures_exhausted_not_spendable(flow):
    g = start(facing(CR90, VICTORY, "close"))
    defender = _find(g.state, 1)
    redirect = next(i for i, (t, _) in enumerate(defender.tokens) if t == "redirect")
    defender.tokens[redirect] = ("redirect", "exhausted")
    faceup(g, 1, "faulty_countermeasures")
    activate(g)
    declare(g)
    roll(g, lambda c: best_face(g, c))
    to_tokens(g)
    offered = payloads(ask(g, "spend_defense_token"))
    assert ("token", redirect) not in offered
    ready = [("token", i) for i, (_, s) in enumerate(defender.tokens) if s == "ready"]
    assert ready and set(ready) <= set(offered)


def test_capacitor_failure_no_redirect_when_defending_zone_empty(flow):
    g = start(facing(CR90, VICTORY, "close"))
    defender = _find(g.state, 1)
    defender.shields["front"] = 0
    redirects = [("token", i) for i, (t, _) in enumerate(defender.tokens) if t == "redirect"]
    faceup(g, 1, "capacitor_failure")
    activate(g)
    declare(g)
    roll(g, lambda c: best_face(g, c))
    to_tokens(g)
    offered = payloads(ask(g, "spend_defense_token"))
    assert redirects and not set(redirects) & set(offered)
    assert len(offered) > 1  # brace is still offered


def test_capacitor_failure_redirect_allowed_with_shields(flow):
    g = start(facing(CR90, VICTORY, "close"))
    defender = _find(g.state, 1)
    assert defender.shields["front"] > 0
    redirects = [("token", i) for i, (t, _) in enumerate(defender.tokens) if t == "redirect"]
    faceup(g, 1, "capacitor_failure")
    activate(g)
    declare(g)
    roll(g, lambda c: best_face(g, c))
    to_tokens(g)
    assert set(redirects) <= set(payloads(ask(g, "spend_defense_token")))


def test_compartment_fire_tokens_stay_exhausted():
    g = game()
    vsd, cr90 = uid_of(g, VICTORY), uid_of(g, CR90)
    for uid in (vsd, cr90):
        s = _find(g.state, uid)
        s.tokens = [(t, "exhausted") for t, _ in s.tokens]
    faceup(g, vsd, "compartment_fire")
    g.state.stack.append(ReadyShips())
    g.current()
    assert {s for _, s in _find(g.state, vsd).tokens} == {"exhausted"}
    assert {s for _, s in _find(g.state, cr90).tokens} == {"ready"}


# ---- cannot: shields ----

def _repair_item(g, block):
    """The block path of the repair menu item that runs ``block``."""
    menu = g.ctx.ruleset.entries["command.repair"].then[0].args.get("menu")
    i = next(i for i, item in enumerate(menu) if item.get("do")[0].name == block)
    return f"then[0].menu[{i}].do"


def _run_item(g, uid, block):
    ship = _find(g.state, uid)
    g.state.stack.append(RunBlocks("command.repair", _repair_item(g, block), 0,
                                   (("owner", ship.owner), ("ship", uid))))
    return g.current()


def _shield_game(*cards):
    """A VSD with its first hull zone empty and the next one below its maximum (not empty)."""
    g = game()
    g.auto_single = False  # a one-option block choice is still asked
    vsd = uid_of(g, VICTORY)
    ship = _find(g.state, vsd)
    zones = g.ctx.ruleset.rules.hull_zones
    ship.shields[zones[0]] = 0
    ship.shields[zones[1]] = load_ship_card(VICTORY).shields[zones[1]] - 1
    assert ship.shields[zones[1]] > 0
    faceup(g, vsd, *cards)
    return g, vsd, zones


def test_capacitor_failure_no_recover_or_move_into_empty_zone():
    g, vsd, zones = _shield_game()
    empty, low, beside = zones[0], zones[1], zones[-1]  # beside: full, adjacent to the empty zone
    assert set(payloads(_run_item(g, vsd, "recover_shield"))) == {empty, low}
    g, vsd, zones = _shield_game("capacitor_failure")
    assert payloads(_run_item(g, vsd, "recover_shield")) == (low,)

    g, vsd, zones = _shield_game()
    assert beside in payloads(_run_item(g, vsd, "move_shield"))
    g.apply(beside)
    assert payloads(g.current()) == (empty,)
    g, vsd, zones = _shield_game("capacitor_failure")
    ship = _find(g.state, vsd)
    assert not checks.may_move_shield_to(g.state, g.ctx, ship, empty)
    assert checks.may_move_shield_to(g.state, g.ctx, ship, low)
    sources = payloads(_run_item(g, vsd, "move_shield"))
    assert sources and beside not in sources  # its only zone below maximum is the empty one
    g.apply(sources[0])
    assert empty not in payloads(g.current())


# ---- modify: yaw ----

def test_thrust_control_lowers_last_adjustable_joint():
    g = game()
    cr90 = uid_of(g, CR90)
    ship = _find(g.state, cr90)
    printed = load_ship_card(CR90).speed_chart
    ship.speed = max(printed)
    (rule,) = rules(g, "thrust_control_malfunction")
    modify = dict(rule["modify"])
    assert modify["yaw"] == "last_adjustable"
    before = course_options(g.state, g.ctx, ship, None)
    assert yaw_chart(g.state, g.ctx, ship, None, 0) == printed
    faceup(g, cr90, "thrust_control_malfunction")
    joints = printed[ship.speed]
    last = max(j for j, n in enumerate(joints) if n > 0)
    expected = tuple(n + modify["add"] * (j == last) for j, n in enumerate(joints))
    chart = yaw_chart(g.state, g.ctx, ship, None, 0)
    assert chart[ship.speed] == expected
    assert {s: c for s, c in chart.items() if s != ship.speed} == {s: c for s, c in printed.items() if s != ship.speed}
    after = course_options(g.state, g.ctx, ship, None)
    assert set(after) < set(before)
    assert all(abs(n) <= m for _, clicks, _ in after for n, m in zip(clicks, expected))


def test_thrust_control_never_below_zero():
    g = game()
    vsd = uid_of(g, VICTORY)
    ship = _find(g.state, vsd)
    printed = load_ship_card(VICTORY).speed_chart
    ship.speed = max(printed)
    (rule,) = rules(g, "thrust_control_malfunction")
    drop = -dict(rule["modify"])["add"]
    total = sum(printed[ship.speed])
    faceup(g, vsd, *["thrust_control_malfunction"] * (total // drop + 2))
    assert yaw_chart(g.state, g.ctx, ship, None, 0)[ship.speed] == tuple(0 for _ in printed[ship.speed])


# ---- standing entries and validation ----

def test_standing_entries_never_run_at_moments():
    g = game()
    standing = [t for t in g.ctx.ruleset.entries.values() if t.standing is not None]
    # Only Life Support Failure also has a one-shot half (its steps at dealt_faceup); the standing half never runs.
    assert len(standing) >= 10 and all(t.when is None for t in standing if t.id != "damage_card.life_support_failure")
    assert all(isinstance(t.standing, tuple) for t in standing)
    assert len(rules(g, "capacitor_failure")) == 2


def test_feature_off_no_standing_effect():
    g = game({"damage_effects": False})
    vsd = uid_of(g, VICTORY)
    ship = _find(g.state, vsd)
    faceup(g, vsd, "power_failure")
    assert checks.stat(g.state, g.ctx, ship, "engineering") == load_ship_card(VICTORY).engineering


@pytest.mark.parametrize(("standing", "field"), [
    ('{ cannot = "fly" }', "standing.cannot"),
    ('{ cannot = "attack_at_range", range = "long", colour = "red" }', "standing.colour"),
    ('{ cannot = "attack_at_range" }', "standing.range"),
    ('[ { cannot = "ready_defense_tokens" }, { cannot = "nope" } ]', "standing[1].cannot"),
    ('{ cannot = "ready_defense_tokens", modify = { stat = "engineering", add = 1 } }', "standing"),
    ('{ }', "standing"),
    ('[]', "standing"),
    ('{ modify = { stat = "speed", add = 1 } }', "standing.modify.stat"),
    ('{ modify = { stat = "engineering", half = "sideways" } }', "standing.modify.half"),
    ('{ modify = { stat = "engineering", add = "one" } }', "standing.modify.add"),
    ('{ modify = { stat = "engineering", half = "down", add = 1 } }', "standing.modify"),
    ('{ modify = { yaw = "first", add = -1 } }', "standing.modify.yaw"),
    ('{ modify = { yaw = "last_adjustable", half = "down" } }', "standing.modify.half"),
    ('{ modify = "half" }', "standing.modify"),
])
def test_standing_validation_errors(standing, field, tmp_path):
    raw = raw_with(tmp_path, f"[damage_card.t]\nstanding = {standing}\n")
    with pytest.raises(RulesetError) as e:
        compile_ruleset(raw)
    assert (e.value.entry, e.value.field) == ("damage_card.t", field), str(e.value)


def test_have_command_tokens_blocks_gaining_one(tmp_path):
    """Life Support Failure's standing half (its entry comes with its one-shot half): a revealed dial offers no
    token."""
    folder = tmp_path / "ls"
    folder.mkdir()
    (folder / "ruleset.toml").write_text('id = "ls"\nextends = "amg-1.6.0"\nrules = ["r.toml"]\n')
    (folder / "r.toml").write_text(
        '[damage_card.life_support_failure]\nstanding = { cannot = "have_command_tokens" }\n')

    def dial_options(*cards):
        g = new_game(load_ruleset(folder), load_scenario("core_learn"), 0, auto_single=False)
        vsd = uid_of(g, VICTORY)
        ship = _find(g.state, vsd)
        faceup(g, vsd, *cards)
        ship.revealed_dial = g.ctx.ruleset.rules.commands[0]
        assert checks.may_gain_command_token(g.state, g.ctx, ship) == (not cards)
        g.state.stack.append(DialOrToken(vsd))
        return payloads(g.current())

    assert dial_options() == ("dial", "token")
    assert dial_options("life_support_failure") == ("dial",)
