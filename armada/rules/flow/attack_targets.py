"""What a hull zone or a squadron can attack, and with which dice: the legal targets of ``attack.ship_vs_ship`` (spec
8.3; squadrons design 7.4; RRG Attack).

``targets`` are enemy ships, each with a defending hull zone, attacked with the zone's battery. ``squadron_targets`` are
enemy squadrons, attacked with the ship's anti-squadron dice. A target is legal when it is in the attacking zone's arc,
at an attack range no farther than those dice reach, and line of sight is not blocked (obstructed marks the attack).
Both remember their answers.

``squadron_attack_choices`` are what a squadron can attack: enemy squadrons with its anti-squadron dice and hull zones
of enemy ships with its battery, all round, at the distance of its kind of attack.

Range and distance to or from a squadron are measured to the closest point of its base, exactly: the distance from its
centre less its radius (``squadron_attack_distance``, which ``attack_range`` uses for a base too, or the closest point
inside the arc if that one is outside). Line of sight goes to or from its centre.
"""

from __future__ import annotations

import math
import threading
from collections import OrderedDict
from collections.abc import Callable, Hashable, Sequence
from functools import lru_cache
from typing import TYPE_CHECKING, NamedTuple

from armada.data.cards import BATTERY_COLORS
from armada.data.config import load_performance
from armada.geometry.arcs import in_arc
from armada.geometry.ranges import attack_range, distance_band_of, squadron_attack_distance
from armada.geometry.shapes import PlacedSquadron
from armada.geometry.sight import line_of_sight
from armada.rules import checks
from armada.rules.conditions import RANGE_BANDS, _ship, _squadron, is_squadron
from armada.rules.engagement import engaged_with, holds_engaged
from armada.rules.keywords import keyword_value

if TYPE_CHECKING:
    from armada.data.config import Measurements
    from armada.engine.game import EngineContext
    from armada.engine.state import GameState, ShipState, SquadronState
    from armada.geometry.arcs import Target as ArcTarget
    from armada.geometry.primitives import Point
    from armada.geometry.shapes import Obstacle, PlacedShip

BLOCKED, OBSTRUCTED = "blocked", "obstructed"  # line of sight statuses: no target; an obstructed attack


class Target(NamedTuple):
    defender: int
    zone: str
    range: str
    obstructed: bool


class SquadronTarget(NamedTuple):
    defender: int
    range: str
    obstructed: bool


class AttackChoice(NamedTuple):
    """An attack that a squadron can declare."""

    kind: str  # of the ruleset's ``attack_kinds``
    defender: int
    zone: str | None  # the defending hull zone; None for a squadron
    obstructed: bool


def _rank(band: str) -> int | None:
    return RANGE_BANDS.index(band) if band in RANGE_BANDS else None


def _colors(counts: tuple[int, ...]) -> tuple[str, ...]:
    """An armament's dice, one color per die, in battery order."""
    return tuple(color for color, n in zip(BATTERY_COLORS, counts) for _ in range(n))


def _battery(ctx: EngineContext, ship: ShipState, zone: str) -> tuple[str, ...]:
    """The zone's battery dice, one color per die, in battery order."""
    return _colors(ctx.cards[ship.card_id].battery[zone])


def _anti_squadron(ctx: EngineContext, ship: ShipState) -> tuple[str, ...]:
    """The ship's anti-squadron dice, the same for each hull zone, one color per die, in battery order."""
    return _colors(ctx.cards[ship.card_id].anti_squadron)


def _reach(ctx: EngineContext, dice: tuple[str, ...]) -> int:
    """The rank of the farthest attack range at which one of ``dice`` can be used."""
    spec = ctx.ruleset.dice.dice
    return max(_rank(spec[c].max_range) for c in dice)


def _dice_at(ctx: EngineContext, dice: tuple[str, ...], band: str) -> tuple[str, ...]:
    """The dice usable at attack range ``band``: those whose maximum range is no nearer."""
    spec = ctx.ruleset.dice.dice
    return tuple(c for c in dice if _rank(spec[c].max_range) >= _rank(band))


def salvo_dice(g: GameState, ctx: EngineContext, ship: ShipState, target: int, battery: str, band: str,
               obstructed: bool) -> tuple[str, ...]:
    """The dice ``ship`` gathers for a salvo against ``target`` at attack range ``band``: those of hull zone ``battery``
    against a ship, all its anti-squadron dice against a squadron. None if its standing rules forbid such an attack, or
    if the die an obstructed attack loses is the only one."""
    if not checks.may_attack_at(g, ctx, ship, band) or not checks.may_target(g, ctx, ship, obstructed):
        return ()
    dice = (_anti_squadron(ctx, ship) if is_squadron(g, target)
            else _dice_at(ctx, _battery(ctx, ship, battery), band))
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
    reach = _reach(ctx, dice)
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


# ---- squadrons ----

def _squadrons_in_reach(me: PlacedShip, zone: str, reach: int, enemies: tuple[tuple[int, Point], ...],
                        ships: Sequence[PlacedShip], obstacles: Sequence[Obstacle],
                        m: Measurements) -> tuple[SquadronTarget, ...]:
    """Those of ``enemies`` (uid and centre) in ``zone``'s arc at a range of rank ``reach`` or nearer. Line of
    sight to a squadron can be obstructed, never blocked."""
    out = []
    for uid, centre in enemies:
        base = PlacedSquadron.at(centre, m)
        if not in_arc(me, zone, base, m.epsilon_mm):
            continue
        band, _ = attack_range(me, zone, base, m)
        rank = _rank(band)
        if rank is None or rank > reach:
            continue
        sight = line_of_sight(me, zone, base, ships, obstacles, m.epsilon_mm)
        out.append(SquadronTarget(uid, band, sight.status == OBSTRUCTED))
    return tuple(out)


# Like the lines of sight in ``armada.rules.engagement``: the arguments are all that ``_squadrons_in_reach`` reads, so
# an answer is only ever given to the position it is for. Standing rules are asked about each time, outside the cache.
# The size comes from performance.toml (cache.squadron_targets_entries), read on the first call; 0 remembers nothing.
@lru_cache(maxsize=None)
def _remembered_squadrons() -> Callable[..., tuple[SquadronTarget, ...]]:
    return lru_cache(maxsize=load_performance().squadron_targets_cache_entries)(_squadrons_in_reach)


def clear_squadron_targets_cache() -> None:
    """Forget every answer, and the size of the cache."""
    _remembered_squadrons.cache_clear()


def squadron_targets(g: GameState, ctx: EngineContext, ship: int, zone: str) -> tuple[SquadronTarget, ...]:
    """Each enemy squadron that ``zone`` of ship ``ship`` can attack, by uid.

    The attacker's standing rules may forbid a range band or an obstructed target."""
    if not g.squadrons:
        return ()
    attacker = _ship(g, ship)
    enemies = tuple([(s.uid, s.centre) for s in g.squadrons if s.owner != attacker.owner and not s.destroyed])
    dice = _anti_squadron(ctx, attacker)
    if not enemies or not dice:
        return ()
    ships = tuple([s.placed(ctx.shapes) for s in g.ships if not s.destroyed])
    found = _remembered_squadrons()(attacker.placed(ctx.shapes), zone, _reach(ctx, dice), enemies, ships, g.obstacles,
                                    ctx.measurements)
    return tuple([t for t in found if checks.may_attack_at(g, ctx, attacker, t.range)
                  and checks.may_target(g, ctx, attacker, t.obstructed)])


def squadron_dice(ctx: EngineContext, ship: ShipState, band: str) -> tuple[str, ...]:
    """The dice ``ship`` gathers against a squadron at attack range ``band``."""
    return _dice_at(ctx, _anti_squadron(ctx, ship), band)


# ---- a squadron's own attacks ----

def squadron_attack_dice(g: GameState, ctx: EngineContext, squadron: SquadronState, kind: str,
                         at_squadron: bool) -> tuple[str, ...]:
    """The dice ``squadron`` gathers for an attack of ``kind`` on a squadron or a ship, one color per die."""
    spec, card = ctx.ruleset.rules.attack_kinds[kind], ctx.squadron_cards[squadron.card_id]
    if spec.keyword is not None:
        return (spec.color,) * keyword_value(g, ctx, squadron.uid, spec.keyword) if at_squadron else ()
    return _colors(card.anti_squadron if at_squadron else card.battery)


def squadron_attack_choices(g: GameState, ctx: EngineContext, uid: int) -> tuple[AttackChoice, ...]:
    """Each attack that squadron ``uid`` can declare now: by kind, then on ships by uid and hull zone, then on squadrons
    by uid. None on a ship while it can attack a squadron it is engaged with, unless none of those holds it; none on
    a squadron that another one guards (``guard_squadrons``) while it is engaged with the guard."""
    me, m = _squadron(g, uid), ctx.measurements
    if me.destroyed:
        return ()
    base = me.placed(m)
    enemy_ships = [s.uid for s in g.ships if s.owner != me.owner and not s.destroyed]
    enemy_squadrons = [s for s in g.squadrons if s.owner != me.owner and not s.destroyed]
    placed = {s.uid: s.placed(ctx.shapes) for s in g.ships if not s.destroyed}
    ships = tuple(placed.values())
    found: list[AttackChoice] = []
    for name, kind in ctx.ruleset.rules.attack_kinds.items():
        if kind.distance is None:
            continue
        near: list[tuple[int, str | None, ArcTarget]] = []
        if squadron_attack_dice(g, ctx, me, name, at_squadron=False):
            near += [(s, zone, (placed[s], zone)) for s in enemy_ships for zone in ctx.ruleset.rules.hull_zones]
        if squadron_attack_dice(g, ctx, me, name, at_squadron=True):
            near += [(s.uid, None, s.placed(m)) for s in enemy_squadrons]
        for defender, zone, target in near:
            if distance_band_of(squadron_attack_distance(base, target), m) != kind.distance:
                continue
            status = line_of_sight(base, None, target, ships, g.obstacles, m.epsilon_mm).status
            if status != BLOCKED:
                found.append(AttackChoice(name, defender, zone, status == OBSTRUCTED))

    def guards(other: int) -> bool:
        return checks.may(g, ctx, _squadron(g, other), checks.GUARD_SQUADRONS) is not None

    engaged = engaged_with(g, ctx, uid) if any(c.zone is None for c in found) else ()
    if any(guards(other) for other in engaged):
        found = [c for c in found if c.zone is not None or guards(c.defender)]
    at_squadrons = tuple([c for c in found if c.zone is None])
    if (len(at_squadrons) < len(found) and {c.defender for c in at_squadrons} & set(engaged)
            and any(holds_engaged(g, ctx, other) for other in engaged)):
        return at_squadrons
    return tuple(found)
