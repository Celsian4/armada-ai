"""Game records and exact replay (spec 10).

A record holds the full answer history of a game: every decision payload and chance outcome in order, including
the single-option decisions the engine answers itself. Replay feeds them back to a game built with
``auto_single=False``, so it depends on neither the rng implementation nor the auto-answer setting.

JSON encoding (``to_json`` / ``from_json``): payloads are ints, strs, bools, None, floats and nested tuples.
JSON has only lists, so every tuple is written as a list and every list is read back as a tuple (payloads are
hashable, so a list never occurs in one); the round trip is exact.

Ship and squadron cards, hull geometry and measurements are not part of the ruleset hash, so a record also keeps a
hash of them (``ship_data_hash``): every replay refuses a record made with other data, or before records kept the
hash.
"""

from __future__ import annotations

import hashlib
import json
import tomllib
from collections.abc import Hashable, Iterable, Iterator, Sequence
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from armada import __version__
from armada.data import config
from armada.data.cards import load_ship_card
from armada.data.squadrons import load_squadron_card
from armada.engine.game import Game
from armada.engine.setup import new_game
from armada.engine.steps import Chance, Decision
from armada.rules.compiler import CompiledRuleset, load_ruleset
from armada.rules.flow.end import GameResult
from armada.rulesets.loader import list_features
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
    result: GameResult | None  # None for a game that is not over
    # How to load the ruleset again (``RawRuleset.ref``): a builtin id or a folder path. None in records made
    # before refs were kept: replay then loads ``ruleset_id``.
    ruleset_ref: str | None = None
    # Who played each player index (free-form seat names); None when not recorded.
    seats: tuple[str, ...] | None = None
    # The feature switches the ruleset was loaded with, by name; None in records made before switches existed,
    # which replay with every feature off.
    features: tuple[tuple[str, bool], ...] | None = None
    # ``ship_data_hash`` of the game's ships and squadrons; None in records made before it was kept, which cannot be
    # replayed.
    data_hash: str | None = None

    def to_json(self) -> str:
        res = self.result
        return json.dumps({
            "ruleset_id": self.ruleset_id, "ruleset_ref": self.ruleset_ref, "ruleset_hash": self.ruleset_hash,
            "scenario": self.scenario,
            "seed": self.seed, "engine_version": self.engine_version, "answers": _encode(self.answers),
            "result": None if res is None else {
                "scores": list(res.scores), "winner": res.winner, "margin": res.margin,
                "tournament_points": None if res.tournament_points is None else list(res.tournament_points)},
            "seats": None if self.seats is None else list(self.seats),
            "features": None if self.features is None else dict(self.features),
            "data_hash": self.data_hash,
        })

    @classmethod
    def from_json(cls, text: str) -> GameRecord:
        d = json.loads(text)
        r = d.get("result")
        result = None if r is None else GameResult(
            tuple(r["scores"]), r["winner"], r["margin"],
            None if r.get("tournament_points") is None else tuple(r["tournament_points"]))
        seats = d.get("seats")
        features = d.get("features")
        return cls(d["ruleset_id"], d["ruleset_hash"], d["scenario"], d["seed"], d["engine_version"],
                   _decode(d["answers"]), result, d.get("ruleset_ref"),
                   None if seats is None else tuple(seats),
                   None if features is None else tuple(sorted(features.items())), d.get("data_hash"))


def _encode(v: Any) -> Any:
    return [_encode(x) for x in v] if isinstance(v, tuple) else v


def _decode(v: Any) -> Any:
    return tuple(_decode(x) for x in v) if isinstance(v, list) else v


# Left out of the ship data hash: the fields of a card and of its geometry that only the display reads. Every other
# field, also one added later, is hashed. (``slots``: the engine has no upgrades.) Ship and squadron cards share the
# first.
UNHASHED_CARD_FIELDS = frozenset({"name", "slots"})
UNHASHED_GEOMETRY_FIELDS = frozenset({"hull", "art"})
# ``[squadron_base]`` as it stood until squadrons came into the game. A game without squadrons never reads that table,
# so it is hashed with this one: a correction of the base size leaves the records of such games valid.
SHIP_ONLY_SQUADRON_BASE = {"confirmed": False, "diameter_mm": 38.0, "clip_polygon_sides": 32}


def _hashed(data: Any, unhashed: frozenset[str]) -> dict[str, Any]:
    return {name: value for name, value in asdict(data).items() if name not in unhashed}


def ship_data_hash(card_ids: Iterable[str], squadron_ids: Iterable[str] = ()) -> str:
    """A sha256 (hex) of the card and geometry of each distinct ship card in ``card_ids``, of each distinct squadron
    card in ``squadron_ids``, and of the measurements: the data outside the ruleset that decides how a game goes.
    Neither the order nor the number of times a card is named changes it, and only the files' content does, not
    their layout or comments. Display-only fields (``UNHASHED_CARD_FIELDS``, ``UNHASHED_GEOMETRY_FIELDS``) do not
    change it either, nor does the squadron base in a game without squadrons (``SHIP_ONLY_SQUADRON_BASE``)."""
    with (config.DATA_DIR / "measurements.toml").open("rb") as f:
        measurements = tomllib.load(f)
    ships = [[_hashed(load_ship_card(i), UNHASHED_CARD_FIELDS),
              _hashed(config.load_ship_geometry(i), UNHASHED_GEOMETRY_FIELDS)] for i in sorted(set(card_ids))]
    data = {"ships": ships, "measurements": measurements}
    squadrons = [_hashed(load_squadron_card(i), UNHASHED_CARD_FIELDS) for i in sorted(set(squadron_ids))]
    if squadrons:
        data["squadrons"] = squadrons
    else:
        measurements["squadron_base"] = SHIP_ONLY_SQUADRON_BASE
    return hashlib.sha256(json.dumps(data, sort_keys=True).encode()).hexdigest()


def make_record(game: Game, compiled: CompiledRuleset, scenario_name: str, seed: int,
                seats: Sequence[str] | None = None) -> GameRecord:
    """The record of ``game`` so far; its result is None while the game is not over."""
    return GameRecord(compiled.raw.id, compiled.raw.content_hash, scenario_name, seed, __version__,
                      tuple(game.state.history), game.result() if game.is_over() else None,
                      compiled.raw.ref or None, None if seats is None else tuple(seats), compiled.raw.features,
                      ship_data_hash((ship.card_id for ship in game.state.ships),
                                     (squadron.card_id for squadron in game.state.squadrons)))


def check_record_data(record: GameRecord, card_ids: Iterable[str], squadron_ids: Iterable[str] = ()) -> None:
    """ValueError when the data of ``card_ids`` and ``squadron_ids`` (the ship and squadron cards of the record's
    scenario) is not what ``record`` was made with, or the record does not say: its answers may no longer lead to the
    same game."""
    now = ship_data_hash(card_ids, squadron_ids)
    if record.data_hash != now:
        raise ValueError(f"the ship data has changed since the record was made (hash {now} != {record.data_hash})")


def record_switches(record: GameRecord, ref: str | Path) -> dict[str, bool]:
    """The feature switches to load ``ref`` with to replay ``record``: the record's own switches, and off for
    every feature it does not name (one added since the record was made, or every feature in a record made
    before switches existed)."""
    return {f.name: False for f in list_features(ref)} | dict(record.features or ())


def record_ruleset(record: GameRecord, ruleset: CompiledRuleset | str | Path | None = None) -> CompiledRuleset:
    """The ruleset ``record`` was played under: loaded from the record's ref (its id for older records) unless
    ``ruleset`` (compiled, an id or a folder) is given. ValueError when its hash is not the record's: the rules
    have changed since the record was made, so its answers may no longer fit. A compiled ``ruleset`` is used as
    given; otherwise it is loaded with ``record_switches``."""
    if isinstance(ruleset, CompiledRuleset):
        compiled = ruleset
    else:
        ref = ruleset if ruleset is not None else record.ruleset_ref or record.ruleset_id
        compiled = load_ruleset(ref, features=record_switches(record, ref))
    if compiled.raw.content_hash != record.ruleset_hash:
        raise ValueError(f"ruleset {record.ruleset_id!r} has changed since the record was made "
                         f"(hash {compiled.raw.content_hash} != {record.ruleset_hash})")
    return compiled


def apply_answers(game: Game, answers: Sequence[Hashable], *,
                  partial: bool = False) -> Iterator[tuple[Decision | Chance, Hashable]]:
    """Feed a record's ``answers`` to ``game`` one at a time, each as the decision's answer or the chance's
    outcome; after each is applied, yield what was asked and the answer. ValueError when the game is over with
    answers left, or (unless ``partial``) when the answers end before the game does. The one loop every replay of
    a record goes through."""
    for i, answer in enumerate(answers):
        pending = game.current()
        if pending is None:
            raise ValueError(f"the game is over with {len(answers) - i} answers left in the record")
        if isinstance(pending, Chance):
            game.resolve_chance(answer)
        else:
            game.apply(answer)  # refuses an answer that was not offered (or, if open, not legal) with ValueError
        yield pending, answer
    game.current()  # runs the game on to its next question (or its end) after the last answer
    if not partial and not game.is_over():
        raise ValueError("the record ends before the game does")


def replay(record: GameRecord, scenario: Scenario | None = None,
           ruleset: CompiledRuleset | str | Path | None = None, *, partial: bool = False) -> Game:
    """The finished game of ``record``, or with ``partial`` the game as far as the record goes.

    ``scenario`` is needed only for a record of an inline scenario.

    The ruleset is loaded from the record's ref (its id for older records) unless ``ruleset`` (compiled, an id
    or a folder) is given, such as for a ruleset folder that has moved; either way its hash must match. A
    compiled ``ruleset`` is used as given; otherwise it is loaded with ``record_switches``.
    """
    compiled = record_ruleset(record, ruleset)
    if scenario is None:
        if record.scenario == INLINE_SCENARIO:
            raise ValueError("the record is of an inline scenario: pass it to replay")
        scenario = load_scenario(record.scenario)
    check_record_data(record, scenario.card_ids(), scenario.squadron_ids())
    game = new_game(compiled, scenario, record.seed, auto_single=False)
    for _ in apply_answers(game, record.answers, partial=partial):
        pass
    return game
