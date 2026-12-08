"""Play a game between two seats and record it; ``python -m armada.seats.runner --help``."""

from __future__ import annotations

import argparse
from collections.abc import Mapping, Sequence
from pathlib import Path

from armada.engine.records import INLINE_SCENARIO, GameRecord, make_record
from armada.engine.setup import new_game
from armada.engine.steps import Chance
from armada.rules.compiler import CompiledRuleset, load_ruleset
from armada.rulesets.loader import RulesetError
from armada.rulesets.switches import resolve_switches
from armada.scenarios.scenario import Scenario, load_scenario
from armada.seats.base import Seat
from armada.seats.registry import HUMAN, make_seat, split_seat, validate_seat_name
from armada.seats.terminal import TerminalSeat

DEFAULT_RULESET = "amg-1.6.0"


def play(ruleset: CompiledRuleset | str | Path, scenario: Scenario | str, seats: Sequence[Seat],
         seed: int, *, features: Mapping[str, bool] | None = None) -> GameRecord:
    """Play ``scenario`` to the end: seats answer decisions (seen through ``observe``), chances use the game rng.

    ``ruleset`` is compiled, a builtin id or a ruleset folder; the record keeps how to load it again, and the
    feature switches it was loaded with. ``features`` applies when ``ruleset`` is loaded here.
    """
    compiled = load_ruleset(ruleset, features=features) if isinstance(ruleset, (str, Path)) else ruleset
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


TERMINAL = "terminal"  # runner-only: a person at the terminal; not a registry seat


def _check(name: str) -> str:
    """The name if the runner can play it (``terminal`` or a registry name, maybe ``@style``); else ValueError."""
    if name == TERMINAL:
        return name
    validate_seat_name(name)
    if split_seat(name)[0] == HUMAN:
        raise ValueError(f"seat {HUMAN!r} needs the display; use {TERMINAL!r} here")
    return name


def _seat(name: str, index: int, seed: int) -> Seat:
    if name == TERMINAL:
        return TerminalSeat()
    seat = make_seat(name, seed, index)
    if seat is None:
        raise ValueError(f"seat {name!r} has no Seat object")
    return seat


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="armada.seats.runner", description=__doc__)
    ap.add_argument("--scenario", default="core_learn")
    ap.add_argument("--seats", nargs=2, default=("random", "random"), metavar="SEAT",
                    help="terminal, or a seat name with optional @style (e.g. beginner@aggressive)")
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--ruleset", help="default: the scenario's ruleset")
    ap.add_argument("--with", dest="with_", action="append", default=[], metavar="NAME", help="switch a feature on")
    ap.add_argument("--without", action="append", default=[], metavar="NAME", help="switch a feature off")
    ap.add_argument("--record", type=Path, help="write the game record here as JSON")
    args = ap.parse_args(argv)
    for name in args.seats:
        try:
            _check(name)
        except ValueError as e:
            ap.error(str(e))
    seats = [_seat(k, i, args.seed) for i, k in enumerate(args.seats)]
    try:
        scenario = load_scenario(args.scenario)
        ruleset = args.ruleset or scenario.ruleset
        features = resolve_switches(ruleset, scenario, args.with_, args.without)
        load_ruleset(ruleset, features=features)  # a bad ruleset or switch is a usage error (play reuses the compile)
    except (ValueError, RulesetError) as e:
        ap.error(str(e))
    record = play(ruleset, args.scenario, seats, args.seed, features=features)
    r = record.result
    print(f"Game over: player {r.winner} wins by {r.margin} (scores {r.scores[0]}-{r.scores[1]})")
    if args.record:
        args.record.write_text(record.to_json())
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
