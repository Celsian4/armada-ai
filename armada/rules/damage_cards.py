"""Damage card entries (spec 5): a face-up damage card's rules, as entries of kind ``damage_card``.

``[damage_card.<slug>]`` (the slug ``rulesets/data.py`` makes from the card title) belongs to each ship holding
that card face up; a face-down card has no effect. One-shot cards run at ``damage_card.dealt_faceup``, which
``armada.rules.attack.deal_cards`` opens right after the card is placed, binding the card's index in
``ship.faceup``; most end with ``flip_facedown``. Standing entries are read through ``faceup_entries``.

A destroyed ship's cards are discarded, so it contributes nothing, and a window still pending for it does nothing.
"""

from __future__ import annotations

from typing import TYPE_CHECKING

from armada.rules import registry
from armada.rules.attack import DEALT_FACEUP, Bindings
from armada.rules.blocks import BlockImpl, Outcome
from armada.rules.compiler import EntryTemplate
from armada.rules.conditions import _ship, is_squadron
from armada.rules.registry import block

if TYPE_CHECKING:
    from armada.engine.game import EngineContext
    from armada.engine.state import GameState, ShipState

DAMAGE_CARD = registry.entry_kind("damage_card")  # the entry kind of damage cards


@registry.entry_gatherer(DAMAGE_CARD)
def gather_damage_cards(g: GameState, ctx: EngineContext, moment: str, bindings: Bindings) -> tuple:
    """Face-up cards as ``(owner, (slug, ship_uid, index))``: at ``dealt_faceup`` only the bound card; at attack
    moments the attacker's cards; at other moments the bound ship's. Destroyed ships contribute nothing, nor does
    an attacking squadron."""
    bound = dict(bindings)
    role = "attacker" if registry.in_attack(moment) else "ship"
    if role not in bound or is_squadron(g, bound[role]):
        return ()
    ship = _ship(g, bound[role])
    if ship.destroyed:
        return ()
    if moment == DEALT_FACEUP:
        i = bound["card"]
        return ((ship.owner, (ship.faceup[i], ship.uid, i)),) if i < len(ship.faceup) else ()
    return tuple((ship.owner, (card, ship.uid, i)) for i, card in enumerate(ship.faceup))


def faceup_entries(g: GameState, ctx: EngineContext, ship: ShipState) -> tuple[EntryTemplate, ...]:
    """The compiled entries of the ship's face-up cards, in card order (none for a destroyed ship)."""
    if ship.destroyed:
        return ()
    entries = (ctx.ruleset.entries.get(f"{DAMAGE_CARD}.{card}") for card in ship.faceup)
    return tuple(t for t in entries if t is not None)


@block("flip_facedown", {}, frozenset({"ship", "card"}))
class FlipFacedown(BlockImpl):
    """Turn the bound face-up card face down: it goes to the end of the ship's face-down cards."""

    def do(self, r, g, ctx, args, env):
        ship = _ship(g, env["ship"])
        i = env["card"]
        if not ship.destroyed and i < len(ship.faceup):
            ship.facedown.append(ship.faceup.pop(i))
        return Outcome()
