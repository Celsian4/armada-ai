"""attack.ship_vs_ship: a ship's attacks against ships, from up to ``attacks_per_activation`` different hull zones
(spec 8.3, 12.7; RRG Attack, Defense Tokens, Dice Icons).

Each attack: the attacker picks a hull zone with a legal target (or no more attacks), a target ship and its
defending hull zone. A target is legal when the defending zone is in the attacking zone's arc, at an attack range
no farther than the zone's battery dice reach, and line of sight is not blocked (obstructed marks the attack).
Then the attack's moments open in spec 12.7 order, each first running the steps deferred to it (``at``):

declared; before_roll (the zone's dice usable at that range are gathered in ``to_roll``; an entry may remove
some); remove an obstructed die; roll what is left as one chance event (none left: no attack); dice_rolled;
resolve_attack_effects (commands such as concentrate fire), then spend accuracy icons, each locking one defender
token; spend_defense_tokens, then the defender spends tokens (a token's entry runs its blocks); resolve_damage,
after the attacker picks a critical effect; the damage is totaled; damage_totaled; apply_damage, then the damage
is suffered (redirected shields first, then the damage module); end.

The attack lives in ``g.bindings["attack"]`` while it runs; ``EndAttack`` removes it and clears the
``once_per_attack`` limits. An attack with no dice left, or on a defender that is destroyed, drops its
remaining steps down to ``EndAttack``.

A defender that spent a salvo token then performs a ``SalvoAttack``: the same steps again, from its own battery
against the hull zone that attacked it, at the first attack's range and obstruction. Its destruction waits for that.
"""

from __future__ import annotations

import math
import threading
from collections import OrderedDict
from collections.abc import Hashable
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING, NamedTuple

from armada.data.cards import BATTERY_COLORS
from armada.data.config import load_performance
from armada.engine.steps import Decision, Option, RunResult, Step
from armada.geometry.arcs import in_arc
from armada.geometry.ranges import attack_range
from armada.geometry.sight import line_of_sight
from armada.rules import checks, registry
from armada.rules.attack import (
    ATTACK, SALVO_ATTACK, AttackState, RollPool, attack_state, remove_die_to_roll, set_attack,
)
from armada.rules.blocks import RunBlocks, holds, run_deferred
from armada.rules.conditions import RANGE_BANDS, _ship
from armada.rules.flow import enter
from armada.rules.flow.damage import ReleaseDestruction
from armada.rules.windows import DONE, OpenMoment, clear_limit

if TYPE_CHECKING:
    from armada.engine.game import EngineContext
    from armada.engine.state import GameState, ShipState

ATTACK_ZONE = registry.decision_kind("attack_zone")
ATTACK_TARGET = registry.decision_kind("attack_target")
DEFENDING_ZONE = registry.decision_kind("defending_zone")
REMOVE_OBSTRUCTED_DIE = registry.decision_kind("remove_obstructed_die")
SPEND_ACCURACY = registry.decision_kind("spend_accuracy")
SPEND_DEFENSE_TOKEN = registry.decision_kind("spend_defense_token")
CRITICAL_EFFECT = registry.decision_kind("critical_effect")
NO_MORE: Hashable = ("none",)
RANGES = "ranges"  # the defending_zone decision's context: (zone, attack range) of each zone offered
STANDARD, NO_CRITICAL = "standard", "none"  # critical_effect payloads
DEFENSE_TOKEN = registry.entry_kind("defense_token")  # the entry kind of defense tokens
ONCE_PER_ATTACK = registry.limit("once_per_attack")  # the entry limit cleared when an attack ends
POOL = "pool"  # the "pool" binding's value: blocks read the pool from the attack state
BLOCKED, OBSTRUCTED = "blocked", "obstructed"  # line of sight statuses: no target; an obstructed attack
# Defense token states (RRG Defense Tokens): spending a ready token exhausts it; spending an exhausted one discards it.
READY, EXHAUSTED, DISCARDED = "ready", "exhausted", "discarded"
SPENT = {READY: EXHAUSTED, EXHAUSTED: DISCARDED}


# ---- targets ----

class Target(NamedTuple):
    defender: int
    zone: str
    range: str
    obstructed: bool


def _rank(band: str) -> int | None:
    return RANGE_BANDS.index(band) if band in RANGE_BANDS else None


def _battery(ctx: EngineContext, ship: ShipState, zone: str) -> tuple[str, ...]:
    """The zone's battery dice, one color per die, in battery order."""
    counts = ctx.cards[ship.card_id].battery[zone]
    return tuple(color for color, n in zip(BATTERY_COLORS, counts) for _ in range(n))


def _dice_at(ctx: EngineContext, dice: tuple[str, ...], band: str) -> tuple[str, ...]:
    """The dice usable at attack range ``band``: those whose maximum range is no nearer."""
    spec = ctx.ruleset.dice.dice
    return tuple(c for c in dice if _rank(spec[c].max_range) >= _rank(band))


def salvo_dice(g: GameState, ctx: EngineContext, ship: ShipState, battery: str, band: str,
               obstructed: bool) -> tuple[str, ...]:
    """The dice ``ship`` gathers for a salvo from hull zone ``battery`` at attack range ``band``; none if its standing
    rules forbid such an attack, or if the die an obstructed attack loses is the only one."""
    if not checks.may_attack_at(g, ctx, ship, band) or not checks.may_target(g, ctx, ship, obstructed):
        return ()
    dice = _dice_at(ctx, _battery(ctx, ship, battery), band)
    return () if obstructed and len(dice) == 1 else dice


# Exact-input LRU for ``targets``, like the maneuver tool's (geometry/maneuver.py). The key is every input the answer
# is worked out from (``_targets_key``), so a hit returns precisely what ``_targets_uncached`` would. A new input read
# there, or by a check it calls, must join the key.
# Each entry holds the context parts its key names by id: while the entry lives no other object can have those ids.
# The website's bots share the cache between threads, so lookups and changes to it hold the lock.
# Capacity comes from performance.toml (cache.attack_targets_entries), read on the first call; 0 disables the cache.
# Tests patch ``_targets_cache_limit`` (-1 means "not loaded yet") and call clear_attack_targets_cache().
_TARGETS_CACHE: OrderedDict[tuple[Hashable, ...], tuple[tuple[object, ...], tuple[Target, ...]]] = OrderedDict()
_targets_cache_lock = threading.Lock()
_targets_cache_limit = -1


def clear_attack_targets_cache() -> None:
    with _targets_cache_lock:
        _TARGETS_CACHE.clear()


def _targets_key(g: GameState, context: tuple[object, ...], uid: int, zone: str) -> tuple[Hashable, ...]:
    """Every input of ``_targets_uncached``: floats exactly, with their signs (-0.0 and 0.0 stay distinct), obstacles
    by identity (they are immutable and compare so), and the parts of the context by id."""
    sign = math.copysign
    ships = tuple([
        (s.uid, s.owner, s.card_id, s.destroyed, s.pose, sign(1.0, s.pose.x), sign(1.0, s.pose.y),
         sign(1.0, s.pose.heading), tuple(s.faceup))
        for s in g.ships
    ])
    return uid, zone, ships, g.obstacles, tuple(map(id, context))


def targets(g: GameState, ctx: EngineContext, uid: int, zone: str) -> tuple[Target, ...]:
    """Each legal (enemy ship, defending zone) for ``zone`` of ship ``uid``, by ship uid then hull zone order.

    The attacker's standing rules may forbid a range band or an obstructed target. Answers are cached."""
    global _targets_cache_limit
    if _targets_cache_limit < 0:
        _targets_cache_limit = load_performance().attack_targets_cache_entries
    if _targets_cache_limit == 0:
        return _targets_uncached(g, ctx, uid, zone)
    context = (ctx.ruleset, ctx.cards, ctx.shapes, ctx.measurements)
    key = _targets_key(g, context, uid, zone)
    with _targets_cache_lock:
        hit = _TARGETS_CACHE.get(key)
        if hit is not None:
            _TARGETS_CACHE.move_to_end(key)
            return hit[1]
    found = _targets_uncached(g, ctx, uid, zone)
    with _targets_cache_lock:
        _TARGETS_CACHE[key] = (context, found)
        if len(_TARGETS_CACHE) > _targets_cache_limit:
            _TARGETS_CACHE.popitem(last=False)
    return found


def _targets_uncached(g: GameState, ctx: EngineContext, uid: int, zone: str) -> tuple[Target, ...]:
    """The real work; ``targets`` wraps it with the cache."""
    attacker = _ship(g, uid)
    dice = _battery(ctx, attacker, zone)
    if not dice:
        return ()
    spec = ctx.ruleset.dice.dice
    reach = max(_rank(spec[c].max_range) for c in dice)
    eps = ctx.measurements.epsilon_mm
    me = attacker.placed(ctx.shapes)
    alive = sorted((s for s in g.ships if not s.destroyed), key=lambda s: s.uid)
    placed = [s.placed(ctx.shapes) for s in alive]
    out = []
    for enemy, d in zip(alive, placed):
        if enemy.owner == attacker.owner:
            continue
        for dz in ctx.ruleset.rules.hull_zones:
            target = (d, dz)
            if not in_arc(me, zone, target, eps):
                continue
            band, _ = attack_range(me, zone, target, ctx.measurements)
            rank = _rank(band)
            if rank is None or rank > reach or not checks.may_attack_at(g, ctx, attacker, band):
                continue
            sight = line_of_sight(me, zone, target, placed, g.obstacles, eps)
            obstructed = sight.status == OBSTRUCTED
            if sight.status != BLOCKED and checks.may_target(g, ctx, attacker, obstructed):
                out.append(Target(enemy.uid, dz, band, obstructed))
    return tuple(out)


def _bindings(a: AttackState) -> tuple[tuple[str, Hashable], ...]:
    return (("attacker", a.attacker), ("attacking_zone", a.attacking_zone), ("defender", a.defender),
            ("defending_zone", a.defending_zone), ("pool", POOL), ("range", a.range))


def _icons(ctx: EngineContext, a: AttackState, icon: str) -> list[int]:
    """Pool indexes of unspent dice showing ``icon``, once per icon."""
    icons = ctx.ruleset.dice.icons
    return [i for i, (_, face) in enumerate(a.pool) if i not in a.spent_dice for _ in range(icons[face][icon])]


def pool_damage(ctx: EngineContext, a: AttackState) -> int:
    """The damage the pool shows now: each unspent die's hit and critical icons."""
    return len(_icons(ctx, a, "hit")) + len(_icons(ctx, a, "crit"))


def _drop_attack(g: GameState) -> None:
    """Drop the rest of the current attack's steps, down to (not including) its EndAttack."""
    while g.stack and not isinstance(g.stack[-1], EndAttack):
        g.stack.pop()


def attack_steps(obstructed: bool) -> list[Step]:
    """The steps of a declared attack, first one first; ``EndAttack`` goes beneath them."""
    return [
        AttackMoment("attack.declared"),
        AttackMoment("attack.before_roll"),
        *((RemoveObstructedDie(),) if obstructed else ()),
        RollGathered(),
        AttackMoment("attack.dice_rolled"),
        AttackMoment("attack.resolve_attack_effects"),
        SpendAccuracy(),
        AttackMoment("attack.spend_defense_tokens"),
        SpendDefenseToken(),
        CriticalEffect(),
        AttackMoment("attack.resolve_damage"),
        TotalDamage(),
        AttackMoment("attack.damage_totaled"),
        AttackMoment("attack.apply_damage"),
        SufferAttackDamage(),
        AttackMoment("attack.end"),
    ]


# ---- declaring ----

@dataclass(frozen=True)
class ShipAttacks(Step):
    """Offer the next attack: a hull zone that has not attacked and has a legal target, or no more attacks.

    A ship whose standing rules cap its attacks on ships this round, and that has reached the cap, is offered only
    no more attacks."""

    ship: int
    used: tuple[str, ...] = ()  # hull zones that attacked this activation

    def run(self, g: GameState, ctx: EngineContext) -> RunResult:
        ship = _ship(g, self.ship)
        if ship.destroyed or len(self.used) >= ctx.ruleset.rules.attacks_per_activation:
            return None
        zones = [z for z in ctx.ruleset.rules.hull_zones if z not in self.used and targets(g, ctx, self.ship, z)
                 ] if checks.may_attack_ship(g, ctx, ship) else []
        options = (tuple(Option((registry.ZONE_OPTION, z), f"attack from {z}") for z in zones)
                   + (Option(NO_MORE, "no more attacks"),))
        return Decision(ship.owner, ATTACK_ZONE, "attack from a hull zone", options, context=(("ship", self.ship),))

    def answer(self, g: GameState, ctx: EngineContext, payload: Hashable) -> None:
        if payload == NO_MORE:
            return
        _, zone = payload  # type: ignore[misc]
        g.stack.extend([replace(self, used=self.used + (zone,)), EndAttack(), ChooseTarget(self.ship, zone)])


@dataclass(frozen=True)
class ChooseTarget(Step):
    ship: int
    zone: str

    def run(self, g: GameState, ctx: EngineContext) -> RunResult:
        uids = sorted({t.defender for t in targets(g, ctx, self.ship, self.zone)})
        options = tuple(Option((registry.SHIP_OPTION, u), f"ship {u}") for u in uids)
        return Decision(_ship(g, self.ship).owner, ATTACK_TARGET, f"target for {self.zone}", options,
                        context=(("attacker", self.ship), ("attacking_zone", self.zone)))

    def answer(self, g: GameState, ctx: EngineContext, payload: Hashable) -> None:
        g.stack.append(ChooseDefendingZone(self.ship, self.zone, payload[1]))  # type: ignore[index]


@dataclass(frozen=True)
class ChooseDefendingZone(Step):
    ship: int
    zone: str
    defender: int

    def _targets(self, g: GameState, ctx: EngineContext) -> list[Target]:
        return [t for t in targets(g, ctx, self.ship, self.zone) if t.defender == self.defender]

    def run(self, g: GameState, ctx: EngineContext) -> RunResult:
        found = self._targets(g, ctx)
        options = tuple(Option((registry.ZONE_OPTION, t.zone), f"{t.zone} ({t.range})") for t in found)
        return Decision(_ship(g, self.ship).owner, DEFENDING_ZONE, f"defending hull zone of ship {self.defender}",
                        options, context=(("attacker", self.ship), ("attacking_zone", self.zone),
                                          ("defender", self.defender),
                                          (RANGES, tuple((t.zone, t.range) for t in found))))

    def answer(self, g: GameState, ctx: EngineContext, payload: Hashable) -> None:
        t = next(t for t in self._targets(g, ctx) if (registry.ZONE_OPTION, t.zone) == payload)
        set_attack(g, AttackState(
            attacker=self.ship, defender=self.defender, attacking_zone=self.zone, defending_zone=t.zone,
            range=t.range, obstructed=t.obstructed, pool=(), locked=(), spent_types=(), damage=None, redirects=(),
            deferred=(), to_roll=_dice_at(ctx, _battery(ctx, _ship(g, self.ship), self.zone), t.range)))
        key = (checks.SHIP_ATTACKS, self.ship)  # an attack on a ship is declared
        g.bindings[key] = g.bindings.get(key, 0) + 1
        g.stack.extend(reversed(attack_steps(t.obstructed)))


@dataclass(frozen=True)
class AttackMoment(Step):
    """Open an attack moment: first the steps deferred to it (in the order deferred), then its window."""

    moment: str

    def run(self, g: GameState, ctx: EngineContext) -> RunResult:
        bindings = _bindings(attack_state(g))
        g.stack.append(OpenMoment(self.moment, bindings))
        g.stack.extend(reversed(run_deferred(g, ctx, self.moment, bindings)))
        return None


@dataclass(frozen=True)
class RemoveObstructedDie(Step):
    """Obstructed: the attacker removes one die (by color) from the dice to roll. With none left, nothing to ask."""

    def run(self, g: GameState, ctx: EngineContext) -> RunResult:
        a = attack_state(g)
        if not a.to_roll:
            return None
        options = tuple(Option((registry.DIE_OPTION, c), c) for c in BATTERY_COLORS if c in a.to_roll)
        return Decision(_ship(g, a.attacker).owner, REMOVE_OBSTRUCTED_DIE, "remove a die (obstructed)", options,
                        context=_bindings(a))

    def answer(self, g: GameState, ctx: EngineContext, payload: Hashable) -> None:
        set_attack(g, remove_die_to_roll(attack_state(g), payload[1]))  # type: ignore[index]


@dataclass(frozen=True)
class RollGathered(Step):
    """Roll the dice left to roll; with none left the attack is cancelled."""

    def run(self, g: GameState, ctx: EngineContext) -> RunResult:
        a = attack_state(g)
        if a.to_roll:
            g.stack.append(RollPool(a.to_roll))
        else:
            _drop_attack(g)
        return None


# ---- attack effects and defense tokens ----

@dataclass(frozen=True)
class SpendAccuracy(Step):
    """The attacker may spend each accuracy icon to lock one defender token for this attack."""

    def run(self, g: GameState, ctx: EngineContext) -> RunResult:
        a = attack_state(g)
        attacker, defender = _ship(g, a.attacker), _ship(g, a.defender)
        if not _icons(ctx, a, "accuracy") or not checks.may_spend_accuracy(g, ctx, attacker):
            return None
        lockable = [(i, t) for i, (t, state) in enumerate(defender.tokens)
                    if state != DISCARDED and i not in a.locked_tokens]
        if not lockable:
            return None
        options = tuple(Option((registry.TOKEN_OPTION, i), f"lock {t}") for i, t in lockable) + (Option(DONE, "done"),)
        return Decision(attacker.owner, SPEND_ACCURACY, "spend accuracy", options, context=_bindings(a))

    def answer(self, g: GameState, ctx: EngineContext, payload: Hashable) -> None:
        if payload == DONE:
            return
        a = attack_state(g)
        die = _icons(ctx, a, "accuracy")[0]
        set_attack(g, replace(a, locked_tokens=a.locked_tokens + (payload[1],),  # type: ignore[index]
                              spent_dice=a.spent_dice + (die,)))
        g.stack.append(self)


@dataclass(frozen=True)
class SpendDefenseToken(Step):
    """The defender spends tokens one at a time: one of each type, none locked, none at speed 0, none its standing
    rules forbid.

    Spending readies → exhausts or exhausts → discards the token, then runs its defense_token entry's blocks.
    """

    def _spendable(self, g: GameState, ctx: EngineContext, a: AttackState) -> list[tuple[int, str]]:
        d = _ship(g, a.defender)
        if not checks.may_spend_defense_tokens(g, ctx, d):
            return []
        env = dict(_bindings(a))
        out = []
        for i, (t, state) in enumerate(d.tokens):
            entry = ctx.ruleset.entries.get(f"{DEFENSE_TOKEN}.{t}")
            if (state == DISCARDED or i in a.locked_tokens or t in a.spent_types or entry is None
                    or not checks.may_spend_token(g, ctx, d, t, state, a.defending_zone)
                    or (entry.condition is not None and not holds(entry.condition, g, ctx, env))):
                continue
            out.append((i, t))
        return out

    def run(self, g: GameState, ctx: EngineContext) -> RunResult:
        a = attack_state(g)
        spendable = self._spendable(g, ctx, a)
        if not spendable:
            return None
        options = tuple(Option((registry.TOKEN_OPTION, i), t) for i, t in spendable) + (Option(DONE, "done"),)
        return Decision(_ship(g, a.defender).owner, SPEND_DEFENSE_TOKEN, "spend a defense token", options,
                        context=_bindings(a))

    def answer(self, g: GameState, ctx: EngineContext, payload: Hashable) -> None:
        if payload == DONE:
            return
        a = attack_state(g)
        d = _ship(g, a.defender)
        i = payload[1]  # type: ignore[index]
        kind, state = d.tokens[i]
        d.tokens[i] = (kind, SPENT[state])
        set_attack(g, replace(a, spent_types=a.spent_types + (kind,), spent_tokens=a.spent_tokens + (i,)))
        t = ctx.ruleset.entries[f"{DEFENSE_TOKEN}.{kind}"]
        g.stack.extend([self, RunBlocks(t.id, "cost" if t.cost else "steps", 0, _bindings(a))])


# ---- damage ----

@dataclass(frozen=True)
class CriticalEffect(Step):
    """With a critical icon in the pool, the attacker may resolve the standard critical effect (unless its standing
    rules say it cannot, or the effect is prevented in this attack)."""

    def run(self, g: GameState, ctx: EngineContext) -> RunResult:
        a = attack_state(g)
        if (STANDARD in a.prevented_criticals or not _icons(ctx, a, "crit")
                or not checks.may_resolve_critical(g, ctx, _ship(g, a.attacker))):
            return None
        options = (Option(STANDARD, "standard: the first damage card face up"), Option(NO_CRITICAL, "none"))
        return Decision(_ship(g, a.attacker).owner, CRITICAL_EFFECT, "critical effect", options,
                        context=_bindings(a))

    def answer(self, g: GameState, ctx: EngineContext, payload: Hashable) -> None:
        if payload == STANDARD:
            set_attack(g, replace(attack_state(g), critical=STANDARD))


@dataclass(frozen=True)
class TotalDamage(Step):
    """The damage total: ``pool_damage``."""

    def run(self, g: GameState, ctx: EngineContext) -> RunResult:
        a = attack_state(g)
        set_attack(g, replace(a, damage=pool_damage(ctx, a)))
        return None


@dataclass(frozen=True)
class SufferAttackDamage(Step):
    """Redirected damage on those zones' shields first (each capped at what is left there), the rest on the
    defending zone through the damage module (standard critical: first card face up)."""

    def run(self, g: GameState, ctx: EngineContext) -> RunResult:
        a = attack_state(g)
        d = _ship(g, a.defender)
        left = a.damage or 0
        for zone, n in a.redirects:
            n = min(n, d.shields[zone], left)
            d.shields[zone] -= n
            left -= n
        g.stack.extend([DefenderCheck(), enter(ctx, "damage", ship=d.uid, amount=left, zone=a.defending_zone,
                                               faceup=1 if a.critical == STANDARD else 0)])
        return None


@dataclass(frozen=True)
class DefenderCheck(Step):
    """A destroyed defender ends the attack: the rest of its steps are dropped."""

    def run(self, g: GameState, ctx: EngineContext) -> RunResult:
        if _ship(g, attack_state(g).defender).destroyed:
            _drop_attack(g)
        return None


@dataclass(frozen=True)
class EndAttack(Step):
    """Forget the attack and the uses of entries limited to once per attack; then the defender's salvo, if it spent
    the token, and after it the defender's destruction, held until now."""

    def run(self, g: GameState, ctx: EngineContext) -> RunResult:
        a = g.bindings.pop(ATTACK, None)
        clear_limit(g, ONCE_PER_ATTACK)
        if a is not None and a.salvo:
            g.stack.extend([ReleaseDestruction(a.defender),
                            SalvoAttack(a.defender, a.attacker, a.salvo_battery, a.attacking_zone, a.range,
                                        a.obstructed)])
        return None


@dataclass(frozen=True)
class SalvoAttack(Step):
    """The salvo of ship ``attacker`` with hull zone ``battery``'s dice against the hull zone that attacked it, at that
    attack's range and obstruction; arcs are ignored. Nothing if the target is destroyed or there is no die to roll.

    It is no attack of an activation and does not count toward the ship's attacks this round."""

    attacker: int
    defender: int
    battery: str
    defending_zone: str
    range: str
    obstructed: bool

    def run(self, g: GameState, ctx: EngineContext) -> RunResult:
        dice = salvo_dice(g, ctx, _ship(g, self.attacker), self.battery, self.range, self.obstructed)
        if _ship(g, self.defender).destroyed or not dice:
            return None
        set_attack(g, AttackState(
            attacker=self.attacker, defender=self.defender, attacking_zone=self.battery,
            defending_zone=self.defending_zone, range=self.range, obstructed=self.obstructed, pool=(), locked=(),
            spent_types=(), damage=None, redirects=(), deferred=(), to_roll=dice, kind=SALVO_ATTACK))
        g.stack.extend([EndAttack(), *reversed(attack_steps(self.obstructed))])
        return None


def begin(ship: int) -> Step:
    return ShipAttacks(ship)


@registry.flow_module("attack.ship_vs_ship")
def _module(ctx: EngineContext) -> registry.FlowModule:
    return registry.FlowModule("attack.ship_vs_ship", begin=begin)
