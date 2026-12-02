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


# The weight names each evaluator reads; a profile's [search.weights] must have exactly these keys.
EVALUATOR_WEIGHTS: dict[str, tuple[str, ...]] = {"material": ("damage", "shields")}


def check_weights(name: str, weights: Mapping[str, float]) -> None:
    """Raise ``ValueError`` naming the missing and unknown weight keys of evaluator ``name``."""
    wanted = EVALUATOR_WEIGHTS[name]
    missing, unknown = sorted(set(wanted) - weights.keys()), sorted(weights.keys() - set(wanted))
    if missing or unknown:
        parts = ([f"missing {missing}"] if missing else []) + ([f"unknown {unknown}"] if unknown else [])
        raise ValueError(f"evaluator {name!r} weights: {', '.join(parts)}; it takes exactly {sorted(wanted)}")


def get_evaluator(name: str) -> Callable[[Game, int, Mapping[str, float]], float]:
    try:
        return EVALUATORS[name]
    except KeyError:
        raise ValueError(f"unknown evaluator {name!r}; known: {', '.join(sorted(EVALUATORS))}") from None
