"""Standing checks the flow asks at fixed points (spec 12.5).

Slice 1 has no standing entries, so the checks return the card's own answer. Slice 2 folds
standing entries (``cannot`` / ``modify``) in at the marked hook points.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from armada.engine.game import EngineContext
    from armada.engine.state import GameState, ShipState


def may_spend_accuracy(g: GameState, ctx: EngineContext, ship: ShipState) -> bool:
    # Slice-2 hook: false when a standing entry on this ship says { cannot = "spend_accuracy" }.
    return True


def may_spend_defense_tokens(g: GameState, ctx: EngineContext, ship: ShipState) -> bool:
    """RRG Defense Tokens: a ship at speed 0 cannot spend defense tokens."""
    # Slice-2 hook: false when a standing entry on this ship says { cannot = "spend_defense_tokens" }.
    return ship.speed != 0


def may_recover_shields(g: GameState, ctx: EngineContext, ship: ShipState) -> bool:
    # Slice-2 hook: false when a standing entry on this ship says { cannot = "recover_shields" }.
    return True


def stat(g: GameState, ctx: EngineContext, ship: ShipState, name: str) -> int:
    """The ship's value for a numeric card stat, such as "engineering" or "command"."""
    value = getattr(ctx.cards[ship.card_id], name, None)
    if not isinstance(value, int) or isinstance(value, bool):
        raise ValueError(f"{name!r} is not a numeric ship card stat")
    # Slice-2 hook: add each standing { modify = { stat = name, add = ... } } entry here.
    return value
