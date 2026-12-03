"""Position scores for playouts cut off before the game ends (spec 5.5).

A player's *earned* is its score so far plus credit for what it has done to the other side's surviving ships, plus
credit for the damage it threatens next round (``threat``). An evaluator maps ``(game, player, weights)`` to
``(difference, total)``: earned[player] - earned[other] and earned[0] + earned[1], which the search weights by each
player's aggression. An evaluator reads only the (determinized) game and never changes it. Evaluators are registered by
name in ``EVALUATORS``.

The threat term (play styles, Task 7) is what makes a search that is cut off at round end close in: without it,
nothing a ship's speed or course does this round shows before the cutoff, all those options tie and the search stopped
its ships.
"""

from __future__ import annotations

from collections.abc import Callable, Mapping
from typing import TYPE_CHECKING

from armada.bots.escape import Escape, escape_level, navigate_ready
from armada.bots.habits import die_expected_damage
from armada.rules.flow.attack import _battery, _dice_at, targets

if TYPE_CHECKING:
    from armada.engine.game import Game


def threat(game: Game) -> tuple[float, float]:
    """Each player's threat: for each of its surviving ships, as if it attacked from where it stands, the expected
    damage of its best ``attacks_per_activation`` hull zones, each against its best legal target (in arc, in range, in
    sight; only the dice usable at that range), valued in the target's fleet points per hull point.

    A heuristic: it ignores obstruction (an obstructed attack loses a die), so it slightly overestimates such attacks."""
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
                card = ctx.cards[by_uid[t.defender].card_id]
                hits = sum(die_expected_damage(ctx, c) for c in _dice_at(ctx, dice, t.range))
                best = max(best, hits * card.points / card.hull)
            zones.append(best)
        zones.sort(reverse=True)
        out[ship.owner] += sum(zones[: ctx.ruleset.rules.attacks_per_activation])
    return out[0], out[1]


def _threats(game: Game, weights: Mapping[str, float]) -> tuple[float, float]:
    """``threat`` when its weight is nonzero; else zeros, without the cost of working it out."""
    return threat(game) if weights["threat"] else (0.0, 0.0)


def _escape_costs(game: Game, weights: Mapping[str, float], command: str | None) -> tuple[float, float]:
    """Points each player's surviving ships are charged for being unable to stay on the table next round: ``trapped``
    weight times the points of a ship no course (navigate included) keeps on, ``needs_navigate`` weight times those of
    a ship only a navigate would save and that has none ready. Zeros when ``command`` is None or both weights are 0."""
    cost = [0.0, 0.0]
    if command is None or not (weights["trapped"] or weights["needs_navigate"]):
        return cost[0], cost[1]
    ctx = game.ctx
    for ship in game.state.ships:
        if ship.destroyed:
            continue
        level = escape_level(ctx, ship, command)
        if level is Escape.TRAPPED:
            cost[ship.owner] += weights["trapped"] * ctx.cards[ship.card_id].points
        elif level is Escape.NEEDS_NAVIGATE and not navigate_ready(ship, command):
            cost[ship.owner] += weights["needs_navigate"] * ctx.cards[ship.card_id].points
    return cost[0], cost[1]


def material(game: Game, player: int, weights: Mapping[str, float],
             threats: tuple[float, float] | None = None, escape_command: str | None = None,
             escapes: tuple[float, float] | None = None) -> float:
    """Raw score difference, plus weighted damage and shield losses of surviving ships, plus the weighted difference
    of the two sides' ``threat`` (pass ``threats`` when already worked out), minus the escape cost of the player's
    ships plus that of the other side's (see ``_escape_costs``; pass ``escapes`` when already worked out).

    Destroyed ships are left out of the damage and shield terms: their points are already in the score.
    """
    t = _threats(game, weights) if threats is None else threats
    x = _escape_costs(game, weights, escape_command) if escapes is None else escapes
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
    return (scores[player] - scores[1 - player] + weights["damage"] * damage + weights["shields"] * shields
            + weights["threat"] * (t[player] - t[1 - player]) - x[player] + x[1 - player])


def earned(game: Game, weights: Mapping[str, float], threats: tuple[float, float] | None = None,
           escape_command: str | None = None, escapes: tuple[float, float] | None = None) -> tuple[float, float]:
    """Each player's score, plus weighted damage and shield losses it has inflicted on the other side's surviving
    ships, plus its weighted ``threat`` (pass ``threats`` when already worked out), plus the escape cost of the OTHER
    side's ships (see ``_escape_costs``; pass ``escapes`` when already worked out). A trapped or needs-navigate ship is
    modelled as a likely loss, credited to its opponent like damage, so that the search's aggression-weighted total
    also drops for a side's own trapped ship (subtracting from the owner's own earned would reverse it for a
    negative aggression).

    Destroyed ships are left out of the credit: their points are already in the score.
    """
    t = _threats(game, weights) if threats is None else threats
    x = _escape_costs(game, weights, escape_command) if escapes is None else escapes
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
    e0, e1 = (scores[p] + weights["damage"] * damage[p] + weights["shields"] * shields[p] + weights["threat"] * t[p] + x[1 - p]
              for p in (0, 1))
    return e0, e1


def material_rating(game: Game, player: int, weights: Mapping[str, float],
                    escape_command: str | None = None) -> tuple[float, float]:
    """``material`` for ``player``, and the total both players have ``earned``; ``threat`` and the escape costs are
    worked out once. ``escape_command`` None skips the escape terms."""
    t = _threats(game, weights)
    x = _escape_costs(game, weights, escape_command)
    e0, e1 = earned(game, weights, t, escapes=x)
    return material(game, player, weights, t, escapes=x), e0 + e1


EVALUATORS: dict[str, Callable[..., tuple[float, float]]] = {
    "material": material_rating,
}


# The weight names each evaluator reads; a profile's [search.weights] must have exactly these keys.
EVALUATOR_WEIGHTS: dict[str, tuple[str, ...]] = {"material": ("damage", "shields", "threat", "trapped", "needs_navigate")}


def check_weights(name: str, weights: Mapping[str, float]) -> None:
    """Raise ``ValueError`` naming the missing and unknown weight keys of evaluator ``name``."""
    wanted = EVALUATOR_WEIGHTS[name]
    missing, unknown = sorted(set(wanted) - weights.keys()), sorted(weights.keys() - set(wanted))
    if missing or unknown:
        parts = ([f"missing {missing}"] if missing else []) + ([f"unknown {unknown}"] if unknown else [])
        raise ValueError(f"evaluator {name!r} weights: {', '.join(parts)}; it takes exactly {sorted(wanted)}")


def get_evaluator(name: str) -> Callable[..., tuple[float, float]]:
    try:
        return EVALUATORS[name]
    except KeyError:
        raise ValueError(f"unknown evaluator {name!r}; known: {', '.join(sorted(EVALUATORS))}") from None
