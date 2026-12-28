"""The scene: one game position as plain JSON for the page to draw, as one view sees it.

A view is a player index or ``"all"``. Player views are built from ``observe(game, player)`` only, so they hold
nothing that player may not know (see ``armada.engine.observation``): the opponent's dials are None, face-down
damage cards are a count, the event log is the player's redacted one, and a pending decision hidden from its
opponent is sent to that opponent without its options. The ``"all"`` view reads the true state, with each ship's
face-down cards under an extra ``facedown`` key.

Asked for ``table``, the scene also says what the website's game table needs to draw and word it without a
catalog of its own: the ruleset's rounds, phases and hull zones (``rules``), the range ruler, distance bands and
maneuver tool (``measures``: millimetres and degrees, as ``armada/data/measurements.toml`` names them), what each
ship is called (``title``: the name its player gave it, ``given_name``, or else its ``class_title``, the card's name
with a number where the fleet needs one), its card values and its raid tokens, the squadrons (``squadrons``: all about
them is public; ``engaged`` are the enemy squadrons each is engaged with now), the attack being resolved (``attack``:
the engine's ``AttackState``, which is public to both players), whether the pending decision takes a free spot too
(``open``, and ``spot``: for which squadron, how far its centre may go or beside which ship it is placed) and, for
every option of a decision the viewer may see, the engine's payload and what it refers to.

A squadron with 0 ``hull`` need not be ``destroyed``: one that a squadron attacked may answer with a counter first.

Coordinates are millimetres in the world frame (y up, headings in radians anticlockwise from +x); polygons are
lists of ``[x, y]``. Tuples become lists (the records' encoding), so the result goes straight to ``json.dumps``.
"""

from __future__ import annotations

from collections.abc import Hashable, Mapping, Sequence
from dataclasses import asdict, dataclass
from typing import Any, Literal

from armada.data.config import load_ship_geometry
from armada.engine.game import EngineContext, Game
from armada.engine.observation import Observation, ShipView, SquadronView, observe
from armada.engine.records import _encode
from armada.engine.state import GameState, ShipState, SquadronState
from armada.engine.steps import Chance, Decision
from armada.geometry.maneuver import Side, final_pose, tool_footprint
from armada.geometry.primitives import Polygon, Pose
from armada.geometry.shapes import Obstacle, PlacedShip
from armada.rules.attack import ATTACK, AttackState
from armada.rules.engagement import engaged_with
from armada.rules.flow.attack import pool_damage
from armada.rules.flow.maneuver import COURSE
from armada.rules.flow.round import phases
from armada.rules.flow.squadron_activation import MoveSquadron
from armada.view.options import option_fields
from armada.view.spots import waiting


@dataclass(frozen=True)
class CourseEntry:
    """The course answered at timeline index ``index``: the ship, where it started, and the course."""

    index: int
    ship: int
    start: Pose
    clicks: tuple[int, ...]
    side: str | None


View = int | Literal["all"]
ALL: Literal["all"] = "all"


def game_scene(game: Game, view: View, course: CourseEntry | None = None, *, table: bool = False,
               names: Mapping[int, str] | None = None) -> dict[str, Any]:
    """``game``'s position as ``view`` sees it; ``course`` is the last course answered, drawn as the trace.

    With ``table`` the scene also holds what the website's game table reads (see the module docstring): ``rules``,
    ``measures``, ``attack``, ``squadrons``, each ship's titles, card values and raid tokens, whether the decision is
    ``open`` and its ``spot``, and each option's payload and fields; ``names``
    are the names players gave their ships, by uid (public, like the ships). Without ``table`` the scene is exactly
    what the dev display has always been sent, and ``names`` are not in it."""
    players = len(game.state.players)
    if view != ALL and (isinstance(view, bool) or not isinstance(view, int) or not 0 <= view < players):
        raise ValueError(f"view must be a player index below {players} or {ALL!r}, got {view!r}")
    ctx = game.ctx
    if view == ALL:
        pending = game.current()
        s = game.state
        facts = s
        ships = [(_true_view(x), list(x.facedown)) for x in s.ships]
        player_rows = [(p.index, p.score, p.pass_tokens) for p in s.players]
        events = list(s.events)
        obstacles = s.obstacles
        attack = s.bindings.get(ATTACK)
    else:
        obs = observe(game, view)
        pending = obs.pending
        facts = obs
        ships = [(v, None) for v in obs.ships]
        player_rows = [(p.index, p.score, p.pass_tokens) for p in obs.players]
        events = list(obs.events)
        obstacles = obs.obstacles
        attack = dict(obs.bindings).get(ATTACK)
    over = game.is_over()
    result = game.result() if over else None
    by_uid = {v.uid: v for v, _ in ships}
    numbers = _numbers(ctx.cards, [v for v, _ in ships]) if table else None
    out = {
        "game_over": over,
        "result": None if result is None else {"scores": list(result.scores), "winner": result.winner,
                                               "margin": result.margin},
        "play_area": {"width": ctx.play_area.width_mm, "depth": ctx.play_area.depth_mm},
        "obstacles": [obstacle_shape(o) for o in obstacles],
        "round": facts.round, "phase": facts.phase, "first_player": facts.first_player,
        "turn_player": facts.turn_player,
        "players": [{"index": i, "score": score, "pass_tokens": tokens} for i, score, tokens in player_rows],
        "ships": [_ship(ctx, v, facedown, numbers, names or {}) for v, facedown in ships],
        "pending": _pending(ctx, facts, pending, view, table),
        "events": [{"kind": e.kind, "data": _encode(e.data)} for e in events],
        "trace": None if course is None else _trace(ctx, course, by_uid[course.ship]),
    }
    if table:
        out.update(rules=_rules(ctx), measures=_measures(ctx),
                   attack=None if attack is None else _attack(facts, ctx, attack), squadrons=squadron_rows(facts, ctx))
    return out


# ---- parts ----

def _true_view(s: ShipState) -> ShipView:
    """A ship of the true state in the observation's shape, its dials included."""
    return ShipView(
        uid=s.uid, owner=s.owner, card_id=s.card_id, pose=s.pose, speed=s.speed, shields=tuple(s.shields.items()),
        tokens=tuple(s.tokens), dial_count=len(s.dials), dials=tuple(s.dials), revealed_dial=s.revealed_dial,
        command_tokens=tuple(s.command_tokens), faceup=tuple(s.faceup), facedown_count=len(s.facedown),
        resolved_commands=tuple(s.resolved_commands), activated=s.activated, destroyed=s.destroyed,
        raid_tokens=tuple(s.raid_tokens),
    )


def _rules(ctx: EngineContext) -> dict[str, Any]:
    """What the ruleset fixes for the whole game: how many rounds, the phases of a round in order (the values
    ``phase`` takes while the game runs) and the hull zones in their cyclic order."""
    rules = ctx.ruleset.rules
    return {"rounds": rules.rounds, "phases": list(phases(ctx)), "hull_zones": list(rules.hull_zones)}


def _measures(ctx: EngineContext) -> dict[str, Any]:
    """The measuring tools, from the loaded measurements, under their names there: lengths in millimetres
    (``_mm``), angles in degrees (``_deg``). ``range_ruler`` gives the far end of each attack range band, measured
    from the attacking hull zone; ``distance_band_end_mm`` the far end of distance 1, 2, ..."""
    m = ctx.measurements
    tool = {name: list(value) if isinstance(value, tuple) else value for name, value in asdict(m.tool).items()}
    return {"range_ruler": asdict(m.ruler), "distance_band_end_mm": list(m.distance.band_end_mm),
            "maneuver_tool": tool}


def _numbers(cards: Mapping[str, Any],
             units: Sequence[ShipView | SquadronView | SquadronState]) -> dict[int, tuple[int, str]]:
    """Each ship's number among its owner's (from 1, in uid order) and its class title: the name of its card in
    ``cards``, with a number when its owner has several of that card (counted among those, from 1). The same for each
    squadron, when ``units`` are the squadrons."""
    out = {}
    for v in units:
        fleet = [x for x in units if x.owner == v.owner]
        alike = [x for x in fleet if x.card_id == v.card_id]
        name = cards[v.card_id].name
        out[v.uid] = (fleet.index(v) + 1, name if len(alike) == 1 else f"{name} {alike.index(v) + 1}")
    return out


def squadron_rows(facts: GameState | Observation, ctx: EngineContext) -> list[dict[str, Any]]:
    """Every squadron of the game, those destroyed too. A squadron a ship moved over, which waits to be placed, is off
    the table: it engages nobody."""
    numbers, off_table = _numbers(ctx.squadron_cards, facts.squadrons), waiting(facts.stack)
    out = []
    for v in facts.squadrons:
        card, (number, title) = ctx.squadron_cards[v.card_id], numbers[v.uid]
        engaged = () if v.uid in off_table else engaged_with(facts, ctx, v.uid)
        out.append({
            "uid": v.uid, "owner": v.owner, "card_id": v.card_id, "type": card.type, "name": card.name,
            "number": number, "title": title, "centre": list(v.centre),
            "radius": ctx.measurements.squadron_base.radius_mm, "hull": v.hull, "max_hull": card.hull,
            "tokens": _encode(tuple(v.tokens)), "activated": v.activated, "destroyed": v.destroyed,
            "engaged": [uid for uid in engaged if uid not in off_table]})
    return out


def _attack(facts: GameState | Observation, ctx: EngineContext, a: AttackState) -> dict[str, Any]:
    """The attack being resolved, under the engine's names (``armada.rules.attack.AttackState``); its ``deferred``
    steps are the engine's own business and are left out. ``pool`` is the dice as they lie, each with the icons
    its face shows; ``damage`` is the engine's total once it has totaled it (and as defense tokens then change
    it), None before; ``pool_damage`` is what the engine would total from the pool as it is now. ``facts`` says who
    is a squadron."""
    icons = ctx.ruleset.dice.icons
    return {
        "attacker": a.attacker, "attacking_zone": a.attacking_zone, "defender": a.defender,
        "defending_zone": a.defending_zone, "range": a.range, "obstructed": a.obstructed, "kind": a.kind,
        "pool": [{"color": color, "face": face, "icons": dict(icons[face]), "spent": i in a.spent_dice,
                  "locked": i in a.locked} for i, (color, face) in enumerate(a.pool)],
        "spent_dice": list(a.spent_dice), "locked": list(a.locked), "locked_tokens": list(a.locked_tokens),
        "spent_tokens": list(a.spent_tokens), "spent_types": list(a.spent_types), "critical": a.critical,
        "prevented_criticals": list(a.prevented_criticals),
        "damage": a.damage, "pool_damage": pool_damage(facts, ctx, a), "redirects": _encode(a.redirects),
    }


def _ship(ctx: EngineContext, v: ShipView, facedown: list[str] | None,
          numbers: Mapping[int, tuple[int, str]] | None, names: Mapping[int, str]) -> dict[str, Any]:
    placed = PlacedShip(ctx.shapes[v.card_id], v.pose)
    card = ctx.cards[v.card_id]
    out = {
        "uid": v.uid, "owner": v.owner, "card_id": v.card_id, "art": load_ship_geometry(v.card_id).art,
        "name": card.name,
        "pose": list(v.pose), "speed": v.speed, "shields": _encode(v.shields), "tokens": _encode(v.tokens),
        "dials": None if v.dials is None else list(v.dials), "dial_count": v.dial_count,
        "revealed_dial": v.revealed_dial, "command_tokens": list(v.command_tokens), "faceup": list(v.faceup),
        "facedown_count": v.facedown_count, "destroyed": v.destroyed, "activated": v.activated,
        **ship_geometry(placed),
    }
    if facedown is not None:
        out["facedown"] = facedown
    if numbers is not None:
        number, class_title = numbers[v.uid]
        given = names.get(v.uid)
        out.update(title=given or class_title, class_title=class_title, given_name=given, number=number,
                   hull=card.hull, command=card.command, raid_tokens=list(v.raid_tokens),
                   max_shields=[[zone, card.shields[zone]] for zone, _ in v.shields])
    return out


def ship_geometry(placed: PlacedShip) -> dict[str, Any]:
    """The shapes a ship's token is drawn from, for a ship at ``placed``'s pose: its ``base``, and by hull zone
    (pairs, in the ship's own order of zones) the zone's outline (``zones``), its firing arc (``arcs``) and its
    targeting point (``targeting``). The game scene sends these for every ship and the setup stage for every
    ship placed; for a ship at the pose ``(0, 0, 0)`` they are the ship's own frame (origin at the centre of the
    base, +x forward, +y to its left), which is how the setup stage sends the next ship's."""
    return {"base": poly(placed.base), "zones": _by_zone(placed.zones, poly),
            "arcs": _by_zone(placed.arc_regions, poly), "targeting": _by_zone(placed.targeting, list)}


def obstacle_shape(o: Obstacle) -> dict[str, Any]:
    """An obstacle as the page draws it; the setup stage shows obstacles with this too."""
    return {"name": o.name, "kind": o.kind, "pieces": [poly(p) for p in o.pieces],
            "circle": None if o.circle is None else [list(o.circle[0]), o.circle[1]]}


def _spot(facts: GameState | Observation, ctx: EngineContext, p: Decision) -> dict[str, Any] | None:
    """What an open decision asks a spot for: the squadron, and either how far its centre may go from where it is or
    the ship it is placed beside. None for any other decision."""
    if not p.open:
        return None
    context, step = dict(p.context), facts.stack[-1]
    return {"squadron": context["squadron"], "ship": context.get("ship"),
            "reach_mm": step._reach(facts, ctx) if isinstance(step, MoveSquadron) else None}


def _pending(ctx: EngineContext, facts: GameState | Observation, p: Decision | Chance | None, view: View,
             table: bool) -> dict[str, Any] | None:
    if p is None:
        return None
    if isinstance(p, Chance):
        return {"type": "chance", "kind": p.kind}
    concealed = p.hidden_from_opponent and view != ALL and view != p.player
    more = (lambda o: {"payload": _encode(o.payload), **option_fields(ctx, p, o.payload)}) if table else (lambda o: {})
    context: Mapping[str, Hashable] = dict(p.context)
    return {
        "type": "decision", "player": p.player, "kind": p.kind, "prompt": p.prompt,
        "context": [[k, _encode(v)] for k, v in p.context],
        "options": None if concealed else [
            {"index": i, "label": o.label, **more(o)} for i, o in enumerate(p.options)],
        "hidden": p.hidden_from_opponent, "is_course": p.kind == COURSE, "ship": context.get("ship"),
        **({"open": p.open, "spot": _spot(facts, ctx, p)} if table else {}),
    }


def _trace(ctx: EngineContext, course: CourseEntry, now: ShipView) -> dict[str, Any]:
    """The course as set (start, tool, where the tool puts the ship) against where the ship is now."""
    shape = ctx.shapes[now.card_id]
    start = PlacedShip(shape, course.start)
    speed, tool = len(course.clicks), ctx.measurements.tool
    side: Side = course.side  # type: ignore[assignment]  # None only at speed 0, where the tool is unused
    planned: Pose = final_pose(start, speed, course.clicks, side, tool)
    return {
        "ship": course.ship, "start": poly(start.base),
        "tool": [poly(r) for r in tool_footprint(start, speed, course.clicks, side, tool)],
        "planned": poly(PlacedShip(shape, planned).base), "actual": poly(PlacedShip(shape, now.pose).base),
        "differs": planned != now.pose,
    }


def poly(polygon: Polygon) -> list[list[float]]:
    """A polygon as JSON data: the one encoding of shapes every page message uses."""
    return [list(p) for p in polygon]


_poly, _obstacle = poly, obstacle_shape  # the names armada/display and its tests import


def _by_zone(by_zone: Mapping[str, Any], encode: Any) -> list[list[Any]]:
    return [[zone, encode(value)] for zone, value in by_zone.items()]
