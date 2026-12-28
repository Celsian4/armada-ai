"""How bots play squadrons: a rule of thumb for each decision about them (squadrons design 10).

The habits (``armada.bots.habits``) ask these rules for the kinds of decision that came with squadrons, and for the
older kinds when an option or a side of the attack is a squadron. As theirs, a rule reads the game and never changes it,
answers with one of the options, and draws no random number.

Everything is weighed in fleet points. An attack is worth its expected damage, no more than its target has left, times
the target's points per hull point (``best_attack_value``). A place is worth the best attack from there, less what the
enemies that reach it would deal back, plus a bonus for what the squadron keeps from the enemy there (``spot_score``).

These are estimates. They leave out the dice that keywords add or reroll, defense tokens, and what the other side does
in between.
"""

from __future__ import annotations

import math
import random
from collections.abc import Hashable, Iterable, Iterator
from dataclasses import replace
from itertools import islice
from typing import TYPE_CHECKING

from armada.bots.dice_value import attack_damage, die_expected_damage
from armada.engine.state import SquadronState
from armada.geometry.overlap import squadron_move_reach
from armada.geometry.primitives import point_polygon_distance
from armada.geometry.shapes import PlacedShip, PlacedSquadron
from armada.rules import checks
from armada.rules.attack import attack_state
from armada.rules.conditions import _ship, _squadron, _unit, is_squadron
from armada.rules.engagement import engaged_with, engages, held, holds_engaged
from armada.rules.flow.activation import BOTH, DIAL, NOT_NOW, TOKEN
from armada.rules.flow.attack import NO_MORE, _ship_targets, counts_criticals
from armada.rules.flow.attack_targets import (
    _anti_squadron, _battery, _dice_at, _reach, squadron_attack_choices, squadron_attack_dice, squadron_dice,
    squadron_targets,
)
from armada.rules.flow.squadron_activation import ATTACK, MOVE, SQUADRON_MOVE
from armada.rules.flow.squadron_command import in_command_range, relays_reaching
from armada.rules.registry import SHIP_OPTION, SQUADRON_OPTION
from armada.rules.spots import spot_of
from armada.rules.windows import DONE

if TYPE_CHECKING:
    from armada.bots.profiles import HabitConfig
    from armada.engine.game import EngineContext, Game
    from armada.engine.observation import Observation
    from armada.engine.state import GameState, ShipState, Unit
    from armada.engine.steps import Decision
    from armada.geometry.primitives import Point

SQUADRON = "squadron"  # the command that activates squadrons


# ---- what an attack is worth ----

def _gain(ctx: EngineContext, target: Unit, zone: str | None, damage: float, finish: float = 0.0) -> float:
    """What ``damage`` on ``target`` is worth: no more than it has left counts, and if that is reached, ``finish`` times
    the target's points on top. A ship has left its hull points and the shields of ``zone``, or without one its lowest
    shields."""
    if isinstance(target, SquadronState):
        card, left = ctx.squadron_cards[target.card_id], target.hull
    else:
        card = ctx.cards[target.card_id]
        shields = min(target.shields.values()) if zone is None else target.shields[zone]
        left = card.hull - len(target.faceup) - len(target.facedown) + shields
    if left <= 0:
        return 0.0
    return min(damage, left) * card.points / card.hull + finish * card.points * (damage >= left)


def _attack_values(game: Game, uid: int, at: Point | None = None, finish: float = 0.0) -> dict[int, float]:
    """What each target that squadron ``uid`` can attack is worth to it, by uid: standing where it is, or ``at``. Of a
    ship the best hull zone counts."""
    g, ctx = game.state, game.ctx
    if at is not None:
        g = replace(g, squadrons=[replace(s, centre=at) if s.uid == uid else s for s in g.squadrons])
    choices = squadron_attack_choices(g, ctx, uid)
    if not choices:
        return {}
    me = _squadron(g, uid)
    criticals = checks.may(g, ctx, me, checks.COUNT_CRITICALS) is not None
    out: dict[int, float] = {}
    for c in choices:
        at_squadron = c.zone is None
        dice = squadron_attack_dice(g, ctx, me, c.kind, at_squadron)
        damage = attack_damage(ctx, dice, criticals and not at_squadron, c.obstructed)
        out[c.defender] = max(out.get(c.defender, 0.0), _gain(ctx, _unit(g, c.defender), c.zone, damage, finish))
    return out


def best_attack_value(game: Game, uid: int, at: Point | None = None) -> float:
    """The most that an attack of squadron ``uid`` is worth from where it is, or as if it stood ``at``: expected damage,
    no more than the target has left, times the target's points per hull point. 0 if it can attack nothing."""
    return max(_attack_values(game, uid, at).values(), default=0.0)


# ---- distances ----

def _apart(point: Point, other: PlacedShip | PlacedSquadron, radius: float) -> float:
    """From a squadron's base at ``point`` to the base ``other``."""
    if isinstance(other, PlacedSquadron):
        return math.dist(point, other.centre) - radius - other.radius
    return point_polygon_distance(point, other.base) - radius


def _speed_reach(ctx: EngineContext, squadron: SquadronState) -> float:
    """How far (mm) the squadron can move."""
    return squadron_move_reach(squadron.placed(ctx.measurements), ctx.squadron_cards[squadron.card_id].speed,
                               ctx.measurements)


def _own_kind(ctx: EngineContext) -> tuple[str, float]:
    """The attack that every squadron can make when it activates, without a keyword, and how far (mm) it reaches."""
    name, spec = next((n, k) for n, k in ctx.ruleset.rules.attack_kinds.items()
                      if k.distance is not None and k.keyword is None)
    return name, ctx.measurements.distance.band_end_mm[spec.distance - 1]


Prey = tuple[PlacedShip | PlacedSquadron, float]  # an enemy, and what an attack on it is worth


Enemies = tuple[list[tuple["ShipState", PlacedShip]], list[tuple[SquadronState, PlacedSquadron]]]


def _enemies(game: Game, me: SquadronState, within: float = math.inf) -> Enemies:
    """The enemy ships and squadrons whose base is at most ``within`` (mm) from that of ``me``, each with its base."""
    g, ctx = game.state, game.ctx
    radius = ctx.measurements.squadron_base.radius_mm
    return ([(s, base) for s in g.ships if s.owner != me.owner and not s.destroyed
             if _apart(me.centre, base := s.placed(ctx.shapes), radius) <= within],
            [(s, base) for s in g.squadrons if s.owner != me.owner and not s.destroyed
             if _apart(me.centre, base := s.placed(ctx.measurements), radius) <= within])


def _prey(game: Game, me: SquadronState, enemies: Enemies) -> list[Prey]:
    """Those of ``enemies`` that ``me`` would hurt with its own attack from beside them."""
    g, ctx = game.state, game.ctx
    ships, squadrons = enemies
    kind, _ = _own_kind(ctx)
    out: list[Prey] = []
    if ships:
        criticals = checks.may(g, ctx, me, checks.COUNT_CRITICALS) is not None
        damage = attack_damage(ctx, squadron_attack_dice(g, ctx, me, kind, at_squadron=False), criticals)
        out += [(base, _gain(ctx, s, None, damage)) for s, base in ships if damage]
    if squadrons:
        damage = attack_damage(ctx, squadron_attack_dice(g, ctx, me, kind, at_squadron=True), criticals=False)
        out += [(base, _gain(ctx, s, None, damage)) for s, base in squadrons if damage]
    return out


def attack_in_reach(game: Game, uid: int) -> float:
    """The most that an attack of squadron ``uid`` is worth after a move: its best target within its speed and the
    distance of its attack, by the bases alone. What it would be engaged with there and what blocks its sight are left
    out. One that is held attacks from where it is."""
    g, ctx = game.state, game.ctx
    me, m = _squadron(g, uid), ctx.measurements
    enemies = _enemies(game, me, _speed_reach(ctx, me) + _own_kind(ctx)[1])
    # Only a squadron at distance 1 can hold it, and most have none there: that is quicker to see than who holds it.
    touch = m.distance.band_end_mm[0] + 2 * m.epsilon_mm  # past the tolerance of the rules
    if any(_apart(me.centre, base, base.radius) <= touch for _, base in enemies[1]) and held(g, ctx, uid):
        return best_attack_value(game, uid)
    return max((value for _, value in _prey(game, me, enemies)), default=0.0)


# ---- what a place is worth ----

class _Outlook:
    """What squadron ``uid`` weighs its places by; worked out once for all of them."""

    def __init__(self, game: Game, uid: int, cfg: HabitConfig) -> None:
        g, ctx = game.state, game.ctx
        self.game, self.uid, self.cfg, self.m = game, uid, cfg, ctx.measurements
        self.me = me = _squadron(g, uid)
        self.radius = self.m.squadron_base.radius_mm
        self.kind, self.attack_reach = _own_kind(ctx)
        ends = self.m.distance.band_end_mm
        self.longest = self.m.epsilon_mm + max(ends[k.distance - 1] for k in ctx.ruleset.rules.attack_kinds.values()
                                               if k.distance is not None)  # no attack reaches farther
        self.speed_reach = _speed_reach(ctx, me)
        self.obstacles = g.obstacles
        self.ships = tuple([s.placed(ctx.shapes) for s in g.ships if not s.destroyed])
        self.prey = _prey(game, me, _enemies(game, me))
        card = ctx.squadron_cards[me.card_id]
        self.per_hull, self.worth = card.points / card.hull, me.hull * card.points / card.hull
        enemies = [s for s in g.squadrons if s.owner != me.owner and not s.destroyed]
        reaches = {s.uid: self._enemy_reach(s) for s in enemies}
        self.fire = [*self._fire_of_squadrons(enemies, reaches), *self._fire_of_ships()]
        bombers = [s for s in enemies if checks.may(g, ctx, s, checks.COUNT_CRITICALS) is not None]
        self.held_here = [s.placed(self.m) for s in bombers] if holds_engaged(g, ctx, uid) else []
        friends = [s.placed(ctx.shapes) for s in g.ships if s.owner == me.owner and not s.destroyed]
        self.wards = [(ship, b.centre) for ship in friends for b in bombers
                      if _apart(b.centre, ship, self.radius) <= reaches[b.uid]]

    def _enemy_reach(self, enemy: SquadronState) -> float:
        """How far (mm) the enemy squadron can attack after a move, which it has none of while another than ``me`` holds
        it."""
        g, ctx = self.game.state, self.game.ctx
        kept = any(u != self.uid and holds_engaged(g, ctx, u) for u in engaged_with(g, ctx, enemy.uid))
        return self.attack_reach + (0.0 if kept else _speed_reach(ctx, enemy))

    def _fire_of_squadrons(self, enemies: Iterable[SquadronState],
                           reaches: dict[int, float]) -> list[tuple[PlacedSquadron, float, float]]:
        """Each enemy squadron, how far it reaches, and what its attack would cost ``me``. It has one attack, so its
        cost is shared with the friends it could attack instead."""
        g, ctx = self.game.state, self.game.ctx
        friends = [s.centre for s in g.squadrons
                   if s.owner == self.me.owner and s.uid != self.uid and not s.destroyed]
        out = []
        for enemy in enemies:
            dice = squadron_attack_dice(g, ctx, enemy, self.kind, at_squadron=True)
            damage = attack_damage(ctx, dice, criticals=False)
            if damage:
                base, reach = enemy.placed(self.m), reaches[enemy.uid]
                others = sum(_apart(friend, base, self.radius) <= reach for friend in friends)
                out.append((base, reach, damage * self.per_hull / (1 + others)))
        return out

    def _fire_of_ships(self) -> list[tuple[PlacedShip, float, float]]:
        """The same for each enemy ship, all round. A ship attacks every squadron in its arc, so nothing is shared."""
        g, ctx, ruler = self.game.state, self.game.ctx, self.m.ruler
        ends = ruler.close_mm, ruler.medium_mm, ruler.long_mm
        return [(ship.placed(ctx.shapes), ends[_reach(ctx, dice)], attack_damage(ctx, dice, False) * self.per_hull)
                for ship in g.ships if ship.owner != self.me.owner and not ship.destroyed
                if (dice := _anti_squadron(ctx, ship))]

    def _dealt(self, point: Point) -> float:
        """What the best attack from ``point`` is worth. If there is none, what the best one later is worth, divided by
        the turns until then: one, and as many more as the way there takes."""
        ways = [(_apart(point, enemy, self.radius), value) for enemy, value in self.prey]
        now = 0.0
        if any(way <= self.longest for way, _ in ways):
            finish = self.cfg.squadrons_finish_bonus
            now = max(_attack_values(self.game, self.uid, point, finish).values(), default=0.0)
        return now or max((value / (1 + max(1.0, (way - self.attack_reach) / self.speed_reach))
                           for way, value in ways), default=0.0)

    def score(self, point: Point) -> float:
        cfg = self.cfg
        taken = min(self.worth, sum([cost for enemy, reach, cost in self.fire
                                     if _apart(point, enemy, self.radius) <= reach]))
        base = PlacedSquadron.at(point, self.m)
        holds = sum(engages(base, bomber, self.ships, self.obstacles, self.m) for bomber in self.held_here)
        shields = any(_apart(point, ship, self.radius) <= self.attack_reach
                      and math.dist(point, bomber) < point_polygon_distance(bomber, ship.base)
                      for ship, bomber in self.wards)
        return (self._dealt(point) - cfg.squadrons_return_fire_weight * taken
                + cfg.squadrons_hold_bomber_bonus * holds + cfg.squadrons_shield_friend_bonus * shields)


def spot_score(game: Game, uid: int, point: Point, cfg: HabitConfig) -> float:
    """What it is worth to squadron ``uid`` to stand at ``point``, in fleet points: the best attack from there, or when
    there is none the best to come, for less the longer it takes; less what the enemies that reach the place would deal
    back; plus the bonuses for each enemy bomber held there and for standing between a bomber and a friendly ship."""
    return _Outlook(game, uid, cfg).score(point)


# ---- moving and placing ----

def _context(decision: Decision) -> dict:
    return dict(decision.context)


def _first(decision: Decision) -> Hashable:
    return decision.options[0].payload


def squadron_move(game: Game, decision: Decision, cfg: HabitConfig, rng: random.Random) -> Hashable:
    """The suggested spot that scores best; of equals the shortest move."""
    outlook = _Outlook(game, _context(decision)["squadron"], cfg)
    start = outlook.me.centre

    def rank(payload: Hashable) -> tuple[float, float]:
        spot = spot_of(payload)
        return outlook.score(spot), -math.dist(start, spot)

    return max((o.payload for o in decision.options), key=rank)


def short_look(decision: Decision, cfg: HabitConfig) -> Decision:
    """The decision as a playout sees it: of a squadron's move only staying, which is the first suggestion, and the
    first ``playout_spots`` others. Any other decision as it is."""
    if decision.kind != SQUADRON_MOVE:
        return decision
    return replace(decision, options=decision.options[:1 + cfg.squadrons_playout_spots])


def overlapped_squadron(game: Game, decision: Decision, cfg: HabitConfig, rng: random.Random) -> Hashable:
    """Of the squadrons a ship moved over, the player's own come first, while there is most room for them, the one with
    the most to attack before the others; then the enemy's."""
    g = game.state
    mine = [o.payload for o in decision.options if _squadron(g, o.payload[1]).owner == decision.player]
    return max(mine, key=lambda p: attack_in_reach(game, p[1]), default=_first(decision))


def place_squadron(game: Game, decision: Decision, cfg: HabitConfig, rng: random.Random) -> Hashable:
    """An own squadron goes to the suggested spot that is best for it, an enemy's to the one that is worst for it."""
    outlook = _Outlook(game, _context(decision)["squadron"], cfg)
    pick = max if outlook.me.owner == decision.player else min
    return pick((o.payload for o in decision.options), key=lambda p: outlook.score(spot_of(p)))


# ---- activating ----

def _urgency(game: Game, uid: int) -> tuple[bool, float]:
    """Which squadron to activate: one that is engaged and can attack before any other, then the one whose attack, now
    or after a move, is worth most."""
    now = best_attack_value(game, uid)
    return now > 0 and bool(engaged_with(game.state, game.ctx, uid)), max(now, attack_in_reach(game, uid))


def activate_squadron(game: Game, decision: Decision, cfg: HabitConfig, rng: random.Random) -> Hashable:
    return max((o.payload for o in decision.options), key=lambda p: _urgency(game, p[1]))


def command_squadron(game: Game, decision: Decision, cfg: HabitConfig, rng: random.Random) -> Hashable:
    """As in the Squadron phase, but none that has nothing to attack: it can move there later as well."""
    ranked = [(_urgency(game, o.payload[1]), o.payload) for o in decision.options if o.payload != NO_MORE]
    urgency, payload = max(ranked, key=lambda r: r[0], default=((False, 0.0), NO_MORE))
    return payload if urgency[1] > 0 else NO_MORE


def squadron_action(game: Game, decision: Decision, cfg: HabitConfig, rng: random.Random) -> Hashable:
    """Attack when there is something to attack, else move. A squadron that may do both moves first if a better target
    is in its reach."""
    payloads = [o.payload for o in decision.options]
    if not {(MOVE,), (ATTACK,)} <= set(payloads):
        return _first(decision)  # one of the two; to be done comes last
    g, ctx, context = game.state, game.ctx, _context(decision)
    uid = context["squadron"]
    now = best_attack_value(game, uid)
    both = (context["by_command"]
            or checks.may(g, ctx, _squadron(g, uid), checks.MOVE_AND_ATTACK_IN_PHASE) is not None)
    return (MOVE,) if not now or (both and attack_in_reach(game, uid) > now) else (ATTACK,)


# ---- the Squadron command ----

def ready_squadrons(game: Game, ship: ShipState) -> Iterator[int]:
    """The squadrons that ``ship`` could activate by a command now (``commandable``) and that have an enemy in reach.
    One at a time, and what is slow to find out last: few callers need them all, and mostly there are none."""
    g, ctx = game.state, game.ctx
    for s in g.squadrons:
        if (s.owner == ship.owner and not s.activated and not s.destroyed and attack_in_reach(game, s.uid) > 0
                and (in_command_range(g, ctx, ship.uid, s.uid) or relays_reaching(g, ctx, ship.uid, s.uid))):
            yield s.uid


def any_ready(game: Game, ship: ShipState) -> bool:
    """Whether there is one of the ``ready_squadrons``."""
    return next(ready_squadrons(game, ship), None) is not None


def _dial_activates(game: Game, ship: ShipState) -> int:
    """How many squadrons the ship's Squadron dial activates."""
    return checks.stat(game.state, game.ctx, ship, SQUADRON)


def wants_squadron_dial(game: Game, ship: ShipState, cfg: HabitConfig) -> bool:
    """Whether a Squadron dial would activate ``dial_min_ready`` squadrons with an enemy in reach, as things are."""
    wanted = cfg.squadrons_dial_min_ready
    if not game.state.squadrons or _dial_activates(game, ship) < wanted:
        return False
    return len(list(islice(ready_squadrons(game, ship), wanted))) == wanted


def use_squadron_command(game: Game, decision: Decision, cfg: HabitConfig, rng: random.Random) -> Hashable:
    """Resolve the command when a squadron near has an enemy in reach; with dial and token only if the dial activates
    too few."""
    ship = _ship(game.state, _context(decision)["ship"])
    payloads, ready = [o.payload for o in decision.options], len(list(ready_squadrons(game, ship)))
    if not ready:
        return NOT_NOW
    if BOTH in payloads and ready > _dial_activates(game, ship):
        return BOTH
    return DIAL if DIAL in payloads else TOKEN


# ---- attacks ----

def only_squadrons(game: Game, ship: ShipState, zone: str) -> bool:
    """Whether hull zone ``zone`` has squadrons to attack and no ship."""
    g, ctx = game.state, game.ctx
    return bool(squadron_targets(g, ctx, ship.uid, zone)) and not _ship_targets(g, ctx, ship.uid, zone)


def among_squadrons(game: Game, decision: Decision) -> bool:
    """Whether a squadron attacks or is one of the targets of this ``attack_target`` decision."""
    return (is_squadron(game.state, _context(decision)["attacker"])
            or any(o.payload[0] == SQUADRON_OPTION for o in decision.options))


def _zone_values(game: Game, ship: ShipState, zone: str, finish: float) -> dict[int, float]:
    """What each target of ``zone`` is worth to the ship, by uid."""
    g, ctx = game.state, game.ctx
    battery = _battery(ctx, ship, zone)
    out: dict[int, float] = {}
    for t in _ship_targets(g, ctx, ship.uid, zone):
        damage = attack_damage(ctx, _dice_at(ctx, battery, t.range), True, t.obstructed)
        out[t.defender] = max(out.get(t.defender, 0.0), _gain(ctx, _ship(g, t.defender), t.zone, damage, finish))
    for t in squadron_targets(g, ctx, ship.uid, zone):
        damage = attack_damage(ctx, squadron_dice(ctx, ship, t.range), False, t.obstructed)
        out[t.defender] = _gain(ctx, _squadron(g, t.defender), None, damage, finish)
    return out


def attack_target(game: Game, decision: Decision, cfg: HabitConfig, rng: random.Random) -> Hashable:
    """The target whose attack is worth most, a likely end to it included. A ship's hull zone attacks every squadron in
    its arc, one after the other, so they count together against a ship; the best of them comes first."""
    context, finish = _context(decision), cfg.squadrons_finish_bonus
    uid = context["attacker"]
    by_ship = not is_squadron(game.state, uid)
    values = (_zone_values(game, _ship(game.state, uid), context["attacking_zone"], finish) if by_ship
              else _attack_values(game, uid, finish=finish))
    offered = [o.payload for o in decision.options if o.payload != NO_MORE]
    ships = [p for p in offered if p[0] == SHIP_OPTION]
    squadrons = [p for p in offered if p[0] == SQUADRON_OPTION]
    if by_ship and ships and squadrons:
        together = sum(values[u] for _, u in squadrons)
        offered = ships if max(values[u] for _, u in ships) >= together else squadrons
    return max(offered, key=lambda p: values[p[1]], default=NO_MORE)


def reroll_dice(game: Game, decision: Decision, cfg: HabitConfig, rng: random.Random) -> Hashable:
    """The attacker rerolls its dice below their color's average, the defender the attacker's above it; the farthest
    from it first."""
    g, ctx = game.state, game.ctx
    a = attack_state(g)
    criticals, sign = counts_criticals(g, ctx, a), 1 if decision.player == _unit(g, a.attacker).owner else -1

    def gain(i: int) -> float:
        color, face = a.pool[i]
        icons = ctx.ruleset.dice.icons[face]
        shown = icons.get("hit", 0) + (icons.get("crit", 0) if criticals else 0)
        return sign * (die_expected_damage(ctx, color, criticals) - shown)

    dice = [o.payload for o in decision.options if o.payload != DONE]
    best = max(dice, key=gain)
    return best if gain(best) > 0 else DONE


# ---- who decides about a squadron ----

def about_squadrons(g: GameState | Observation, decision: Decision) -> bool:
    """Whether a squadron is what acts in this decision, or all there is to choose from (besides choosing none)."""
    options = [o.payload for o in decision.options if o.payload not in (NO_MORE, DONE)]
    if options and all(isinstance(p, tuple) and p[0] == SQUADRON_OPTION for p in options):
        return True
    context = _context(decision)
    acting = context.get("squadron", context.get("own"))
    if acting is None:  # in an attack: the side that decides
        sides = [context[role] for role in ("attacker", "defender") if role in context]
        mine = {u.uid for u in (*g.ships, *g.squadrons) if u.owner == decision.player}
        acting = next((uid for uid in sides if uid in mine), None)
    return acting is not None and is_squadron(g, acting)


RULES = {
    "activate_squadron": activate_squadron,
    "command_squadron": command_squadron,
    "squadron_action": squadron_action,
    "squadron_move": squadron_move,
    "overlapped_squadron": overlapped_squadron,
    "place_squadron": place_squadron,
    "reroll_dice": reroll_dice,
}
