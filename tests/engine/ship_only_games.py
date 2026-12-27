"""Whole games without squadrons, played the same way every time, and how main played them before squadrons.

The squadrons build may not change a game without squadrons: the engine asks the same questions in the same order with
the same options, every bot answers them the same, and the game ends the same. ``CASES`` are games to hold it to, each
a bot against itself on a match-up without squadrons. ``data/ship_only_games/`` holds how each went on main at 493ce60,
the last commit before the build; ``test_ship_only_games.py`` plays them again and compares.

**The stored files are never made again during the squadrons build.** A file made from changed code agrees with the
change, whatever it is, so it would hide just what it is there to show. When a game differs from its file, the code
is wrong, not the file. ``write`` therefore refuses to replace a file; it was run once, on unchanged main, by::

    ARMADA_WRITE_SHIP_ONLY_GAMES=1 .venv/bin/pytest -n 4 -m "slow or not slow" \\
        tests/engine/test_ship_only_games.py -k goes_as_stored

A file (JSON, gzip) holds the case, its scenario as a scenario file, the game's record, what was asked for every answer
of the record (``Asked``), and the end (``end_state``). Not stored, so not held to: the labels of the options, which
only people read, and the event log. Nor is whether a question is hidden from the opponent
(``Decision.hidden_from_opponent``); it is held to by a rule instead: exactly the ``set_dial`` questions are, which a
test checks at every question of the stored games.

Every case is played twice, with the ``squadrons`` feature off, as stored, and on (``with_squadrons``), as a game
without squadrons is by default: it goes the same either way. The stored record has the hash of the rules without the
feature, so ``replay`` takes it only with the feature off.

A game must differ only when the code plays it differently, never by chance or by the machine:

- The bots run without their wall-clock caps (``seats_of``), so a slow computer does not cut a search short.
- A case names the features that are on. Any other feature of the ruleset, such as one added later, is off; so a
  stored case has ``squadrons`` off.
- A stored case is played from the scenario in its file (``scenario_of``), so it does not matter to the game how a
  match-up is made now. Whether it is still made the same has a test of its own, against ``live_scenario``.
- The poses at the end are compared within ``POSE_TOLERANCE``, as the last bit of a sine is up to the C library.
"""

from __future__ import annotations

import gzip
import hashlib
import json
import tempfile
from collections.abc import Hashable, Iterator, Sequence
from dataclasses import asdict, dataclass, replace
from pathlib import Path
from typing import Any, NamedTuple
from unittest import mock

import armada.bots.styles  # noqa: F401  (keeps BOTS_DIR as it is at import: not while ``seats_of`` has it replaced)
from armada.bots import profiles
from armada.engine.game import Game
from armada.engine.records import INLINE_SCENARIO, GameRecord, apply_answers, make_record
from armada.engine.setup import new_game
from armada.engine.steps import Chance, Decision
from armada.rules.compiler import CompiledRuleset, load_ruleset
from armada.rulesets.loader import list_features
from armada.scenarios.scenario import Scenario, load_scenario, scenario_from_text, scenario_to_toml
from armada.seats import runner
from armada.seats.base import Seat
from armada.seats.registry import make_seat

DATA_DIR = Path(__file__).with_name("data") / "ship_only_games"
WRITE_ENV = "ARMADA_WRITE_SHIP_ONLY_GAMES"  # set (to anything) to store the cases that have no file yet
BENCHMARK = "mixed"  # the test set whose match-ups the cases name by label
TIME_CAP = "time_cap_s"  # the bot profiles' key for a wall-clock cap
DIGEST_CHARS = 12  # of the sha256 of a question's options
POSE_TOLERANCE = 1e-6  # mm and radians

# Every feature the ruleset had when the games were stored.
FEATURES = ("damage_effects", "scatter_token", "contain_token", "salvo_token", "flotillas")
SQUADRONS = "squadrons"  # the feature this build adds
SEATS = ("random", "habit", "beginner", "medium", "hard")
MATCHUPS = ("empire-republic", "separatists-rebels")  # between them: all four factions, and every feature is used
SCENARIOS = ("core_learn", *MATCHUPS)
SEED = 0


@dataclass(frozen=True)
class Case:
    name: str
    scenario: str  # one of ``SCENARIOS``: a scenario by name, or a match-up of ``BENCHMARK`` by label
    seats: tuple[str, str]
    seed: int
    features: tuple[str, ...] = FEATURES  # the features that are on; any other the ruleset has is off


CASES = tuple(Case(f"{seat}-{scenario}", scenario, (seat, seat), SEED) for scenario in SCENARIOS for seat in SEATS)


def with_squadrons(case: Case) -> Case:
    """The same game with the ``squadrons`` feature on. It keeps the name, and so the file, of ``case``."""
    return replace(case, features=(*case.features, SQUADRONS))


class Asked(NamedTuple):
    """An answer of a game, and what was asked for it. A chance event (dice, a shuffled deck) has no player."""

    player: int | None
    kind: str
    prompt: str  # of a chance event: its sampler
    context: tuple[tuple[str, Hashable], ...]
    options: int | None  # how many there were; None for a chance event that does not list its outcomes
    digest: str | None  # of the options' payloads, in the order they were listed
    answer: Hashable


@dataclass(frozen=True)
class Stored:
    case: dict[str, Any]  # as JSON holds it
    scenario: Scenario
    record: GameRecord
    asked: list[Asked]
    end: dict[str, Any]


def live_scenario(name: str) -> Scenario | None:
    """One of ``SCENARIOS`` as the code makes it now; None for a match-up that is no longer in its set."""
    if name not in MATCHUPS:
        return load_scenario(name)
    from armada.bots.benchmarks import load_benchmark  # deferred: a stored game must run whatever becomes of the sets

    return {m.label: m.scenario for m in load_benchmark(BENCHMARK)}.get(name)


def scenario_of(case: Case) -> Scenario:
    """The scenario in the case's file. Only a case that is yet to be stored gets the one the code makes now."""
    return load(case).scenario if path_of(case).exists() else live_scenario(case.scenario)


def ruleset_of(case: Case) -> CompiledRuleset:
    ref = scenario_of(case).ruleset
    off = {f.name: False for f in list_features(ref)}
    return load_ruleset(ref, features=off | dict.fromkeys(case.features, True))


def seats_of(case: Case) -> list[Seat]:
    """The case's seats, made by the registry from copies of the bot profiles that have no wall-clock cap."""
    with tempfile.TemporaryDirectory() as folder:
        for path in profiles.BOTS_DIR.glob("*.toml"):
            lines = path.read_text(encoding="utf-8").splitlines(keepends=True)
            uncapped = "".join(line for line in lines if not line.startswith(TIME_CAP))
            (Path(folder) / path.name).write_text(uncapped, encoding="utf-8")
        with mock.patch.object(profiles, "BOTS_DIR", Path(folder)):
            return [make_seat(name, case.seed, player) for player, name in enumerate(case.seats)]


def play(case: Case) -> list[Asked]:
    """Play the case's game: every answer in order, those of chance and those the engine gives itself included."""
    record = runner.play(ruleset_of(case), scenario_of(case), seats_of(case), case.seed)
    return [_asked(pending, answer) for pending, answer in questions(case, record.answers)]


def questions(case: Case, answers: Sequence[Hashable]) -> Iterator[tuple[Decision | Chance, Hashable]]:
    """What the case's game asks when it is given ``answers``, each question with its answer."""
    return apply_answers(_new_game(case), answers)


def finished(case: Case, played: Sequence[Asked]) -> Game:
    """The finished game of ``case`` that the answers in ``played`` lead to."""
    game = _new_game(case)
    for _ in apply_answers(game, [asked.answer for asked in played]):
        pass
    return game


def _new_game(case: Case) -> Game:
    return new_game(ruleset_of(case), scenario_of(case), case.seed, auto_single=False)


def _asked(pending: Decision | Chance, answer: Hashable) -> Asked:
    if isinstance(pending, Chance):
        return Asked(None, pending.kind, pending.sampler, (), *_pin(pending.outcomes), answer)
    payloads = tuple(option.payload for option in pending.options)
    return Asked(pending.player, pending.kind, pending.prompt, pending.context, *_pin(payloads), answer)


def _pin(payloads: tuple[Hashable, ...] | None) -> tuple[int | None, str | None]:
    """How many payloads there are, and a digest that changes with any of them and with their order."""
    if payloads is None:
        return None, None
    return len(payloads), hashlib.sha256(json.dumps(payloads).encode()).hexdigest()[:DIGEST_CHARS]


def end_state(game: Game) -> dict[str, Any]:
    """How a finished game ended, as JSON holds it: the result, the round, and every ship. The poses (x, y and heading,
    in ship order) are apart from the rest, which is compared exactly."""
    result = game.result()
    ships = game.state.ships
    return json.loads(json.dumps({
        "scores": result.scores, "winner": result.winner, "margin": result.margin, "round": game.state.round,
        "ships": [{
            "ship": s.uid, "card": s.card_id, "destroyed": s.destroyed, "speed": s.speed, "shields": s.shields,
            "faceup": s.faceup, "facedown": s.facedown, "tokens": s.tokens, "command_tokens": s.command_tokens,
        } for s in ships],
        "poses": [(s.pose.x, s.pose.y, s.pose.heading) for s in ships],
    }))


def case_data(case: Case) -> dict[str, Any]:
    """The case as JSON holds it."""
    return json.loads(json.dumps(asdict(case)))


def path_of(case: Case) -> Path:
    return DATA_DIR / f"{case.name}.json.gz"


def write(case: Case) -> None:
    """Play and store a case that has no file yet. See the module's docstring for when: not during the build."""
    path = path_of(case)
    if path.exists():
        raise FileExistsError(f"{path} exists, and a stored game is never made again; see {__name__}")
    played = play(case)
    game = finished(case, played)
    record = make_record(game, ruleset_of(case), INLINE_SCENARIO, case.seed, case.seats)
    text = json.dumps({
        "case": case_data(case), "scenario": scenario_to_toml(scenario_of(case)),
        "record": json.loads(record.to_json()), "asked": [asked[:-1] for asked in played], "end": end_state(game),
    }, separators=(",", ":"))
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    with path.open("xb") as f:
        f.write(gzip.compress(text.encode(), mtime=0))


def load(case: Case) -> Stored:
    path = path_of(case)
    data = json.loads(gzip.decompress(path.read_bytes()))
    record = GameRecord.from_json(json.dumps(data["record"]))
    asked = [Asked(*question, answer) for question, answer in zip(data["asked"], record.answers, strict=True)]
    return Stored(data["case"], scenario_from_text(data["scenario"], str(path)), record, asked, data["end"])


def first_difference(stored: Sequence[Asked], played: Sequence[Asked]) -> str | None:
    """Where the game ``played`` first differs from the ``stored`` one, as a message; None when it does not."""
    for i, (old, new) in enumerate(zip(stored, played)):
        # As JSON, for which a list from a file and a tuple are the same, but 1 and True are not.
        differs = [name for name, a, b in zip(Asked._fields, old, new) if json.dumps(a) != json.dumps(b)]
        if differs:
            return (f"answer {i} of {len(stored)} (from 0), {old.kind!r}, is the first to differ, in: "
                    f"{', '.join(differs)}\n  stored: {_shown(old)}\n  now:    {_shown(new)}")
    if len(stored) == len(played):
        return None
    i = min(len(stored), len(played))
    old, new = (_shown(game[i]) if len(game) > i else "the game is over" for game in (stored, played))
    return f"the first {i} answers are the same, then one game ends\n  stored: {old}\n  now:    {new}"


def _shown(asked: Asked) -> str:
    return json.dumps(asked._asdict())
