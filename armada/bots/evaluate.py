"""Position scores for playouts cut off before the game ends (spec 5.5).

A player's *earned* is its score so far plus credit for what it has done to the other side's surviving ships, plus
credit for the damage it threatens next round (``threat``), and the same two for squadrons (``squadron_credit``). An
evaluator maps ``(game, player, weights)`` to ``(difference, total)``: earned[player] - earned[other] and earned[0] +
earned[1], which the search weights by each player's aggression. An evaluator reads only the (determinized) game and
never changes it. Evaluators are registered by name in ``EVALUATORS``.

The threat term (play styles, Task 7) is what makes a search that is cut off at round end close in: without it,
nothing a ship's speed or course does this round shows before the cutoff, all those options tie and the search stopped
its ships.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import TYPE_CHECKING

from armada.bots.dice_value import die_expected_damage
from armada.bots.squadron_habits import attack_in_reach
from armada.rules.flow.attack import _battery, _dice_at, targets

if TYPE_CHECKING:
    from armada.engine.game import Game


def threat(game: Game, capped: bool = False) -> tuple[float, float]:
    """Each player's threat: for each of its surviving ships, as if it attacked from where it stands, the expected
    damage of its best ``attacks_per_activation`` hull zones, each against its best legal target (in arc, in range, in
    sight; only the dice usable at that range), valued in the target's fleet points per hull point.

    A heuristic: it ignores obstruction (an obstructed attack loses a die), so it slightly overestimates such attacks.
    ``capped``: an attack counts for no more damage than its target has left in the hull zone attacked: the ship's
    remaining hull points and that zone's shields. Each attack is capped by itself, so two may count the same points."""
    ctx, state = game.ctx, game.state
    by_uid = {s.uid: s for s in state.ships}
    out = [0.0, 0.0]
    for ship in state.ships:
        if ship.destroyed:
            continue
        zones = []
        for zone in ctx.ruleset.rules.hull_zones:
            dice = _battery(ctx, ship, zone)
            best = 0.0
            for t in targets(state, ctx, ship.uid, zone):
                target = by_uid[t.defender]
                card = ctx.cards[target.card_id]
                hits = sum(die_expected_damage(ctx, c) for c in _dice_at(ctx, dice, t.range))
                if capped:
                    hull = max(0, card.hull - len(target.faceup) - len(target.facedown))
                    hits = min(hits, hull + target.shields[t.zone])
                best = max(best, hits * card.points / card.hull)
            zones.append(best)
        zones.sort(reverse=True)
        out[ship.owner] += sum(zones[: ctx.ruleset.rules.attacks_per_activation])
    return out[0], out[1]


def _threats(game: Game, weights: Mapping[str, float], capped: bool = False) -> tuple[float, float]:
    """``threat`` when its weight is nonzero; else zeros, without the cost of working it out."""
    return threat(game, capped) if weights["threat"] else (0.0, 0.0)


def squadron_credit(game: Game, weights: Mapping[str, float]) -> tuple[float, float] | None:
    """What each player has done to the other side's surviving squadrons, their points times the share of hull lost,
    plus what its own threaten, each its best target within a move and distance 1 (``attack_in_reach``); both weighted.
    None in a game without squadrons, whose rating has no such term."""
    if not game.state.squadrons:
        return None
    out = [0.0, 0.0]
    for squadron in game.state.squadrons:
        if squadron.destroyed:
            continue
        card = game.ctx.squadron_cards[squadron.card_id]
        out[1 - squadron.owner] += weights["squadron_damage"] * card.points * (card.hull - squadron.hull) / card.hull
        if weights["squadron_threat"]:
            out[squadron.owner] += weights["squadron_threat"] * attack_in_reach(game, squadron.uid)
    return out[0], out[1]


def material(game: Game, player: int, weights: Mapping[str, float], threats: tuple[float, float] | None = None,
             squadrons: tuple[float, float] | None = None) -> float:
    """Raw score difference, plus weighted damage and shield losses of surviving ships, plus the weighted difference
    of the two sides' ``threat``, plus that of their ``squadron_credit`` (pass ``threats`` and ``squadrons`` when
    already worked out).

    Destroyed ships are left out of the damage and shield terms: their points are already in the score.
    """
    c = squadron_credit(game, weights) if squadrons is None else squadrons
    t = _threats(game, weights) if threats is None else threats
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
    ships = (scores[player] - scores[1 - player] + weights["damage"] * damage + weights["shields"] * shields
             + weights["threat"] * (t[player] - t[1 - player]))
    return ships if c is None else ships + (c[player] - c[1 - player])


def earned(game: Game, weights: Mapping[str, float], threats: tuple[float, float] | None = None,
           squadrons: tuple[float, float] | None = None) -> tuple[float, float]:
    """Each player's score, plus weighted damage and shield losses it has inflicted on the other side's surviving
    ships, plus its weighted ``threat``, plus its ``squadron_credit`` (pass ``threats`` and ``squadrons`` when already
    worked out).

    Destroyed ships are left out of the credit: their points are already in the score.
    """
    c = squadron_credit(game, weights) if squadrons is None else squadrons
    t = _threats(game, weights) if threats is None else threats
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
    e0, e1 = (scores[p] + weights["damage"] * damage[p] + weights["shields"] * shields[p] + weights["threat"] * t[p]
              for p in (0, 1))
    return (e0, e1) if c is None else (e0 + c[0], e1 + c[1])


def _rating(game: Game, player: int, weights: Mapping[str, float], threats: tuple[float, float]) -> tuple[float, float]:
    squadrons = squadron_credit(game, weights)
    e0, e1 = earned(game, weights, threats, squadrons)
    return material(game, player, weights, threats, squadrons), e0 + e1


def material_rating(game: Game, player: int, weights: Mapping[str, float]) -> tuple[float, float]:
    """``material`` for ``player``, and the total both players have ``earned``; ``threat`` is worked out once."""
    return _rating(game, player, weights, _threats(game, weights))


def material_capped_rating(game: Game, player: int, weights: Mapping[str, float]) -> tuple[float, float]:
    """``material_rating`` with the ``capped`` threat: threatening a crippled ship is not worth more than what is left
    of it, which could make destroying it look like a loss."""
    return _rating(game, player, weights, _threats(game, weights, capped=True))


EVALUATORS: dict[str, Callable[[Game, int, Mapping[str, float]], tuple[float, float]]] = {
    "material": material_rating,
    "material_capped": material_capped_rating,
}


# The weight names each evaluator reads; a profile's weights ([search.weights], or [planner.weights] for a planner) must
# have exactly these keys.
_MATERIAL_WEIGHTS = ("damage", "shields", "threat", "squadron_damage", "squadron_threat")
EVALUATOR_WEIGHTS: dict[str, tuple[str, ...]] = {"material": _MATERIAL_WEIGHTS, "material_capped": _MATERIAL_WEIGHTS}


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
