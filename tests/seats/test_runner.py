import dataclasses
import json

import pytest

from armada.engine.game import EngineContext
from armada.engine.records import GameRecord, replay
from armada.engine.setup import new_game
from armada.engine.steps import Decision
from armada.rules.compiler import load_ruleset
from armada.scenarios.scenario import load_scenario
from armada.seats.random_seat import RandomSeat
from armada.seats.runner import main, play
from armada.seats.terminal import TerminalSeat

RS = "amg-1.6.0"
SEEDS = (0, 1, 2)


def _rec(seed):
    return play(RS, "core_learn", [RandomSeat(seed), RandomSeat(seed + 100)], seed)


def test_random_vs_random_completes():
    for seed in SEEDS:
        rec = _rec(seed)
        assert rec.answers and rec.result.winner in (0, 1)
        assert rec.scenario == "core_learn" and rec.ruleset_id == RS


def test_replay_reproduces_final_state():
    for seed in SEEDS:
        rec = _rec(seed)
        a = replay(rec)
        assert a.is_over() and tuple(a.state.history) == rec.answers
        assert a.result() == rec.result
        # an independent play with the same seats yields the same game
        b = new_game(RS, load_scenario("core_learn"), seed)
        seats = [RandomSeat(seed), RandomSeat(seed + 100)]
        while (p := b.current()) is not None:
            if isinstance(p, Decision):
                b.apply(seats[p.player].choose(b.observe(p.player), p))
            else:
                b.resolve_chance()
        for p in (0, 1):
            assert a.observe(p) == b.observe(p)
        assert a.state.ships == b.state.ships


def test_replay_rejects_changed_ruleset_hash():
    rec = _rec(0)
    bad = GameRecord(rec.ruleset_id, "0" * 8, rec.scenario, rec.seed, rec.engine_version, rec.answers, rec.result)
    with pytest.raises(ValueError, match="changed"):
        replay(bad)


def test_replay_rejects_leftover_and_missing_answers():
    rec = _rec(0)
    more = GameRecord(*(getattr(rec, f) for f in ("ruleset_id", "ruleset_hash", "scenario", "seed",
                                                   "engine_version")), rec.answers + (0,), rec.result)
    with pytest.raises(ValueError):
        replay(more)
    less = GameRecord(*(getattr(rec, f) for f in ("ruleset_id", "ruleset_hash", "scenario", "seed",
                                                   "engine_version")), rec.answers[:-3], rec.result)
    with pytest.raises(ValueError):
        replay(less)


def test_illegal_seat_payload_names_the_seat():
    class Bad:
        def choose(self, obs, decision):
            return "nonsense"

    with pytest.raises(ValueError, match=r"seat 1 \(Bad\)"):
        play(RS, "core_learn", [RandomSeat(0), Bad()], 0)


def test_record_json_round_trip():
    rec = _rec(1)
    again = GameRecord.from_json(rec.to_json())
    assert again == rec
    assert any(isinstance(a, tuple) for a in rec.answers)
    assert tuple(replay(again).state.history) == rec.answers


def test_terminal_seat_reads_choice():
    out, replies = [], iter(["x", "9", "2"])
    seat = TerminalSeat(input_fn=lambda prompt: next(replies), print_fn=out.append)
    g = new_game(RS, load_scenario("core_learn"), 0)
    p = g.current()
    while not isinstance(p, Decision) or len(p.options) < 2:
        g.resolve_chance() if not isinstance(p, Decision) else g.apply(p.options[0].payload)
        p = g.current()
    assert seat.choose(g.observe(p.player), p) == p.options[1].payload
    text = "\n".join(out)
    assert "  1. " in text and "  2. " in text and "Not a choice" in text and "Round" in text


def test_cli_main_two_random_seats(tmp_path, capsys):
    path = tmp_path / "rec.json"
    assert main(["--scenario", "core_learn", "--seats", "random", "random", "--seed", "1",
                 "--record", str(path)]) == 0
    assert "Game over" in capsys.readouterr().out
    assert replay(GameRecord.from_json(path.read_text())).is_over()


def _overlay(tmp_path):
    folder = tmp_path / "my-overlay"
    folder.mkdir()
    (folder / "ruleset.toml").write_text('id = "my-overlay"\nextends = "amg-1.6.0"\ndata = ["game.toml"]\n')
    (folder / "game.toml").write_text("[game]\nrounds = 2\n")
    return folder


@pytest.mark.parametrize("as_compiled", [False, True])
def test_replay_game_of_a_path_loaded_overlay(tmp_path, as_compiled):
    folder = _overlay(tmp_path)
    ruleset = load_ruleset(folder) if as_compiled else str(folder)
    rec = play(ruleset, "core_learn", [RandomSeat(3), RandomSeat(4)], 3)
    assert rec.ruleset_id == "my-overlay" and rec.ruleset_ref == str(folder.resolve())
    again = GameRecord.from_json(rec.to_json())
    assert again == rec
    game = replay(again)
    assert game.is_over() and tuple(game.state.history) == rec.answers and game.result() == rec.result


def test_replay_accepts_a_ruleset_override(tmp_path):
    folder = _overlay(tmp_path)
    rec = play(folder, "core_learn", [RandomSeat(3), RandomSeat(4)], 3)
    moved = dataclasses.replace(rec, ruleset_ref=str(tmp_path / "gone"))
    assert replay(moved, ruleset=load_ruleset(folder)).result() == rec.result
    assert replay(moved, ruleset=folder).result() == rec.result


def test_record_json_without_ref_reads_as_builtin_id():
    rec = _rec(0)
    d = json.loads(rec.to_json())
    del d["ruleset_ref"]
    old = GameRecord.from_json(json.dumps(d))
    assert old.ruleset_ref is None
    assert replay(old).result() == rec.result


def test_begin_game_called_once_before_first_choice():
    events = []

    class Recording:
        def __init__(self, seed):
            self.inner = RandomSeat(seed)
            self.begun = []

        def begin_game(self, ctx, player):
            events.append(("begin", player))
            self.begun.append((ctx, player))

        def choose(self, obs, decision):
            events.append(("choose", decision.player))
            return self.inner.choose(obs, decision)

    seats = [Recording(0), Recording(100)]
    play(RS, "core_learn", seats, 0)
    for index, seat in enumerate(seats):
        assert len(seat.begun) == 1
        ctx, player = seat.begun[0]
        assert player == index and isinstance(ctx, EngineContext)
    first_choose = events.index(next(e for e in events if e[0] == "choose"))
    assert [e for e in events[:first_choose] if e[0] == "begin"] == [("begin", 0), ("begin", 1)]


def test_cli_styled_seat_built_by_name():
    from armada.bots.seats import SearchSeat
    from armada.bots.styles import styled_profile
    from armada.seats.runner import _seat

    seat = _seat("beginner@aggressive", 1, 0)
    assert isinstance(seat, SearchSeat) and seat.profile == styled_profile("beginner", "aggressive")


def test_cli_accepts_styled_habit(capsys):
    assert main(["--seats", "habit@passive", "random", "--seed", "0"]) == 0
    assert "Game over" in capsys.readouterr().out


@pytest.mark.parametrize("bad", ["human", "nope", "beginner@nope", "random@passive"])
def test_cli_rejects_bad_seat_names(bad, capsys):
    with pytest.raises(SystemExit):
        main(["--seats", bad, "random"])
    assert "seat" in capsys.readouterr().err
