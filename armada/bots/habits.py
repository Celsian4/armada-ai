"""The habit policy: one small rule of thumb per decision kind, no search (spec 5.4).

``habit_choice`` answers a decision of a (possibly determinized) game from the profile's habit thresholds and
preferences. Rules read the game and never change it, so they are cheap enough to be the search's playout policy.
Each rule returns the payload of one of ``decision.options``; where a preferred option is missing the rule takes the
first option in canonical order, so every answer is deterministic given the game and the generator. Kinds without a
rule are answered with ``rng.choice``.
"""

from __future__ import annotations

import math
import random
from collections.abc import Callable, Hashable
from typing import TYPE_CHECKING

from armada.data.cards import BATTERY_COLORS
from armada.geometry.ranges import component_distance, distance_band_of
from armada.rules.attack import ATTACK, AttackState
from armada.rules.blocks import CHOOSE_NONE
from armada.rules.flow.activation import BOTH, NOT_NOW, TOKEN
from armada.rules.flow.attack import STANDARD
from armada.rules.flow.ship_phase import PASS
from armada.rules.windows import DONE

if TYPE_CHECKING:
    from armada.bots.profiles import HabitConfig
    from armada.engine.game import EngineContext, Game
    from armada.engine.state import ShipState
    from armada.engine.steps import Decision, Option

Rule = Callable[["Game", "Decision", "HabitConfig", random.Random], Hashable]


# ---- public helpers (movement and attack rules reuse these) ----

def ship_by_uid(game: Game, uid: int) -> ShipState:
    return next(s for s in game.state.ships if s.uid == uid)


def nearest_enemy_distance(game: Game, uid: int) -> float:
    """Distance in mm from ship ``uid`` to the closest surviving enemy ship; ``inf`` if none remains."""
    shapes = game.ctx.shapes
    me = ship_by_uid(game, uid)
    mine = me.placed(shapes)
    return min((component_distance(mine, s.placed(shapes)) for s in game.state.ships
                if s.owner != me.owner and not s.destroyed), default=math.inf)


def die_expected_damage(ctx: EngineContext, color: str) -> float:
    """Mean hit and critical icons on one face of a ``color`` die, from the ruleset's dice data."""
    dice = ctx.ruleset.dice
    faces = dice.dice[color].faces
    return sum(dice.icons[f].get("hit", 0) + dice.icons[f].get("crit", 0) for f in faces) / len(faces)


def expected_damage(ctx: EngineContext, dice: tuple[int, int, int]) -> float:
    """Expected damage of a pool of ``dice`` counts in ``BATTERY_COLORS`` order (red, blue, black)."""
    return sum(n * die_expected_damage(ctx, c) for c, n in zip(BATTERY_COLORS, dice) if n)


# ---- reading the position ----

def _enemy_in_range(game: Game, uid: int, cfg: HabitConfig) -> bool:
    band = distance_band_of(nearest_enemy_distance(game, uid), game.ctx.measurements)
    return band is not None and band <= cfg.engage_distance_band


def _shields_low(game: Game, ship: ShipState, cfg: HabitConfig) -> bool:
    top = game.ctx.cards[ship.card_id].shields
    return any(top[z] > 0 and n <= cfg.repair_shield_fraction * top[z] for z, n in ship.shields.items())


def _wanted_dial(game: Game, ship: ShipState, cfg: HabitConfig) -> str:
    if _shields_low(game, ship, cfg):
        return cfg.dial_repair
    return cfg.dial_near if _enemy_in_range(game, ship.uid, cfg) else cfg.dial_far


def _useful_commands(game: Game, ship: ShipState, cfg: HabitConfig) -> tuple[str, ...]:
    """The commands worth resolving for ``ship`` now: the one for its position, and repair if shields are low."""
    near_or_far = cfg.dial_near if _enemy_in_range(game, ship.uid, cfg) else cfg.dial_far
    return (near_or_far, cfg.dial_repair) if _shields_low(game, ship, cfg) else (near_or_far,)


def _context(decision: Decision) -> dict:
    return dict(decision.context)


def _attack(game: Game) -> AttackState:
    return game.state.bindings[ATTACK]


def _die_damage(game: Game, face: str) -> int:
    icons = game.ctx.ruleset.dice.icons[face]
    return icons.get("hit", 0) + icons.get("crit", 0)


def _attack_damage(game: Game, a: AttackState) -> int:
    """The attack's damage: the total once made, else the hit and critical icons on its unspent dice."""
    if a.damage is not None:
        return a.damage
    return sum(_die_damage(game, face) for i, (_, face) in enumerate(a.pool) if i not in a.spent_dice)


def _first(decision: Decision) -> Hashable:
    return decision.options[0].payload


def _by_label(decision: Decision) -> dict[str, Option]:
    return {o.label: o for o in decision.options}


# ---- rules ----

def set_dial(game: Game, decision: Decision, cfg: HabitConfig, rng: random.Random) -> Hashable:
    ship = ship_by_uid(game, _context(decision)["ship"])
    wanted = _wanted_dial(game, ship, cfg)
    return next((o.payload for o in decision.options if o.payload == wanted), _first(decision))


def activate_ship(game: Game, decision: Decision, cfg: HabitConfig, rng: random.Random) -> Hashable:
    ships = [o for o in decision.options if o.payload != PASS]
    if not ships:
        return _first(decision)
    uids = [o.payload[1] for o in ships]
    if len(ships) < len(decision.options) and cfg.pass_when_nothing_useful and not any(
            ship_by_uid(game, u).speed > 0 or _enemy_in_range(game, u, cfg) for u in uids):
        return PASS
    nearest = min(uids, key=lambda u: nearest_enemy_distance(game, u))  # the first of equals, in canonical order
    return ships[uids.index(nearest)].payload


def dial_or_token(game: Game, decision: Decision, cfg: HabitConfig, rng: random.Random) -> Hashable:
    ship = ship_by_uid(game, _context(decision)["ship"])
    keep = decision.prompt in _useful_commands(game, ship, cfg)
    payloads = [o.payload for o in decision.options]
    return TOKEN if not keep and TOKEN in payloads else _first(decision)


def use_command(game: Game, decision: Decision, cfg: HabitConfig, rng: random.Random) -> Hashable:
    payloads = [o.payload for o in decision.options]
    if BOTH in payloads:
        return BOTH
    return next((p for p in payloads if p != NOT_NOW), _first(decision))


def spend_defense_token(game: Game, decision: Decision, cfg: HabitConfig, rng: random.Random) -> Hashable:
    damage = _attack_damage(game, _attack(game))
    by_name = {o.label: o for o in decision.options if o.payload != DONE}
    for name in cfg.token_order:
        if name in by_name and (damage >= cfg.brace_damage_threshold or (damage > 0 and name in cfg.eager_tokens)):
            return by_name[name].payload
    return DONE if any(o.payload == DONE for o in decision.options) else _first(decision)


def spend_accuracy(game: Game, decision: Decision, cfg: HabitConfig, rng: random.Random) -> Hashable:
    defender = ship_by_uid(game, _attack(game).defender)
    lockable = {defender.tokens[o.payload[1]][0]: o.payload for o in decision.options if o.payload != DONE}
    return next((lockable[n] for n in cfg.accuracy_order if n in lockable), _first(decision))


def critical_effect(game: Game, decision: Decision, cfg: HabitConfig, rng: random.Random) -> Hashable:
    return next((o.payload for o in decision.options if o.payload == STANDARD), _first(decision))


def remove_obstructed_die(game: Game, decision: Decision, cfg: HabitConfig, rng: random.Random) -> Hashable:
    """Remove the die that would have added the least damage."""
    return min(decision.options, key=lambda o: die_expected_damage(game.ctx, o.payload[1])).payload


def redirect_amount(game: Game, decision: Decision, cfg: HabitConfig, rng: random.Random) -> Hashable:
    """Redirect as much as the adjacent shields can take."""
    return max(decision.options, key=lambda o: o.payload).payload


def spend_points(game: Game, decision: Decision, cfg: HabitConfig, rng: random.Random) -> Hashable:
    items = {o.payload[1]: o.payload for o in decision.options if o.payload != DONE}
    return next((items[n] for n in cfg.repair_order if n in items), _first(decision))


def discard_command_token(game: Game, decision: Decision, cfg: HabitConfig, rng: random.Random) -> Hashable:
    """Discard a token the ship has no use for now, else the first."""
    ship = ship_by_uid(game, _context(decision)["ship"])
    useful = _useful_commands(game, ship, cfg)
    return next((o.payload for o in decision.options if o.payload not in useful), _first(decision))


def use_effect(game: Game, decision: Decision, cfg: HabitConfig, rng: random.Random) -> Hashable:
    """Use an optional effect when one is offered."""
    return next((o.payload for o in decision.options if o.payload != DONE), _first(decision))


# ---- block_choice: the rule depends on what is being chosen (decision.prompt) ----

def _ship_choosing(game: Game, decision: Decision) -> ShipState:
    """The ship whose zones are chosen: the context's ship, else the one named by the pending step."""
    uid = _context(decision).get("ship")
    if uid is None:
        uid = game.state.stack[-1].ship  # a step that carries its own ship (shield moves)
    return ship_by_uid(game, uid)


def _zone_by_shields(game: Game, decision: Decision, ship: ShipState, most: bool) -> Hashable:
    pick = max if most else min
    return pick(decision.options, key=lambda o: ship.shields[o.payload]).payload  # first of equals


def _choose_color(game: Game, decision: Decision) -> Hashable:
    return max(decision.options, key=lambda o: die_expected_damage(game.ctx, o.payload)).payload


def _choose_die(game: Game, decision: Decision) -> Hashable:
    """The attacker rerolls its worst die; the defender affects the best one (and passes on an optional one that
    would change nothing)."""
    a = _attack(game)
    value = {o.payload: _die_damage(game, a.pool[o.payload][1]) for o in decision.options if o.payload != CHOOSE_NONE}
    mine = decision.player == ship_by_uid(game, a.attacker).owner
    pick = min if mine else max
    best = pick(value, key=value.get)  # first of equals
    if not mine and len(value) < len(decision.options) and not value[best]:
        return CHOOSE_NONE
    return best


def _choose_redirect_zone(game: Game, decision: Decision) -> Hashable:
    return _zone_by_shields(game, decision, ship_by_uid(game, _attack(game).defender), most=True)


def _choose_damage_card(game: Game, decision: Decision) -> Hashable:
    """Discard a face-up card (it has an effect) before a face-down one."""
    return next((o.payload for o in decision.options if o.payload[0] == "faceup"), _first(decision))


BLOCK_RULES: dict[str, Callable[[Game, Decision], Hashable]] = {
    "color_in_pool": _choose_color,
    "attack_die": _choose_die,
    "adjacent_hull_zone": _choose_redirect_zone,
    "hull_zone": lambda g, d: _zone_by_shields(g, d, _ship_choosing(g, d), most=True),  # damage lands on shields
    "damage_card": _choose_damage_card,
    "discard_damage_card": _choose_damage_card,
    "recover_shield": lambda g, d: _zone_by_shields(g, d, _ship_choosing(g, d), most=False),
    "move_shield from": lambda g, d: _zone_by_shields(g, d, _ship_choosing(g, d), most=True),
    "move_shield to": lambda g, d: _zone_by_shields(g, d, _ship_choosing(g, d), most=False),
}


def block_choice(game: Game, decision: Decision, cfg: HabitConfig, rng: random.Random) -> Hashable:
    rule = BLOCK_RULES.get(decision.prompt)
    return rule(game, decision) if rule else _first(decision)


RULES: dict[str, Rule] = {
    "set_dial": set_dial,
    "activate_ship": activate_ship,
    "dial_or_token": dial_or_token,
    "use_command": use_command,
    "spend_defense_token": spend_defense_token,
    "spend_accuracy": spend_accuracy,
    "critical_effect": critical_effect,
    "remove_obstructed_die": remove_obstructed_die,
    "redirect_amount": redirect_amount,
    "spend_points": spend_points,
    "block_choice": block_choice,
    "discard_command_token": discard_command_token,
    "use_effect": use_effect,
}


def habit_choice(game: Game, decision: Decision, cfg: HabitConfig, rng: random.Random) -> Hashable:
    """The payload of one of ``decision.options`` the habits pick; kinds without a rule pick at random."""
    rule = RULES.get(decision.kind)
    if rule is None:
        return rng.choice(decision.options).payload
    return rule(game, decision, cfg, rng)
