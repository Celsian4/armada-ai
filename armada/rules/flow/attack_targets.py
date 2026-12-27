"""What a hull zone can attack, and with which dice: the legal targets of ``attack.ship_vs_ship`` (spec 8.3; RRG Attack).

A target is legal when the defending zone is in the attacking zone's arc, at an attack range no farther than the
zone's battery dice reach, and line of sight is not blocked (obstructed marks the attack). ``targets`` remembers its
answers.
"""

from __future__ import annotations

import math
import threading
from collections import OrderedDict
from collections.abc import Hashable
from typing import TYPE_CHECKING, NamedTuple

from armada.data.cards import BATTERY_COLORS
from armada.data.config import load_performance
from armada.geometry.arcs import in_arc
from armada.geometry.ranges import attack_range
from armada.geometry.sight import line_of_sight
from armada.rules import checks
from armada.rules.conditions import RANGE_BANDS, _ship

if TYPE_CHECKING:
    from armada.engine.game import EngineContext
    from armada.engine.state import GameState, ShipState

BLOCKED, OBSTRUCTED = "blocked", "obstructed"  # line of sight statuses: no target; an obstructed attack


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
