"""Game records and exact replay (spec 10).

A record holds the full answer history of a game: every decision payload and chance outcome in order, including
the single-option decisions the engine answers itself. Replay feeds them back to a game built with
``auto_single=False``, so it depends on neither the rng implementation nor the auto-answer setting.

JSON encoding (``to_json`` / ``from_json``): payloads are ints, strs, bools, None, floats and nested tuples.
JSON has only lists, so every tuple is written as a list and every list is read back as a tuple (payloads are
hashable, so a list never occurs in one); the round trip is exact.
"""

from __future__ import annotations

import json
from collections.abc import Hashable
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from armada import __version__
from armada.engine.game import Game
from armada.engine.setup import new_game
from armada.engine.steps import Chance
from armada.rules.compiler import CompiledRuleset, load_ruleset
from armada.rules.flow.end import GameResult
from armada.scenarios.scenario import Scenario, load_scenario

INLINE_SCENARIO = "<inline>"


@dataclass(frozen=True)
class GameRecord:
    ruleset_id: str
    ruleset_hash: str
    scenario: str  # a scenario name, or INLINE_SCENARIO
    seed: int
    engine_version: str
    answers: tuple[Hashable, ...]
    result: GameResult
    # How to load the ruleset again (``RawRuleset.ref``): a builtin id or a folder path. None in records made
    # before refs were kept: replay then loads ``ruleset_id``.
    ruleset_ref: str | None = None

    def to_json(self) -> str:
        return json.dumps({
            "ruleset_id": self.ruleset_id, "ruleset_ref": self.ruleset_ref, "ruleset_hash": self.ruleset_hash,
            "scenario": self.scenario,
            "seed": self.seed, "engine_version": self.engine_version, "answers": _encode(self.answers),
            "result": {"scores": list(self.result.scores), "winner": self.result.winner,
                       "margin": self.result.margin,
                       "tournament_points": (None if self.result.tournament_points is None
                                             else list(self.result.tournament_points))},
        })

    @classmethod
    def from_json(cls, text: str) -> GameRecord:
        d = json.loads(text)
        r = d["result"]
        return cls(d["ruleset_id"], d["ruleset_hash"], d["scenario"], d["seed"], d["engine_version"],
                   _decode(d["answers"]), GameResult(tuple(r["scores"]), r["winner"], r["margin"],
                              None if r.get("tournament_points") is None else tuple(r["tournament_points"])),
                   d.get("ruleset_ref"))


def _encode(v: Any) -> Any:
    return [_encode(x) for x in v] if isinstance(v, tuple) else v


def _decode(v: Any) -> Any:
    return tuple(_decode(x) for x in v) if isinstance(v, list) else v


def make_record(game: Game, compiled: CompiledRuleset, scenario_name: str, seed: int) -> GameRecord:
    return GameRecord(compiled.raw.id, compiled.raw.content_hash, scenario_name, seed, __version__,
                      tuple(game.state.history), game.result(), compiled.raw.ref or None)


def replay(record: GameRecord, scenario: Scenario | None = None,
           ruleset: CompiledRuleset | str | Path | None = None) -> Game:
    """The finished game of ``record``. ``scenario`` is needed only for a record of an inline scenario.

    The ruleset is loaded from the record's ref (its id for older records) unless ``ruleset`` (compiled, an id
    or a folder) is given, such as for a ruleset folder that has moved; either way its hash must match.
    """
    if isinstance(ruleset, CompiledRuleset):
        compiled = ruleset
    else:
        compiled = load_ruleset(ruleset if ruleset is not None else record.ruleset_ref or record.ruleset_id)
    if compiled.raw.content_hash != record.ruleset_hash:
        raise ValueError(f"ruleset {record.ruleset_id!r} has changed since the record was made "
                         f"(hash {compiled.raw.content_hash} != {record.ruleset_hash})")
    if scenario is None:
        if record.scenario == INLINE_SCENARIO:
            raise ValueError("the record is of an inline scenario: pass it to replay")
        scenario = load_scenario(record.scenario)
    game = new_game(compiled, scenario, record.seed, auto_single=False)
    answers = iter(record.answers)
    while (pending := game.current()) is not None:
        try:
            answer = next(answers)
        except StopIteration:
            raise ValueError("the record ends before the game does") from None
        if isinstance(pending, Chance):
            game.resolve_chance(answer)
        else:
            game.apply(answer)
    leftover = sum(1 for _ in answers)
    if leftover:
        raise ValueError(f"the game is over with {leftover} answers left in the record")
    return game
