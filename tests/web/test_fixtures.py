"""The front end's examples of what the server sends, made by the server itself.

``web/src/lib/fixtures/`` holds one real example of every payload the browser reads: the answers of
``/api/options`` and ``/api/catalog`` and one or more of each server message of the hub. Each is a TypeScript
module whose body is the JSON, declared with its type from ``web/src/lib/types.ts``, so ``npm --prefix web run
check`` fails when the types and the server disagree; the front end's tests use the same files as their data.

This module makes the examples by driving the real code (the app through a test client; a hub with a store in
a temporary folder, people at both seats and the ``random`` bot) and checks that the committed files still have
the STRUCTURE of what the server sends now: the same keys and kinds of value all the way down. Values may differ
and so may the lengths of lists, so a change in how a game happens to go does not fail it, but a field that is
added, renamed, removed or changes kind does. Then, or to add an example::

    ARMADA_WRITE_FIXTURES=1 .venv/bin/pytest -q tests/web/test_fixtures.py
    npm --prefix web run check        # says where types.ts no longer fits; fix types.ts, never the files

What is not compared: the ``data`` of an event and the values of a decision's ``context`` (the page treats both
as unknown), since which of them a game holds depends on how it went.
"""

from __future__ import annotations

import asyncio
import itertools
import json
import os
import random
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any

import pytest
from starlette.testclient import TestClient

from armada.web.app import make_app
from armada.web.config import WebConfig, load_web_config
from armada.web.fleets import auto_fleet, catalog, fleet_rules
from armada.web.hub import Hub
from armada.web.lobby import GUEST_SEAT, HOST_SEAT, Stage
from armada.web.store import Store

FIXTURES_DIR = Path(__file__).resolve().parents[2] / "web" / "src" / "lib" / "fixtures"
WRITE_ENV = "ARMADA_WRITE_FIXTURES"  # set (to anything) to write the files instead of checking them
SEED = 20261220  # of the hub (passcodes, game seeds) and of the answers the people give
BOT = "random"
PLAYERS = (HOST_SEAT, GUEST_SEAT)
NAMES = ("Ada", "Grace")
LINE_CHARS = 110  # a list or object that fits in this many characters is written on one line

# Every example and its type in web/src/lib/types.ts.
TYPES = {
    "options": "Options",
    "catalog": "Catalog",
    "lobby-open": "ServerMessageOf<'lobby'>",
    "lobby-fleets": "ServerMessageOf<'lobby'>",
    "lobby-with-bot": "ServerMessageOf<'lobby'>",
    "setup": "ServerMessageOf<'setup'>",
    "game-decision": "ServerMessageOf<'game'>",
    "game-hidden": "ServerMessageOf<'game'>",
    "game-course": "ServerMessageOf<'game'>",
    "game-opponent": "ServerMessageOf<'game'>",
    "game-over": "ServerMessageOf<'game'>",
    "preview-legal": "ServerMessageOf<'preview'>",
    "preview-illegal": "ServerMessageOf<'preview'>",
    "thinking": "ServerMessageOf<'thinking'>",
    "error": "ServerMessageOf<'error'>",
    "ended": "ServerMessageOf<'ended'>",
    "summary": "ServerMessageOf<'summary'>",
}
HEADER = ("// Made by tests/web/test_fixtures.py from the real server: do not edit. To make it again:\n"
          f"//   {WRITE_ENV}=1 .venv/bin/pytest -q tests/web/test_fixtures.py\n")
BODY_START = "const fixture: {type} = "
BODY_END = "\n\nexport default fixture\n"
INDEX = "index"  # the module that names every example: ``import { gameCourse } from './fixtures'``

# Where the page reads a value as unknown, by the end of its path ("[]" is any item of a list).
NOT_COMPARED = (("events", "[]", "data"), ("context", "[]", "[]"))


# ---- the files ----

def _written(value: Any, indent: int = 0) -> str:
    """``value`` as JSON, one item per line except where a whole list or object fits on a line."""
    flat = json.dumps(value, ensure_ascii=False)
    if not isinstance(value, (dict, list)) or not value or indent + len(flat) <= LINE_CHARS:
        return flat
    pad = " " * (indent + 2)
    if isinstance(value, dict):
        items = [f"{json.dumps(key, ensure_ascii=False)}: {_written(item, indent + 2)}" for key, item in value.items()]
        opened, closed = "{", "}"
    else:
        items = [_written(item, indent + 2) for item in value]
        opened, closed = "[", "]"
    return opened + "\n" + ",\n".join(pad + item for item in items) + "\n" + " " * indent + closed


def _file(name: str) -> Path:
    return FIXTURES_DIR / f"{name}.ts"


def _module(name: str, payload: Any) -> str:
    kind = TYPES[name]
    imported = kind.split("<")[0]
    return (f"{HEADER}import type {{ {imported} }} from '../types'\n\n"
            f"{BODY_START.format(type=kind)}{_written(payload)}{BODY_END}")


def _exported(name: str) -> str:
    """``game-course`` as the index exports it: ``gameCourse``."""
    first, *rest = name.split("-")
    return first + "".join(word.capitalize() for word in rest)


def _index() -> str:
    lines = [f"export {{ default as {_exported(name)} }} from './{name}'\n" for name in sorted(TYPES)]
    return f"{HEADER}// For tests only: the page itself must not import these.\n{''.join(lines)}"


def _read(name: str) -> Any:
    """The JSON of a committed example."""
    text = _file(name).read_text(encoding="utf-8")
    start = BODY_START.format(type=TYPES[name])
    assert text.count(start) == 1 and text.endswith(BODY_END), f"{_file(name)} is not as this module writes it"
    return json.loads(text[text.index(start) + len(start):-len(BODY_END)])


# ---- structure ----

def _shape(value: Any, path: tuple[str, ...] = ()) -> dict[str, Any]:
    """The structure of ``value``: the kinds of value it is, by name; for an object the shape of each key, for
    a list the one shape all its items have together (a key some items lack is marked absent in it)."""
    if any(path[-len(end):] == end for end in NOT_COMPARED):
        return {"unknown": True}
    if value is None:
        return {"null": True}
    if isinstance(value, bool):
        return {"true or false": True}
    if isinstance(value, (int, float)):
        return {"number": True}
    if isinstance(value, str):
        return {"text": True}
    if isinstance(value, list):
        items: dict[str, Any] = {}
        for item in value:
            items = _merged(items, _shape(item, (*path, "[]")))
        return {"list": items}
    assert isinstance(value, dict), f"not JSON: {value!r}"
    return {"object": {key: _shape(item, (*path, key)) for key, item in value.items()}}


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


def _differences(old: dict[str, Any], new: dict[str, Any], where: str = "") -> list[str]:
    """Where two shapes differ, as sentences: ``old`` is the committed example, ``new`` the server's now."""
    found = []
    kinds = lambda shape: sorted(k for k in shape)  # noqa: E731
    if kinds(old) != kinds(new):
        found.append(f"{where or 'the whole of it'}: was {' or '.join(kinds(old)) or 'an empty list'}, "
                     f"is now {' or '.join(kinds(new)) or 'an empty list'}")
    if "list" in old and "list" in new:
        found += _differences(old["list"], new["list"], f"{where}[]")
    if "object" in old and "object" in new:
        for key in sorted({**old["object"], **new["object"]}):
            at = f"{where}.{key}" if where else key
            if key not in new["object"]:
                found.append(f"{at}: no longer sent")
            elif key not in old["object"]:
                found.append(f"{at}: new")
            else:
                found += _differences(old["object"][key], new["object"][key], at)
    return found


# ---- playing the server ----

class Browser:
    """A browser's end of a connection: what the hub sent it, as the JSON it travels as."""

    def __init__(self) -> None:
        self.messages: list[dict[str, Any]] = []
        self.connection: int | None = None

    async def send(self, message: dict[str, Any]) -> None:
        self.messages.append(json.loads(json.dumps(message)))

    def last(self, kind: str) -> dict[str, Any]:
        return [m for m in self.messages if m["type"] == kind][-1]


async def _connected(hub: Hub, passcode: str, token: str) -> Browser:
    browser = Browser()
    browser.connection = await hub.connect(passcode, token, browser.send)
    return browser


def _settings(cfg: WebConfig) -> dict[str, Any]:
    return {"ruleset": cfg.default_ruleset, "points_limit": cfg.points_presets[0],
            "play_area": cfg.play_area_presets[0]}


def _fleet(cfg: WebConfig, seat: int) -> dict[str, Any]:
    rules = fleet_rules(cfg.default_ruleset)
    faction = rules.factions[seat]
    return {"type": "fleet", "faction": faction, "cards": list(auto_fleet(faction, cfg.points_presets[0], rules))}


def _pending(message: dict[str, Any]) -> dict[str, Any] | None:
    return message["view"]["scene"]["pending"]


async def _previews(hub: Hub, passcode: str, token: str, browser: Browser) -> tuple[dict[str, Any], dict[str, Any]]:
    """A legal and an illegal preview for the course decision ``browser`` is looking at."""
    limits = browser.last("game")["view"]["course"]

    async def ask(clicks: list[int], side: str) -> dict[str, Any]:
        await hub.handle(passcode, token, {"type": "preview", "clicks": clicks, "side": side},
                         connection=browser.connection)
        return browser.last("preview")

    illegal = await ask([most + 1 for most in limits["max_clicks"]], limits["sides"][0])
    assert not illegal["result"]["legal"] and illegal["result"]["planned"] is not None
    for side in limits["sides"]:
        for clicks in itertools.product(*(range(-most, most + 1) for most in limits["max_clicks"])):
            legal = await ask(list(clicks), side)
            if legal["result"]["legal"]:
                return legal, illegal
    raise AssertionError("no course of the tool was legal")


async def _two_people(hub: Hub, cfg: WebConfig, made: dict[str, Any], tokens: set[str]) -> None:
    """A whole game between two people who answer at random: the lobby, fleets, setup, the game, its summary."""
    pick = random.Random(SEED)
    seat = await hub.create(_settings(cfg), NAMES[HOST_SEAT])
    passcode = seat["passcode"]
    host = await _connected(hub, passcode, seat["token"])
    made["lobby-open"] = host.last("lobby")
    assert made["lobby-open"]["lobby"]["stage"] == Stage.LOBBY
    held = [seat["token"], (await hub.join(passcode, NAMES[GUEST_SEAT], "a visitor"))["token"]]
    tokens.update(held)
    browsers = [host, await _connected(hub, passcode, held[GUEST_SEAT])]

    # A fleet over the points limit: saved, and the lobby says what is wrong with it.
    legal = _fleet(cfg, HOST_SEAT)
    costs = {card.id: card.points for card in catalog()}
    too_many = cfg.points_presets[0] // min(costs[card] for card in legal["cards"]) + 1
    assert too_many <= cfg.fleet_max_cards
    cheapest = min(legal["cards"], key=lambda card: costs[card])
    await hub.handle(passcode, held[HOST_SEAT], {**legal, "cards": [cheapest] * too_many})
    made["lobby-fleets"] = host.last("lobby")
    shown = made["lobby-fleets"]["lobby"]
    assert shown["stage"] == Stage.FLEETS and shown["problems"] and shown["seats"][HOST_SEAT]["fleet"]
    assert "fleet" not in shown["seats"][GUEST_SEAT]  # the other side's fleet is hidden while fleets are built

    for player in PLAYERS:
        await hub.handle(passcode, held[player], _fleet(cfg, player))
        await hub.handle(passcode, held[player], {"type": "ready", "ready": True})
    await hub.handle(passcode, held[host.last("setup")["setup"]["to_place"]], {"type": "auto_place"})
    made["setup"] = host.last("setup")
    assert made["setup"]["setup"]["ships"] and made["setup"]["setup"]["next"] is not None
    while (room := hub.room(passcode)) is None:
        await hub.handle(passcode, held[host.last("setup")["setup"]["to_place"]], {"type": "auto_place"})

    while not room.over:
        player = room.waiting_on
        assert player is not None
        mine, theirs = browsers[player].last("game"), browsers[1 - player].last("game")
        pending = _pending(mine)
        assert pending is not None and pending["type"] == "decision" and pending["player"] == player
        if pending["is_course"]:
            if "game-course" not in made and mine["view"]["course"]["speed"] > 0:
                made["game-course"] = mine
                made["preview-legal"], made["preview-illegal"] = await _previews(hub, passcode, held[player],
                                                                                 browsers[player])
        else:
            made.setdefault("game-decision", mine)
        if _pending(theirs)["options"] is None:  # type: ignore[index]
            made.setdefault("game-hidden", theirs)
        elif theirs["view"]["scene"]["trace"] is not None:
            made.setdefault("game-opponent", theirs)
        await hub.handle(passcode, held[player], {"type": "answer", "option": pick.randrange(len(pending["options"])),
                                                  "answered": mine["view"]["answered"]})
    made["game-over"] = host.last("game")
    made["summary"] = host.last("summary")
    assert "course" in made["game-course"]["view"] and "course" not in made["game-opponent"]["view"]
    assert made["game-over"]["view"]["scene"]["result"] is not None and made["summary"]["summary"]["finished"]


async def _person_and_bot(hub: Hub, cfg: WebConfig, made: dict[str, Any], tokens: set[str]) -> None:
    """A person who fills the other seat with the bot: the lobby with a bot in it, ``thinking`` and ``error``."""
    seat = await hub.create(_settings(cfg), NAMES[HOST_SEAT])
    passcode, token = seat["passcode"], seat["token"]
    tokens.add(token)
    browser = await _connected(hub, passcode, token)
    await hub.handle(passcode, token, {"type": "ready", "ready": True})  # refused: there is no fleet yet
    made["error"] = browser.last("error")
    await hub.handle(passcode, token, {"type": "set_bot", "seat": GUEST_SEAT, "bot": BOT,
                                       "faction": fleet_rules(cfg.default_ruleset).factions[GUEST_SEAT]})
    made["lobby-with-bot"] = browser.last("lobby")
    assert made["lobby-with-bot"]["lobby"]["seats"][GUEST_SEAT]["bot"] == BOT
    await hub.handle(passcode, token, _fleet(cfg, HOST_SEAT))
    await hub.handle(passcode, token, {"type": "ready", "ready": True})
    pick = random.Random(SEED)
    while (room := hub.room(passcode)) is None:
        await hub.handle(passcode, token, {"type": "auto_place"})
    await hub.idle()
    while not any(m["type"] == "thinking" for m in browser.messages):  # until the bot has had a decision
        view = browser.last("game")["view"]
        assert not room.over
        await hub.handle(passcode, token, {"type": "answer", "answered": view["answered"],
                                           "option": pick.randrange(len(view["scene"]["pending"]["options"]))})
        await hub.idle()
    made["thinking"] = browser.last("thinking")


async def _removed(hub: Hub, cfg: WebConfig, made: dict[str, Any], tokens: set[str]) -> None:
    """A guest the host removes is told so with ``ended``."""
    seat = await hub.create(_settings(cfg), NAMES[HOST_SEAT])
    passcode = seat["passcode"]
    guest_token = (await hub.join(passcode, NAMES[GUEST_SEAT], "a visitor"))["token"]
    tokens.update((seat["token"], guest_token))
    guest = await _connected(hub, passcode, guest_token)
    await hub.handle(passcode, seat["token"], {"type": "remove_player", "seat": GUEST_SEAT})
    made["ended"] = guest.last("ended")


def _from_server(cfg: WebConfig, folder: Path) -> tuple[dict[str, Any], set[str]]:
    """Every example by its name, fresh from the server, and the seat tokens that were handed out meanwhile."""
    made: dict[str, Any] = {}
    tokens: set[str] = set()
    with TestClient(make_app(cfg, store_root=folder / "app", static_dir=folder / "no-static")) as client:
        made["options"] = client.get("/api/options").json()
        made["catalog"] = client.get("/api/catalog").json()

    async def play() -> None:
        with ThreadPoolExecutor(1) as executor:
            hub = Hub(cfg, Store(folder / "hub"), executor, rng=random.Random(SEED))
            await hub.start()
            await _two_people(hub, cfg, made, tokens)
            await _person_and_bot(hub, cfg, made, tokens)
            await _removed(hub, cfg, made, tokens)
            await hub.shutdown()

    asyncio.run(play())
    return made, tokens


@pytest.fixture(scope="module")
def served(tmp_path_factory: pytest.TempPathFactory) -> tuple[dict[str, Any], set[str]]:
    return _from_server(load_web_config(), tmp_path_factory.mktemp("fixtures"))


# ---- the tests ----

def test_there_is_an_example_of_everything_the_browser_reads(served):
    made, _ = served
    assert set(made) == set(TYPES)
    kinds = {message["type"] for name, message in made.items() if name not in ("options", "catalog")}
    assert kinds == {"lobby", "setup", "game", "summary", "ended", "thinking", "preview", "error"}  # the hub's list


def test_no_seat_token_is_in_an_example(served):
    """A token is a seat's secret: the server sends it only as the answer to creating or joining a game, and no
    example is one of those."""
    made, tokens = served
    assert tokens
    for name, payload in made.items():
        text = json.dumps(payload)
        assert not any(token in text for token in tokens), name
        assert '"token"' not in text and '"host_token"' not in text, name


def test_examples_are_the_same_each_time(served, tmp_path):
    again, _ = _from_server(load_web_config(), tmp_path)
    assert again == served[0]


@pytest.mark.parametrize("name", sorted(TYPES))
def test_committed_example_has_the_structure_the_server_sends(served, name):
    made, _ = served
    if os.environ.get(WRITE_ENV):
        FIXTURES_DIR.mkdir(parents=True, exist_ok=True)
        _file(name).write_text(_module(name, made[name]), encoding="utf-8")
    assert _file(name).is_file(), f"{_file(name)} is missing; see this module's docstring"
    differences = _differences(_shape(_read(name)), _shape(made[name]))
    assert not differences, (f"{name}: the server no longer sends what {_file(name).name} holds.\n  "
                             + "\n  ".join(differences) + "\nSee this module's docstring for what to do.")


def test_the_index_names_every_example_and_none_is_left_over():
    if os.environ.get(WRITE_ENV):
        _file(INDEX).write_text(_index(), encoding="utf-8")
    assert {path.stem for path in FIXTURES_DIR.glob("*.ts")} == {*TYPES, INDEX}
    assert _file(INDEX).read_text(encoding="utf-8") == _index()


def test_a_changed_structure_is_noticed():
    """The comparison itself: values and lengths may differ, keys and kinds of value may not."""
    old = {"seats": [{"name": "Ada", "fleet": ["a"]}, {"name": "", "bot": None}], "n": 1, "events": [{"data": 1}]}
    same = {"seats": [{"name": "x", "bot": None}, {"name": "y", "fleet": []}, {"name": "z", "fleet": ["b", "c"]}],
            "n": 2.5, "events": [{"data": {"anything": []}}]}
    assert not _differences(_shape(old), _shape(same))
    renamed = {**same, "seats": [{"title": "x", "bot": None, "fleet": ["a"]}]}
    assert any("seats[].title: new" in line for line in _differences(_shape(old), _shape(renamed)))
    assert any("seats[].name: no longer sent" in line for line in _differences(_shape(old), _shape(renamed)))
    retyped = {**same, "n": "2"}
    assert _differences(_shape(old), _shape(retyped)) == ["n: was number, is now text"]
    added = {**same, "more": True}
    assert _differences(_shape(old), _shape(added)) == ["more: new"]
    assert _read_back({"a": [1, [2, 3]], "b": {"c": "d" * LINE_CHARS, "e": []}})


def _read_back(payload: Any) -> bool:
    """Whether ``payload`` survives being written the way the files are."""
    return json.loads(_written(payload)) == payload
