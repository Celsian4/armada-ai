"""The Squadron command: a ship activates friendly squadrons near it (squadrons design 7.3; RRG Commands).

The command's entry gains points from the dial (the ship's squadron value) and the token (one), and then runs the block
``activate_squadrons``. ``SquadronCommand`` asks which squadron to activate, one point each, until the points are used
up, the player wants no more, or there is none to choose. Each is activated by ``squadron_activation``, where it may
move and attack in either order, before the next is chosen, so what can be chosen is judged as things then are. With no
squadron to choose nothing is asked.

A squadron can be chosen if it is the ship's player's, has not been activated this round and is in command range
(``in_command_range``), or is near enough to a friendly squadron in command range that may relay the command
(``checks.RELAY_COMMANDS``). One relays only so many squadrons of a command; those in command range take up none.
"""

from __future__ import annotations

from collections.abc import Hashable
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from armada.engine.steps import Decision, Option, RunResult, Step
from armada.geometry.primitives import circle_polygon_distance
from armada.geometry.ranges import distance_band_of, range_band, squadron_attack_distance
from armada.rules import checks, registry
from armada.rules.blocks import BlockImpl, Outcome
from armada.rules.conditions import _ship, _squadron
from armada.rules.flow.attack import NO_MORE
from armada.rules.flow.squadron_activation import ActivateSquadron

if TYPE_CHECKING:
    from armada.engine.game import EngineContext
    from armada.engine.state import GameState

COMMAND_SQUADRON = registry.decision_kind("command_squadron")
POINTS = ("points", "squadron")  # g.bindings key: the squadrons the command can still activate
COMMAND_RANGE = ("close", "medium")  # the range bands a command reaches


def in_command_range(g: GameState, ctx: EngineContext, ship_uid: int, uid: int) -> bool:
    """Whether squadron ``uid`` is at close to medium range of ship ``ship_uid``, between the closest points of their
    bases."""
    m = ctx.measurements
    base = _squadron(g, uid).placed(m)
    mm = circle_polygon_distance(base.centre, base.radius, _ship(g, ship_uid).placed(ctx.shapes).base)
    return range_band(mm, m) in COMMAND_RANGE


def relay_for(g: GameState, ctx: EngineContext, ship_uid: int, uid: int, relayed: tuple[int, ...]) -> int | None:
    """The squadron through which ship ``ship_uid`` can command squadron ``uid``: of those in command range and near
    enough, the one that can relay the most more. ``relayed`` names the relay of each squadron this command activated
    through one. None if there is no such squadron."""
    m, me = ctx.measurements, _squadron(g, uid)
    best, most = None, 0
    for relay in g.squadrons:
        if relay.owner != me.owner or relay.destroyed or relay.uid == uid:
            continue
        rule = checks.may(g, ctx, relay, checks.RELAY_COMMANDS)
        left = 0 if rule is None else rule.get("count") - relayed.count(relay.uid)
        if left <= most or not in_command_range(g, ctx, ship_uid, relay.uid):
            continue
        band = distance_band_of(squadron_attack_distance(relay.placed(m), me.placed(m)), m)
        if band is not None and band <= rule.get("distance"):
            best, most = relay.uid, left
    return best


def commandable(g: GameState, ctx: EngineContext, ship_uid: int, relayed: tuple[int, ...] = ()) -> tuple[int, ...]:
    """The uids of the squadrons that ship ``ship_uid`` can activate now, in command range or through a relay
    (``relay_for``)."""
    owner = _ship(g, ship_uid).owner
    return tuple(s.uid for s in g.squadrons if s.owner == owner and not s.activated and not s.destroyed
                 and (in_command_range(g, ctx, ship_uid, s.uid)
                      or relay_for(g, ctx, ship_uid, s.uid, relayed) is not None))


@dataclass(frozen=True)
class SquadronCommand(Step):
    """Activate squadrons for ship ``ship``, one point each, as long as there are points and squadrons to choose."""

    ship: int
    relayed: tuple[int, ...] = ()  # the relay of each squadron activated through one so far

    def run(self, g: GameState, ctx: EngineContext) -> RunResult:
        left = g.bindings.get(POINTS, 0)
        uids = commandable(g, ctx, self.ship, self.relayed) if left > 0 else ()
        if not uids:
            g.bindings.pop(POINTS, None)
            return None
        options = tuple(Option((registry.SQUADRON_OPTION, uid), f"activate squadron {uid}") for uid in uids)
        return Decision(_ship(g, self.ship).owner, COMMAND_SQUADRON, "activate a squadron",
                        (*options, Option(NO_MORE, "no more")), context=(("ship", self.ship), ("left", left)))

    def answer(self, g: GameState, ctx: EngineContext, payload: Hashable) -> None:
        if payload == NO_MORE:
            g.bindings.pop(POINTS, None)
            return
        _, uid = payload  # type: ignore[misc]
        g.bindings[POINTS] -= 1
        relay = None if in_command_range(g, ctx, self.ship, uid) else relay_for(g, ctx, self.ship, uid, self.relayed)
        after = self if relay is None else replace(self, relayed=(*self.relayed, relay))
        g.stack.extend([after, ActivateSquadron(uid, by_command=True)])


@registry.block("activate_squadrons", {}, frozenset({"ship"}))
class ActivateSquadrons(BlockImpl):
    """Activate squadrons with the ship's ``squadron`` points (``SquadronCommand``)."""

    def do(self, r, g, ctx, args, env):
        return Outcome(steps=(SquadronCommand(env["ship"]),))
