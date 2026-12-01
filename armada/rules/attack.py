"""The attack state blocks touch, dice rolling and damage helpers the attack flow reuses.

The current attack lives in ``g.bindings["attack"]`` as a frozen ``AttackState``, replaced on change.
"""

from __future__ import annotations

from collections.abc import Callable, Hashable
from dataclasses import dataclass, replace
from functools import partial
from random import Random
from typing import TYPE_CHECKING

from armada.engine.deck import draw_card, refill
from armada.engine.steps import Chance, RunResult, Step
from armada.rules.conditions import _ship

if TYPE_CHECKING:
    from armada.engine.game import EngineContext
    from armada.engine.state import GameState, ShipState
    from armada.rulesets.data import DiceSpec

Bindings = tuple[tuple[str, Hashable], ...]
ROLL_DIE = "roll_die"  # chance kind
ATTACK = "attack"  # g.bindings key of the current AttackState


# ---- attack state ----

@dataclass(frozen=True)
class AttackState:
    attacker: int
    defender: int
    attacking_zone: str
    defending_zone: str
    range: str
    obstructed: bool
    pool: tuple[tuple[str, str], ...]  # (color, face)
    locked: tuple[int, ...]  # pool indexes that may not be modified
    spent_types: tuple[str, ...]
    damage: int | None
    redirects: tuple[tuple[str, int], ...]  # (hull zone, damage suffered on its shields)
    # (moment, entry_id, seq, bindings): steps ``at`` deferred to a later moment, with the names saved so far
    deferred: tuple[tuple[str, str, str, Bindings], ...]


def attack_state(g: GameState) -> AttackState:
    a = g.bindings.get(ATTACK)
    if a is None:
        raise ValueError("no attack in progress")
    return a


def set_attack(g: GameState, a: AttackState) -> None:
    g.bindings[ATTACK] = a


# ---- damage helpers (the attack flow reuses these) ----
# They change state now and return the steps still to run, in order (as ``Outcome.steps``): when the
# damage deck runs out mid-deal, a reshuffle, then the rest of the deal. The caller pushes them.

def deal_cards(g: GameState, ship: ShipState, count: int, faceup: bool) -> tuple[Step, ...]:
    """Deal ``count`` cards from the top of the ship owner's damage deck, reshuffling first if it runs out."""
    i = g.deck_of_player[ship.owner]
    for dealt in range(count):
        if not g.decks[i].draw:
            return (refill(g, i), DealCards(ship.uid, count - dealt, faceup))
        (ship.faceup if faceup else ship.facedown).append(draw_card(g, i))
    return ()


@dataclass(frozen=True)
class DealCards(Step):
    """The rest of a deal that waited for a reshuffle."""

    ship: int  # uid
    count: int
    faceup: bool

    def run(self, g: GameState, ctx: EngineContext) -> RunResult:
        g.stack.extend(reversed(deal_cards(g, _ship(g, self.ship), self.count, self.faceup)))
        return None


def apply_damage(g: GameState, ship: ShipState, zone: str, amount: int) -> tuple[Step, ...]:
    """``amount`` damage on ``zone``: shields there first, then face-down damage cards. No destruction check."""
    taken = min(ship.shields[zone], amount)
    ship.shields[zone] -= taken
    return deal_cards(g, ship, amount - taken, faceup=False)


# ---- dice ----

def _roll(faces: tuple[str, ...], g: GameState, rng: Random) -> str:
    return rng.choice(faces)


def dice_samplers(dice: DiceSpec) -> dict[str, Callable[..., Hashable]]:
    """Samplers ``"die:<color>"`` for EngineContext.samplers: a face drawn from the die's expanded faces."""
    return {f"die:{color}": partial(_roll, spec.faces) for color, spec in dice.dice.items()}


@dataclass(frozen=True)
class RollDie(Step):
    """Roll one die of ``color`` into the pool: appended, or replacing the die at ``index``."""

    color: str
    index: int | None = None

    def run(self, g: GameState, ctx: EngineContext) -> RunResult:
        faces = tuple(sorted(set(ctx.ruleset.dice.dice[self.color].faces)))
        return Chance(ROLL_DIE, faces, f"die:{self.color}")

    def answer(self, g: GameState, ctx: EngineContext, payload: Hashable) -> None:
        a = attack_state(g)
        die = (self.color, payload)
        pool = a.pool + (die,) if self.index is None else a.pool[:self.index] + (die,) + a.pool[self.index + 1:]
        set_attack(g, replace(a, pool=pool))
