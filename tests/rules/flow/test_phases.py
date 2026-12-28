"""Rounds, Command, Ship and Status phases, and the end of the game (spec 8.1, 8.5), driven through Game."""

import math
from dataclasses import dataclass, replace
from types import SimpleNamespace

import pytest

from armada.data.cards import load_ship_card
from armada.data.config import PlayArea, load_measurements
from armada.engine.game import EngineContext
from armada.engine.setup import new_game
from armada.engine.steps import Decision, Step
from armada.geometry.primitives import Pose
from armada.rules import checks
from armada.rules.compiler import load_ruleset
from armada.rules.flow import enter  # also registers the built-in flow modules before any registry snapshot
from armada.rules.flow.end import OVER, GameResult, result
from armada.rules.flow.ship_phase import may_spend_pass_token
from armada.rules.registry import FlowModule
from armada.rulesets.loader import load_raw_ruleset
from armada.scenarios import Scenario, ShipPlacement

BASE = "amg-1.6.0"
VICTORY, CR90, NEBULON = "victory-ii-class-star-destroyer", "cr90-corvette-a", "nebulon-b-escort-frigate"
PASS = ("pass",)


def _ship(uid):
    return ("ship", uid)


def _find(g, uid):
    return next(s for s in g.ships if s.uid == uid)


@dataclass(frozen=True)
class StubActivation(Step):
    """Stands in for activation.ship: discards the top dial and marks the ship activated."""

    ship: int

    def run(self, g, ctx):
        s = _find(g, self.ship)
        if s.dials:
            s.dials.pop(0)
        s.activated = True


@dataclass(frozen=True)
class DestroyingActivation(StubActivation):
    """An activation that destroys every enemy ship."""

    def run(self, g, ctx):
        super().run(g, ctx)
        owner = _find(g, self.ship).owner
        for s in g.ships:
            if s.owner != owner:
                s.destroyed = True


# The modules this task provides; every other flow module of the base ruleset is replaced by a stub.
UNDER_TEST = frozenset({"round.standard", "command_phase.standard", "ship_phase.standard", "squadron_phase.standard",
                        "status_phase.standard", "end.standard"})


def _register_stubs(registry, activation=StubActivation):
    """Force a stub in place of each base flow module not under test (even one registered for real, such as
    a later task's activation.ship); activation.* begins ``activation``. The scratch registry restores the
    real modules afterwards."""
    for name in load_raw_ruleset(BASE).flow:
        if name in UNDER_TEST:
            assert name in registry.FLOW_MODULES, name
            continue
        registry.FLOW_MODULES.pop(name, None)
        begin = activation if name.startswith("activation.") else None
        registry.flow_module(name)(lambda ctx, name=name, begin=begin: FlowModule(name, begin=begin))


@pytest.fixture
def flow(scratch_registry):
    _register_stubs(scratch_registry)
    return scratch_registry


@pytest.fixture
def destroying_flow(scratch_registry):
    _register_stubs(scratch_registry, DestroyingActivation)
    return scratch_registry


def scenario(fleet0, fleet1, first_player=0):
    def placement(card_id, i, p):
        card = load_ship_card(card_id)
        return ShipPlacement(card_id, Pose(100.0 * (i + 1), 100.0 + 500.0 * p, math.pi / 2 if p == 0 else -math.pi / 2),
                             min(card.speed_chart))
    fleets = tuple(tuple(placement(c, i, p) for i, c in enumerate(f)) for p, f in enumerate((fleet0, fleet1)))
    return Scenario(BASE, PlayArea.from_preset(load_measurements(), "core"), fleets, (), first_player)


def game(fleet0, fleet1, first_player=0, seed=1):
    return new_game(BASE, scenario(fleet0, fleet1, first_player), seed, auto_single=False)


def set_all_dials(g):
    """Answer every pending set_dial decision with its first option; returns the decisions asked."""
    asked = []
    while isinstance(p := g.current(), Decision) and p.kind == "set_dial":
        asked.append(p)
        g.apply(p.options[0].payload)
    return asked


def activate_first(g):
    """Answer one activate_ship decision with its first ship (never a pass)."""
    p = g.current()
    assert p.kind == "activate_ship"
    g.apply(p.options[0].payload)
    return p


def play_ship_phase(g):
    asked = []
    while isinstance(p := g.current(), Decision) and p.kind == "activate_ship":
        asked.append(activate_first(g))
    return asked


def play_to_end(g):
    while g.current() is not None:
        p = g.current()
        g.apply(p.options[0].payload)


# ---- flow slots ----

def test_enter_resolves_by_slot(flow):
    ctx = EngineContext(ruleset=load_ruleset(BASE))
    assert enter(ctx, "activation", ship=4) == StubActivation(ship=4)


@pytest.mark.parametrize("names", [("round.standard",), ("activation.a", "activation.b"), ("activation_x.a",)])
def test_enter_errors_on_missing_or_duplicate_slot(flow, names):
    for name in names:
        if name not in flow.FLOW_MODULES:
            flow.flow_module(name)(lambda ctx, name=name: FlowModule(name, begin=StubActivation))
    ctx = EngineContext(ruleset=SimpleNamespace(flow=names))
    with pytest.raises(ValueError, match="activation"):
        enter(ctx, "activation", ship=0)


def test_enter_errors_when_module_cannot_begin(scratch_registry):
    scratch_registry.flow_module("nobegin.x")(lambda ctx: FlowModule("nobegin.x"))
    ctx = EngineContext(ruleset=SimpleNamespace(flow=("nobegin.x",)))
    with pytest.raises(ValueError, match="nobegin.x"):
        enter(ctx, "nobegin")


def test_commands_are_data(flow):
    raw = load_raw_ruleset(BASE)
    assert tuple(raw.data["game"]["commands"]) == load_ruleset(BASE).rules.commands


# ---- command phase ----

def test_dials_topped_up_to_command_value(flow):
    g = game([VICTORY], [CR90, NEBULON], first_player=1)
    rules = g.ctx.ruleset.rules
    command = {s.uid: checks.stat(g.state, g.ctx, s, "command") for s in g.state.ships}
    asked = set_all_dials(g)
    # One decision per missing dial, first player first, ships in uid order; hidden from the opponent.
    expected = [uid for player in (1, 0) for uid in sorted(command) if _find(g.state, uid).owner == player
                for _ in range(command[uid])]
    assert [dict(d.context)["ship"] for d in asked] == expected
    assert all(d.hidden_from_opponent for d in asked)
    assert all(d.player == _find(g.state, dict(d.context)["ship"]).owner for d in asked)
    assert all(tuple(o.payload for o in d.options) == rules.commands for d in asked)
    assert all(len(s.dials) == command[s.uid] for s in g.state.ships)
    assert command[0] == load_ship_card(VICTORY).command  # the command-3 ship this test is about
    play_ship_phase(g)
    # Round 2: each activation discarded one dial, so each ship gets one new dial.
    asked = set_all_dials(g)
    assert g.state.round == 2
    assert sorted(dict(d.context)["ship"] for d in asked) == sorted(command)


def test_new_dials_go_under(flow):
    g = game([VICTORY], [CR90])
    commands = g.ctx.ruleset.rules.commands
    while isinstance(p := g.current(), Decision) and p.kind == "set_dial":
        # Answer each dial with the next command in order, so the stack order is visible.
        n = len(_find(g.state, dict(p.context)["ship"]).dials)
        g.apply(commands[n % len(commands)])
    victory = _find(g.state, 0)
    assert victory.dials == [commands[i % len(commands)] for i in range(len(victory.dials))]
    play_ship_phase(g)
    remaining = list(victory.dials)  # the stub discarded the top dial
    p = g.current()
    assert p.kind == "set_dial" and dict(p.context)["ship"] == 0
    g.apply(commands[-1])
    assert victory.dials == remaining + [commands[-1]]


def test_phase_moments_open_in_order(flow):
    g = game([CR90], [CR90])
    opened = []

    def record(state, ctx, moment, bindings):
        if not opened or opened[-1] != (moment, bindings):
            opened.append((moment, bindings))
        return ()

    g.ctx = replace(g.ctx, entries_for=record)
    set_all_dials(g)
    play_ship_phase(g)
    set_all_dials(g)  # runs on to round 2's first activate_ship decision
    r1, r2 = (("round", 1),), (("round", 2),)
    assert opened == [("command_phase.start", r1), ("ship_phase.start", r1), ("squadron_phase.end", ()),
                      ("status_phase.start", r1), ("round.end", r1), ("command_phase.start", r2),
                      ("ship_phase.start", r2)]


# ---- ship phase ----

def test_pass_example_anna_max(flow):
    """RRG Pass Tokens example: Anna (first player) has three ships, Max two."""
    g = game([CR90, CR90, CR90], [CR90, CR90], first_player=0)
    anna, max_ = g.state.players
    max_.pass_tokens = 2  # more than enough: tokens are never the reason a pass is refused below
    set_all_dials(g)

    p = g.current()  # Anna has activated no ship yet: she may not pass
    assert (p.player, [o.payload for o in p.options]) == (0, [_ship(0), _ship(1), _ship(2)])
    g.apply(_ship(0))

    p = g.current()  # Max does not have more unactivated ships (2) than Anna (2): he may pass
    assert (p.player, [o.payload for o in p.options]) == (1, [_ship(3), _ship(4), PASS])
    g.apply(PASS)
    assert (max_.pass_tokens, max_.passed_with_token_last_turn) == (1, True)

    p = g.current()  # Anna has 2 unactivated ships, not fewer than Max's 2: no pass
    assert (p.player, [o.payload for o in p.options]) == (0, [_ship(1), _ship(2)])
    g.apply(_ship(1))

    p = g.current()  # Max may not pass on two turns in a row
    assert (p.player, [o.payload for o in p.options]) == (1, [_ship(3), _ship(4)])
    s = g.state.clone()
    _find(s, 3).activated = True  # even with equal counts (1 and 1) ...
    assert not may_spend_pass_token(s, 1)
    s.players[1].passed_with_token_last_turn = False  # ... only the consecutive-turn rule stops him
    assert may_spend_pass_token(s, 1)
    g.apply(_ship(3))
    assert not max_.passed_with_token_last_turn

    assert [o.payload for o in g.current().options] == [_ship(2)]  # 1 vs 1: Anna's count is not fewer
    g.apply(_ship(2))
    assert [o.payload for o in g.current().options] == [_ship(4)]  # 1 vs 0: Max has more
    g.apply(_ship(4))
    assert g.current().kind == "set_dial" and g.state.round == 2
    assert anna.pass_tokens == 0


def test_first_player_may_pass_with_fewer_unactivated(flow):
    g = game([CR90, CR90], [CR90, CR90, CR90], first_player=0)
    g.state.players[0].pass_tokens = 1
    set_all_dials(g)
    g.apply(_ship(0))
    g.apply(_ship(2))
    p = g.current()  # the first player has activated a ship and has fewer unactivated ships (1) than the second (2)
    assert (p.player, [o.payload for o in p.options]) == (0, [_ship(1), PASS])
    g.apply(PASS)
    assert (g.state.players[0].pass_tokens, g.state.players[0].passed_with_token_last_turn) == (0, True)
    assert g.current().player == 1


def test_forced_pass_no_token(flow):
    g = game([CR90], [CR90, CR90], first_player=0)
    g.state.players[0].pass_tokens = 1
    set_all_dials(g)
    asked = play_ship_phase(g)
    # Anna's second turn has no unactivated ship: she passes without a decision and keeps her token.
    assert [(d.player, [o.payload for o in d.options]) for d in asked] == [
        (0, [_ship(0)]), (1, [_ship(1), _ship(2)]), (1, [_ship(2)])]
    assert g.state.players[0].pass_tokens == 1
    assert not g.state.players[0].passed_with_token_last_turn


def test_passed_flag_reset_each_ship_phase(flow):
    g = game([CR90, CR90, CR90], [CR90, CR90], first_player=0)
    g.state.players[1].pass_tokens = 2
    for p in g.state.players:
        p.passed_with_token_last_turn = True
    set_all_dials(g)
    g.apply(_ship(0))
    assert not g.state.players[0].passed_with_token_last_turn
    p = g.current()  # Max's flag was reset when the Ship Phase began, so he may pass
    assert PASS in [o.payload for o in p.options]


# ---- status phase ----

def test_status_readies_exhausted_tokens_not_discarded(flow):
    g = game([CR90], [VICTORY])
    cr90 = _find(g.state, 0)
    tokens = load_ship_card(CR90).defense_tokens
    assert len(tokens) >= 3  # this test exhausts one and discards one
    cr90.tokens = [(tokens[0], "exhausted"), (tokens[1], "discarded")] + [(t, "ready") for t in tokens[2:]]
    set_all_dials(g)
    play_ship_phase(g)
    assert g.current().kind == "set_dial" and g.state.round == 2
    assert cr90.tokens == [(tokens[0], "ready"), (tokens[1], "discarded")] + [(t, "ready") for t in tokens[2:]]
    assert not any(s.activated for s in g.state.ships)


# ---- end of game ----

def test_game_ends_after_last_round(flow):
    g = game([CR90], [NEBULON])
    rounds = g.ctx.ruleset.rules.rounds
    play_to_end(g)
    assert g.current() is None and g.is_over()
    assert (g.state.round, g.state.phase) == (rounds, OVER)
    assert sum(1 for h in g.state.history if isinstance(h, tuple) and h[0] == "ship") == rounds * 2


def test_game_ends_when_fleet_destroyed(destroying_flow):
    g = game([CR90], [NEBULON, CR90], first_player=1)
    set_all_dials(g)
    g.apply(_ship(1))  # the first player's first activation destroys the other fleet
    assert g.current() is None
    assert (g.state.round, g.state.phase, g.state.stack) == (1, OVER, [])
    points = load_ship_card(CR90).points
    assert result(g.state, g.ctx) == GameResult(scores=(0, points), winner=1, margin=points)


@pytest.mark.parametrize("first_player", [0, 1])
def test_tie_goes_to_second_player(flow, first_player):
    g = game([CR90], [CR90], first_player=first_player)
    assert g.ctx.ruleset.scoring.tie_winner == "second_player"
    play_to_end(g)
    assert result(g.state, g.ctx) == GameResult(scores=(0, 0), winner=1 - first_player, margin=0)


def test_result_higher_score_wins(flow):
    g = game([VICTORY, CR90], [NEBULON, CR90], first_player=1)
    _find(g.state, 1).destroyed = True  # player 0 lost a CR90
    _find(g.state, 2).destroyed = True  # player 1 lost a Nebulon-B
    cr90, nebulon = load_ship_card(CR90).points, load_ship_card(NEBULON).points
    assert cr90 != nebulon
    scores = (nebulon, cr90)
    winner = 0 if nebulon > cr90 else 1
    assert result(g.state, g.ctx) == GameResult(scores, winner, abs(nebulon - cr90))
