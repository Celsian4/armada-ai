"""What dice are worth to a bot: the damage they do on average, from the ruleset's dice data."""

from __future__ import annotations

from typing import TYPE_CHECKING

from armada.data.cards import BATTERY_COLORS

if TYPE_CHECKING:
    from armada.engine.game import EngineContext

# id of a ruleset's dice data -> (that data, (color, whether critical icons count) -> mean)
_DIE_DAMAGE: dict[int, tuple[object, dict[tuple[str, bool], float]]] = {}


def die_expected_damage(ctx: EngineContext, color: str, criticals: bool = True) -> float:
    """Mean hit icons on one face of a ``color`` die, and critical icons where those count, from the ruleset's dice
    data (cached per ruleset)."""
    dice = ctx.ruleset.dice
    held = _DIE_DAMAGE.get(id(dice))
    if held is None or held[0] is not dice:  # the entry keeps its data alive, so an id is never reused under it
        table = {(color_, crits): sum(dice.icons[f].get("hit", 0) + crits * dice.icons[f].get("crit", 0)
                                      for f in spec.faces) / len(spec.faces)
                 for color_, spec in dice.dice.items() for crits in (True, False)}
        held = _DIE_DAMAGE[id(dice)] = (dice, table)
    return held[1][color, criticals]


def expected_damage(ctx: EngineContext, dice: tuple[int, int, int], criticals: bool = True) -> float:
    """Expected damage of a pool of ``dice`` counts in ``BATTERY_COLORS`` order (red, blue, black)."""
    return sum(n * die_expected_damage(ctx, c, criticals) for c, n in zip(BATTERY_COLORS, dice) if n)


def attack_damage(ctx: EngineContext, dice: tuple[str, ...], criticals: bool, obstructed: bool = False) -> float:
    """Expected damage of an attack with these ``dice``, one color each; an obstructed one loses its weakest die."""
    each = sorted(die_expected_damage(ctx, c, criticals) for c in dice)
    return sum(each[1:] if obstructed else each)
