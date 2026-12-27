"""Squadron keywords as rules entries (squadrons design 7.5; RRG Squadron Keywords): who has which, and for how much.

``[keyword.<name>]`` is the entry of a keyword of the squadron cards. The entry can read ``own``, the uid of the
squadron that has it, and ``x``, its value. What no block can say is a standing rule of the entry: ``cannot`` and
``may`` are what the flow asks about through ``armada.rules.checks``, so the flow never names a keyword; ``grant``
gives a keyword to the squadron itself or to its friends nearby.

``keyword_value`` and ``keywords_of`` say what a squadron has now, printed and granted. Only what is printed on a card
grants anything: a granted keyword passes nothing on. Both can be asked of an ``Observation`` too, for everything about
a squadron is public.
"""

from __future__ import annotations

from collections.abc import Callable, Iterator, Mapping
from dataclasses import replace
from typing import TYPE_CHECKING, Any

from armada.data.squadrons import squadron_keywords
from armada.geometry.shapes import PlacedSquadron
from armada.rules import registry
from armada.rules.attack import ATTACK, attack_state, set_attack
from armada.rules.blocks import Bindings, BlockImpl, Outcome, value
from armada.rules.compiler import STANDING_VALUES, TO_OWN, Table
from armada.rules.conditions import _squadron, is_squadron
from armada.rules.engagement import at_distance_1, engaged_with

if TYPE_CHECKING:
    from armada.engine.game import EngineContext
    from armada.engine.observation import Observation
    from armada.engine.state import GameState

KEYWORD = registry.entry_kind("keyword", ("own", "x"))  # the entry kind of squadron keywords
SCREEN = "screen"  # the keyword that ``screening_squadrons`` leaves out


def _rules(ctx: EngineContext, name: str) -> tuple[Table, ...]:
    """The standing rules of keyword ``name``."""
    entry = ctx.ruleset.entries.get(f"{KEYWORD}.{name}")
    return () if entry is None else entry.standing or ()


def friends_at_distance_1(g: GameState | Observation, ctx: EngineContext, uid: int) -> tuple[int, ...]:
    """The friendly squadrons at distance 1 of squadron ``uid``, by uid, itself included; none for a destroyed one."""
    me, m = _squadron(g, uid), ctx.measurements
    if me.destroyed:
        return ()
    base = PlacedSquadron.at(me.centre, m)
    return tuple(s.uid for s in g.squadrons if s.owner == me.owner and not s.destroyed
                 and (s.uid == uid or at_distance_1(base, PlacedSquadron.at(s.centre, m), m)))


def _grants(g: GameState | Observation, ctx: EngineContext, uid: int,
            wanted: Callable[[str], bool]) -> Iterator[tuple[str, int]]:
    """Each wanted keyword that something on the table gives squadron ``uid`` now, with the value it gives."""
    owner = _squadron(g, uid).owner
    for giver in g.squadrons:
        if giver.owner != owner or giver.destroyed:
            continue
        for name, printed in ctx.squadron_cards[giver.card_id].keywords:
            for rule in _rules(ctx, name):
                grant = rule.get("grant")
                if grant is None or not wanted(grant.get("keyword")):
                    continue
                to = (giver.uid,) if grant.get("to") == TO_OWN else friends_at_distance_1(g, ctx, giver.uid)
                if uid in to:
                    n = value(grant.get("value"), g, ctx, {"own": giver.uid, "x": printed})
                    most = grant.get("max")
                    yield grant.get("keyword"), n if most is None else min(n, most)


def _values(g: GameState | Observation, ctx: EngineContext, uid: int,
            wanted: Callable[[str], bool]) -> dict[str, int]:
    """The wanted keywords that squadron ``uid`` has now, by name: numbered ones add up, the others it has or not."""
    me = _squadron(g, uid)
    if me.destroyed:
        return {}
    total = {name: n for name, n in ctx.squadron_cards[me.card_id].keywords if wanted(name)}
    for name, n in _grants(g, ctx, uid, wanted):
        had = total.get(name, 0)
        total[name] = had + n if squadron_keywords()[name].numbered else max(had, n)
    return {name: total[name] for name in sorted(total) if total[name] > 0}


def keyword_value(g: GameState | Observation, ctx: EngineContext, uid: int, name: str) -> int:
    """The value of keyword ``name`` that squadron ``uid`` has now, printed and granted; 0 if it does not have it."""
    return _values(g, ctx, uid, lambda n: n == name).get(name, 0)


def keywords_of(g: GameState | Observation, ctx: EngineContext, uid: int) -> tuple[tuple[str, int], ...]:
    """The keywords that squadron ``uid`` has now, printed and granted, by name, each with its value."""
    return tuple(_values(g, ctx, uid, lambda name: True).items())


def standing_rules(g: GameState | Observation, ctx: EngineContext, uid: int) -> Iterator[Mapping[str, Any]]:
    """What the keywords of squadron ``uid`` say it cannot or may do, with their values filled in. (What they grant is
    in the values already.)"""
    def rules(name: str) -> list[Table]:
        return [r for r in _rules(ctx, name) if r.get("grant") is None]

    for name, x in _values(g, ctx, uid, lambda n: bool(rules(n))).items():
        for rule in rules(name):
            yield Table((key, value(v, g, ctx, {"own": uid, "x": x}) if key in STANDING_VALUES else v)
                        for key, v in rule)


# ---- their entries at moments ----

@registry.entry_bindings(KEYWORD)
def _own_and_x(g: GameState, ctx: EngineContext, key: tuple) -> tuple[int, int]:
    name, uid = key
    return uid, keyword_value(g, ctx, uid, name)


@registry.entry_gatherer(KEYWORD)
def gather_keywords(g: GameState, ctx: EngineContext, moment: str, bindings: Bindings) -> tuple:
    """Keywords as ``(owner, (name, uid))``: at attack moments those of the attacking and the defending squadron, at
    the end of the Squadron phase those of every squadron in play."""
    if not g.squadrons:
        return ()
    if registry.in_attack(moment):
        bound = dict(bindings)
        uids = {bound["attacker"], bound["defender"]}
    elif moment == "squadron_phase.end":
        uids = {s.uid for s in g.squadrons}
    else:
        return ()
    return tuple((s.owner, (name, s.uid)) for s in g.squadrons if s.uid in uids
                 for name, _ in keywords_of(g, ctx, s.uid))


# ---- quantities ----

def _screening_squadrons(g: GameState | Observation, ctx: EngineContext, bindings: Mapping[str, Any]) -> int:
    """While a squadron attacks ``own``: how many other squadrons of its side the attacker is engaged with, not
    counting those with Screen. Otherwise 0."""
    a, own = dict(g.bindings).get(ATTACK), bindings["own"]  # (an observation's bindings are pairs)
    if a is None or a.defender != own or not is_squadron(g, a.attacker):
        return 0
    return sum(uid != own and not keyword_value(g, ctx, uid, SCREEN) for uid in engaged_with(g, ctx, a.attacker))


registry.quantity("screening_squadrons", _screening_squadrons, needs=frozenset({"own"}))


# ---- blocks ----

@registry.block("counter_attack", {}, frozenset({"defender"}))
class Counter(BlockImpl):
    """Once this attack has ended the defending squadron attacks the attacker (``AttackState.counter``)."""

    def do(self, r, g, ctx, args, env):
        set_attack(g, replace(attack_state(g), counter=True))
        return Outcome()
