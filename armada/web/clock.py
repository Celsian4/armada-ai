"""The move timer's clocks: how much time each person of one game has left in the turn.

A pure model: it never reads the time or waits, and whoever keeps it (the hub) says what time it is with every call.
``now`` is in seconds, from any start, and never goes back.

Each person has a clock, a bot has none. All clocks are full when the game's turn number changes, and only the clock
of the person the game waits for runs, and only while the game is ``running`` (the hub's word: somebody is connected).
A clock that stops keeps what it has. Running out does nothing here: ``left`` just goes below zero, by as much as the
person is late, so the hub can allow its grace.
"""

from __future__ import annotations

from collections.abc import Sequence
from typing import Any

SHOWN_DECIMALS = 1  # the page gets tenths of a second: it shows whole ones


class MoveClock:
    def __init__(self, seconds: int, people: Sequence[bool]) -> None:
        """Full clocks of ``seconds``, none of them running; ``people`` says for each player whether it is a person."""
        self._seconds = seconds
        self._left = [float(seconds) if person else None for person in people]  # when the running one started
        self._turn: int | None = None
        self._running: int | None = None
        self._since = 0.0  # when the running clock started

    @property
    def running(self) -> int | None:
        """The person whose clock runs, or None."""
        return self._running

    def update(self, turn: int, waiting_on: int | None, running: bool, now: float) -> None:
        """How the game stands from ``now`` on: its turn number, the player it waits for (None: nobody) and whether
        time runs at all. The time until now is taken off the clock that was running."""
        self.stop(now)
        if turn != self._turn:
            self._turn = turn
            self._left = [None if left is None else float(self._seconds) for left in self._left]
        if running and waiting_on is not None and self._left[waiting_on] is not None:
            self._running, self._since = waiting_on, now

    def stop(self, now: float) -> None:
        """No clock runs from ``now`` on, until the next ``update``."""
        if self._running is not None:
            self._left[self._running] = self.left(self._running, now)
            self._running = None

    def left(self, player: int, now: float) -> float | None:
        """The seconds ``player`` has left, below zero once they are out of time; None for a bot."""
        left = self._left[player]
        return left - (now - self._since) if left is not None and player == self._running else left

    def to_json(self, now: float) -> dict[str, Any]:
        """The clocks as the page shows them: the full time in ``seconds``, what each player has ``left`` (never below
        zero; None for a bot) and the player whose clock is ``running`` (None: none is)."""
        left = [self.left(player, now) for player in range(len(self._left))]
        shown = [None if value is None else max(0.0, round(value, SHOWN_DECIMALS)) for value in left]
        return {"seconds": self._seconds, "left": shown, "running": self._running}
