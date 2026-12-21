"""The replay of a finished game: ``POST /api/replay`` and what the hub and ``armada.web.replay`` put behind it.

The games are played by the real hub over a data dir (a person answering at random against the ``random`` bot,
or two people), and the app is then started over the same data dir, as after a restart of the server.

This module also makes the page's example of a replay, ``web/src/testing/replay.ts``: a few steps of the real
answer, declared with its TypeScript type so that ``npm --prefix web run check`` holds ``types.ts`` to it. Like
the examples of ``tests/web/test_fixtures.py`` it is written with::

    ARMADA_WRITE_FIXTURES=1 .venv/bin/pytest -q tests/web/test_replay_route.py

and otherwise compared, by structure, with what the server answers now.
"""

from __future__ import annotations

import asyncio
import gzip
import json
import os
import random
import threading
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import pytest
from starlette.testclient import TestClient

from armada.engine.records import GameRecord
from armada.scenarios.scenario import scenario_from_text
from armada.view.scene import ALL, game_scene
from armada.web import hub as hub_module
from armada.web.app import make_app
from armada.web.config import load_web_config
from armada.web.hub import NO_SEAT, NO_SUCH_GAME, REPLAY_GONE, REPLAY_NOT_OVER, Hub, HubError, NotFound
from armada.web.lobby import GUEST_SEAT, HOST_SEAT, Stage
from armada.web.replay import replay_steps
from armada.web.store import RECORD_FILE, Store
from tests.web.sentences import is_sentence
from tests.web.test_hub import connected, new_hub, options, person_and_bot, person_plays, two_people_playing

EXAMPLE_FILE = Path(__file__).resolve().parents[2] / "web" / "src" / "testing" / "replay.ts"
WRITE_ENV = "ARMADA_WRITE_FIXTURES"  # set (to anything) to write the example instead of checking it
HEADER = ("// Made by tests/web/test_replay_route.py from the real server: do not edit. To make it again:\n"
          "//   ARMADA_WRITE_FIXTURES=1 .venv/bin/pytest -q tests/web/test_replay_route.py\n"
          "// A few steps of one finished game's replay (the real answer has one step per answer). For tests only.\n")
BODY_START = "import type { Replay } from '../lib/types'\n\nconst fixture: Replay = "
BODY_END = "\n\nexport default fixture\n"
LINE_CHARS = 150  # a list or object that fits on a line of the example is written on one
ROUTE = "/api/replay"


@pytest.fixture(scope="module")
def cfg():
    return load_web_config()


@dataclass
class Played:
    folder: Path  # holds the data dir the game was saved in
    passcode: str
    token: str
    record: GameRecord
    scenario_text: str


def _play(cfg, folder: Path, until=lambda room: room.over) -> Played:
    """A game of a person (answering at random) against the bot, played by a hub over ``folder``'s data dir
    until ``until`` holds, and left saved there."""
    async def go() -> Played:
        with ThreadPoolExecutor(1) as pool:
            hub = new_hub(cfg, folder, pool)
            passcode, token, _ = await person_and_bot(hub, cfg)
            await person_plays(hub, passcode, token, until)
            room = hub.room(passcode)
            return Played(folder, passcode, token, room.record(), room.scenario_text)

    return asyncio.run(go())


@pytest.fixture(scope="module")
def finished(cfg, tmp_path_factory) -> Played:
    return _play(cfg, tmp_path_factory.mktemp("finished"))


@pytest.fixture(scope="module")
def playing(cfg, tmp_path_factory) -> Played:
    return _play(cfg, tmp_path_factory.mktemp("playing"), until=lambda room: room.answered >= ANSWERS_BEFORE_ASKING)


ANSWERS_BEFORE_ASKING = 12  # how far the game that is still being played has got: dials are set by then


def serve(cfg, played: Played) -> TestClient:
    """The app over the data dir a game was played in; use as ``with serve(...) as client`` so that it starts."""
    return TestClient(make_app(cfg, store_root=played.folder / "data", static_dir=played.folder / "no-static"))


def ask(client: TestClient, passcode: str, token: str, **kw) -> Any:
    return client.post(ROUTE, json={"passcode": passcode, "token": token}, **kw)


@pytest.fixture(scope="module")
def answer(cfg, finished) -> dict[str, Any]:
    """The replay of the finished game, as the route answers its player."""
    with serve(cfg, finished) as client:
        response = ask(client, finished.passcode, finished.token)
    assert response.status_code == 200, response.text
    assert finished.token not in response.text  # a replay holds no seat's secret, only who sat where
    return response.json()


# ---- the route ----

def test_replay_refused_while_playing(cfg, playing):
    assert playing.record.result is None
    with serve(cfg, playing) as client:
        response = ask(client, playing.passcode, playing.token)
    assert response.status_code == 400
    assert response.json() == {"error": REPLAY_NOT_OVER} and is_sentence(REPLAY_NOT_OVER)


def test_replay_scene_count_equals_answers_plus_one(finished, answer):
    assert finished.record.result is not None and finished.record.answers
    assert len(answer["steps"]) == len(finished.record.answers) + 1
    assert all(set(step) == {"scene", "answer"} for step in answer["steps"])
    assert answer["you"] == HOST_SEAT and answer["seats"] == list(finished.record.seats)
    first, last = answer["steps"][0]["scene"], answer["steps"][-1]["scene"]
    assert not first["game_over"] and first["pending"] is not None
    result = finished.record.result
    assert last["game_over"] and last["pending"] is None
    assert last["result"] == {"scores": list(result.scores), "winner": result.winner, "margin": result.margin}


def test_replay_refused_for_unknown_passcode(cfg, finished):
    with serve(cfg, finished) as client:
        alphabet = cfg.passcode_alphabet
        other = next(code for code in (letter * cfg.passcode_length for letter in alphabet)
                     if code != finished.passcode)
        response = ask(client, other, finished.token)
        assert response.status_code == 404 and response.json() == {"error": NO_SUCH_GAME}


def test_replay_refused_for_a_token_without_a_seat(cfg, finished, playing, tmp_path):
    with serve(cfg, finished) as client:
        for token in ("", "not-a-token", playing.token, finished.token + "x", None, 7, ["x"]):
            response = ask(client, finished.passcode, token)
            assert response.status_code == 404 and response.json() == {"error": NO_SEAT}, token
            assert "steps" not in response.text


def test_replay_of_a_game_being_played_tells_nothing_of_the_opponent(cfg, tmp_path):
    """Two people, both with dials set that the other may not see: neither gets a scene out of the route."""
    async def go() -> tuple[str, list[str], list[str]]:
        with ThreadPoolExecutor(1) as pool:
            hub = new_hub(cfg, tmp_path, pool)
            passcode, tokens, _ = await two_people_playing(hub, cfg)
            room, pick = hub.room(passcode), random.Random(passcode)
            while not all(ship.dials for ship in room.game.state.ships):  # the command phase: everyone sets dials
                seat = room.waiting_on
                view = room.view(seat)
                await hub.handle(passcode, tokens[seat], {"type": "answer", "answered": view["answered"],
                                                          "option": pick.randrange(len(options(view)))})
            secrets = sorted({dial for ship in room.game.state.ships for dial in ship.dials})
            for seat in (HOST_SEAT, GUEST_SEAT):  # the dials are hidden from the other player, as the leak test holds
                theirs = [ship for ship in room.view(seat)["scene"]["ships"] if ship["owner"] != seat]
                assert theirs and all(ship["dials"] is None for ship in theirs)
            for token in tokens:
                with pytest.raises(HubError) as refused:
                    await hub.replay(passcode, token)
                assert str(refused.value) == REPLAY_NOT_OVER and not isinstance(refused.value, NotFound)
            return passcode, tokens, secrets

    passcode, tokens, secrets = asyncio.run(go())
    assert secrets
    with TestClient(make_app(cfg, store_root=tmp_path / "data", static_dir=tmp_path / "no-static")) as client:
        for token in tokens:
            response = ask(client, passcode, token)
            assert response.status_code == 400 and response.json() == {"error": REPLAY_NOT_OVER}
            assert not any(dial in response.text for dial in secrets)


def test_replay_needs_a_passcode_and_a_token_in_the_body(cfg, finished):
    with serve(cfg, finished) as client:
        for body in ({}, {"passcode": finished.passcode}, {"token": finished.token}):
            response = client.post(ROUTE, json=body)
            assert response.status_code == 400 and is_sentence(response.json()["error"]), body
        assert client.post(ROUTE, content=b"not json").status_code == 400
        # The seat's secret is never part of an address (addresses are logged): asking by address is refused.
        response = client.get(ROUTE, params={"passcode": finished.passcode, "token": finished.token})
        assert response.status_code == 405 and response.headers["allow"] == "POST"
        assert "steps" not in response.text


def test_replay_is_compressed_for_a_browser_that_takes_it(cfg, finished, answer):
    with serve(cfg, finished) as client:
        packed = ask(client, finished.passcode, finished.token)  # the test's client, like a browser, takes gzip
        plain = ask(client, finished.passcode, finished.token, headers={"accept-encoding": "identity"})
    assert packed.headers["content-encoding"] == "gzip" and "content-encoding" not in plain.headers
    assert packed.headers["content-type"] == plain.headers["content-type"] == "application/json"
    assert packed.json() == plain.json() == answer
    assert int(packed.headers["content-length"]) < int(plain.headers["content-length"])
    assert gzip.decompress(gzip.compress(plain.content)) == plain.content  # what the route does, both ways


# ---- what a replay holds ----

def test_replay_shows_both_sides_of_the_finished_game(answer):
    """After the game nothing is hidden: every step is the true position."""
    scenes = [step["scene"] for step in answer["steps"]]
    assert all(ship["dials"] is not None and "facedown" in ship for scene in scenes for ship in scene["ships"])
    owners = {ship["owner"] for ship in scenes[0]["ships"]}
    for owner in owners:  # each side's dials are in it at some step
        assert any(ship["dials"] for scene in scenes for ship in scene["ships"] if ship["owner"] == owner)
    decisions = [scene["pending"] for scene in scenes if scene["pending"] and scene["pending"]["type"] == "decision"]
    assert decisions and all(pending["options"] is not None for pending in decisions)


def test_replay_steps_are_the_records_answers(finished):
    """Each step is the game after one more answer of the record; its ``answer`` is the option that was chosen
    and its events are the ones that answer logged."""
    made = replay_steps(finished.record, finished.scenario_text, GUEST_SEAT)
    assert made["you"] == GUEST_SEAT
    room_game = hub_module.GameRoom.from_record(finished.record, finished.scenario_text).game
    assert [e for step in made["steps"] for e in step["scene"]["events"]] == game_scene(room_game, ALL, table=True)["events"]
    whole = game_scene(room_game, ALL, table=True)
    assert {**made["steps"][-1]["scene"], "events": None} == {**whole, "events": None}
    assert made["steps"][0]["answer"] is None
    chosen = 0
    for before, step in zip(made["steps"], made["steps"][1:]):
        pending = before["scene"]["pending"]
        if pending["type"] == "chance":
            assert step["answer"] is None
        else:
            assert step["answer"] in [option["index"] for option in pending["options"]]
            chosen += 1
    assert chosen
    assert json.loads(json.dumps(made)) == made  # plain JSON


def test_replay_of_an_unfinished_record_is_refused_by_the_builder(playing):
    with pytest.raises(ValueError, match="finished"):
        replay_steps(playing.record, playing.scenario_text, HOST_SEAT)


# ---- the hub ----

def test_replay_is_built_off_the_event_loop_and_outside_the_lock(cfg, finished, monkeypatch):
    seen: dict[str, Any] = {}

    async def go() -> None:
        with ThreadPoolExecutor(1, thread_name_prefix="replay-test") as pool:
            hub = Hub(cfg, Store(finished.folder / "data"), pool)
            await hub.start()
            entry = hub._entries[finished.passcode]
            real = hub_module.replay_steps

            def watched(*args: Any) -> dict[str, Any]:
                seen["thread"] = threading.current_thread().name
                seen["locked"] = entry.lock.locked()
                return real(*args)

            monkeypatch.setattr(hub_module, "replay_steps", watched)
            body = await hub.replay(finished.passcode, finished.token)
            assert isinstance(body, bytes) and len(json.loads(body)["steps"]) == len(finished.record.answers) + 1

    asyncio.run(go())
    assert seen["thread"].startswith("replay-test") and seen["locked"] is False


def test_replay_of_a_game_that_can_no_longer_be_replayed_says_so(cfg, tmp_path):
    played = _play(cfg, tmp_path)
    (tmp_path / "data" / played.passcode / RECORD_FILE).write_text("not a record")  # as after a change of the rules
    with serve(cfg, played) as client:
        response = ask(client, played.passcode, played.token)
    assert response.status_code == 400 and response.json() == {"error": REPLAY_GONE} and is_sentence(REPLAY_GONE)


def test_replay_is_gone_after_a_rematch(cfg, tmp_path):
    played = _play(cfg, tmp_path)

    async def go() -> None:
        with ThreadPoolExecutor(1) as pool:
            hub = Hub(cfg, Store(tmp_path / "data"), pool)
            await hub.start()
            client = await connected(hub, played.passcode, played.token)
            assert json.loads(await hub.replay(played.passcode, played.token))["steps"]
            await hub.handle(played.passcode, played.token, {"type": "rematch"})
            assert client.last("lobby")["lobby"]["stage"] == Stage.FLEETS
            with pytest.raises(HubError) as refused:
                await hub.replay(played.passcode, played.token)
            assert str(refused.value) == REPLAY_NOT_OVER

    asyncio.run(go())


# ---- the page's example ----

def _example(answer: dict[str, Any]) -> dict[str, Any]:
    """A few steps of the replay that between them show what a step can be: the first, one reached by a
    decision, one reached by a chance outcome, the first that logged something, the first with a ship destroyed,
    a face-down damage card, and the last. In the order of the game."""
    steps = answer["steps"]

    def first(wanted) -> int:
        return next((i for i, step in enumerate(steps) if wanted(i, step)), 0)

    keep = {
        0, len(steps) - 1,
        first(lambda i, step: step["answer"] is not None),
        first(lambda i, step: i and steps[i - 1]["scene"]["pending"]["type"] == "chance"),
        first(lambda i, step: i and step["scene"]["events"]),
        first(lambda i, step: any(ship["destroyed"] for ship in step["scene"]["ships"])),
        first(lambda i, step: any(ship["facedown"] for ship in step["scene"]["ships"])),
        first(lambda i, step: step["scene"]["round"] > steps[0]["scene"]["round"]),
    }
    return {**answer, "steps": [steps[i] for i in sorted(keep)]}


def _written(value: Any, indent: int = 0) -> str:
    """``value`` as JSON, one item per line except where a whole list or object fits on a line."""
    flat = json.dumps(value, ensure_ascii=False)
    if not isinstance(value, (dict, list)) or not value or indent + len(flat) <= LINE_CHARS:
        return flat
    pad = " " * (indent + 2)
    if isinstance(value, dict):
        items = [f"{json.dumps(key)}: {_written(item, indent + 2)}" for key, item in value.items()]
        return "{\n" + ",\n".join(pad + item for item in items) + "\n" + " " * indent + "}"
    return "[\n" + ",\n".join(pad + _written(item, indent + 2) for item in value) + "\n" + " " * indent + "]"


UNKNOWN_TO_THE_PAGE = (("events", "[]", "data"), ("context", "[]", "[]"))  # typed ``unknown`` in types.ts


def _shape(value: Any, path: tuple[str, ...] = ()) -> dict[str, Any]:
    """The structure of ``value``: the kinds of value it is; for an object the shape of each key, for a list the
    one shape all its items have together (a key some items lack is marked absent in it)."""
    if any(path[-len(end):] == end for end in UNKNOWN_TO_THE_PAGE):
        return {"unknown": True}
    if isinstance(value, dict):
        return {"object": {key: _shape(item, (*path, key)) for key, item in value.items()}}
    if isinstance(value, list):
        items: dict[str, Any] = {}
        for item in value:
            items = _merged(items, _shape(item, (*path, "[]")))
        return {"list": items}
    if value is None or isinstance(value, (bool, str)):
        return {type(value).__name__: True}
    assert isinstance(value, (int, float)), f"not JSON: {value!r}"
    return {"number": True}


def _merged(a: dict[str, Any], b: dict[str, Any]) -> dict[str, Any]:
    """The one shape of two values that stand in the same place."""
    if not a or not b:
        return a or b
    out = {**a, **b}
    if "list" in a and "list" in b:
        out["list"] = _merged(a["list"], b["list"])
    if "object" in a and "object" in b:
        absent = {"absent": True}
        out["object"] = {key: _merged(a["object"].get(key, absent), b["object"].get(key, absent))
                         for key in {**a["object"], **b["object"]}}
    return out


def test_the_pages_example_is_what_the_server_answers(answer):
    example = _example(answer)
    answers = [step["answer"] for step in example["steps"]]
    assert None in answers and any(chosen is not None for chosen in answers)  # both sides of what types.ts allows
    text = f"{HEADER}{BODY_START}{_written(example)}{BODY_END}"
    if os.environ.get(WRITE_ENV):
        EXAMPLE_FILE.write_text(text, encoding="utf-8")
    assert EXAMPLE_FILE.is_file(), f"make {EXAMPLE_FILE.name} with {WRITE_ENV}=1 (see this module's docstring)"
    committed = EXAMPLE_FILE.read_text(encoding="utf-8")
    assert committed.startswith(HEADER + BODY_START) and committed.endswith(BODY_END)
    old = json.loads(committed[len(HEADER + BODY_START):-len(BODY_END)])
    assert _shape(old) == _shape(example), (
        f"the server's replay no longer has the structure of {EXAMPLE_FILE.name}: make it again with "
        f"{WRITE_ENV}=1 .venv/bin/pytest -q tests/web/test_replay_route.py, then npm --prefix web run check")
