"""damage.standard: a ship suffers damage, and is destroyed when its damage cards reach its hull (spec 8.3 step 5;
RRG Damage, Destroyed Ships).

Each point of damage on a hull zone takes one of its shields; the rest is dealt as damage cards, face down unless
the first ones are to be face up (the standard critical effect). Damage cards come from the owner's deck, which is
reshuffled when it runs out. A ship whose face-up and face-down cards together reach its hull value is destroyed:
its cards go to the discard piles, its tokens and dials are removed, the opponent scores its fleet points, and the
end module checks at once whether a fleet is gone.

A ship's destruction can be held (``hold_destruction``) until ``ReleaseDestruction`` runs: a ship that will answer an
attack with a salvo fires before it is destroyed. While any ship is held, no fleet is checked either.

The helpers return the steps still to run (a deal can wait for a reshuffle), like the card helpers in
``armada.rules.attack``; the caller pushes them. Attack and blocks reach this module through the ``damage`` slot.
"""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from armada.engine.events import Event
from armada.engine.steps import RunResult, Step
from armada.rules import registry
from armada.rules.attack import DealCards
from armada.rules.conditions import _ship
from armada.rules.flow import enter

if TYPE_CHECKING:
    from armada.engine.game import EngineContext
    from armada.engine.state import GameState

SHIP_DESTROYED = "ship_destroyed"  # event kind
HOLD = "hold_destruction"  # g.bindings key head: (HOLD, uid) while ship ``uid`` cannot be destroyed yet


def _damage(g: GameState, uid: int, zone: str | None, amount: int, faceup: int) -> tuple[Step, ...]:
    """``amount`` damage: shields of ``zone`` first (none without a zone), then cards, the first ``faceup`` of
    them face up; then the destruction check."""
    ship = _ship(g, uid)
    taken = min(ship.shields[zone], amount) if zone is not None else 0
    if zone is not None:
        ship.shields[zone] -= taken
    cards = amount - taken
    if cards <= 0:
        return ()
    up = min(faceup, cards)
    deals = ((DealCards(uid, up, True),) if up else ()) + ((DealCards(uid, cards - up, False),) if cards > up else ())
    return deals + (CheckDestroyed(uid),)


def apply_damage(g: GameState, defender_uid: int, zone: str, amount: int, *, first_faceup: bool) -> tuple[Step, ...]:
    """``amount`` damage on ``zone`` of ship ``defender_uid``: shields there first, then damage cards (the first
    face up if ``first_faceup``). Shields change now; returns the deal and destruction steps to push, in order."""
    return _damage(g, defender_uid, zone, amount, 1 if first_faceup else 0)


@dataclass(frozen=True)
class Damage(Step):
    """The damage module's begin step: ``amount`` damage on ``zone`` (or straight to cards without a zone),
    the first ``faceup`` cards dealt face up."""

    ship: int
    amount: int
    zone: str | None = None
    faceup: int = 0

    def run(self, g: GameState, ctx: EngineContext) -> RunResult:
        g.stack.extend(reversed(_damage(g, self.ship, self.zone, self.amount, self.faceup)))
        return None


def destroy(g: GameState, ctx: EngineContext, uid: int) -> None:
    """Destroy the ship: discard its damage cards, remove its tokens and dials, and score it for the opponent."""
    ship = _ship(g, uid)
    deck = g.decks[g.deck_of_player[ship.owner]]
    deck.discard_faceup.extend(ship.faceup)
    deck.discard_facedown.extend(ship.facedown)
    ship.faceup.clear()
    ship.facedown.clear()
    ship.tokens.clear()
    ship.dials.clear()
    ship.command_tokens.clear()
    ship.revealed_dial = None
    ship.destroyed = True
    g.players[1 - ship.owner].score += ctx.cards[ship.card_id].points
    g.events.append(Event(SHIP_DESTROYED, tuple(range(len(g.players))), (uid,)))


def hold_destruction(g: GameState, uid: int) -> None:
    """Keep ship ``uid`` from being destroyed by its damage cards until ``ReleaseDestruction(uid)`` runs."""
    g.bindings[(HOLD, uid)] = True


def _holding(g: GameState) -> bool:
    """Whether any ship's destruction is held."""
    return any(isinstance(k, tuple) and k[0] == HOLD for k in g.bindings)


@dataclass(frozen=True)
class CheckDestroyed(Step):
    """Destroy the ship if its damage cards reach its hull; then the end module checks the fleets at once.

    Nothing while the ship's destruction is held; while another ship's is, the fleets are checked at its release."""

    ship: int

    def run(self, g: GameState, ctx: EngineContext) -> RunResult:
        ship = _ship(g, self.ship)
        if ship.destroyed or (HOLD, self.ship) in g.bindings:
            return None
        if len(ship.faceup) + len(ship.facedown) < ctx.cards[ship.card_id].hull:
            return None
        destroy(g, ctx, self.ship)
        if not _holding(g):
            g.stack.append(enter(ctx, "end"))
        return None


@dataclass(frozen=True)
class ReleaseDestruction(Step):
    """End the hold on the ship's destruction: destroy it now if its damage cards reach its hull, then check the
    fleets (another ship may have been destroyed meanwhile)."""

    ship: int

    def run(self, g: GameState, ctx: EngineContext) -> RunResult:
        g.bindings.pop((HOLD, self.ship), None)
        g.stack.extend([enter(ctx, "end"), CheckDestroyed(self.ship)])
        return None


def begin(ship: int, amount: int, zone: str | None = None, faceup: int = 0) -> Step:
    return Damage(ship, amount, zone, faceup)


@registry.flow_module("damage.standard")
def _module(ctx: EngineContext) -> registry.FlowModule:
    return registry.FlowModule("damage.standard", begin=begin)
