"""Triggered damage cards (spec 5): Crew Panic, Damaged Controls, Damaged Munitions, Ruptured Engine and Thruster
Fissure, gathered from a ship's face-up cards at their moments and run through Game.

Each test puts the card face up on a ship, plays to the card's moment and checks what it did. Amounts and
thresholds come from the card entries' data.
"""

import math

import pytest

from armada.data.cards import load_ship_card
from armada.data.config import load_measurements
from armada.engine.observation import observe
from armada.engine.steps import Decision
from armada.geometry.primitives import Pose
from armada.rules.attack import ATTACK, attack_state
from armada.rules.flow.activation import DIAL_REVEALED
from armada.rules.registry import FlowModule
from armada.rulesets.loader import load_raw_ruleset
from tests.engine.test_observation import strings
from tests.rules.flow.test_attack import X as AX, Y as AY
from tests.rules.flow.test_attack import StubManeuver, declare, dice_for, facing, gap, roll
from tests.rules.flow.test_attack import place as attack_place, start as attack_start
from tests.rules.flow.test_damage_oneshot import arg, card_question, dealt, pick
from tests.rules.flow.test_maneuver import (
    FAR, X, Y, answer, ask, blocked_start, entry_arg, onto, payloads, place, start, steer, to_maneuver,
)
from tests.rules.flow.test_phases import BASE, CR90, VICTORY, _find

UP = math.pi / 2
CP, DC, DM, RE, TF = "crew_panic", "damaged_controls", "damaged_munitions", "ruptured_engine", "thruster_fissure"


@pytest.fixture
def flow(scratch_registry):
    """The real attack flow with a stub maneuver (as in test_attack; restored afterwards)."""
    for name in load_raw_ruleset(BASE).flow:
        if name.startswith("maneuver."):
            scratch_registry.FLOW_MODULES.pop(name, None)
            scratch_registry.flow_module(name)(lambda ctx, name=name: FlowModule(name, begin=StubManeuver))
    return scratch_registry


def faceup(g, uid, *cards):
    _find(g.state, uid).faceup = list(cards)


def amount(g, card):
    return arg(g, card, "suffer_damage", "amount")


def zones(g):
    return g.ctx.ruleset.rules.hull_zones


def suffer_on_shields(g, uid, card):
    """Answer the card's hull zone question with a zone that has the shields to take it; return (zone, before)."""
    s = _find(g.state, uid)
    p = card_question(g, "hull_zone")
    assert p.player == s.owner and payloads(p) == zones(g)
    zone = max(zones(g), key=lambda z: s.shields[z])
    assert s.shields[zone] >= amount(g, card)
    before = s.shields[zone]
    pick(g, zone)
    return zone, before


# ---- Crew Panic ----

def crew_panic_game(copies=1):
    g = start([place(CR90, Pose(X, Y, UP))], [place(CR90, FAR)], dials={0: ("repair",)})
    faceup(g, 0, *[CP] * copies)
    answer(g, "activate_ship", ("ship", 0))
    return g


def test_crew_panic_damage_path():
    g = crew_panic_game()
    s = _find(g.state, 0)
    p = card_question(g, CP)
    assert p.player == 0 and payloads(p) == ("damage", "discard_dial")
    pick(g, "damage")
    zone, before = suffer_on_shields(g, 0, CP)
    assert s.shields[zone] == before - amount(g, CP)
    ask(g, "dial_or_token")  # the dial is still revealed
    assert s.revealed_dial == "repair"


def test_crew_panic_discard_path_reveals_nothing_this_round():
    g = crew_panic_game()
    s = _find(g.state, 0)
    events = len(g.state.events)
    shields = dict(s.shields)
    dials = list(s.dials)
    assert dials[0] == "repair"
    pick(g, "discard_dial")
    assert s.dials == dials[1:] and s.revealed_dial is None and s.shields == shields
    assert ask(g, "attack_zone")  # no dial_or_token: nothing was revealed
    assert not [e for e in g.state.events[events:] if e.kind == DIAL_REVEALED]
    obs = observe(g, 1)
    view = next(v for v in obs.ships if v.uid == 0)
    assert view.dials is None and view.revealed_dial is None and view.dial_count == len(dials) - 1
    seen = [e for e in obs.events if e.kind == DIAL_REVEALED and e.data[0] == 0]
    assert "repair" not in set(strings((view, seen, obs.bindings)))


def test_crew_panic_no_dial_does_nothing():
    g = start([place(CR90, Pose(X, Y, UP))], [place(CR90, FAR)])
    faceup(g, 0, CP)
    _find(g.state, 0).dials = []
    answer(g, "activate_ship", ("ship", 0))
    assert ask(g, "attack_zone")


def test_two_crew_panics_discard_one_dial():
    g = crew_panic_game(copies=2)
    dials = list(_find(g.state, 0).dials)
    pick(g, "discard_dial")
    assert _find(g.state, 0).dials == dials[1:]
    assert ask(g, "attack_zone")  # the second copy has no dial to act on


# ---- Damaged Controls ----

def deals(g):
    return arg(g, DC, "deal_damage_card", "count")


def test_damaged_controls_obstacle_and_ship_overlap_each_deal_one():
    assert arg(onto("debris_field_1"), DC, "deal_damage_card", "faceup") is False
    g = onto("debris_field_1")
    faceup(g, 0, DC)
    s = _find(g.state, 0)
    to_maneuver(g)
    steer(g, (0, 0), "left")
    debris = entry_arg(g, "obstacle.debris", "suffer_damage", "amount")
    zone = max(zones(g), key=lambda z: s.shields[z])
    assert s.shields[zone] >= debris  # the debris damage stays on the shields
    answer(g, "block_choice", zone)
    assert len(s.facedown) == deals(g)
    assert ask(g, "activate_ship")

    length = load_measurements().bases[load_ship_card(CR90).size].length_mm
    g, _ = blocked_start(others=[(length * 0.75, 0.0)])
    faceup(g, 0, DC)
    faceup(g, 1, DC)  # only the moving ship overlaps
    to_maneuver(g)
    steer(g, (0, 0), "left")
    n = g.ctx.ruleset.rules.overlap_damage_cards
    assert len(_find(g.state, 0).facedown) == n + deals(g)
    assert len(_find(g.state, 1).facedown) == n
    assert ask(g, "activate_ship")


# ---- Damaged Munitions ----

def test_damaged_munitions_removes_one_die_before_roll(flow):
    g = attack_start(facing(VICTORY, CR90, "close"))
    faceup(g, 0, DM)
    answer(g, "activate_ship", ("ship", 0))
    answer(g, "dial_or_token", "dial")
    declare(g)
    gathered = dice_for(g, VICTORY, "front", "close")
    p = card_question(g, "remove_die_to_roll")
    colors = tuple(c for c in g.ctx.ruleset.dice.dice if c in gathered)
    assert p.player == 0 and payloads(p) == colors
    g.apply(colors[-1])
    roll(g, lambda c: g.ctx.ruleset.dice.dice[c].faces[0])
    expected = list(gathered)
    expected.remove(colors[-1])
    assert [c for c, _ in attack_state(g.state).pool] == expected


def test_damaged_munitions_before_obstruction_removal(flow):
    between = attack_place(CR90, AX, AY + gap(CR90, CR90, "medium") / 2, 0.0)  # a friendly ship across the line of sight
    g = attack_start(facing(CR90, CR90, "medium", extra0=(between,)))
    faceup(g, 0, DM)
    answer(g, "activate_ship", ("ship", 0))
    answer(g, "dial_or_token", "dial")
    declare(g, defender=2)
    assert attack_state(g.state).obstructed
    card_question(g, "remove_die_to_roll")


def test_damaged_munitions_last_die_cancels_attack(flow):
    g = attack_start(facing(VICTORY, CR90, "close"))
    gathered = dice_for(g, VICTORY, "front", "close")
    faceup(g, 0, *[DM] * len(gathered))  # one die each
    defender = _find(g.state, 1)
    shields = dict(defender.shields)
    answer(g, "activate_ship", ("ship", 0))
    answer(g, "dial_or_token", "dial")
    declare(g)
    for _ in gathered:
        p = card_question(g, "remove_die_to_roll")
        g.apply(p.options[0].payload)
    p = g.current()
    assert isinstance(p, Decision) and p.kind == "attack_zone", p  # cancelled: no roll, no damage
    assert ATTACK not in g.state.bindings
    assert defender.shields == shields and defender.facedown == [] and defender.faceup == []


# ---- Ruptured Engine ----

def test_ruptured_engine_only_above_speed_1():
    probe = start([place(CR90, Pose(X, Y, UP))], [place(CR90, FAR)])
    above = probe.ctx.ruleset.entries[f"damage_card.{RE}"].condition.get("speed_above")
    assert above + 1 <= max(load_ship_card(CR90).speed_chart)
    for speed, suffers in ((above, False), (above + 1, True)):
        g = start([place(CR90, Pose(X, Y, UP), speed)], [place(CR90, FAR)])
        faceup(g, 0, RE)
        s = _find(g.state, 0)
        to_maneuver(g)
        steer(g, (0,) * speed, "left")
        if suffers:
            zone, before = suffer_on_shields(g, 0, RE)
            assert s.shields[zone] == before - amount(g, RE)
        assert ask(g, "activate_ship")


# ---- Thruster Fissure ----

def navigate_game(speed, half="dial"):
    """Ship 0 (Thruster Fissure face up, a navigate dial and token) at ``speed``, resolving navigate's ``half``."""
    g = start([place(CR90, Pose(X, Y, UP), speed)], [place(CR90, FAR)], dials={0: ("navigate",)},
              tokens={0: ("navigate",)})
    faceup(g, 0, TF)
    to_maneuver(g)
    answer(g, "use_command", half)
    return g


def test_thruster_fissure_on_navigate_change_not_on_overlap_retry():
    low = min(load_ship_card(CR90).speed_chart)
    g = navigate_game(low)  # dial only, +1: one damage, once the command has resolved
    s = _find(g.state, 0)
    pick(g, low + 1)
    zone, before = suffer_on_shields(g, 0, TF)
    assert s.shields[zone] == before - amount(g, TF) and s.speed == low + 1
    ask(g, "add_yaw")

    g = navigate_game(low)  # the same speed: no change, no damage
    pick(g, low)
    ask(g, "add_yaw")

    length = load_measurements().bases[load_ship_card(CR90).size].length_mm
    g, _ = blocked_start(others=[(length * 0.75, 0.0)])
    faceup(g, 0, TF)
    to_maneuver(g)
    steer(g, (0, 0), "left")  # moves at a lower speed; the dial does not change
    assert ask(g, "activate_ship")


def test_thruster_fissure_once_for_navigate_dial_and_token():
    """Dial and token together are one resolution: changing speed by both halves is one change, one damage."""
    low = min(load_ship_card(CR90).speed_chart)
    g = navigate_game(low, "both")
    s = _find(g.state, 0)
    pick(g, low + 1)
    ask(g, "change_speed")  # no damage between the halves
    pick(g, low + 2)
    zone, before = suffer_on_shields(g, 0, TF)
    assert s.shields[zone] == before - amount(g, TF) and s.speed == low + 2
    ask(g, "add_yaw")  # only once


def test_thruster_fissure_not_when_navigate_halves_cancel_out():
    low = min(load_ship_card(CR90).speed_chart)
    g = navigate_game(low, "both")
    s = _find(g.state, 0)
    pick(g, low + 1)
    pick(g, low)
    ask(g, "add_yaw")
    assert s.speed == low


def test_thruster_fissure_on_comm_noise_speed():
    def prepare(ship):
        ship.speed = 2
        ship.faceup = [TF]
    g, ship = dealt("comm_noise", prepare=prepare)
    pick(g, "speed")
    p = card_question(g, "hull_zone")
    assert p.player == ship.owner
    zone = max(zones(g), key=lambda z: ship.shields[z])
    before = ship.shields[zone]
    pick(g, zone)
    assert ship.shields[zone] == before - amount(g, TF)
