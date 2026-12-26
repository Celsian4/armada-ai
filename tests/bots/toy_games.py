"""Tiny two-player games implementing ``SearchGame``, for testing the search core without the engine.

Scores are given in ``unit`` points so a test can pass the profile's ``reward_scale`` and keep rewards in -1..1.
"""

from __future__ import annotations

import random
from collections.abc import Hashable

from armada.engine.steps import Chance, Decision, Option


def _decision(player: int, kind: str, payloads: tuple[Hashable, ...], hidden: bool = False) -> Decision:
    return Decision(player, kind, kind, tuple(Option(p, str(p)) for p in payloads), hidden_from_opponent=hidden)


class _Toy:
    """Shared plumbing: a list of moves made so far, a ``unit`` for scores, no rounds unless overridden."""

    def __init__(self, unit: float) -> None:
        self.unit = unit
        self.moves: list[Hashable] = []

    def clone(self):
        c = object.__new__(type(self))
        c.__dict__ = {k: list(v) if isinstance(v, list) else v for k, v in self.__dict__.items()}
        return c

    def apply(self, payload: Hashable) -> None:
        d = self.pending()
        if not isinstance(d, Decision) or payload not in {o.payload for o in d.options}:
            raise ValueError(f"illegal move {payload!r} at {d!r}")
        self.moves.append(payload)

    def resolve_chance(self) -> None:
        raise AssertionError("no chance here")

    def round(self) -> int:
        return 0


class TrapGame(_Toy):
    """Player 0 picks ``a`` or ``b``; player 1 replies ``x`` or ``y``. ``a`` wins 1 unless met by ``x`` (-1); ``b`` wins
    0.5 regardless. The safe root choice is ``b``."""

    def pending(self) -> Decision | None:
        if not self.moves:
            return _decision(0, "first", ("a", "b"))
        if len(self.moves) == 1:
            return _decision(1, "reply", ("x", "y"))
        return None

    def scores(self) -> tuple[float, float]:
        first, reply = self.moves
        if first == "b":
            return (self.unit / 2, 0.0)
        return (0.0, self.unit) if reply == "x" else (self.unit, 0.0)


class HiddenGuessGame(_Toy):
    """Player 1 holds a secret ``h0``/``h1``; player 0 guesses ``g0``/``g1`` and wins 1 on a match, loses 1 otherwise.

    With ``secret`` given, the secret pick has already happened (the determinizer sampled it) and the game starts at
    player 0's guess. With ``secret=None``, player 0 first makes a one-option ``open`` move, then player 1 picks the
    secret as a hidden decision, then player 0 guesses: the search sees the hidden pick inside its trees.
    """

    def __init__(self, secret: str | None, unit: float = 1.0) -> None:
        super().__init__(unit)
        self.secret = secret
        if secret is None:
            self.script = ("open", "pick", "guess")
        else:
            self.script = ("guess",)

    def pending(self) -> Decision | None:
        if len(self.moves) == len(self.script):
            return None
        step = self.script[len(self.moves)]
        if step == "open":
            return _decision(0, "open", ("open",))
        if step == "pick":
            return _decision(1, "pick", ("h0", "h1"), hidden=True)
        return _decision(0, "guess", ("g0", "g1"))

    def apply(self, payload: Hashable) -> None:
        if self.script[len(self.moves)] == "pick":
            self.secret = payload
        super().apply(payload)

    def scores(self) -> tuple[float, float]:
        win = self.moves[-1][1:] == self.secret[1:]
        return (self.unit, 0.0) if win else (0.0, self.unit)


class ShrinkingOptionsGame(_Toy):
    """Player 0 picks ``a``, ``b`` or (only when ``with_c``) ``c``; ``c`` is best, ``a`` worst. Applying an option that
    is not legal in this game raises."""

    def __init__(self, with_c: bool, unit: float = 1.0) -> None:
        super().__init__(unit)
        self.with_c = with_c

    def pending(self) -> Decision | None:
        if self.moves:
            return None
        return _decision(0, "pick", ("a", "b", "c") if self.with_c else ("a", "b"))

    def scores(self) -> tuple[float, float]:
        won = {"a": 0.0, "b": self.unit / 2, "c": self.unit}[self.moves[0]]
        return (won, 0.0)


class ImmediateEndGame(_Toy):
    """Player 0 makes one choice, then the game is over at a draw."""

    def pending(self) -> Decision | None:
        return None if self.moves else _decision(0, "only", ("p", "q"))

    def scores(self) -> tuple[float, float]:
        return (0.0, 0.0)


class ManyOptionsGame(_Toy):
    """Player 0 picks one of the options 0 to ``n - 1``, then the game is over. ``best`` wins 1, all others nothing."""

    def __init__(self, n: int, best: int | None = None, unit: float = 1.0) -> None:
        super().__init__(unit)
        self.n = n
        self.best = best

    def pending(self) -> Decision | None:
        return None if self.moves else _decision(0, "pick", tuple(range(self.n)))

    def scores(self) -> tuple[float, float]:
        return (self.unit if self.moves[0] == self.best else 0.0, 0.0)


class CoinGame(_Toy):
    """Player 0 picks ``bet`` or ``safe``. A bet is followed by a coin flip from the game's own generator: heads (with
    probability ``p_heads``) wins 1, tails loses 1. ``safe`` scores nothing."""

    def __init__(self, seed: int, p_heads: float, unit: float = 1.0) -> None:
        super().__init__(unit)
        self.rng = random.Random(seed)
        self.p_heads = p_heads
        self.coin: str | None = None

    def clone(self):
        c = super().clone()
        c.rng = random.Random()
        c.rng.setstate(self.rng.getstate())
        return c

    def pending(self) -> Decision | Chance | None:
        if not self.moves:
            return _decision(0, "pick", ("bet", "safe"))
        if self.moves[0] == "bet" and self.coin is None:
            return Chance("coin", ("heads", "tails"), "coin")
        return None

    def resolve_chance(self) -> None:
        self.coin = "heads" if self.rng.random() < self.p_heads else "tails"

    def scores(self) -> tuple[float, float]:
        if self.moves[0] == "safe":
            return (0.0, 0.0)
        return (self.unit, 0.0) if self.coin == "heads" else (0.0, self.unit)


class RoundsGame(_Toy):
    """Player 0 picks ``a`` or ``b`` once per round for ``rounds`` rounds, then the game is over at a draw."""

    def __init__(self, rounds: int, unit: float = 1.0) -> None:
        super().__init__(unit)
        self.rounds = rounds

    def round(self) -> int:
        return len(self.moves)

    def pending(self) -> Decision | None:
        return None if len(self.moves) == self.rounds else _decision(0, "turn", ("a", "b"))

    def scores(self) -> tuple[float, float]:
        return (0.0, 0.0)


class SwitchGame(_Toy):
    """Player 0 makes a one-option ``go`` move; then, depending on the (hidden, determinized) ``opponent_decides``,
    either player 0 or player 1 picks 0, 1 or 2 in full view. The payloads overlap across the two deciders: player 0
    scores its own pick, player 1's pick costs player 0 as much."""

    def __init__(self, opponent_decides: bool, unit: float = 1.0) -> None:
        super().__init__(unit)
        self.opponent_decides = opponent_decides

    def pending(self) -> Decision | None:
        if not self.moves:
            return _decision(0, "go", ("go",))
        if len(self.moves) == 1:
            decider = 1 if self.opponent_decides else 0
            return Decision(decider, "pick", "pick", tuple(Option(i, str(i)) for i in range(3)))
        return None

    def scores(self) -> tuple[float, float]:
        points = self.moves[1] * self.unit / 2
        return (0.0, points) if self.opponent_decides else (points, 0.0)


class TradeGame(_Toy):
    """Player ``decider`` picks ``trade`` (both sides earn 2) or ``hold`` (neither earns). With ``decider`` 1, player 0
    first makes a one-option ``go`` move. The score difference is 0 either way: only a player's aggression decides."""

    def __init__(self, decider: int = 0, unit: float = 1.0) -> None:
        super().__init__(unit)
        self.decider = decider

    def pending(self) -> Decision | None:
        script = ("go", "trade") if self.decider else ("trade",)
        if len(self.moves) == len(script):
            return None
        if script[len(self.moves)] == "go":
            return _decision(0, "go", ("go",))
        return _decision(self.decider, "trade", ("trade", "hold"))

    def scores(self) -> tuple[float, float]:
        earned = 2 * self.unit if self.moves[-1] == "trade" else 0.0
        return (earned, earned)
