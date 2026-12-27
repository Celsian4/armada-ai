"""The built-in flow modules (spec 8, 11) and ``enter``, which modules use to reach each other by slot.

A flow module's name is ``"<slot>.<variant>"`` (such as ``"activation.ship"``). Modules never name each
other in full: they ``enter`` a slot, and the ruleset's flow list decides which variant fills it.
"""

from __future__ import annotations

from armada.rules import registry

# The step that begins the ruleset's module for a slot, given that module's keyword arguments.
enter = registry.enter


# Registers the built-in modules; they import ``enter`` from here, so this comes last.
from armada.rules.flow import (  # noqa: F401
    activation, attack, command_phase, damage, end, maneuver, round, ship_phase, squadron_activation,
    squadron_command, squadron_phase, status_phase,
)

# The entry kinds of damage cards and squadron keywords, and what comes with them, are built-ins too: register them
# wherever the flow modules are, so compiling a ruleset never depends on import order.
import armada.rules.damage_cards  # noqa: E402, F401
import armada.rules.keywords  # noqa: E402, F401
