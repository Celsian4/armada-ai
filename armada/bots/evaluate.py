"""Position scores for playouts cut off before the game ends (spec 5.5).

A player's *earned* is its score so far plus credit for what it has done to the other side's surviving ships. An
evaluator maps ``(game, player, weights)`` to ``(difference, total)``: earned[player] - earned[other], computed exactly
as the neutral rating always was (so neutral play is unchanged to the last bit), and earned[0] + earned[1], which the
search weights by each player's aggression. An evaluator reads only the (determinized) game and never changes it.
Evaluators are registered by name in ``EVALUATORS``.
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


def earned(game: Game, weights: Mapping[str, float]) -> tuple[float, float]:
    """Each player's score, plus weighted damage and shield losses it has inflicted on the other side's surviving
    ships.

    Destroyed ships are left out of the credit: their points are already in the score.
    """
    cards = game.ctx.cards
    scores = game.result().scores
    damage = [0.0, 0.0]
    shields = [0, 0]
    for ship in game.state.ships:
        if ship.destroyed:
            continue
        card = cards[ship.card_id]
        earner = 1 - ship.owner
        damage[earner] += card.points * (len(ship.faceup) + len(ship.facedown)) / card.hull
        shields[earner] += sum(full - ship.shields[zone] for zone, full in card.shields.items())
    e0, e1 = (scores[p] + weights["damage"] * damage[p] + weights["shields"] * shields[p] for p in (0, 1))
    return e0, e1


def material_rating(game: Game, player: int, weights: Mapping[str, float]) -> tuple[float, float]:
    """``material`` for ``player``, and the total both players have ``earned``."""
    e0, e1 = earned(game, weights)
    return material(game, player, weights), e0 + e1


EVALUATORS: dict[str, Callable[[Game, int, Mapping[str, float]], tuple[float, float]]] = {
    "material": material_rating,
}


# The weight names each evaluator reads; a profile's [search.weights] must have exactly these keys.
EVALUATOR_WEIGHTS: dict[str, tuple[str, ...]] = {"material": ("damage", "shields")}


def check_weights(name: str, weights: Mapping[str, float]) -> None:
    """Raise ``ValueError`` naming the missing and unknown weight keys of evaluator ``name``."""
    wanted = EVALUATOR_WEIGHTS[name]
    missing, unknown = sorted(set(wanted) - weights.keys()), sorted(weights.keys() - set(wanted))
    if missing or unknown:
        parts = ([f"missing {missing}"] if missing else []) + ([f"unknown {unknown}"] if unknown else [])
        raise ValueError(f"evaluator {name!r} weights: {', '.join(parts)}; it takes exactly {sorted(wanted)}")


def get_evaluator(name: str) -> Callable[[Game, int, Mapping[str, float]], tuple[float, float]]:
    try:
        return EVALUATORS[name]
    except KeyError:
        raise ValueError(f"unknown evaluator {name!r}; known: {', '.join(sorted(EVALUATORS))}") from None
