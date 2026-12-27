"""Registries for flow modules, blocks, conditions, named quantities, moments and decision kinds.

Each registry is a module-level dict filled at import time by the modules that define the names
(flow modules, blocks, conditions). Registering a name twice raises ValueError naming the kind
and the name. Tests that register toy names wrap them in ``isolated()`` (or use the
``scratch_registry`` fixture in tests/rules/conftest.py), which restores every registry on exit.
"""

from __future__ import annotations

import enum
from collections.abc import Callable, Hashable, Iterator, Mapping
from contextlib import contextmanager
from dataclasses import dataclass
from types import MappingProxyType
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from armada.engine.steps import Step


class ParamType(enum.Enum):
    """Type tags for block and condition parameters; the compiler validates entries against them."""

    INT = "int"  # a literal integer
    BOOL = "bool"  # a literal true or false
    STR = "str"  # a literal string, such as a hull zone or a die color
    NAME = "name"  # a context name or a name bound earlier by save_as
    VALUE = "value"  # a number, a named quantity or { half = <value>, round = ... } (spec 12.3)
    CONDITION = "condition"  # a condition table (spec 12.3)
    STEPS = "steps"  # a list of block calls
    MENU = "menu"  # a list of options { cost = <int>, do = <block name> | [block calls] }


@dataclass(frozen=True)
class MomentSpec:
    name: str
    context: frozenset[str]  # the names bound when the moment opens


@dataclass(frozen=True)
class FlowModule:
    """What a flow module factory returns.

    ``start`` is the step that begins a game (only the round module has one). ``begin`` is a plain
    module-level function (no closure over mutable state) taking the module's keyword arguments and
    returning a frozen step that runs the module; other modules reach it by slot through
    ``armada.rules.flow.enter``.
    """

    name: str
    start: Step | None = None
    begin: Callable[..., Step] | None = None
    phase: str | None = None  # for a module that runs a phase of the round: the name it gives ``GameState.phase``


@dataclass(frozen=True)
class BlockSpec:
    name: str
    cls: type
    params: Mapping[str, ParamType]
    needs: frozenset[str]  # context names the block reads


@dataclass(frozen=True)
class ConditionSpec:
    name: str
    fn: Callable[..., bool]
    params: Mapping[str, ParamType]
    needs: frozenset[str]


@dataclass(frozen=True)
class ChoiceSpec:
    """What ``choose`` can choose: ``fn(g, ctx, env)`` gives the options in canonical order."""

    name: str
    fn: Callable[..., tuple]
    needs: frozenset[str]


# The tags of the tagged option payloads ``(tag, *values)`` the flow modules offer, by what the values are: a
# ship's uid; a hull zone; an index into the defender's defense tokens; a die color; a joint of the maneuver tool
# (from 0); a course (the clicks of each joint, and the tool's side); a squadron's uid; a spot (the x and y of the
# centre of a squadron's base, in mm).
SHIP_OPTION, ZONE_OPTION, TOKEN_OPTION, DIE_OPTION = "ship", "zone", "token", "die"
JOINT_OPTION, COURSE_OPTION = "joint", "course"
SQUADRON_OPTION, SPOT_OPTION = "squadron", "spot"

# A need met by a ``ship`` or a ``defender`` binding: the ship that blocks, conditions and quantities about
# "the ship" read (the ``ship`` binding if bound, else ``defender``).
SUBJECT = "subject"
SUBJECT_ROLES = ("ship", "defender")

# A ``who`` role worked out from a bound name: ``opponent`` is the other player of the ``owner`` binding.
OPPONENT = "opponent"
DERIVED_ROLES = {OPPONENT: "owner"}


def unmet(needs: frozenset[str] | set[str], names: frozenset[str] | set[str]) -> list[str]:
    """The needs that ``names`` does not meet, sorted; ``SUBJECT`` is met by any of ``SUBJECT_ROLES``."""
    out = {n for n in needs if n != SUBJECT and n not in names}
    if SUBJECT in needs and not any(r in names for r in SUBJECT_ROLES):
        out.add(" or ".join(SUBJECT_ROLES))
    return sorted(out)


MOMENTS: dict[str, MomentSpec] = {}
FLOW_MODULES: dict[str, Callable[[Any], FlowModule]] = {}
BLOCKS: dict[str, BlockSpec] = {}
CONDITIONS: dict[str, ConditionSpec] = {}
QUANTITIES: dict[str, Callable[..., int]] = {}
QUANTITY_NEEDS: dict[str, frozenset[str]] = {}  # quantity name -> the context names it reads
DECISION_KINDS: dict[str, str] = {}
CHOICES: dict[str, ChoiceSpec] = {}
# Entry kinds the engine looks up (``[defense_token.brace]`` is of kind defense_token); the compiler rejects others.
# The value is the names the kind binds for its own entries, besides those of the moment (``entry_kind``).
ENTRY_KINDS: dict[str, tuple[str, ...]] = {}
# Entry kind with such names -> (g, ctx, object_key) -> their values for a gathered object, in the kind's order.
ENTRY_BINDINGS: dict[str, Callable[..., tuple]] = {}
# Entry limits a flow clears (such as once_per_attack); the compiler rejects others.
LIMITS: dict[str, str] = {}
# Entry kind -> gatherer (g, ctx, moment, bindings) -> ((owner, object_key), ...): the objects of that kind
# present at a moment. ``object_key`` is a tuple whose first item names the entry within the kind.
GATHERERS: dict[str, Callable[..., tuple]] = {}
# Entry kind -> step builder (template, object_key, bindings) -> steps: how a gathered entry of that kind runs.
# A kind with no builder runs its blocks (``entries.entries_for`` builds a RunBlocks).
ENTRY_STEPS: dict[str, Callable[..., tuple]] = {}
# Standing rule name -> its parameter names: what ``standing = { cannot = <name>, <param> = ... }`` may say.
STANDING: dict[str, tuple[str, ...]] = {}
# The same for ``standing = { may = <name>, <param> = ... }``, which allows what the rules otherwise do not.
PERMISSIONS: dict[str, tuple[str, ...]] = {}

ALL: Mapping[str, dict[str, Any]] = MappingProxyType({
    "moment": MOMENTS,
    "flow module": FLOW_MODULES,
    "block": BLOCKS,
    "condition": CONDITIONS,
    "quantity": QUANTITIES,
    "quantity needs": QUANTITY_NEEDS,
    "decision kind": DECISION_KINDS,
    "choice": CHOICES,
    "entry kind": ENTRY_KINDS,
    "limit": LIMITS,
    "entry bindings": ENTRY_BINDINGS,
    "entry gatherer": GATHERERS,
    "entry step builder": ENTRY_STEPS,
    "standing rule": STANDING,
    "standing permission": PERMISSIONS,
})


def _add(kind: str, name: str, item: Any) -> None:
    reg = ALL[kind]
    if name in reg:
        raise ValueError(f"duplicate {kind} {name!r}")
    reg[name] = item


def moment(name: str, *context_names: str) -> MomentSpec:
    spec = MomentSpec(name, frozenset(context_names))
    _add("moment", name, spec)
    return spec


def flow_module(name: str) -> Callable[[Callable[[Any], FlowModule]], Callable[[Any], FlowModule]]:
    def register(factory: Callable[[Any], FlowModule]) -> Callable[[Any], FlowModule]:
        _add("flow module", name, factory)
        return factory
    return register


def block(name: str, params: Mapping[str, ParamType], needs: frozenset[str]) -> Callable[[type], type]:
    def register(cls: type) -> type:
        _add("block", name, BlockSpec(name, cls, MappingProxyType(dict(params)), frozenset(needs)))
        return cls
    return register


def condition(
    name: str, params: Mapping[str, ParamType] | None = None, needs: frozenset[str] = frozenset()
) -> Callable[[Callable[..., bool]], Callable[..., bool]]:
    def register(fn: Callable[..., bool]) -> Callable[..., bool]:
        _add("condition", name, ConditionSpec(name, fn, MappingProxyType(dict(params or {})), frozenset(needs)))
        return fn
    return register


def quantity(name: str, fn: Callable[..., int], needs: frozenset[str] = frozenset()) -> Callable[..., int]:
    _add("quantity", name, fn)
    QUANTITY_NEEDS[name] = frozenset(needs)
    return fn


def choice(name: str, needs: frozenset[str] = frozenset()) -> Callable[[Callable[..., tuple]], Callable[..., tuple]]:
    def register(fn: Callable[..., tuple]) -> Callable[..., tuple]:
        _add("choice", name, ChoiceSpec(name, fn, frozenset(needs)))
        return fn
    return register


def entry_kind(name: str, extra: tuple[str, ...] = ()) -> str:
    """Register an entry kind. ``extra`` are names that every entry of the kind can read besides those its moment binds;
    ``entry_bindings`` gives their values. No moment may bind them."""
    clash = sorted({n for n in extra for m in MOMENTS.values() if n in m.context})
    if clash:
        raise ValueError(f"entry kind {name!r}: a moment binds {clash} already")
    _add("entry kind", name, tuple(extra))
    return name


def entry_bindings(kind: str) -> Callable[[Callable[..., tuple]], Callable[..., tuple]]:
    """Register the function that gives the values of ``kind``'s own names for a gathered object."""
    def register(fn: Callable[..., tuple]) -> Callable[..., tuple]:
        _add("entry bindings", kind, fn)
        return fn
    return register


def limit(name: str) -> str:
    _add("limit", name, name)
    return name


def standing(name: str, *params: str) -> str:
    _add("standing rule", name, tuple(params))
    return name


def permission(name: str, *params: str) -> str:
    _add("standing permission", name, tuple(params))
    return name


def decision_kind(name: str) -> str:
    _add("decision kind", name, name)
    return name


def entry_gatherer(kind: str) -> Callable[[Callable[..., tuple]], Callable[..., tuple]]:
    def register(fn: Callable[..., tuple]) -> Callable[..., tuple]:
        _add("entry gatherer", kind, fn)
        return fn
    return register


def entry_steps(kind: str) -> Callable[[Callable[..., tuple]], Callable[..., tuple]]:
    def register(fn: Callable[..., tuple]) -> Callable[..., tuple]:
        _add("entry step builder", kind, fn)
        return fn
    return register


def module_for(ctx: Any, slot: str) -> FlowModule:
    """The ruleset's flow module for ``slot``.

    A flow module's name is ``"<slot>.<variant>"``; the ruleset's flow list decides which variant fills a slot.
    """
    names = [n for n in ctx.ruleset.flow if n.startswith(slot + ".")]
    if len(names) != 1:
        found = "no module" if not names else f"several modules ({', '.join(names)})"
        raise ValueError(f"flow slot {slot!r}: the ruleset lists {found}; it must list exactly one")
    return FLOW_MODULES[names[0]](ctx)


def enter(ctx: Any, slot: str, **args: Any) -> Step:
    """The step that begins the ruleset's flow module for ``slot``, given that module's keyword arguments.

    Flow modules (``armada.rules.flow.enter``) and blocks reach each other this way, never by name.
    """
    module = module_for(ctx, slot)
    if module.begin is None:
        raise ValueError(f"flow module {module.name!r} cannot be entered: it has no begin step")
    return module.begin(**args)


@contextmanager
def isolated() -> Iterator[None]:
    """Snapshot every registry and restore it on exit, so tests can register toy names."""
    saved = {kind: dict(reg) for kind, reg in ALL.items()}
    try:
        yield
    finally:
        for kind, reg in ALL.items():
            reg.clear()
            reg.update(saved[kind])


def moment_spec(name: str) -> MomentSpec:
    try:
        return MOMENTS[name]
    except KeyError:
        raise ValueError(f"unknown moment {name!r}") from None


# Slice 1: ``at`` defers within the current attack, so both the entry's moment and the later one are attack moments.
ATTACK_SCOPE = "attack."


def in_attack(moment_name: str) -> bool:
    return moment_name.startswith(ATTACK_SCOPE)


def check_bindings(name: str, bindings: tuple[tuple[str, Hashable], ...]) -> None:
    """Fail loudly unless the bound names are exactly the moment's declared context."""
    spec = moment_spec(name)
    names = [n for n, _ in bindings]
    if len(set(names)) != len(names) or frozenset(names) != spec.context:
        raise ValueError(
            f"moment {name!r} binds {sorted(spec.context)}, got {names}"
        )


# The moments (spec 12.7; squadrons design 7.3) and the names each binds.
_ACTIVATION = ("ship", "owner")
_ATTACK = ("attacker", "defender", "attacking_zone", "defending_zone", "pool", "range")
_MANEUVER = ("ship", "owner")
_ROUND = ("round",)

moment("command_phase.start", *_ROUND)
moment("ship_phase.start", *_ROUND)
moment("activation.start", *_ACTIVATION)
moment("activation.before_reveal", *_ACTIVATION)  # opens only while the ship has a dial to reveal
moment("activation.after_reveal", *_ACTIVATION)
moment("attack.declared", *_ATTACK)
moment("attack.before_roll", *_ATTACK)
moment("attack.dice_rolled", *_ATTACK)
moment("attack.resolve_attack_effects", *_ATTACK)
moment("attack.spend_defense_tokens", *_ATTACK)
moment("attack.resolve_damage", *_ATTACK)
moment("attack.damage_totaled", *_ATTACK)
moment("attack.apply_damage", *_ATTACK)
moment("attack.end", *_ATTACK)
moment("maneuver.determine_course", *_MANEUVER)
moment("maneuver.executed", *_MANEUVER)
moment("ship.overlaps_obstacle", "ship", "owner", "obstacle")
moment("ship.overlaps_ship", "ship", "owner", "other_ship")
moment("ship.speed_changed", "ship", "owner")  # the speed dial's value changed (not an overlap's slower move)
moment("damage_card.dealt_faceup", "ship", "owner", "card")  # card: the index of the card in ship.faceup
moment("squadron.overlaps_obstacle", "squadron", "owner", "obstacle")  # after the squadron moved, or stayed
moment("squadron_phase.end")
moment("status_phase.start", *_ROUND)
moment("round.end", *_ROUND)
