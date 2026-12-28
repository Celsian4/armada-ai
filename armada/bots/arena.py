"""Play many games between two seat kinds over fixed seeds; ``python -m armada.bots.arena habit random --games 20``.

Seat A takes player 0 in even games and player 1 in odd games, so neither kind keeps the first-player side.
Besides wins and margin, the arena reports per seat the mean points destroyed and lost (the final scores), the
mean damage dealt and the mean number of ships that left the table, read from each game's final state, and the share
of games in which nobody scored (stand-offs). In games with squadrons it also reports the mean number of them lost, and
any whose base was ever off the table or on another base. Of seats that plan their moves it also reports how long
planning took.

``--benchmark NAME`` plays a test set of ``armada/data/bots/benchmarks.toml`` instead of one scenario: each match-up
twice on the same seed with the seats swapped, so that neither the better fleet nor the better side counts for a seat.

``--jobs N`` plays the games in N processes; the result is the same as in one.
"""

from __future__ import annotations

import argparse
import math
import multiprocessing
from collections.abc import Iterable, Iterator, Sequence
from concurrent.futures import ProcessPoolExecutor
from dataclasses import dataclass, field
from itertools import batched
from statistics import mean, stdev
from typing import Any

from armada.bots.benchmarks import load_benchmark
from armada.engine.game import Game
from armada.engine.records import GameRecord, apply_answers, record_ruleset, replay
from armada.engine.setup import new_game
from armada.geometry import compiled
from armada.geometry.overlap import inside_play_area, overlapping
from armada.rules.flow.squadron_overlap import PlaceOverlapped, PlaceSquadron
from armada.rulesets.loader import RulesetError
from armada.rulesets.switches import resolve_switches
from armada.scenarios.scenario import PLAYERS, Scenario, load_scenario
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
    # Every game in which a ship left the table: its seed, seat A's player index, and seat A's and B's ships lost so.
    off_table_games: tuple[tuple[int, int, tuple[int, int]], ...] = ()
    standoffs: float = 0.0  # share of games in which neither side scored
    squadrons_lost: tuple[float, float] | None = None  # per seat, mean number destroyed; None when no game had any
    # Per seat, how many of its squadrons were off the table or overlapping something at some moment of a game
    # (``misplaced_squadrons``), summed over the games; then every such game: its seed, seat A's player index, and seat
    # A's and B's squadrons in it. The rules allow none, so any is an error of the engine.
    misplaced: tuple[int, int] = (0, 0)
    misplaced_games: tuple[tuple[int, int, tuple[int, int]], ...] = ()
    # Per seat, its planned decisions in all, and the mean and longest seconds one took; zeros for a seat that does not
    # plan. The times depend on the machine, so they do not count when results are compared.
    planned: tuple[int, int] = field(default=(0, 0), compare=False)
    plan_mean_seconds: tuple[float, float] = field(default=(0.0, 0.0), compare=False)
    plan_max_seconds: tuple[float, float] = field(default=(0.0, 0.0), compare=False)
    # Of a benchmark only; a match-up's margin is seat A's mean margin over its two games, one from each side.
    paired_margin: float | None = None  # mean of the match-ups' margins
    paired_se: float | None = None  # its standard error; None with fewer than two match-ups
    matchups_ahead: tuple[int, int] | None = None  # match-ups with a margin above 0, and all match-ups


@dataclass(frozen=True)
class PlayedGame:
    a: int  # seat A's player index
    record: GameRecord
    scenario: Scenario  # what was played; replaying a record of a generated scenario needs it
    forced: tuple[int, int]  # seat A's and seat B's own count of forced losses; 0 for a seat that does not count
    # Seat A's and seat B's own planned decisions, their seconds in all and the longest; zeros for a seat that does not
    # plan.
    plan: tuple[tuple[int, float, float], tuple[int, float, float]]


GameSpec = tuple[int, int, Scenario | str]  # what tells one game of a match from another: a, seed, scenario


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


def misplaced_squadrons(game: Game) -> frozenset[int]:
    """The uids of the squadrons in play that are not wholly on the table, or overlap a ship or another squadron. One
    under a ship that moved over it is off the table until it is placed, so it does not count."""
    g, ctx, m = game.state, game.ctx, game.ctx.measurements
    waiting = {uid for step in g.stack if isinstance(step, (PlaceOverlapped, PlaceSquadron)) for uid in step.waiting}
    bases = {s.uid: s.placed(m) for s in g.squadrons if not s.destroyed and s.uid not in waiting}
    ships = [s.placed(ctx.shapes) for s in g.ships if not s.destroyed]
    return frozenset(uid for uid, base in bases.items()
                     if not inside_play_area(base, ctx.play_area, m.epsilon_mm)
                     or overlapping(base, [*ships, *bases.values()], m.epsilon_mm))


def _replayed(played: PlayedGame) -> tuple[Game, frozenset[int]]:
    """The finished game, and the squadrons that were ``misplaced_squadrons`` after any of its answers."""
    record = played.record
    if not any(played.scenario.squadrons):
        return replay(record, played.scenario), frozenset()
    game = new_game(record_ruleset(record), played.scenario, record.seed, auto_single=False)
    misplaced, seen = misplaced_squadrons(game), None
    for _ in apply_answers(game, record.answers):
        game.current()  # runs on to the next question
        g = game.state
        places = [s.pose for s in g.ships], [s.centre for s in g.squadrons], g.stack
        if places != seen:
            misplaced |= misplaced_squadrons(game)
            seen = places[0], places[1], list(g.stack)
    return game, misplaced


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
    record = play(loaded.ruleset, scenario, seats, seed, features=features)
    return PlayedGame(a, record, loaded, (getattr(first, "forced_losses", 0), getattr(second, "forced_losses", 0)),
                      (_plan_times(first), _plan_times(second)))


def _plan_times(seat: object) -> tuple[int, float, float]:
    return (getattr(seat, "planned", 0), getattr(seat, "plan_seconds", 0.0), getattr(seat, "plan_max_seconds", 0.0))


def _play_games(seat_a: str, seat_b: str, specs: Sequence[GameSpec], with_: Iterable[str], without: Iterable[str],
                jobs: int) -> Iterator[PlayedGame]:
    """Play the games, in ``jobs`` processes; they come in the order of ``specs`` however many there are. Each game
    makes its own seats from its seed, so the games do not depend on each other."""
    if jobs < 1:
        raise ValueError(f"jobs must be at least 1, got {jobs}")
    with_, without = tuple(with_), tuple(without)
    if jobs == 1:
        for a, seed, scenario in specs:
            yield _play_game(seat_a, seat_b, a, seed, scenario, with_, without)
        return
    # "spawn" starts clean workers on every platform; forking a process that has threads is not safe.
    with ProcessPoolExecutor(jobs, mp_context=multiprocessing.get_context("spawn")) as pool:
        futures = [pool.submit(_play_game, seat_a, seat_b, *spec, with_, without) for spec in specs]
        try:
            for future in futures:
                yield future.result()
        finally:  # after an error, or when the caller stops early, do not play the rest
            pool.shutdown(wait=False, cancel_futures=True)


def _alternating(games: int, seed: int, scenario: str) -> list[GameSpec]:
    return [(i % PLAYERS, seed + i, scenario) for i in range(games)]


def _paired_specs(benchmark: str, seed: int) -> list[GameSpec]:
    return [(a, seed + i, matchup.scenario) for i, matchup in enumerate(load_benchmark(benchmark))
            for a in range(PLAYERS)]


def arena_games(seat_a: str, seat_b: str, games: int, seed: int, scenario: str = "core_learn", *,
                with_: Iterable[str] = (), without: Iterable[str] = ()) -> Iterator[tuple[int, GameRecord]]:
    """Play the games: yields (seat A's player index, the game's record); game ``i`` uses seed ``seed + i``.

    The scenario's ruleset is compiled with the feature switches ``with_``/``without`` over its defaults and pins.
    """
    for game in _play_games(seat_a, seat_b, _alternating(games, seed, scenario), with_, without, jobs=1):
        yield game.a, game.record


def benchmark_games(seat_a: str, seat_b: str, benchmark: str, seed: int, *, with_: Iterable[str] = (),
                    without: Iterable[str] = (), jobs: int = 1) -> Iterator[PlayedGame]:
    """Play test set ``benchmark``: match-up ``i`` twice with seed ``seed + i``, seat A first as player 0, then as 1."""
    return _play_games(seat_a, seat_b, _paired_specs(benchmark, seed), with_, without, jobs)


def arena(seat_a: str, seat_b: str, games: int, seed: int, scenario: str = "core_learn", *,
          benchmark: str | None = None, with_: Iterable[str] = (), without: Iterable[str] = (),
          jobs: int = 1) -> ArenaResult:
    """Play ``games`` games of ``seat_a`` against ``seat_b``; game ``i`` uses seed ``seed + i``, sides alternate.

    With ``benchmark`` (a test set's name) ``games`` and ``scenario`` are ignored: see ``benchmark_games``. ``jobs``
    processes play the games; the result is the same for any number.
    """
    _check(seat_a), _check(seat_b)
    specs = _alternating(games, seed, scenario) if benchmark is None else _paired_specs(benchmark, seed)
    played = _play_games(seat_a, seat_b, specs, with_, without, jobs)
    wins, standoffs = [0, 0], 0
    margins: list[int] = []  # seat A's margin in each game
    left_in: list[tuple[int, int, tuple[int, int]]] = []
    destroyed, damage, left, forced = [0, 0], [0, 0], [0, 0], [0, 0]  # sums per seat (A, B)
    flown = False  # whether any game had squadrons
    squadrons, misplaced = [0, 0], [0, 0]  # sums per seat too: destroyed ones, misplaced ones
    misplaced_in: list[tuple[int, int, tuple[int, int]]] = []
    planned, plan_seconds, plan_longest = [0, 0], [0.0, 0.0], [0.0, 0.0]
    for game in played:
        for seat, (count, seconds, longest) in enumerate(game.plan):
            planned[seat] += count
            plan_seconds[seat] += seconds
            plan_longest[seat] = max(plan_longest[seat], longest)
        a, result = game.a, game.record.result
        final, wrong = _replayed(game)
        flown = flown or bool(final.state.squadrons)
        # result.winner is never None: ties go to the ruleset's tie_winner rule, so wins include tie-breaks.
        # Sides alternate between games, so the tie-break favours neither seat kind.
        wins[0 if result.winner == a else 1] += 1
        margins.append(result.scores[a] - result.scores[1 - a])
        standoffs += not any(result.scores)
        gone = off_table(final, a), off_table(final, 1 - a)
        if any(gone):
            left_in.append((game.record.seed, a, gone))
        wrong_of = [sum(s.uid in wrong for s in final.state.squadrons if s.owner == p) for p in (a, 1 - a)]
        if wrong:
            misplaced_in.append((game.record.seed, a, (wrong_of[0], wrong_of[1])))
        for seat, player in ((0, a), (1, 1 - a)):
            squadrons[seat] += sum(s.destroyed for s in final.state.squadrons if s.owner == player)
            misplaced[seat] += wrong_of[seat]
            destroyed[seat] += result.scores[player]
            damage[seat] += damage_dealt(final, player)
            left[seat] += gone[seat]
            forced[seat] += game.forced[seat]
    n = len(margins) or 1  # zero games report zero means

    def means(sums: list[int]) -> tuple[float, float]:
        return sums[0] / n, sums[1] / n

    paired = {} if benchmark is None else _paired(margins)
    return ArenaResult((seat_a, seat_b), len(margins), (wins[0], wins[1]), sum(margins) / n, means(destroyed),
                       means(destroyed[::-1]), means(damage), means(left), (forced[0], forced[1]),
                       tuple(left_in), standoffs / n, means(squadrons) if flown else None, (misplaced[0], misplaced[1]),
                       tuple(misplaced_in), planned=(planned[0], planned[1]),
                       plan_mean_seconds=(plan_seconds[0] / (planned[0] or 1), plan_seconds[1] / (planned[1] or 1)),
                       plan_max_seconds=(plan_longest[0], plan_longest[1]), **paired)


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
    ap.add_argument("--jobs", type=int, default=1, metavar="N", help="play the games in this many processes")
    ap.add_argument("--with", dest="with_", action="append", default=[], metavar="NAME", help="switch a feature on")
    ap.add_argument("--without", action="append", default=[], metavar="NAME", help="switch a feature off")
    args = ap.parse_args(argv)
    if args.games < 1:
        ap.error("--games must be at least 1")
    if args.jobs < 1:
        ap.error("--jobs must be at least 1")
    for name in (args.seat_a, args.seat_b):
        try:
            _check(name)
        except ValueError as e:
            ap.error(str(e))
    print(f"geometry: {'compiled' if compiled() else 'pure'}")
    try:
        r = arena(args.seat_a, args.seat_b, args.games, args.seed, args.scenario,
                  benchmark=args.benchmark, with_=args.with_, without=args.without, jobs=args.jobs)
    except (ValueError, RulesetError) as e:
        ap.error(str(e))
    print(f"{r.seats[0]} vs {r.seats[1]}: {r.games} games, wins {r.wins[0]}-{r.wins[1]}, "
          f"{r.seats[0]} win rate {r.wins[0] / r.games:.2f}, mean margin {r.mean_margin_a:+.1f}, "
          f"stand-offs {r.standoffs:.2f}")
    for i in (0, 1):
        print(f"  {r.seats[i]}: mean destroyed {r.destroyed[i]:.1f}, lost {r.lost[i]:.1f}, "
              f"damage dealt {r.damage_dealt[i]:.1f}, ships off the table {r.off_table[i]:.2f} a game "
              f"({r.forced_off_table[i]} forced in all)")
    for seed, a, gone in r.off_table_games:
        print(f"  left the table with seed {seed}, {r.seats[0]} as player {a}: {gone[0]} of {r.seats[0]}'s ships, "
              f"{gone[1]} of {r.seats[1]}'s")
    if r.squadrons_lost is not None:
        print("  squadrons lost a game: " + ", ".join(f"{name} {lost:.1f}" for name, lost
                                                      in zip(r.seats, r.squadrons_lost, strict=True))
              + f"; off the table or overlapping in all: {r.misplaced[0]} and {r.misplaced[1]}")
    for seed, a, wrong in r.misplaced_games:
        print(f"  squadrons off the table or overlapping with seed {seed}, {r.seats[0]} as player {a}: {wrong[0]} of "
              f"{r.seats[0]}'s, {wrong[1]} of {r.seats[1]}'s")
    if r.paired_margin is not None and r.matchups_ahead is not None:
        error = "" if r.paired_se is None else f" (standard error {r.paired_se:.1f})"
        print(f"  paired margin {r.paired_margin:+.1f}{error}, {r.seats[0]} ahead in {r.matchups_ahead[0]} of "
              f"{r.matchups_ahead[1]} match-ups")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
