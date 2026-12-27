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
from dataclasses import replace
from typing import TYPE_CHECKING

from armada.bots import squadron_habits
from armada.bots.dice_value import _DIE_DAMAGE, die_expected_damage, expected_damage  # noqa: F401  (re-exported)
from armada.geometry.ranges import component_distance, distance_band_of
from armada.geometry.shapes import PlacedShip
from armada.rules import checks
from armada.rules.attack import ATTACK, AttackState
from armada.rules.blocks import (
    CHOOSE_NONE,
    COMM_NOISE_DIAL,
    COMM_NOISE_SPEED,
    CREW_PANIC_DAMAGE,
    CREW_PANIC_DISCARD,
)
from armada.rules.conditions import _unit, is_squadron
from armada.rules.flow.activation import BOTH, DIAL, NOT_NOW, TOKEN
from armada.rules.flow.attack import NO_MORE, STANDARD, counts_criticals, pool_damage
from armada.rules.flow.maneuver import NO_YAW, move_end
from armada.rules.flow.ship_phase import PASS
from armada.rules.keywords import KEYWORD, SPEND_DIE_FOR_RAID
from armada.rules.windows import DONE

if TYPE_CHECKING:
    from armada.bots.profiles import HabitConfig
    from armada.engine.game import Game
    from armada.engine.state import ShipState
    from armada.engine.steps import Decision

Rule = Callable[["Game", "Decision", "HabitConfig", random.Random], Hashable]

ASSAULT = f"{KEYWORD}.assault"  # the entry of the keyword that gives raid tokens
CONTAIN = "contain"  # the defense token type ``contain_only_against_critical`` is about


# ---- public helpers (movement and attack rules reuse these) ----

def ship_by_uid(game: Game, uid: int) -> ShipState:
    return next(s for s in game.state.ships if s.uid == uid)


def nearest_enemy_distance(game: Game, uid: int, at: PlacedShip | None = None) -> float:
    """Distance in mm from ship ``uid`` (as if placed ``at``, when given) to the closest surviving enemy ship; ``inf``
    if none remains."""
    shapes = game.ctx.shapes
    me = ship_by_uid(game, uid)
    mine = me.placed(shapes) if at is None else at
    return min((component_distance(mine, s.placed(shapes)) for s in game.state.ships
                if s.owner != me.owner and not s.destroyed), default=math.inf)


# ---- reading the position ----

def _enemy_in_range(game: Game, uid: int, cfg: HabitConfig) -> bool:
    band = distance_band_of(nearest_enemy_distance(game, uid), game.ctx.measurements)
    return band is not None and band <= cfg.engage_distance_band


def _shields_low(game: Game, ship: ShipState, cfg: HabitConfig) -> bool:
    top = game.ctx.cards[ship.card_id].shields
    return any(top[z] > 0 and n <= cfg.repair_shield_fraction * top[z] for z, n in ship.shields.items())


def _wanted_dial(game: Game, ship: ShipState, cfg: HabitConfig) -> str:
    """The command the ship's position most needs."""
    if _shields_low(game, ship, cfg):
        return cfg.dial_repair
    if squadron_habits.wants_squadron_dial(game, ship, cfg):
        return squadron_habits.SQUADRON
    return cfg.dial_near if _enemy_in_range(game, ship.uid, cfg) else cfg.dial_far


def _useful_commands(game: Game, ship: ShipState, cfg: HabitConfig) -> tuple[str, ...]:
    """The commands worth resolving for ``ship`` now: the one for its position, repair if shields are low, and squadron
    if one near it has something to attack."""
    near_or_far = cfg.dial_near if _enemy_in_range(game, ship.uid, cfg) else cfg.dial_far
    useful = (near_or_far, cfg.dial_repair) if _shields_low(game, ship, cfg) else (near_or_far,)
    return (*useful, squadron_habits.SQUADRON) if squadron_habits.ready_squadrons(game, ship) else useful


def _context(decision: Decision) -> dict:
    return dict(decision.context)


def _attack(game: Game) -> AttackState:
    return game.state.bindings[ATTACK]


def _criticals_count(game: Game) -> bool:
    """Whether critical icons are damage in the attack at hand (yes without one)."""
    a = game.state.bindings.get(ATTACK)
    return a is None or counts_criticals(game.state, game.ctx, a)


def _die_damage(game: Game, face: str) -> int:
    """The damage a die showing ``face`` does in the attack at hand."""
    icons = game.ctx.ruleset.dice.icons[face]
    return icons.get("hit", 0) + (icons.get("crit", 0) if _criticals_count(game) else 0)


def _attack_damage(game: Game, a: AttackState) -> int:
    """The attack's damage: the total once made, else what its unspent dice show."""
    return pool_damage(game.state, game.ctx, a) if a.damage is None else a.damage


def _critical_coming(game: Game, a: AttackState) -> bool:
    """An unspent die shows a critical icon that counts, and the attacker's standing rules let it resolve a critical
    effect."""
    icons = game.ctx.ruleset.dice.icons
    shown = any(icons[face].get("crit", 0) for i, (_, face) in enumerate(a.pool) if i not in a.spent_dice)
    return (shown and counts_criticals(game.state, game.ctx, a)
            and checks.may_resolve_critical(game.state, game.ctx, _unit(game.state, a.attacker)))


def _first(decision: Decision) -> Hashable:
    return decision.options[0].payload


# ---- movement ----

def _edge_gap(game: Game, placed: PlacedShip) -> float:
    """Distance in mm from the placed ship's base to the nearest table edge (negative where it hangs over)."""
    area = game.ctx.play_area
    return min(min(x, y, area.width_mm - x, area.depth_mm - y) for x, y in placed.base)


def _course_score(game: Game, uid: int, payload: Hashable, cfg: HabitConfig) -> float:
    """Score of the ship's end position after ``payload``: nearer the enemy is better; ending near the table edge
    or overlapping a ship costs ``offboard_penalty`` each. Only the move itself is looked at, not what follows it."""
    _, clicks, side = payload  # type: ignore[misc]
    ship = ship_by_uid(game, uid)
    pose, overlapped = move_end(game.state, game.ctx, ship, clicks, side)
    end = PlacedShip(game.ctx.shapes[ship.card_id], pose)
    penalty = cfg.offboard_penalty * (_edge_gap(game, end) < cfg.edge_margin_mm)
    penalty += cfg.offboard_penalty * bool(overlapped)
    return -penalty - (d if (d := nearest_enemy_distance(game, uid, end)) != math.inf else 0.0)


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
    if decision.prompt == squadron_habits.SQUADRON and game.state.squadrons:
        return squadron_habits.use_squadron_command(game, decision, cfg, rng)
    payloads = [o.payload for o in decision.options]
    if BOTH in payloads:
        return BOTH
    return next((p for p in payloads if p != NOT_NOW), _first(decision))


def spend_defense_token(game: Game, decision: Decision, cfg: HabitConfig, rng: random.Random) -> Hashable:
    """The first token of ``token_order`` worth spending: any once the damage reaches the threshold, an eager one for
    any damage, and none when no damage is coming (scatter has cancelled the dice). A squadron with fewer hull points
    left than the threshold also spends one on damage that would destroy it."""
    a = _attack(game)
    damage = _attack_damage(game, a)
    defender, threshold = _unit(game.state, a.defender), cfg.brace_damage_threshold
    if is_squadron(game.state, a.defender):
        threshold = min(threshold, defender.hull)
    by_name: dict[str, Hashable] = {}
    for o in decision.options:  # a token option's payload is ("token", index into the defender's tokens)
        if o.payload != DONE:
            by_name.setdefault(defender.tokens[o.payload[1]][0], o.payload)  # the first of equal types
    if cfg.contain_only_against_critical and CONTAIN in by_name and not _critical_coming(game, a):
        del by_name[CONTAIN]
    for name in cfg.token_order:
        if name in by_name and damage > 0 and (damage >= threshold or name in cfg.eager_tokens):
            return by_name[name]
    return DONE if any(o.payload == DONE for o in decision.options) else _first(decision)


def spend_accuracy(game: Game, decision: Decision, cfg: HabitConfig, rng: random.Random) -> Hashable:
    defender = _unit(game.state, _attack(game).defender)
    lockable = {defender.tokens[o.payload[1]][0]: o.payload for o in decision.options if o.payload != DONE}
    return next((lockable[n] for n in cfg.accuracy_order if n in lockable), _first(decision))


def critical_effect(game: Game, decision: Decision, cfg: HabitConfig, rng: random.Random) -> Hashable:
    return next((o.payload for o in decision.options if o.payload == STANDARD), _first(decision))


def remove_obstructed_die(game: Game, decision: Decision, cfg: HabitConfig, rng: random.Random) -> Hashable:
    """Remove the die that would have added the least damage."""
    crits = _criticals_count(game)
    return min(decision.options, key=lambda o: die_expected_damage(game.ctx, o.payload[1], crits)).payload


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
    """Use an optional effect when one is offered. Assault costs a die, so only for the raid token that hurts."""
    return next((o.payload for o in decision.options
                 if o.payload != DONE and (o.payload[0] != ASSAULT or _raid_pays(game, cfg))), DONE)


def _raid_pays(game: Game, cfg: HabitConfig) -> bool:
    """Whether the ship under attack can still use the command that its position most needs."""
    ship = ship_by_uid(game, _attack(game).defender)
    return _wanted_dial(game, ship, cfg) not in ship.raid_tokens


def raid_command(game: Game, decision: Decision, cfg: HabitConfig, rng: random.Random) -> Hashable:
    """Block the command that the ship's position most needs, by the habit for its dial."""
    ship = ship_by_uid(game, _context(decision)["defender"])
    return _offered(decision, _wanted_dial(game, ship, cfg))


def clear_raid_tokens(game: Game, decision: Decision, cfg: HabitConfig, rng: random.Random) -> Hashable:
    """When the revealed dial's command is blocked, clear it: with the command token of that command, which leaves the
    dial, else with the dial, which is of no use. A token of the command that the position most needs is spent on it
    too, for while it is blocked the token is of no use either. Anything else stays as it is."""
    ship = ship_by_uid(game, _context(decision)["ship"])
    payloads = [o.payload for o in decision.options]
    for command in (ship.revealed_dial, _wanted_dial(game, ship, cfg)):
        if (TOKEN, command) in payloads:
            return TOKEN, command
    return (DIAL,) if ship.revealed_dial in ship.raid_tokens else DONE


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
    """The color that adds the most damage. An added die never hurts, so an offer is not declined."""
    crits = _criticals_count(game)
    colors = [o.payload for o in decision.options if o.payload != CHOOSE_NONE]
    return max(colors, key=lambda color: die_expected_damage(game.ctx, color, crits))


def _choose_die(game: Game, decision: Decision) -> Hashable:
    """The attacker rerolls its worst die; the defender affects the best one (and passes on an optional one that
    would change nothing)."""
    a = _attack(game)
    value = {o.payload: _die_damage(game, a.pool[o.payload][1]) for o in decision.options if o.payload != CHOOSE_NONE}
    mine = decision.player == _unit(game.state, a.attacker).owner
    pick = min if mine else max
    best = pick(value, key=value.get)  # first of equals
    if not mine and len(value) < len(decision.options) and not value[best]:
        return CHOOSE_NONE
    return best


def _choose_die_to_spend(game: Game, decision: Decision) -> Hashable:
    """The die that does the least damage."""
    pool = _attack(game).pool
    return min((o.payload for o in decision.options), key=lambda i: _die_damage(game, pool[i][1]))


def _choose_redirect_zone(game: Game, decision: Decision) -> Hashable:
    return _zone_by_shields(game, decision, ship_by_uid(game, _attack(game).defender), most=True)


def _choose_damage_card(game: Game, decision: Decision) -> Hashable:
    """Discard a face-up card (it has an effect) before a face-down one."""
    return next((o.payload for o in decision.options if o.payload[0] == "faceup"), _first(decision))


def _card_ship(game: Game, decision: Decision) -> ShipState:
    """The ship a damage card is about (the card's ``ship`` binding, else ``defender``); not necessarily the chooser's."""
    ctx = _context(decision)
    return ship_by_uid(game, ctx["ship"] if "ship" in ctx else ctx["defender"])


def _offered(decision: Decision, wanted: Hashable) -> Hashable:
    """``wanted`` if it is on offer, else the first option."""
    return wanted if any(o.payload == wanted for o in decision.options) else _first(decision)


def _choose_comm_noise(game: Game, decision: Decision, cfg: HabitConfig) -> Hashable:
    """Slow the ship when it is at its top speed (it cannot go faster anyway); else spoil its next command."""
    ship = _card_ship(game, decision)
    at_top = ship.speed >= max(game.ctx.cards[ship.card_id].speed_chart)
    return _offered(decision, COMM_NOISE_SPEED if at_top else COMM_NOISE_DIAL)


def _choose_command(game: Game, decision: Decision, cfg: HabitConfig) -> Hashable:
    """The new top dial: a command the ship has no use for now (the first such in canonical order)."""
    useful = _useful_commands(game, _card_ship(game, decision), cfg)
    return next((o.payload for o in decision.options if o.payload not in useful), _first(decision))


def _choose_shielded_zone(game: Game, decision: Decision, cfg: HabitConfig) -> Hashable:
    """Shield Failure: take the zone with the most shields (a zone is offered only while it has some)."""
    zones = [o for o in decision.options if o.payload != CHOOSE_NONE]
    if not zones:
        return _first(decision)
    return _zone_by_shields(game, replace(decision, options=tuple(zones)), _card_ship(game, decision), most=True)


def _choose_crew_panic(game: Game, decision: Decision, cfg: HabitConfig) -> Hashable:
    """Suffer the damage while shields soak it (some zone holds the threshold or more); else keep the ship's shields
    and lose the dial."""
    shields = _card_ship(game, decision).shields.values()
    holds = any(n >= cfg.crew_panic_discard_when_shields_below for n in shields)
    return _offered(decision, CREW_PANIC_DAMAGE if holds else CREW_PANIC_DISCARD)


def _choose_own_token(game: Game, decision: Decision, cfg: HabitConfig) -> Hashable:
    """Injured Crew: discard the token type listed first (least valued); unlisted types last, the first of equals."""
    ship = _card_ship(game, decision)
    order = cfg.injured_crew_token_order

    def rank(o):
        name = ship.tokens[o.payload][0]
        return order.index(name) if name in order else len(order)

    return min(decision.options, key=rank).payload


def _choose_tied_zone(game: Game, decision: Decision, cfg: HabitConfig) -> Hashable:
    """Projector Misaligned: of the tied zones, the one listed first in ``projector_tie_zone_order``."""
    order = cfg.projector_tie_zone_order
    return min(decision.options, key=lambda o: order.index(o.payload) if o.payload in order else len(order)).payload


def _choose_die_to_roll(game: Game, decision: Decision, cfg: HabitConfig) -> Hashable:
    """Damaged Munitions: remove the die color that would have added the least damage."""
    crits = _criticals_count(game)
    return min(decision.options, key=lambda o: die_expected_damage(game.ctx, o.payload, crits)).payload


# Rules that read the habit thresholds too (block rules that do not are in BLOCK_RULES).
CONFIGURED_BLOCK_RULES: dict[str, Callable[[Game, Decision, HabitConfig], Hashable]] = {
    "comm_noise": _choose_comm_noise,
    "command": _choose_command,
    "shielded_hull_zone": _choose_shielded_zone,
    "crew_panic": _choose_crew_panic,
    "own_defense_token": _choose_own_token,
    "lose_most_shielded_zone": _choose_tied_zone,
    "remove_die_to_roll": _choose_die_to_roll,
}

BLOCK_RULES: dict[str, Callable[[Game, Decision], Hashable]] = {
    "color_in_pool": _choose_color,
    "attack_die": _choose_die,
    SPEND_DIE_FOR_RAID: _choose_die_to_spend,
    "adjacent_hull_zone": _choose_redirect_zone,
    "hull_zone": lambda g, d: _zone_by_shields(g, d, _ship_choosing(g, d), most=True),  # damage lands on shields
    "damage_card": _choose_damage_card,
    "discard_damage_card": _choose_damage_card,
    "recover_shield": lambda g, d: _zone_by_shields(g, d, _ship_choosing(g, d), most=False),
    "move_shield from": lambda g, d: _zone_by_shields(g, d, _ship_choosing(g, d), most=True),
    "move_shield to": lambda g, d: _zone_by_shields(g, d, _ship_choosing(g, d), most=False),
}


def block_choice(game: Game, decision: Decision, cfg: HabitConfig, rng: random.Random) -> Hashable:
    if (configured := CONFIGURED_BLOCK_RULES.get(decision.prompt)) is not None:
        return configured(game, decision, cfg)
    rule = BLOCK_RULES.get(decision.prompt)
    return rule(game, decision) if rule else _first(decision)


def change_speed(game: Game, decision: Decision, cfg: HabitConfig, rng: random.Random) -> Hashable:
    """Close the distance while the enemy is out of range; slow down once it is inside."""
    uid = _context(decision)["ship"]
    pick = min if _enemy_in_range(game, uid, cfg) else max
    return pick(o.payload for o in decision.options)  # type: ignore[type-var]


def add_yaw(game: Game, decision: Decision, cfg: HabitConfig, rng: random.Random) -> Hashable:
    payloads = [o.payload for o in decision.options]
    return next((p for p in payloads if p != NO_YAW), _first(decision)) if cfg.use_yaw else (
        NO_YAW if NO_YAW in payloads else _first(decision))


def course(game: Game, decision: Decision, cfg: HabitConfig, rng: random.Random) -> Hashable:
    """The course whose end position scores best (one-step lookahead); the first of equals."""
    uid = _context(decision)["ship"]
    scores = [_course_score(game, uid, o.payload, cfg) for o in decision.options]
    return decision.options[scores.index(max(scores))].payload


def overlap_closest(game: Game, decision: Decision, cfg: HabitConfig, rng: random.Random) -> Hashable:
    return _first(decision)


obstacle_order = overlap_closest  # a rule question with no preference: the first option


def _ship_hull_left(game: Game, uid: int) -> int:
    ship = ship_by_uid(game, uid)
    return game.ctx.cards[ship.card_id].hull - len(ship.faceup) - len(ship.facedown)


def attack_zone(game: Game, decision: Decision, cfg: HabitConfig, rng: random.Random) -> Hashable:
    """Attack from the hull zone whose battery has the most expected damage; stop attacking only when none can. A zone
    that has only squadrons to attack counts for its anti-squadron dice."""
    ship = ship_by_uid(game, _context(decision)["ship"])
    card = game.ctx.cards[ship.card_id]

    def rating(zone: str) -> float:
        if squadron_habits.only_squadrons(game, ship, zone):
            return expected_damage(game.ctx, card.anti_squadron, criticals=False)
        return expected_damage(game.ctx, card.battery[zone])

    zones = [o for o in decision.options if o.payload != NO_MORE]
    if not zones:
        return _first(decision)
    return max(zones, key=lambda o: rating(o.payload[1])).payload  # first of equals


def attack_target(game: Game, decision: Decision, cfg: HabitConfig, rng: random.Random) -> Hashable:
    """Finish the weakest target: the fewest hull points left, ties the lowest uid. With a squadron on a side or among
    the targets, the one worth most (``squadron_habits.attack_target``)."""
    if squadron_habits.among_squadrons(game, decision):
        return squadron_habits.attack_target(game, decision, cfg, rng)
    ships = [o for o in decision.options if o.payload[0] == "ship"]
    if not ships:
        return _first(decision)
    return min(ships, key=lambda o: (_ship_hull_left(game, o.payload[1]), o.payload[1])).payload


def defending_zone(game: Game, decision: Decision, cfg: HabitConfig, rng: random.Random) -> Hashable:
    """Defend with the zone whose shields are lowest (the first of equals): a hit there is the least wasted."""
    defender = ship_by_uid(game, _context(decision)["defender"])
    return min(decision.options, key=lambda o: defender.shields[o.payload[1]]).payload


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
    "change_speed": change_speed,
    "add_yaw": add_yaw,
    "course": course,
    "overlap_closest": overlap_closest,
    "obstacle_order": obstacle_order,
    "attack_zone": attack_zone,
    "attack_target": attack_target,
    "defending_zone": defending_zone,
    "raid_command": raid_command,
    "clear_raid_tokens": clear_raid_tokens,
    **squadron_habits.RULES,
}


def habit_choice(game: Game, decision: Decision, cfg: HabitConfig, rng: random.Random) -> Hashable:
    """The payload of one of ``decision.options`` the habits pick; kinds without a rule pick at random."""
    rule = RULES.get(decision.kind)
    if rule is None:
        return rng.choice(decision.options).payload
    return rule(game, decision, cfg, rng)
