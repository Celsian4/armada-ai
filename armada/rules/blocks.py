"""Slice-1 blocks (spec 12.2) and ``RunBlocks``, the step that runs them (attack state: ``armada.rules.attack``).

A compiled entry holds step lists of ``BlockCall``s. ``RunBlocks(entry_id, seq, pc, bindings)`` runs the call
at position ``pc`` of the list that the path ``seq`` names in the entry's template (``"steps"``,
``"then[0].menu[2].do"``, ``"steps[1].do"``; see ``resolve_seq``), one block per step. A block that finishes
pushes the rest of the list (``pc + 1``) beneath its own follow-up steps; a block that asks returns its
Decision or Chance, and its answer pushes the rest with any name it saved added to the bindings. A ``choose``
with nothing to choose asks nothing and skips the rest of its list (no decision is ever empty).

Blocks are stateless classes registered with ``@block``. Each may implement ``ask`` (pure: a Decision or
Chance, or None), ``do`` (when ``ask`` gave None) and ``answer``; ``do`` and ``answer`` change state and return
an ``Outcome`` naming new bindings, follow-up steps and whether to run the same block again.

Attack blocks replace the frozen ``AttackState`` in ``g.bindings["attack"]`` (``armada.rules.attack``, re-exported
here with ``dice_samplers``). Command points live in ``g.bindings[("points", pool)]`` and added yaw in
``g.bindings[("added_yaw", ship_uid)]``; the flow clears both when the activation ends.
"""

from __future__ import annotations

import re
from collections.abc import Hashable, Mapping
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, Any

from armada.engine.steps import Decision, Option, RunResult, Step
from armada.rules import checks, registry
from armada.rules.attack import (  # noqa: F401  (AttackState, DealCards, dice_samplers re-exported)
    ATTACK, FACEDOWN, FACEUP, AttackState, Bindings, DealCards, RollDie, attack_state, dice_samplers,
    remove_die_to_roll, set_attack,
)
from armada.rules.compiler import STEP_KEYS, BlockCall, EntryTemplate, Table, thaw
from armada.rules.conditions import _ship, _subject, _unit, eval_condition, eval_value
from armada.rules.registry import ParamType, block
from armada.rules.windows import DONE, OpenMoment

if TYPE_CHECKING:
    from armada.engine.game import EngineContext
    from armada.engine.state import GameState, ShipState

BLOCK_CHOICE = registry.decision_kind("block_choice")
REDIRECT_AMOUNT = registry.decision_kind("redirect_amount")
SPEND_POINTS = registry.decision_kind("spend_points")
CHANGE_SPEED = registry.decision_kind("change_speed")
REROLL_DICE = registry.decision_kind("reroll_dice")

DISCARDED = "discarded"  # a defense token state
SPEED_CHANGED = "ship.speed_changed"  # moment: the ship's speed dial changed value
NO_REVEAL = "no_reveal"  # g.bindings key head: the ship reveals no dial this activation (see ``no_reveal``)


def no_reveal(uid: int) -> tuple[str, int]:
    """The ``g.bindings`` key set when ship ``uid`` reveals no dial this activation (its dial was discarded); the
    activation flow skips the reveal and clears the key when the activation ends."""
    return (NO_REVEAL, uid)


# ---- running blocks ----

_HEAD = re.compile(r"[a-z_]+")
_SEG = re.compile(r"\[(\d+)\]|\.([a-z_]+)")


def resolve_seq(template: EntryTemplate, seq: str) -> tuple[BlockCall, ...]:
    """The block list at ``seq`` in ``template``: a step key, then ``[i]`` and ``.name`` segments."""
    head = _HEAD.match(seq)
    if head is None or head.group() not in STEP_KEYS:
        raise ValueError(f"{template.id}: bad block path {seq!r}")
    node: Any = getattr(template, head.group())
    pos = head.end()
    while pos < len(seq):
        m = _SEG.match(seq, pos)
        if m is None:
            raise ValueError(f"{template.id}: bad block path {seq!r}")
        pos = m.end()
        if m.group(1) is not None and type(node) is tuple and int(m.group(1)) < len(node):
            node = node[int(m.group(1))]
        elif m.group(2) is not None and isinstance(node, (BlockCall, Table)):
            node = (node.args if isinstance(node, BlockCall) else node).get(m.group(2))
        else:
            raise ValueError(f"{template.id}: no {m.group()!r} in block path {seq!r}")
    if type(node) is not tuple or not all(isinstance(c, BlockCall) for c in node):
        raise ValueError(f"{template.id}: {seq!r} is not a list of blocks")
    return node


def bind(bindings: Bindings, names: Bindings | Mapping[str, Hashable]) -> Bindings:
    return tuple(sorted({**dict(bindings), **dict(names)}.items()))


def holds(condition: Any, g: GameState, ctx: EngineContext, env: Mapping[str, Any]) -> bool:
    """Evaluate a compiled (frozen) condition."""
    return eval_condition(thaw(condition), g, ctx, env)


def value(spec: Any, g: GameState, ctx: EngineContext, env: Mapping[str, Any]) -> int:
    """Evaluate a compiled (frozen) value."""
    return eval_value(thaw(spec), g, ctx, env)


@dataclass(frozen=True)
class Outcome:
    names: Bindings = ()  # names bound for the rest of the list
    steps: tuple[Step, ...] = ()  # run before the rest of the list
    repeat: bool = False  # run the same block again (after ``steps``) instead of going on
    stop: bool = False  # skip the rest of this block list (and the steps a cost would lead to)


class BlockImpl:
    """Base of registered blocks. Stateless: everything comes in as arguments."""

    def ask(self, r: RunBlocks, g: GameState, ctx: EngineContext, args: Table, env: dict) -> RunResult:
        return None

    def do(self, r: RunBlocks, g: GameState, ctx: EngineContext, args: Table, env: dict) -> Outcome:
        return Outcome()

    def answer(self, r: RunBlocks, g: GameState, ctx: EngineContext, args: Table, env: dict,
               payload: Hashable) -> Outcome:
        raise NotImplementedError(f"{type(self).__name__} asks nothing")


@dataclass(frozen=True)
class RunBlocks(Step):
    entry_id: str
    seq: str  # path of a block list in the entry's template
    pc: int
    bindings: Bindings  # sorted by name

    @property
    def here(self) -> str:
        """The path of the block this step runs, for nested lists such as ``f"{here}.then"``."""
        return f"{self.seq}[{self.pc}]"

    def _calls(self, ctx: EngineContext) -> tuple[BlockCall, ...]:
        return resolve_seq(ctx.ruleset.entries[self.entry_id], self.seq)

    def _next(self, n: int, bindings: Bindings) -> Step | None:
        if self.pc + 1 < n:
            return replace(self, pc=self.pc + 1, bindings=bindings)
        if self.seq == "cost":  # names chosen while paying carry on into the steps
            return RunBlocks(self.entry_id, "steps", 0, bindings)
        return None

    def _follow(self, g: GameState, n: int, out: Outcome) -> None:
        after = None if out.stop else self if out.repeat else self._next(n, bind(self.bindings, out.names))
        if after is not None:
            g.stack.append(after)
        g.stack.extend(reversed(out.steps))

    def run(self, g: GameState, ctx: EngineContext) -> RunResult:
        calls = self._calls(ctx)
        if self.pc >= len(calls):
            nxt = self._next(self.pc, self.bindings)
            if nxt is not None:
                g.stack.append(nxt)
            return None
        call = calls[self.pc]
        impl = registry.BLOCKS[call.name].cls()
        env = dict(self.bindings)
        asked = impl.ask(self, g, ctx, call.args, env)
        if asked is not None:
            return asked
        self._follow(g, len(calls), impl.do(self, g, ctx, call.args, env))
        return None

    def answer(self, g: GameState, ctx: EngineContext, payload: Hashable) -> None:
        calls = self._calls(ctx)
        call = calls[self.pc]
        impl = registry.BLOCKS[call.name].cls()
        self._follow(g, len(calls), impl.answer(self, g, ctx, call.args, dict(self.bindings), payload))


def run_deferred(g: GameState, ctx: EngineContext, moment: str, bindings: Bindings = ()) -> tuple[Step, ...]:
    """The steps ``at`` deferred to ``moment`` in this attack, in the order deferred; they are removed.

    Each runs with the names saved when it was deferred, updated by the moment's own ``bindings``.
    The attack flow calls this at each attack moment and pushes the steps (first one on top).
    """
    a = g.bindings.get(ATTACK)
    if a is None:
        return ()
    due = tuple(d for d in a.deferred if d[0] == moment)
    if due:
        set_attack(g, replace(a, deferred=tuple(d for d in a.deferred if d[0] != moment)))
    return tuple(RunBlocks(entry_id, seq, 0, bind(saved, bindings)) for _, entry_id, seq, saved in due)




# ---- shared lookups ----

def _player(g: GameState, who: str, env: Mapping[str, Any]) -> int:
    """A ``who`` role: ``owner`` is the owner binding; ``opponent`` is the other player; the others name a ship or
    squadron (``own``: the squadron whose keyword it is) and mean its owner."""
    if who == "owner":
        return env["owner"]
    if who == registry.OPPONENT:
        others = [p.index for p in g.players if p.index != env["owner"]]
        if len(others) != 1:
            raise ValueError(f"'opponent' needs exactly one other player, not {len(others)}")
        return others[0]
    if who in ("attacker", "defender", "ship", "own"):
        return _unit(g, env[who]).owner
    raise ValueError(f"unknown role {who!r}")


def _adjacent(zones: tuple[str, ...], zone: str) -> tuple[str, ...]:
    i = zones.index(zone)
    near = {zones[(i - 1) % len(zones)], zones[(i + 1) % len(zones)]} - {zone}
    return tuple(z for z in zones if z in near)


def _max_shields(ctx: EngineContext, ship: ShipState) -> Mapping[str, int]:
    return ctx.cards[ship.card_id].shields


def _card_options(ship: ShipState) -> tuple[Option, ...]:
    return (tuple(Option((FACEUP, i, c), c) for i, c in enumerate(ship.faceup))
            + tuple(Option((FACEDOWN, i), "face-down card") for i in range(len(ship.facedown))))


def _zones(zones: tuple[str, ...]) -> tuple[Option, ...]:
    return tuple(Option(z, z) for z in zones)


def _attack_dice(g: GameState, ctx: EngineContext, env: dict) -> tuple[Option, ...]:
    a = attack_state(g)
    return tuple(Option(i, f"{c} {f}") for i, (c, f) in enumerate(a.pool)
                 if i not in a.locked and i not in a.spent_dice)


def _colors_in_pool(g: GameState, ctx: EngineContext, env: dict) -> tuple[Option, ...]:
    colors = {c for c, _ in attack_state(g).pool}
    return tuple(Option(c, c) for c in ctx.ruleset.dice.dice if c in colors)


# What ``choose`` can choose (``registry.CHOICES``): (g, ctx, env) -> options in canonical order, with the
# context names each reads, so the compiler can check a choose where it is written.
# The names a ``choose`` is written with, which are also the prompt of the decision it asks.
ATTACK_DIE, COLOR_IN_POOL, DAMAGE_CARD, JOINT = "attack_die", "color_in_pool", "damage_card", "joint"
HULL_ZONE, ADJACENT_HULL_ZONE = "hull_zone", "adjacent_hull_zone"
# What the damage cards' own choices ask (the prompts of their ``block_choice`` decisions).
REMOVE_DIE_TO_ROLL, LOSE_MOST_SHIELDED_ZONE = "remove_die_to_roll", "lose_most_shielded_zone"
registry.choice(ATTACK_DIE, frozenset({"pool"}))(_attack_dice)
registry.choice(COLOR_IN_POOL, frozenset({"pool"}))(_colors_in_pool)


@registry.choice(HULL_ZONE)
def _hull_zones(g: GameState, ctx: EngineContext, env: dict) -> tuple[Option, ...]:
    return _zones(ctx.ruleset.rules.hull_zones)


@registry.choice(ADJACENT_HULL_ZONE, frozenset({"defending_zone"}))
def _adjacent_zones(g: GameState, ctx: EngineContext, env: dict) -> tuple[Option, ...]:
    return _zones(_adjacent(ctx.ruleset.rules.hull_zones, env["defending_zone"]))


@registry.choice(DAMAGE_CARD, frozenset({registry.SUBJECT}))
def _damage_cards(g: GameState, ctx: EngineContext, env: dict) -> tuple[Option, ...]:
    return _card_options(_subject(g, env))


@registry.choice(JOINT, frozenset({registry.SUBJECT}))
def _joints(g: GameState, ctx: EngineContext, env: dict) -> tuple[Option, ...]:
    return tuple(Option(i, f"joint {i + 1}") for i in range(_subject(g, env).speed))


# Damage card choices (the ship is the card's ship).

COMM_NOISE_SPEED, COMM_NOISE_DIAL = "speed", "dial"  # Comm Noise's two effects
CREW_PANIC_DAMAGE, CREW_PANIC_DISCARD = "damage", "discard_dial"  # Crew Panic's two effects


@registry.choice("comm_noise", frozenset({registry.SUBJECT}))
def _comm_noise(g: GameState, ctx: EngineContext, env: dict) -> tuple[Option, ...]:
    """Lower the ship's speed (if above the ruleset's minimum), or change its next unrevealed dial (if it has one)."""
    s = _subject(g, env)
    options = []
    if s.speed > ctx.ruleset.rules.min_speed:
        options.append(Option(COMM_NOISE_SPEED, "reduce speed"))
    if s.dials:
        options.append(Option(COMM_NOISE_DIAL, "change top dial"))
    return tuple(options)


@registry.choice("crew_panic", frozenset({registry.SUBJECT}))
def _crew_panic(g: GameState, ctx: EngineContext, env: dict) -> tuple[Option, ...]:
    """Suffer damage, or discard the dial about to be revealed (if it has one); nothing once a dial was discarded
    this activation, as no dial will be revealed."""
    s = _subject(g, env)
    if g.bindings.get(no_reveal(s.uid)):
        return ()
    return (Option(CREW_PANIC_DAMAGE, "suffer damage"),) + ((Option(CREW_PANIC_DISCARD, "discard the dial"),)
                                                            if s.dials else ())


@registry.choice("command")
def _commands(g: GameState, ctx: EngineContext, env: dict) -> tuple[Option, ...]:
    """Every command a dial can show, whatever any dial shows now."""
    return tuple(Option(c, c) for c in ctx.ruleset.rules.commands)


@registry.choice("own_defense_token", frozenset({registry.SUBJECT}))
def _own_tokens(g: GameState, ctx: EngineContext, env: dict) -> tuple[Option, ...]:
    return tuple(Option(i, f"{t} ({state})") for i, (t, state) in enumerate(_subject(g, env).tokens)
                 if state != DISCARDED)


@registry.choice("shielded_hull_zone", frozenset({registry.SUBJECT}))
def _shielded_zones(g: GameState, ctx: EngineContext, env: dict) -> tuple[Option, ...]:
    s = _subject(g, env)
    return _zones(tuple(z for z in ctx.ruleset.rules.hull_zones if s.shields[z] > 0))


# ---- control blocks (compiled specially by the compiler; schemas listed for completeness) ----

# The payload of declining an optional choose.
CHOOSE_NONE: Hashable = ("none",)


@block("choose", {"choose": ParamType.STR, "who": ParamType.NAME, "save_as": ParamType.STR,
                  "exclude": ParamType.NAME, "optional": ParamType.BOOL}, frozenset())
class Choose(BlockImpl):
    """Ask ``who`` to choose one of ``choose`` and save it; with nothing to choose, skip the rest of the list.

    ``exclude`` (optional) names an earlier choice that is not offered again, such as a die already affected.
    ``optional = true`` also offers ``CHOOSE_NONE``: declining skips the rest of the list, like nothing to choose,
    so steps that follow the choice (such as discarding the evade token) run only if something was chosen.
    """

    def _options(self, r, g, ctx, args, env) -> tuple[Option, ...]:
        options = registry.CHOICES[args.get("choose")].fn(g, ctx, env)  # the compiler checked the name
        exclude = args.get("exclude")
        return options if exclude is None else tuple(o for o in options if o.payload != env[exclude])

    def ask(self, r, g, ctx, args, env):
        options = self._options(r, g, ctx, args, env)
        if not options:
            return None
        if args.get("optional"):
            options += (Option(CHOOSE_NONE, "none"),)
        return Decision(_player(g, args.get("who"), env), BLOCK_CHOICE, args.get("choose"), options,
                        context=r.bindings)

    def do(self, r, g, ctx, args, env):
        return Outcome(stop=True)  # ``ask`` found nothing to choose

    def answer(self, r, g, ctx, args, env, payload):
        if payload == CHOOSE_NONE and args.get("optional"):
            return Outcome(stop=True)
        return Outcome(names=((args.get("save_as"), payload),))


@block("if", {"if": ParamType.CONDITION, "then": ParamType.STEPS, "else": ParamType.STEPS}, frozenset())
class If(BlockImpl):
    def do(self, r, g, ctx, args, env):
        branch = "then" if holds(args.get("if"), g, ctx, env) else "else"
        return Outcome(steps=(RunBlocks(r.entry_id, f"{r.here}.{branch}", 0, r.bindings),))


@block("group", {"group": ParamType.STEPS}, frozenset())
class Group(BlockImpl):
    """Run ``group`` as a list of its own, like a branch of ``if``: a declined or empty ``choose`` in it ends only
    the group, and the list it is in goes on. Names saved inside stay inside. (Compiled as an ordinary block.)"""

    def do(self, r, g, ctx, args, env):
        return Outcome(steps=(RunBlocks(r.entry_id, f"{r.here}.group", 0, r.bindings),))


@block("at", {"at": ParamType.STR, "do": ParamType.STEPS}, frozenset())
class At(BlockImpl):
    """Defer ``do`` to a later moment of the current attack (slice 1 has attack scope only)."""

    def do(self, r, g, ctx, args, env):
        moment = args.get("at")
        a = g.bindings.get(ATTACK)
        if a is None or not registry.in_attack(moment):
            raise ValueError(f"{r.entry_id}: 'at' {moment!r} defers within an attack; no attack is in progress "
                             "or the moment is not an attack moment")
        set_attack(g, replace(a, deferred=a.deferred + ((moment, r.entry_id, f"{r.here}.do", r.bindings),)))
        return Outcome()


# ---- ship blocks ----

@block("change_speed", {"by": ParamType.INT}, frozenset({"ship"}))
class ChangeSpeed(BlockImpl):
    def ask(self, r, g, ctx, args, env):
        s = _ship(g, env["ship"])
        top = max(ctx.cards[s.card_id].speed_chart)
        by = args.get("by")
        speeds = range(max(ctx.ruleset.rules.min_speed, s.speed - by), min(top, s.speed + by) + 1)
        return Decision(s.owner, CHANGE_SPEED, "change_speed", tuple(Option(v, str(v)) for v in speeds),
                        context=r.bindings)

    def answer(self, r, g, ctx, args, env, payload):
        # Opens no ``ship.speed_changed``: the command resolving this block (both halves are one resolution)
        # opens it once, after it resolves, if the speed then differs from before (flow.activation.ResolveCommand).
        _ship(g, env["ship"]).speed = payload
        return Outcome()


def speed_changed(g: GameState, ship_uid: int) -> tuple[Step, ...]:
    """The steps to run after ship ``ship_uid``'s speed dial changed value: its ``ship.speed_changed`` moment."""
    s = _ship(g, ship_uid)
    return (OpenMoment(SPEED_CHANGED, (("owner", s.owner), ("ship", s.uid))),)


@block("reduce_speed", {"by": ParamType.INT}, frozenset({registry.SUBJECT}))
class ReduceSpeed(BlockImpl):
    """Lower the ship's speed by ``by``, not below the ruleset's minimum."""

    def do(self, r, g, ctx, args, env):
        s = _subject(g, env)
        speed = max(ctx.ruleset.rules.min_speed, s.speed - args.get("by"))
        if speed == s.speed:
            return Outcome()
        s.speed = speed
        return Outcome(steps=speed_changed(g, s.uid))


@block("set_top_dial", {"command": ParamType.NAME}, frozenset({registry.SUBJECT}))
class SetTopDial(BlockImpl):
    """Set the ship's next unrevealed dial (the one ``RevealDial`` takes next) to the command bound to ``command``."""

    def do(self, r, g, ctx, args, env):
        s = _subject(g, env)
        if s.dials:
            s.dials[0] = env[args.get("command")]
        return Outcome()


@block("discard_top_dial", {}, frozenset({registry.SUBJECT}))
class DiscardTopDial(BlockImpl):
    """Discard the ship's next unrevealed dial, unseen, and reveal no dial this activation."""

    def do(self, r, g, ctx, args, env):
        s = _subject(g, env)
        if s.dials:
            s.dials.pop(0)
            g.bindings[no_reveal(s.uid)] = True
        return Outcome()


@block("add_yaw", {"by": ParamType.INT}, frozenset({"ship"}))
class AddYaw(BlockImpl):
    """Extra yaw for this activation's maneuver; the maneuver spends it at a joint of its choice."""

    def do(self, r, g, ctx, args, env):
        key = ("added_yaw", env["ship"])
        g.bindings[key] = g.bindings.get(key, 0) + args.get("by")
        return Outcome()


# ---- dice blocks ----

def _color(ctx: EngineContext, name: str, env: Mapping[str, Any]) -> str:
    """A die color given literally, or a name bound to one (such as a ``color_in_pool`` choice)."""
    dice = ctx.ruleset.dice.dice
    color = name if name in dice else env.get(name)
    if color not in dice:
        raise ValueError(f"{name!r} is not a die color or a name bound to one")
    return color


@block("add_dice", {"count": ParamType.VALUE, "color": ParamType.STR}, frozenset({"pool"}))
class AddDice(BlockImpl):
    """Roll dice into the pool; nothing in an attack of a kind that dice cannot be added to."""

    def do(self, r, g, ctx, args, env):
        if not ctx.ruleset.rules.attack_kinds[attack_state(g).kind].add_dice:
            return Outcome()
        color = _color(ctx, args.get("color"), env)
        return Outcome(steps=tuple(RollDie(color) for _ in range(value(args.get("count"), g, ctx, env))))


@block(REMOVE_DIE_TO_ROLL, {}, frozenset({"pool"}))
class RemoveDieToRoll(BlockImpl):
    """Before the roll, the attacker removes one die of a color of their choice from the dice to roll."""

    def ask(self, r, g, ctx, args, env):
        a = attack_state(g)
        if not a.to_roll:
            return None
        options = tuple(Option(c, c) for c in ctx.ruleset.dice.dice if c in a.to_roll)
        return Decision(_unit(g, a.attacker).owner, BLOCK_CHOICE, REMOVE_DIE_TO_ROLL, options, context=r.bindings)

    def answer(self, r, g, ctx, args, env, payload):
        set_attack(g, remove_die_to_roll(attack_state(g), payload))
        return Outcome()


def _unlocked(g: GameState, index: int) -> AttackState:
    a = attack_state(g)
    if index in a.locked:
        raise ValueError(f"die {index} is locked")
    return a


@block("reroll_die", {"die": ParamType.NAME}, frozenset({"pool"}))
class RerollDie(BlockImpl):
    def do(self, r, g, ctx, args, env):
        i = env[args.get("die")]
        return Outcome(steps=(RollDie(_unlocked(g, i).pool[i][0], i),))


@dataclass(frozen=True)
class ChooseRerolls(Step):
    """``player`` chooses up to ``left`` more dice of the pool to reroll, one at a time and none twice, or is done. Then
    all of ``chosen`` (pool indexes) are rolled, with nothing asked in between."""

    player: int
    left: int
    bindings: Bindings
    chosen: tuple[int, ...] = ()

    def run(self, g: GameState, ctx: EngineContext) -> RunResult:
        options = tuple(o for o in _attack_dice(g, ctx, dict(self.bindings)) if o.payload not in self.chosen)
        if self.left <= 0 or not options:
            self._roll(g)
            return None
        return Decision(self.player, REROLL_DICE, "choose a die to reroll", (*options, Option(DONE, "done")),
                        context=(*self.bindings, ("chosen", self.chosen), ("left", self.left)))

    def _roll(self, g: GameState) -> None:
        pool = attack_state(g).pool
        g.stack.extend(RollDie(pool[i][0], i) for i in reversed(self.chosen))

    def answer(self, g: GameState, ctx: EngineContext, payload: Hashable) -> None:
        if payload == DONE:
            self._roll(g)
        else:
            g.stack.append(replace(self, left=self.left - 1, chosen=(*self.chosen, payload)))


@block("reroll_dice", {"count": ParamType.VALUE, "who": ParamType.NAME}, frozenset({"pool"}))
class RerollDice(BlockImpl):
    """``who`` may choose up to ``count`` dice, neither locked nor spent, which are then rerolled."""

    def do(self, r, g, ctx, args, env):
        return Outcome(steps=(ChooseRerolls(_player(g, args.get("who"), env), value(args.get("count"), g, ctx, env),
                                            r.bindings),))


@block("cancel_die", {"die": ParamType.NAME}, frozenset({"pool"}))
class CancelDie(BlockImpl):
    def do(self, r, g, ctx, args, env):
        i = env[args.get("die")]
        a = _unlocked(g, i)
        set_attack(g, replace(a, pool=a.pool[:i] + a.pool[i + 1:], locked=tuple(j - (j > i) for j in a.locked),
                              spent_dice=tuple(j - (j > i) for j in a.spent_dice)))
        return Outcome()


@block("cancel_all_dice", {}, frozenset({"pool"}))
class CancelAllDice(BlockImpl):
    """Empty the attack pool, locked dice included (such as scatter)."""

    def do(self, r, g, ctx, args, env):
        set_attack(g, replace(attack_state(g), pool=(), locked=(), spent_dice=()))
        return Outcome()


@block("prevent_critical", {"effect": ParamType.STR}, frozenset({"defender"}))
class PreventCritical(BlockImpl):
    """The attacker cannot resolve the critical effect ``effect`` in this attack (such as contain)."""

    def do(self, r, g, ctx, args, env):
        a = attack_state(g)
        set_attack(g, replace(a, prevented_criticals=a.prevented_criticals + (args.get("effect"),)))
        return Outcome()


@block("salvo", {"battery": ParamType.STR}, frozenset({"defender"}))
class Salvo(BlockImpl):
    """Once this attack has ended the defender performs a salvo attack with the battery of hull zone ``battery``;
    until then it is not destroyed."""

    def do(self, r, g, ctx, args, env):
        from armada.rules.flow.damage import hold_destruction  # the flow modules import this module

        a = attack_state(g)
        set_attack(g, replace(a, salvo=True, salvo_battery=args.get("battery")))
        hold_destruction(g, a.defender)
        return Outcome()


# ---- damage blocks ----

def _damage(g: GameState) -> AttackState:
    a = attack_state(g)
    if a.damage is None:
        raise ValueError("damage has not been totaled")
    return a


@block("halve_damage", {"round": ParamType.STR}, frozenset({"defender"}))
class HalveDamage(BlockImpl):
    def do(self, r, g, ctx, args, env):
        a = _damage(g)
        set_attack(g, replace(a, damage=eval_value({"half": a.damage, "round": args.get("round")}, g, ctx, env)))
        return Outcome()


@block("redirect_damage", {"to": ParamType.NAME}, frozenset({"defender"}))
class RedirectDamage(BlockImpl):
    """The defender picks how much damage to suffer on the ``to`` zone's shields: up to the damage not yet
    redirected and to that zone's shields less the damage already redirected there."""

    def ask(self, r, g, ctx, args, env):
        a = _damage(g)
        zone = env[args.get("to")]
        d = _ship(g, a.defender)
        remaining = max(0, a.damage - sum(n for _, n in a.redirects))
        shields = max(0, d.shields[zone] - sum(n for z, n in a.redirects if z == zone))
        options = tuple(Option(n, str(n)) for n in range(min(remaining, shields) + 1))
        return Decision(d.owner, REDIRECT_AMOUNT, f"redirect to {zone}", options, context=r.bindings)

    def answer(self, r, g, ctx, args, env, payload):
        if payload:
            a = attack_state(g)
            set_attack(g, replace(a, redirects=a.redirects + ((env[args.get("to")], payload),)))
        return Outcome()


# Damage goes through the ruleset's damage flow module (shields, cards, destruction), reached by slot.

@block("suffer_damage", {"zone": ParamType.NAME, "amount": ParamType.VALUE}, frozenset({registry.SUBJECT}))
class SufferDamage(BlockImpl):
    def do(self, r, g, ctx, args, env):
        step = registry.enter(ctx, "damage", ship=_subject(g, env).uid, amount=value(args.get("amount"), g, ctx, env),
                              zone=env[args.get("zone")])
        return Outcome(steps=(step,))


@block("deal_damage_card", {"faceup": ParamType.BOOL, "count": ParamType.INT}, frozenset({registry.SUBJECT}))
class DealDamageCard(BlockImpl):
    def do(self, r, g, ctx, args, env):
        count = args.get("count")
        step = registry.enter(ctx, "damage", ship=_subject(g, env).uid, amount=count,
                              faceup=count if args.get("faceup") else 0)
        return Outcome(steps=(step,))


@block("discard_spent_token", {"type": ParamType.STR}, frozenset({"defender"}))
class DiscardSpentToken(BlockImpl):
    """Discard the defender's token of ``type`` spent in this attack (such as evade against a larger attacker)."""

    def do(self, r, g, ctx, args, env):
        d = _unit(g, attack_state(g).defender)
        for i in attack_state(g).spent_tokens:
            if d.tokens[i][0] == args.get("type"):
                d.tokens[i] = (d.tokens[i][0], DISCARDED)
        return Outcome()


@block("discard_defense_token", {"token": ParamType.NAME}, frozenset({registry.SUBJECT}))
class DiscardDefenseToken(BlockImpl):
    """Discard the ship's defense token at the index bound to ``token`` (an ``own_defense_token`` choice)."""

    def do(self, r, g, ctx, args, env):
        s = _subject(g, env)
        i = env[args.get("token")]
        s.tokens[i] = (s.tokens[i][0], DISCARDED)
        return Outcome()


@block("discard_command_tokens", {}, frozenset({registry.SUBJECT}))
class DiscardCommandTokens(BlockImpl):
    def do(self, r, g, ctx, args, env):
        _subject(g, env).command_tokens.clear()
        return Outcome()


@block("discard_damage_card", {}, frozenset({registry.SUBJECT}))
class DiscardDamageCard(BlockImpl):
    def ask(self, r, g, ctx, args, env):
        s = _subject(g, env)
        options = _card_options(s)
        return Decision(s.owner, BLOCK_CHOICE, "discard_damage_card", options, context=r.bindings) if options else None

    def answer(self, r, g, ctx, args, env, payload):
        s = _subject(g, env)
        deck = g.decks[g.deck_of_player[s.owner]]
        if payload[0] == "faceup":
            deck.discard_faceup.append(s.faceup.pop(payload[1]))
        else:
            deck.discard_facedown.append(s.facedown.pop(payload[1]))
        return Outcome()


# ---- points ----

@block("gain_points", {"pool": ParamType.STR, "amount": ParamType.VALUE}, frozenset({"ship"}))
class GainPoints(BlockImpl):
    def do(self, r, g, ctx, args, env):
        key = ("points", args.get("pool"))
        g.bindings[key] = g.bindings.get(key, 0) + value(args.get("amount"), g, ctx, env)
        return Outcome()


def _menu_payload(item: Table) -> tuple[int, str]:
    return item.get("cost"), "+".join(c.name for c in item.get("do"))


@block("spend_points", {"pool": ParamType.STR, "menu": ParamType.MENU}, frozenset({"ship"}))
class SpendPoints(BlockImpl):
    """Offer the affordable menu items and done; an item costs its points, runs, then the menu is offered again."""

    def _affordable(self, g: GameState, args: Table) -> list[tuple[int, Table]]:
        points = g.bindings.get(("points", args.get("pool")), 0)
        return [(i, item) for i, item in enumerate(args.get("menu")) if item.get("cost") <= points]

    def ask(self, r, g, ctx, args, env):
        items = self._affordable(g, args)
        if not items:
            return None
        options = tuple(Option(_menu_payload(item), f"{_menu_payload(item)[1]} ({item.get('cost')})")
                        for _, item in items) + (Option(DONE, "done"),)
        return Decision(_ship(g, env["ship"]).owner, SPEND_POINTS, args.get("pool"), options, context=r.bindings)

    def answer(self, r, g, ctx, args, env, payload):
        if payload == DONE:
            return Outcome()
        i, item = next((i, item) for i, item in self._affordable(g, args) if _menu_payload(item) == payload)
        key = ("points", args.get("pool"))
        g.bindings[key] -= item.get("cost")
        return Outcome(steps=(RunBlocks(r.entry_id, f"{r.here}.menu[{i}].do", 0, r.bindings),), repeat=True)


# ---- shields ----

def _below_max(ctx: EngineContext, s: ShipState, zones: tuple[str, ...]) -> tuple[str, ...]:
    top = _max_shields(ctx, s)
    return tuple(z for z in zones if s.shields[z] < top[z])


def _shield_targets(g: GameState, ctx: EngineContext, s: ShipState, source: str) -> tuple[str, ...]:
    """The zones adjacent to ``source`` that may take a moved shield: below their maximum, and allowed by the
    ship's standing rules."""
    tos = _below_max(ctx, s, _adjacent(ctx.ruleset.rules.hull_zones, source))
    return tuple(z for z in tos if checks.may_move_shield_to(g, ctx, s, z))


@block("move_shield", {}, frozenset({"ship"}))
class MoveShield(BlockImpl):
    """Move 1 shield from a zone to an adjacent zone not at its maximum (and allowed by the ship's standing rules):
    choose from, then to."""

    def ask(self, r, g, ctx, args, env):
        s = _ship(g, env["ship"])
        zones = ctx.ruleset.rules.hull_zones
        froms = tuple(z for z in zones if s.shields[z] > 0 and _shield_targets(g, ctx, s, z))
        if not froms:
            return None
        return Decision(s.owner, BLOCK_CHOICE, "move_shield from", _zones(froms), context=r.bindings)

    def answer(self, r, g, ctx, args, env, payload):
        return Outcome(steps=(MoveShieldTo(env["ship"], payload),))


@dataclass(frozen=True)
class MoveShieldTo(Step):
    ship: int
    source: str

    def run(self, g: GameState, ctx: EngineContext) -> RunResult:
        s = _ship(g, self.ship)
        tos = _shield_targets(g, ctx, s, self.source)
        return Decision(s.owner, BLOCK_CHOICE, "move_shield to", _zones(tos), context=(("from", self.source),))

    def answer(self, g: GameState, ctx: EngineContext, payload: Hashable) -> None:
        s = _ship(g, self.ship)
        s.shields[self.source] -= 1
        s.shields[payload] += 1


@block("recover_shield", {}, frozenset({"ship"}))
class RecoverShield(BlockImpl):
    def ask(self, r, g, ctx, args, env):
        s = _ship(g, env["ship"])
        if not checks.may_recover_shields(g, ctx, s):
            return None
        zones = tuple(z for z in _below_max(ctx, s, ctx.ruleset.rules.hull_zones)
                      if checks.may_recover_shields(g, ctx, s, z))
        return Decision(s.owner, BLOCK_CHOICE, "recover_shield", _zones(zones), context=r.bindings) if zones else None

    def answer(self, r, g, ctx, args, env, payload):
        _ship(g, env["ship"]).shields[payload] += 1
        return Outcome()


@block("lose_shields", {"zone": ParamType.NAME, "amount": ParamType.INT}, frozenset({registry.SUBJECT}))
class LoseShields(BlockImpl):
    """The zone bound to ``zone`` loses ``amount`` shields (not below 0)."""

    def do(self, r, g, ctx, args, env):
        s = _subject(g, env)
        zone = env[args.get("zone")]
        s.shields[zone] = max(0, s.shields[zone] - args.get("amount"))
        return Outcome()


@block(LOSE_MOST_SHIELDED_ZONE, {}, frozenset({registry.SUBJECT}))
class LoseMostShieldedZone(BlockImpl):
    """The zone with the most shields loses them all; the ship's owner picks among tied zones. With no shields
    left anywhere nothing happens."""

    def _most(self, g: GameState, ctx: EngineContext, s: ShipState) -> tuple[str, ...]:
        top = max(s.shields.values(), default=0)
        return tuple(z for z in ctx.ruleset.rules.hull_zones if top > 0 and s.shields[z] == top)

    def ask(self, r, g, ctx, args, env):
        s = _subject(g, env)
        zones = self._most(g, ctx, s)
        if len(zones) < 2:
            return None
        return Decision(s.owner, BLOCK_CHOICE, LOSE_MOST_SHIELDED_ZONE, _zones(zones), context=r.bindings)

    def do(self, r, g, ctx, args, env):
        s = _subject(g, env)
        for z in self._most(g, ctx, s):  # one zone at most
            s.shields[z] = 0
        return Outcome()

    def answer(self, r, g, ctx, args, env, payload):
        _subject(g, env).shields[payload] = 0
        return Outcome()
