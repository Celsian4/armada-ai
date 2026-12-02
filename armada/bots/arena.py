"""Play many games between two seat kinds over fixed seeds; ``python -m armada.bots.arena habit random --games 20``.

Seat A takes player 0 in even games and player 1 in odd games, so neither kind keeps the first-player side.
"""

from __future__ import annotations

import argparse
from collections.abc import Callable, Sequence
from dataclasses import dataclass

from armada.bots.seats import SEAT_FACTORIES
from armada.seats.base import Seat
from armada.seats.runner import DEFAULT_RULESET, play


@dataclass(frozen=True)
class ArenaResult:
    seats: tuple[str, str]
    games: int
    wins: tuple[int, int]  # games won by seat A, seat B
    mean_margin_a: float  # mean of seat A's score minus seat B's score


def _factory(kind: str) -> Callable[..., Seat]:
    try:
        return SEAT_FACTORIES[kind]
    except KeyError:
        raise ValueError(f"unknown seat kind {kind!r}; known: {', '.join(sorted(SEAT_FACTORIES))}") from None


def arena(seat_a: str, seat_b: str, games: int, seed: int, scenario: str = "core_learn") -> ArenaResult:
    """Play ``games`` games of ``seat_a`` against ``seat_b``; game ``i`` uses seed ``seed + i``, sides alternate."""
    make_a, make_b = _factory(seat_a), _factory(seat_b)
    wins, margin = [0, 0], 0
    for i in range(games):
        game_seed, a = seed + i, i % 2  # a: seat A's player index this game
        seats: list[Seat | None] = [None, None]
        seats[a] = make_a(seed=game_seed * 2 + a, player=a)
        seats[1 - a] = make_b(seed=game_seed * 2 + 1 - a, player=1 - a)
        result = play(DEFAULT_RULESET, scenario, seats, game_seed).result
        # result.winner is never None: ties go to the ruleset's tie_winner rule, so wins include tie-breaks.
        # Sides alternate between games, so the tie-break favours neither seat kind.
        wins[0 if result.winner == a else 1] += 1
        margin += result.scores[a] - result.scores[1 - a]
    return ArenaResult((seat_a, seat_b), games, (wins[0], wins[1]), margin / games if games else 0.0)


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="armada.bots.arena", description=__doc__)
    ap.add_argument("seat_a", choices=sorted(SEAT_FACTORIES))
    ap.add_argument("seat_b", choices=sorted(SEAT_FACTORIES))
    ap.add_argument("--games", type=int, default=20)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--scenario", default="core_learn")
    args = ap.parse_args(argv)
    if args.games < 1:
        ap.error("--games must be at least 1")
    r = arena(args.seat_a, args.seat_b, args.games, args.seed, args.scenario)
    print(f"{r.seats[0]} vs {r.seats[1]}: {r.games} games, wins {r.wins[0]}-{r.wins[1]}, "
          f"{r.seats[0]} win rate {r.wins[0] / r.games:.2f}, mean margin {r.mean_margin_a:+.1f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
