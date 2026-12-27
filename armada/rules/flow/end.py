"""end.standard: end the game after the last round or when a fleet is destroyed, and score it (spec 8.5; RRG
Winning and Losing)."""

from __future__ import annotations

from dataclasses import dataclass
from typing import TYPE_CHECKING

from armada.engine.steps import RunResult, Step
from armada.rules import registry

if TYPE_CHECKING:
    from armada.engine.game import EngineContext
    from armada.engine.state import GameState

OVER = "over"  # the phase once the game has ended


@dataclass(frozen=True)
class GameResult:
    scores: tuple[int, int]  # by player index
    winner: int
    margin: int  # the score difference; in a ruleset with a margin-of-victory table, the capped, floored MoV
    tournament_points: tuple[int, int] | None = None  # by player index; None without a margin-of-victory table


def end_game(g: GameState) -> None:
    """End the game now: nothing left on the stack, so ``Game.current()`` returns None."""
    g.stack.clear()
    g.phase = OVER


def _fleet_remains(g: GameState, ctx: EngineContext, player: int) -> bool:
    """Whether the player has a ship left that keeps the fleet alive: any ship, or (when the ruleset's scoring says
    flotillas do not hold a fleet) any ship that is not a flotilla. Squadrons never do."""
    hold = ctx.ruleset.scoring.flotillas_hold_fleet
    return any(s.owner == player and not s.destroyed and (hold or not ctx.cards[s.card_id].flotilla) for s in g.ships)


def check_fleets(g: GameState, ctx: EngineContext) -> bool:
    """End the game if a player's fleet is destroyed (``_fleet_remains``); True if it ended.

    Call it right after anything destroys a ship. When it returns True, the stack is empty: the caller
    must push nothing more and return None.
    """
    for player in range(len(g.players)):
        if not _fleet_remains(g, ctx, player):
            end_game(g)
            return True
    return False


@dataclass(frozen=True)
class CheckFleets(Step):
    def run(self, g: GameState, ctx: EngineContext) -> RunResult:
        check_fleets(g, ctx)
        return None


@dataclass(frozen=True)
class EndGame(Step):
    def run(self, g: GameState, ctx: EngineContext) -> RunResult:
        end_game(g)
        return None


def begin(last_round: bool = False) -> Step:
    """After the last round, end the game; otherwise check whether a fleet is destroyed."""
    return EndGame() if last_round else CheckFleets()


def _tie_winner(g: GameState, rule: str) -> int:
    if rule == "first_player":
        return g.first_player
    if rule == "second_player":
        return 1 - g.first_player
    raise ValueError(f"unknown tie_winner {rule!r}")


def _tournament_points(spec, winner: int, margin: int) -> tuple[int, int]:
    for low, high, winner_tp, loser_tp in spec.mov_table:
        if low <= margin <= high:
            return (winner_tp, loser_tp) if winner == 0 else (loser_tp, winner_tp)
    raise ValueError(f"margin of victory {margin} is in no row of the ruleset's table")


def result(g: GameState, ctx: EngineContext) -> GameResult:
    """Each player scores the fleet points of destroyed enemy ships and squadrons; the margin is the difference in
    scores.

    When one fleet is destroyed and the other is not, the player whose fleet remains wins (RRG Winning and
    Losing). Otherwise (after the last round, or both fleets destroyed at once) the higher score wins, and a
    tie goes to the player the ruleset's scoring names. A ruleset may also floor the score against a destroyed
    fleet, send mutual destruction to a named player with margin 0, and cap and floor the margin and turn it
    into tournament points (see ``ScoringSpec``).
    """
    spec = ctx.ruleset.scoring
    lost = ([(s.owner, ctx.cards[s.card_id].points) for s in g.ships if s.destroyed]
            + [(s.owner, ctx.squadron_cards[s.card_id].points) for s in g.squadrons if s.destroyed])
    score = [sum(points for owner, points in lost if owner != p) for p in (0, 1)]
    remaining = [_fleet_remains(g, ctx, p) for p in (0, 1)]
    if spec.fleet_wipe_floor is not None:
        for p in (0, 1):
            if not remaining[1 - p]:
                score[p] = max(score[p], spec.fleet_wipe_floor)
    a, b = score
    mutual = spec.mutual_destruction_winner is not None and not remaining[0] and not remaining[1]
    if mutual:
        winner = _tie_winner(g, spec.mutual_destruction_winner)
    elif remaining[0] != remaining[1]:
        winner = 0 if remaining[0] else 1
    else:
        winner = 0 if a > b else 1 if b > a else _tie_winner(g, spec.tie_winner)
    margin = 0 if mutual else abs(a - b)
    if spec.mov_cap is not None:
        margin = min(margin, spec.mov_cap)
    margin = max(margin, spec.mov_floor)
    points = _tournament_points(spec, winner, margin) if spec.mov_table else None
    return GameResult((a, b), winner, margin, points)


@registry.flow_module("end.standard")
def _module(ctx: EngineContext) -> registry.FlowModule:
    return registry.FlowModule("end.standard", begin=begin)
