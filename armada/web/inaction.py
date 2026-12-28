"""The answer of a player whose time is up: as little as the rules allow.

``inaction(game, decision, timeout_dial)`` picks one of the options the decision offers:

- a decision that can be declined (an attack, a further target, a defense token, an accuracy, an effect, a reroll,
  points to spend, added yaw, an optional card choice, a command, a squadron to command, what a squadron does, a way
  to be rid of raid tokens, a critical effect, a pass instead of a ship) is declined;
- a revealed dial is kept, the speed stays what it is, no damage is redirected, and Crew Panic costs the dial
  rather than damage;
- a command dial is set to ``timeout_dial``. Whichever it is, it does nothing by itself: its owner has to use the
  command, and a timeout answers that "not now";
- a decision that takes answers it does not list (where a squadron goes) gets its first suggestion: for a move, the
  spot where the squadron is;
- the course is the straightest one that keeps the ship on the table, by the engine's own account of where the ship
  would end; the straightest of all when none does;
- anything else, a kind of decision this module does not know included, is the first option (the ships to activate
  and the squadrons to activate or to place come in fleet order, so that is the first of them).

It reads the true game and changes nothing. What it reads beyond the decision (the ship's speed and position, the
other ships) lies open on the table.
"""

from __future__ import annotations

from collections.abc import Hashable

from armada.engine.game import Game
from armada.engine.state import ShipState
from armada.engine.steps import Decision
from armada.geometry.overlap import inside_play_area
from armada.geometry.shapes import PlacedShip
from armada.rules.blocks import BLOCK_CHOICE, CHANGE_SPEED, CHOOSE_NONE, CREW_PANIC_DISCARD, REDIRECT_AMOUNT
from armada.rules.flow.activation import DIAL, DIAL_OR_TOKEN, NOT_NOW
from armada.rules.flow.attack import NO_CRITICAL, NO_MORE
from armada.rules.flow.command_phase import SET_DIAL
from armada.rules.flow.maneuver import COURSE, NO_YAW, move_end
from armada.rules.flow.ship_phase import PASS
from armada.rules.windows import DONE

DECLINING = frozenset({PASS, NO_MORE, NO_YAW, CHOOSE_NONE, DONE, NOT_NOW, NO_CRITICAL})
CREW_PANIC = "crew_panic"  # the prompt of that card's ``block_choice``: the name its ``choose`` is written with


def inaction(game: Game, decision: Decision, timeout_dial: str) -> Hashable:
    """The payload to answer ``decision``, ``game``'s pending one, with when its player's time is up (see the module
    docstring); always one of those offered."""
    if not decision.options:  # only an open decision may have none, and the rules always have a spot to suggest
        raise ValueError(f"the decision {decision.kind} suggests no answer to give for a player whose time is up")
    if decision.kind == COURSE:
        return _course(game, decision)
    offered = [option.payload for option in decision.options]
    wanted = _wanted(game, decision, timeout_dial)
    if wanted in offered:
        return wanted
    return next((payload for payload in offered if payload in DECLINING), offered[0])


def _wanted(game: Game, decision: Decision, timeout_dial: str) -> Hashable:
    """The answer the decision's kind calls for, offered or not; None for a kind with none of its own."""
    if decision.kind == SET_DIAL:
        return timeout_dial
    if decision.kind == DIAL_OR_TOKEN:
        return DIAL
    if decision.kind == CHANGE_SPEED:
        return _ship(game, decision).speed
    if decision.kind == REDIRECT_AMOUNT:
        return 0
    if decision.kind == BLOCK_CHOICE and decision.prompt == CREW_PANIC:
        return CREW_PANIC_DISCARD
    return None


def _ship(game: Game, decision: Decision) -> ShipState:
    """The ship a decision's context names."""
    uid = dict(decision.context)["ship"]
    return next(ship for ship in game.state.ships if ship.uid == uid)


def _course(game: Game, decision: Decision) -> Hashable:
    """The straightest course (fewest clicks in all, then the first offered) that leaves the ship on the table."""
    ctx, ship = game.ctx, _ship(game, decision)
    straightest_first = sorted((option.payload for option in decision.options),
                               key=lambda payload: sum(abs(click) for click in payload[1]))
    for payload in straightest_first:  # the first is nearly always the one: the rest are not worked out
        _, clicks, side = payload
        pose, _ = move_end(game.state, ctx, ship, clicks, side)
        if inside_play_area(PlacedShip(ctx.shapes[ship.card_id], pose), ctx.play_area, ctx.measurements.epsilon_mm):
            return payload
    return straightest_first[0]
