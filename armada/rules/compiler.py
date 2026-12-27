"""Check a merged ruleset's entries and compile them into immutable templates (spec 12.1, 12.2, 12.6).

An entry is a table such as ``[defense_token.brace]``. The compiler checks its keys, its moment,
every block, condition and quantity it uses, parameter types, and that every name it reads is in
its moment's context, is one its kind binds itself (``registry.entry_kind``) or was bound earlier by
``save_as``. Errors are ``RulesetError`` naming the
file, the entry (``"kind.name"``) and the field path (``steps[0].zone``, ``then[0].menu[2].do``).

Control blocks ``choose``, ``if`` and ``at`` are compiled here rather than registered as blocks:
their shapes are not one-key calls, and they change which names are in scope (``group``, a nested
list, compiles as an ordinary block with a steps parameter). Templates hold
``BlockCall``s and frozen tables (``Table``) so they are immutable and hashable; ``thaw`` turns a
frozen condition or value back into the plain shape the evaluators in ``conditions`` take.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from types import MappingProxyType
from typing import Any

from armada.data.squadrons import squadron_keywords
from armada.rules.checks import STATS, YAW_JOINTS
from armada.rules.conditions import RANGE_BANDS, ROUNDINGS, check_condition, check_param
from armada.rules.registry import (
    ALL, BLOCKS, CHOICES, DERIVED_ROLES, ENTRY_KINDS, FLOW_MODULES, LIMITS, MOMENTS, PERMISSIONS, STANDING, ParamType,
    in_attack, unmet,
)
from armada.rulesets.data import (
    ICON_NAMES, DamageDeckSpec, DiceSpec, GameRules, ScoringSpec, damage_deck_spec, dice_spec, game_rules, scoring_spec,
)
from armada.rulesets.loader import RawRuleset, RulesetError, load_raw_ruleset

# Whether a player may decline an entry, per entry kind, unless the entry sets ``optional``. Commands are not
# optional in the window: their step (use_command) offers "not now" itself.
OPTIONAL_DEFAULT = {"defense_token": True, "command": False, "obstacle": False}
ENTRY_KEYS = frozenset({"when", "if", "optional", "cost", "steps", "limit", "order", "python", "summary", "standing"})
COMMAND_KEYS = frozenset({"dial", "token", "then"})
# A command entry runs its dial, token and then halves (activation's ResolveCommand); never cost or steps.
COMMAND_ENTRY_KEYS = (ENTRY_KEYS - {"cost", "steps"}) | COMMAND_KEYS
STEP_KEYS = ("cost", "steps", "dial", "token", "then")
CONTROL_BLOCKS = ("choose", "if", "at")
STANDING_HEADS = ("cannot", "may", "modify", "grant")
# Who a standing ``grant`` gives a keyword to: the squadron whose entry it is, or each friendly one at distance 1 of it.
TO_OWN, TO_FRIENDS = "own", "friends_at_distance_1"
GRANT_TARGETS = (TO_OWN, TO_FRIENDS)


class Table(tuple):
    """A frozen TOML table: ``(key, value)`` pairs in key order."""

    __slots__ = ()

    def get(self, key: str, default: Any = None) -> Any:
        for k, v in self:
            if k == key:
                return v
        return default

    def __repr__(self) -> str:
        return f"Table({tuple.__repr__(self)})"


def freeze(value: Any) -> Any:
    """Tables become ``Table``s and arrays tuples, recursively."""
    if isinstance(value, dict):
        return Table((k, freeze(value[k])) for k in sorted(value))
    if isinstance(value, list):
        return tuple(freeze(v) for v in value)
    return value


def thaw(value: Any) -> Any:
    """Undo ``freeze`` for conditions and values."""
    if isinstance(value, Table):
        return {k: thaw(v) for k, v in value}
    if isinstance(value, tuple):
        return [thaw(v) for v in value]
    return value


@dataclass(frozen=True)
class BlockCall:
    name: str  # a registered block, or a control block: choose, if, at
    args: Table  # parameters by name; nested step lists are tuples of BlockCall


@dataclass(frozen=True)
class EntryTemplate:
    id: str
    kind: str
    when: str | tuple[str, ...] | None  # a moment, or several (``when = [...]``) where the same rule applies
    condition: object | None
    optional: bool
    cost: tuple
    steps: tuple
    dial: tuple
    token: tuple
    then: tuple
    limit: str | None
    python: str | None  # always None: python entries are not supported yet (compile_entry rejects them)
    summary: str | None
    standing: tuple | None  # the standing rules, as frozen tables
    order: int = 0  # entries that apply at one moment come in this order, lowest first

    @property
    def moments(self) -> tuple[str, ...]:
        """The moments the entry runs at."""
        return () if self.when is None else (self.when,) if isinstance(self.when, str) else self.when


@dataclass(frozen=True)
class CompiledRuleset:
    raw: RawRuleset
    entries: Mapping[str, EntryTemplate]  # read-only, by entry id in sorted order
    flow: tuple[str, ...]
    rules: GameRules
    dice: DiceSpec
    deck: DamageDeckSpec
    scoring: ScoringSpec

    def __hash__(self) -> int:  # dict fields make the default hash fail
        return hash(self.raw)


class _Checker:
    """Checks one entry; every error names its file, entry and field."""

    def __init__(self, file: str | None, entry: str, when: tuple[str, ...] = ()):
        self.file, self.entry, self.when = file, entry, when
        self.own: frozenset[str] = frozenset()  # the names the entry's kind binds itself

    def err(self, message: str, field: str | None) -> RulesetError:
        return RulesetError(message, file=self.file, entry=self.entry, field=field)

    def static(self, fn: Any, *args: Any) -> Any:
        try:
            return fn(*args)
        except RulesetError as e:
            raise self.err(e.message, e.field) from None

    def keys(self, table: dict, f: str, required: set[str], optional: frozenset[str] = frozenset()) -> None:
        for key in table:
            if key not in required | optional:
                raise self.err(f"unknown key {key!r}", f"{f}.{key}")
        missing = sorted(required - set(table))
        if missing:
            raise self.err(f"missing key {missing[0]!r}", f"{f}.{missing[0]}")

    def condition(self, spec: Any, f: str, names: frozenset[str]) -> Table:
        missing = unmet(self.static(check_condition, spec, f), names)
        if missing:
            raise self.err(f"condition reads {missing}, not available here", f)
        return freeze(spec)

    def steps(self, calls: Any, f: str, context: frozenset[str], bound: frozenset[str]) -> tuple[tuple, frozenset[str]]:
        """Check a list of block calls; return them and the names bound (``bound`` plus new ``save_as``)."""
        if not isinstance(calls, list):
            raise self.err("expected a list of block calls", f)
        out = []
        for i, call in enumerate(calls):
            compiled, bound = self.call(call, f"{f}[{i}]", context, bound)
            out.append(compiled)
        return tuple(out), bound

    def call(self, call: Any, f: str, context: frozenset[str], bound: frozenset[str]) -> tuple[BlockCall, frozenset[str]]:
        if not isinstance(call, dict) or not call:
            raise self.err(f"a block call is a one-key table, got {call!r}", f)
        head = next((k for k in CONTROL_BLOCKS if k in call), None)
        if head == "choose":
            return self.choose(call, f, context, bound)
        if head == "if":
            return self.if_(call, f, context, bound), bound
        if head == "at":
            return self.at(call, f, bound), bound
        if len(call) != 1:
            raise self.err(f"a block call has exactly one key, got {sorted(call)}", f)
        ((name, arg),) = call.items()
        return self.block(name, arg, f, context | bound), bound

    def block(self, name: str, arg: Any, f: str, names: frozenset[str]) -> BlockCall:
        spec = BLOCKS.get(name)
        if spec is None:
            raise self.err(f"unknown block {name!r}", f)
        missing = unmet(spec.needs, names)
        if missing:
            raise self.err(f"block {name!r} needs {missing}, not available here", f)
        if not isinstance(arg, dict):
            if len(spec.params) != 1:
                raise self.err(f"block {name!r} takes {sorted(spec.params)}; give them as a table", f)
            arg = {next(iter(spec.params)): arg}
        for key in arg:
            if key not in spec.params:
                raise self.err(f"block {name!r} has no parameter {key!r}", f"{f}.{key}")
        args = []
        for key in sorted(spec.params):
            if key not in arg:
                raise self.err(f"block {name!r} is missing parameter {key!r}", f"{f}.{key}")
            args.append((key, self.param(spec.params[key], arg[key], f"{f}.{key}", names)))
        return BlockCall(name, Table(args))

    def param(self, ptype: ParamType, value: Any, f: str, names: frozenset[str]) -> Any:
        if ptype is ParamType.STEPS:
            return self.steps(value, f, names, frozenset())[0]
        if ptype is ParamType.MENU:
            return self.menu(value, f, names)
        if ptype is ParamType.CONDITION:
            return self.condition(value, f, names)
        if ptype is ParamType.NAME and isinstance(value, str) and value not in names:
            raise self.err(f"name {value!r} is not bound here (bound: {sorted(names)})", f)
        reads = self.static(check_param, ptype, value, f)
        missing = unmet(reads, names) if ptype is ParamType.VALUE else []
        if missing:
            raise self.err(f"value reads {missing}, not available here", f)
        return freeze(value)

    def menu(self, options: Any, f: str, names: frozenset[str]) -> tuple:
        if not isinstance(options, list) or not options:
            raise self.err("a menu is a non-empty list of { cost, do } options", f)
        out = []
        for i, option in enumerate(options):
            g = f"{f}[{i}]"
            if not isinstance(option, dict):
                raise self.err("a menu option is a { cost, do } table", g)
            self.keys(option, g, {"cost", "do"})
            self.static(check_param, ParamType.INT, option["cost"], f"{g}.cost")
            do = option["do"]
            if isinstance(do, str):
                steps = (self.block(do, {}, f"{g}.do", names),)
            else:
                steps = self.steps(do, f"{g}.do", names, frozenset())[0]
            out.append(Table((("cost", option["cost"]), ("do", steps))))
        return tuple(out)

    def choose(self, call: dict, f: str, context: frozenset[str], bound: frozenset[str]) -> tuple[BlockCall, frozenset[str]]:
        self.keys(call, f, {"choose", "who", "save_as"}, frozenset({"exclude", "optional"}))
        if not isinstance(call.get("optional", False), bool):
            raise self.err(f"optional must be true or false, got {call['optional']!r}", f"{f}.optional")
        if not isinstance(call["choose"], str):
            raise self.err("choose names what is chosen, as a string", f"{f}.choose")
        what = CHOICES.get(call["choose"])
        if what is None:
            raise self.err(f"cannot choose {call['choose']!r}; choices are {sorted(CHOICES)}", f"{f}.choose")
        missing = unmet(what.needs, context | bound)
        if missing:
            raise self.err(f"choose {what.name!r} needs {missing}, not available here", f"{f}.choose")
        who, names = call["who"], context | bound  # a derived role (opponent) needs the name it comes from
        if not isinstance(who, str) or (who not in names and DERIVED_ROLES.get(who) not in names):
            raise self.err(f"who {who!r} is not bound here (bound: {sorted(names)})", f"{f}.who")
        if "exclude" in call and (not isinstance(call["exclude"], str) or call["exclude"] not in context | bound):
            raise self.err(f"exclude {call['exclude']!r} is not bound here (bound: {sorted(context | bound)})",
                           f"{f}.exclude")
        save = call["save_as"]
        if not isinstance(save, str) or save in context | bound:
            raise self.err(f"save_as {save!r} must be a new name", f"{f}.save_as")
        return BlockCall("choose", freeze(call)), bound | {save}

    def if_(self, call: dict, f: str, context: frozenset[str], bound: frozenset[str]) -> BlockCall:
        self.keys(call, f, {"if", "then"}, frozenset({"else"}))
        cond = self.condition(call["if"], f"{f}.if", context | bound)
        then = self.steps(call["then"], f"{f}.then", context, bound)[0]  # names bound in a branch stay there
        other = self.steps(call.get("else", []), f"{f}.else", context, bound)[0]
        return BlockCall("if", Table((("else", other), ("if", cond), ("then", then))))

    def at(self, call: dict, f: str, bound: frozenset[str]) -> BlockCall:
        self.keys(call, f, {"at", "do"})
        later = MOMENTS.get(call["at"]) if isinstance(call["at"], str) else None
        if later is None:
            raise self.err(f"unknown moment {call['at']!r}", f"{f}.at")
        if not in_attack(later.name):
            raise self.err(f"'at' defers within an attack; {later.name!r} is not an attack moment", f"{f}.at")
        if not self.when or not all(in_attack(m) for m in self.when):
            raise self.err(f"'at' defers within an attack; the entry's moments {list(self.when)} are not all attack "
                           "moments", f"{f}.at")
        clash = sorted(later.context & bound)
        if clash:
            raise self.err(f"save_as names {clash} clash with moment {later.name!r}", f"{f}.at")
        do = self.steps(call["do"], f"{f}.do", later.context | self.own, bound)[0]
        return BlockCall("at", Table((("at", later.name), ("do", do))))


def _optional_str(c: _Checker, body: dict, key: str) -> str | None:
    value = body.get(key)
    if value is not None and not isinstance(value, str):
        raise c.err(f"{key} must be a string, got {value!r}", key)
    return value


def _when(c: _Checker, body: dict) -> str | tuple[str, ...] | None:
    """``when``: a moment, or a non-empty list of distinct moments (a tuple); each must be registered."""
    when = body.get("when")
    if when is None:
        return None
    names = when if isinstance(when, list) else [when]
    if not names or not all(isinstance(m, str) for m in names) or len(set(names)) != len(names):
        raise c.err(f"when must be a moment or a non-empty list of distinct moments, got {when!r}", "when")
    for m in names:
        if m not in MOMENTS:
            raise c.err(f"unknown moment {m!r}", "when")
    return tuple(names) if isinstance(when, list) else when


def _standing(c: _Checker, spec: Any) -> tuple[Table, ...]:
    """Check ``standing``: one rule table or a non-empty list of them; each says ``cannot`` or ``may`` (a registered
    standing rule or permission, with exactly its parameters), ``modify`` (a card stat halved or added to, or a yaw
    joint added to) or ``grant`` (a squadron keyword, for a value)."""
    rules = spec if isinstance(spec, list) else [spec]
    if not rules or not all(isinstance(r, dict) for r in rules):
        raise c.err(f"standing must be a table or a non-empty list of tables, got {spec!r}", "standing")
    for i, rule in enumerate(rules):
        f = f"standing[{i}]" if isinstance(spec, list) else "standing"
        heads = [k for k in STANDING_HEADS if k in rule]
        if len(heads) != 1:
            raise c.err(f"a standing rule has exactly one of {list(STANDING_HEADS)}", f)
        (head,) = heads
        if head in _NAMED_RULES:
            _named_rule(c, rule, head, f)
        else:
            c.keys(rule, f, {head})
            (_modify if head == "modify" else _grant)(c, rule[head], f"{f}.{head}")
    return tuple(freeze(r) for r in rules)


_NAMED_RULES = {"cannot": STANDING, "may": PERMISSIONS}


def _named_rule(c: _Checker, rule: dict, head: str, f: str) -> None:
    name, known = rule[head], _NAMED_RULES[head]
    if not isinstance(name, str) or name not in known:
        raise c.err(f"unknown standing rule {name!r}; rules are {sorted(known)}", f"{f}.{head}")
    c.keys(rule, f, {head, *known[name]})
    for key in known[name]:
        _standing_param(c, key, rule[key], f"{f}.{key}")


def _standing_param(c: _Checker, key: str, value: Any, f: str) -> None:
    if key in STANDING_VALUES:
        c.param(ParamType.VALUE, value, f, c.own)
        return
    if key not in _STANDING_PARAMS:
        raise c.err(f"a standing rule has parameter {key!r}, which the compiler cannot check", f)
    expected, ok = _STANDING_PARAMS[key]
    if not ok(value):
        raise c.err(f"{key} must be {expected}, got {value!r}", f)


# Standing rule parameters that are values (``ParamType.VALUE``); they read the names the entry's kind binds.
STANDING_VALUES = frozenset({"count"})
# Standing rule parameter name -> (what it must be, its check). Values come from their sources: the range bands
# conditions use and the icon names dice faces count.
_STANDING_PARAMS: dict[str, tuple[str, Any]] = {
    "max": ("an integer", lambda v: isinstance(v, int) and not isinstance(v, bool)),
    "distance": ("a distance band, counted from 1", lambda v: isinstance(v, int) and not isinstance(v, bool) and v > 0),
    "range": (f"a range band, one of {list(RANGE_BANDS)}", lambda v: isinstance(v, str) and v in RANGE_BANDS),
    "icon": (f"a die icon, one of {list(ICON_NAMES)}", lambda v: isinstance(v, str) and v in ICON_NAMES),
}


def _modify(c: _Checker, m: Any, f: str) -> None:
    if not isinstance(m, dict):
        raise c.err(f"modify must be a table, got {m!r}", f)
    if "yaw" in m:
        c.keys(m, f, {"yaw", "add"})
        if m["yaw"] not in YAW_JOINTS:
            raise c.err(f"unknown yaw joint {m['yaw']!r}; joints are {list(YAW_JOINTS)}", f"{f}.yaw")
    else:
        if len({"half", "add"} & set(m)) != 1:
            raise c.err("modify of a stat has exactly one of 'half' or 'add'", f)
        c.keys(m, f, {"stat", *({"half", "add"} & set(m))})
        if m["stat"] not in STATS:
            raise c.err(f"unknown card stat {m['stat']!r}; stats are {list(STATS)}", f"{f}.stat")
        if "half" in m and m["half"] not in ROUNDINGS:
            raise c.err(f"half rounds {list(ROUNDINGS)}, got {m['half']!r}", f"{f}.half")
    if "add" in m:
        c.static(check_param, ParamType.INT, m["add"], f"{f}.add")


def _grant(c: _Checker, m: Any, f: str) -> None:
    if TO_OWN not in c.own:
        raise c.err("only an entry that belongs to a squadron can grant a keyword", f)
    if not isinstance(m, dict):
        raise c.err(f"grant must be a table, got {m!r}", f)
    c.keys(m, f, {"keyword", "value", "to"}, frozenset({"max"}))
    if not isinstance(m["keyword"], str) or m["keyword"] not in squadron_keywords():
        raise c.err(f"unknown keyword {m['keyword']!r}", f"{f}.keyword")
    if m["to"] not in GRANT_TARGETS:
        raise c.err(f"to must be one of {list(GRANT_TARGETS)}, got {m['to']!r}", f"{f}.to")
    c.param(ParamType.VALUE, m["value"], f"{f}.value", c.own)
    if "max" in m:
        _standing_param(c, "max", m["max"], f"{f}.max")


def compile_entry(kind: str, name: str, body: Any, file: str | None) -> EntryTemplate:
    c = _Checker(file, f"{kind}.{name}")
    if kind not in ENTRY_KINDS:
        raise c.err(f"unknown entry kind {kind!r}; kinds are {sorted(ENTRY_KINDS)}", None)
    c.own = frozenset(ENTRY_KINDS[kind])
    if not isinstance(body, dict):
        raise c.err(f"an entry is a table, got {body!r}", None)
    allowed = COMMAND_ENTRY_KEYS if kind == "command" else ENTRY_KEYS
    for key in body:
        if key not in allowed:
            raise c.err(f"unknown key {key!r} for a {kind} entry", key)
    if "python" in body:  # the escape hatch (spec 12.1) is a later task
        raise c.err("python entries are not supported yet", "python")
    when = _when(c, body)
    c.when = () if when is None else (when,) if isinstance(when, str) else when
    if when is None and "standing" not in body:
        raise c.err("an entry needs 'when' (or 'standing')", "when")
    optional = body.get("optional", OPTIONAL_DEFAULT.get(kind, False))
    if not isinstance(optional, bool):
        raise c.err(f"optional must be true or false, got {optional!r}", "optional")
    limit, summary = (_optional_str(c, body, k) for k in ("limit", "summary"))
    if limit is not None and limit not in LIMITS:
        raise c.err(f"unknown limit {limit!r}; limits are {sorted(LIMITS)}", "limit")
    standing = _standing(c, body["standing"]) if "standing" in body else None
    order = body.get("order", EntryTemplate.order)
    c.static(check_param, ParamType.INT, order, "order")

    # Names every one of the entry's moments binds, and those its kind binds itself.
    context = (frozenset.intersection(*(MOMENTS[m].context for m in c.when)) if c.when else frozenset()) | c.own
    condition = c.condition(body["if"], "if", context) if "if" in body else None
    cost, bound = c.steps(body.get("cost", []), "cost", context, frozenset())
    steps = c.steps(body.get("steps", []), "steps", context, bound)[0]  # names chosen while paying carry on
    halves = {k: c.steps(body.get(k, []), k, context, frozenset())[0] for k in COMMAND_KEYS}
    return EntryTemplate(
        id=c.entry, kind=kind, when=when, condition=condition, optional=optional, cost=cost, steps=steps,
        dial=halves["dial"], token=halves["token"], then=halves["then"], limit=limit, python=None,
        summary=summary, standing=standing, order=order,
    )


def compile_ruleset(raw: RawRuleset) -> CompiledRuleset:
    for name in raw.flow:
        if name not in FLOW_MODULES:
            raise RulesetError(f"unknown flow module {name!r}", entry=name, field="flow")
    entries = {}
    for kind in sorted(raw.rules):
        table = raw.rules[kind]
        if not isinstance(table, dict):
            raise RulesetError(f"[{kind}] must be a table of entries", entry=kind)
        for name in sorted(table):
            entry_id = f"{kind}.{name}"
            entries[entry_id] = compile_entry(kind, name, table[name], raw.sources.get(entry_id))
    return CompiledRuleset(
        raw=raw, entries=MappingProxyType(dict(sorted(entries.items()))), flow=raw.flow, rules=game_rules(raw),
        dice=dice_spec(raw), deck=damage_deck_spec(raw), scoring=scoring_spec(raw),
    )


# Compiled rulesets by content and identity (id, ref, chain, sources), so an overlay that changes nothing
# still gets its own raw. The key also holds the flow, the python dirs and every registered
# name, so a registry change in a test cannot hand back a stale compile; ``clear_cache`` empties it
# (the tests' ``scratch_registry`` fixture calls it on entry and exit).
_CACHE: dict[tuple, CompiledRuleset] = {}


def clear_cache() -> None:
    _CACHE.clear()


def load_ruleset(ref: Any, *, features: Mapping[str, bool] | None = None, **kw: Any) -> CompiledRuleset:
    """Load ``ref`` (see ``load_raw_ruleset``) and compile it, reusing an earlier compile of the same content."""
    raw = load_raw_ruleset(ref, features=features, **kw)
    names = tuple(tuple(sorted(reg)) for _, reg in sorted(ALL.items()))
    key = (raw.id, raw.ref, raw.chain, raw.content_hash, raw.flow, raw.python_dirs, tuple(raw.sources.items()),
           raw.features, names)
    if key not in _CACHE:
        _CACHE[key] = compile_ruleset(raw)
    return _CACHE[key]
