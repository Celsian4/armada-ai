from dataclasses import replace

import pytest

from armada.data.cards import BATTERY_COLORS, load_ship_card
from armada.engine.game import EngineContext
from armada.engine.state import ShipState, SquadronState
from armada.geometry.primitives import Pose
from armada.rules import conditions, registry
from armada.rules.conditions import eval_condition, eval_value
from armada.rulesets.data import game_rules
from armada.rulesets.loader import RulesetError, load_raw_ruleset
from tests.rules.helpers import bare_state, compile_with_stub_flow

RAW = load_raw_ruleset("amg-1.6.0")
COMPILED = compile_with_stub_flow(RAW)
SMALL = load_ship_card("cr90-corvette-a")


def _ship(uid, card, speed=0, tokens=()):
    return ShipState(uid=uid, owner=0, card_id=card.ship_id, pose=Pose(0.0, 0.0, 0.0), speed=speed,
                     shields=dict(card.shields), tokens=list(tokens), dials=[], revealed_dial=None,
                     command_tokens=[], faceup=[], facedown=[], resolved_commands=[],
                     activated=False, destroyed=False)


def _other_size_card(size):
    from armada.data.cards import ship_ids
    for sid in ship_ids():
        c = load_ship_card(sid)
        if c.size == size:
            return c
    raise AssertionError(size)


def _world(cards_and_ships):
    cards = {c.ship_id: c for c, _ in cards_and_ships}
    state = bare_state(ships=[s for _, s in cards_and_ships])
    return state, EngineContext(ruleset=COMPILED, cards=cards)


def test_size_classes_are_data():
    assert game_rules(RAW).size_classes == ("small", "medium", "large")


def test_range_single_and_list():
    g, ctx = _world([(SMALL, _ship(1, SMALL))])
    b = {"range": "long"}
    assert eval_condition({"range": "long"}, g, ctx, b) is True
    assert eval_condition({"range": "close"}, g, ctx, b) is False
    assert eval_condition({"range": ["close", "long"]}, g, ctx, b) is True
    assert eval_condition({"range": ["close", "medium"]}, g, ctx, b) is False


def test_range_rejects_unknown_band():
    g, ctx = _world([(SMALL, _ship(1, SMALL))])
    with pytest.raises(RulesetError) as e:
        eval_condition({"range": "far"}, g, ctx, {"range": "long"})
    assert e.value.field == "if"


def test_speed_uses_ship_binding_else_defender():
    a, d = _ship(1, SMALL, speed=1), _ship(2, SMALL, speed=3)
    g, ctx = _world([(SMALL, a), (SMALL, d)])
    assert eval_condition({"speed": 3}, g, ctx, {"defender": 2}) is True
    assert eval_condition({"speed": 1}, g, ctx, {"defender": 2}) is False
    assert eval_condition({"speed": 1}, g, ctx, {"ship": 1, "defender": 2}) is True


def test_has_token_ignores_discarded():
    s = _ship(1, SMALL, tokens=[("brace", "ready"), ("evade", "discarded"), ("redirect", "exhausted")])
    g, ctx = _world([(SMALL, s)])
    b = {"ship": 1}
    assert eval_condition({"has_token": "brace"}, g, ctx, b) is True
    assert eval_condition({"has_token": "redirect"}, g, ctx, b) is True
    assert eval_condition({"has_token": "evade"}, g, ctx, b) is False
    assert eval_condition({"has_token": "scatter"}, g, ctx, b) is False


def test_attacker_size():
    big = _other_size_card("large")
    g, ctx = _world([(SMALL, _ship(1, SMALL)), (big, _ship(2, big)), (SMALL, _ship(3, SMALL))])
    b = {"attacker": 2, "defender": 1}
    assert eval_condition({"attacker_size": "larger"}, g, ctx, b) is True
    assert eval_condition({"attacker_size": "smaller"}, g, ctx, b) is False
    assert eval_condition({"attacker_size": "same"}, g, ctx, b) is False
    b = {"attacker": 1, "defender": 2}
    assert eval_condition({"attacker_size": "smaller"}, g, ctx, b) is True
    b = {"attacker": 1, "defender": 3}
    assert eval_condition({"attacker_size": "same"}, g, ctx, b) is True
    with pytest.raises(RulesetError):
        eval_condition({"attacker_size": "huge"}, g, ctx, b)


def test_attack_kind_and_can_salvo():
    from tests.rules.test_blocks import attack

    g, ctx = _world([(SMALL, _ship(1, SMALL)), (SMALL, _ship(2, SMALL))])
    spec = COMPILED.dice.dice
    counts = dict(zip(BATTERY_COLORS, SMALL.battery["rear"]))
    for kind in COMPILED.rules.attack_kinds:
        g.bindings["attack"] = replace(attack(), attacker=1, defender=2, kind=kind)
        assert [k for k in COMPILED.rules.attack_kinds if eval_condition({"attack_kind": k}, g, ctx, {})] == [kind]
    for band in conditions.RANGE_BANDS:
        reaching = sum(n for c, n in counts.items() if conditions.RANGE_BANDS.index(spec[c].max_range)
                       >= conditions.RANGE_BANDS.index(band))
        for obstructed in (False, True):
            g.bindings["attack"] = replace(attack(), attacker=1, defender=2, range=band, obstructed=obstructed)
            assert eval_condition({"can_salvo": "rear"}, g, ctx, {}) is (reaching > obstructed), (band, obstructed)
    with pytest.raises(RulesetError):
        conditions.check_condition({"can_salvo": 1})


def test_attacker_is_and_defender_is():
    g, ctx = _world([(SMALL, _ship(0, SMALL)), (SMALL, _ship(1, SMALL))])
    g.squadrons = [SquadronState(uid=2, owner=1, card_id="x-wing-squadron", centre=(0.0, 0.0), hull=5, tokens=[])]
    for role, other in (("attacker", "defender"), ("defender", "attacker")):
        for uid, kind in ((0, "ship"), (2, "squadron")):
            bound = {role: uid, other: 1}
            assert [k for k in ("ship", "squadron") if eval_condition({f"{role}_is": k}, g, ctx, bound)] == [kind]
        assert conditions.check_condition({f"{role}_is": "ship"}) == {role}
        for wrong in (lambda: conditions.check_condition({f"{role}_is": "station"}),
                      lambda: eval_condition({f"{role}_is": 1}, g, ctx, {role: 0})):
            with pytest.raises(RulesetError, match=f"{role}_is") as e:
                wrong()
            assert f"{other}_is" not in str(e.value)  # it names the one that is wrong


def test_own_is_the_attacker_or_the_defender():
    bound = {"own": 2, "attacker": 2, "defender": 1}
    assert [r for r in ("attacker", "defender") if eval_condition({"own_is": r}, None, None, bound)] == ["attacker"]
    assert conditions.check_condition({"own_is": "defender"}) == {"own", "attacker", "defender"}
    with pytest.raises(RulesetError, match="own_is"):
        conditions.check_condition({"own_is": "ship"})


def test_combinators_nested():
    s = _ship(1, SMALL, speed=2, tokens=[("brace", "ready")])
    g, ctx = _world([(SMALL, s)])
    b = {"ship": 1, "range": "long"}
    t = {"range": "long"}
    f = {"range": "close"}
    assert eval_condition({"all": [t, {"speed": 2}]}, g, ctx, b) is True
    assert eval_condition({"all": [t, f]}, g, ctx, b) is False
    assert eval_condition({"any": [f, {"has_token": "brace"}]}, g, ctx, b) is True
    assert eval_condition({"any": [f, {"speed": 9}]}, g, ctx, b) is False
    assert eval_condition({"not": f}, g, ctx, b) is True
    assert eval_condition({"not": t}, g, ctx, b) is False
    nested = {"all": [{"not": f}, {"any": [{"speed": 9}, {"all": [t, {"not": {"has_token": "evade"}}]}]}]}
    assert eval_condition(nested, g, ctx, b) is True


def test_unknown_condition_and_malformed_shapes():
    g, ctx = _world([(SMALL, _ship(1, SMALL))])
    for bad in ({"nope": 1}, {}, {"range": "long", "speed": 1}, {"all": "x"}, {"any": 3}, "range"):
        with pytest.raises(RulesetError) as e:
            eval_condition(bad, g, ctx, {"range": "long", "ship": 1})
        assert e.value.field == "if"


def test_values_numbers_and_quantities():
    s = _ship(1, SMALL, speed=2)
    g, ctx = _world([(SMALL, s)])
    b = {"ship": 1}
    assert eval_value(4, g, ctx, b) == 4
    assert eval_value("engineering", g, ctx, b) == SMALL.engineering
    assert eval_value("command", g, ctx, b) == SMALL.command
    assert eval_value("squadron", g, ctx, b) == SMALL.squadron
    assert eval_value("speed", g, ctx, b) == 2
    assert eval_value("engineering", g, ctx, {"defender": 1}) == SMALL.engineering


def test_half_rounding():
    g, ctx = _world([(SMALL, _ship(1, SMALL))])
    assert eval_value({"half": 5, "round": "up"}, g, ctx, {}) == 3
    assert eval_value({"half": 5, "round": "down"}, g, ctx, {}) == 2
    assert eval_value({"half": 4, "round": "up"}, g, ctx, {}) == 2
    assert eval_value({"half": 4, "round": "down"}, g, ctx, {}) == 2
    assert eval_value({"half": "speed", "round": "up"}, g, ctx, {"ship": 1}) == 0
    assert eval_value({"half": {"half": 9, "round": "down"}, "round": "up"}, g, ctx, {}) == 2


def test_value_errors():
    g, ctx = _world([(SMALL, _ship(1, SMALL))])
    for bad in ("bogus", {"half": 5}, {"round": "up"}, {"half": 5, "round": "sideways"}, 2.5, True, [1]):
        with pytest.raises(RulesetError) as e:
            eval_value(bad, g, ctx, {"ship": 1})
        assert e.value.field == "value"


def test_registered_at_import_and_isolated_safe():
    assert {"range", "speed", "attacker_size", "has_token", "all", "any", "not"} <= set(registry.CONDITIONS)
    assert {"engineering", "command", "squadron", "speed"} <= set(registry.QUANTITIES)
    with registry.isolated():
        registry.condition("toy")(lambda g, ctx, b, arg: True)
    assert "toy" not in registry.CONDITIONS
    assert conditions.eval_condition is eval_condition


def test_unbound_range_and_unknown_size_raise_ruleset_error():
    g, ctx = _world([(SMALL, _ship(1, SMALL)), (SMALL, _ship(2, SMALL))])
    with pytest.raises(RulesetError) as e:
        eval_condition({"range": "long"}, g, ctx, {})
    assert e.value.field == "if"
    odd = replace(SMALL, ship_id="odd-size", size="huge")
    g, ctx = _world([(SMALL, _ship(1, SMALL)), (odd, _ship(2, odd))])
    with pytest.raises(RulesetError) as e:
        eval_condition({"attacker_size": "larger"}, g, ctx, {"attacker": 2, "defender": 1})
    assert (e.value.file, e.value.field) == ("game.toml", "size_classes")


def test_units_are_ships_and_squadrons():
    g, _ = _world([(SMALL, _ship(0, SMALL)), (SMALL, _ship(1, SMALL))])
    g.squadrons = [SquadronState(uid=2, owner=1, card_id="x-wing-squadron", centre=(0.0, 0.0), hull=5, tokens=[])]
    ship, squadron = g.ships[1], g.squadrons[0]
    assert conditions._unit(g, 1) is ship is conditions._ship(g, 1)
    assert conditions._unit(g, 2) is squadron is conditions._squadron(g, 2)
    assert [conditions.is_squadron(g, uid) for uid in (0, 1, 2, 3)] == [False, False, True, False]
    for lookup, uid in ((conditions._ship, 2), (conditions._squadron, 1), (conditions._unit, 3)):
        with pytest.raises(ValueError, match=f"uid {uid}"):
            lookup(g, uid)
