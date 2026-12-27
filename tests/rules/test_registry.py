from types import SimpleNamespace

import pytest

from armada.rules import registry
from armada.rules.compiler import EntryTemplate, Table
from armada.rules.entries import entries_for
from armada.rules.registry import MOMENTS, MomentSpec, ParamType

BUILT_IN_MOMENTS = (
    "command_phase.start", "ship_phase.start", "activation.start", "activation.before_reveal", "activation.after_reveal",
    "attack.declared", "attack.before_roll", "attack.dice_rolled", "attack.resolve_attack_effects",
    "attack.spend_defense_tokens", "attack.resolve_damage", "attack.damage_totaled",
    "attack.apply_damage", "attack.end", "maneuver.determine_course", "maneuver.executed",
    "ship.overlaps_obstacle", "ship.overlaps_ship", "ship.speed_changed", "damage_card.dealt_faceup",
    "squadron.overlaps_obstacle", "squadron_phase.end", "status_phase.start", "round.end",
)
ATTACK = frozenset({"attacker", "defender", "attacking_zone", "defending_zone", "pool", "range"})


def test_duplicate_registration_rejected(scratch_registry):
    @registry.block("toy_block", {"amount": ParamType.VALUE}, frozenset({"ship"}))
    class ToyBlock:
        pass

    with pytest.raises(ValueError, match="block 'toy_block'"):
        registry.block("toy_block", {}, frozenset())(ToyBlock)

    registry.moment("toy.moment", "ship")
    with pytest.raises(ValueError, match="moment 'toy.moment'"):
        registry.moment("toy.moment")

    @registry.flow_module("toy.flow")
    def toy_flow(ctx):
        return registry.FlowModule("toy.flow")

    with pytest.raises(ValueError, match="flow module 'toy.flow'"):
        registry.flow_module("toy.flow")(toy_flow)

    @registry.condition("toy_cond", {"value": ParamType.INT})
    def toy_cond(g, bindings, value):
        return True

    with pytest.raises(ValueError, match="condition 'toy_cond'"):
        registry.condition("toy_cond")(toy_cond)

    registry.quantity("toy_qty", lambda g, bindings: 0)
    with pytest.raises(ValueError, match="quantity 'toy_qty'"):
        registry.quantity("toy_qty", lambda g, bindings: 0)

    registry.decision_kind("toy_kind")
    with pytest.raises(ValueError, match="decision kind 'toy_kind'"):
        registry.decision_kind("toy_kind")


def test_registrations_recorded(scratch_registry):
    @registry.block("toy_block", {"amount": ParamType.VALUE}, frozenset({"ship"}))
    class ToyBlock:
        pass

    spec = registry.BLOCKS["toy_block"]
    assert spec.cls is ToyBlock
    assert dict(spec.params) == {"amount": ParamType.VALUE}
    assert spec.needs == frozenset({"ship"})
    assert registry.MOMENTS["attack.end"] == MomentSpec("attack.end", ATTACK)


def test_isolated_restores_registries():
    before = {name: dict(reg) for name, reg in registry.ALL.items()}
    with registry.isolated():
        registry.moment("toy.scoped")
        registry.decision_kind("toy_scoped")
    assert {name: dict(reg) for name, reg in registry.ALL.items()} == before


def test_moment_context_declared():
    assert tuple(MOMENTS) == BUILT_IN_MOMENTS
    for name in BUILT_IN_MOMENTS:
        assert MOMENTS[name].name == name
    for name in ("activation.start", "activation.before_reveal", "activation.after_reveal",
                 "maneuver.determine_course", "maneuver.executed", "ship.speed_changed"):
        assert MOMENTS[name].context == frozenset({"ship", "owner"})
    for name in BUILT_IN_MOMENTS:
        if name.startswith("attack."):
            assert MOMENTS[name].context == ATTACK
    assert MOMENTS["ship.overlaps_obstacle"].context == frozenset({"ship", "owner", "obstacle"})
    assert MOMENTS["squadron.overlaps_obstacle"].context == frozenset({"squadron", "owner", "obstacle"})
    assert MOMENTS["ship.overlaps_ship"].context == frozenset({"ship", "owner", "other_ship"})
    assert MOMENTS["damage_card.dealt_faceup"].context == frozenset({"ship", "owner", "card"})
    assert MOMENTS["squadron_phase.end"].context == frozenset()
    for name in ("command_phase.start", "ship_phase.start", "status_phase.start", "round.end"):
        assert MOMENTS[name].context == frozenset({"round"})


def test_an_entry_kind_may_have_names_of_its_own(scratch_registry):
    registry.entry_kind("toy_plain")
    registry.entry_kind("toy_named", ("own", "x"))
    assert (registry.ENTRY_KINDS["toy_plain"], registry.ENTRY_KINDS["toy_named"]) == ((), ("own", "x"))
    with pytest.raises(ValueError, match="'toy_clash'.*'attacker'"):  # a moment binds it
        registry.entry_kind("toy_clash", ("attacker",))

    @registry.entry_bindings("toy_named")
    def values(g, ctx, key):
        return key[1:]

    with pytest.raises(ValueError, match="entry bindings 'toy_named'"):
        registry.entry_bindings("toy_named")(values)


def test_entries_for_binds_a_kinds_own_names_for_its_entries_only(scratch_registry):
    """In the entry's condition and in its steps; an entry of another kind sees what the moment binds."""
    for kind, extra in (("toy_named", ("own", "x")), ("toy_plain", ())):
        registry.entry_kind(kind, extra)
        registry.entry_gatherer(kind)(lambda g, ctx, moment, bindings: ((0, ("t", 7)), (0, ("t", 8))))
    registry.entry_bindings("toy_named")(lambda g, ctx, key: (key[1], 2))
    registry.condition("toy_own", {"toy_own": ParamType.INT}, needs=frozenset({"own"}))(
        lambda g, ctx, bindings, arg: bindings["own"] == arg)
    entries = {f"{kind}.t": EntryTemplate(
        id=f"{kind}.t", kind=kind, when="round.end", condition=condition, optional=False, cost=(), steps=(), dial=(),
        token=(), then=(), limit=None, python=None, summary=None, standing=None)
        for kind, condition in (("toy_named", Table((("toy_own", 8),))), ("toy_plain", None))}
    ctx = SimpleNamespace(ruleset=SimpleNamespace(entries=entries))
    for kind in set(registry.GATHERERS) - {"toy_named", "toy_plain"}:
        del registry.GATHERERS[kind]
    found = entries_for(None, ctx, "round.end", (("round", 1),))
    assert [(e.key, e.steps[0].bindings) for e in found] == [
        (("toy_named.t", ("t", 8)), (("own", 8), ("round", 1), ("x", 2))),
        (("toy_plain.t", ("t", 7)), (("round", 1),)), (("toy_plain.t", ("t", 8)), (("round", 1),))]
