"""What an option of a decision is about, as named fields, so a page never reads an option's label.

The engine's option payloads are small values whose meaning comes from the step that offers them: a tagged tuple
(``("ship", 3)``, ``("zone", "front")``, ``("course", (1, 0), "left")``), or a bare value whose meaning is the
decision's kind (``2`` is a speed for ``change_speed`` and a die of the pool for a ``block_choice`` of
``attack_die``). ``option_fields`` names what the payload refers to: a ``kind`` and the fields ``FIELDS_BY_KIND``
lists for it. A payload this module has no meaning for is ``{"kind": "value"}``: the scene sends every option's
``payload`` as it is beside these fields, so nothing is lost, and nothing is guessed at.

Nothing here reads the game: a payload is part of the decision, which its player may see in full.
"""

from __future__ import annotations

from collections.abc import Hashable
from typing import Any

from armada.engine.game import EngineContext
from armada.engine.records import _encode
from armada.engine.steps import Decision
from armada.rules.blocks import BLOCK_CHOICE, CHANGE_SPEED, REDIRECT_AMOUNT, SPEND_POINTS
from armada.rules.flow.activation import DIAL_OR_TOKEN, DISCARD_COMMAND_TOKEN, USE_COMMAND
from armada.rules.flow.attack import CRITICAL_EFFECT
from armada.rules.flow.command_phase import SET_DIAL
from armada.rules.windows import USE_EFFECT

VALUE = "value"  # the kind of a payload with no meaning known here

# The fields of a tagged payload ``(tag, *values)``, by its tag: the kind is the tag.
_TAGGED: dict[str, tuple[str, ...]] = {
    "ship": ("ship",),  # a ship's uid
    "zone": ("zone",),  # a hull zone
    "token": ("token_index",),  # an index into the defender's ``tokens``
    "die": ("color",),  # a die of that color, not yet rolled (removed from an obstructed attack)
    "joint": ("joint",),  # a joint of the maneuver tool, counted from 0
    "course": ("clicks", "side"),  # the clicks of each joint (positive turns left) and the tool's side
    "obstacle": ("obstacle",),  # an index into the scene's ``obstacles``
    "faceup": ("card_index", "card"),  # the ship's face-up damage card at that index, and its name
    "facedown": ("card_index",),  # the ship's face-down damage card at that index
    "pass": (), "none": (), "done": (),
}
# The one field of a bare payload, by the kind of the decision that offers it: the kind is the field's name.
_BARE: dict[str, str] = {
    SET_DIAL: "command", DISCARD_COMMAND_TOKEN: "command",
    DIAL_OR_TOKEN: "choice", USE_COMMAND: "choice",  # "dial", "token", "both", "not_now"
    CRITICAL_EFFECT: "effect",  # "standard", "none"
    CHANGE_SPEED: "speed", REDIRECT_AMOUNT: "amount",
}
# A bare payload of a ``block_choice``, by what is chosen (the decision's prompt): (kind, field).
_CHOSEN: dict[str, tuple[str, str]] = {
    "attack_die": ("pool_die", "die_index"),  # an index into the attack's ``pool``
    "color_in_pool": ("color", "color"),
    "hull_zone": ("zone", "zone"), "adjacent_hull_zone": ("zone", "zone"),
    "joint": ("joint", "joint"),
}
ITEM, ENTRY = "item", "entry"
# Every kind ``option_fields`` gives, with the fields that come with it.
FIELDS_BY_KIND: dict[str, tuple[str, ...]] = {
    **_TAGGED, **{field: (field,) for field in _BARE.values()}, **{kind: (field,) for kind, field in _CHOSEN.values()},
    ITEM: ("cost", "item"),  # a line of a ``spend_points`` menu: what it costs and what it does
    ENTRY: ("entry", "key"),  # a rules entry offered at a moment: its id and the object it belongs to
    VALUE: (),
}


def option_fields(ctx: EngineContext, decision: Decision, payload: Hashable) -> dict[str, Any]:
    """``payload`` of an option of ``decision`` as ``{"kind": ..., <the kind's fields>}``, JSON-safe."""
    if isinstance(payload, tuple):
        named = _tuple_fields(decision, payload)
    else:
        named = _bare_fields(ctx, decision, payload)
    return {"kind": VALUE} if named is None else _encode(named)


def _tuple_fields(decision: Decision, payload: tuple) -> dict[str, Any] | None:
    if decision.kind == USE_EFFECT and len(payload) == 2 and isinstance(payload[0], str) \
            and isinstance(payload[1], tuple):
        return {"kind": ENTRY, "entry": payload[0], "key": list(_encode(payload[1]))}
    if decision.kind == SPEND_POINTS and len(payload) == 2 and _is_int(payload[0]) and isinstance(payload[1], str):
        return {"kind": ITEM, "cost": payload[0], "item": payload[1]}
    if not payload or not isinstance(payload[0], str):
        return None
    tag, values = payload[0], payload[1:]
    names = _TAGGED.get(tag)
    if names is None or len(names) != len(values):
        return None
    return {"kind": tag, **{name: list(v) if isinstance(v, tuple) else v for name, v in zip(names, values)}}


def _bare_fields(ctx: EngineContext, decision: Decision, payload: Hashable) -> dict[str, Any] | None:
    field = _BARE.get(decision.kind)
    if field is not None:
        return {"kind": field, field: payload}
    if decision.kind != BLOCK_CHOICE:
        return None
    chosen = _CHOSEN.get(decision.prompt)
    if chosen is not None:
        return {"kind": chosen[0], chosen[1]: payload}
    if payload in ctx.ruleset.rules.hull_zones:  # the shield blocks offer hull zones under prompts of their own
        return {"kind": "zone", "zone": payload}
    return None


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)
