"""Whole-game invariants: random scenarios, random seats, every invariant checked after every answer."""

import dataclasses
import random

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from armada.data.config import PlayArea, load_measurements
from armada.engine.setup import new_game
from armada.engine.steps import Chance
from armada.rules.compiler import load_ruleset
from armada.scenarios.random_scenario import random_scenario
from armada.scenarios.scenario import load_scenario
from armada.seats.random_seat import RandomSeat

RS = "amg-1.6.0"
RULESET = load_ruleset(RS)
BASE = load_scenario("core_learn")
FLEETS = tuple(tuple(p.card_id for p in f) for f in BASE.fleets)
KINDS = tuple(o[0] for o in BASE.obstacles)
PA = PlayArea.from_preset(load_measurements(), "core")
TOKEN_STATES = ("ready", "exhausted", "discarded")
FAST = settings(max_examples=20, deadline=None, derandomize=True)
SLOW = settings(max_examples=200, deadline=None, derandomize=True)


def snapshot(g):
    """Everything in the state that can differ, with the rng reduced to its state."""
    s = g.state
    fields = {f.name: getattr(s, f.name) for f in dataclasses.fields(s) if f.name != "rng"}
    fields["rng"] = s.rng.getstate()
    return fields


def check_state(g, ctx, activations, seen_round):
    s = g.state
    assert s.round <= ctx.ruleset.rules.rounds
    commands = set(ctx.ruleset.rules.commands)
    for ship in s.ships:
        card = ctx.cards[ship.card_id]
        assert set(ship.shields) == set(card.shields)
        for zone, value in ship.shields.items():
            assert 0 <= value <= card.shields[zone], (ship.uid, zone, value)
        # A destroyed ship's tokens are removed (see damage.py); a live ship keeps its card's tokens.
        assert [t for t, _ in ship.tokens] == ([] if ship.destroyed else list(card.defense_tokens))
        assert all(state in TOKEN_STATES for _, state in ship.tokens)
        assert len(ship.dials) <= card.command
        assert set(ship.dials) <= commands
    # No ship activates twice in a round: count False -> True transitions of ``activated``.
    if s.round != seen_round[0]:
        seen_round[0] = s.round
        activations.clear()
    for ship in s.ships:
        was = activations.get(ship.uid, False)
        if ship.activated and not was:
            activations[ship.uid] = True
        elif was:
            assert ship.activated, f"ship {ship.uid} activated again in round {s.round}"
    # clone equals original, and its pending question matches
    c = g.clone()
    assert snapshot(c) == snapshot(g)
    assert c.current() == g.current()
    for player in (0, 1):
        g.observe(player)


def play_checked(seed):
    s = random_scenario(RS, FLEETS, PA, random.Random(seed), KINDS)
    g = new_game(RULESET, s, seed)
    seats = (RandomSeat(seed), RandomSeat(seed + 1))
    activations, seen_round = {}, [0]
    while (pending := g.current()) is not None:
        if isinstance(pending, Chance):
            g.resolve_chance()
        else:
            g.apply(seats[pending.player].choose(g.observe(pending.player), pending))
        check_state(g, g.ctx, activations, seen_round)
    ctx = g.ctx
    score = [sum(ctx.cards[x.card_id].points for x in g.state.ships if x.destroyed and x.owner != p) for p in (0, 1)]
    r = g.result()
    floor = ctx.ruleset.scoring.fleet_wipe_floor
    if floor is None:
        assert list(r.scores) == score
    else:
        assert all(rs >= sc for rs, sc in zip(r.scores, score))
        assert all(rs == sc or rs == floor for rs, sc in zip(r.scores, score))
    assert r.winner in (0, 1)
    assert g.state.round <= ctx.ruleset.rules.rounds
    return g


@given(st.integers(0, 2**32))
@FAST
def test_game_invariants(seed):
    play_checked(seed)


@pytest.mark.slow
@given(st.integers(0, 2**32))
@SLOW
def test_game_invariants_many(seed):
    play_checked(seed)
