"""A human at the terminal: prints a short view of the game and the numbered options.

With squadrons the view lists them too, and a decision that asks for a spot (``Decision.open``) also takes one typed as
``x y``, in millimetres; one the rules refuse is asked again with the reason.
"""

from __future__ import annotations

from collections.abc import Callable, Hashable
from typing import Any

from armada.engine.game import EngineContext
from armada.engine.observation import Observation, ShipView
from armada.engine.steps import Decision
from armada.rules.spots import Spot, spot_payload
from armada.view.scene import squadron_rows
from armada.view.spots import SPOT_REFUSALS, why_refused

RECENT_EVENTS = 5


def _typed_spot(text: str) -> Spot | None:
    """The two numbers of ``x y`` (also ``x, y`` and ``(x, y)``, as the options are written), or None."""
    parts = text.strip("()").replace(",", " ").split()
    try:
        x, y = map(float, parts)
    except ValueError:  # not two, or not numbers
        return None
    return x, y


class TerminalSeat:
    def __init__(self, input_fn: Callable[[str], str] = input, print_fn: Callable[..., None] = print) -> None:
        self.input_fn = input_fn
        self.print_fn = print_fn
        self.ctx: EngineContext | None = None  # only a game with squadrons needs it

    def begin_game(self, ctx: EngineContext, player: int) -> None:
        self.ctx = ctx

    def _ship(self, v: ShipView, own: bool) -> str:
        shields = "/".join(str(n) for _, n in v.shields)
        dials = ",".join(v.dials) if own and v.dials is not None else str(v.dial_count)
        state = " DESTROYED" if v.destroyed else ""
        return (f"  ship {v.uid} {v.card_id}: speed {v.speed}, shields {shields}, "
                f"damage {len(v.faceup) + v.facedown_count}, dials {dials}{state}")

    def _squadron(self, row: dict[str, Any]) -> str:
        """A squadron, from its row of the scene (``squadron_rows``)."""
        x, y = row["centre"]
        tokens = ", ".join(f"{token} ({state})" for token, state in row["tokens"])
        engaged = ", ".join(map(str, row["engaged"]))
        parts = [f"hull {row['hull']} of {row['max_hull']}", f"at ({x:.0f}, {y:.0f})",
                 f"tokens {tokens}" if tokens else "", "activated" if row["activated"] else "",
                 f"engaged with {engaged}" if engaged else ""]
        state = " DESTROYED" if row["destroyed"] else ""
        return f"  squadron {row['uid']} {row['card_id']}: {', '.join(filter(None, parts))}{state}"

    def summary(self, obs: Observation) -> list[str]:
        lines = [f"Round {obs.round}, {obs.phase} phase. You are player {obs.player}."]
        lines.append("Your ships:")
        lines += [self._ship(v, True) for v in obs.ships if v.owner == obs.player]
        lines.append("Opponent ships:")
        lines += [self._ship(v, False) for v in obs.ships if v.owner != obs.player]
        if obs.squadrons:
            assert self.ctx is not None, "begin_game comes before the first decision"
            rows = squadron_rows(obs, self.ctx)
            lines.append("Your squadrons:")
            lines += [self._squadron(r) for r in rows if r["owner"] == obs.player]
            lines.append("Opponent squadrons:")
            lines += [self._squadron(r) for r in rows if r["owner"] != obs.player]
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
        ask = f"Choose 1-{len(decision.options)}{', or type x y for another spot' if decision.open else ''}: "
        while True:
            text = self.input_fn(ask).strip()
            if text.isdigit() and 1 <= int(text) <= len(decision.options):
                return decision.options[int(text) - 1].payload
            typed = _typed_spot(text) if decision.open else None
            if typed is None:
                self.print_fn(f"Not a choice: {text!r}")
                continue
            assert self.ctx is not None, "begin_game comes before the first decision"
            reason = why_refused(obs, self.ctx, spot_payload(typed))
            if reason is None:
                return spot_payload(typed)
            self.print_fn(SPOT_REFUSALS[reason])
