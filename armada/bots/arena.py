"""Play many games between two seat kinds over fixed seeds; ``python -m armada.bots.arena habit random --games 20``.

Seat A takes player 0 in even games and player 1 in odd games, so neither kind keeps the first-player side.
Besides wins and margin, the arena reports per seat the mean points destroyed and lost (the final scores) and the
mean damage dealt, read from each game's final state.
"""

from __future__ import annotations

import argparse
from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass

from armada.engine.game import Game
from armada.engine.records import GameRecord, replay
from armada.geometry import compiled
from armada.rulesets.loader import RulesetError
from armada.rulesets.switches import resolve_switches
from armada.scenarios.scenario import load_scenario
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


def damage_dealt(game: Game, player: int) -> int:
    """Damage ``player`` dealt in a finished game: damage cards on surviving enemy ships, plus the hull of each
    destroyed enemy ship (its cards are discarded when it is destroyed)."""
    cards = game.ctx.cards
    return sum(cards[s.card_id].hull if s.destroyed else len(s.faceup) + len(s.facedown)
               for s in game.state.ships if s.owner != player)


def _check(name: str) -> str:
    """The name if it is a bot or baseline seat (any registry name with an optional ``@style``); else ValueError."""
    validate_seat_name(name)
    if split_seat(name)[0] == HUMAN:
        raise ValueError(f"seat {HUMAN!r} needs the display, so the arena cannot play it")
    return name


def arena_games(seat_a: str, seat_b: str, games: int, seed: int, scenario: str = "core_learn", *,
                with_: Iterable[str] = (), without: Iterable[str] = ()) -> Iterator[tuple[int, GameRecord]]:
    """Play the games: yields (seat A's player index, the game's record); game ``i`` uses seed ``seed + i``.

    The scenario's ruleset is compiled with the feature switches ``with_``/``without`` over its defaults and pins.
    """
    loaded = load_scenario(scenario)
    ruleset = loaded.ruleset
    features = resolve_switches(ruleset, loaded, with_, without)
    for i in range(games):
        game_seed, a = seed + i, i % 2  # a: seat A's player index this game
        seats: list[Seat | None] = [None, None]
        seats[a] = make_seat(seat_a, game_seed, a)
        seats[1 - a] = make_seat(seat_b, game_seed, 1 - a)
        yield a, play(ruleset, scenario, seats, game_seed, features=features)


def arena(seat_a: str, seat_b: str, games: int, seed: int, scenario: str = "core_learn", *,
          with_: Iterable[str] = (), without: Iterable[str] = ()) -> ArenaResult:
    """Play ``games`` games of ``seat_a`` against ``seat_b``; game ``i`` uses seed ``seed + i``, sides alternate."""
    _check(seat_a), _check(seat_b)
    wins, margin = [0, 0], 0
    destroyed, damage = [0, 0], [0, 0]  # sums per seat (A, B)
    for a, record in arena_games(seat_a, seat_b, games, seed, scenario, with_=with_, without=without):
        result, final = record.result, replay(record)
        # result.winner is never None: ties go to the ruleset's tie_winner rule, so wins include tie-breaks.
        # Sides alternate between games, so the tie-break favours neither seat kind.
        wins[0 if result.winner == a else 1] += 1
        margin += result.scores[a] - result.scores[1 - a]
        for seat, player in ((0, a), (1, 1 - a)):
            destroyed[seat] += result.scores[player]
            damage[seat] += damage_dealt(final, player)
    n = games or 1  # zero games report zero means

    def means(sums: list[int]) -> tuple[float, float]:
        return sums[0] / n, sums[1] / n

    return ArenaResult((seat_a, seat_b), games, (wins[0], wins[1]), margin / n, means(destroyed),
                       means(destroyed[::-1]), means(damage))


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="armada.bots.arena", description=__doc__)
    ap.add_argument("seat_a", help="a seat name, optionally with @style (e.g. beginner@aggressive)")
    ap.add_argument("seat_b", help="a seat name, optionally with @style")
    ap.add_argument("--games", type=int, default=20)
    ap.add_argument("--seed", type=int, default=0)
    ap.add_argument("--scenario", default="core_learn")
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
        r = arena(args.seat_a, args.seat_b, args.games, args.seed, args.scenario, with_=args.with_,
                  without=args.without)
    except (ValueError, RulesetError) as e:
        ap.error(str(e))
    print(f"{r.seats[0]} vs {r.seats[1]}: {r.games} games, wins {r.wins[0]}-{r.wins[1]}, "
          f"{r.seats[0]} win rate {r.wins[0] / r.games:.2f}, mean margin {r.mean_margin_a:+.1f}")
    for i in (0, 1):
        print(f"  {r.seats[i]}: mean destroyed {r.destroyed[i]:.1f}, lost {r.lost[i]:.1f}, "
              f"damage dealt {r.damage_dealt[i]:.1f}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
