"""ship_phase.standard: players alternate activating ships or passing (spec 8.1; RRG Ship Phase, Pass Tokens)."""

from __future__ import annotations

from collections.abc import Hashable
from dataclasses import dataclass
from typing import TYPE_CHECKING

from armada.engine.steps import Decision, Option, RunResult, Step
from armada.rules import registry
from armada.rules.flow import enter
from armada.rules.windows import OpenMoment

if TYPE_CHECKING:
    from armada.engine.game import EngineContext
    from armada.engine.state import GameState, ShipState

PHASE = "ship"
ACTIVATE_SHIP = registry.decision_kind("activate_ship")
PASS: Hashable = ("pass",)


def _unactivated(g: GameState, player: int) -> list[ShipState]:
    return sorted((s for s in g.ships if s.owner == player and not s.activated and not s.destroyed),
                  key=lambda s: s.uid)


def may_spend_pass_token(g: GameState, player: int) -> bool:
    """Whether ``player`` may pass voluntarily by spending a pass token (RRG Pass Tokens, spec 8.1).

    The player needs a token, an unactivated ship (with none the pass is forced and free), and must not
    have passed with a token on their previous turn this Ship Phase. The first player must have
    activated a ship and have fewer unactivated ships than the second player; the second player must not
    have more unactivated ships than the first.
    """
    p = g.players[player]
    mine, theirs = len(_unactivated(g, player)), len(_unactivated(g, 1 - player))
    if p.pass_tokens <= 0 or p.passed_with_token_last_turn or mine == 0:
        return False
    if player == g.first_player:
        return any(s.owner == player and s.activated for s in g.ships) and mine < theirs
    return mine <= theirs


@dataclass(frozen=True)
class EndTurn(Step):
    """The turn passes to the other player."""

    def run(self, g: GameState, ctx: EngineContext) -> RunResult:
        g.turn_player = 1 - g.turn_player
        return None


@dataclass(frozen=True)
class ShipTurn(Step):
    """One turn of the Ship Phase; the phase ends when neither player has an unactivated ship."""

    def run(self, g: GameState, ctx: EngineContext) -> RunResult:
        player = g.turn_player
        ships = _unactivated(g, player)
        if not ships and not _unactivated(g, 1 - player):
            return None
        if not ships:
            # Forced pass: no decision, no token; it is still a turn that is not a pass with a token.
            # Slice-2 hook: effects that prevent activation also force a pass here.
            g.players[player].passed_with_token_last_turn = False
            g.stack.extend([ShipTurn(), EndTurn()])
            return None
        options = tuple(Option((registry.SHIP_OPTION, s.uid), f"activate ship {s.uid}") for s in ships)
        if may_spend_pass_token(g, player):
            options += (Option(PASS, "pass (spend a pass token)"),)
        return Decision(player, ACTIVATE_SHIP, "activate a ship or pass", options)

    def answer(self, g: GameState, ctx: EngineContext, payload: Hashable) -> None:
        p = g.players[g.turn_player]
        if payload == PASS:
            p.pass_tokens -= 1  # spent: discarded
            p.passed_with_token_last_turn = True
            g.stack.extend([ShipTurn(), EndTurn()])
            return
        p.passed_with_token_last_turn = False
        _, uid = payload  # type: ignore[misc]
        g.stack.extend([ShipTurn(), EndTurn(), enter(ctx, "end"), enter(ctx, "activation", ship=uid)])


@dataclass(frozen=True)
class ShipPhase(Step):
    def run(self, g: GameState, ctx: EngineContext) -> RunResult:
        g.phase = PHASE
        for p in g.players:
            p.passed_with_token_last_turn = False
        g.turn_player = g.first_player
        g.stack.extend([ShipTurn(), OpenMoment("ship_phase.start", (("round", g.round),))])
        return None


@registry.flow_module("ship_phase.standard")
def _module(ctx: EngineContext) -> registry.FlowModule:
    return registry.FlowModule("ship_phase.standard", begin=ShipPhase, phase=PHASE)
