"""attack.ship_vs_ship: attacks between ships and squadrons, and how a ship declares its own, from up to
``attacks_per_activation`` different hull zones (spec 8.3, 12.7; squadrons design 7.4; RRG Attack, Defense Tokens,
Dice Icons). The name is from before there were squadrons. ``begin`` starts a ship's attacks or one attack of a
squadron; how a squadron declares it is in ``armada.rules.flow.squadron_attack``, and then it takes the same steps.

Each attack of a ship: the attacker picks a hull zone with a legal target (or no more attacks), then a target: a ship
and its defending hull zone, or a squadron (``armada.rules.flow.attack_targets`` says what is legal). Then the attack's
moments open in spec 12.7 order, each first running the steps deferred to it (``at``):

declared; before_roll (the dice usable at that range are gathered in ``to_roll``, from the zone's or the squadron's
battery against a ship and the attacker's anti-squadron armament against a squadron; an entry may remove some); remove
an obstructed die; roll what is left as one chance event (none left: no attack); dice_rolled; resolve_attack_effects
(commands such as concentrate fire), then spend accuracy icons, each locking one defender token; spend_defense_tokens,
then the defender spends tokens (a token's entry runs its blocks); resolve_damage, after the attacker picks a critical
effect; the damage is totaled; damage_totaled; apply_damage, then the damage is suffered (a ship's redirected shields
first, then the damage module); end. Critical icons count only against ships (``counts_criticals``).

After an attack on a squadron the same hull zone may attack another squadron, one after the other
(``MoreSquadronTargets``). Each is an attack of its own; together they are one of the ship's attacks.

The attack lives in ``g.bindings["attack"]`` while it runs; ``EndAttack`` removes it and clears the
``once_per_attack`` limits. An attack with no dice left, or on a defender that is destroyed, drops its
remaining steps down to ``EndAttack``.

A defender that spent a salvo token then performs a ``SalvoAttack``: the same steps again, from its own battery
against the hull zone that attacked it, or with its anti-squadron dice against the squadron that did, at the first
attack's range and obstruction. A squadron that another one attacked may answer too, with a ``CounterAttack``
(``armada.rules.flow.squadron_attack``). The defender's destruction waits for that.
"""

from __future__ import annotations

from collections.abc import Hashable, Iterable
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from armada.data.cards import BATTERY_COLORS
from armada.engine.steps import Decision, Option, RunResult, Step
from armada.rules import checks, registry
from armada.rules.attack import (
    ATTACK, SALVO_ATTACK, SHIP_ATTACK, AttackState, RollPool, attack_state, remove_die_to_roll, set_attack,
)
from armada.rules.blocks import RunBlocks, holds, run_deferred
from armada.rules.conditions import _ship, _squadron, _unit, is_squadron
from armada.rules.flow import enter
from armada.rules.flow.attack_targets import (  # noqa: F401  (some only re-exported)
    BLOCKED, OBSTRUCTED, SquadronTarget, Target, _battery, _dice_at, clear_attack_targets_cache, salvo_dice,
    squadron_dice, squadron_targets, targets,
)
from armada.rules.flow.damage import ReleaseDestruction, damage_squadron, hold_destruction, is_held
from armada.rules.windows import DONE, OpenMoment, clear_limit

if TYPE_CHECKING:
    from armada.engine.game import EngineContext
    from armada.engine.observation import Observation
    from armada.engine.state import GameState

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
# Defense token states (RRG Defense Tokens): spending a ready token exhausts it; spending an exhausted one discards it.
READY, EXHAUSTED, DISCARDED = "ready", "exhausted", "discarded"
SPENT = {READY: EXHAUSTED, EXHAUSTED: DISCARDED}


def _bindings(a: AttackState) -> tuple[tuple[str, Hashable], ...]:
    return (("attacker", a.attacker), ("attacking_zone", a.attacking_zone), ("defender", a.defender),
            ("defending_zone", a.defending_zone), ("pool", POOL), ("range", a.range))


def _icons(ctx: EngineContext, a: AttackState, icon: str) -> list[int]:
    """Pool indexes of unspent dice showing ``icon``, once per icon."""
    icons = ctx.ruleset.dice.icons
    return [i for i, (_, face) in enumerate(a.pool) if i not in a.spent_dice for _ in range(icons[face][icon])]


def counts_criticals(g: GameState | Observation, ctx: EngineContext, a: AttackState) -> bool:
    """Whether critical icons are damage in attack ``a``, and a critical effect may be resolved: when the defender is a
    ship and the attacker is one too, or a squadron whose standing rules say so."""
    if is_squadron(g, a.defender):
        return False
    return (not is_squadron(g, a.attacker)
            or checks.may(g, ctx, _squadron(g, a.attacker), checks.COUNT_CRITICALS) is not None)


def pool_damage(g: GameState | Observation, ctx: EngineContext, a: AttackState) -> int:
    """The damage the pool shows now: each unspent die's hit icons, and its critical icons where they count."""
    return len(_icons(ctx, a, "hit")) + (len(_icons(ctx, a, "crit")) if counts_criticals(g, ctx, a) else 0)


def _drop_attack(g: GameState) -> None:
    """Drop the rest of the current attack's steps, down to (not including) its EndAttack."""
    while g.stack and not isinstance(g.stack[-1], EndAttack):
        g.stack.pop()


def _drop_more_squadron_targets(g: GameState) -> None:
    """Drop the offer of further squadrons that follows the current attack, if there is one. Call it with that attack's
    ``EndAttack`` on top: ``_attack_squadron`` puts the offer directly beneath it, and nothing else ever goes there."""
    if len(g.stack) > 1 and isinstance(g.stack[-2], MoreSquadronTargets):
        del g.stack[-2]


def _open_attack(g: GameState, attacker: int, attacking_zone: str | None, defender: int, defending_zone: str | None,
                 band: str, obstructed: bool, dice: tuple[str, ...], kind: str = SHIP_ATTACK) -> None:
    """Make this the current attack, with ``dice`` gathered to roll and nothing done yet. The destruction of a squadron
    that a squadron attacks is held until ``EndAttack``, for it may answer the attack."""
    if is_squadron(g, attacker) and is_squadron(g, defender):
        hold_destruction(g, defender)
    set_attack(g, AttackState(
        attacker=attacker, defender=defender, attacking_zone=attacking_zone, defending_zone=defending_zone, range=band,
        obstructed=obstructed, pool=(), locked=(), spent_types=(), damage=None, redirects=(), deferred=(), to_roll=dice,
        kind=kind))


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

def _ship_targets(g: GameState, ctx: EngineContext, ship: int, zone: str) -> tuple[Target, ...]:
    """The zone's legal targets among ships; none once the ship has made all the attacks on ships that its standing
    rules allow this round."""
    return targets(g, ctx, ship, zone) if checks.may_attack_ship(g, ctx, _ship(g, ship)) else ()


@dataclass(frozen=True)
class ShipAttacks(Step):
    """Offer the next attack: a hull zone that has not attacked and has a legal target, or no more attacks."""

    ship: int
    used: tuple[str, ...] = ()  # hull zones that attacked this activation

    def run(self, g: GameState, ctx: EngineContext) -> RunResult:
        ship = _ship(g, self.ship)
        if ship.destroyed or len(self.used) >= ctx.ruleset.rules.attacks_per_activation:
            return None
        zones = [z for z in ctx.ruleset.rules.hull_zones if z not in self.used
                 and (_ship_targets(g, ctx, self.ship, z) or squadron_targets(g, ctx, self.ship, z))]
        options = (tuple(Option((registry.ZONE_OPTION, z), f"attack from {z}") for z in zones)
                   + (Option(NO_MORE, "no more attacks"),))
        return Decision(ship.owner, ATTACK_ZONE, "attack from a hull zone", options, context=(("ship", self.ship),))

    def answer(self, g: GameState, ctx: EngineContext, payload: Hashable) -> None:
        if payload == NO_MORE:
            return
        _, zone = payload  # type: ignore[misc]
        g.stack.extend([replace(self, used=self.used + (zone,)), ChooseTarget(self.ship, zone)])


def _ask_target(g: GameState, ship: int, zone: str, options: tuple[Option, ...]) -> Decision:
    return Decision(_ship(g, ship).owner, ATTACK_TARGET, f"target for {zone}", options,
                    context=(("attacker", ship), ("attacking_zone", zone)))


def _squadron_options(found: Iterable[SquadronTarget]) -> tuple[Option, ...]:
    return tuple(Option((registry.SQUADRON_OPTION, t.defender), f"squadron {t.defender}") for t in found)


@dataclass(frozen=True)
class ChooseTarget(Step):
    """The target of ``zone``'s attack: its legal ships first, then its legal squadrons, each by uid."""

    ship: int
    zone: str

    def run(self, g: GameState, ctx: EngineContext) -> RunResult:
        uids = sorted({t.defender for t in _ship_targets(g, ctx, self.ship, self.zone)})
        ships = tuple(Option((registry.SHIP_OPTION, u), f"ship {u}") for u in uids)
        return _ask_target(g, self.ship, self.zone,
                           ships + _squadron_options(squadron_targets(g, ctx, self.ship, self.zone)))

    def answer(self, g: GameState, ctx: EngineContext, payload: Hashable) -> None:
        kind, uid = payload  # type: ignore[misc]
        if kind == registry.SQUADRON_OPTION:
            _attack_squadron(g, ctx, self.ship, self.zone, uid, ())
        else:
            g.stack.extend([EndAttack(), ChooseDefendingZone(self.ship, self.zone, uid)])


@dataclass(frozen=True)
class MoreSquadronTargets(Step):
    """After ``zone`` attacked the squadrons ``attacked``: another squadron it can attack, or no more. With none left
    there is nothing to ask."""

    ship: int
    zone: str
    attacked: tuple[int, ...]

    def run(self, g: GameState, ctx: EngineContext) -> RunResult:
        left = [t for t in squadron_targets(g, ctx, self.ship, self.zone) if t.defender not in self.attacked]
        if not left or _ship(g, self.ship).destroyed:
            return None
        return _ask_target(g, self.ship, self.zone, _squadron_options(left) + (Option(NO_MORE, "no more targets"),))

    def answer(self, g: GameState, ctx: EngineContext, payload: Hashable) -> None:
        if payload != NO_MORE:
            _attack_squadron(g, ctx, self.ship, self.zone, payload[1], self.attacked)  # type: ignore[index]


def _attack_squadron(g: GameState, ctx: EngineContext, ship: int, zone: str, uid: int,
                     attacked: tuple[int, ...]) -> None:
    """Declare ``zone``'s attack on squadron ``uid``, after those on ``attacked``."""
    t = next(t for t in squadron_targets(g, ctx, ship, zone) if t.defender == uid)
    _open_attack(g, ship, zone, uid, None, t.range, t.obstructed, squadron_dice(ctx, _ship(g, ship), t.range))
    g.stack.extend([MoreSquadronTargets(ship, zone, (*attacked, uid)), EndAttack(),
                    *reversed(attack_steps(t.obstructed))])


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
        _open_attack(g, self.ship, self.zone, self.defender, t.zone, t.range, t.obstructed,
                     _dice_at(ctx, _battery(ctx, _ship(g, self.ship), self.zone), t.range))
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
        return Decision(_unit(g, a.attacker).owner, REMOVE_OBSTRUCTED_DIE, "remove a die (obstructed)", options,
                        context=_bindings(a))

    def answer(self, g: GameState, ctx: EngineContext, payload: Hashable) -> None:
        set_attack(g, remove_die_to_roll(attack_state(g), payload[1]))  # type: ignore[index]


@dataclass(frozen=True)
class RollGathered(Step):
    """Roll the dice left to roll; with none left the attack is cancelled, and its hull zone may then attack no further
    squadron (RRG Attack)."""

    def run(self, g: GameState, ctx: EngineContext) -> RunResult:
        a = attack_state(g)
        if a.to_roll:
            g.stack.append(RollPool(a.to_roll))
        else:
            _drop_attack(g)
            _drop_more_squadron_targets(g)
        return None


# ---- attack effects and defense tokens ----

@dataclass(frozen=True)
class SpendAccuracy(Step):
    """The attacker may spend each accuracy icon to lock one defender token for this attack."""

    def run(self, g: GameState, ctx: EngineContext) -> RunResult:
        a = attack_state(g)
        attacker, defender = _unit(g, a.attacker), _unit(g, a.defender)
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
    """The defender spends tokens one at a time: one of each type, none locked, none for a ship at speed 0,
    none its standing rules forbid.

    Spending readies → exhausts or exhausts → discards the token, then runs its defense_token entry's blocks.
    """

    def _spendable(self, g: GameState, ctx: EngineContext, a: AttackState) -> list[tuple[int, str]]:
        d = _unit(g, a.defender)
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
        return Decision(_unit(g, a.defender).owner, SPEND_DEFENSE_TOKEN, "spend a defense token", options,
                        context=_bindings(a))

    def answer(self, g: GameState, ctx: EngineContext, payload: Hashable) -> None:
        if payload == DONE:
            return
        a = attack_state(g)
        d = _unit(g, a.defender)
        i = payload[1]  # type: ignore[index]
        kind, state = d.tokens[i]
        d.tokens[i] = (kind, SPENT[state])
        set_attack(g, replace(a, spent_types=a.spent_types + (kind,), spent_tokens=a.spent_tokens + (i,)))
        t = ctx.ruleset.entries[f"{DEFENSE_TOKEN}.{kind}"]
        g.stack.extend([self, RunBlocks(t.id, "cost" if t.cost else "steps", 0, _bindings(a))])


# ---- damage ----

@dataclass(frozen=True)
class CriticalEffect(Step):
    """With a critical icon in the pool, where those count, the attacker may resolve the standard critical effect
    (unless its standing rules say it cannot, or the effect is prevented in this attack)."""

    def run(self, g: GameState, ctx: EngineContext) -> RunResult:
        a = attack_state(g)
        if (not counts_criticals(g, ctx, a) or STANDARD in a.prevented_criticals or not _icons(ctx, a, "crit")
                or not checks.may_resolve_critical(g, ctx, _unit(g, a.attacker))):
            return None
        options = (Option(STANDARD, "standard: the first damage card face up"), Option(NO_CRITICAL, "none"))
        return Decision(_unit(g, a.attacker).owner, CRITICAL_EFFECT, "critical effect", options,
                        context=_bindings(a))

    def answer(self, g: GameState, ctx: EngineContext, payload: Hashable) -> None:
        if payload == STANDARD:
            set_attack(g, replace(attack_state(g), critical=STANDARD))


@dataclass(frozen=True)
class TotalDamage(Step):
    """The damage total: ``pool_damage``."""

    def run(self, g: GameState, ctx: EngineContext) -> RunResult:
        a = attack_state(g)
        set_attack(g, replace(a, damage=pool_damage(g, ctx, a)))
        return None


@dataclass(frozen=True)
class SufferAttackDamage(Step):
    """A ship: redirected damage on those zones' shields first (each capped at what is left there), the rest on the
    defending zone through the damage module (standard critical: first card face up). A squadron: all of it on its
    hull."""

    def run(self, g: GameState, ctx: EngineContext) -> RunResult:
        a = attack_state(g)
        left = a.damage or 0
        if is_squadron(g, a.defender):
            g.stack.extend([DefenderCheck(), *reversed(damage_squadron(g, a.defender, left))])
            return None
        d = _ship(g, a.defender)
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
        if _unit(g, attack_state(g).defender).destroyed:
            _drop_attack(g)
        return None


@dataclass(frozen=True)
class EndAttack(Step):
    """Forget the attack and the uses of entries limited to once per attack; then the defender's answer, a salvo or a
    counter attack, if it gives one, and after it the defender's destruction, if that was held until now."""

    def run(self, g: GameState, ctx: EngineContext) -> RunResult:
        from armada.rules.flow.squadron_attack import CounterAttack  # it imports this module

        a = g.bindings.pop(ATTACK, None)
        clear_limit(g, ONCE_PER_ATTACK)
        if a is None:
            return None
        if is_held(g, a.defender):
            g.stack.append(ReleaseDestruction(a.defender))
        if a.salvo:
            g.stack.append(SalvoAttack(a.defender, a.attacker, a.salvo_battery, a.attacking_zone, a.range,
                                       a.obstructed))
        if a.counter:
            g.stack.append(CounterAttack(a.defender, a.attacker, a.obstructed))
        return None


@dataclass(frozen=True)
class SalvoAttack(Step):
    """The salvo of ship ``attacker`` at that attack's range and obstruction: with hull zone ``battery``'s dice against
    the hull zone that attacked it, or with its anti-squadron dice against the squadron that did (``defending_zone`` is
    then None); arcs are ignored. Nothing if the target is destroyed or there is no die to roll.

    It is no attack of an activation and does not count toward the ship's attacks this round."""

    attacker: int
    defender: int
    battery: str
    defending_zone: str | None
    range: str
    obstructed: bool

    def run(self, g: GameState, ctx: EngineContext) -> RunResult:
        dice = salvo_dice(g, ctx, _ship(g, self.attacker), self.defender, self.battery, self.range, self.obstructed)
        if _unit(g, self.defender).destroyed or not dice:
            return None
        _open_attack(g, self.attacker, self.battery, self.defender, self.defending_zone, self.range, self.obstructed,
                     dice, SALVO_ATTACK)
        g.stack.extend([EndAttack(), *reversed(attack_steps(self.obstructed))])
        return None


def begin(ship: int | None = None, squadron: int | None = None) -> Step:
    """The attacks of ship ``ship``, or one attack of squadron ``squadron``."""
    from armada.rules.flow.squadron_attack import SquadronAttack  # it imports this module

    if (ship is None) == (squadron is None):
        raise ValueError(f"the attack module begins for a ship or a squadron, got ship={ship}, squadron={squadron}")
    return ShipAttacks(ship) if ship is not None else SquadronAttack(squadron)


@registry.flow_module("attack.ship_vs_ship")
def _module(ctx: EngineContext) -> registry.FlowModule:
    return registry.FlowModule("attack.ship_vs_ship", begin=begin)
