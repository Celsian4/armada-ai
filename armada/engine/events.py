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

    def seen_by(self, player: int) -> Event | None:
        """The event as ``player`` sees it: itself if visible to them; otherwise its redacted form (``data``
        replaced by ``redacted``), or None when they see nothing. A redacted form sees itself the same way."""
        if player in self.visible_to:
            return self
        if self.redacted is None:
            return None
        return Event(self.kind, self.visible_to, self.redacted, self.redacted)
