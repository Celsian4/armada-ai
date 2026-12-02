import json

import pytest

from armada.engine.records import GameRecord, make_record, replay
from armada.engine.setup import new_game
from armada.engine.steps import Chance
from armada.rules.compiler import load_ruleset
from armada.scenarios.scenario import load_scenario
from armada.seats.random_seat import RandomSeat

RS = "amg-1.6.0"
SCENARIO = "core_learn"
SEED = 3
SEATS = ("random", "random")


def _drive(stop_after=None):
    """Play with random seats until over, or until ``stop_after`` answers are in the history."""
    compiled = load_ruleset(RS)
    game = new_game(compiled, load_scenario(SCENARIO), SEED, auto_single=False)
    seats = [RandomSeat(SEED), RandomSeat(SEED + 1)]
    while (pending := game.current()) is not None:
        if stop_after is not None and len(game.state.history) >= stop_after:
            break
        if isinstance(pending, Chance):
            game.resolve_chance()
        else:
            game.apply(seats[pending.player].choose(game.observe(pending.player), pending))
    return compiled, game


def _full():
    compiled, game = _drive()
    return compiled, game, make_record(game, compiled, SCENARIO, SEED, seats=SEATS)


def _unfinished():
    _, full, _ = _full()
    compiled, game = _drive(len(full.state.history) // 2)
    return make_record(game, compiled, SCENARIO, SEED, seats=SEATS)


def test_unfinished_record_round_trips():
    r = _unfinished()
    assert r.result is None and r.seats == SEATS
    assert GameRecord.from_json(r.to_json()) == r


def test_replay_partial_returns_game_at_record_end():
    r = _unfinished()
    game = replay(r, partial=True)
    assert game.state.history == list(r.answers)
    assert not game.is_over()


def test_replay_unfinished_without_partial_raises():
    with pytest.raises(ValueError, match="ends before"):
        replay(_unfinished())


def test_old_json_without_seats_loads():
    _, game, r = _full()
    d = json.loads(r.to_json())
    del d["seats"]
    old = GameRecord.from_json(json.dumps(d))
    assert old.seats is None and old.result == r.result
    assert replay(old).result() == game.result()


def test_finished_record_unchanged():
    _, game, r = _full()
    assert r.result == game.result()
    assert replay(r).result() == game.result()
    assert replay(r, partial=True).result() == game.result()
