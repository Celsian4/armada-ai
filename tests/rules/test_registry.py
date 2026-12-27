import pytest

from armada.rules import registry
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
