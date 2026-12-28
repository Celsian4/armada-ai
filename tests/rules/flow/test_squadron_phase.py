"""The Squadron phase: whose turn it is, what a squadron may do in it, and its move. One activation outside the phase,
as a command will cause it, is tested here too."""

from __future__ import annotations

import math
from dataclasses import dataclass, replace

import pytest

from armada.data.config import load_measurements
from armada.engine.game import Game
from armada.engine.steps import Decision, Step
from armada.geometry.primitives import Pose
from armada.rules.flow import enter
from armada.rules.flow.end import OVER, end_game
from armada.rules.flow.squadron_activation import ACTIVE_SQUADRON, ActivateSquadron, MoveSquadron
from armada.rules.spots import NOT_A_SPOT, OFF_TABLE, OVERLAPS_SHIP, OVERLAPS_SQUADRON, TOO_FAR, spot_payload
from armada.rules.windows import DONE
from tests.rules.test_spots import SMALL, table

M = load_measurements()
R = M.squadron_base.radius_mm
BANDS = M.distance.band_end_mm
CORNERS = ((0, SMALL, Pose(60.0, 850.0, 0.0)), (1, SMALL, Pose(850.0, 850.0, 0.0)))  # uids 0 and 1
MOVE, ATTACK = ("move",), ("attack",)
MOVED, ACTIVATED = "squadron_moved", "squadron_activated"


def rows(mine, theirs):
    """Squadrons in two rows, far from each other: ``mine`` of player 0, then ``theirs`` of player 1. Uids from 2."""
    return ([(0, (60.0 + 80 * i, 100.0)) for i in range(mine)] + [(1, (60.0 + 80 * i, 600.0)) for i in range(theirs)])


def play_of(squadrons, *steps, first_player=0, ships=CORNERS):
    """A game with these ``steps`` to run, first one first; by default the Squadron phase and nothing after it."""
    g, ctx = table(ships, squadrons)
    g.first_player = g.turn_player = first_player
    g.stack = list(reversed(steps or [enter(ctx, "squadron_phase")]))
    return Game.from_state(g, ctx, auto_single=False)


def answer_all(game, answer=lambda asked: asked.options[0].payload):
    """Every decision until nothing is asked, answered by its first option (a move: staying) or by ``answer``."""
    asked = []
    while isinstance(pending := game.current(), Decision):
        asked.append(pending)
        game.apply(answer(pending))
    return asked


def turns_of(asked):
    return [(d.player, *dict(d.context).values()) for d in asked if d.kind == "activate_squadron"]


def events(game, kind):
    return [e.data for e in game.state.events if e.kind == kind]


# ---- turns ----

@pytest.mark.parametrize("first", [0, 1])
def test_three_against_five_activate_two_by_two(first):
    game = play_of(rows(*((3, 5) if first == 0 else (5, 3))), first_player=first)
    a, b = first, 1 - first
    # (player, activation, of): A2 B2 A1 B2 B1
    assert turns_of(answer_all(game)) == [(a, 1, 2), (a, 2, 2), (b, 1, 2), (b, 2, 2), (a, 1, 1), (b, 1, 2), (b, 2, 2),
                                          (b, 1, 1)]
    assert all(s.activated for s in game.state.squadrons)
    assert sorted(uid for uid, _ in events(game, ACTIVATED)) == [s.uid for s in game.state.squadrons]


def test_the_choice_is_among_the_players_own_that_have_not_activated():
    game = play_of(rows(3, 1))
    asked = game.current()
    assert (asked.kind, [o.payload for o in asked.options]) == (
        "activate_squadron", [("squadron", 2), ("squadron", 3), ("squadron", 4)])
    assert asked.context == (("activation", 1), ("of", 2)) and game.state.turn_player == 0
    game.apply(("squadron", 3))
    while (asked := game.current()).kind != "activate_squadron":
        game.apply(asked.options[0].payload)
    assert [o.payload for o in asked.options] == [("squadron", 2), ("squadron", 4)]  # after the first is done


@pytest.mark.parametrize("first", [0, 1])
@pytest.mark.parametrize("fleets, asked_player", [((0, 3), 1), ((3, 0), 0)])
def test_a_side_with_none_is_never_asked_nor_waited_for(first, fleets, asked_player):
    game = play_of(rows(*fleets), first_player=first)
    p = asked_player
    assert turns_of(answer_all(game)) == [(p, 1, 2), (p, 2, 2), (p, 1, 1)]


@pytest.mark.parametrize("lost", [False, True], ids=["none", "all_destroyed"])
def test_with_none_on_either_side_nothing_happens(lost):
    game = play_of(rows(1, 1) if lost else ())
    for squadron in game.state.squadrons:
        squadron.destroyed = True
    game.state.turn_player = 1
    rng = game.state.rng.getstate()
    assert game.current() is None
    g = game.state
    assert (g.phase, g.turn_player, g.events, g.history, g.bindings) == ("squadron", 1, [], [], {})
    assert g.rng.getstate() == rng


def test_the_end_of_the_phase_opens_once_after_the_last_turn():
    game, opened = play_of(rows(1, 2)), []

    def record(g, ctx, moment, bindings):
        opened.append((moment, bindings, [s.activated for s in g.squadrons]))
        return ()

    game.ctx = replace(game.ctx, entries_for=record)
    answer_all(game)
    assert opened == [("squadron_phase.end", (), [True] * 3)]


# ---- one activation ----

def test_in_the_phase_a_squadron_moves_or_attacks_and_by_a_command_it_does_both():
    asked = answer_all(play_of(rows(1, 0)))
    assert [d.kind for d in asked] == ["activate_squadron", "squadron_action", "squadron_move"]
    assert [o.payload for o in asked[1].options] == [MOVE, DONE]
    after_an_attack = {by_command: answer_all(play_of(rows(1, 0), ActivateSquadron(2, by_command, done=("attack",))))
                       for by_command in (False, True)}
    assert after_an_attack[False] == []
    assert [d.kind for d in after_an_attack[True]] == ["squadron_action", "squadron_move"]


def test_doing_nothing_is_allowed_and_ends_the_activation():
    game = play_of(rows(1, 0))
    asked = answer_all(game, lambda d: d.options[-1].payload)
    assert [d.kind for d in asked] == ["activate_squadron", "squadron_action"]
    assert game.state.squadrons[0].activated and events(game, MOVED) == []


@pytest.mark.parametrize("by_command", [False, True])
def test_a_held_squadron_is_not_offered_a_move(by_command):
    game = play_of([(0, (300.0, 300.0)), (1, (300.0, 300.0 + 2 * R + BANDS[0]))], ActivateSquadron(2, by_command))
    assert [o.payload for o in game.current().options] == [ATTACK, DONE]
    game.apply(DONE)
    assert game.current() is None
    assert game.state.squadrons[0].activated and events(game, ACTIVATED) == [(2, by_command)]


def test_an_activation_with_nothing_to_do_ends_without_a_question():
    game = play_of([(0, (300.0, 300.0)), (1, (300.0, 300.0 + 2 * R + BANDS[0]))], ActivateSquadron(2, False))
    unarmed = {uid: replace(card, anti_squadron=(0, 0, 0)) for uid, card in game.ctx.squadron_cards.items()}
    game.ctx = replace(game.ctx, squadron_cards=unarmed)
    assert answer_all(game) == []
    assert game.state.squadrons[0].activated and events(game, ACTIVATED) == [(2, False)]


@pytest.mark.parametrize("by_command", [False, True])
def test_while_it_activates_the_game_knows_which_and_why(by_command):
    game = play_of(rows(1, 0), ActivateSquadron(2, by_command))
    for kind in ("squadron_action", "squadron_move"):
        asked = game.current()
        assert asked.kind == kind and asked.player == 0 and dict(asked.context)["squadron"] == 2
        assert game.state.bindings[ACTIVE_SQUADRON] == (2, by_command)
        assert not game.state.squadrons[0].activated
        game.apply(asked.options[0].payload)
    assert game.current() is None
    assert ACTIVE_SQUADRON not in game.state.bindings and game.state.squadrons[0].activated
    assert events(game, ACTIVATED) == [(2, by_command)]


@dataclass(frozen=True)
class Shot(Step):
    """Destroys squadrons in the middle of something, or ends the game there."""

    squadrons: tuple[int, ...] = ()
    over: bool = False

    def run(self, g, ctx):
        for squadron in g.squadrons:
            squadron.destroyed |= squadron.uid in self.squadrons
        if self.over:
            end_game(g)


def test_a_squadron_destroyed_in_its_own_activation_is_asked_nothing_more_and_the_turn_goes_on():
    game = play_of(rows(3, 1))
    game.apply(("squadron", 2))
    game.current()
    game.state.stack.append(Shot((2,)))  # before its move
    game._pending = None
    assert turns_of([game.current()]) == [(0, 2, 2)]
    assert ACTIVE_SQUADRON not in game.state.bindings
    assert turns_of(answer_all(game)) == [(0, 2, 2), (1, 1, 1), (0, 1, 1)]


def test_a_player_who_loses_the_last_one_in_its_activation_is_not_asked_again():
    game = play_of(rows(1, 3))
    game.apply(("squadron", 2))
    game.apply(MOVE)
    game.current()
    game.state.stack.append(Shot((2,)))
    game._pending = None
    assert turns_of(answer_all(game)) == [(1, 1, 2), (1, 2, 2), (1, 1, 1)]
    assert 2 not in [uid for uid, *_ in events(game, MOVED)]


def test_a_game_that_ends_in_an_activation_asks_nothing_more():
    game = play_of(rows(1, 1))
    game.apply(("squadron", 2))
    game.current()
    game.state.stack.append(Shot(over=True))
    game._pending = None
    assert game.current() is None
    game.state.stack.append(ActivateSquadron(3, True))
    assert Game.from_state(game.state, game.ctx).current() is None and game.state.phase == OVER


# ---- the move ----

def moving(*squadrons, distance=None, ships=CORNERS):
    return play_of(squadrons, MoveSquadron(2, distance), ships=ships)


def test_a_squadron_may_go_to_any_legal_spot_within_its_speed():
    game = moving((0, (400.0, 400.0)))
    asked = game.current()
    assert asked.kind == "squadron_move" and asked.open and asked.player == 0
    assert asked.options[0].payload == ("spot", 400.0, 400.0)
    speed = game.ctx.squadron_cards[game.state.squadrons[0].card_id].speed
    spot = 400.0 + (BANDS[speed - 1] - 0.1) * math.cos(1.0), 400.0 + (BANDS[speed - 1] - 0.1) * math.sin(1.0)
    assert spot_payload(spot) not in [o.payload for o in asked.options]
    game.apply(spot_payload(spot))
    assert game.current() is None
    assert game.state.squadrons[0].centre == spot and game.state.history == [spot_payload(spot)]
    assert events(game, MOVED) == [(2, (400.0, 400.0), spot)]


def test_every_listed_spot_can_be_flown_to():
    game = moving((0, (400.0, 400.0)), (1, (500.0, 500.0)), (0, (300.0, 420.0)))
    for option in game.current().options:
        copy = game.clone()
        copy.apply(option.payload)
        assert spot_payload(copy.state.squadrons[0].centre) == option.payload


def test_one_that_stays_has_moved():
    game = play_of(rows(1, 0))
    answer_all(game)
    here = game.state.squadrons[0].centre
    assert events(game, MOVED) == [(2, here, here)]
    assert game.state.squadrons[0].activated


@pytest.mark.parametrize("payload, reason", [
    (("spot", 400.0, 2.0), OFF_TABLE), (("spot", 400.0, 700.0), TOO_FAR), (("spot", 500.0, 400.0), OVERLAPS_SHIP),
    (("spot", 300.0, 401.0), OVERLAPS_SQUADRON), (("spot", 400, 401), NOT_A_SPOT), (DONE, NOT_A_SPOT),
])
def test_an_illegal_spot_is_refused_with_its_reason_and_changes_nothing(payload, reason):
    ship = (0, SMALL, Pose(500.0, 400.0, 0.0))
    game = play_of([(0, (400.0, 400.0)), (0, (300.0, 400.0))], MoveSquadron(1), ships=(ship,))
    pending = game.current()
    with pytest.raises(ValueError, match=f"^{reason}$"):
        game.apply(payload)
    assert game.current() is pending and game.state.squadrons[0].centre == (400.0, 400.0)
    assert (game.state.history, game.state.events) == ([], [])


def test_a_given_distance_takes_the_place_of_the_speed():
    game = moving((0, (400.0, 400.0)), distance=1)
    assert all(math.dist((400.0, 400.0), o.payload[1:]) <= BANDS[0] for o in game.current().options)
    with pytest.raises(ValueError, match=TOO_FAR):
        game.apply(("spot", 400.0 + BANDS[0] + 0.01, 400.0))
    game.apply(("spot", 400.0 + BANDS[0], 400.0))


def test_a_destroyed_squadron_does_not_move():
    game = play_of(rows(1, 0), Shot((2,)), MoveSquadron(2))
    assert game.current() is None and events(game, MOVED) == []


# ---- the status phase ----

def test_the_status_phase_readies_squadrons():
    g, ctx = table(CORNERS, rows(1, 1))
    mine, theirs = g.squadrons
    mine.tokens = [("brace", "exhausted"), ("scatter", "discarded"), ("evade", "ready")]
    g.round = 1
    g.stack = [enter(ctx, "status_phase"), enter(ctx, "squadron_phase")]
    game = Game.from_state(g, ctx, auto_single=False)
    while game.current().kind != "set_dial":
        assert g.round == 1
        game.apply(game.current().options[0].payload)
    assert g.round == 2 and not mine.activated and not theirs.activated
    assert mine.tokens == [("brace", "ready"), ("scatter", "discarded"), ("evade", "ready")]
