"""A human at the terminal: prints a short view of the game and the numbered options."""

from __future__ import annotations

from collections.abc import Callable, Hashable

from armada.engine.observation import Observation, ShipView
from armada.engine.steps import Decision

RECENT_EVENTS = 5


class TerminalSeat:
    def __init__(self, input_fn: Callable[[str], str] = input, print_fn: Callable[..., None] = print) -> None:
        self.input_fn = input_fn
        self.print_fn = print_fn

    def _ship(self, v: ShipView, own: bool) -> str:
        shields = "/".join(str(n) for _, n in v.shields)
        dials = ",".join(v.dials) if own and v.dials is not None else str(v.dial_count)
        state = " DESTROYED" if v.destroyed else ""
        return (f"  ship {v.uid} {v.card_id}: speed {v.speed}, shields {shields}, "
                f"damage {len(v.faceup) + v.facedown_count}, dials {dials}{state}")

    def summary(self, obs: Observation) -> list[str]:
        lines = [f"Round {obs.round}, {obs.phase} phase. You are player {obs.player}."]
        lines.append("Your ships:")
        lines += [self._ship(v, True) for v in obs.ships if v.owner == obs.player]
        lines.append("Opponent ships:")
        lines += [self._ship(v, False) for v in obs.ships if v.owner != obs.player]
        if obs.events:
            lines.append("Recent events:")
            lines += [f"  {e.kind} {e.data}" for e in obs.events[-RECENT_EVENTS:]]
        return lines

    def choose(self, obs: Observation, decision: Decision) -> Hashable:
        for line in self.summary(obs):
            self.print_fn(line)
        self.print_fn(decision.prompt)
        for i, o in enumerate(decision.options, 1):
            self.print_fn(f"  {i}. {o.label}")
        while True:
            text = self.input_fn(f"Choose 1-{len(decision.options)}: ").strip()
            if text.isdigit() and 1 <= int(text) <= len(decision.options):
                return decision.options[int(text) - 1].payload
            self.print_fn(f"Not a choice: {text!r}")
