"""The attack state blocks touch, dice rolling and the damage card helpers the damage flow reuses.

The current attack lives in ``g.bindings["attack"]`` as a frozen ``AttackState``, replaced on change.
"""

from __future__ import annotations

from collections.abc import Callable, Hashable
from dataclasses import dataclass, replace
from functools import partial
from random import Random
from typing import TYPE_CHECKING

from armada.engine.deck import draw_card, refill
from armada.engine.events import Event
from armada.engine.steps import Chance, RunResult, Step
from armada.rules.conditions import _ship
from armada.rules.windows import OpenMoment

if TYPE_CHECKING:
    from armada.engine.game import EngineContext
    from armada.engine.state import GameState, ShipState
    from armada.rulesets.data import DiceSpec

Bindings = tuple[tuple[str, Hashable], ...]
ROLL_DIE = "roll_die"  # chance kind
ROLL = "roll"  # chance kind, and the key of its sampler: the whole attack pool rolled at once
ATTACK = "attack"  # g.bindings key of the current AttackState
DAMAGE_CARD_DEALT = "damage_card_dealt"  # event kind
FACEUP, FACEDOWN = "faceup", "facedown"
# Attack kinds (``AttackState.kind``; the ruleset's ``attack_kinds``).
SHIP_ATTACK, SALVO_ATTACK, COUNTER_ATTACK = "ship", "salvo", "counter"
DEALT_FACEUP = "damage_card.dealt_faceup"  # moment: a card was just dealt face up (binds ship, owner, card)


# ---- attack state ----

@dataclass(frozen=True)
class AttackState:
    attacker: int
    defender: int
    attacking_zone: str | None  # None on a squadron's side: it attacks and defends all round
    defending_zone: str | None
    range: str
    obstructed: bool
    pool: tuple[tuple[str, str], ...]  # (color, face)
    locked: tuple[int, ...]  # pool indexes that may not be modified
    spent_types: tuple[str, ...]
    damage: int | None
    redirects: tuple[tuple[str, int], ...]  # (hull zone, damage suffered on its shields)
    # (moment, entry_id, seq, bindings): steps ``at`` deferred to a later moment, with the names saved so far
    deferred: tuple[tuple[str, str, str, Bindings], ...]
    spent_dice: tuple[int, ...] = ()  # pool indexes of dice spent (accuracy): no longer choosable or counted
    locked_tokens: tuple[int, ...] = ()  # defender token indexes that cannot be spent this attack (accuracy)
    spent_tokens: tuple[int, ...] = ()  # defender token indexes spent this attack, in order
    critical: str | None = None  # the critical effect the attacker resolves, if any
    to_roll: tuple[str, ...] = ()  # the dice gathered to roll, one color each (dice may be removed before the roll)
    prevented_criticals: tuple[str, ...] = ()  # critical effects the attacker cannot resolve in this attack
    kind: str = SHIP_ATTACK
    salvo: bool = False  # the defender performs a salvo attack once this attack has ended
    salvo_battery: str | None = None  # ... with the battery of this hull zone
    counter: bool = False  # the defender, a squadron, attacks the attacker once this attack has ended


def remove_die_to_roll(a: AttackState, color: str) -> AttackState:
    """``a`` with one die of ``color`` removed from the dice still to roll."""
    i = a.to_roll.index(color)
    return replace(a, to_roll=a.to_roll[:i] + a.to_roll[i + 1:])


def attack_state(g: GameState) -> AttackState:
    a = g.bindings.get(ATTACK)
    if a is None:
        raise ValueError("no attack in progress")
    return a


def set_attack(g: GameState, a: AttackState) -> None:
    g.bindings[ATTACK] = a


def pool_icons(ctx: EngineContext, a: AttackState, icon: str) -> list[int]:
    """Pool indexes of unspent dice showing ``icon``, once per icon."""
    icons = ctx.ruleset.dice.icons
    return [i for i, (_, face) in enumerate(a.pool) if i not in a.spent_dice for _ in range(icons[face][icon])]


# ---- damage card helpers (the damage flow, armada.rules.flow.damage, builds on these) ----
# They change state now and return the steps still to run, in order (as ``Outcome.steps``): when the
# damage deck runs out mid-deal, a reshuffle, then the rest of the deal; after a face-up card, its moment, then
# the rest of the deal. The caller pushes them.

def deal_cards(g: GameState, ship: ShipState, count: int, faceup: bool) -> tuple[Step, ...]:
    """Deal ``count`` cards from the top of the ship owner's damage deck, reshuffling first if it runs out.

    Each card logs a ``DAMAGE_CARD_DEALT`` event: a face-up card is public; a face-down card is visible to no
    one, everyone (its owner too) seeing only that the ship was dealt a face-down card. Right after a face-up
    card is placed, the ``DEALT_FACEUP`` moment opens for it, before the rest of the deal.
    """
    if ship.destroyed:  # a card dealt to a ship that is already destroyed does nothing
        return ()
    i = g.deck_of_player[ship.owner]
    everyone = tuple(range(len(g.players)))
    for dealt in range(count):
        if not g.decks[i].draw:
            return (refill(g, i), DealCards(ship.uid, count - dealt, faceup))
        card = draw_card(g, i)
        if faceup:
            ship.faceup.append(card)
            g.events.append(Event(DAMAGE_CARD_DEALT, everyone, (ship.uid, FACEUP, card)))
            window = OpenMoment(DEALT_FACEUP, (("card", len(ship.faceup) - 1), ("owner", ship.owner),
                                               ("ship", ship.uid)))
            rest = count - dealt - 1
            return (window,) + ((DealCards(ship.uid, rest, faceup),) if rest else ())
        ship.facedown.append(card)
        g.events.append(Event(DAMAGE_CARD_DEALT, (), (ship.uid, FACEDOWN, card), (ship.uid, FACEDOWN)))
    return ()


@dataclass(frozen=True)
class DealCards(Step):
    """The rest of a deal that waited for a reshuffle or for a face-up card's moment."""

    ship: int  # uid
    count: int
    faceup: bool

    def run(self, g: GameState, ctx: EngineContext) -> RunResult:
        g.stack.extend(reversed(deal_cards(g, _ship(g, self.ship), self.count, self.faceup)))
        return None


# ---- dice ----

def _roll(faces: tuple[str, ...], g: GameState, rng: Random) -> str:
    return rng.choice(faces)


def _roll_pool(faces: dict[str, tuple[str, ...]], g: GameState, rng: Random) -> tuple[str, ...]:
    """Sampler for ``ROLL``: the pending ``RollPool`` (top of the stack) names the dice, rolled in pool order."""
    step = g.stack[-1] if g.stack else None
    if not isinstance(step, RollPool):
        raise ValueError(f"no attack roll is pending (top of stack: {step!r})")
    return tuple(_roll(faces[color], g, rng) for color in step.colors)


def dice_samplers(dice: DiceSpec) -> dict[str, Callable[..., Hashable]]:
    """Samplers for EngineContext.samplers: ``"die:<color>"`` draws a face from the die's expanded faces, and
    ``ROLL`` rolls the pending attack pool."""
    out: dict[str, Callable[..., Hashable]] = {f"die:{c}": partial(_roll, spec.faces) for c, spec in dice.dice.items()}
    out[ROLL] = partial(_roll_pool, {c: spec.faces for c, spec in dice.dice.items()})
    return out


@dataclass(frozen=True)
class RollPool(Step):
    """Roll the attack pool's dice, ``colors`` in pool order, as one chance event; its outcome is their faces."""

    colors: tuple[str, ...]

    def run(self, g: GameState, ctx: EngineContext) -> RunResult:
        attack_state(g)
        return Chance(ROLL, None, ROLL)

    def validate(self, g: GameState, ctx: EngineContext, payload: Hashable) -> None:
        dice = ctx.ruleset.dice.dice
        if (not isinstance(payload, tuple) or len(payload) != len(self.colors)
                or any(f not in dice[c].faces for c, f in zip(self.colors, payload))):
            raise ValueError(f"roll outcome {payload!r} is not a face of each of {self.colors}")

    def answer(self, g: GameState, ctx: EngineContext, payload: Hashable) -> None:
        self.validate(g, ctx, payload)
        set_attack(g, replace(attack_state(g), pool=tuple(zip(self.colors, payload))))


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
