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

What is not compared: the ``data`` of an event, the values of a decision's ``context`` and an option's
``payload`` (the page treats all three as unknown), since which of them a game holds depends on how it went.

A type is only checked where an example has a value, so the examples must show both sides of everything that
can be absent. ``NULLABLE`` lists every field ``types.ts`` types as ``| null``: each must be seen as null and
with a value somewhere in the examples, a null anywhere else fails, and so does a ``| null`` in ``types.ts``
that is not in the list. ``ALWAYS_EMPTY`` does the same for lists no example fills. A field that turns out
never to be null on the wire is typed without null instead (``NEVER`` says which, and a test holds every
message the browsers were sent while the examples were made to it).

Some examples need the server to be in a state a browser cannot bring about by itself; they are made with the
real code all the same, and each says how: ``setup-done`` (the game could not be saved when the last ship went
down), ``ended-by-update``, ``lobby-ended-by-update`` and ``finished-unreplayable`` (the hub was started again
after the saved games' rules had changed), ``options-plain-bot`` (settings whose default bot has no play styles),
``lobby-timed``, ``game-timed`` and ``game-timed-out`` (a hub whose time the test sets).
"""

from __future__ import annotations

import asyncio
import itertools
import json
import os
import random
import re
from collections.abc import Sequence
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field, replace
from pathlib import Path
from typing import Any

import pytest
from starlette.testclient import TestClient

from armada.rules.blocks import BLOCK_CHOICE, LOSE_MOST_SHIELDED_ZONE, REDIRECT_AMOUNT, REMOVE_DIE_TO_ROLL
from armada.rules.flow.activation import CLEAR_RAID_TOKENS
from armada.rules.flow.attack import SPEND_ACCURACY, SPEND_DEFENSE_TOKEN, STANDARD
from armada.rules.flow.squadron_activation import ATTACK, SQUADRON_ACTION, SQUADRON_MOVE
from armada.rules.flow.squadron_overlap import PLACE_SQUADRON
from armada.rules.flow.squadron_phase import ACTIVATE_SQUADRON
from armada.rules.windows import DONE, USE_EFFECT
from armada.view.log import TIME_RAN_OUT
from armada.web.app import make_app
from armada.web.config import WebConfig, load_web_config
from armada.web.fleets import catalog, fleet_rules
from armada.web.hub import Hub
from armada.web.lobby import GUEST_SEAT, HOST_SEAT, Stage
from armada.web.store import RECORD_FILE, Store
from tests.web.sentences import is_sentence

FIXTURES_DIR = Path(__file__).resolve().parents[2] / "web" / "src" / "lib" / "fixtures"
TYPES_FILE = FIXTURES_DIR.parent / "types.ts"
WRITE_ENV = "ARMADA_WRITE_FIXTURES"  # set (to anything) to write the files instead of checking them
SEED = 20261220  # of the hub (passcodes, game seeds) and of the answers the people give
BOT = "random"
# By seat, in place of an automatic fleet: the front end's tests name these ships, so more cards must not change them.
FLEETS = (("victory-ii-class-star-destroyer",) * 2, ("nebulon-b-escort-frigate",) * 3)
# The names of those ships by seat, in the games of the examples with named ships (``_game_that_cannot_start`` and
# ``_face_up_card``); in every other game no ship has one: the front end's tests call the ships by their classes.
SHIP_NAMES = (("", "Relentless"), ("", "", "Redemption"))
# By seat, the ships and the squadrons of the example with squadrons (``setup-squadrons``).
SQUADRON_FLEETS = ((["victory-ii-class-star-destroyer"], ["tie-fighter-squadron", "tie-bomber-squadron"] * 2),
                   (["nebulon-b-escort-frigate"] * 2, ["x-wing-squadron", "y-wing-squadron", "a-wing-squadron"]))
PLAYERS = (HOST_SEAT, GUEST_SEAT)
NAMES = ("Ada", "Grace")
LINE_CHARS = 110  # a list or object that fits in this many characters is written on one line

# Every example and its type in web/src/lib/types.ts.
TYPES = {
    "options": "Options",
    "options-plain-bot": "Options",  # the default bot has no play styles
    "catalog": "Catalog",
    "lobby-open": "ServerMessageOf<'lobby'>",
    "lobby-fleets": "ServerMessageOf<'lobby'>",
    "lobby-with-bot": "ServerMessageOf<'lobby'>",
    "lobby-setup": "ServerMessageOf<'lobby'>",
    "lobby-playing": "ServerMessageOf<'lobby'>",
    "lobby-timed": "ServerMessageOf<'lobby'>",  # a game with a move timer
    "lobby-finished": "ServerMessageOf<'lobby'>",
    "lobby-ended-by-update": "ServerMessageOf<'lobby'>",
    "setup": "ServerMessageOf<'setup'>",
    "setup-named": "ServerMessageOf<'setup'>",  # ships with names, among them the one to place next
    "setup-squadrons": "ServerMessageOf<'setup'>",  # some squadrons are on the table and some still to come
    "setup-done": "ServerMessageOf<'setup'>",  # every ship placed, but the game could not be started
    "game-decision": "ServerMessageOf<'game'>",  # your own, about one ship
    "game-fleet-decision": "ServerMessageOf<'game'>",  # your own, about no ship in particular
    "game-hidden": "ServerMessageOf<'game'>",
    "game-course": "ServerMessageOf<'game'>",
    "game-opponent": "ServerMessageOf<'game'>",
    "game-dial-revealed": "ServerMessageOf<'game'>",  # a ship shows its command dial
    "game-faceup": "ServerMessageOf<'game'>",  # a ship has a face-up damage card
    "game-effect": "ServerMessageOf<'game'>",  # your own: whether to use a rule that applies now (a command)
    "game-attack": "ServerMessageOf<'game'>",  # mid-attack, dice in the pool: the attacker may spend an accuracy
    "game-defense-token": "ServerMessageOf<'game'>",  # mid-attack: you are the defender choosing a defense token
    "game-attack-damage": "ServerMessageOf<'game'>",  # mid-attack: the damage is totaled, a critical effect chosen
    "game-attack-target": "ServerMessageOf<'game'>",  # your own: which ship to attack from a hull zone
    "game-defending-zone": "ServerMessageOf<'game'>",  # your own: which hull zone to attack; each has its range
    "game-speed": "ServerMessageOf<'game'>",  # your own: a navigate command changes the ship's speed
    "game-yaw": "ServerMessageOf<'game'>",  # your own: a navigate command adds a click at a joint of the tool
    "game-damage-choice": "ServerMessageOf<'game'>",  # your own: a choice a face-up damage card asks of you
    "game-timed": "ServerMessageOf<'game'>",  # with a move timer, against a bot: your clock runs
    "game-timed-out": "ServerMessageOf<'game'>",  # your time ran out (the log says so); the bot is to move
    "game-squadron-choice": "ServerMessageOf<'game'>",  # your own: which squadron to activate in the squadron phase
    "game-squadron-action": "ServerMessageOf<'game'>",  # your own: what the activated squadron does
    "game-squadron-move": "ServerMessageOf<'game'>",  # your own: where a squadron goes, a free spot
    "game-squadron-place": "ServerMessageOf<'game'>",  # your own: where to put a squadron the other's ship moved over
    "game-squadron-attack": "ServerMessageOf<'game'>",  # mid-attack, squadron on squadron: you defend with a token
    "game-raid-tokens": "ServerMessageOf<'game'>",  # your own: whether to be rid of a raid token, and how
    "game-over": "ServerMessageOf<'game'>",
    "game-over-whole": "ServerMessageOf<'game'>",  # the same seat connecting again: the whole log, from line 0
    "preview-legal": "ServerMessageOf<'preview'>",
    "preview-illegal": "ServerMessageOf<'preview'>",  # not legal, but the tool can be drawn
    "preview-undrawable": "ServerMessageOf<'preview'>",  # not legal, and nothing to draw
    "preview-spot-legal": "ServerMessageOf<'preview_spot'>",  # it engages an enemy there, and could attack one
    "preview-spot-illegal": "ServerMessageOf<'preview_spot'>",
    "thinking": "ServerMessageOf<'thinking'>",
    "error": "ServerMessageOf<'error'>",
    "ended": "ServerMessageOf<'ended'>",  # removed by the host
    "ended-by-update": "ServerMessageOf<'ended'>",
    "summary": "ServerMessageOf<'summary'>",
    "summary-squadrons": "ServerMessageOf<'summary'>",  # of a game with squadrons, some of which were lost
    # Everything a connection is sent for a finished game that can no longer be replayed: no ``game`` message.
    "finished-unreplayable": "ServerMessage[]",
}
HTTP_EXAMPLES = {"options": "options", "options-plain-bot": "options", "catalog": "catalog"}  # name -> what it answers
MESSAGE_KINDS = {"lobby", "setup", "game", "summary", "ended", "thinking", "preview", "preview_spot",
                 "error"}  # the hub's list

# Every field types.ts types as ``| null``, by where it is in a message of a kind (or in an HTTP answer): each
# must be seen both null and with a value somewhere in the examples. "[]" is any item of a list.
NULLABLE = {
    "catalog: cards[].keywords[].value",
    "options: defaults.bot_style",
    "lobby: lobby.settings.move_seconds",
    "lobby: lobby.seats[].bot",
    "setup: setup.obstacles[].circle",
    "setup: setup.to_place",
    "setup: setup.next",
    "setup: setup.next.given_name",
    "setup: setup.ships[].given_name",
    "game: clock",
    "game: clock.left[]",
    "game: clock.running",
    "game: view.scene.result",
    "game: view.scene.obstacles[].circle",
    "game: view.scene.ships[].given_name",
    "game: view.scene.ships[].dials",
    "game: view.scene.ships[].revealed_dial",
    "game: view.scene.pending",
    "game: view.scene.pending.options",
    "game: view.scene.pending.ship",
    "game: view.scene.pending.spot",
    "game: view.scene.pending.spot.reach_mm",
    "game: view.scene.pending.spot.ship",
    "game: view.scene.trace",
    "game: view.scene.attack",
    "game: view.scene.attack.attacking_zone",
    "game: view.scene.attack.defending_zone",
    "game: view.log[].attacking_zone",
    "game: view.log[].defending_zone",
    "game: view.scene.attack.damage",
    "game: view.scene.attack.critical",
    "preview: side",
    "preview: result.reason",
    "preview: result.option_index",
    "preview: result.planned",
    "preview: result.actual",
    "preview_spot: result.reason",
}
# Objects whose keys are names (rulesets, cards): their values are one place, like the items of a list.
BY_NAME = (("catalog", "damage_cards"), ("catalog", "damage_cards", "[]"))
# Lists that no example fills, each with why that is right: the type of their items is then not checked.
ALWAYS_EMPTY: dict[str, str] = {
    "game: view.scene.attack.locked": "no rule of the rulesets locks a die of the pool (the engine has the field "
                                      "for rules to come), so every die's `locked` is false too",
    "game: view.scene.attack.redirects": "damage is redirected at the last decision of an attack: it is suffered "
                                         "and the attack is over before a browser is sent another view",
    "game: view.scene.attack.prevented_criticals": "only a contain token fills it, and no ship of the examples' "
                                                   "fleets has one",
    "setup: setup.left_out_squadrons[]": "a squadron is left out only when the whole setup area is full, which no "
                                         "fleet the rules allow fills",
}
HEADER = ("// Made by tests/web/test_fixtures.py from the real server: do not edit. To make it again:\n"
          f"//   {WRITE_ENV}=1 .venv/bin/pytest -q tests/web/test_fixtures.py\n")
BODY_START = "const fixture: {type} = "
BODY_END = "\n\nexport default fixture\n"
INDEX = "index"  # the module that names every example: ``import { gameCourse } from './fixtures'``

# Where the page reads a value as unknown, by the end of its path ("[]" is any item of a list).
NOT_COMPARED = (("events", "[]", "data"), ("context", "[]", "[]"), ("options", "[]", "payload"))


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
    imported = kind.split("<")[0].removesuffix("[]")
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


@dataclass
class Play:
    """The server being played, and what comes of it."""

    cfg: WebConfig
    hub: Hub
    store: Store
    made: dict[str, Any] = field(default_factory=dict)  # every example by its name
    tokens: set[str] = field(default_factory=set)  # the seat tokens that were handed out
    browsers: list[Browser] = field(default_factory=list)  # every connection there was

    async def connected(self, passcode: str, token: str) -> Browser:
        browser = Browser()
        self.browsers.append(browser)
        browser.connection = await self.hub.connect(passcode, token, browser.send)
        return browser


@dataclass(frozen=True)
class Served:
    made: dict[str, Any]
    tokens: set[str]
    messages: list[dict[str, Any]]  # every message any browser was sent while the examples were made


def _settings(cfg: WebConfig) -> dict[str, Any]:
    return {"ruleset": cfg.default_ruleset, "points_limit": cfg.points_presets[0],
            "play_area": cfg.play_area_presets[0]}


def _fleet(cfg: WebConfig, seat: int) -> dict[str, Any]:
    return {"type": "fleet", "faction": fleet_rules(cfg.default_ruleset).factions[seat], "cards": list(FLEETS[seat])}


def _pending(message: dict[str, Any]) -> dict[str, Any] | None:
    return message["view"]["scene"]["pending"]


def _ships(message: dict[str, Any]) -> list[dict[str, Any]]:
    return message["view"]["scene"]["ships"]


async def _previews(hub: Hub, passcode: str, token: str, browser: Browser) -> dict[str, dict[str, Any]]:
    """The previews of the course decision ``browser`` is looking at: a legal one, one that is not legal but can
    be drawn, and one that cannot even be drawn."""
    limits = browser.last("game")["view"]["course"]

    async def ask(clicks: list[int], side: str | None) -> dict[str, Any]:
        await hub.handle(passcode, token, {"type": "preview", "clicks": clicks, "side": side},
                         connection=browser.connection)
        return browser.last("preview")

    illegal = await ask([most + 1 for most in limits["max_clicks"]], limits["sides"][0])
    assert not illegal["result"]["legal"] and illegal["result"]["planned"] is not None
    undrawable = await ask([], None)  # a joint too few, and no side: there is no course to draw
    assert not undrawable["result"]["legal"] and undrawable["result"]["planned"] is None
    for side in limits["sides"]:
        for clicks in itertools.product(*(range(-most, most + 1) for most in limits["max_clicks"])):
            legal = await ask(list(clicks), side)
            if legal["result"]["legal"]:
                return {"preview-legal": legal, "preview-illegal": illegal, "preview-undrawable": undrawable}
    raise AssertionError("no course of the tool was legal")


async def _two_people(play: Play) -> tuple[str, str]:
    """A whole game between two people who answer at random: the lobby, fleets, setup, the game, its summary.
    Returns the passcode and the host's token."""
    hub, cfg, made = play.hub, play.cfg, play.made
    pick = random.Random(SEED)
    seat = await hub.create(_settings(cfg), NAMES[HOST_SEAT])
    passcode = seat["passcode"]
    host = await play.connected(passcode, seat["token"])
    made["lobby-open"] = host.last("lobby")
    assert made["lobby-open"]["lobby"]["stage"] == Stage.LOBBY
    held = [seat["token"], (await hub.join(passcode, NAMES[GUEST_SEAT], "a visitor"))["token"]]
    play.tokens.update(held)
    browsers = [host, await play.connected(passcode, held[GUEST_SEAT])]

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
    made["lobby-setup"] = host.last("lobby")
    await hub.handle(passcode, held[host.last("setup")["setup"]["to_place"]], {"type": "auto_place"})
    made["setup"] = host.last("setup")
    assert made["setup"]["setup"]["ships"] and made["setup"]["setup"]["next"] is not None
    while (room := hub.room(passcode)) is None:
        await hub.handle(passcode, held[host.last("setup")["setup"]["to_place"]], {"type": "auto_place"})
    made["lobby-playing"] = host.last("lobby")

    while not room.over:
        player = room.waiting_on
        assert player is not None
        mine, theirs = browsers[player].last("game"), browsers[1 - player].last("game")
        pending = _pending(mine)
        assert pending is not None and pending["type"] == "decision" and pending["player"] == player
        if pending["is_course"]:
            if "game-course" not in made and mine["view"]["course"]["speed"] > 0:
                made["game-course"] = mine
                made.update(await _previews(hub, passcode, held[player], browsers[player]))
        elif pending["kind"] == USE_EFFECT and "game-decision" in made:
            made.setdefault("game-effect", mine)
        elif pending["ship"] is not None:
            made.setdefault("game-decision", mine)
        else:
            made.setdefault("game-fleet-decision", mine)
        if _pending(theirs)["options"] is None:  # type: ignore[index]
            made.setdefault("game-hidden", theirs)
        elif theirs["view"]["scene"]["trace"] is not None:
            made.setdefault("game-opponent", theirs)
        if any(ship["revealed_dial"] is not None for ship in _ships(mine)):
            made.setdefault("game-dial-revealed", mine)
        await hub.handle(passcode, held[player], {"type": "answer", "option": pick.randrange(len(pending["options"])),
                                                  "answered": mine["view"]["answered"]})
    made["game-over"] = host.last("game")
    # A new connection is sent the whole log again (``log_from`` 0); the one before was sent it in pieces.
    made["game-over-whole"] = (await play.connected(passcode, held[HOST_SEAT])).last("game")
    assert made["game-over-whole"]["view"]["log_from"] == 0 and made["game-over"]["view"]["log_from"] > 0
    made["summary"] = host.last("summary")
    made["lobby-finished"] = host.last("lobby")
    assert "course" in made["game-course"]["view"] and "course" not in made["game-opponent"]["view"]
    assert made["game-over"]["view"]["scene"]["result"] is not None and made["summary"]["summary"]["finished"]
    stages = {name: made[f"lobby-{name}"]["lobby"]["stage"] for name in ("setup", "playing", "finished")}
    assert stages == {"setup": Stage.SETUP, "playing": Stage.PLAYING, "finished": Stage.FINISHED}
    return passcode, held[HOST_SEAT]


async def _person_and_bot(play: Play) -> tuple[str, str]:
    """A person who fills the other seat with the bot: the lobby with a bot in it, ``thinking`` and ``error``.
    Returns the passcode and the person's token; the game is left as it stands, the person to answer."""
    hub, cfg, made = play.hub, play.cfg, play.made
    seat = await hub.create(_settings(cfg), NAMES[HOST_SEAT])
    passcode, token = seat["passcode"], seat["token"]
    play.tokens.add(token)
    browser = await play.connected(passcode, token)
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
    assert not room.over
    return passcode, token


async def _removed(play: Play) -> None:
    """A guest the host removes is told so with ``ended``."""
    hub = play.hub
    seat = await hub.create(_settings(play.cfg), NAMES[HOST_SEAT])
    passcode = seat["passcode"]
    guest_token = (await hub.join(passcode, NAMES[GUEST_SEAT], "a visitor"))["token"]
    play.tokens.update((seat["token"], guest_token))
    guest = await play.connected(passcode, guest_token)
    await hub.handle(passcode, seat["token"], {"type": "remove_player", "seat": GUEST_SEAT})
    play.made["ended"] = guest.last("ended")


async def _two_people_ready(play: Play, *, named: bool = False,
                            fleets: Sequence[tuple[list[str], list[str]]] | None = None,
                            ) -> tuple[str, list[str], list[Browser]]:
    """Two people with legal fleets, both ready: the table is laid and no ship is placed. With ``named`` the ships
    have their ``SHIP_NAMES``; ``fleets`` are the ships and squadrons by seat, in place of ``FLEETS``."""
    hub, cfg = play.hub, play.cfg
    seat = await hub.create(_settings(cfg), NAMES[HOST_SEAT])
    passcode = seat["passcode"]
    held = [seat["token"], (await hub.join(passcode, NAMES[GUEST_SEAT], "a visitor"))["token"]]
    play.tokens.update(held)
    browsers = [await play.connected(passcode, token) for token in held]
    for player in PLAYERS:
        more: dict[str, Any] = {"names": list(SHIP_NAMES[player])} if named else {}
        if fleets is not None:
            more = {"cards": fleets[player][0], "squadrons": fleets[player][1]}
        await hub.handle(passcode, held[player], {**_fleet(cfg, player), **more})
        await hub.handle(passcode, held[player], {"type": "ready", "ready": True})
    return passcode, held, browsers


FACE_UP_GAMES = 8  # games played, at most, until a damage card is dealt face up


async def _face_up_card(play: Play) -> None:
    """More games, some of whose ships have names, played until a ship has a face-up damage card. The players answer
    at random, except that an attacker always takes the standard critical effect (the first damage card face up)."""
    hub = play.hub
    pick = random.Random(SEED)
    for _ in range(FACE_UP_GAMES):
        passcode, held, browsers = await _two_people_ready(play, named=True)
        while (room := hub.room(passcode)) is None:
            await hub.handle(passcode, held[browsers[0].last("setup")["setup"]["to_place"]], {"type": "auto_place"})
        while not room.over:
            if any(ship["faceup"] for ship in _ships(browsers[HOST_SEAT].last("game"))):
                play.made["game-faceup"] = browsers[HOST_SEAT].last("game")
                return
            decision, player = room.game.current(), room.waiting_on
            standard = [index for index, option in enumerate(decision.options) if option.payload == STANDARD]
            option = standard[0] if standard else pick.randrange(len(decision.options))
            await hub.handle(passcode, held[player], {"type": "answer", "option": option, "answered": room.answered})
    raise AssertionError("no game dealt a damage card face up")


ATTACK_EXAMPLES = ("game-attack", "game-defense-token", "game-attack-damage")
# Decisions of the same games, each the view of the player deciding, by the decision's kind.
OWN_DECISIONS = {"attack_target": "game-attack-target", "defending_zone": "game-defending-zone",
                 "change_speed": "game-speed", "add_yaw": "game-yaw"}
ATTACK_SEED = SEED + 103  # of the answers in those games: the front end's tests rely on how the attacks go
ATTACK_GAMES = 8  # games played, at most, until every example of an attack has come up


def _keen(decision: Any, pick: random.Random) -> int:
    """The option of someone who uses everything an attack offers: the attacker spends accuracies and takes the
    standard critical effect, the defender spends defense tokens and redirects all the damage they can; any
    other decision is answered at random."""
    payloads = [option.payload for option in decision.options]
    if decision.kind in (SPEND_ACCURACY, SPEND_DEFENSE_TOKEN):
        return pick.choice([index for index, payload in enumerate(payloads) if payload != DONE])
    if decision.kind == REDIRECT_AMOUNT:
        return len(payloads) - 1
    if STANDARD in payloads:
        return payloads.index(STANDARD)
    return pick.randrange(len(payloads))


async def _attacks(play: Play) -> None:
    """Games played until the three views of an attack have come up, each the view of the player deciding:
    dice in the pool and an accuracy to spend; the defender choosing a defense token after an accuracy locked
    one; and the damage totaled with a critical effect chosen (the defender says how much to redirect). The
    decisions of ``OWN_DECISIONS`` are kept on the way, when they come up first."""
    hub, made = play.hub, play.made
    pick = random.Random(ATTACK_SEED)
    wanted = (*ATTACK_EXAMPLES, *OWN_DECISIONS.values())
    for _ in range(ATTACK_GAMES):
        passcode, held, browsers = await _two_people_ready(play)
        while (room := hub.room(passcode)) is None:
            await hub.handle(passcode, held[browsers[0].last("setup")["setup"]["to_place"]], {"type": "auto_place"})
        while not room.over and not all(name in made for name in wanted):
            decision, player = room.game.current(), room.waiting_on
            mine = browsers[player].last("game")
            if decision.kind in OWN_DECISIONS:
                made.setdefault(OWN_DECISIONS[decision.kind], mine)
            attack = mine["view"]["scene"]["attack"]
            if attack is not None and attack["pool"]:
                if decision.kind == SPEND_ACCURACY:
                    made.setdefault("game-attack", mine)
                defender = next(ship for ship in _ships(mine) if ship["uid"] == attack["defender"])
                if decision.kind == SPEND_DEFENSE_TOKEN and attack["locked_tokens"] and player == defender["owner"]:
                    made.setdefault("game-defense-token", mine)
                if attack["damage"] is not None and attack["critical"] is not None and attack["spent_tokens"]:
                    made.setdefault("game-attack-damage", mine)
            await hub.handle(passcode, held[player], {"type": "answer", "option": _keen(decision, pick),
                                                      "answered": room.answered})
        if all(name in made for name in wanted):
            return
    raise AssertionError(f"no game showed {[name for name in wanted if name not in made]}")


# The choices damage cards ask (``block_choice`` prompts of their own), any of which makes ``game-damage-choice``.
DAMAGE_CHOICES = (REMOVE_DIE_TO_ROLL, LOSE_MOST_SHIELDED_ZONE)
# They are rare (a few games in a hundred), so these games have a hub of their own, with a seed (of the hub and of
# the answers) whose first game has one: the first of the seeds after ``SEED`` that does, tried in turn.
DAMAGE_CHOICE_SEED = SEED + 23
DAMAGE_CHOICE_GAMES = 4  # games played, at most, until a damage card asks for a choice


async def _damage_choice(play: Play) -> None:
    """Games played as ``_attacks`` plays them until a face-up damage card asks its ship's owner to choose
    (which die to leave out of the roll, or which of the tied hull zones loses its shields): their view then.
    ``play.hub`` is a hub of its own, seeded with ``DAMAGE_CHOICE_SEED``."""
    hub = play.hub
    pick = random.Random(DAMAGE_CHOICE_SEED)
    for _ in range(DAMAGE_CHOICE_GAMES):
        passcode, held, browsers = await _two_people_ready(play)
        while (room := hub.room(passcode)) is None:
            await hub.handle(passcode, held[browsers[0].last("setup")["setup"]["to_place"]], {"type": "auto_place"})
        while not room.over:
            decision, player = room.game.current(), room.waiting_on
            if decision.kind == BLOCK_CHOICE and decision.prompt in DAMAGE_CHOICES:
                play.made["game-damage-choice"] = browsers[player].last("game")
                return
            await hub.handle(passcode, held[player], {"type": "answer", "option": _keen(decision, pick),
                                                      "answered": room.answered})
    raise AssertionError(f"no game had a damage card that asks for one of {DAMAGE_CHOICES}")


# The ships and squadrons, by seat, of the games with squadrons that are played: between them a squadron with defense
# tokens and one that gives raid tokens.
FLYING_FLEETS = ((["victory-ii-class-star-destroyer"],
                  ["mandalorian-gauntlet-fighter"] * 2 + ["tie-interceptor-squadron", "tie-fighter-squadron"]),
                 (["nebulon-b-escort-frigate"] * 2, ["corran-horn", "x-wing-squadron", "y-wing-squadron"]))
FLYING_SEED = SEED + 2  # of the hub of those games and of the answers in them
FLYING_GAMES = 8  # games played, at most, until every example of ``FLYING_DECISIONS`` has come up
FLYING_DECISIONS = {ACTIVATE_SQUADRON: "game-squadron-choice", SQUADRON_ACTION: "game-squadron-action",
                    SQUADRON_MOVE: "game-squadron-move", PLACE_SQUADRON: "game-squadron-place",
                    CLEAR_RAID_TOKENS: "game-raid-tokens"}


def _eager(decision: Any, pick: random.Random) -> int:
    """The option of someone who fights with squadrons: they attack when they can, ships first, use every keyword and
    fly somewhere when they move; any other decision is answered at random."""
    payloads = [option.payload for option in decision.options]
    if decision.kind == SQUADRON_ACTION:
        return payloads.index((ATTACK,)) if (ATTACK,) in payloads else 0
    if decision.kind == USE_EFFECT:
        return 0
    if decision.kind == SQUADRON_MOVE:
        return pick.randrange(min(1, len(payloads) - 1), len(payloads))  # the first is to stay
    return pick.randrange(len(payloads))


async def _spot_previews(hub: Hub, passcode: str, token: str, browser: Browser) -> dict[str, dict[str, Any]]:
    """The previews of the move ``browser`` is looking at: of a suggested spot from which the squadron engages an
    enemy and could attack one, when there is such a spot, and of the spot of another squadron, which is not free."""
    scene = browser.last("game")["view"]["scene"]

    async def preview(x: float, y: float) -> dict[str, Any]:
        await hub.handle(passcode, token, {"type": "preview_spot", "x": x, "y": y})
        return browser.last("preview_spot")

    for option in scene["pending"]["options"]:
        legal = await preview(option["x"], option["y"])
        if legal["result"]["engages"] and legal["result"]["attacks"]:
            taken = next(s for s in scene["squadrons"] if s["uid"] in legal["result"]["engages"])
            return {"preview-spot-legal": legal, "preview-spot-illegal": await preview(*taken["centre"])}
    return {}


async def _flying(play: Play) -> None:
    """Whole games with squadrons, played until each decision of ``FLYING_DECISIONS`` has come up, a squadron has been
    attacked by another with a defense token to spend, a squadron could move to where it engages an enemy, and a game
    in which squadrons were lost has ended: the view of the player deciding each time, the previews of that move, and
    the summary. ``play.hub`` is a hub of its own, seeded with ``FLYING_SEED``."""
    hub, made = play.hub, play.made
    pick = random.Random(FLYING_SEED)
    wanted = {*FLYING_DECISIONS.values(), "game-squadron-attack", "summary-squadrons", "preview-spot-legal"}
    for _ in range(FLYING_GAMES):
        passcode, held, browsers = await _two_people_ready(play, fleets=FLYING_FLEETS)
        while (room := hub.room(passcode)) is None:
            await hub.handle(passcode, held[browsers[0].last("setup")["setup"]["to_place"]], {"type": "auto_place"})
        while not room.over:
            decision, player = room.game.current(), room.waiting_on
            mine = browsers[player].last("game")
            if decision.kind in FLYING_DECISIONS:
                made.setdefault(FLYING_DECISIONS[decision.kind], mine)
            attack = mine["view"]["scene"]["attack"]
            if decision.kind == SPEND_DEFENSE_TOKEN and attack["attacking_zone"] is attack["defending_zone"] is None:
                made.setdefault("game-squadron-attack", mine)
            if decision.kind == SQUADRON_MOVE and "preview-spot-legal" not in made:
                made.update(await _spot_previews(hub, passcode, held[player], browsers[player]))
            await hub.handle(passcode, held[player], {"type": "answer", "option": _eager(decision, pick),
                                                      "answered": room.answered})
        summary = browsers[HOST_SEAT].last("summary")
        if any(summary["summary"]["squadrons_lost"]):
            made.setdefault("summary-squadrons", summary)
        if wanted <= set(made):
            return
    raise AssertionError(f"no game showed {sorted(wanted - set(made))}")


TIMER_SEED = SEED + 1  # of the hub of the game with a move timer
MOVE_SECONDS = 60
TIME_USED = 12.34  # seconds, of the person's clock in ``game-timed``


async def _move_timer(play: Play, now: list[float]) -> None:
    """A game with a move timer between a person and the bot: the person's clock while it runs, and the view that
    tells their time ran out while it is the bot who must move. ``play.hub`` is a hub of its own whose time is the one
    item of ``now``."""
    hub, cfg, made = play.hub, play.cfg, play.made
    seat = await hub.create({**_settings(cfg), "move_seconds": MOVE_SECONDS}, NAMES[HOST_SEAT])
    passcode, token = seat["passcode"], seat["token"]
    play.tokens.add(token)
    browser = await play.connected(passcode, token)
    await hub.handle(passcode, token, {"type": "set_bot", "seat": GUEST_SEAT, "bot": BOT,
                                       "faction": fleet_rules(cfg.default_ruleset).factions[GUEST_SEAT]})
    await hub.handle(passcode, token, _fleet(cfg, HOST_SEAT))
    await hub.handle(passcode, token, {"type": "ready", "ready": True})
    while (room := hub.room(passcode)) is None:
        await hub.handle(passcode, token, {"type": "auto_place"})
    await hub.idle()
    now[0] += TIME_USED
    back = await play.connected(passcode, token)
    made["lobby-timed"], made["game-timed"] = back.last("lobby"), back.last("game")
    assert made["game-timed"]["clock"] == {"seconds": MOVE_SECONDS, "left": [round(MOVE_SECONDS - TIME_USED, 1), None],
                                           "running": HOST_SEAT}

    def bot_after_a_timeout(message: dict[str, Any]) -> bool:
        return (message["type"] == "game" and message["clock"] is not None and message["clock"]["running"] is None
                and any(line["kind"] == TIME_RAN_OUT for line in message["view"]["log"]))

    while not any(bot_after_a_timeout(message) for message in browser.messages):
        assert not room.over
        now[0] += MOVE_SECONDS + cfg.move_timer_grace_seconds
        await hub.check_clock(passcode)
        await hub.idle()
    made["game-timed-out"] = next(message for message in browser.messages if bot_after_a_timeout(message))


async def _game_that_cannot_start(play: Play) -> None:
    """Some of the ships have names, the last one placed among them (``setup-named``: the table just before). It goes
    down, but the game cannot be saved (the disk is full, say): the players are told something went wrong and are
    sent the table again, with every ship on it and nobody to place."""
    hub = play.hub
    passcode, held, browsers = await _two_people_ready(play, named=True)
    table = lambda: browsers[HOST_SEAT].last("setup")["setup"]  # noqa: E731
    while sum(len(cards) for cards in table()["unplaced"]) > 1:
        await hub.handle(passcode, held[table()["to_place"]], {"type": "auto_place"})
    play.made["setup-named"] = browsers[HOST_SEAT].last("setup")
    assert table()["next"]["given_name"] == SHIP_NAMES[GUEST_SEAT][-1]

    def disk_full(*args: Any) -> None:
        raise OSError("no space left on device")

    play.store.save_game = disk_full  # type: ignore[method-assign]
    try:
        await hub.handle(passcode, held[table()["to_place"]], {"type": "auto_place"})
    finally:
        del play.store.save_game  # type: ignore[attr-defined]
    play.made["setup-done"] = browsers[HOST_SEAT].last("setup")
    shown = table()
    assert shown["done"] and shown["next"] is None and shown["to_place"] is None and hub.room(passcode) is None


async def _squadrons(play: Play) -> None:
    """Fleets with squadrons, put down automatically until the first squadrons are on the table."""
    hub, cfg = play.hub, play.cfg
    seat = await hub.create(_settings(cfg), NAMES[HOST_SEAT])
    passcode = seat["passcode"]
    held = [seat["token"], (await hub.join(passcode, NAMES[GUEST_SEAT], "a visitor"))["token"]]
    play.tokens.update(held)
    browser = await play.connected(passcode, held[HOST_SEAT])
    for player, (ships, squadrons) in enumerate(SQUADRON_FLEETS):
        await hub.handle(passcode, held[player], {**_fleet(cfg, player), "cards": ships, "squadrons": squadrons})
        await hub.handle(passcode, held[player], {"type": "ready", "ready": True})
    while not browser.last("setup")["setup"]["squadrons"]:
        await hub.handle(passcode, held[browser.last("setup")["setup"]["to_place"]], {"type": "auto_place"})
    play.made["setup-squadrons"] = browser.last("setup")
    assert all(browser.last("setup")["setup"]["unplaced_squadrons"])


def _rules_changed(folder: Path, passcode: str) -> None:
    """The saved game of ``passcode`` as an update of the rules leaves it: made under rules that are no more."""
    path = folder / passcode / RECORD_FILE
    record = json.loads(path.read_text(encoding="utf-8"))
    assert record["ruleset_hash"]
    path.write_text(json.dumps({**record, "ruleset_hash": "the rules before the update"}), encoding="utf-8")


async def _after_an_update(play: Play, finished: tuple[str, str], playing: tuple[str, str]) -> None:
    """What the players of a finished game and of a game still being played are sent when they come back after
    the server was started again with changed rules. ``play.hub`` is that new server."""
    back = await play.connected(*finished)
    play.made["finished-unreplayable"] = list(back.messages)
    assert [m["type"] for m in back.messages] == ["lobby", "summary"]  # no game to show, only its result
    back = await play.connected(*playing)
    assert [m["type"] for m in back.messages] == ["lobby", "ended"]
    play.made["lobby-ended-by-update"], play.made["ended-by-update"] = back.messages
    assert back.messages[0]["lobby"]["stage"] == Stage.ENDED_BY_UPDATE


def _from_server(cfg: WebConfig, folder: Path) -> Served:
    """Every example by its name, fresh from the server."""
    made: dict[str, Any] = {}
    with TestClient(make_app(cfg, store_root=folder / "app", static_dir=folder / "no-static")) as client:
        made["options"] = client.get("/api/options").json()
        made["catalog"] = client.get("/api/catalog").json()
    plain = next(bot["name"] for bot in made["options"]["bots"] if not bot["styles"])
    plain_cfg = replace(cfg, default_bot=plain, default_bot_style="")
    with TestClient(make_app(plain_cfg, store_root=folder / "app-plain", static_dir=folder / "no-static")) as client:
        made["options-plain-bot"] = client.get("/api/options").json()

    async def serve() -> Play:
        with ThreadPoolExecutor(1) as executor:
            store = Store(folder / "hub")
            play = Play(cfg, Hub(cfg, store, executor, rng=random.Random(SEED)), store, made)
            await play.hub.start()
            finished = await _two_people(play)
            playing = await _person_and_bot(play)
            await _removed(play)
            await _face_up_card(play)
            await _game_that_cannot_start(play)
            await _attacks(play)
            await _squadrons(play)  # the last game made, so the examples made before keep their values
            await play.hub.shutdown()

            play.hub = Hub(cfg, Store(folder / "hub-damage"), executor, rng=random.Random(DAMAGE_CHOICE_SEED))
            await play.hub.start()
            await _damage_choice(play)
            await play.hub.shutdown()

            play.hub = Hub(cfg, Store(folder / "hub-flying"), executor, rng=random.Random(FLYING_SEED))
            await play.hub.start()
            await _flying(play)
            await play.hub.shutdown()

            now = [0.0]
            play.hub = Hub(cfg, Store(folder / "hub-timer"), executor, rng=random.Random(TIMER_SEED),
                           clock=lambda: now[0])
            await play.hub.start()
            await _move_timer(play, now)
            await play.hub.shutdown()

            for passcode, _ in (finished, playing):
                _rules_changed(folder / "hub", passcode)
            play.hub = Hub(cfg, store, executor, rng=random.Random(SEED))
            await play.hub.start()
            await _after_an_update(play, finished, playing)
            await play.hub.shutdown()
        return play

    play = asyncio.run(serve())
    return Served(made, play.tokens, [message for browser in play.browsers for message in browser.messages])


@pytest.fixture(scope="module")
def served(tmp_path_factory: pytest.TempPathFactory) -> Served:
    return _from_server(load_web_config(), tmp_path_factory.mktemp("fixtures"))


def _messages(made: dict[str, Any]) -> list[tuple[str, Any]]:
    """Every example as (what it is an example of, the payload): a message's kind, or an HTTP answer's name."""
    out: list[tuple[str, Any]] = []
    for name, payload in made.items():
        if name in HTTP_EXAMPLES:
            out.append((HTTP_EXAMPLES[name], payload))
        else:
            out += [(message["type"], message) for message in (payload if isinstance(payload, list) else [payload])]
    return out


def _keys(value: Any) -> set[str]:
    """Every key of every object inside ``value``."""
    if isinstance(value, dict):
        return set(value).union(*(_keys(item) for item in value.values()))
    if isinstance(value, list):
        return set().union(*(_keys(item) for item in value))
    return set()


# ---- the tests ----

def test_there_is_an_example_of_everything_the_browser_reads(served):
    assert set(served.made) == set(TYPES)
    kinds = {kind for kind, _ in _messages(served.made)}
    assert kinds == MESSAGE_KINDS | set(HTTP_EXAMPLES.values())
    assert {message["type"] for message in served.messages} == MESSAGE_KINDS


def test_no_seat_token_is_in_an_example(served):
    """A token is a seat's secret: the server sends it only as the answer to creating or joining a game, and no
    example is one of those."""
    assert served.tokens
    for name, payload in served.made.items():
        text = json.dumps(payload)
        assert not any(token in text for token in served.tokens), name
        # nothing is sent under a seat token's names ("token" as a value is the game's word: a defense token)
        assert not {"token", "host_token"} & _keys(payload), name


def test_examples_are_the_same_each_time(served, tmp_path):
    assert _from_server(load_web_config(), tmp_path).made == served.made


@pytest.mark.parametrize("name", sorted(TYPES))
def test_committed_example_has_the_structure_the_server_sends(served, name):
    made = served.made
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


# ---- both sides of everything that can be absent ----

NULL, VALUE, EMPTY, FILLED = "null", "a value", "an empty list", "a list with items"


def _sides(value: Any, path: tuple[str, ...], seen: dict[str, set[str]]) -> None:
    """Note, for every place in ``value``, whether it is null or has a value, and for a list whether it has
    items. A place is its path as ``_differences`` writes it; what the page reads as unknown is left out."""
    if any(path[-len(end):] == end for end in NOT_COMPARED):
        return
    where = "".join(part if part == "[]" else f".{part}" for part in path[1:])
    at = f"{path[0]}: {where.removeprefix('.')}"
    if isinstance(value, list):
        seen.setdefault(at, set()).update({VALUE, FILLED if value else EMPTY})
        for item in value:
            _sides(item, (*path, "[]"), seen)
        return
    seen.setdefault(at, set()).add(NULL if value is None else VALUE)
    if isinstance(value, dict):
        for key, item in value.items():
            _sides(item, (*path, "[]" if path in BY_NAME else key), seen)


def _seen(made: dict[str, Any]) -> dict[str, set[str]]:
    seen: dict[str, set[str]] = {}
    for kind, payload in _messages(made):
        _sides(payload, (kind,), seen)
    return seen


def test_every_nullable_field_is_shown_both_null_and_with_a_value(served):
    seen = _seen(served.made)
    never_shown = sorted(set(NULLABLE) - set(seen))
    assert not never_shown, f"no example has these fields at all: {never_shown}"
    one_sided = {path: sorted(seen[path]) for path in sorted(NULLABLE) if not {NULL, VALUE} <= seen[path]}
    assert not one_sided, ("types.ts is not checked where an example never has a value (or never null). Add an "
                           f"example with the other side, or type the field as what it always is: {one_sided}")
    unlisted = sorted(path for path, sides in seen.items() if NULL in sides and path not in NULLABLE)
    assert not unlisted, f"null in an example, but not in NULLABLE (and is it `| null` in types.ts?): {unlisted}"


def test_every_list_has_items_in_some_example(served):
    """An empty list fits any type: a list no example fills must be listed, with the reason, in ALWAYS_EMPTY."""
    seen = _seen(served.made)
    empty = {path for path, sides in seen.items() if EMPTY in sides and FILLED not in sides}
    assert empty == set(ALWAYS_EMPTY), (sorted(empty - set(ALWAYS_EMPTY)), sorted(set(ALWAYS_EMPTY) - empty))


def test_a_one_sided_field_is_noticed():
    """The check itself: a field that is always null, and a null nobody listed, are both found."""
    seen = _seen({"error": {"type": "error", "message": None, "more": [{"a": None}, {"a": 1}], "none": []}})
    assert seen["error: message"] == {NULL} and seen["error: more[].a"] == {NULL, VALUE}
    assert seen["error: more"] == {VALUE, FILLED} and seen["error: none"] == {VALUE, EMPTY}
    listed = _seen({"finished-unreplayable": [{"type": "ended", "message": None}]})
    assert listed == {"ended: ": {VALUE}, "ended: type": {VALUE}, "ended: message": {NULL}}


def test_nullable_lists_what_types_ts_types_as_null():
    """A ``| null`` added to types.ts needs a line in NULLABLE (and so an example of both sides); one taken out
    of types.ts must leave NULLABLE too."""
    typed = set(re.findall(r"^\s+(\w+)\??:[^\n]*\|\s*null\b", TYPES_FILE.read_text(encoding="utf-8"), re.MULTILINE))
    listed = {re.split(r"[.\[\] ]+", path.removesuffix("[]"))[-1] for path in NULLABLE}
    assert typed == listed, (sorted(typed - listed), sorted(listed - typed))


# What is never null or absent on the wire although the code that builds it could say so elsewhere: types.ts
# types these without null, and every message the browsers were sent while the examples were made is held to it.
NEVER = ("a chance step as `pending`", "`thinking` without a player", "`turn_player` null", "a result or a summary "
         "without a winner", "a summary of an unfinished game", "`course` null", "a course option without a side")


def test_what_types_ts_rules_out_is_never_sent(served):
    """The room takes chance steps itself and the hub sends ``thinking`` only for a bot's decision and a summary
    only of a game that is over, so the page's types leave those cases out. This holds every message of the
    games played here to that; ``NEVER`` names the cases."""
    games = [message["view"] for message in served.messages if message["type"] == "game"]
    assert len(games) > 100 and any(view["scene"]["game_over"] for view in games)
    seen_courses = 0
    for view in games:
        scene = view["scene"]
        assert scene["pending"] is None or scene["pending"]["type"] == "decision"  # never a chance step
        assert type(scene["turn_player"]) is int
        assert scene["result"] is None or type(scene["result"]["winner"]) is int
        assert "course" not in view or view["course"] is not None
        # a course at speed 0 has no side, but it is the only option, which the room takes itself
        courses = [o for o in (scene["pending"] or {}).get("options") or () if o["kind"] == "course"]
        assert all(type(o["side"]) is str for o in courses)
        seen_courses += bool(courses)
    assert seen_courses
    thinking = [message for message in served.messages if message["type"] == "thinking"]
    assert thinking and all(type(message["player"]) is int for message in thinking)
    summaries = [message["summary"] for message in served.messages if message["type"] == "summary"]
    assert summaries and all(s["finished"] is True and type(s["winner"]) is int and type(s["margin"]) is int
                             for s in summaries)


def test_everything_a_player_is_told_is_a_whole_sentence(served):
    told = [message["message"] for message in served.messages if message["type"] in ("error", "ended")]
    reasons = [message["result"]["reason"] for message in served.messages if message["type"].startswith("preview")]
    assert len({reason for reason in reasons if reason is not None}) > 1  # why a course will not do, more than one way
    told += [reason for reason in reasons if reason is not None]
    assert told and all(is_sentence(text) for text in told), [text for text in told if not is_sentence(text)]
