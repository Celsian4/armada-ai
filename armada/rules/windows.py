"""Moment windows: gather the entries that apply at a moment, resolve and offer them (spec 12.1)."""

from __future__ import annotations

from collections.abc import Hashable
from dataclasses import dataclass, replace
from typing import TYPE_CHECKING

from armada.engine.steps import Decision, Option, RunResult, Step
from armada.rules import registry

if TYPE_CHECKING:
    from armada.engine.game import EngineContext
    from armada.engine.state import GameState

USE_EFFECT = registry.decision_kind("use_effect")
DONE: Hashable = ("done",)


@dataclass(frozen=True)
class MomentEntry:
    """One compiled entry that applies at a moment; ``ctx.entries_for`` returns these."""

    key: Hashable
    owner: int
    optional: bool
    limit: str | None  # such as "once_per_attack"; flow clears it with clear_limit
    label: str
    steps: tuple[Step, ...]


def _used_key(limit: str, key: Hashable) -> tuple:
    return ("used", limit, key)


def clear_limit(g: GameState, limit: str) -> None:
    """Forget every use recorded under ``limit``, such as at the end of an attack."""
    for k in [k for k in g.bindings if isinstance(k, tuple) and len(k) == 3 and k[:2] == ("used", limit)]:
        del g.bindings[k]


@dataclass(frozen=True)
class OpenMoment(Step):
    """Resolve mandatory entries (first player first), then offer optional ones until done.

    Progress lives in the step's own fields: each time an entry resolves, an updated copy of the
    window is pushed beneath the entry's steps, so those steps resolve before the window goes on.
    """

    moment: str
    bindings: tuple[tuple[str, Hashable], ...]
    done: tuple[Hashable, ...] = ()  # entry keys already resolved in this window
    finished: tuple[int, ...] = ()  # players who chose "done"

    def _available(self, g: GameState, ctx: EngineContext) -> list[MomentEntry]:
        registry.check_bindings(self.moment, self.bindings)
        entries = ctx.entries_for(g, ctx, self.moment, self.bindings)
        first = g.first_player
        avail = [
            e for e in entries
            if e.key not in self.done and not (e.limit is not None and _used_key(e.limit, e.key) in g.bindings)
        ]
        # Stable sort: first player's entries before the other's, canonical order within a player.
        return sorted(avail, key=lambda e: e.owner != first)

    def _offer(self, g: GameState, ctx: EngineContext) -> tuple[MomentEntry | None, tuple[MomentEntry, ...]]:
        """Either a mandatory entry to resolve now, or the optional entries to offer (one owner's)."""
        avail = self._available(g, ctx)
        for e in avail:
            if not e.optional:
                return e, ()
        for e in avail:
            if e.owner not in self.finished:
                return None, tuple(o for o in avail if o.owner == e.owner)
        return None, ()

    def _resolve(self, g: GameState, e: MomentEntry) -> None:
        if e.limit is not None:
            g.bindings[_used_key(e.limit, e.key)] = True
        g.stack.append(replace(self, done=self.done + (e.key,)))
        g.stack.extend(reversed(e.steps))

    def run(self, g: GameState, ctx: EngineContext) -> RunResult:
        mandatory, offers = self._offer(g, ctx)
        if mandatory is not None:
            self._resolve(g, mandatory)
            return None
        if not offers:
            return None
        options = tuple(Option(e.key, e.label) for e in offers) + (Option(DONE, "done"),)
        return Decision(offers[0].owner, USE_EFFECT, self.moment, options, context=self.bindings)

    def answer(self, g: GameState, ctx: EngineContext, payload: Hashable) -> None:
        _, offers = self._offer(g, ctx)
        if payload == DONE:
            g.stack.append(replace(self, finished=self.finished + (offers[0].owner,)))
            return
        chosen = next(e for e in offers if e.key == payload)
        self._resolve(g, chosen)
