"""activation.ship: reveal a dial, attack, maneuver, then end the activation; and how commands resolve (spec 8.2).

A ship's activation opens activation.start, then activation.before_reveal if it has a dial left, reveals its top
dial (kept, or spent for the matching token; none if an entry discarded it; a ship with raid tokens may first clear
some), opens activation.after_reveal, then enters the attack and maneuver slots, and ends. The attack module owns how
many attacks there are and the hull zone rule; the maneuver module owns movement.

Commands resolve through moment windows. The ``command`` gatherer names the commands the activating ship can
resolve at a moment (its revealed, unspent dial or a held token, not yet resolved this round); each command
entry's step is ``ResolveCommand``, which asks which halves to spend and runs the entry's ``dial``, ``token``
and ``then`` blocks. The status phase empties ``resolved_commands`` each round. A command that the ship has a raid
token of cannot resolve; a command cleared of it can, later in the same activation too.
"""

from __future__ import annotations

from collections.abc import Hashable
from dataclasses import dataclass
from typing import TYPE_CHECKING

from armada.engine.events import Event
from armada.engine.steps import Decision, Option, RunResult, Step
from armada.rules import checks, registry
from armada.rules.blocks import Bindings, RunBlocks, no_reveal, speed_changed
from armada.rules.conditions import _ship, eval_value, is_squadron
from armada.rules.flow import enter
from armada.rules.windows import DONE, OpenMoment

if TYPE_CHECKING:
    from armada.engine.game import EngineContext
    from armada.rules.compiler import EntryTemplate
    from armada.engine.state import GameState, ShipState

COMMAND = registry.entry_kind("command")  # the entry kind of commands
DIAL_OR_TOKEN = registry.decision_kind("dial_or_token")
DISCARD_COMMAND_TOKEN = registry.decision_kind("discard_command_token")
CLEAR_RAID_TOKENS = registry.decision_kind("clear_raid_tokens")
USE_COMMAND = registry.decision_kind("use_command")
DIAL_REVEALED = "dial_revealed"  # event kind
RAID_TOKENS_CLEARED = "raid_tokens_cleared"  # event kind: (ship, the commands of the tokens)
DIAL, TOKEN, BOTH, NOT_NOW = "dial", "token", "both", "not_now"
# Bindings that hold the activating ship at a moment: ``ship`` at activation and maneuver moments,
# ``attacker`` at attack moments.
SHIP_ROLES = ("ship", "attacker")


def _token_cap(g: GameState, ctx: EngineContext, ship: ShipState) -> int:
    """The most command tokens the ship may hold: none if its standing rules say it cannot have any."""
    if not checks.may_gain_command_token(g, ctx, ship):
        return 0
    return eval_value(ctx.ruleset.rules.max_command_tokens, g, ctx, {"ship": ship.uid})


# ---- commands ----

def _halves(ship: ShipState, command: str) -> tuple[str, ...]:
    """The halves of ``command`` the ship can spend now: its revealed dial and/or its token; none while it has a raid
    token of the command."""
    if command in ship.raid_tokens:
        return ()
    return ((DIAL,) if ship.revealed_dial == command else ()) + ((TOKEN,) if command in ship.command_tokens else ())


@registry.entry_gatherer(COMMAND)
def gather_commands(g: GameState, ctx: EngineContext, moment: str, bindings: Bindings) -> tuple:
    """The activating ship's commands that can resolve now, in the ruleset's command order. An attacking
    squadron has none."""
    bound = dict(bindings)
    role = next((r for r in SHIP_ROLES if r in bound), None)
    if role is None or is_squadron(g, bound[role]):
        return ()
    ship = _ship(g, bound[role])
    return tuple((ship.owner, (c, ship.uid)) for c in ctx.ruleset.rules.commands
                 if c not in ship.resolved_commands and _halves(ship, c))


@dataclass(frozen=True)
class ResolveCommand(Step):
    """Ask which halves of ``command`` to spend (or not now); spending resolves it with each half's effect.

    Dial and token together are one resolution with both effects. Not now resolves nothing, so the command
    stays available at a later moment this activation.
    """

    command: str
    ship: int
    bindings: Bindings  # the moment's

    def run(self, g: GameState, ctx: EngineContext) -> RunResult:
        ship = _ship(g, self.ship)
        halves = _halves(ship, self.command)
        if not halves or self.command in ship.resolved_commands:
            return None
        payloads = halves + ((BOTH,) if len(halves) == 2 else ()) + (NOT_NOW,)
        return Decision(ship.owner, USE_COMMAND, self.command, tuple(Option(p, p) for p in payloads),
                        context=self.bindings)

    def answer(self, g: GameState, ctx: EngineContext, payload: Hashable) -> None:
        if payload == NOT_NOW:
            return
        ship = _ship(g, self.ship)
        spent = (DIAL, TOKEN) if payload == BOTH else (payload,)
        if DIAL in spent:
            ship.revealed_dial = None
        if TOKEN in spent:
            ship.command_tokens.remove(self.command)
        ship.resolved_commands.append(self.command)
        entry_id = f"{COMMAND}.{self.command}"
        t = ctx.ruleset.entries[entry_id]
        seqs = [s for s in (*spent, "then") if getattr(t, s)]
        g.stack.append(SpeedChangedSince(self.ship, ship.speed))
        g.stack.extend(reversed([RunBlocks(entry_id, s, 0, self.bindings) for s in seqs]))


@dataclass(frozen=True)
class SpeedChangedSince(Step):
    """After a command resolves: open ``ship.speed_changed`` once if the ship's speed differs from ``before``.

    The halves of one resolution change speed as one change: +1 then +1 is one change, +1 then -1 none.
    """

    ship: int
    before: int

    def run(self, g: GameState, ctx: EngineContext) -> RunResult:
        ship = _ship(g, self.ship)
        if ship.speed != self.before and not ship.destroyed:
            g.stack.extend(reversed(speed_changed(g, ship.uid)))
        return None


@registry.entry_steps(COMMAND)
def command_steps(t: EntryTemplate, key: tuple, bindings: Bindings) -> tuple[Step, ...]:
    """The steps of a gathered command entry (``key`` is ``(command, ship_uid)``)."""
    command, uid = key
    return (ResolveCommand(command, uid, bindings),)


# ---- activation steps ----

@dataclass(frozen=True)
class CapTokens(Step):
    """While the ship holds more command tokens than its cap, its owner discards one."""

    ship: int

    def run(self, g: GameState, ctx: EngineContext) -> RunResult:
        ship = _ship(g, self.ship)
        if len(ship.command_tokens) <= _token_cap(g, ctx, ship):
            return None
        options = tuple(Option(c, c) for c in ctx.ruleset.rules.commands if c in ship.command_tokens)
        return Decision(ship.owner, DISCARD_COMMAND_TOKEN, "discard a command token", options,
                        context=(("ship", ship.uid),))

    def answer(self, g: GameState, ctx: EngineContext, payload: Hashable) -> None:
        _ship(g, self.ship).command_tokens.remove(payload)
        g.stack.append(self)


@dataclass(frozen=True)
class ClearRaidTokens(Step):
    """A ship with raid tokens that has just revealed its dial may discard the dial to be rid of all of them, or command
    tokens, each for the raid token of its command. Asked until it has none left or wants no more."""

    ship: int

    def run(self, g: GameState, ctx: EngineContext) -> RunResult:
        ship = _ship(g, self.ship)
        if not ship.raid_tokens:
            return None
        tokens = [c for c in ctx.ruleset.rules.commands if c in ship.raid_tokens and c in ship.command_tokens]
        options = (Option((DIAL,), "discard the dial: clear all"),
                   *(Option((TOKEN, c), f"discard the {c} token: clear {c}") for c in tokens), Option(DONE, "done"))
        return Decision(ship.owner, CLEAR_RAID_TOKENS, "clear raid tokens", options, context=(("ship", ship.uid),))

    def answer(self, g: GameState, ctx: EngineContext, payload: Hashable) -> None:
        if payload == DONE:
            return
        ship = _ship(g, self.ship)
        half, *command = payload  # type: ignore[misc]
        if half == DIAL:
            ship.revealed_dial = None
            command = [c for c in ctx.ruleset.rules.commands if c in ship.raid_tokens]
        else:
            ship.command_tokens.remove(command[0])
            g.stack.append(self)
        for c in command:
            ship.raid_tokens.remove(c)
        g.events.append(Event(RAID_TOKENS_CLEARED, tuple(range(len(g.players))), (ship.uid, tuple(command))))


@dataclass(frozen=True)
class DialOrToken(Step):
    """Keep the revealed dial, or spend it for its command token (offered only if the ship lacks that token and
    may gain one)."""

    ship: int

    def run(self, g: GameState, ctx: EngineContext) -> RunResult:
        ship = _ship(g, self.ship)
        command = ship.revealed_dial
        if command is None:
            return None
        options = (Option(DIAL, "keep the dial"),)
        if command not in ship.command_tokens and checks.may_gain_command_token(g, ctx, ship):
            options += (Option(TOKEN, f"spend it for a {command} token"),)
        return Decision(ship.owner, DIAL_OR_TOKEN, command, options, context=(("ship", ship.uid),))

    def answer(self, g: GameState, ctx: EngineContext, payload: Hashable) -> None:
        if payload == TOKEN:
            ship = _ship(g, self.ship)
            ship.command_tokens.append(ship.revealed_dial)
            ship.revealed_dial = None
            g.stack.append(CapTokens(self.ship))


@dataclass(frozen=True)
class BeforeReveal(Step):
    """Open ``activation.before_reveal`` if the ship has a dial left to reveal."""

    ship: int

    def run(self, g: GameState, ctx: EngineContext) -> RunResult:
        ship = _ship(g, self.ship)
        if ship.dials and not ship.destroyed:
            g.stack.append(OpenMoment("activation.before_reveal", (("owner", ship.owner), ("ship", ship.uid))))
        return None


@dataclass(frozen=True)
class RevealDial(Step):
    """Reveal the ship's top dial, unless it has none, is destroyed or reveals none this activation."""

    ship: int

    def run(self, g: GameState, ctx: EngineContext) -> RunResult:
        ship = _ship(g, self.ship)
        if not ship.dials or ship.destroyed or g.bindings.get(no_reveal(ship.uid)):
            return None
        ship.revealed_dial = ship.dials.pop(0)
        g.events.append(Event(DIAL_REVEALED, tuple(range(len(g.players))), (ship.uid, ship.revealed_dial)))
        g.stack.extend([DialOrToken(self.ship), ClearRaidTokens(self.ship)])
        return None


@dataclass(frozen=True)
class EndActivation(Step):
    """Discard an unspent dial, mark the ship activated and forget the activation's command points, yaw and
    no-reveal mark.

    A ship destroyed during its activation is not marked: only the activation's points and yaw are forgotten.
    """

    ship: int

    def run(self, g: GameState, ctx: EngineContext) -> RunResult:
        ship = _ship(g, self.ship)
        if not ship.destroyed:
            ship.revealed_dial = None
            ship.activated = True
        for k in [k for k in g.bindings if isinstance(k, tuple) and len(k) == 2
                  and (k[0] == "points" or k in (("added_yaw", ship.uid), no_reveal(ship.uid)))]:
            del g.bindings[k]
        return None


@dataclass(frozen=True)
class ActivateShip(Step):
    ship: int

    def run(self, g: GameState, ctx: EngineContext) -> RunResult:
        bindings = (("owner", _ship(g, self.ship).owner), ("ship", self.ship))
        steps = [
            OpenMoment("activation.start", bindings),
            BeforeReveal(self.ship),
            RevealDial(self.ship),
            OpenMoment("activation.after_reveal", bindings),
            enter(ctx, "attack", ship=self.ship),
            enter(ctx, "maneuver", ship=self.ship),
            EndActivation(self.ship),
        ]
        g.stack.extend(reversed(steps))
        return None


def begin(ship: int) -> Step:
    return ActivateShip(ship)


@registry.flow_module("activation.ship")
def _module(ctx: EngineContext) -> registry.FlowModule:
    return registry.FlowModule("activation.ship", begin=begin)
