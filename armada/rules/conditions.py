"""Named conditions and quantities that rule entries may use (spec 12.3).

A condition is a TOML table with one key: a registered name (``range``, ``speed``, ``speed_above``,
``attacker_size``, ``attacker_is``, ``defender_is``, ``own_is``, ``own_activated_by_command``,
``defender_engaged_elsewhere``, ``has_token``, ``hull_lost``, ``saved``, ``attack_kind``, ``can_salvo``) or a
combinator (``all``, ``any``, ``not``). A value is a number, a registered quantity name, or
``{ half = <value>, round = "up" | "down" }``. There are no formulas. Everything here registers at import;
``eval_condition`` / ``eval_value`` are the only entry points the compiler and blocks need.

Ship-valued bindings (``ship``, ``attacker``, ``defender``) hold uids; the last two may name a squadron.
Conditions and quantities about "the ship" read the ``ship`` binding if bound, else ``defender``.
"""

from __future__ import annotations

from collections.abc import Mapping
from functools import partial
from typing import TYPE_CHECKING, Any

from armada.rules import checks
from armada.rules.registry import CONDITIONS, QUANTITIES, QUANTITY_NEEDS, SUBJECT, ParamType, condition, quantity
from armada.rulesets.loader import RulesetError

if TYPE_CHECKING:
    from armada.engine.game import EngineContext
    from armada.engine.observation import Observation
    from armada.engine.state import GameState, ShipState, SquadronState, Unit

# Rules vocabulary (range band names), not game numbers.
RANGE_BANDS = ("close", "medium", "long", "extreme")
SIZE_RELATIONS = ("larger", "smaller", "same")
UNIT_KINDS = ("ship", "squadron")
ATTACK_ROLES = ("attacker", "defender")
ROUNDINGS = ("up", "down")


def _bad(message: str, field: str) -> RulesetError:
    return RulesetError(message, file="rules", field=field)


def _ship(g: GameState, uid: int) -> ShipState:
    for s in g.ships:
        if s.uid == uid:
            return s
    raise ValueError(f"no ship with uid {uid}")


def _squadron(g: GameState, uid: int) -> SquadronState:
    for s in g.squadrons:
        if s.uid == uid:
            return s
    raise ValueError(f"no squadron with uid {uid}")


def _unit(g: GameState, uid: int) -> Unit:
    """The ship or squadron with this uid: they share one number space."""
    return _squadron(g, uid) if is_squadron(g, uid) else _ship(g, uid)


def is_squadron(g: GameState | Observation, uid: int) -> bool:
    return any(s.uid == uid for s in g.squadrons)


def _subject_uid(bindings: Mapping[str, Any]) -> int:
    """What a condition or quantity is about: the ``ship`` binding, else ``defender``."""
    key = "ship" if "ship" in bindings else "defender"
    if key not in bindings:
        raise ValueError("no 'ship' or 'defender' binding")
    return bindings[key]


def _subject(g: GameState, bindings: Mapping[str, Any]) -> ShipState:
    """The ship a condition or quantity is about (``_subject_uid``)."""
    return _ship(g, _subject_uid(bindings))


# ---- argument checks, shared by the evaluators and the compiler's static check ----

def _check_range(arg: Any, field: str) -> None:
    names = [arg] if isinstance(arg, str) else arg
    if not isinstance(names, list) or not names or any(n not in RANGE_BANDS for n in names):
        raise _bad(f"range must be one of {RANGE_BANDS} or a list of them, got {arg!r}", field)


def _check_speed(arg: Any, field: str) -> None:
    if isinstance(arg, bool) or not isinstance(arg, int):
        raise _bad(f"speed must be an integer, got {arg!r}", field)


def _check_attacker_size(arg: Any, field: str) -> None:
    if arg not in SIZE_RELATIONS:
        raise _bad(f"attacker_size must be one of {SIZE_RELATIONS}, got {arg!r}", field)


def _check_one_of(condition: str, allowed: tuple[str, ...], arg: Any, field: str) -> None:
    if arg not in allowed:
        raise _bad(f"{condition} must be one of {allowed}, got {arg!r}", field)


_check_attacker_is = partial(_check_one_of, "attacker_is", UNIT_KINDS)
_check_defender_is = partial(_check_one_of, "defender_is", UNIT_KINDS)
_check_own_is = partial(_check_one_of, "own_is", ATTACK_ROLES)


def _check_has_token(arg: Any, field: str) -> None:
    if not isinstance(arg, str):
        raise _bad(f"has_token must be a token type, got {arg!r}", field)


def _check_saved(arg: Any, field: str) -> set[str]:
    if not isinstance(arg, dict) or set(arg) != {"name", "is"} or not isinstance(arg["name"], str):
        raise _bad(f"saved needs exactly 'name' (a saved name) and 'is', got {arg!r}", field)
    return {arg["name"]}


def _subconditions(arg: Any, name: str, field: str = "if") -> list:
    if not isinstance(arg, list) or not arg:
        raise _bad(f"{name} needs a non-empty list of conditions", field)
    return arg


def _split(spec: Any, field: str) -> tuple[str, Any]:
    if not isinstance(spec, dict) or len(spec) != 1:
        raise _bad(f"a condition is a table with exactly one key, got {spec!r}", field)
    ((name, arg),) = spec.items()
    if name not in CONDITIONS:
        raise _bad(f"unknown condition {name!r}", field)
    return name, arg


# ---- conditions: fn(g, ctx, bindings, arg) -> bool ----

@condition("range", {"range": ParamType.STR}, needs=frozenset({"range"}))
def _range(g, ctx, bindings, arg) -> bool:
    _check_range(arg, "if")
    if "range" not in bindings:
        raise _bad("the range condition reads the attack range; no range is bound here", "if")
    return bindings["range"] in ([arg] if isinstance(arg, str) else arg)


@condition("speed", {"speed": ParamType.INT}, needs=frozenset({SUBJECT}))
def _speed(g, ctx, bindings, arg) -> bool:
    _check_speed(arg, "if")
    return _subject(g, bindings).speed == arg


@condition("speed_above", {"speed_above": ParamType.INT}, needs=frozenset({SUBJECT}))
def _speed_above(g, ctx, bindings, arg) -> bool:
    _check_speed(arg, "if")
    return _subject(g, bindings).speed > arg


@condition("attacker_size", {"attacker_size": ParamType.STR}, needs=frozenset({"attacker", "defender"}))
def _attacker_size(g, ctx, bindings, arg) -> bool:
    """How the attacking ship's size compares to the defending ship's; never true with a squadron on either side."""
    _check_attacker_size(arg, "if")
    roles = ("attacker", "defender")
    if any(is_squadron(g, bindings[role]) for role in roles):
        return False
    order = ctx.ruleset.rules.size_classes  # ctx.ruleset is a CompiledRuleset
    rank = {name: i for i, name in enumerate(order)}
    sizes = [ctx.cards[_ship(g, bindings[role]).card_id].size for role in roles]
    for size in sizes:
        if size not in rank:
            raise RulesetError(f"ship size {size!r} is not in the ruleset's size_classes {order}",
                               file="game.toml", entry="game", field="size_classes")
    a, d = (rank[size] for size in sizes)
    return {"larger": a > d, "smaller": a < d, "same": a == d}[arg]


@condition("attacker_is", {"attacker_is": ParamType.STR}, needs=frozenset({"attacker"}))
def _attacker_is(g, ctx, bindings, arg) -> bool:
    _check_attacker_is(arg, "if")
    return is_squadron(g, bindings["attacker"]) == (arg == "squadron")


@condition("defender_is", {"defender_is": ParamType.STR}, needs=frozenset({"defender"}))
def _defender_is(g, ctx, bindings, arg) -> bool:
    _check_defender_is(arg, "if")
    return is_squadron(g, bindings["defender"]) == (arg == "squadron")


@condition("own_is", {"own_is": ParamType.STR}, needs=frozenset({"own", *ATTACK_ROLES}))
def _own_is(g, ctx, bindings, arg) -> bool:
    """Whether the squadron whose entry this is (``own``) is the attacker, or the defender."""
    _check_own_is(arg, "if")
    return bindings["own"] == bindings[arg]


@condition("own_activated_by_command", {"own_activated_by_command": ParamType.BOOL}, needs=frozenset({"own"}))
def _own_activated_by_command(g, ctx, bindings, arg) -> bool:
    """Whether the squadron whose entry this is (``own``) is being activated by a command (or, with false, is not)."""
    from armada.rules.flow.squadron_activation import ACTIVE_SQUADRON  # it imports this module

    return (g.bindings.get(ACTIVE_SQUADRON) == (bindings["own"], True)) == arg


@condition("defender_engaged_elsewhere", {"defender_engaged_elsewhere": ParamType.BOOL},
           needs=frozenset(ATTACK_ROLES))
def _defender_engaged_elsewhere(g, ctx, bindings, arg) -> bool:
    """Whether the defender is a squadron engaged with one other than the attacker (or, with false, is not)."""
    from armada.rules.engagement import engaged_with  # it imports this module

    attacker, defender = (bindings[role] for role in ATTACK_ROLES)
    others = set(engaged_with(g, ctx, defender)) - {attacker} if is_squadron(g, defender) else set()
    return bool(others) == arg


@condition("has_token", {"has_token": ParamType.STR}, needs=frozenset({SUBJECT}))
def _has_token(g, ctx, bindings, arg) -> bool:
    _check_has_token(arg, "if")
    return any(t == arg and state != "discarded" for t, state in _unit(g, _subject_uid(bindings)).tokens)


@condition("hull_lost", {"hull_lost": ParamType.BOOL}, needs=frozenset({"squadron"}))
def _hull_lost(g, ctx, bindings, arg) -> bool:
    """Whether the bound squadron has (or, with false, has not) fewer hull points than its card gives it."""
    squadron = _squadron(g, bindings["squadron"])
    return (squadron.hull < ctx.squadron_cards[squadron.card_id].hull) == arg


@condition("saved", {"saved": ParamType.STR})
def _saved(g, ctx, bindings, arg) -> bool:
    """Whether the name ``arg["name"]`` (bound by an earlier ``save_as``) holds ``arg["is"]``."""
    _check_saved(arg, "if")
    return bindings[arg["name"]] == arg["is"]


@condition("attack_kind", {"attack_kind": ParamType.STR}, needs=frozenset({"pool"}))
def _attack_kind(g, ctx, bindings, arg) -> bool:
    """Whether the current attack is of the kind ``arg`` (the ruleset's ``attack_kinds``)."""
    from armada.rules.attack import attack_state  # it imports this module

    return attack_state(g).kind == arg


@condition("can_salvo", {"can_salvo": ParamType.STR}, needs=frozenset({"pool"}))
def _can_salvo(g, ctx, bindings, arg) -> bool:
    """Whether the defender could answer the current attack with a salvo: from hull zone ``arg``'s battery, or with its
    anti-squadron dice if a squadron attacks."""
    from armada.rules.attack import attack_state  # both import this module
    from armada.rules.flow.attack_targets import salvo_dice

    a = attack_state(g)
    return bool(salvo_dice(g, ctx, _ship(g, a.defender), a.attacker, arg, a.range, a.obstructed))


@condition("all", {"all": ParamType.CONDITION})
def _all(g, ctx, bindings, arg) -> bool:
    return all(eval_condition(c, g, ctx, bindings) for c in _subconditions(arg, "all"))


@condition("any", {"any": ParamType.CONDITION})
def _any(g, ctx, bindings, arg) -> bool:
    return any(eval_condition(c, g, ctx, bindings) for c in _subconditions(arg, "any"))


@condition("not", {"not": ParamType.CONDITION})
def _not(g, ctx, bindings, arg) -> bool:
    return not eval_condition(arg, g, ctx, bindings)


# Each checks its argument; ``saved`` also gives the name it reads.
_ARG_CHECKS = {"range": _check_range, "speed": _check_speed, "speed_above": _check_speed,
               "attacker_size": _check_attacker_size, "attacker_is": _check_attacker_is,
               "defender_is": _check_defender_is,
               "own_is": _check_own_is, "has_token": _check_has_token, "saved": _check_saved}


def eval_condition(spec: Any, g: GameState, ctx: EngineContext, bindings: Mapping[str, Any]) -> bool:
    name, arg = _split(spec, "if")
    return CONDITIONS[name].fn(g, ctx, bindings, arg)


def check_condition(spec: Any, field: str = "if") -> frozenset[str]:
    """Check a condition's shape without a game; return the context names it reads.

    Errors carry ``field`` (or a path under it, such as ``if.all[1]``). Conditions registered
    outside this module are checked by their parameter type.
    """
    name, arg = _split(spec, field)
    needs = set(CONDITIONS[name].needs)
    if name in ("all", "any"):
        for i, sub in enumerate(_subconditions(arg, name, field)):
            needs |= check_condition(sub, f"{field}.{name}[{i}]")
    elif name == "not":
        needs |= check_condition(arg, f"{field}.not")
    elif name in _ARG_CHECKS:
        needs |= _ARG_CHECKS[name](arg, field) or set()
    else:
        for ptype in CONDITIONS[name].params.values():
            needs |= check_param(ptype, arg, field)
    return frozenset(needs)


def check_param(ptype: ParamType, arg: Any, field: str) -> set[str]:
    """Check a literal parameter by type; return the context names it reads (a NAME reads itself)."""
    if ptype is ParamType.CONDITION:
        return set(check_condition(arg, field))
    if ptype is ParamType.VALUE:
        return check_value(arg, field)
    if ptype is ParamType.INT and (isinstance(arg, bool) or not isinstance(arg, int)):
        raise _bad(f"expected an integer, got {arg!r}", field)
    elif ptype is ParamType.BOOL and not isinstance(arg, bool):
        raise _bad(f"expected true or false, got {arg!r}", field)
    elif ptype in (ParamType.STR, ParamType.NAME) and not isinstance(arg, str):
        raise _bad(f"expected a string, got {arg!r}", field)
    return {arg} if ptype is ParamType.NAME else set()


# ---- quantities: fn(g, ctx, bindings) -> int ----

def _stat_quantity(stat_name: str):
    def read(g: GameState, ctx: EngineContext, bindings: Mapping[str, Any]) -> int:
        return checks.stat(g, ctx, _subject(g, bindings), stat_name)
    return read


for _name in ("engineering", "command", "squadron"):
    quantity(_name, _stat_quantity(_name), needs=frozenset({SUBJECT}))
# The value of the keyword whose entry reads it.
quantity("x", lambda g, ctx, bindings: bindings["x"], needs=frozenset({"x"}))
quantity("speed", lambda g, ctx, bindings: _subject(g, bindings).speed, needs=frozenset({SUBJECT}))


def check_value(spec: Any, field: str = "value") -> set[str]:
    """Check a value's shape without a game: a number, a registered quantity or a half table.

    Return the context names it reads (a quantity's needs; ``registry.SUBJECT`` for one about the ship).
    """
    if isinstance(spec, bool) or not isinstance(spec, (int, str, dict)):
        raise _bad(f"a value is a number, a named quantity or a half table, got {spec!r}", field)
    if isinstance(spec, str):
        if spec not in QUANTITIES:
            raise _bad(f"unknown quantity {spec!r}", field)
        return set(QUANTITY_NEEDS.get(spec, ()))
    if isinstance(spec, dict):
        if set(spec) != {"half", "round"}:
            raise _bad(f"a half value needs exactly 'half' and 'round', got {sorted(spec)}", field)
        if spec["round"] not in ROUNDINGS:
            raise _bad(f"round must be one of {ROUNDINGS}, got {spec['round']!r}", field)
        return check_value(spec["half"], f"{field}.half")
    return set()


def eval_value(spec: Any, g: GameState, ctx: EngineContext, bindings: Mapping[str, Any]) -> int:
    check_value(spec)
    return _value(spec, g, ctx, bindings)


def _value(spec: Any, g: GameState, ctx: EngineContext, bindings: Mapping[str, Any]) -> int:
    if isinstance(spec, int):
        return spec
    if isinstance(spec, str):
        return QUANTITIES[spec](g, ctx, bindings)
    n = _value(spec["half"], g, ctx, bindings)
    return n // 2 if spec["round"] == "down" else (n + 1) // 2
