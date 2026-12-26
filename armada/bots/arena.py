"""Play many games between two seat kinds over fixed seeds; ``python -m armada.bots.arena habit random --games 20``.

Seat A takes player 0 in even games and player 1 in odd games, so neither kind keeps the first-player side.
Besides wins and margin, the arena reports per seat the mean points destroyed and lost (the final scores), the
mean damage dealt and the mean number of ships that left the table, read from each game's final state, and the share
of games in which nobody scored (stand-offs).

``--benchmark NAME`` plays a test set of ``armada/data/bots/benchmarks.toml`` instead of one scenario: each match-up
twice on the same seed with the seats swapped, so that neither the better fleet nor the better side counts for a seat.
"""

from __future__ import annotations

import argparse
import math
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass
from itertools import batched
from statistics import mean, stdev
from typing import Any

from armada.bots.benchmarks import load_benchmark
from armada.engine.game import Game
from armada.engine.records import GameRecord, replay
from armada.geometry import compiled
from armada.geometry.overlap import inside_play_area
from armada.rulesets.loader import RulesetError
from armada.rulesets.switches import resolve_switches
from armada.scenarios.scenario import PLAYERS, Scenario, load_scenario
from armada.seats.base import Seat
from armada.seats.registry import HUMAN, make_seat, split_seat, validate_seat_name
from armada.seats.runner import play


@dataclass(frozen=True)
class ArenaResult:
    seats: tuple[str, str]
    games: int
    wins: tuple[int, int]  # games won by seat A, seat B
    mean_margin_a: float  # mean of seat A's score minus seat B's score
    destroyed: tuple[float, float]  # per seat, mean fleet points of enemy ships destroyed (its score)
    lost: tuple[float, float]  # per seat, mean fleet points of its own ships destroyed
    damage_dealt: tuple[float, float]  # per seat, mean damage dealt (see damage_dealt)
    off_table: tuple[float, float] = (0.0, 0.0)  # per seat, mean number of its ships that left the table
    forced_off_table: tuple[int, int] = (0, 0)  # per seat, its own count (forced_losses) of unavoidable losses, summed
    standoffs: float = 0.0  # share of games in which neither side scored
    # Of a benchmark only; a match-up's margin is seat A's mean margin over its two games, one from each side.
    paired_margin: float | None = None  # mean of the match-ups' margins
    paired_se: float | None = None  # its standard error; None with fewer than two match-ups
    matchups_ahead: tuple[int, int] | None = None  # match-ups with a margin above 0, and all match-ups


@dataclass(frozen=True)
class PlayedGame:
    a: int  # seat A's player index
    record: GameRecord
    scenario: Scenario  # what was played; replaying a record of a generated scenario needs it
    seats: tuple[Seat, Seat]  # the objects that played: seat A's, seat B's


def damage_dealt(game: Game, player: int) -> int:
    """Damage ``player`` dealt in a finished game: damage cards on surviving enemy ships, plus the hull of each
    destroyed enemy ship (its cards are discarded when it is destroyed)."""
    cards = game.ctx.cards
    return sum(cards[s.card_id].hull if s.destroyed else len(s.faceup) + len(s.facedown)
               for s in game.state.ships if s.owner != player)


def off_table(game: Game, player: int) -> int:
    """How many of ``player``'s ships left the table: destroyed, with a base that is not inside the play area."""
    ctx = game.ctx
    return sum(s.destroyed and not inside_play_area(s.placed(ctx.shapes), ctx.play_area, ctx.measurements.epsilon_mm)
               for s in game.state.ships if s.owner == player)


def _check(name: str) -> str:
    """The name if it is a bot or baseline seat (any registry name with an optional ``@style``); else ValueError."""
    validate_seat_name(name)
    if split_seat(name)[0] == HUMAN:
        raise ValueError(f"seat {HUMAN!r} needs the display, so the arena cannot play it")
    return name


def _play_game(seat_a: str, seat_b: str, a: int, seed: int, scenario: Scenario | str,
               with_: Iterable[str], without: Iterable[str]) -> PlayedGame:
    """One game with seat A as player ``a``. A scenario given by name is recorded by name, any other as inline."""
    loaded = load_scenario(scenario) if isinstance(scenario, str) else scenario
    features = resolve_switches(loaded.ruleset, loaded, with_, without)
    first, second = make_seat(seat_a, seed, a), make_seat(seat_b, seed, 1 - a)
    seats = (first, second) if a == 0 else (second, first)
    return PlayedGame(a, play(loaded.ruleset, scenario, seats, seed, features=features), loaded, (first, second))


def _alternating_games(seat_a: str, seat_b: str, games: int, seed: int, scenario: str, with_: Iterable[str],
                       without: Iterable[str]) -> Iterator[PlayedGame]:
    for i in range(games):
        yield _play_game(seat_a, seat_b, i % PLAYERS, seed + i, scenario, with_, without)


def arena_games(seat_a: str, seat_b: str, games: int, seed: int, scenario: str = "core_learn", *,
                with_: Iterable[str] = (), without: Iterable[str] = ()) -> Iterator[tuple[int, GameRecord]]:
    """Play the games: yields (seat A's player index, the game's record); game ``i`` uses seed ``seed + i``.

    The scenario's ruleset is compiled with the feature switches ``with_``/``without`` over its defaults and pins.
    """
    for game in _alternating_games(seat_a, seat_b, games, seed, scenario, with_, without):
        yield game.a, game.record


def benchmark_games(seat_a: str, seat_b: str, benchmark: str, seed: int, *, with_: Iterable[str] = (),
                    without: Iterable[str] = ()) -> Iterator[PlayedGame]:
    """Play test set ``benchmark``: match-up ``i`` twice with seed ``seed + i``, seat A first as player 0, then as 1."""
    for i, matchup in enumerate(load_benchmark(benchmark)):
        for a in range(PLAYERS):
            yield _play_game(seat_a, seat_b, a, seed + i, matchup.scenario, with_, without)


def arena(seat_a: str, seat_b: str, games: int, seed: int, scenario: str = "core_learn", *,
          benchmark: str | None = None, with_: Iterable[str] = (), without: Iterable[str] = ()) -> ArenaResult:
    """Play ``games`` games of ``seat_a`` against ``seat_b``; game ``i`` uses seed ``seed + i``, sides alternate.

    With ``benchmark`` (a test set's name) ``games`` and ``scenario`` are ignored: see ``benchmark_games``.
    """
    _check(seat_a), _check(seat_b)
    if benchmark is None:
        played = _alternating_games(seat_a, seat_b, games, seed, scenario, with_, without)
    else:
        played = benchmark_games(seat_a, seat_b, benchmark, seed, with_=with_, without=without)
    wins, standoffs = [0, 0], 0
    margins: list[int] = []  # seat A's margin in each game
    destroyed, damage, left, forced = [0, 0], [0, 0], [0, 0], [0, 0]  # sums per seat (A, B)
    for game in played:
        a, result, final = game.a, game.record.result, replay(game.record, game.scenario)
        # result.winner is never None: ties go to the ruleset's tie_winner rule, so wins include tie-breaks.
        # Sides alternate between games, so the tie-break favours neither seat kind.
        wins[0 if result.winner == a else 1] += 1
        margins.append(result.scores[a] - result.scores[1 - a])
        standoffs += not any(result.scores)
        for seat, player in ((0, a), (1, 1 - a)):
            destroyed[seat] += result.scores[player]
            damage[seat] += damage_dealt(final, player)
            left[seat] += off_table(final, player)
            forced[seat] += getattr(game.seats[seat], "forced_losses", 0)  # seats that do not count have none
    n = len(margins) or 1  # zero games report zero means

    def means(sums: list[int]) -> tuple[float, float]:
        return sums[0] / n, sums[1] / n

    paired = {} if benchmark is None else _paired(margins)
    return ArenaResult((seat_a, seat_b), len(margins), (wins[0], wins[1]), sum(margins) / n, means(destroyed),
                       means(destroyed[::-1]), means(damage), means(left), (forced[0], forced[1]), standoffs / n,
                       **paired)


def _paired(margins: Sequence[int]) -> dict[str, Any]:
    """The paired fields of the result, from the margins of a benchmark's games in the order they are played."""
    matchups = [mean(pair) for pair in batched(margins, PLAYERS)]
    return {"paired_margin": mean(matchups),
            "paired_se": stdev(matchups) / math.sqrt(len(matchups)) if len(matchups) > 1 else None,
            "matchups_ahead": (sum(m > 0 for m in matchups), len(matchups))}


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="armada.bots.arena", description=__doc__)
    ap.add_argument("seat_a", help="a seat name, optionally with @style (e.g. beginner@aggressive)")
    ap.add_argument("seat_b", help="a seat name, optionally with @style")
    ap.add_argument("--games", type=int, default=20)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--scenario", default="core_learn")
    ap.add_argument("--benchmark", metavar="NAME",
                    help="play this test set, every match-up from both sides; --games and --scenario are ignored")
    ap.add_argument("--with", dest="with_", action="append", default=[], metavar="NAME", help="switch a feature on")
    ap.add_argument("--without", action="append", default=[], metavar="NAME", help="switch a feature off")
    args = ap.parse_args(argv)
    if args.games < 1:
        ap.error("--games must be at least 1")
    for name in (args.seat_a, args.seat_b):
        try:
            _check(name)
        except ValueError as e:
            ap.error(str(e))
    print(f"geometry: {'compiled' if compiled() else 'pure'}")
    try:
        r = arena(args.seat_a, args.seat_b, args.games, args.seed, args.scenario,
                  benchmark=args.benchmark, with_=args.with_, without=args.without)
    except (ValueError, RulesetError) as e:
        ap.error(str(e))
    print(f"{r.seats[0]} vs {r.seats[1]}: {r.games} games, wins {r.wins[0]}-{r.wins[1]}, "
          f"{r.seats[0]} win rate {r.wins[0] / r.games:.2f}, mean margin {r.mean_margin_a:+.1f}, "
          f"stand-offs {r.standoffs:.2f}")
    for i in (0, 1):
        print(f"  {r.seats[i]}: mean destroyed {r.destroyed[i]:.1f}, lost {r.lost[i]:.1f}, "
              f"damage dealt {r.damage_dealt[i]:.1f}, ships off the table {r.off_table[i]:.2f} a game "
              f"({r.forced_off_table[i]} forced in all)")
    if r.paired_margin is not None and r.matchups_ahead is not None:
        error = "" if r.paired_se is None else f" (standard error {r.paired_se:.1f})"
        print(f"  paired margin {r.paired_margin:+.1f}{error}, {r.seats[0]} ahead in {r.matchups_ahead[0]} of "
              f"{r.matchups_ahead[1]} match-ups")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
