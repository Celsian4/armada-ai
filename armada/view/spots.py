"""Asking about spots: what a squadron put at a spot would do there, before anyone answers with it.

Legality comes only from the engine: a spot is legal when the step that asks for one accepts it (``Step.validate``),
and otherwise ``reason`` is one of the short reasons of ``armada.rules.spots``. ``preview_spot`` never raises for any
input and never changes the game.

``waiting`` names the squadrons that are off the table while a ship's player has moved over them: they stand where they
stood, under the ship, until they are placed, and engage nobody meanwhile.
"""

from __future__ import annotations

from collections.abc import Iterable
from typing import Any

from armada.engine.game import Game
from armada.engine.steps import Decision, Step
from armada.rules.engagement import engaged_with
from armada.rules.flow.attack_targets import squadron_attack_choices
from armada.rules.flow.squadron_overlap import PlaceOverlapped, PlaceSquadron
from armada.rules.registry import SPOT_OPTION
from armada.rules.spots import spot_of

NOT_ASKED = "not_asked"  # the reason when the pending decision asks for no spot


def waiting(stack: Iterable[Step]) -> frozenset[int]:
    """The uids of the squadrons a ship moved over that are still to be placed, by the steps to run."""
    return frozenset(uid for step in stack if isinstance(step, (PlaceOverlapped, PlaceSquadron))
                     for uid in step.waiting)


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
    try:
        game.state.stack[-1].validate(game.state, game.ctx, payload)
    except ValueError as e:
        return _result(str(e))
    uid = dict(asked.context)["squadron"]
    there = game.clone().state
    off_table = waiting(there.stack) - {uid}
    there.squadrons = [s for s in there.squadrons if s.uid not in off_table]
    next(s for s in there.squadrons if s.uid == uid).centre = spot_of(payload)
    return _result(None, engaged_with(there, game.ctx, uid),
                   {choice.defender for choice in squadron_attack_choices(there, game.ctx, uid)})
