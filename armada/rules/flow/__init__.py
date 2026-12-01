"""The built-in flow modules (spec 8, 11) and ``enter``, which modules use to reach each other by slot.

A flow module's name is ``"<slot>.<variant>"`` (such as ``"activation.ship"``). Modules never name each
other in full: they ``enter`` a slot, and the ruleset's flow list decides which variant fills it.
"""

from __future__ import annotations

from typing import TYPE_CHECKING, Any

from armada.rules import registry

if TYPE_CHECKING:
    from armada.engine.game import EngineContext
    from armada.engine.steps import Step


def enter(ctx: EngineContext, slot: str, **args: Any) -> Step:
    """The step that begins the ruleset's module for ``slot``, given that module's keyword arguments."""
    names = [n for n in ctx.ruleset.flow if n.startswith(slot + ".")]
    if len(names) != 1:
        found = "no module" if not names else f"several modules ({', '.join(names)})"
        raise ValueError(f"flow slot {slot!r}: the ruleset lists {found}; it must list exactly one")
    module = registry.FLOW_MODULES[names[0]](ctx)
    if module.begin is None:
        raise ValueError(f"flow module {names[0]!r} cannot be entered: it has no begin step")
    return module.begin(**args)


# Registers the built-in modules; they import ``enter`` from here, so this comes last.
from armada.rules.flow import (  # noqa: F401
    activation, command_phase, end, round, ship_phase, squadron_phase, status_phase,
)
