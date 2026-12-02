"""Drawing from a damage deck, and reshuffling the discard pile when the deck runs out (RRG: Damage Cards).

``draw_card`` never refills: a caller that finds the deck empty pushes its own continuation, then
``refill(g, i)`` on top, so the reshuffle (a chance event) resolves before the draw.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Hashable
from dataclasses import dataclass
from random import Random
from typing import TYPE_CHECKING

from armada.engine.events import Event
from armada.engine.steps import Chance, RunResult, Step

if TYPE_CHECKING:
    from armada.engine.game import EngineContext
    from armada.engine.state import DeckState, GameState

RESHUFFLE = "reshuffle"  # chance kind, and the key of its sampler in EngineContext.samplers
DECK_RESHUFFLED = "deck_reshuffled"  # event kind: public, naming the deck but never the new order


def draw_card(g: GameState, deck_index: int) -> str:
    """Take the top card of the deck. Raises ValueError if it is empty: run a ``ReshuffleDeck`` first."""
    deck = g.decks[deck_index]
    if not deck.draw:
        raise ValueError(f"damage deck {deck_index} is empty; reshuffle its discard pile first")
    return deck.draw.pop(0)


def _discards(deck: DeckState) -> list[str]:
    """Both discard piles together, in canonical (sorted) order."""
    return sorted(deck.discard_faceup + deck.discard_facedown)


def refill(g: GameState, deck_index: int) -> ReshuffleDeck:
    """The step that refills an empty deck. Raises ValueError if there are no discards to refill it from."""
    deck = g.decks[deck_index]
    if not deck.discard_faceup and not deck.discard_facedown:
        raise ValueError(f"no damage cards: deck {deck_index} and its discard pile are both empty")
    return ReshuffleDeck(deck_index)


@dataclass(frozen=True)
class ReshuffleDeck(Step):
    """Shuffle the discard pile to form a new deck. The outcome is the new draw order, top first."""

    deck_index: int

    def run(self, g: GameState, ctx: EngineContext) -> RunResult:
        if g.decks[self.deck_index].draw:
            raise ValueError(f"damage deck {self.deck_index} still has cards; reshuffle only when it runs out")
        refill(g, self.deck_index)
        return Chance(RESHUFFLE, None, RESHUFFLE)

    def validate(self, g: GameState, ctx: EngineContext, payload: Hashable) -> None:
        deck = g.decks[self.deck_index]
        if (not isinstance(payload, tuple) or not all(isinstance(c, str) for c in payload)
                or Counter(payload) != Counter(_discards(deck))):
            raise ValueError(f"reshuffle outcome {payload!r} is not an ordering of the discard pile")

    def answer(self, g: GameState, ctx: EngineContext, payload: Hashable) -> None:
        self.validate(g, ctx, payload)
        deck = g.decks[self.deck_index]
        deck.draw[:] = payload
        deck.discard_faceup.clear()
        deck.discard_facedown.clear()
        g.events.append(Event(DECK_RESHUFFLED, tuple(range(len(g.players))), (self.deck_index,)))


def sample_reshuffle(g: GameState, rng: Random) -> tuple[str, ...]:
    """Sampler for ``RESHUFFLE``: the pending ``ReshuffleDeck`` (top of the stack) names the deck."""
    step = g.stack[-1] if g.stack else None
    if not isinstance(step, ReshuffleDeck):
        raise ValueError(f"no reshuffle is pending (top of stack: {step!r})")
    cards = _discards(g.decks[step.deck_index])
    rng.shuffle(cards)
    return tuple(cards)
