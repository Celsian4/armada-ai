"""Standing checks the flow asks at fixed points (spec 5, 12.5).

Each check gives the card's own answer, then folds in the standing entries on the ship's face-up damage cards
(``armada.rules.damage_cards.faceup_entries``), or those of the squadron's keywords (``armada.rules.keywords``):
``{ cannot = <name>, <param> = ... }`` forbids what the check asks about; ``{ may = <name>, <param> = ... }`` allows
what the rules otherwise do not (``may``); ``{ modify = ... }`` changes a card stat (``stat``) or the yaw chart
(``yaw_limits``). The names a standing entry may use are registered here with ``registry.standing`` and
``registry.permission``; the compiler checks entries against them.
"""

from __future__ import annotations

from collections.abc import Iterator, Mapping
from dataclasses import fields
from typing import TYPE_CHECKING, Any

from armada.data.cards import ShipCard
from armada.engine.state import SquadronState
from armada.rules import registry

if TYPE_CHECKING:
    from armada.engine.game import EngineContext
    from armada.engine.observation import Observation, SquadronView
    from armada.engine.state import GameState, ShipState, Unit

# Standing rule names, with their parameter names.
SPEND_ICON = registry.standing("spend_icon", "icon")
READY_DEFENSE_TOKENS = registry.standing("ready_defense_tokens")
SPEND_EXHAUSTED_TOKENS = registry.standing("spend_exhausted_tokens")
ATTACK_AT_RANGE = registry.standing("attack_at_range", "range")
TARGET_OBSTRUCTED = registry.standing("target_obstructed")
RESOLVE_CRITICAL = registry.standing("resolve_critical")
SHIELD_INTO_EMPTY_ZONE = registry.standing("shield_into_empty_zone")
REDIRECT_FROM_EMPTY_ZONE = registry.standing("redirect_from_empty_zone")
MORE_SHIP_ATTACKS_PER_ROUND = registry.standing("more_ship_attacks_per_round", "max")
HAVE_COMMAND_TOKENS = registry.standing("have_command_tokens")
HOLD_ENGAGED = registry.standing("hold_engaged")  # keep engaged squadrons from moving and from attacking ships

# What ``may`` can allow, with parameter names.
COUNT_CRITICALS = registry.permission("count_criticals")  # against ships: as damage, and for a critical effect
MOVE_AND_ATTACK_IN_PHASE = registry.permission("move_and_attack_in_phase")  # in one activation of the Squadron phase
MOVE_WHILE_ENGAGED = registry.permission("move_while_engaged", "max")  # with up to so many squadrons
GUARD_SQUADRONS = registry.permission("guard_squadrons")  # those engaged with it attack no squadron without this
# Up to ``count`` squadrons of a command may be within ``distance`` of it, instead of in the ship's command range.
RELAY_COMMANDS = registry.permission("relay_commands", "count", "distance")

# ``modify`` targets: the numeric ship card stats, and the yaw chart joints a rule may change.
STATS = tuple(f.name for f in fields(ShipCard) if f.type in (int, "int"))
LAST_ADJUSTABLE = "last_adjustable"  # the last joint at the current speed whose yaw is above 0
YAW_JOINTS = (LAST_ADJUSTABLE,)

ACCURACY = "accuracy"  # the die icon accuracy (dice.toml)
REDIRECT = "redirect"  # the defense token type (defense_tokens.toml)
EXHAUSTED = "exhausted"  # a defense token state
# g.bindings[(SHIP_ATTACKS, uid)]: the attacks ship ``uid`` declared against ships this round (Status Phase clears).
SHIP_ATTACKS = "ship_attacks"


def standing_rules(g: GameState | Observation, ctx: EngineContext,
                   unit: Unit | SquadronView) -> Iterator[Mapping[str, Any]]:
    """Each standing rule (a frozen table) on the ship's face-up cards, in card order, or of the squadron's keywords,
    by name and with their values filled in."""
    from armada.rules import keywords  # these two import blocks, which imports this module
    from armada.rules.damage_cards import faceup_entries

    if any(s.uid == unit.uid for s in g.squadrons):  # by uid: the unit may be an observation's
        yield from keywords.standing_rules(g, ctx, unit.uid)
        return
    for t in faceup_entries(g, ctx, unit):
        yield from t.standing or ()


def cannot(g: GameState, ctx: EngineContext, unit: Unit, name: str, **params: Any) -> bool:
    """Whether a standing rule of ``unit`` says ``cannot = name`` with each of ``params`` equal."""
    return any(r.get("cannot") == name and all(r.get(k) == v for k, v in params.items())
               for r in standing_rules(g, ctx, unit))


def may(g: GameState | Observation, ctx: EngineContext, unit: Unit | SquadronView,
        name: str) -> Mapping[str, Any] | None:
    """The standing rule of ``unit`` that says ``may = name``, which holds its parameters; None if there is none."""
    return next((r for r in standing_rules(g, ctx, unit) if r.get("may") == name), None)


def _modifies(g: GameState, ctx: EngineContext, ship: ShipState, key: str, target: str) -> Iterator[Mapping[str, Any]]:
    for r in standing_rules(g, ctx, ship):
        m = r.get("modify")
        if m is not None and m.get(key) == target:
            yield m


# ---- attacks ----

def may_spend_accuracy(g: GameState, ctx: EngineContext, unit: Unit) -> bool:
    return not cannot(g, ctx, unit, SPEND_ICON, icon=ACCURACY)


def may_attack_at(g: GameState, ctx: EngineContext, unit: Unit, band: str) -> bool:
    return not cannot(g, ctx, unit, ATTACK_AT_RANGE, range=band)


def may_target(g: GameState, ctx: EngineContext, unit: Unit, obstructed: bool) -> bool:
    return not (obstructed and cannot(g, ctx, unit, TARGET_OBSTRUCTED))


def may_attack_ship(g: GameState, ctx: EngineContext, unit: Unit) -> bool:
    """Whether the ship or squadron may declare another attack against a ship this round (Coolant Discharge's count)."""
    done = g.bindings.get((SHIP_ATTACKS, unit.uid), 0)
    return all(done < r.get("max") for r in standing_rules(g, ctx, unit)
               if r.get("cannot") == MORE_SHIP_ATTACKS_PER_ROUND)


def may_resolve_critical(g: GameState, ctx: EngineContext, unit: Unit) -> bool:
    return not cannot(g, ctx, unit, RESOLVE_CRITICAL)


# ---- defense tokens ----

def may_spend_defense_tokens(g: GameState, ctx: EngineContext, unit: Unit) -> bool:
    """RRG Defense Tokens: a ship at speed 0 cannot spend defense tokens. A squadron has no speed dial."""
    return isinstance(unit, SquadronState) or unit.speed != 0


def may_spend_token(g: GameState, ctx: EngineContext, unit: Unit, token_type: str, state: str,
                    zone: str | None) -> bool:
    """Whether the defender may spend a token of ``token_type`` in ``state``, defending with hull zone ``zone`` (None
    for a squadron)."""
    if state == EXHAUSTED and cannot(g, ctx, unit, SPEND_EXHAUSTED_TOKENS):
        return False
    return not (token_type == REDIRECT and unit.shields[zone] == 0 and cannot(g, ctx, unit, REDIRECT_FROM_EMPTY_ZONE))


def may_ready_tokens(g: GameState, ctx: EngineContext, unit: Unit) -> bool:
    return not cannot(g, ctx, unit, READY_DEFENSE_TOKENS)


# ---- shields and command tokens ----

def may_recover_shields(g: GameState, ctx: EngineContext, ship: ShipState, zone: str | None = None) -> bool:
    """Whether the ship may recover shields (in ``zone``, if given)."""
    return zone is None or may_move_shield_to(g, ctx, ship, zone)


def may_move_shield_to(g: GameState, ctx: EngineContext, ship: ShipState, zone: str) -> bool:
    return not (ship.shields[zone] == 0 and cannot(g, ctx, ship, SHIELD_INTO_EMPTY_ZONE))


def may_gain_command_token(g: GameState, ctx: EngineContext, ship: ShipState) -> bool:
    return not cannot(g, ctx, ship, HAVE_COMMAND_TOKENS)


# ---- modified values ----

def stat(g: GameState, ctx: EngineContext, ship: ShipState, name: str) -> int:
    """The ship's value for a numeric card stat, such as "engineering" or "command", with each standing
    ``modify = { stat = name, half = "up" | "down" }`` or ``{ stat = name, add = n }`` applied in card order."""
    value = getattr(ctx.cards[ship.card_id], name, None)
    if not isinstance(value, int) or isinstance(value, bool):
        raise ValueError(f"{name!r} is not a numeric ship card stat")
    for m in _modifies(g, ctx, ship, "stat", name):
        if m.get("half") is not None:
            value = (value + 1) // 2 if m.get("half") == "up" else value // 2
        else:
            value += m.get("add")
    return value


def yaw_limits(g: GameState, ctx: EngineContext, ship: ShipState,
               chart: Mapping[int, tuple[int, ...]]) -> dict[int, tuple[int, ...]]:
    """``chart`` with each standing ``modify = { yaw = "last_adjustable", add = n }`` applied at the ship's speed,
    in card order: the last joint whose yaw is above 0 changes by ``n``, never below 0."""
    out = dict(chart)
    for m in _modifies(g, ctx, ship, "yaw", LAST_ADJUSTABLE):
        joints = out.get(ship.speed, ())
        adjustable = [j for j, n in enumerate(joints) if n > 0]
        if adjustable:
            last = adjustable[-1]
            out[ship.speed] = tuple(max(0, n + m.get("add")) if j == last else n for j, n in enumerate(joints))
    return out
