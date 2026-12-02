"""Play a game between two seats and record it; ``python -m armada.seats.runner --help``."""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from pathlib import Path

from armada.bots.seats import HabitSeat, beginner_seat
from armada.engine.records import INLINE_SCENARIO, GameRecord, make_record
from armada.engine.setup import new_game
from armada.engine.steps import Chance
from armada.rules.compiler import CompiledRuleset, load_ruleset
from armada.scenarios.scenario import Scenario, load_scenario
from armada.seats.base import Seat
from armada.seats.random_seat import RandomSeat
from armada.seats.terminal import TerminalSeat

DEFAULT_RULESET = "amg-1.6.0"


def play(ruleset: CompiledRuleset | str | Path, scenario: Scenario | str, seats: Sequence[Seat],
         seed: int) -> GameRecord:
    """Play ``scenario`` to the end: seats answer decisions (seen through ``observe``), chances use the game rng.

    ``ruleset`` is compiled, a builtin id or a ruleset folder; the record keeps how to load it again.
    """
    compiled = load_ruleset(ruleset) if isinstance(ruleset, (str, Path)) else ruleset
    name = scenario if isinstance(scenario, str) else INLINE_SCENARIO
    game = new_game(compiled, load_scenario(scenario) if isinstance(scenario, str) else scenario, seed)
    for index, seat in enumerate(seats):
        if hasattr(seat, "begin_game"):
            seat.begin_game(game.ctx, index)
    while (pending := game.current()) is not None:
        if isinstance(pending, Chance):
            game.resolve_chance()
            continue
        seat = seats[pending.player]
        payload = seat.choose(game.observe(pending.player), pending)
        try:
            game.apply(payload)
        except ValueError as e:
            raise ValueError(f"seat {pending.player} ({type(seat).__name__}) gave an illegal answer: {e}") from e
    return make_record(game, compiled, name, seed)


def _seat(kind: str, index: int, seed: int) -> Seat:
    if kind == "terminal":
        return TerminalSeat()
    if kind == "habit":
        return HabitSeat(seed * 2 + index)
    if kind == "beginner":
        return beginner_seat(seed=seed * 2 + index, player=index)
    return RandomSeat(seed * 2 + index)


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="armada.seats.runner", description=__doc__)
    ap.add_argument("--scenario", default="core_learn")
    ap.add_argument("--seats", nargs=2, choices=("terminal", "random", "habit", "beginner"), default=("random", "random"))
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--ruleset", default=DEFAULT_RULESET)
    ap.add_argument("--record", type=Path, help="write the game record here as JSON")
    args = ap.parse_args(argv)
    seats = [_seat(k, i, args.seed) for i, k in enumerate(args.seats)]
    record = play(args.ruleset, args.scenario, seats, args.seed)
    r = record.result
    print(f"Game over: player {r.winner} wins by {r.margin} (scores {r.scores[0]}-{r.scores[1]})")
    if args.record:
        args.record.write_text(record.to_json())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
