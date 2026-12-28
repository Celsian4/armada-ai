"""Turn compiled entries into the MomentEntry objects a moment window offers (spec 12.1).

Each entry kind has a gatherer, registered with ``registry.entry_gatherer(kind)``, that names the objects of
that kind present at a moment: ``(owner, object_key)`` pairs, where ``object_key`` is a tuple whose first item
is the entry's name within its kind (``("brace", ship_uid, token_index)`` finds ``defense_token.brace``).
``entries_for`` is what ``EngineContext.entries_for`` holds.

How an entry runs is per kind too: a kind may register a step builder with ``registry.entry_steps(kind)`` (the
command flow does, so commands ask which halves to spend); any other entry runs its ``cost`` then its ``steps``.
Entries that apply at one moment come in the order they state (``order``, 0 if they say nothing); those of one order by
kind, then as their gatherer names them.
The window runs the mandatory entries before it offers the optional ones (``armada.rules.windows``), so an order counts
only within each of the two: Assault states none and still comes after AI, Adept and Swarm, because it is optional.
A kind with names of its own (``registry.entry_kind``) has them bound for its entries, worked out from the object.
"""

from __future__ import annotations

from collections.abc import Hashable
from typing import TYPE_CHECKING

from armada.rules import registry
from armada.rules.blocks import Bindings, RunBlocks, holds
from armada.rules.windows import MomentEntry

if TYPE_CHECKING:
    from armada.engine.game import EngineContext
    from armada.engine.state import GameState


def _with_own_names(g: GameState, ctx: EngineContext, kind: str, key: tuple, bound: Bindings) -> Bindings:
    """``bound`` with the names that entry kind ``kind`` binds for the object ``key``."""
    names = registry.ENTRY_KINDS.get(kind)
    if not names:
        return bound
    return tuple(sorted((*bound, *zip(names, registry.ENTRY_BINDINGS[kind](g, ctx, key), strict=True))))


def entries_for(g: GameState, ctx: EngineContext, moment: str, bindings: Bindings) -> tuple[MomentEntry, ...]:
    """The gathered objects' entries at ``moment`` whose ``if`` holds: by their ``order``, then by gatherer kind.

    An object with no entry at this moment contributes nothing. An entry runs its ``cost`` then its
    ``steps`` (one RunBlocks carries names chosen while paying into the steps), unless its kind registered a
    step builder.
    """
    bound = tuple(sorted(bindings))
    out: list[tuple[int, MomentEntry]] = []
    for kind in sorted(registry.GATHERERS):
        for owner, key in registry.GATHERERS[kind](g, ctx, moment, bound):
            if not isinstance(key, tuple) or not key or not isinstance(key[0], str):
                raise ValueError(f"{kind} gatherer: object key {key!r} must be a tuple naming the entry first")
            t = ctx.ruleset.entries.get(f"{kind}.{key[0]}")
            if t is None or moment not in t.moments:
                continue
            names = _with_own_names(g, ctx, kind, key, bound)
            if t.condition is not None and not holds(t.condition, g, ctx, dict(names)):
                continue
            entry_key: Hashable = (t.id, key)
            build = registry.ENTRY_STEPS.get(kind)
            steps = (build(t, key, names) if build is not None
                     else (RunBlocks(t.id, "cost" if t.cost else "steps", 0, names),))
            out.append((t.order, MomentEntry(key=entry_key, owner=owner, optional=t.optional, limit=t.limit,
                                             label=t.id, steps=steps)))
    return tuple([entry for _, entry in sorted(out, key=lambda found: found[0])])
