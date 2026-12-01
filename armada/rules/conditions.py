"""Named conditions and quantities that rule entries may use (spec 12.3).

A condition is a TOML table with one key: a registered name (``range``, ``speed``,
``attacker_size``, ``has_token``) or a combinator (``all``, ``any``, ``not``). A value is a
number, a registered quantity name, or ``{ half = <value>, round = "up" | "down" }``. There
are no formulas. Everything here registers at import; ``eval_condition`` / ``eval_value`` are
the only entry points the compiler and blocks need.

Ship-valued bindings (``ship``, ``attacker``, ``defender``) hold ship uids. Conditions and
quantities about "the ship" read the ``ship`` binding if bound, else ``defender``.
"""

from __future__ import annotations

from collections.abc import Mapping
from typing import TYPE_CHECKING, Any

from armada.rules import checks
from armada.rules.registry import CONDITIONS, QUANTITIES, ParamType, condition, quantity
from armada.rulesets.data import game_rules
from armada.rulesets.loader import RulesetError

if TYPE_CHECKING:
    from armada.engine.game import EngineContext
    from armada.engine.state import GameState, ShipState

# Rules vocabulary (range band names), not game numbers.
RANGE_BANDS = ("close", "medium", "long", "extreme")
SIZE_RELATIONS = ("larger", "smaller", "same")
ROUNDINGS = ("up", "down")


def _bad(message: str, field: str) -> RulesetError:
    return RulesetError(message, file="rules", field=field)


def _ship(g: GameState, uid: int) -> ShipState:
    for s in g.ships:
        if s.uid == uid:
            return s
    raise ValueError(f"no ship with uid {uid}")


def _subject(g: GameState, bindings: Mapping[str, Any]) -> ShipState:
    """The ship a condition or quantity is about: the ``ship`` binding, else ``defender``."""
    key = "ship" if "ship" in bindings else "defender"
    if key not in bindings:
        raise ValueError("no 'ship' or 'defender' binding")
    return _ship(g, bindings[key])


# ---- conditions: fn(g, ctx, bindings, arg) -> bool ----

@condition("range", {"range": ParamType.STR}, needs=frozenset({"range"}))
def _range(g, ctx, bindings, arg) -> bool:
    names = [arg] if isinstance(arg, str) else arg
    if not isinstance(names, list) or not names or any(n not in RANGE_BANDS for n in names):
        raise _bad(f"range must be one of {RANGE_BANDS} or a list of them, got {arg!r}", "if")
    return bindings["range"] in names


@condition("speed", {"speed": ParamType.INT})
def _speed(g, ctx, bindings, arg) -> bool:
    if isinstance(arg, bool) or not isinstance(arg, int):
        raise _bad(f"speed must be an integer, got {arg!r}", "if")
    return _subject(g, bindings).speed == arg


@condition("attacker_size", {"attacker_size": ParamType.STR}, needs=frozenset({"attacker", "defender"}))
def _attacker_size(g, ctx, bindings, arg) -> bool:
    if arg not in SIZE_RELATIONS:
        raise _bad(f"attacker_size must be one of {SIZE_RELATIONS}, got {arg!r}", "if")
    order = game_rules(ctx.ruleset).size_classes
    rank = {name: i for i, name in enumerate(order)}
    a = rank[ctx.cards[_ship(g, bindings["attacker"]).card_id].size]
    d = rank[ctx.cards[_ship(g, bindings["defender"]).card_id].size]
    return {"larger": a > d, "smaller": a < d, "same": a == d}[arg]


@condition("has_token", {"has_token": ParamType.STR})
def _has_token(g, ctx, bindings, arg) -> bool:
    if not isinstance(arg, str):
        raise _bad(f"has_token must be a token type, got {arg!r}", "if")
    return any(t == arg and state != "discarded" for t, state in _subject(g, bindings).tokens)


def _subconditions(arg: Any, name: str) -> list:
    if not isinstance(arg, list) or not arg:
        raise _bad(f"{name} needs a non-empty list of conditions", "if")
    return arg


@condition("all", {"all": ParamType.CONDITION})
def _all(g, ctx, bindings, arg) -> bool:
    return all(eval_condition(c, g, ctx, bindings) for c in _subconditions(arg, "all"))


@condition("any", {"any": ParamType.CONDITION})
def _any(g, ctx, bindings, arg) -> bool:
    return any(eval_condition(c, g, ctx, bindings) for c in _subconditions(arg, "any"))


@condition("not", {"not": ParamType.CONDITION})
def _not(g, ctx, bindings, arg) -> bool:
    return not eval_condition(arg, g, ctx, bindings)


def eval_condition(spec: Any, g: GameState, ctx: EngineContext, bindings: Mapping[str, Any]) -> bool:
    if not isinstance(spec, dict) or len(spec) != 1:
        raise _bad(f"a condition is a table with exactly one key, got {spec!r}", "if")
    ((name, arg),) = spec.items()
    entry = CONDITIONS.get(name)
    if entry is None:
        raise _bad(f"unknown condition {name!r}", "if")
    return entry.fn(g, ctx, bindings, arg)


# ---- quantities: fn(g, ctx, bindings) -> int ----

def _stat_quantity(stat_name: str):
    def read(g: GameState, ctx: EngineContext, bindings: Mapping[str, Any]) -> int:
        return checks.stat(g, ctx, _subject(g, bindings), stat_name)
    return read


for _name in ("engineering", "command", "squadron"):
    quantity(_name, _stat_quantity(_name))
quantity("speed", lambda g, ctx, bindings: _subject(g, bindings).speed)


def eval_value(spec: Any, g: GameState, ctx: EngineContext, bindings: Mapping[str, Any]) -> int:
    if isinstance(spec, bool):
        raise _bad(f"a value is a number, a named quantity or a half table, got {spec!r}", "value")
    if isinstance(spec, int):
        return spec
    if isinstance(spec, str):
        fn = QUANTITIES.get(spec)
        if fn is None:
            raise _bad(f"unknown quantity {spec!r}", "value")
        return fn(g, ctx, bindings)
    if isinstance(spec, dict):
        if set(spec) != {"half", "round"}:
            raise _bad(f"a half value needs exactly 'half' and 'round', got {sorted(spec)}", "value")
        if spec["round"] not in ROUNDINGS:
            raise _bad(f"round must be one of {ROUNDINGS}, got {spec['round']!r}", "value")
        n = eval_value(spec["half"], g, ctx, bindings)
        return n // 2 if spec["round"] == "down" else (n + 1) // 2
    raise _bad(f"a value is a number, a named quantity or a half table, got {spec!r}", "value")
