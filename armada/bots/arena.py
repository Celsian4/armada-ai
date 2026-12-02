"""Play many games between two seat kinds over fixed seeds; ``python -m armada.bots.arena habit random --games 20``.

Seat A takes player 0 in even games and player 1 in odd games, so neither kind keeps the first-player side.
"""

from __future__ import annotations

import argparse
from collections.abc import Sequence
from dataclasses import dataclass

from armada.seats.base import Seat
from armada.seats.registry import HUMAN, make_seat, split_seat, validate_seat_name
from armada.seats.runner import DEFAULT_RULESET, play


@dataclass(frozen=True)
class ArenaResult:
    seats: tuple[str, str]
    games: int
    wins: tuple[int, int]  # games won by seat A, seat B
    mean_margin_a: float  # mean of seat A's score minus seat B's score


def _check(name: str) -> str:
    """The name if it is a bot or baseline seat (any registry name with an optional ``@style``); else ValueError."""
    validate_seat_name(name)
    if split_seat(name)[0] == HUMAN:
        raise ValueError(f"seat {HUMAN!r} needs the display, so the arena cannot play it")
    return name


def arena(seat_a: str, seat_b: str, games: int, seed: int, scenario: str = "core_learn") -> ArenaResult:
    """Play ``games`` games of ``seat_a`` against ``seat_b``; game ``i`` uses seed ``seed + i``, sides alternate."""
    _check(seat_a), _check(seat_b)
    wins, margin = [0, 0], 0
    for i in range(games):
        game_seed, a = seed + i, i % 2  # a: seat A's player index this game
        seats: list[Seat | None] = [None, None]
        seats[a] = make_seat(seat_a, game_seed, a)
        seats[1 - a] = make_seat(seat_b, game_seed, 1 - a)
        result = play(DEFAULT_RULESET, scenario, seats, game_seed).result
        # result.winner is never None: ties go to the ruleset's tie_winner rule, so wins include tie-breaks.
        # Sides alternate between games, so the tie-break favours neither seat kind.
        wins[0 if result.winner == a else 1] += 1
        margin += result.scores[a] - result.scores[1 - a]
    return ArenaResult((seat_a, seat_b), games, (wins[0], wins[1]), margin / games if games else 0.0)


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="armada.bots.arena", description=__doc__)
    ap.add_argument("seat_a", help="a seat name, optionally with @style (e.g. beginner@aggressive)")
    ap.add_argument("seat_b", help="a seat name, optionally with @style")
    ap.add_argument("--games", type=int, default=20)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--scenario", default="core_learn")
    args = ap.parse_args(argv)
    if args.games < 1:
        ap.error("--games must be at least 1")
    for name in (args.seat_a, args.seat_b):
        try:
            _check(name)
        except ValueError as e:
            ap.error(str(e))
    r = arena(args.seat_a, args.seat_b, args.games, args.seed, args.scenario)
    print(f"{r.seats[0]} vs {r.seats[1]}: {r.games} games, wins {r.wins[0]}-{r.wins[1]}, "
          f"{r.seats[0]} win rate {r.wins[0] / r.games:.2f}, mean margin {r.mean_margin_a:+.1f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
