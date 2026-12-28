"""What an option of a decision is about, as named fields, so a page never reads an option's label.

The engine's option payloads are small values whose meaning comes from the step that offers them: a tagged tuple
(``("ship", 3)``, ``("zone", "front")``, ``("course", (1, 0), "left")``), or a bare value whose meaning is the
decision's kind (``2`` is a speed for ``change_speed`` and a die of the pool for a ``block_choice`` of
``attack_die``). One tag has two meanings: ``("token", 0)`` is a defense token, and ``("token", "repair")`` of
``clear_raid_tokens`` a command token. ``option_fields`` names what the payload refers to: a ``kind`` and the fields
``FIELDS_BY_KIND`` lists for it. A payload this module has no meaning for is ``{"kind": "value"}``: the scene sends
every option's ``payload`` as it is beside these fields, so nothing is lost, and nothing is guessed at. The two choices
of the damage cards Comm Noise and Crew Panic, and those of a command and of one's own defense token, are left so on
purpose: their labels and prompts say what they are.

Nothing here reads the game: a payload is part of the decision, which its player may see in full.
"""

from __future__ import annotations

from collections.abc import Hashable
from typing import Any

from armada.engine.game import EngineContext
from armada.engine.records import _encode
from armada.engine.steps import Decision
from armada.rules.attack import FACEDOWN, FACEUP
from armada.rules.blocks import (
    ADJACENT_HULL_ZONE, ATTACK_DIE, BLOCK_CHOICE, CHANGE_SPEED, CHOOSE_NONE, COLOR_IN_POOL, HULL_ZONE, JOINT,
    LOSE_MOST_SHIELDED_ZONE, REDIRECT_AMOUNT, REMOVE_DIE_TO_ROLL, REROLL_DICE, SPEND_POINTS,
)
from armada.rules.flow.activation import (
    CLEAR_RAID_TOKENS, DIAL, DIAL_OR_TOKEN, DISCARD_COMMAND_TOKEN, TOKEN, USE_COMMAND,
)
from armada.rules.flow.attack import CRITICAL_EFFECT, DEFENDING_ZONE, NO_MORE, RANGES
from armada.rules.flow.command_phase import SET_DIAL
from armada.rules.flow.maneuver import NO_YAW, OBSTACLE
from armada.rules.flow.ship_phase import PASS
from armada.rules.flow.squadron_activation import ATTACK, MOVE
from armada.rules.keywords import RAID_COMMAND, SPEND_DIE_FOR_RAID
from armada.rules.registry import (
    COURSE_OPTION, DIE_OPTION, JOINT_OPTION, SHIP_OPTION, SPOT_OPTION, SQUADRON_OPTION, TOKEN_OPTION, ZONE_OPTION,
)
from armada.rules.windows import DONE, USE_EFFECT

VALUE = "value"  # the kind of a payload with no meaning known here
RANGE = "range"  # the attack range of a defending hull zone offered, beside its ``zone``

# The fields of a tagged payload ``(tag, *values)``, by its tag: the kind is the tag. The tags are the engine's.
_TAGGED: dict[str, tuple[str, ...]] = {
    SHIP_OPTION: ("ship",),  # a ship's uid
    SQUADRON_OPTION: ("squadron",),  # a squadron's uid
    SPOT_OPTION: ("x", "y"),  # where a squadron's centre goes, in mm; on a decision that takes other spots too
    MOVE: (), ATTACK: (),  # what an activated squadron does
    ZONE_OPTION: ("zone",),  # a hull zone
    TOKEN_OPTION: ("token_index",),  # an index into the defender's ``tokens``
    DIE_OPTION: ("color",),  # a die of that color, not yet rolled (removed from an obstructed attack)
    JOINT_OPTION: ("joint",),  # a joint of the maneuver tool, counted from 0
    COURSE_OPTION: ("clicks", "side"),  # the clicks of each joint (positive turns left) and the tool's side
    OBSTACLE: ("obstacle",),  # an index into the scene's ``obstacles``
    FACEUP: ("card_index", "card"),  # the ship's face-up damage card at that index, and its name
    FACEDOWN: ("card_index",),  # the ship's face-down damage card at that index
    **{declining[0]: () for declining in (PASS, NO_MORE, NO_YAW, CHOOSE_NONE, DONE)},  # "pass", "none", "done"
}
# The one field of a bare payload, by the kind of the decision that offers it: the kind is the field's name.
_BARE: dict[str, str] = {
    SET_DIAL: "command", DISCARD_COMMAND_TOKEN: "command", RAID_COMMAND: "command",
    DIAL_OR_TOKEN: "choice", USE_COMMAND: "choice",  # "dial", "token", "both", "not_now"
    CRITICAL_EFFECT: "effect",  # "standard", "none"
    CHANGE_SPEED: "speed", REDIRECT_AMOUNT: "amount",
}
POOL_DIE = ("pool_die", "die_index")  # the kind and field of an index into the attack's ``pool``
# A bare payload of a ``block_choice``, by what is chosen (the decision's prompt): (kind, field).
_CHOSEN: dict[str, tuple[str, str]] = {
    ATTACK_DIE: POOL_DIE, SPEND_DIE_FOR_RAID: POOL_DIE,
    COLOR_IN_POOL: ("color", "color"),
    HULL_ZONE: ("zone", "zone"), ADJACENT_HULL_ZONE: ("zone", "zone"), LOSE_MOST_SHIELDED_ZONE: ("zone", "zone"),
    JOINT: ("joint", "joint"),
    REMOVE_DIE_TO_ROLL: (DIE_OPTION, "color"),  # a color of the dice still to roll: one die of it is removed
}
ITEM, ENTRY, COMMAND_TOKEN = "item", "entry", "command_token"
# Every kind ``option_fields`` gives, with the fields that come with it.
FIELDS_BY_KIND: dict[str, tuple[str, ...]] = {
    **_TAGGED, **{field: (field,) for field in _BARE.values()}, **{kind: (field,) for kind, field in _CHOSEN.values()},
    ITEM: ("cost", "item"),  # a line of a ``spend_points`` menu: what it costs and what it does
    ENTRY: ("entry", "key"),  # a rules entry offered at a moment: its id and the object it belongs to
    COMMAND_TOKEN: ("command",),  # a command token to discard for the raid token of that command
    VALUE: (),
}
# The fields a kind has only where they apply: ``range`` for the hull zones of a ``defending_zone`` decision.
OPTIONAL_FIELDS: dict[str, tuple[str, ...]] = {ZONE_OPTION: (RANGE,)}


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
    if decision.kind == CLEAR_RAID_TOKENS:
        if tag == TOKEN and len(values) == 1:
            return {"kind": COMMAND_TOKEN, "command": values[0]}
        if payload == (DIAL,):
            return {"kind": "choice", "choice": DIAL}
    names = _TAGGED.get(tag)
    if names is None or len(names) != len(values):
        return None
    out = {"kind": tag, **{name: list(v) if isinstance(v, tuple) else v for name, v in zip(names, values)}}
    if decision.kind == DEFENDING_ZONE and tag == ZONE_OPTION:
        ranges = dict(dict(decision.context).get(RANGES, ()))  # type: ignore[arg-type]
        if values[0] in ranges:
            out[RANGE] = ranges[values[0]]
    return out


def _bare_fields(ctx: EngineContext, decision: Decision, payload: Hashable) -> dict[str, Any] | None:
    field = _BARE.get(decision.kind)
    if field is not None:
        return {"kind": field, field: payload}
    if decision.kind == REROLL_DICE:
        kind, field = POOL_DIE
        return {"kind": kind, field: payload}
    if decision.kind != BLOCK_CHOICE:
        return None
    chosen = _CHOSEN.get(decision.prompt)
    if chosen is not None:
        return {"kind": chosen[0], chosen[1]: payload}
    if payload in ctx.ruleset.rules.hull_zones:  # the shield blocks offer hull zones under prompts of their own
        return {"kind": ZONE_OPTION, "zone": payload}
    return None


def _is_int(value: Any) -> bool:
    return isinstance(value, int) and not isinstance(value, bool)
