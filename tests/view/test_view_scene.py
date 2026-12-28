"""game_scene over a Game: a player's view never holds the opponent's dials."""

import json

from armada.display.config import load_display_config
from armada.display.session import CourseEntry as DisplayCourseEntry
from armada.display.session import Session
from armada.engine.game import Game
from armada.engine.setup import new_game
from armada.engine.steps import Decision
from armada.geometry.overlap import squadron_move_reach
from armada.rules.compiler import load_ruleset
from armada.rules.flow.squadron_activation import MoveSquadron
from armada.seats.registry import HUMAN
from armada.view.scene import ALL, CourseEntry, game_scene
from tests.rules.flow.test_squadron_overlap import STRAIGHT
from tests.squadrons import die, flying, in_attack, squadron_scenario

RS = "amg-1.6.0"
SCEN = "core_learn"
DIAL_SET = "dial_set"


def test_game_scene_hides_dials():
    s = Session.new(RS, SCEN, 1, ("random", "random"), load_display_config())
    commands = s.ctx.ruleset.rules.commands
    checked = 0
    while True:
        p = s.game.current()
        if p is None or s.game.is_over():
            break
        for view in (0, 1):
            out = game_scene(s.game, view)
            for ship in out["ships"]:
                if ship["owner"] != view:
                    assert ship["dials"] is None
            theirs = [e for e in out["events"] if e["kind"] == DIAL_SET
                      and s.game.state.ships[e["data"][0]].owner != view]
            text = json.dumps(theirs)
            assert not [c for c in commands if json.dumps(c) in text]
            checked += bool(out["events"])
        if not s.advance():
            break
    assert checked
    assert all(x["dials"] is not None for x in game_scene(s.game, ALL)["ships"] if x["dial_count"])


def test_course_entry_is_shared():
    assert DisplayCourseEntry is CourseEntry


def test_shape_encoders_are_public():
    from armada.data.config import load_obstacles
    from armada.geometry.primitives import Pose
    from armada.geometry.shapes import Obstacle
    from armada.view import scene as view_scene

    square = ((0.0, 0.0), (2.0, 0.0), (2.0, 2.0), (0.0, 2.0))
    assert view_scene.poly(square) == [[0.0, 0.0], [2.0, 0.0], [2.0, 2.0], [0.0, 2.0]]
    for spec in load_obstacles().values():
        placed = Obstacle.place(spec, Pose(0.0, 0.0, 0.0))
        shown = view_scene.obstacle_shape(placed)
        assert (shown["name"], shown["kind"]) == (placed.name, placed.kind)
        assert shown["pieces"] == [view_scene.poly(p) for p in placed.pieces]
        assert shown["circle"] == (None if placed.circle is None else [list(placed.circle[0]), placed.circle[1]])
    # the old names stay, for the dev display and its tests
    assert view_scene._poly is view_scene.poly and view_scene._obstacle is view_scene.obstacle_shape


# ---- what the game table reads: the rules, the measures, the ships' cards, the attack, structured options ----

def table_scene(game, view):
    return game_scene(game, view, table=True)


def test_without_table_the_scene_is_the_dev_displays():
    s = Session.new(RS, SCEN, 1, ("random", "random"), load_display_config())
    added = {"rules", "measures", "attack", "squadrons"}
    for view in (0, 1, ALL):
        plain, full = game_scene(s.game, view), table_scene(s.game, view)
        assert set(full) - set(plain) == added
        assert set(full["ships"][0]) - set(plain["ships"][0]) == {
            "title", "class_title", "given_name", "number", "hull", "command", "max_shields", "raid_tokens"}
        assert set(full["pending"]) - set(plain["pending"]) == {"open", "spot"}
        assert all(set(o) == {"index", "label"} for o in plain["pending"]["options"] or ())
        for key in set(plain) - {"ships", "pending"}:
            assert plain[key] == full[key]

def _games(seeds=(1, 2, 3)):
    """Every position of whole games between random bots, as (session, pending)."""
    for seed in seeds:
        s = Session.new(RS, SCEN, seed, ("random", "random"), load_display_config())
        while (p := s.game.current()) is not None and not s.game.is_over():
            yield s, p
            if not s.advance():
                break


def test_scene_says_the_rounds_the_phases_and_the_measures():
    from dataclasses import asdict

    from armada.rules.flow import command_phase, ship_phase, squadron_phase, status_phase

    s = Session.new(RS, SCEN, 1, ("random", "random"), load_display_config())
    ctx = s.ctx
    for view in (0, 1, ALL):
        out = table_scene(s.game, view)
        assert out["rules"] == {
            "rounds": ctx.ruleset.rules.rounds, "hull_zones": list(ctx.ruleset.rules.hull_zones),
            "phases": [command_phase.PHASE, ship_phase.PHASE, squadron_phase.PHASE, status_phase.PHASE]}
        m = out["measures"]
        assert m["range_ruler"] == asdict(ctx.measurements.ruler)
        assert set(m["range_ruler"]) == {"close_mm", "medium_mm", "long_mm"}
        assert m["distance_band_end_mm"] == list(ctx.measurements.distance.band_end_mm)
        tool = ctx.measurements.tool
        assert m["maneuver_tool"] == {**asdict(tool), "segment_lengths_mm": list(tool.segment_lengths_mm)}
        json.dumps(out)
    phases = {table_scene(g.game, 0)["phase"] for g, _ in _games((1,))}
    assert phases <= set(table_scene(s.game, 0)["rules"]["phases"]) and len(phases) > 1


def test_ships_carry_what_their_cards_say():
    s = Session.new(RS, SCEN, 1, ("random", "random"), load_display_config())
    out = table_scene(s.game, 0)
    for shown, ship in zip(out["ships"], s.game.state.ships):
        card = s.ctx.cards[ship.card_id]
        assert shown["hull"] == card.hull and shown["command"] == card.command
        assert shown["max_shields"] == [[zone, card.shields[zone]] for zone, _ in shown["shields"]]
        mine = [x for x in s.game.state.ships if x.owner == ship.owner]
        assert shown["number"] == mine.index(ship) + 1
        alike = [x for x in mine if x.card_id == ship.card_id]
        assert shown["title"] == (card.name if len(alike) == 1 else f"{card.name} {alike.index(ship) + 1}")
    titles = [(x["owner"], x["title"]) for x in out["ships"]]
    assert len(set(titles)) == len(titles)  # a title tells a player's ships apart


def test_a_named_ship_keeps_its_class_title_beside_its_name():
    s = Session.new(RS, SCEN, 1, ("random", "random"), load_display_config())
    uid = s.game.state.ships[-1].uid
    for view in (0, 1, ALL):
        plain = table_scene(s.game, view)
        named = game_scene(s.game, view, table=True, names={uid: "Tantive IV"})
        for was, now in zip(plain["ships"], named["ships"]):
            assert was["given_name"] is None and was["title"] == was["class_title"]
            given = {"given_name": "Tantive IV", "title": "Tantive IV"} if was["uid"] == uid else {}
            assert now == {**was, **given}
        assert {**named, "ships": None} == {**plain, "ships": None}
        # the dev display's scene knows nothing of names
        assert game_scene(s.game, view, names={uid: "Tantive IV"}) == game_scene(s.game, view)


def test_attack_is_the_engines_attack_state():
    from armada.rules.attack import ATTACK
    from armada.rules.flow.attack import pool_damage

    seen = dict.fromkeys(("none", "no_dice", "dice", "spent_die", "locked_token", "spent_token", "damage",
                          "obstructed"), 0)
    for s, _ in _games():
        a = s.game.state.bindings.get(ATTACK)
        for view in (0, 1, ALL):
            got = table_scene(s.game, view)["attack"]
            if a is None:
                assert got is None
                seen["none"] += 1
                continue
            icons = s.ctx.ruleset.dice.icons
            assert got == {
                "attacker": a.attacker, "attacking_zone": a.attacking_zone, "defender": a.defender,
                "defending_zone": a.defending_zone, "range": a.range, "obstructed": a.obstructed,
                "kind": a.kind,
                "pool": [{"color": color, "face": face, "icons": dict(icons[face]), "spent": i in a.spent_dice,
                          "locked": i in a.locked} for i, (color, face) in enumerate(a.pool)],
                "spent_dice": list(a.spent_dice), "locked": list(a.locked),
                "locked_tokens": list(a.locked_tokens), "spent_tokens": list(a.spent_tokens),
                "spent_types": list(a.spent_types), "critical": a.critical, "damage": a.damage,
                "prevented_criticals": list(a.prevented_criticals),
                "pool_damage": pool_damage(s.game.state, s.ctx, a), "redirects": [list(r) for r in a.redirects],
            }
            json.dumps(got)
        if a is not None:
            seen["no_dice"] += not a.pool
            seen["dice"] += bool(a.pool)
            seen["spent_die"] += bool(a.spent_dice)
            seen["locked_token"] += bool(a.locked_tokens)
            seen["spent_token"] += bool(a.spent_tokens)
            seen["damage"] += a.damage is not None
            seen["obstructed"] += a.obstructed
    assert all(seen[k] for k in seen if k != "obstructed"), seen


def test_pool_damage_is_what_the_engine_totals():
    """``TotalDamage`` writes ``pool_damage``: the hit and critical icons of the dice not spent."""
    from dataclasses import replace

    from armada.rules.attack import ATTACK, set_attack
    from armada.rules.flow.attack import TotalDamage, pool_damage

    checked = spent = 0
    for s, _ in _games():
        a = s.game.state.bindings.get(ATTACK)
        if a is None or not a.pool:
            continue
        icons = s.ctx.ruleset.dice.icons
        want = sum(icons[face]["hit"] + icons[face]["crit"] for i, (_, face) in enumerate(a.pool)
                   if i not in a.spent_dice)
        assert pool_damage(s.game.state, s.ctx, a) == want
        state = s.game.state.clone()
        set_attack(state, replace(a, damage=None))
        TotalDamage().run(state, s.ctx)
        assert state.bindings[ATTACK].damage == want
        checked += 1
        spent += bool(a.spent_dice)
    assert checked and spent


def test_options_carry_the_engines_payload():
    from armada.engine.records import _encode
    from armada.rules.conditions import RANGE_BANDS
    from armada.rules.flow.attack import DEFENDING_ZONE
    from armada.view.options import FIELDS_BY_KIND, OPTIONAL_FIELDS, option_fields

    kinds: dict[str, set[str]] = {}
    for s, p in _games():
        if not isinstance(p, Decision):
            assert table_scene(s.game, 0)["pending"] == {"type": "chance", "kind": p.kind}
            continue
        ctx, state = s.ctx, s.game.state
        uids = {x.uid for x in state.ships}
        for view in (0, 1, ALL):
            shown = table_scene(s.game, view)["pending"]["options"]
            if p.hidden_from_opponent and view not in (ALL, p.player):
                assert shown is None
                continue
            assert [o["index"] for o in shown] == list(range(len(p.options)))
            for o, option in zip(shown, p.options):
                assert o["label"] == option.label and o["payload"] == _encode(option.payload)
                fields = {k: v for k, v in o.items() if k not in ("index", "label", "payload")}
                assert fields == option_fields(ctx, p, option.payload)
                required = {"kind", *FIELDS_BY_KIND[fields["kind"]]}
                assert required <= set(fields) <= required | set(OPTIONAL_FIELDS.get(fields["kind"], ())), option
                # a defending hull zone says its attack range, as the option's label does; no other zone has one
                assert ("range" in fields) == (p.kind == DEFENDING_ZONE), (p.kind, option)
                if p.kind == DEFENDING_ZONE:
                    assert option.label == f"{fields['zone']} ({fields['range']})"
                    assert fields["range"] in RANGE_BANDS
                kinds.setdefault(p.kind, set()).add(fields["kind"])
                if "ship" in fields:
                    assert fields["ship"] in uids
                if "zone" in fields:
                    assert fields["zone"] in ctx.ruleset.rules.hull_zones
                if "command" in fields:
                    assert fields["command"] in ctx.ruleset.rules.commands
                if "color" in fields:
                    assert fields["color"] in ctx.ruleset.dice.dice
            json.dumps(shown)
    # the engine's payloads of these games all have a meaning the page is told: none falls back to a bare value
    assert not [k for k, found in kinds.items() if "value" in found], kinds
    assert kinds["activate_ship"] >= {"ship"} and kinds["attack_target"] == {"ship"}
    assert kinds["attack_zone"] == {"zone", "none"} and kinds["defending_zone"] == {"zone"}
    assert kinds["set_dial"] == {"command"} and kinds["course"] == {"course"}
    assert kinds["spend_defense_token"] == {"token", "done"} and kinds["spend_accuracy"] == {"token", "done"}
    assert kinds["critical_effect"] == {"effect"}


def test_option_fields_of_every_payload_the_engine_offers():
    """One of each payload the engine's steps and blocks build, by the decision that offers it."""
    from armada.rules.blocks import (
        BLOCK_CHOICE, CHANGE_SPEED, LOSE_MOST_SHIELDED_ZONE, REDIRECT_AMOUNT, REMOVE_DIE_TO_ROLL, SPEND_POINTS,
    )
    from armada.rules.flow.activation import DIAL_OR_TOKEN, DISCARD_COMMAND_TOKEN, USE_COMMAND
    from armada.rules.flow.attack import CRITICAL_EFFECT, REMOVE_OBSTRUCTED_DIE
    from armada.rules.flow.maneuver import ADD_YAW, COURSE, OBSTACLE_ORDER
    from armada.rules.windows import USE_EFFECT
    from armada.view.options import option_fields

    ctx = Session.new(RS, SCEN, 1, ("random", "random"), load_display_config()).ctx
    zone, command = ctx.ruleset.rules.hull_zones[0], ctx.ruleset.rules.commands[0]
    color = next(iter(ctx.ruleset.dice.dice))

    def fields(kind, payload, prompt=""):
        return option_fields(ctx, Decision(0, kind, prompt, ()), payload)

    assert fields("activate_ship", ("pass",)) == {"kind": "pass"}
    assert fields(COURSE, ("course", (1, -2), "left")) == {"kind": "course", "clicks": [1, -2], "side": "left"}
    assert fields(COURSE, ("course", (), None)) == {"kind": "course", "clicks": [], "side": None}
    assert fields(ADD_YAW, ("joint", 1)) == {"kind": "joint", "joint": 1}
    assert fields(ADD_YAW, ("none",)) == {"kind": "none"}
    assert fields(OBSTACLE_ORDER, ("obstacle", 2)) == {"kind": "obstacle", "obstacle": 2}
    assert fields(REMOVE_OBSTRUCTED_DIE, ("die", color)) == {"kind": "die", "color": color}
    assert fields(CRITICAL_EFFECT, "standard") == {"kind": "effect", "effect": "standard"}
    assert fields(DIAL_OR_TOKEN, "token") == {"kind": "choice", "choice": "token"}
    assert fields(USE_COMMAND, "not_now") == {"kind": "choice", "choice": "not_now"}
    assert fields(DISCARD_COMMAND_TOKEN, command) == {"kind": "command", "command": command}
    assert fields(CHANGE_SPEED, 2) == {"kind": "speed", "speed": 2}
    assert fields(REDIRECT_AMOUNT, 0) == {"kind": "amount", "amount": 0}
    assert fields(SPEND_POINTS, (1, "recover_shield")) == {"kind": "item", "cost": 1, "item": "recover_shield"}
    assert fields(SPEND_POINTS, ("done",)) == {"kind": "done"}
    assert fields(USE_EFFECT, ("command.navigate", ("navigate", 3))) == {
        "kind": "entry", "entry": "command.navigate", "key": ["navigate", 3]}
    assert fields(BLOCK_CHOICE, 2, "attack_die") == {"kind": "pool_die", "die_index": 2}
    assert fields(BLOCK_CHOICE, color, "color_in_pool") == {"kind": "color", "color": color}
    assert fields(BLOCK_CHOICE, 1, "joint") == {"kind": "joint", "joint": 1}
    assert fields(BLOCK_CHOICE, zone, "adjacent_hull_zone") == {"kind": "zone", "zone": zone}
    assert fields(BLOCK_CHOICE, zone, "move_shield from") == {"kind": "zone", "zone": zone}  # a hull zone by its name
    assert fields(BLOCK_CHOICE, zone, LOSE_MOST_SHIELDED_ZONE) == {"kind": "zone", "zone": zone}
    assert fields(BLOCK_CHOICE, color, REMOVE_DIE_TO_ROLL) == {"kind": "die", "color": color}  # a die still to roll
    assert fields(BLOCK_CHOICE, ("faceup", 0, "structural_damage"), "damage_card") == {
        "kind": "faceup", "card_index": 0, "card": "structural_damage"}
    assert fields(BLOCK_CHOICE, ("facedown", 1), "damage_card") == {"kind": "facedown", "card_index": 1}
    # anything else is told as it is, never guessed at
    assert fields("a kind of the future", ("ship", 1, 2)) == {"kind": "value"}
    assert fields("a kind of the future", 7) == {"kind": "value"}


# ---- squadrons ----

def squadron_game():
    """The learning game with five squadrons: uids 3 to 5 are player 0's, 6 and 7 player 1's."""
    return new_game(load_ruleset(RS), squadron_scenario(), 1, auto_single=False)


def shown_squadrons(game, view=0):
    return {s["uid"]: s for s in table_scene(game, view)["squadrons"]}


def test_squadrons_are_told_from_the_state_their_cards_and_the_measures():
    game = squadron_game()
    game.state.squadrons[4].hull -= 1
    game.state.squadrons[4].tokens[0] = ("brace", "exhausted")
    for view in (0, 1, ALL):
        shown = table_scene(game, view)["squadrons"]
        json.dumps(shown)
        assert [s["uid"] for s in shown] == [s.uid for s in game.state.squadrons]
        for got, s in zip(shown, game.state.squadrons):
            card = game.ctx.squadron_cards[s.card_id]
            assert got == {
                "title": got["title"], "number": [x for x in game.state.squadrons if x.owner == s.owner].index(s) + 1,
                "uid": s.uid, "owner": s.owner, "card_id": s.card_id, "type": card.type, "name": card.name,
                "centre": list(s.centre), "radius": game.ctx.measurements.squadron_base.radius_mm, "hull": s.hull,
                "max_hull": card.hull, "tokens": [list(t) for t in s.tokens], "activated": False, "destroyed": False,
                "engaged": []}
    assert [s["title"] for s in shown] == ["TIE Fighter Squadron 1", "TIE Fighter Squadron 2", "Black Squadron",
                                           "X-wing Squadron", "Corran Horn"]
    assert shown[4]["hull"] == shown[4]["max_hull"] - 1 and shown[4]["tokens"][0] == ["brace", "exhausted"]


def test_a_scene_without_squadrons_has_an_empty_list_and_no_raid_tokens():
    s = Session.new(RS, SCEN, 1, ("random", "random"), load_display_config())
    out = table_scene(s.game, 0)
    assert out["squadrons"] == [] and all(ship["raid_tokens"] == [] for ship in out["ships"])
    assert out["pending"]["open"] is False and out["pending"]["spot"] is None


def test_engaged_squadrons_name_each_other():
    game = squadron_game()
    mine, theirs, other = game.state.squadrons[0], game.state.squadrons[3], game.state.squadrons[4]
    mine.centre, theirs.centre = (250.0, 300.0), (300.0, 300.0)
    shown = shown_squadrons(game)
    assert shown[mine.uid]["engaged"] == [theirs.uid] and shown[theirs.uid]["engaged"] == [mine.uid]
    assert shown[other.uid]["engaged"] == []
    theirs.destroyed = True
    shown = shown_squadrons(game)
    assert shown[mine.uid]["engaged"] == [] and shown[theirs.uid]["destroyed"] is True


def test_a_squadron_that_waits_for_its_answer_has_no_hull_and_is_not_destroyed():
    """The state of a counter being offered or rolled: the scene says both facts as they are."""
    game = squadron_game()
    game.state.squadrons[3].hull = 0
    shown = shown_squadrons(game)[game.state.squadrons[3].uid]
    assert (shown["hull"], shown["destroyed"]) == (0, False)


def test_ships_show_their_raid_tokens():
    game = squadron_game()
    game.state.ships[1].raid_tokens = ["navigate", "repair"]
    for view in (0, 1, ALL):
        assert [ship["raid_tokens"] for ship in table_scene(game, view)["ships"]] == [[], ["navigate", "repair"], []]


def test_an_attack_of_a_squadron_has_no_hull_zones_of_its_own():
    game = squadron_game()
    mine, theirs = game.state.squadrons[0].uid, game.state.squadrons[3].uid
    in_attack(game, mine, theirs, die(game, "blue", hit=1))
    shown = table_scene(game, 1)["attack"]
    assert (shown["attacker"], shown["attacking_zone"], shown["defender"], shown["defending_zone"]) == (
        mine, None, theirs, None)
    assert shown["pool_damage"] == 1 and shown["kind"] == "squadron"


def test_a_move_is_open_and_says_how_far_it_goes():
    game = squadron_game()
    mine = game.state.squadrons[0]
    game.state.stack = [MoveSquadron(mine.uid)]
    speed = game.ctx.squadron_cards[mine.card_id].speed
    for view in (0, 1, ALL):
        pending = table_scene(game, view)["pending"]
        assert pending["open"] is True
        assert pending["spot"] == {"squadron": mine.uid, "ship": None, "reach_mm": squadron_move_reach(
            mine.placed(game.ctx.measurements), speed, game.ctx.measurements)}
        first = pending["options"][0]  # staying is the first suggestion
        assert (first["kind"], first["x"], first["y"]) == ("spot", *mine.centre)
    game.state.stack = [MoveSquadron(mine.uid, 1)]  # Cloak's
    game = Game.from_state(game.state, game.ctx, auto_single=False)
    assert table_scene(game, 0)["pending"]["spot"]["reach_mm"] == squadron_move_reach(
        mine.placed(game.ctx.measurements), 1, game.ctx.measurements)


def test_a_placement_is_open_and_names_the_ship():
    game = flying([(0, "tie-fighter-squadron", (400.0, 420.0)), (1, "x-wing-squadron", (400.0, 380.0)),
                   (1, "x-wing-squadron", (400.0, 480.0))])
    game.apply(STRAIGHT)
    asked = game.current()
    assert asked.kind == "overlapped_squadron"
    out = table_scene(game, 0)
    assert out["pending"]["open"] is False and out["pending"]["spot"] is None and out["pending"]["ship"] == 0
    assert [o["squadron"] for o in out["pending"]["options"]] == [2, 3]
    # both are under the ship, off the table until they are placed: they engage nobody
    assert [s["engaged"] for s in out["squadrons"]] == [[], [], []]
    game.apply(asked.options[0].payload)
    out = table_scene(game, 1)
    assert out["pending"]["kind"] == "place_squadron" and out["pending"]["open"] is True
    assert out["pending"]["spot"] == {"squadron": 2, "reach_mm": None, "ship": 0}
    assert {o["kind"] for o in out["pending"]["options"]} == {"spot"}
