"""Turn compiled entries into the MomentEntry objects a moment window offers (spec 12.1).

Each entry kind has a gatherer, registered with ``registry.entry_gatherer(kind)``, that names the objects of
that kind present at a moment: ``(owner, object_key)`` pairs, where ``object_key`` is a tuple whose first item
is the entry's name within its kind (``("brace", ship_uid, token_index)`` finds ``defense_token.brace``).
``entries_for`` is what ``EngineContext.entries_for`` holds.
"""

from __future__ import annotations

from collections.abc import Hashable
from typing import TYPE_CHECKING

from armada.rules import registry
from armada.rules.blocks import Bindings, RunBlocks, holds
from armada.rules.flow.activation import COMMAND, command_steps
from armada.rules.windows import MomentEntry

if TYPE_CHECKING:
    from armada.engine.game import EngineContext
    from armada.engine.state import GameState


def entries_for(g: GameState, ctx: EngineContext, moment: str, bindings: Bindings) -> tuple[MomentEntry, ...]:
    """For each gatherer kind (sorted), the gathered objects' entries at ``moment`` whose ``if`` holds.

    An object with no entry at this moment contributes nothing. An entry runs its ``cost`` then its
    ``steps`` (one RunBlocks carries names chosen while paying into the steps). A command entry's step is
    the command flow's ``ResolveCommand``, which runs its halves (``dial``/``token``/``then``).
    """
    bound = tuple(sorted(bindings))
    env = dict(bound)
    out = []
    for kind in sorted(registry.GATHERERS):
        for owner, key in registry.GATHERERS[kind](g, ctx, moment, bound):
            if not isinstance(key, tuple) or not key or not isinstance(key[0], str):
                raise ValueError(f"{kind} gatherer: object key {key!r} must be a tuple naming the entry first")
            t = ctx.ruleset.entries.get(f"{kind}.{key[0]}")
            if t is None or t.when != moment:
                continue
            if t.python is not None:
                raise NotImplementedError(f"{t.id}: python entries are not run yet")
            if t.condition is not None and not holds(t.condition, g, ctx, env):
                continue
            entry_key: Hashable = (t.id, key)
            steps = (command_steps(key, bound) if kind == COMMAND
                     else (RunBlocks(t.id, "cost" if t.cost else "steps", 0, bound),))
            out.append(MomentEntry(key=entry_key, owner=owner, optional=t.optional, limit=t.limit, label=t.id,
                                   steps=steps))
    return tuple(out)
