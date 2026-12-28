"""Asking about spots: what a squadron put at a spot would do there, before anyone answers with it.

Legality comes only from the engine: a spot is legal when the step that asks for one accepts it (``Step.validate``),
and otherwise ``reason`` is one of the short reasons of ``armada.rules.spots``. ``preview_spot`` never raises for any
input and never changes the game.

``waiting`` names the squadrons that are off the table while a ship's player has moved over them: they stand where they
stood, under the ship, until they are placed, and engage nobody meanwhile.

``SPOT_REFUSALS`` says each reason in a whole sentence, for whoever shows it to a person: the website, the developer
display and the terminal.
"""

from __future__ import annotations

import math
from collections.abc import Hashable, Iterable
from typing import Any

from armada.engine.game import EngineContext, Game
from armada.engine.observation import Observation
from armada.engine.state import GameState
from armada.engine.steps import Decision, Step
from armada.rules.engagement import engaged_with
from armada.rules.flow.attack_targets import squadron_attack_choices
from armada.rules.flow.squadron_overlap import PlaceOverlapped, PlaceSquadron
from armada.rules.registry import SPOT_OPTION
from armada.rules.spots import (LEAVES_NO_ROOM, NOT_A_SPOT, NOT_TOUCHING, OFF_TABLE, OVERLAPS_SHIP, OVERLAPS_SQUADRON,
                                TOO_FAR, Spot, spot_of)

NOT_ASKED = "not_asked"  # the reason when the pending decision asks for no spot
# Why a spot is refused, by the reason the rules give for it.
SPOT_REFUSALS = {
    NOT_A_SPOT: "A spot is two numbers, the place on the table of the middle of the squadron's base.",
    OFF_TABLE: "The whole of the squadron's base must be on the table.",
    TOO_FAR: "That is farther than the squadron can move.",
    OVERLAPS_SHIP: "The squadron's base would overlap a ship there.",
    OVERLAPS_SQUADRON: "The squadron's base would overlap another squadron there.",
    NOT_TOUCHING: "The squadron must touch the ship that moved over it or, with no room there, a squadron beside that "
                  "ship; with no room there either, only the nearest free place will do.",
    LEAVES_NO_ROOM: "There the squadron would take the room beside the ship that another one still needs.",
}


def waiting(stack: Iterable[Step]) -> frozenset[int]:
    """The uids of the squadrons a ship moved over that are still to be placed, by the steps to run."""
    return frozenset(uid for step in stack if isinstance(step, (PlaceOverlapped, PlaceSquadron))
                     for uid in step.waiting)


def as_spot(x: Any, y: Any) -> Spot:
    """The spot (x, y) as the rules take it, when both are finite numbers (JSON's: true and false are none); else
    ValueError(NOT_A_SPOT)."""
    if all(type(value) in (int, float) for value in (x, y)):
        try:
            spot = float(x), float(y)
        except OverflowError:  # a whole number no float can hold
            pass
        else:
            if all(map(math.isfinite, spot)):
                return spot
    raise ValueError(NOT_A_SPOT)


def why_refused(facts: GameState | Observation, ctx: EngineContext, payload: Hashable) -> str | None:
    """Why the step that asks an open decision does not take ``payload``: its short reason, or None when it does."""
    try:
        facts.stack[-1].validate(facts, ctx, payload)  # type: ignore[arg-type]  # reads what both have
    except ValueError as e:
        return str(e)
    return None


def _result(reason: str | None, engages: Iterable[int] = (), attacks: Iterable[int] = ()) -> dict[str, Any]:
    return {"legal": reason is None, "reason": reason, "engages": sorted(engages), "attacks": sorted(attacks)}


def preview_spot(game: Game, x: float, y: float) -> dict[str, Any]:
    """The spot (x, y) for the squadron the pending decision asks about: legal or why not and, when it is legal, the
    uids of the enemy squadrons it would be engaged with there and of the enemy ships and squadrons it could attack
    from there if it attacked next."""
    asked = game.current()
    if not isinstance(asked, Decision) or not asked.open:
        return _result(NOT_ASKED)
    payload = (SPOT_OPTION, x, y)
    reason = why_refused(game.state, game.ctx, payload)
    if reason is not None:
        return _result(reason)
    uid = dict(asked.context)["squadron"]
    there = game.clone().state
    off_table = waiting(there.stack) - {uid}
    there.squadrons = [s for s in there.squadrons if s.uid not in off_table]
    next(s for s in there.squadrons if s.uid == uid).centre = spot_of(payload)
    return _result(None, engaged_with(there, game.ctx, uid),
                   {choice.defender for choice in squadron_attack_choices(there, game.ctx, uid)})
