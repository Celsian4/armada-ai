"""The Squadron command (squadrons design 7.3): a ship activates squadrons near it, one for each point its dial and
token give, driven through Game. Places come from the measurements, expected numbers from the cards."""

from __future__ import annotations

import math
from dataclasses import replace

import pytest

from armada.data.cards import load_ship_card
from armada.engine.game import Game
from armada.engine.steps import Chance, Decision
from armada.geometry.primitives import Pose
from armada.rules.compiler import load_ruleset
from armada.rules.flow import enter
from armada.rules.flow.activation import ActivateShip
from armada.rules.flow.attack import NO_MORE
from armada.rules.flow.end import OVER
from armada.rules.flow.squadron_command import in_command_range
from armada.rules.windows import DONE
from tests.rules.flow.test_attack import face, roll
from tests.rules.test_spots import BANDS, EPS, M, R, SMALL
from tests.squadrons import table_game

TIE, XWING = "tie-fighter-squadron", "x-wing-squadron"
CARRIER = "quasar-fire-i-class-cruiser-carrier"  # the highest squadron value of a ship that is not large
VALUE = load_ship_card(CARRIER).squadron
MEDIUM = M.ruler.medium_mm
HERE = Pose(450.0, 300.0, 0.0)  # the commanding ship, uid 0: along x, its left side towards larger y
THERE = (1, SMALL, Pose(820.0, 850.0, 0.0))  # player 1's ship, uid 1, out of the way
MOVE, ATTACK = ("move",), ("attack",)


def ship_side() -> float:
    """The y of the commanding ship's side, towards larger y."""
    game = table_game([(0, CARRIER, HERE), THERE], ())
    return max(y for _, y in game.state.ships[0].placed(game.ctx.shapes).base)


SIDE = ship_side()


def near(i: int = 0, gap: float = 40.0) -> tuple[float, float]:
    """The ``i``-th of a row of places ``gap`` mm off the commanding ship's side."""
    return HERE.x - 80.0 + 40.0 * i, SIDE + R + gap


def command(squadrons, *, dial=True, token=False, ships=((0, CARRIER, HERE), THERE), steps=None, **options) -> Game:
    """The activation of player 0's ship, uid 0, with a Squadron dial and/or token; squadrons from uid ``len(ships)``.
    """
    return table_game(ships, squadrons, *(steps or [ActivateShip(0)]), dials={0: ["squadron" if dial else "repair"]},
                      tokens={0: ["squadron"]} if token else {}, **options)


def row(mine: int = 1, *more):
    """``mine`` X-wings of player 0 in range of the commanding ship."""
    return [(0, XWING, near(i)) for i in range(mine)] + list(more)


def payloads(asked):
    return [o.payload for o in asked.options]


def squadron(uid):
    return ("squadron", uid)


def use(game: Game, half: str = "dial") -> Decision:
    """Answer up to the use of the command, spending ``half``; what is asked next."""
    while (asked := game.current()).kind == "dial_or_token":
        game.apply("dial")
    assert (asked.kind, asked.prompt) == ("use_command", "squadron")
    game.apply(half)
    return game.current()


def activate(game: Game, uid: int, *actions) -> None:
    """Choose squadron ``uid`` for the command and have it do ``actions``: moves that stay where it is."""
    asked = game.current()
    assert asked.kind == "command_squadron"
    game.apply(squadron(uid))
    for action in actions:
        assert game.current().kind == "squadron_action"
        game.apply(action)
        if action == MOVE:
            game.apply(game.current().options[0].payload)
    if (asked := game.current()) is not None and asked.kind == "squadron_action":
        game.apply(DONE)


def finish(game: Game) -> list[str]:
    """Answer the rest by the first option (dice: what the table shows first); the kinds asked."""
    kinds = []
    while (asked := game.current()) is not None:
        if isinstance(asked, Chance):
            game.resolve_chance()
        else:
            kinds.append(asked.kind)
            game.apply(asked.options[0].payload)
    return kinds


def events(game, kind):
    return [e.data for e in game.state.events if e.kind == kind]


# ---- what each half gives ----

@pytest.mark.parametrize("dial, token, half, points", [
    (True, False, "dial", VALUE), (False, True, "token", 1), (True, True, "both", VALUE + 1),
    (True, True, "dial", VALUE), (True, True, "token", 1),
])
def test_the_dial_gives_the_ships_value_the_token_one_and_both_their_sum(dial, token, half, points):
    game = command(row(VALUE + 2), dial=dial, token=token)
    asked = use(game, half)
    assert (asked.kind, asked.player) == ("command_squadron", 0)
    for left in range(points, 0, -1):
        asked = game.current()
        assert asked.context == (("ship", 0), ("left", left))
        activate(game, asked.options[0].payload[1])
    assert game.current().kind != "command_squadron"
    assert len(events(game, "squadron_activated")) == points
    assert ("points", "squadron") not in game.state.bindings


def test_the_options_are_those_that_can_be_activated_and_no_more():
    far = (0, XWING, (near()[0], SIDE + R + MEDIUM + 1.0))
    game = command(row(3, far, (1, TIE, near(5))))
    game.state.squadrons[1].activated = True  # uid 3
    asked = use(game)
    assert payloads(asked) == [squadron(2), squadron(4), NO_MORE]  # not the far one (5), nor the enemy (6)


def test_no_more_ends_the_command_with_points_left():
    game = command(row(2))
    use(game)
    game.apply(NO_MORE)
    assert "command_squadron" not in finish(game)
    assert events(game, "squadron_activated") == []
    assert game.state.ships[0].resolved_commands == ["squadron"]


def test_with_no_squadron_to_choose_nothing_is_asked():
    game = command([(1, TIE, near())])
    asked = use(game)
    assert asked is None or asked.kind != "command_squadron"
    assert ("points", "squadron") not in game.state.bindings


def test_not_now_activates_nothing():
    game = command(row())
    while (asked := game.current()).kind == "dial_or_token":
        game.apply("dial")
    game.apply("not_now")
    assert "command_squadron" not in finish(game)


def test_without_squadrons_in_the_ruleset_the_command_has_no_blocks():
    entry = load_ruleset("amg-1.6.0", features={"squadrons": False}).entries["command.squadron"]
    assert not (entry.dial or entry.token or entry.then)


# ---- range ----

def corner(game):
    """The commanding ship's base corner with the largest x and y."""
    return max(game.state.ships[0].placed(game.ctx.shapes).base, key=lambda p: p[0] + p[1])


@pytest.mark.parametrize("beyond, inside", [(0.0, True), (0.5 * EPS, True), (0.01, False)])
def test_command_range_reaches_medium_between_the_closest_points_of_the_two_bases(beyond, inside):
    off = R + MEDIUM + beyond
    game = command([(0, XWING, (HERE.x, SIDE + off))])
    x, y = corner(game)
    for centre in ((HERE.x, SIDE + off), (x + off * math.cos(0.7), y + off * math.sin(0.7))):
        game.state.squadrons[0].centre = centre
        assert in_command_range(game.state, game.ctx, 0, 2) is inside


def test_range_is_judged_each_time_a_squadron_is_asked_for():
    far = (near(1)[0], SIDE + R + MEDIUM + 30.0)
    game = command([(0, XWING, near(0)), (0, XWING, near(1)), (0, XWING, far)])
    assert payloads(use(game)) == [squadron(2), squadron(3), NO_MORE]
    game.apply(squadron(2))
    assert game.current().kind == "squadron_action"
    game.state.squadrons[1].centre, game.state.squadrons[2].centre = far, near(1)  # they change places
    game.apply(DONE)
    assert payloads(game.current()) == [squadron(4), NO_MORE]


# ---- one activation by a command ----

@pytest.mark.parametrize("actions", [(MOVE, ATTACK), (ATTACK, MOVE), (MOVE,), (ATTACK,), ()],
                         ids=["move_attack", "attack_move", "move", "attack", "neither"])
def test_a_commanded_squadron_moves_and_attacks_in_either_order(actions):
    """The TIE is just beyond distance 1, so the X-wing is not held, and the enemy ship below it is its target."""
    game = command([(0, XWING, near(0)), (1, TIE, (near(0)[0], near(0)[1] + 2 * R + BANDS[0] + 1.0))])
    game.state.ships[1].pose = Pose(near(0)[0], near(0)[1] + R + 60.0, 0.0)
    use(game)
    game.apply(squadron(2))
    for action in actions:
        asked = game.current()
        assert asked.kind == "squadron_action" and action in payloads(asked)
        game.apply(action)
        if action == MOVE:
            game.apply(game.current().options[0].payload)
        else:
            game.apply(game.current().options[0].payload)  # the target
            while (after := game.current()) is not None and after.kind not in ("squadron_action", "command_squadron"):
                game.resolve_chance() if isinstance(after, Chance) else game.apply(after.options[-1].payload)
    if (asked := game.current()) is not None and asked.kind == "squadron_action":
        assert not set(actions) & set(payloads(asked))
        game.apply(DONE)
    game.current()  # runs on to the next question
    assert events(game, "squadron_activated") == [(2, True)]
    assert game.state.squadrons[0].activated


def test_an_activated_squadron_is_not_offered_in_the_squadron_phase():
    steps = [ActivateShip(0), enter(command(row()).ctx, "squadron_phase")]
    game = command(row(2), steps=steps)
    use(game)
    activate(game, 2, MOVE)
    game.apply(NO_MORE)
    while (asked := game.current()).kind != "activate_squadron":
        game.apply(asked.options[-1].payload)
    assert payloads(asked) == [squadron(3)]


# ---- the end of the game ----

def test_destroying_the_last_enemy_ship_by_command_ends_the_game_at_once():
    """Review Focus 2: points are left, and nothing more is asked."""
    target = (1, SMALL, Pose(HERE.x, SIDE + 150.0, 0.0))
    game = command([(0, XWING, near(0, 40.0)), (0, XWING, near(3, 40.0))], ships=((0, CARRIER, HERE), target))
    left = min(y for _, y in game.state.ships[1].placed(game.ctx.shapes).base)
    game.state.squadrons[0].centre = (HERE.x, left - R - 20.0)
    ship = game.state.ships[1]
    ship.shields = dict.fromkeys(ship.shields, 0)
    ship.facedown = ["damage"] * (load_ship_card(SMALL).hull - 1)
    use(game)
    game.apply(squadron(2))
    game.apply(ATTACK)
    game.apply(("ship", 1))
    game.apply(game.current().options[0].payload)  # the defending zone
    roll(game, lambda color: face(game, color, hit=1))
    while (asked := game.current()) is not None:
        assert asked.kind == "spend_defense_token"
        game.apply(DONE)
    assert ship.destroyed and game.state.phase == OVER and game.state.stack == []
    assert [p.score for p in game.state.players] == [load_ship_card(SMALL).points, 0]
    assert game.result().winner == 0


# ---- the squadron value ----

def test_a_damage_card_that_changes_the_squadron_value_counts(tmp_path):
    folder = tmp_path / "short-handed"
    folder.mkdir()
    (folder / "ruleset.toml").write_text('id = "short-handed"\nextends = "amg-1.6.0"\nrules = ["more.toml"]\n')
    (folder / "more.toml").write_text(
        '[damage_card.power_failure]\nstanding = { modify = { stat = "squadron", half = "down" } }\n')
    game = command(row(VALUE))
    game.ctx = replace(game.ctx, ruleset=load_ruleset(folder))
    game.state.ships[0].faceup = ["power_failure"]
    assert dict(use(game).context)["left"] == VALUE // 2
