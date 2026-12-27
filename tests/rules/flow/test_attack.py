"""Attack, defense tokens and damage (spec 8.3, 8.5, 12.4, 12.7; RRG Attack, Defense Tokens, Damage, Destroyed
Ships, Winning and Losing), driven through Game.

The real activation, attack and damage modules run; only the maneuver is a stub. Ships are placed with the core
ships' geometry so each test's targets, ranges and line of sight come from the geometry module, and expected numbers
come from the loaded ruleset and card data.
"""

import math
from dataclasses import dataclass, replace
from functools import lru_cache

import pytest

from armada.data.cards import BATTERY_COLORS, load_ship_card
from armada.data.config import PlayArea, load_measurements, load_ship_geometry
from armada.engine.setup import new_game
from armada.engine.steps import Chance, Decision, Step
from armada.geometry.primitives import Pose
from armada.geometry.ranges import attack_range
from armada.geometry.shapes import PlacedShip, ShipShape
from armada.geometry.sight import line_of_sight
from armada.rules import registry
from armada.rules.attack import ATTACK, attack_state
from armada.rules.blocks import CHOOSE_NONE
from armada.rules.compiler import load_ruleset
from armada.rules.conditions import RANGE_BANDS
from armada.rules.entries import entries_for
from armada.rules.flow.end import OVER, GameResult, result
from armada.rules.registry import FlowModule
from armada.rulesets.loader import load_raw_ruleset
from armada.scenarios import Scenario, ShipPlacement
from tests.rules.flow.test_phases import BASE, CR90, VICTORY, _find

UP, DOWN = math.pi / 2, -math.pi / 2  # headings: the front faces +y, or -y
X, Y = 400.0, 300.0  # the attacker's position
NONE, DONE = ("none",), ("done",)
ATTACK_MOMENTS = tuple(m for m in registry.MOMENTS if m.startswith("attack."))  # spec 12.7 order


@dataclass(frozen=True)
class StubManeuver(Step):
    ship: int

    def run(self, g, ctx):
        return None


@pytest.fixture
def flow(scratch_registry):
    """Force a stub in place of the maneuver module (restored afterwards)."""
    for name in load_raw_ruleset(BASE).flow:
        if name.startswith("maneuver."):
            scratch_registry.FLOW_MODULES.pop(name, None)
            scratch_registry.flow_module(name)(lambda ctx, name=name: FlowModule(name, begin=StubManeuver))
    return scratch_registry


# ---- geometry ----

@lru_cache(maxsize=None)
def _shape(card_id):
    return ShipShape.build(load_ship_geometry(card_id), load_measurements())


def _front_to_front(attacker, defender, gap):
    a = PlacedShip(_shape(attacker), Pose(X, Y, UP))
    d = PlacedShip(_shape(defender), Pose(X, Y + gap, DOWN))
    return a, d


@lru_cache(maxsize=None)
def gap(attacker, defender, band):
    """A distance between the two ships, facing each other, at which the attacker's front hull zone has the
    defender's front hull zone at ``band``: the middle of the gaps the geometry puts in that band."""
    m = load_measurements()

    def band_at(g):
        a, d = _front_to_front(attacker, defender, g)
        return attack_range(a, "front", (d, "front"), m)[0]
    found = [g for g in range(1, 1200) if band_at(g) == band]
    assert found, band
    return float(found[len(found) // 2])


def place(card_id, x, y, heading):
    return ShipPlacement(card_id, Pose(x, y, heading), min(load_ship_card(card_id).speed_chart))


def facing(attacker, defender, band, *, extra0=(), extra1=()):
    """Player 0's ``attacker`` (uid 0) and player 1's ``defender`` facing each other at ``band``."""
    return ((place(attacker, X, Y, UP), *extra0), (place(defender, X, Y + gap(attacker, defender, band), DOWN),
                                                   *extra1))


def start(fleets, first_player=0, seed=1, ruleset=BASE, squadrons=((), ())):
    """A game at the first activate_ship decision; every dial is set to navigate (it resolves at the stubbed
    maneuver, so it never asks during these tests)."""
    s = Scenario(BASE, PlayArea.from_preset(load_measurements(), "core"), fleets, (), first_player,
                 squadrons=squadrons)
    g = new_game(ruleset, s, seed, auto_single=False)
    assert "navigate" in g.ctx.ruleset.rules.commands
    while isinstance(p := g.current(), Decision) and p.kind == "set_dial":
        g.apply("navigate")
    return g


def activate(g, uid=0):
    answer(g, "activate_ship", ("ship", uid))
    answer(g, "dial_or_token", "dial")


# ---- answering ----

def ask(g, kind):
    p = g.current()
    assert isinstance(p, Decision) and p.kind == kind, p
    return p


def payloads(p):
    return tuple(o.payload for o in p.options)


def answer(g, kind, payload):
    ask(g, kind)
    g.apply(payload)


def declare(g, defender=1, zone="front", defending_zone="front"):
    answer(g, "attack_zone", ("zone", zone))
    answer(g, "attack_target", ("ship", defender))
    answer(g, "defending_zone", ("zone", defending_zone))


def icons(g, face):
    return g.ctx.ruleset.dice.icons[face]


def face(g, color, **wanted):
    """The face of ``color`` whose icons are exactly ``wanted`` (such as hit=1), from dice.toml."""
    for f in sorted(set(g.ctx.ruleset.dice.dice[color].faces)):
        if all(icons(g, f)[n] == wanted.get(n, 0) for n in icons(g, f)):
            return f
    raise AssertionError(f"dice.toml has no {color} face with exactly {wanted}")


def best_face(g, color):
    """The face of ``color`` with the most damage and no crit (so no critical_effect decision)."""
    return max((f for f in set(g.ctx.ruleset.dice.dice[color].faces) if not icons(g, f)["crit"]),
               key=lambda f: (icons(g, f)["hit"], f))


def damage_of(g, faces):
    return sum(icons(g, f)["hit"] + icons(g, f)["crit"] for f in faces)


def roll(g, pick):
    """Resolve the attack roll: ``pick(color)`` gives each die's face, in pool order. Returns the faces."""
    p = g.current()
    assert isinstance(p, Chance) and p.kind == "roll", p
    faces = tuple(pick(c) for c in g.state.stack[-1].colors)
    g.resolve_chance(faces)
    return faces


def to_tokens(g):
    """Past attack effects: answer spend_accuracy with done until the defender's token decision (or past it)."""
    while isinstance(p := g.current(), Decision) and p.kind == "spend_accuracy":
        g.apply(DONE)


def finish_attack(g):
    """Answer every decision of the current attack with done / none / its first option, and roll each die with the
    sampler, until the next attack_zone or activate_ship decision (or the end of the game)."""
    while (p := g.current()) is not None:
        if isinstance(p, Chance):
            g.resolve_chance()
        elif p.kind in ("attack_zone", "activate_ship"):
            return p
        elif any(o.payload == DONE for o in p.options):
            g.apply(DONE)
        elif any(o.payload == "none" for o in p.options):
            g.apply("none")
        else:
            g.apply(p.options[0].payload)
    return None


def dice_for(g, card_id, zone, band):
    """The battery dice of ``zone`` usable at ``band``, in battery order (RRG Attack step 2)."""
    rank = RANGE_BANDS.index
    dice = g.ctx.ruleset.dice.dice
    battery = dict(zip(BATTERY_COLORS, load_ship_card(card_id).battery[zone]))
    return tuple(c for c in BATTERY_COLORS for _ in range(battery[c]) if rank(dice[c].max_range) >= rank(band))


# ---- declare target ----

def test_no_legal_target_offers_only_none(flow):
    """Review Focus 2: a decision always has an option; with no target the only one is no more attacks."""
    far = gap(CR90, CR90, "long") * 3
    g = start(((place(CR90, X, Y, UP),), (place(CR90, X, Y + far, DOWN),)))
    activate(g)
    assert payloads(ask(g, "attack_zone")) == (NONE,)
    g.apply(NONE)
    assert ask(g, "activate_ship").player == 1
    assert _find(g.state, 0).activated and ATTACK not in g.state.bindings


def test_targets_in_arc_at_range_with_line_of_sight(flow):
    g = start(facing(CR90, CR90, "medium"))
    activate(g)
    assert payloads(ask(g, "attack_zone")) == (("zone", "front"), NONE)
    g.apply(("zone", "front"))
    assert payloads(ask(g, "attack_target")) == (("ship", 1),)
    g.apply(("ship", 1))
    p = ask(g, "defending_zone")
    a, d = (s.placed(g.ctx.shapes) for s in g.state.ships)
    m = g.ctx.measurements
    legal = tuple(z for z in g.ctx.ruleset.rules.hull_zones
                  if attack_range(a, "front", (d, z), m)[0] in RANGE_BANDS
                  and line_of_sight(a, "front", (d, z), [a, d], [], m.epsilon_mm).status != "blocked")
    assert "front" in legal and payloads(p) == tuple(("zone", z) for z in legal)


def test_two_attacks_different_zones(flow):
    """Up to attacks_per_activation attacks, each from a different hull zone."""
    beside = place(CR90, X + gap(CR90, CR90, "close"), Y, UP)  # in the attacker's right arc
    g = start(facing(CR90, CR90, "close", extra1=(beside,)))
    n = g.ctx.ruleset.rules.attacks_per_activation
    activate(g)
    zones = [p for p in payloads(ask(g, "attack_zone")) if p != NONE]
    assert len(zones) >= n
    used = []
    for _ in range(n):
        p = ask(g, "attack_zone")
        assert not set(used) & set(payloads(p))
        zone = p.options[0].payload
        used.append(zone)
        g.apply(zone)
        finish_attack(g)
    assert len(set(used)) == n
    assert ask(g, "activate_ship").player == 1


def test_obstructed_removes_one_die(flow):
    between = place(CR90, X, Y + gap(CR90, CR90, "medium") / 2, 0.0)  # a friendly ship across the line of sight
    g = start(facing(CR90, CR90, "medium", extra0=(between,)))
    activate(g)
    declare(g, defender=2)  # uid 1 is the ship in between
    assert attack_state(g.state).obstructed
    gathered = dice_for(g, CR90, "front", "medium")
    p = ask(g, "remove_obstructed_die")
    assert payloads(p) == tuple(("die", c) for c in BATTERY_COLORS if c in gathered)
    removed = p.options[-1].payload[1]
    g.apply(("die", removed))
    faces = roll(g, lambda c: g.ctx.ruleset.dice.dice[c].faces[0])
    pool = attack_state(g.state).pool
    expected = list(gathered)
    expected.remove(removed)
    assert [c for c, _ in pool] == expected and tuple(f for _, f in pool) == faces


@pytest.mark.parametrize("band", ["close", "medium", "long"])
def test_dice_limited_by_range(flow, band):
    g = start(facing(VICTORY, CR90, band))
    activate(g)
    declare(g)
    assert attack_state(g.state).range == band
    roll(g, lambda c: g.ctx.ruleset.dice.dice[c].faces[0])
    assert tuple(c for c, _ in attack_state(g.state).pool) == dice_for(g, VICTORY, "front", band)


# ---- attack effects and defense tokens ----

def _accuracy_pool(g):
    """Roll: the first die shows an accuracy face, the rest a blank (or their first face)."""
    first = []

    def pick(c):
        if not first:
            first.append(c)
            return face(g, c, accuracy=1)
        return face(g, c, hit=1)
    return roll(g, pick)


def test_accuracy_locks_token(flow):
    g = start(facing(CR90, VICTORY, "medium"))
    activate(g)
    declare(g)
    _accuracy_pool(g)
    defender = _find(g.state, 1)
    tokens = list(defender.tokens)
    p = ask(g, "spend_accuracy")
    assert (p.player, payloads(p)) == (0, tuple(("token", i) for i in range(len(tokens))) + (DONE,))
    g.apply(("token", 0))
    p = ask(g, "spend_defense_token")  # one accuracy icon: one lock
    assert p.player == 1 and ("token", 0) not in payloads(p)
    assert defender.tokens == tokens  # locked, not spent or discarded
    assert attack_state(g.state).locked_tokens == (0,)


def test_speed_zero_cannot_spend_tokens(flow):
    g = start(facing(CR90, VICTORY, "close"))
    _find(g.state, 1).speed = 0
    activate(g)
    declare(g)
    roll(g, lambda c: best_face(g, c))
    to_tokens(g)
    assert g.current().kind != "spend_defense_token"


def test_one_of_each_type(flow):
    g = start(facing(CR90, VICTORY, "close"))
    activate(g)
    declare(g)
    roll(g, lambda c: best_face(g, c))
    to_tokens(g)
    tokens = _find(g.state, 1).tokens
    redirects = [i for i, (t, _) in enumerate(tokens) if t == "redirect"]
    assert len(redirects) > 1
    p = ask(g, "spend_defense_token")
    assert payloads(p) == tuple(("token", i) for i in range(len(tokens))) + (DONE,)
    g.apply(("token", redirects[0]))
    answer(g, "block_choice", "right")  # redirect's adjacent hull zone
    p = ask(g, "spend_defense_token")
    assert payloads(p) == tuple(("token", i) for i, (t, _) in enumerate(tokens) if t != "redirect") + (DONE,)


def test_ready_exhausts_exhausted_discards(flow):
    g = start(facing(CR90, VICTORY, "close"))
    defender = _find(g.state, 1)
    brace = next(i for i, (t, _) in enumerate(defender.tokens) if t == "brace")
    redirect = next(i for i, (t, _) in enumerate(defender.tokens) if t == "redirect")
    defender.tokens[redirect] = ("redirect", "exhausted")
    activate(g)
    declare(g)
    roll(g, lambda c: best_face(g, c))
    to_tokens(g)
    answer(g, "spend_defense_token", ("token", brace))
    assert defender.tokens[brace] == ("brace", "exhausted")
    answer(g, "spend_defense_token", ("token", redirect))
    assert defender.tokens[redirect] == ("redirect", "discarded")
    assert attack_state(g.state).spent_types == ("brace", "redirect")


def _spend(g, kind_type):
    tokens = _find(g.state, 1).tokens
    i = next(i for i, (t, s) in enumerate(tokens) if t == kind_type and s != "discarded")
    answer(g, "spend_defense_token", ("token", i))
    return i


def test_brace_halves_round_up(flow):
    g = start(facing(CR90, VICTORY, "close"))
    defender = _find(g.state, 1)
    activate(g)
    declare(g)
    faces = roll(g, lambda c: face(g, c, hit=1))
    total = damage_of(g, faces)
    assert total % 2 == 1  # so rounding shows
    to_tokens(g)
    _spend(g, "brace")
    answer(g, "spend_defense_token", DONE)
    finish_attack(g)
    halved = (total + 1) // 2
    shields = load_ship_card(VICTORY).shields["front"]
    assert defender.shields["front"] == max(0, shields - halved)
    assert len(defender.facedown) == max(0, halved - shields)


def test_redirect_capped_by_shields(flow):
    g = start(facing(CR90, VICTORY, "medium"))
    defender = _find(g.state, 1)
    defender.shields["right"] = 1
    activate(g)
    declare(g)
    faces = roll(g, lambda c: best_face(g, c))
    total = damage_of(g, faces)
    assert total > defender.shields["right"]
    to_tokens(g)
    _spend(g, "redirect")
    answer(g, "block_choice", "right")
    answer(g, "spend_defense_token", DONE)
    p = ask(g, "redirect_amount")
    assert payloads(p) == (0, 1)
    g.apply(1)
    finish_attack(g)
    front = load_ship_card(VICTORY).shields["front"]
    assert defender.shields["right"] == 0
    assert defender.shields["front"] == max(0, front - (total - 1))
    assert len(defender.facedown) == max(0, total - 1 - front)


def test_brace_then_redirect_deferred_in_moment_order(flow):
    """Brace halves at damage_totaled, before redirect asks at apply_damage."""
    g = start(facing(CR90, VICTORY, "close"))
    defender = _find(g.state, 1)
    activate(g)
    declare(g)
    total = damage_of(g, roll(g, lambda c: face(g, c, hit=1)))
    halved = (total + 1) // 2
    assert halved < defender.shields["right"] < total + 1
    to_tokens(g)
    _spend(g, "redirect")
    answer(g, "block_choice", "right")
    _spend(g, "brace")  # the last type the defender has: no more token decisions
    assert attack_state(g.state).damage is None
    assert payloads(ask(g, "redirect_amount")) == tuple(range(halved + 1))
    assert attack_state(g.state).damage == halved


# ---- evade ----

def _evade_attack(g):
    activate(g)
    declare(g)
    faces = roll(g, lambda c: face(g, c, hit=1))
    to_tokens(g)
    evade = _spend(g, "evade")
    return faces, evade


def test_evade_long_cancels(flow):
    g = start(facing(CR90, CR90, "long"))
    faces, evade = _evade_attack(g)
    p = ask(g, "block_choice")
    assert (p.player, payloads(p)) == (1, tuple(range(len(faces))))
    g.apply(0)
    g.current()
    assert len(attack_state(g.state).pool) == len(faces) - 1
    assert _find(g.state, 1).tokens[evade] == ("evade", "exhausted")


def test_evade_medium_rerolls(flow):
    g = start(facing(CR90, CR90, "medium"))
    faces, _ = _evade_attack(g)
    answer(g, "block_choice", 0)
    p = g.current()
    assert isinstance(p, Chance) and p.kind == "roll_die"
    color = attack_state(g.state).pool[0][0]
    blank = face(g, color)
    g.resolve_chance(blank)
    pool = attack_state(g.state).pool
    assert len(pool) == len(faces) and pool[0] == (color, blank)


def test_evade_larger_attacker_one_more_die_and_discarded(flow):
    """Against a larger size class attacker, the defender may affect one additional die; if it does, the evade
    token is discarded."""
    g = start(facing(VICTORY, CR90, "long"))
    sizes = g.ctx.ruleset.rules.size_classes
    assert sizes.index(load_ship_card(VICTORY).size) > sizes.index(load_ship_card(CR90).size)
    faces, evade = _evade_attack(g)
    assert len(faces) > 2
    answer(g, "block_choice", 0)
    p = ask(g, "block_choice")
    assert payloads(p) == tuple(range(len(faces) - 1)) + (CHOOSE_NONE,)  # the extra die is optional
    g.apply(0)
    g.current()
    assert len(attack_state(g.state).pool) == len(faces) - 2
    assert _find(g.state, 1).tokens[evade] == ("evade", "discarded")


def test_evade_larger_attacker_extra_die_declined_keeps_token(flow):
    """Declining the additional die affects only the first one, and the token is only exhausted."""
    g = start(facing(VICTORY, CR90, "long"))
    faces, evade = _evade_attack(g)
    answer(g, "block_choice", 0)
    answer(g, "block_choice", CHOOSE_NONE)
    g.current()
    assert len(attack_state(g.state).pool) == len(faces) - 1
    assert _find(g.state, 1).tokens[evade] == ("evade", "exhausted")


def test_evade_larger_attacker_medium_rerolls_a_different_die(flow):
    """The additional die is another die: the one just rerolled is not offered again."""
    g = start(facing(VICTORY, CR90, "medium"))
    faces, evade = _evade_attack(g)
    p = ask(g, "block_choice")
    assert payloads(p) == tuple(range(len(faces)))
    g.apply(0)
    color = attack_state(g.state).pool[0][0]
    g.resolve_chance(face(g, color))
    p = ask(g, "block_choice")
    assert payloads(p) == tuple(range(1, len(faces))) + (CHOOSE_NONE,)
    g.apply(1)
    assert isinstance(g.current(), Chance)
    g.resolve_chance(face(g, attack_state(g.state).pool[1][0]))
    g.current()
    assert _find(g.state, 1).tokens[evade] == ("evade", "discarded")


def test_evade_larger_attacker_medium_declined_keeps_token(flow):
    g = start(facing(VICTORY, CR90, "medium"))
    faces, evade = _evade_attack(g)
    answer(g, "block_choice", 0)
    g.resolve_chance(face(g, attack_state(g.state).pool[0][0]))
    answer(g, "block_choice", CHOOSE_NONE)
    assert not isinstance(g.current(), Chance)
    assert _find(g.state, 1).tokens[evade] == ("evade", "exhausted")


def test_evade_with_no_die_to_choose_skips(flow):
    """Review Focus 2: every die is a spent accuracy, so evade has nothing to choose and does nothing."""
    g = start(facing(CR90, CR90, "long"))
    activate(g)
    declare(g)
    faces = roll(g, lambda c: face(g, c, accuracy=1))
    tokens = _find(g.state, 1).tokens
    evade = next(i for i, (t, _) in enumerate(tokens) if t == "evade")
    others = [i for i in range(len(tokens)) if i != evade][:len(faces)]
    for i in others:
        answer(g, "spend_accuracy", ("token", i))
    answer(g, "spend_defense_token", ("token", evade))
    assert len(attack_state(g.state).pool) == len(faces) and tokens[evade] == ("evade", "exhausted")
    assert ask(g, "attack_zone")  # no die to choose, no other token to spend, no damage: the attack ended


# ---- scatter and contain ----

def _attacked(tokens, pick=lambda g, c: face(g, c, crit=1), *, band="close", ruleset=BASE):
    """A CR90 attacks a CR90 holding ``tokens`` (ready) at ``band``, with no front shields; the dice are rolled."""
    g = start(facing(CR90, CR90, band), ruleset=ruleset)
    defender = _find(g.state, 1)
    defender.tokens = [(t, "ready") for t in tokens]
    defender.shields["front"] = 0
    activate(g)
    declare(g)
    faces = roll(g, lambda c: pick(g, c))
    return g, defender, faces


def _watch(g):
    """Finish the attack as ``finish_attack`` does, returning the decision kinds asked on the way."""
    kinds = []
    while (p := g.current()) is not None and not (isinstance(p, Decision) and p.kind == "attack_zone"):
        if isinstance(p, Chance):
            g.resolve_chance()
            continue
        kinds.append(p.kind)
        g.apply(DONE if DONE in payloads(p) else p.options[0].payload)
    return kinds


def _undamaged(defender):
    return (defender.faceup, defender.facedown) == ([], [])


def test_scatter_cancels_every_die(flow):
    g, defender, faces = _attacked(("scatter", "brace"))
    assert damage_of(g, faces) > 0
    to_tokens(g)
    scatter = _spend(g, "scatter")
    ask(g, "spend_defense_token")
    a = attack_state(g.state)
    assert (a.pool, a.locked, a.spent_dice) == ((), (), ())
    assert defender.tokens[scatter] == ("scatter", "exhausted")
    answer(g, "spend_defense_token", DONE)
    assert "critical_effect" not in _watch(g)
    assert _undamaged(defender)


def test_scatter_after_an_accuracy_was_spent(flow):
    first = []

    def pick(g, c):
        first.append(c)
        return face(g, c, accuracy=1) if len(first) == 1 else face(g, c, crit=1)
    g, defender, _ = _attacked(("brace", "scatter", "redirect"), pick, band="medium")
    answer(g, "spend_accuracy", ("token", 0))
    assert attack_state(g.state).spent_dice == (0,)
    _spend(g, "scatter")
    assert payloads(ask(g, "spend_defense_token")) == (("token", 2), DONE)  # brace is locked
    a = attack_state(g.state)
    assert (a.pool, a.spent_dice) == ((), ())
    answer(g, "spend_defense_token", DONE)
    assert "critical_effect" not in _watch(g)
    assert _undamaged(defender)


@pytest.mark.parametrize("band", ["medium", "long"])
def test_scatter_then_evade_skips_the_evade(flow, band):
    g, defender, _ = _attacked(("scatter", "evade"), band=band)
    to_tokens(g)
    _spend(g, "scatter")
    _spend(g, "evade")
    assert "block_choice" not in _watch(g)  # no die left to choose
    assert [s for _, s in defender.tokens] == ["exhausted", "exhausted"]
    assert _undamaged(defender)


@pytest.mark.parametrize("band", ["medium", "long"])
def test_evade_then_scatter(flow, band):
    g, defender, _ = _attacked(("scatter", "evade", "brace"), band=band)
    to_tokens(g)
    _spend(g, "evade")
    answer(g, "block_choice", 0)
    if band == "medium":
        g.resolve_chance()  # the reroll
    _spend(g, "scatter")
    ask(g, "spend_defense_token")
    assert attack_state(g.state).pool == ()
    answer(g, "spend_defense_token", DONE)
    assert "critical_effect" not in _watch(g)
    assert _undamaged(defender)


@pytest.mark.parametrize("spend", [True, False])
def test_contain_prevents_the_standard_critical(flow, spend):
    g, defender, faces = _attacked(("contain", "brace"))
    total = damage_of(g, faces)
    assert 0 < total < load_ship_card(CR90).hull
    to_tokens(g)
    if spend:
        contain = _spend(g, "contain")
        assert defender.tokens[contain] == ("contain", "exhausted")
        ask(g, "spend_defense_token")  # runs contain's blocks
        assert attack_state(g.state).prevented_criticals == ("standard",)
        answer(g, "spend_defense_token", DONE)
    else:
        answer(g, "spend_defense_token", DONE)
    assert ("critical_effect" in _watch(g)) is not spend  # _watch takes the first option: standard
    assert len(defender.faceup) == (0 if spend else 1)
    assert len(defender.faceup) + len(defender.facedown) == total


@pytest.mark.parametrize("token", ["scatter", "contain"])
def test_token_with_its_feature_off_is_never_offered(flow, token):
    rs = load_ruleset(BASE, features={f"{token}_token": False})
    assert f"defense_token.{token}" not in rs.entries
    g, _, _ = _attacked((token, "brace"), ruleset=rs)
    to_tokens(g)
    assert payloads(ask(g, "spend_defense_token")) == (("token", 1), DONE)


# ---- damage ----

@pytest.mark.parametrize("effect", ["standard", "none"])
def test_standard_crit_first_card_faceup(flow, effect):
    g = start(facing(CR90, CR90, "close"))
    defender = _find(g.state, 1)
    defender.shields["front"] = 0
    activate(g)
    declare(g)
    faces = roll(g, lambda c: face(g, c, crit=1))
    to_tokens(g)
    answer(g, "spend_defense_token", DONE)
    p = ask(g, "critical_effect")
    assert (p.player, payloads(p)) == (0, ("standard", "none"))
    g.apply(effect)
    finish_attack(g)
    total = damage_of(g, faces)
    assert total < load_ship_card(CR90).hull and not defender.destroyed
    up = 1 if effect == "standard" else 0
    assert (len(defender.faceup), len(defender.facedown)) == (up, total - up)


def test_no_crit_icon_no_critical_effect(flow):
    g = start(facing(CR90, CR90, "close"))
    activate(g)
    declare(g)
    roll(g, lambda c: face(g, c, hit=1))
    to_tokens(g)
    answer(g, "spend_defense_token", DONE)
    assert g.current().kind != "critical_effect"


def _doomed(g, uid=1):
    """Leave the ship one damage card short of destruction, with no front shields."""
    s = _find(g.state, uid)
    hull = load_ship_card(s.card_id).hull
    s.facedown = list(g.state.decks[g.state.deck_of_player[s.owner]].draw[:hull - 1])
    del g.state.decks[g.state.deck_of_player[s.owner]].draw[:hull - 1]
    s.shields["front"] = 0
    return s


def test_destroyed_scores_points(flow):
    other = place(CR90, X + 3 * gap(CR90, CR90, "long"), Y + 3 * gap(CR90, CR90, "long"), DOWN)  # out of reach
    g = start(facing(CR90, CR90, "close", extra1=(other,)))
    defender = _doomed(g)
    defender.faceup = ["x"]
    defender.facedown.pop()
    opened = []

    def record(state, ctx, moment, bindings):
        opened.append(moment)
        return entries_for(state, ctx, moment, bindings)

    g.ctx = replace(g.ctx, entries_for=record)
    cards = (list(defender.faceup), list(defender.facedown))
    deck = g.state.decks[g.state.deck_of_player[1]]
    activate(g)
    declare(g)
    roll(g, lambda c: face(g, c, hit=1))
    to_tokens(g)
    answer(g, "spend_defense_token", DONE)
    p = g.current()
    assert defender.destroyed
    assert g.state.players[0].score == load_ship_card(CR90).points and g.state.players[1].score == 0
    assert deck.discard_faceup == cards[0] and deck.discard_facedown[:len(cards[1])] == cards[1]
    assert (defender.faceup, defender.facedown, defender.tokens, defender.dials) == ([], [], [], [])
    # The rest of the attack is dropped: attack.end never opens, and the attack state is gone.
    assert "attack.end" not in opened and ATTACK not in g.state.bindings
    assert isinstance(p, Decision) and p.kind in ("attack_zone", "activate_ship")
    assert g.state.phase != OVER


def test_destroying_the_last_ship_ends_the_game(flow):
    g = start(facing(CR90, CR90, "close"))
    _doomed(g)
    activate(g)
    declare(g)
    roll(g, lambda c: face(g, c, hit=1))
    to_tokens(g)
    answer(g, "spend_defense_token", DONE)
    assert g.current() is None and g.state.phase == OVER and g.state.stack == []
    points = load_ship_card(CR90).points
    assert result(g.state, g.ctx) == GameResult(scores=(points, 0), winner=0, margin=points)


# ---- the attack's moments and its end ----

def test_attack_moments_in_order(flow):
    g = start(facing(CR90, CR90, "close"))
    opened = []

    def record(state, ctx, moment, bindings):
        if moment.startswith("attack.") and (not opened or opened[-1][0] != moment):
            opened.append((moment, dict(bindings)))
        return entries_for(state, ctx, moment, bindings)

    g.ctx = replace(g.ctx, entries_for=record)
    activate(g)
    declare(g)
    roll(g, lambda c: face(g, c, hit=1))
    finish_attack(g)
    assert tuple(m for m, _ in opened) == ATTACK_MOMENTS
    for _, b in opened:
        assert (b["attacker"], b["defender"], b["attacking_zone"], b["defending_zone"], b["range"]) == (
            0, 1, "front", "front", "close")


def test_attack_end_clears_state_and_once_per_attack_limits(flow):
    g = start(facing(CR90, CR90, "close"))
    activate(g)
    declare(g)
    assert ATTACK in g.state.bindings
    used = ("used", "once_per_attack", "toy")
    g.state.bindings[used] = True
    finish_attack(g)
    assert ATTACK not in g.state.bindings and used not in g.state.bindings


# ---- winning and losing (RRG p.23) ----

def test_fleet_wiped_out_player_with_ships_wins(flow):
    g = start(((place(VICTORY, X, Y, UP), place(CR90, X + 200, Y, UP)), (place(CR90, X, Y + 500, DOWN),)))
    _find(g.state, 0).destroyed = True  # player 0 lost the Victory: player 1 scores more
    _find(g.state, 2).destroyed = True  # player 1 has no ships left
    victory, cr90 = load_ship_card(VICTORY).points, load_ship_card(CR90).points
    assert victory > cr90
    assert result(g.state, g.ctx) == GameResult(scores=(cr90, victory), winner=0, margin=victory - cr90)


@pytest.mark.parametrize("first_player", [0, 1])
def test_both_fleets_destroyed_higher_score_then_tie_winner(flow, first_player):
    g = start(((place(VICTORY, X, Y, UP),), (place(CR90, X, Y + 500, DOWN),)), first_player=first_player)
    for s in g.state.ships:
        s.destroyed = True
    victory, cr90 = load_ship_card(VICTORY).points, load_ship_card(CR90).points
    assert result(g.state, g.ctx) == GameResult(scores=(cr90, victory), winner=1, margin=victory - cr90)
    g = start(((place(CR90, X, Y, UP),), (place(CR90, X, Y + 500, DOWN),)), first_player=first_player)
    for s in g.state.ships:
        s.destroyed = True
    assert g.ctx.ruleset.scoring.tie_winner == "second_player"
    assert result(g.state, g.ctx) == GameResult(scores=(cr90, cr90), winner=1 - first_player, margin=0)


# ---- data ----

def test_defense_token_entries(flow):
    g = start(facing(CR90, CR90, "close"))
    entries = g.ctx.ruleset.entries
    for t in ("brace", "redirect", "evade", "scatter", "contain", "salvo"):
        assert entries[f"defense_token.{t}"].when == "attack.spend_defense_tokens"
