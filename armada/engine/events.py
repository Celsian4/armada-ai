"""Events: what happened, and who may see it."""

from __future__ import annotations

from dataclasses import dataclass


@dataclass(frozen=True)
class Event:
    kind: str
    visible_to: tuple[int, ...]
    data: tuple
    # What players outside ``visible_to`` see; None means they see nothing.
    redacted: tuple | None = None
