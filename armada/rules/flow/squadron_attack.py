"""How a squadron declares an attack (squadrons design 7.4; RRG Attack, Squadron Activation).

``SquadronAttack`` asks for the target, a ship or a squadron, and for a ship then the defending hull zone. What can be
attacked, and with which dice, is in ``armada.rules.flow.attack_targets``. The declared attack takes the steps of any
other (``armada.rules.flow.attack``), at close range, where every die is usable and defense tokens work as they do at
distance 1 and 2.

``CounterAttack`` is a squadron's answer to one that attacked it. It chooses nothing: its target is that squadron.
"""

from __future__ import annotations

from collections.abc import Hashable
from dataclasses import dataclass
from typing import TYPE_CHECKING

from armada.engine.steps import Decision, Option, RunResult, Step
from armada.rules import registry
from armada.rules.attack import COUNTER_ATTACK
from armada.rules.conditions import RANGE_BANDS, _squadron
from armada.rules.flow.attack import ATTACK_TARGET, DEFENDING_ZONE, RANGES, EndAttack, _open_attack, attack_steps
from armada.rules.flow.attack_targets import AttackChoice, squadron_attack_choices, squadron_attack_dice

if TYPE_CHECKING:
    from armada.engine.game import EngineContext
    from armada.engine.state import GameState

RANGE = RANGE_BANDS[0]  # close: the attack range of every attack a squadron makes


def _declare(g: GameState, ctx: EngineContext, uid: int, choice: AttackChoice) -> None:
    dice = squadron_attack_dice(g, ctx, _squadron(g, uid), choice.kind, at_squadron=choice.zone is None)
    _open_attack(g, uid, None, choice.defender, choice.zone, RANGE, choice.obstructed, dice, choice.kind)
    g.stack.extend([EndAttack(), *reversed(attack_steps(choice.obstructed))])


@dataclass(frozen=True)
class SquadronAttack(Step):
    """One attack of a squadron: its target, ships first, then squadrons, each by uid. Nothing if it has none."""

    squadron: int

    def run(self, g: GameState, ctx: EngineContext) -> RunResult:
        choices = squadron_attack_choices(g, ctx, self.squadron)
        if not choices:
            return None
        ships = sorted({c.defender for c in choices if c.zone is not None})
        squadrons = sorted({c.defender for c in choices if c.zone is None})
        options = (*(Option((registry.SHIP_OPTION, u), f"ship {u}") for u in ships),
                   *(Option((registry.SQUADRON_OPTION, u), f"squadron {u}") for u in squadrons))
        return Decision(_squadron(g, self.squadron).owner, ATTACK_TARGET, f"target for squadron {self.squadron}",
                        options, context=(("attacker", self.squadron), ("attacking_zone", None)))

    def answer(self, g: GameState, ctx: EngineContext, payload: Hashable) -> None:
        kind, uid = payload  # type: ignore[misc]
        if kind == registry.SHIP_OPTION:
            g.stack.append(ChooseAttackedZone(self.squadron, uid))
            return
        choices = squadron_attack_choices(g, ctx, self.squadron)
        _declare(g, ctx, self.squadron, next(c for c in choices if c.defender == uid))


@dataclass(frozen=True)
class CounterAttack(Step):
    """The answer of squadron ``own`` to the attack of squadron ``attacker`` that has just ended, obstructed if that one
    was. ``own`` has not been destroyed yet, whatever hull it has left."""

    own: int
    attacker: int
    obstructed: bool

    def run(self, g: GameState, ctx: EngineContext) -> RunResult:
        _declare(g, ctx, self.own, AttackChoice(COUNTER_ATTACK, self.attacker, None, self.obstructed))
        return None


@dataclass(frozen=True)
class ChooseAttackedZone(Step):
    """The hull zone of ship ``defender`` that the squadron attacks."""

    squadron: int
    defender: int

    def _choices(self, g: GameState, ctx: EngineContext) -> list[AttackChoice]:
        return [c for c in squadron_attack_choices(g, ctx, self.squadron) if c.defender == self.defender]

    def run(self, g: GameState, ctx: EngineContext) -> RunResult:
        zones = [c.zone for c in self._choices(g, ctx)]
        return Decision(_squadron(g, self.squadron).owner, DEFENDING_ZONE,
                        f"defending hull zone of ship {self.defender}",
                        tuple(Option((registry.ZONE_OPTION, z), f"{z} ({RANGE})") for z in zones),
                        context=(("attacker", self.squadron), ("attacking_zone", None), ("defender", self.defender),
                                 (RANGES, tuple((z, RANGE) for z in zones))))

    def answer(self, g: GameState, ctx: EngineContext, payload: Hashable) -> None:
        _, zone = payload  # type: ignore[misc]
        _declare(g, ctx, self.squadron, next(c for c in self._choices(g, ctx) if c.zone == zone))
