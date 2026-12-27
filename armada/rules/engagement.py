"""Who engages whom: enemy squadrons at distance 1 of each other with nothing between their centres.

Engagement is worked out whenever it is asked about and is no part of the game state. ``engages`` is its one
definition, of two bases on the table; the suggested moves (``armada.rules.spots``) ask it about places too.
"""

from __future__ import annotations

from collections.abc import Callable, Sequence
from functools import lru_cache
from typing import TYPE_CHECKING

from armada.data.config import load_performance
from armada.geometry.primitives import Point
from armada.geometry.ranges import distance_band_of, squadron_attack_distance
from armada.geometry.shapes import Obstacle, PlacedShip, PlacedSquadron
from armada.geometry.sight import line_of_sight
from armada.rules import checks
from armada.rules.conditions import _squadron

if TYPE_CHECKING:
    from armada.data.config import Measurements
    from armada.engine.game import EngineContext
    from armada.engine.observation import Observation
    from armada.engine.state import GameState


def at_distance_1(a: PlacedSquadron, b: PlacedSquadron, m: Measurements) -> bool:
    """Whether bases ``a`` and ``b`` are at distance 1 of each other, whatever lies between."""
    return distance_band_of(squadron_attack_distance(a, b), m) == 1


def _in_sight(a: PlacedSquadron, b: PlacedSquadron, ships: Sequence[PlacedShip], obstacles: Sequence[Obstacle],
              m: Measurements) -> bool:
    return line_of_sight(a, None, b, ships, obstacles, m.epsilon_mm).status == "clear"


def engages(a: PlacedSquadron, b: PlacedSquadron, ships: Sequence[PlacedShip], obstacles: Sequence[Obstacle],
            m: Measurements) -> bool:
    """Whether bases ``a`` and ``b`` of two enemies engage each other, with ``ships`` and ``obstacles`` on the table."""
    return at_distance_1(a, b, m) and _in_sight(a, b, ships, obstacles, m)


def _seen_from(centre: Point, others: tuple[tuple[int, Point], ...], ships: tuple[PlacedShip, ...],
               obstacles: tuple[Obstacle, ...], m: Measurements) -> tuple[int, ...]:
    """The uids of ``others`` (uid and centre) whose centre is in clear sight of ``centre``."""
    here = PlacedSquadron.at(centre, m)
    return tuple(uid for uid, there in others if _in_sight(here, PlacedSquadron.at(there, m), ships, obstacles, m))


# Lines of sight are the slow part, so only they are remembered. The arguments are all that ``_seen_from`` reads, so an
# answer is only ever given to the position it is for, whichever game that is in. Ships and obstacles compare by
# identity, never change, and are kept alive by the entry that names them. (0.0 and -0.0 are one key, and one place.)
# The size comes from performance.toml (cache.engagement_entries), read on the first call; 0 remembers nothing.
@lru_cache(maxsize=None)
def _remembered() -> Callable[..., tuple[int, ...]]:
    return lru_cache(maxsize=load_performance().engagement_cache_entries)(_seen_from)


def clear_engagement_cache() -> None:
    """Forget every answer, and the size of the cache."""
    _remembered.cache_clear()


def engaged_with(g: GameState | Observation, ctx: EngineContext, uid: int) -> tuple[int, ...]:
    """The enemy squadrons that squadron ``uid`` is engaged with, by uid; none for a destroyed one."""
    me, m = _squadron(g, uid), ctx.measurements
    if me.destroyed:
        return ()
    base = me.placed(m)
    near = tuple([(s.uid, s.centre) for s in g.squadrons
                  if s.owner != me.owner and not s.destroyed and at_distance_1(base, s.placed(m), m)])
    if not near:
        return ()
    ships = tuple([s.placed(ctx.shapes) for s in g.ships if not s.destroyed])
    return _remembered()(me.centre, near, ships, g.obstacles, m)


def held(g: GameState | Observation, ctx: EngineContext, uid: int) -> bool:
    """Whether squadron ``uid`` is kept from moving: one that it is engaged with holds (``holds_engaged``), and its
    standing rules do not let it move while engaged with so many."""
    engaged = engaged_with(g, ctx, uid)
    if not any(holds_engaged(g, ctx, other) for other in engaged):
        return False
    free = checks.may(g, ctx, _squadron(g, uid), checks.MOVE_WHILE_ENGAGED)
    return free is None or len(engaged) > free.get("max")


def holds_engaged(g: GameState | Observation, ctx: EngineContext, uid: int) -> bool:
    """Whether squadron ``uid`` keeps those engaged with it from moving and from attacking ships."""
    return not checks.cannot(g, ctx, _squadron(g, uid), checks.HOLD_ENGAGED)
