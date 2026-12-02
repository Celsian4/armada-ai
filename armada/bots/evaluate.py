"""Position scores for playouts cut off before the game ends (spec 5.5).

An evaluator maps ``(game, player, weights)`` to a float, higher being better for ``player``. It reads only the
(determinized) game and never changes it. Evaluators are registered by name in ``EVALUATORS``.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from armada.engine.game import Game


def material(game: Game, player: int, weights: Mapping[str, float]) -> float:
    """Raw score difference, plus weighted damage and shield losses of surviving ships.

    Destroyed ships are left out of both terms: their points are already in the score.
    """
    cards = game.ctx.cards
    scores = game.result().scores
    damage = 0.0
    shields = 0
    for ship in game.state.ships:
        if ship.destroyed:
            continue
        card = cards[ship.card_id]
        sign = 1 if ship.owner != player else -1
        damage += sign * card.points * (len(ship.faceup) + len(ship.facedown)) / card.hull
        shields += sign * sum(full - ship.shields[zone] for zone, full in card.shields.items())
    return scores[player] - scores[1 - player] + weights["damage"] * damage + weights["shields"] * shields


EVALUATORS: dict[str, Callable[[Game, int, Mapping[str, float]], float]] = {"material": material}


def get_evaluator(name: str) -> Callable[[Game, int, Mapping[str, float]], float]:
    try:
        return EVALUATORS[name]
    except KeyError:
        raise ValueError(f"unknown evaluator {name!r}; known: {', '.join(sorted(EVALUATORS))}") from None
