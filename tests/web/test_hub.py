"""The hub: lobbies and games behind client messages, each player's own messages, bots off the loop, reloads."""

from __future__ import annotations

import asyncio
import dataclasses
import gzip
import json
import logging
import math
import os
import random
import threading
import time
from collections.abc import Iterator
from concurrent.futures import Executor, Future, ThreadPoolExecutor

import pytest

from armada.engine.records import record_ruleset
from armada.rules.flow.squadron_activation import SQUADRON_ACTION, SQUADRON_MOVE
from armada.rulesets.loader import list_features
from armada.scenarios.scenario import scenario_from_text
from armada.web import setup_stage, stats
from armada.web.config import load_web_config
from armada.web.fleets import auto_fleet, catalog, fleet_rules
from armada.web import hub as hub_module
from armada.web.hub import (BOT_FAULT, SECONDS_PER_MINUTE, SERVER_FAULT, TOO_MANY_ATTEMPTS, TOO_MANY_GAMES, Hub,
                            HubError, NotFound, RateLimited)
from armada.web.inaction import inaction
from armada.web.lobby import GUEST_SEAT, HOST_SEAT, SQUADRONS_OFF, LobbyError, Stage
from armada.web.room import ALREADY_ANSWERED, NOT_YOUR_DECISION, GameRoom
from armada.web.store import LOBBY_FILE, RECORD_FILE, SUMMARY_FILE, Store
from tests.web.sentences import is_sentence
from tests.web.test_setup_stage import _full_zone

BOT = "random"
SEED = 11
PLAYERS = (HOST_SEAT, GUEST_SEAT)
# What a browser may send in place of a message the hub knows.
NOT_MESSAGES = [
    None, 7, "ready", [], ["ready"], {}, {"type": None}, {"type": 3}, {"type": ["ready"]}, {"type": "no such type"},
    {"type": "ready"}, {"type": "ready", "ready": "yes"}, {"type": "ready", "ready": 1},
    {"type": "fleet", "faction": "Rebel Alliance"}, {"type": "fleet", "faction": 3, "cards": []},
    {"type": "fleet", "faction": "Rebel Alliance", "cards": "cr90-corvette-a"},
    {"type": "fleet", "faction": "Rebel Alliance", "cards": [["cr90-corvette-a"]]},
    {"type": "fleet", "faction": ["Rebel Alliance"], "cards": []},
    {"type": "fleet", "faction": "Rebel Alliance", "cards": ["cr90-corvette-a"], "names": None},
    {"type": "fleet", "faction": "Rebel Alliance", "cards": ["cr90-corvette-a"], "names": "Tantive IV"},
    {"type": "fleet", "faction": "Rebel Alliance", "cards": ["cr90-corvette-a"], "names": [["Tantive IV"]]},
    {"type": "fleet", "faction": "Rebel Alliance", "cards": ["cr90-corvette-a"], "names": []},
    {"type": "fleet", "faction": "Rebel Alliance", "cards": ["cr90-corvette-a"], "squadrons": None},
    {"type": "fleet", "faction": "Rebel Alliance", "cards": ["cr90-corvette-a"], "squadrons": "x-wing-squadron"},
    {"type": "fleet", "faction": "Rebel Alliance", "cards": ["cr90-corvette-a"], "squadrons": {"x-wing-squadron": 1}},
    {"type": "fleet", "faction": "Rebel Alliance", "cards": ["cr90-corvette-a"], "squadrons": [["x-wing-squadron"]]},
    {"type": "fleet", "faction": "Rebel Alliance", "cards": ["cr90-corvette-a"], "squadrons": [float("nan")]},
    {"type": "fleet", "faction": "Rebel Alliance", "cards": ["cr90-corvette-a"], "squadrons": [True]},
    {"type": "fleet", "faction": "Rebel Alliance", "cards": ["cr90-corvette-a"], "squadrons": ["no-such-squadron"]},
    {"type": "fleet", "faction": "Rebel Alliance", "cards": ["x-wing-squadron"]},
    {"type": "fleet", "faction": "Rebel Alliance", "cards": ["cr90-corvette-a"], "squadrons": ["cr90-corvette-a"]},
    {"type": "place_squadron"}, {"type": "place_squadron", "card": "x-wing-squadron", "x": 1},
    {"type": "place_squadron", "card": 3, "x": 1, "y": 2},
    {"type": "place_squadron", "card": "x-wing-squadron", "x": "1", "y": 2},
    {"type": "place_squadron", "card": "x-wing-squadron", "x": 1, "y": True},
    {"type": "place_squadron", "card": "x-wing-squadron", "x": 1, "y": 2},  # well formed, but there is no setup yet
    {"type": "set_bot", "seat": "1", "bot": BOT, "faction": "Rebel Alliance"},
    {"type": "set_bot", "seat": GUEST_SEAT, "bot": {"name": BOT}, "faction": "Rebel Alliance"},
    {"type": "set_bot", "seat": GUEST_SEAT, "bot": BOT},
    {"type": "remove_player"}, {"type": "remove_player", "seat": None},
    {"type": "place", "x": 1, "y": 2, "heading_deg": 0},
    {"type": "place", "x": "1", "y": 2, "heading_deg": 0, "speed": 2},
    {"type": "place", "x": 1, "y": 2, "heading_deg": [0], "speed": 2},
    {"type": "place", "x": 1, "y": 2, "heading_deg": 0, "speed": 2.0},
    {"type": "place", "x": 10**400, "y": 2, "heading_deg": 0, "speed": 2},
    {"type": "auto_place"},  # well formed, but there is no setup yet
    {"type": "answer"}, {"type": "answer", "option": 0}, {"type": "answer", "option": "0", "answered": 0},
    {"type": "answer", "option": 0, "answered": None}, {"type": "answer", "option": 0, "answered": 0},
    {"type": "course", "clicks": [0], "side": "left"},
    {"type": "course", "clicks": "0", "side": "left", "answered": 0},
    {"type": "course", "clicks": [0], "side": 3, "answered": 0},
    {"type": "course", "clicks": [[0]], "side": None, "answered": 0},
    {"type": "preview"}, {"type": "preview", "clicks": 3, "side": None},
    {"type": "preview", "clicks": [0], "side": None},
    {"type": "spot"}, {"type": "spot", "x": 1, "y": 2}, {"type": "spot", "x": 1, "answered": 0},
    {"type": "spot", "x": [1], "y": 2, "answered": 0}, {"type": "spot", "x": 1, "y": 2, "answered": True},
    {"type": "spot", "x": 1, "y": 2, "answered": 0},  # well formed, but there is no game yet
    {"type": "preview_spot"}, {"type": "preview_spot", "x": 1}, {"type": "preview_spot", "x": "1", "y": 2},
    {"type": "preview_spot", "x": 1, "y": 2},
    {"type": "rematch"},  # well formed, but no game is over
]


@pytest.fixture
def cfg():
    return load_web_config()


@pytest.fixture
def pool():
    with ThreadPoolExecutor(1) as executor:
        yield executor


class Client:
    """A browser's end of a connection: collects what the hub sends, as the JSON it would travel as."""

    told: list[str] = []  # every ``error`` and ``ended`` text any client was sent in the test that is running

    def __init__(self) -> None:
        self.messages: list[dict] = []  # as the page holds them: a ``game`` view with the whole log so far
        self.sent: list[dict] = []  # as they came: a ``game`` view with the log lines that were new
        self.connection: int | None = None
        self.log: list[dict] = []

    async def send(self, message: dict) -> None:
        message = json.loads(json.dumps(message))
        self.sent.append(message)
        if message["type"] == "game":  # the page keeps the log: a view brings the lines it has not had
            view = message["view"]
            start = view["log_from"]
            assert start in (0, len(self.log)), (start, len(self.log))  # never a gap, never a line twice
            self.log = self.log[:start] + view["log"]
            message = {**message, "view": {**view, "log": list(self.log), "log_from": 0}}
        self.messages.append(message)
        if message["type"] in ("error", "ended"):
            Client.told.append(message["message"])

    def of(self, kind: str) -> list[dict]:
        return [m for m in self.messages if m["type"] == kind]

    def last(self, kind: str) -> dict:
        return self.of(kind)[-1]

    def clear(self) -> None:
        self.messages.clear()
        self.sent.clear()


@pytest.fixture(autouse=True)
def every_refusal_is_a_whole_sentence():
    """Whatever a test makes the hub say to a player, the page shows as it is: it must read as a sentence."""
    Client.told.clear()
    yield
    assert all(is_sentence(text) for text in Client.told), [text for text in Client.told if not is_sentence(text)]


class NeverRuns(Executor):
    """An executor whose work is never done: a server that stops while its bot is thinking."""

    def submit(self, fn, /, *args, **kwargs) -> Future:
        return Future()


class Clock:
    def __init__(self) -> None:
        self.now = 1000.0

    def __call__(self) -> float:
        return self.now


def new_hub(cfg, tmp_path, executor, **kw) -> Hub:
    return Hub(cfg, Store(tmp_path / "data"), executor, rng=random.Random(SEED), **kw)


def settings(cfg) -> dict:
    """A game with every switch as it comes, squadrons too: a bot brings some."""
    return {"ruleset": cfg.default_ruleset, "points_limit": cfg.points_presets[0],
            "play_area": cfg.play_area_presets[0]}


def factions(cfg) -> tuple[str, ...]:
    return fleet_rules(cfg.default_ruleset).factions


def fleet_message(cfg, seat: int, first_name: str | None = None) -> dict:
    """The seat's automatic fleet; with ``first_name``, its first ship has that name and the others none."""
    faction = factions(cfg)[seat]
    cards = auto_fleet(faction, cfg.points_presets[0], fleet_rules(cfg.default_ruleset))
    message = {"type": "fleet", "faction": faction, "cards": list(cards)}
    return message if first_name is None else {**message, "names": [first_name, *[""] * (len(cards) - 1)]}


async def connected(hub: Hub, passcode: str, token: str) -> Client:
    client = Client()
    client.connection = await hub.connect(passcode, token, client.send)
    return client


async def two_people(hub: Hub, cfg, settings_: dict | None = None) -> tuple[str, list[str], list[Client]]:
    """A lobby (made with ``settings_``, else ``settings(cfg)``) with two people connected, building fleets."""
    made = await hub.create(settings(cfg) if settings_ is None else settings_, "Carter")
    passcode = made["passcode"]
    tokens = [made["token"], (await hub.join(passcode, "Sam", "addr"))["token"]]
    return passcode, tokens, [await connected(hub, passcode, token) for token in tokens]


async def two_people_playing(hub: Hub, cfg, settings_: dict | None = None) -> tuple[str, list[str], list[Client]]:
    passcode, tokens, clients = await two_people(hub, cfg, settings_)
    for seat in PLAYERS:
        await hub.handle(passcode, tokens[seat], fleet_message(cfg, seat))
        await hub.handle(passcode, tokens[seat], {"type": "ready", "ready": True})
    while hub.room(passcode) is None:
        await hub.handle(passcode, tokens[clients[0].last("setup")["setup"]["to_place"]], {"type": "auto_place"})
    return passcode, tokens, clients


async def person_and_bot(hub: Hub, cfg, start: bool = True, settings_: dict | None = None) -> tuple[str, str, Client]:
    """A lobby of one person against a bot (made with ``settings_``, else ``settings(cfg)``); with ``start`` the
    person is ready and has placed, so the game is on."""
    made = await hub.create(settings(cfg) if settings_ is None else settings_, "Carter")
    passcode, token = made["passcode"], made["token"]
    client = await connected(hub, passcode, token)
    await hub.handle(passcode, token, fleet_message(cfg, HOST_SEAT))
    if start:
        await hub.handle(passcode, token, {"type": "ready", "ready": True})
    # added last: with the host ready, the bot's arrival is what moves the lobby into setup
    await hub.handle(passcode, token, {"type": "set_bot", "seat": GUEST_SEAT, "bot": BOT,
                                       "faction": factions(cfg)[GUEST_SEAT]})
    while start and hub.room(passcode) is None:
        assert client.last("setup")["setup"]["to_place"] == HOST_SEAT  # the bot places its own ships
        await hub.handle(passcode, token, {"type": "auto_place"})
    return passcode, token, client


def game_message(room: GameRoom, seat: int) -> dict:
    """What a client of ``seat`` holds of a game without a move timer, as ``room`` stands."""
    return {"type": "game", "view": json.loads(json.dumps(room.view(seat))), "clock": None}


def options(view: dict) -> list[dict]:
    return view["scene"]["pending"]["options"]


async def person_plays(hub: Hub, passcode: str, token: str, until=lambda room: room.over) -> None:
    """The person at the host's seat answers at random, the bot in between, until ``until`` holds."""
    pick = random.Random(SEED)
    room = hub.room(passcode)
    await hub.idle()
    while not until(room):
        view = room.view(HOST_SEAT)
        await hub.handle(passcode, token, {"type": "answer", "option": pick.randrange(len(options(view))),
                                           "answered": view["answered"]})
        await hub.idle()


# ---- lobbies ----

def test_create_join_connect(cfg, tmp_path, pool):
    async def go():
        hub = new_hub(cfg, tmp_path, pool)
        made = await hub.create(settings(cfg), "  Carter ")
        passcode, token = made["passcode"], made["token"]
        assert len(passcode) == cfg.passcode_length and set(passcode) <= set(cfg.passcode_alphabet)
        host = await connected(hub, passcode, token)
        assert [m["type"] for m in host.messages] == ["lobby"]
        assert host.last("lobby")["lobby"]["stage"] == Stage.LOBBY

        typed = " " + passcode.lower()[:3] + " " + passcode.lower()[3:]  # as a person types it
        joined = await hub.join(typed, "Sam", "addr")
        assert joined["passcode"] == passcode and joined["token"] != token
        guest = await connected(hub, typed, joined["token"])

        for client, seat in ((host, HOST_SEAT), (guest, GUEST_SEAT)):
            lobby = client.last("lobby")["lobby"]
            assert lobby["stage"] == Stage.FLEETS and lobby["is_host"] == (seat == HOST_SEAT)
            assert [s["is_you"] for s in lobby["seats"]] == [seat == other for other in PLAYERS]
            assert [s["name"] for s in lobby["seats"]] == ["Carter", "Sam"]
            sent = json.dumps(client.messages)
            assert token not in sent and joined["token"] not in sent  # tokens travel only in the HTTP answers

        with pytest.raises(HubError, match="full"):
            await hub.join(passcode, "Late", "addr")
        with pytest.raises(NotFound):
            await hub.join("".join(reversed(passcode)), "Sam", "addr")
        with pytest.raises(NotFound):
            await hub.connect(passcode, "not a token", host.send)
        with pytest.raises(NotFound):
            await hub.handle(passcode, "not a token", {"type": "ready", "ready": True})
        with pytest.raises(HubError):
            await hub.create({**settings(cfg), "points_limit": cfg.points_max + 1}, "Carter")
        with pytest.raises(HubError):
            await hub.create("core", "Carter")
        assert len(Store(tmp_path / "data").load_all()[0]) == 1  # saved, and the refused ones are not

    asyncio.run(go())


def test_passcode_never_reused(cfg, tmp_path, pool):
    async def go():
        first = await new_hub(cfg, tmp_path, pool).create(settings(cfg), "Carter")
        again = new_hub(cfg, tmp_path, pool)  # the same rng seed: it draws the same passcode first
        await again.start()
        second = await again.create(settings(cfg), "Sam")
        assert second["passcode"] != first["passcode"]

    asyncio.run(go())


def test_join_rate_limited(cfg, tmp_path, pool):
    async def go():
        clock = Clock()
        hub = new_hub(cfg, tmp_path, pool, clock=clock)
        passcode = (await hub.create(settings(cfg), "Carter"))["passcode"]
        wrong = "".join(reversed(passcode))
        for _ in range(cfg.join_attempts_per_minute):
            with pytest.raises(NotFound):
                await hub.join(wrong, "Sam", "guesser")
        with pytest.raises(RateLimited, match=TOO_MANY_ATTEMPTS):
            await hub.join(passcode, "Sam", "guesser")  # even the right passcode, now
        assert is_sentence(TOO_MANY_ATTEMPTS) and "wait a minute" in TOO_MANY_ATTEMPTS
        clock.now += SECONDS_PER_MINUTE / 2
        with pytest.raises(RateLimited):
            await hub.join(passcode, "Sam", "guesser")
        with pytest.raises(NotFound):
            await hub.join(wrong, "Sam", "someone else")  # limits are per address
        clock.now += SECONDS_PER_MINUTE / 2
        assert (await hub.join(passcode, "Sam", "guesser"))["passcode"] == passcode

    asyncio.run(go())


def test_passcode_attempts_are_one_limit_for_joining_replays_and_sockets(cfg, tmp_path, pool):
    """Guessing a passcode by asking for a replay or opening a socket counts like joining: one limit per address.
    A socket that finds its seat does not count; once the limit is reached, every socket from there is refused."""
    async def go():
        clock = Clock()
        hub = new_hub(cfg, tmp_path, pool, clock=clock)
        made = await hub.create(settings(cfg), "Carter")
        passcode, token = made["passcode"], made["token"]
        wrong = "".join(reversed(passcode))
        attempts = cfg.join_attempts_per_minute
        assert attempts >= 3
        for _ in range(attempts):  # a socket that finds its seat is no attempt
            await hub.connect(passcode, token, Client().send, "guesser")
        with pytest.raises(NotFound):
            await hub.join(wrong, "Sam", "guesser")
        with pytest.raises(NotFound):
            await hub.replay(wrong, token, "guesser")
        for _ in range(attempts - 3):
            with pytest.raises(NotFound):
                await hub.connect(wrong, token, Client().send, "guesser")
        with pytest.raises(NotFound):  # the last attempt: refused as not found, and counted
            await hub.connect(passcode, "not-a-token", Client().send, "guesser")
        for refused in (hub.join(passcode, "Sam", "guesser"), hub.replay(passcode, token, "guesser"),
                        hub.connect(passcode, token, Client().send, "guesser")):
            with pytest.raises(RateLimited, match=TOO_MANY_ATTEMPTS):
                await refused
        await hub.connect(passcode, token, Client().send, "someone else")  # limits are per address
        clock.now += SECONDS_PER_MINUTE
        await hub.connect(passcode, token, Client().send, "guesser")

    asyncio.run(go())


def test_create_rate_limited(cfg, tmp_path, pool):
    async def go():
        clock = Clock()
        hub = new_hub(cfg, tmp_path, pool, clock=clock)
        for _ in range(cfg.create_attempts_per_minute - 1):
            await hub.create(settings(cfg), "Carter", "maker")
        with pytest.raises(HubError):
            await hub.create("not settings", "Carter", "maker")  # a refused attempt counts too
        with pytest.raises(RateLimited, match=TOO_MANY_GAMES):
            await hub.create(settings(cfg), "Carter", "maker")
        assert TOO_MANY_GAMES != TOO_MANY_ATTEMPTS and is_sentence(TOO_MANY_GAMES) and "wait a minute" in TOO_MANY_GAMES
        assert len(Store(tmp_path / "data").load_all()[0]) == cfg.create_attempts_per_minute - 1
        await hub.create(settings(cfg), "Sam", "someone else")  # limits are per address
        passcode = (await hub.create(settings(cfg), "Sam"))["passcode"]  # and no address is never limited
        for _ in range(cfg.create_attempts_per_minute + 1):
            await hub.create(settings(cfg), "Sam", None)
        await hub.join(passcode, "Alex", "maker")  # joining is counted apart from making
        clock.now += SECONDS_PER_MINUTE
        await hub.create(settings(cfg), "Carter", "maker")

    asyncio.run(go())


def test_remove_player(cfg, tmp_path, pool):
    async def go():
        hub = new_hub(cfg, tmp_path, pool)
        passcode, tokens, (host, guest) = await two_people(hub, cfg)
        await hub.handle(passcode, tokens[GUEST_SEAT], {"type": "remove_player", "seat": HOST_SEAT})
        assert "host" in guest.last("error")["message"] and not host.of("error")
        await hub.handle(passcode, tokens[HOST_SEAT], {"type": "remove_player", "seat": GUEST_SEAT})
        assert guest.messages[-1]["type"] == "ended"
        assert host.last("lobby")["lobby"]["stage"] == Stage.LOBBY
        with pytest.raises(NotFound):
            await hub.handle(passcode, tokens[GUEST_SEAT], {"type": "ready", "ready": False})
        guest.clear()
        await hub.handle(passcode, tokens[HOST_SEAT], fleet_message(cfg, HOST_SEAT))
        assert guest.messages == []  # their connection is gone with their seat

    asyncio.run(go())


# ---- from the lobby to the game ----

async def place_somewhere(hub: Hub, passcode: str, token: str, client: Client) -> None:
    """Place the next ship with ``place``, trying spots across the player's zone until one is accepted."""
    setup = client.last("setup")["setup"]
    player, nxt = setup["to_place"], setup["next"]
    xs, ys = zip(*setup["zones"][player])
    heading = 90 if player == 0 else 270  # towards the middle of the table
    step = nxt["base_mm"]["width_mm"]
    x = min(xs) + step
    while x < max(xs):
        refused = len(client.of("error"))
        await hub.handle(passcode, token, {"type": "place", "x": x, "y": (min(ys) + max(ys)) / 2,
                                           "heading_deg": heading, "speed": nxt["speeds"][0]})
        if len(client.of("error")) == refused:
            return
        x += step
    raise AssertionError("no spot in the zone was accepted: " + client.last("error")["message"])


def test_full_flow_to_round_one(cfg, tmp_path, pool):
    async def go():
        hub = new_hub(cfg, tmp_path, pool)
        passcode, tokens, clients = await two_people(hub, cfg)
        for seat in PLAYERS:
            await hub.handle(passcode, tokens[seat], fleet_message(cfg, seat))
        theirs = clients[HOST_SEAT].last("lobby")["lobby"]["seats"][GUEST_SEAT]
        assert "fleet" not in theirs and theirs["ships"] > 0  # the opponent's cards stay hidden while building
        await hub.handle(passcode, tokens[HOST_SEAT], {"type": "ready", "ready": True})
        assert not clients[GUEST_SEAT].of("setup")
        await hub.handle(passcode, tokens[GUEST_SEAT], {"type": "ready", "ready": True})

        for client in clients:
            assert client.last("lobby")["lobby"]["stage"] == Stage.SETUP
            assert client.last("setup") == clients[0].last("setup")  # one table for both
        setup = clients[0].last("setup")["setup"]
        assert not setup["done"] and setup["ships"] == []
        waiting = 1 - setup["to_place"]
        await hub.handle(passcode, tokens[waiting], {"type": "auto_place"})
        assert clients[waiting].last("error")["message"] == setup_stage.NOT_YOUR_TURN.format(piece="ship")

        ships = sum(len(fleet) for fleet in setup["unplaced"])
        turns = []
        for _ in range(ships):
            player = clients[0].last("setup")["setup"]["to_place"]
            turns.append(player)
            await place_somewhere(hub, passcode, tokens[player], clients[player])
        assert set(turns) == set(PLAYERS) and turns[0] == setup["first_player"]

        room = hub.room(passcode)
        assert room is not None and not room.over
        for seat, client in enumerate(clients):
            assert client.last("lobby")["lobby"]["stage"] == Stage.PLAYING
            view = client.messages[-1]
            assert view["type"] == "game" and view["view"]["you"] == seat
            assert view["view"]["scene"]["round"] == 1 and len(view["view"]["scene"]["ships"]) == ships
        loaded = Store(tmp_path / "data").load_all()[0][0]  # the game is saved the moment it starts
        assert loaded.lobby.stage is Stage.PLAYING and loaded.room is not None and loaded.problem is None

    asyncio.run(go())


def test_setup_that_cannot_begin_goes_back_to_fleets(cfg, tmp_path, pool, monkeypatch):
    def no_room(*args, **kw):
        raise LobbyError(setup_stage.OBSTACLES_DO_NOT_FIT)

    monkeypatch.setattr(setup_stage, "start_setup", no_room)

    async def go():
        hub = new_hub(cfg, tmp_path, pool)
        passcode, tokens, clients = await two_people(hub, cfg)
        for seat in PLAYERS:
            await hub.handle(passcode, tokens[seat], fleet_message(cfg, seat))
            await hub.handle(passcode, tokens[seat], {"type": "ready", "ready": True})
        for client in clients:  # both are told why and see the lobby back at fleet building, nobody ready
            assert [m["message"] for m in client.of("error")] == [setup_stage.OBSTACLES_DO_NOT_FIT]
            lobby = client.messages[-1]["lobby"]
            assert lobby["stage"] == Stage.FLEETS and not any(seat["ready"] for seat in lobby["seats"])
        saved = Store(tmp_path / "data").load_all()[0][0].lobby
        assert saved.stage is Stage.FLEETS and not any(seat.ready for seat in saved.seats)

    asyncio.run(go())


def test_messages_are_per_player(cfg, tmp_path, pool):
    async def go():
        hub = new_hub(cfg, tmp_path, pool)
        passcode, tokens, clients = await two_people_playing(hub, cfg)
        room = hub.room(passcode)
        for _ in range(6):  # through the hidden command dials of both players
            decider = room.waiting_on
            view = clients[decider].last("game")["view"]
            await hub.handle(passcode, tokens[decider], {"type": "answer", "option": len(options(view)) - 1,
                                                         "answered": view["answered"]})
            for seat, client in enumerate(clients):
                assert client.messages[-1] == game_message(room, seat)
            assert clients[0].last("game") != clients[1].last("game")

    asyncio.run(go())


def test_a_game_message_brings_only_the_log_lines_not_yet_sent(cfg, tmp_path, pool):
    """Each ``game`` message after a connection's first holds only the lines that connection has not had: the
    message does not grow with the game. A new connection, and the first view of a new game, start from 0."""
    async def go():
        hub = new_hub(cfg, tmp_path, pool)
        passcode, token, client = await person_and_bot(hub, cfg)
        await person_plays(hub, passcode, token)
        room = hub.room(passcode)
        whole = room.view(HOST_SEAT)["log"]
        games = [m["view"] for m in client.sent if m["type"] == "game"]
        assert games[0]["log_from"] == 0
        sent = 0
        for view in games:
            assert view["log_from"] == sent  # the page's ``Client`` holds the rest of this to account
            sent += len(view["log"])
        assert sent == len(whole) and client.last("game")["view"]["log"] == whole
        assert max(len(view["log"]) for view in games[1:]) < len(whole) // 2
        late = await connected(hub, passcode, token)
        assert late.sent[-1]["type"] in ("game", "summary")
        first = next(m["view"] for m in late.sent if m["type"] == "game")
        assert first["log_from"] == 0 and first["log"] == whole
        # a rematch's game is another log: its first view starts again from 0
        await hub.handle(passcode, token, {"type": "rematch"})
        await hub.handle(passcode, token, {"type": "ready", "ready": True})
        while hub.room(passcode) is None:
            await hub.handle(passcode, token, {"type": "auto_place"})
        assert hub.room(passcode) is not room
        assert client.sent[-1]["type"] == "game" and client.sent[-1]["view"]["log_from"] == 0

    asyncio.run(go())


def test_a_fault_in_the_battle_log_does_not_stop_the_game_message(cfg, tmp_path, pool, monkeypatch, caplog):
    """The log is told after the step is applied: a fault there is logged on the server (no seat's secret in it)
    and the players get the game with the log as far as it could be told."""
    import armada.view.log as log_module

    async def go():
        hub = new_hub(cfg, tmp_path, pool)
        passcode, tokens, clients = await two_people_playing(hub, cfg)
        room = hub.room(passcode)
        told = [client.last("game")["view"]["log"] for client in clients]
        answered = room.answered

        def broken(*args, **kwargs):
            raise RuntimeError("the log broke")

        monkeypatch.setattr(log_module, "changes", broken)
        decider = room.waiting_on
        with caplog.at_level(logging.ERROR, logger=log_module.__name__):
            await hub.handle(passcode, tokens[decider], {"type": "answer", "option": 0, "answered": answered})
        for client, lines in zip(clients, told):
            assert client.messages[-1]["type"] == "game", client.messages[-1]
            view = client.messages[-1]["view"]
            assert view["answered"] > answered and view["log"] == lines
        assert "the log broke" in caplog.text
        assert not [token for token in tokens if token in caplog.text]

    asyncio.run(go())


def test_errors_go_only_to_the_sender(cfg, tmp_path, pool):
    async def go():
        hub = new_hub(cfg, tmp_path, pool)
        passcode, tokens, clients = await two_people(hub, cfg)
        second_tab = await connected(hub, passcode, tokens[HOST_SEAT])
        for client in (*clients, second_tab):
            client.clear()

        await hub.handle(passcode, tokens[HOST_SEAT], {"type": "ready", "ready": True})  # LobbyError: no fleet yet
        assert [m["type"] for m in clients[HOST_SEAT].messages] == ["error"]
        assert [m["type"] for m in second_tab.messages] == ["error"]  # no connection named: all of the sender's
        assert clients[GUEST_SEAT].messages == []
        second_tab.clear()
        await hub.handle(passcode, tokens[HOST_SEAT], {"type": "ready", "ready": True},
                         connection=clients[HOST_SEAT].connection)
        assert len(clients[HOST_SEAT].of("error")) == 2 and second_tab.messages == []
        hub.disconnect(passcode, second_tab.connection)

        for seat in PLAYERS:
            await hub.handle(passcode, tokens[seat], fleet_message(cfg, seat))
            await hub.handle(passcode, tokens[seat], {"type": "ready", "ready": True})
        while hub.room(passcode) is None:
            await hub.handle(passcode, tokens[clients[0].last("setup")["setup"]["to_place"]], {"type": "auto_place"})
        room = hub.room(passcode)
        waiting = 1 - room.waiting_on
        for client in clients:
            client.clear()
        await hub.handle(passcode, tokens[waiting], {"type": "answer", "option": 0, "answered": room.answered})
        assert clients[waiting].messages == [{"type": "error", "message": NOT_YOUR_DECISION}]  # RoomError
        assert clients[1 - waiting].messages == []

    asyncio.run(go())


def test_malformed_messages_answered_with_error(cfg, tmp_path, pool):
    async def go():
        hub = new_hub(cfg, tmp_path, pool)
        passcode, tokens, clients = await two_people(hub, cfg)
        for message in NOT_MESSAGES:
            for client in clients:
                client.clear()
            await hub.handle(passcode, tokens[HOST_SEAT], message)
            got = clients[HOST_SEAT].messages
            assert [m["type"] for m in got] == ["error"] and got[0]["message"], message
            assert clients[GUEST_SEAT].messages == [], message
        lobby = Store(tmp_path / "data").load_all()[0][0].lobby
        assert lobby.stage is Stage.FLEETS and not any(seat.fleet or seat.ready for seat in lobby.seats)

    asyncio.run(go())


async def refused_quietly(hub: Hub, passcode: str, token: str, sender: Client, other: Client, message) -> None:
    """``message`` gets its sender one error and nobody anything else."""
    sender.clear()
    other.clear()
    await hub.handle(passcode, token, message)
    assert [m["type"] for m in sender.messages] == ["error"] and sender.messages[0]["message"], message
    assert sender.messages[0]["message"] != SERVER_FAULT, message  # refused, not a fault of the server's
    assert other.messages == [], message


def test_malformed_messages_during_setup(cfg, tmp_path, pool):
    async def go():
        hub = new_hub(cfg, tmp_path, pool)
        passcode, tokens, clients = await two_people(hub, cfg)
        for seat in PLAYERS:
            await hub.handle(passcode, tokens[seat], fleet_message(cfg, seat))
            await hub.handle(passcode, tokens[seat], {"type": "ready", "ready": True})
        table = clients[0].last("setup")
        placer = table["setup"]["to_place"]  # their messages get past "it is not your turn"
        speed = table["setup"]["next"]["speeds"][0]
        bad = [
            {"type": "place", "x": 10**400, "y": 2, "heading_deg": 0, "speed": speed},
            {"type": "place", "x": 1e308, "y": -1e308, "heading_deg": 1e308, "speed": speed},
            {"type": "place", "x": -5, "y": -5, "heading_deg": 0, "speed": speed},
            {"type": "place", "x": 1, "y": 2, "heading_deg": 0, "speed": 10**6},
            {"type": "place", "x": 1, "y": 2, "heading_deg": 0, "speed": -1},
            {"type": "place", "x": 1, "y": 2, "heading_deg": 0, "speed": True},
            {"type": "place", "x": None, "y": 2, "heading_deg": 0, "speed": speed},
            {"type": "auto_place", "seed": 3, "extra": [1]},  # unknown fields are ignored: this one places
            fleet_message(cfg, placer),
            {"type": "ready", "ready": False},
            {"type": "answer", "option": 0, "answered": 0},
            {"type": "preview", "clicks": [0], "side": None},
            {"type": "rematch"},
            {"type": "set_bot", "seat": GUEST_SEAT, "bot": BOT, "faction": factions(cfg)[GUEST_SEAT]},
        ]
        for message in bad:
            if message["type"] == "auto_place":
                continue
            await refused_quietly(hub, passcode, tokens[placer], clients[placer], clients[1 - placer], message)
            # and from the player whose turn it is not
            await refused_quietly(hub, passcode, tokens[1 - placer], clients[1 - placer], clients[placer], message)
        loaded = Store(tmp_path / "data").load_all()[0][0]
        assert loaded.lobby.stage is Stage.SETUP and loaded.setup.to_json() == table["setup"]  # nothing changed
        await hub.handle(passcode, tokens[placer], {"type": "auto_place", "seed": 3, "extra": [1]})
        assert len(clients[0].last("setup")["setup"]["ships"]) == 1  # and the table still works

    asyncio.run(go())


def test_malformed_messages_during_play(cfg, tmp_path, pool):
    async def go():
        hub = new_hub(cfg, tmp_path, pool)
        passcode, tokens, clients = await two_people_playing(hub, cfg)
        room = hub.room(passcode)

        async def all_refused(bad: list) -> None:
            decider, before = room.waiting_on, room.answered
            for message in bad:
                for seat in (decider, 1 - decider):
                    await refused_quietly(hub, passcode, tokens[seat], clients[seat], clients[1 - seat], message)
            assert room.answered == before and room.waiting_on == decider

        now = room.answered
        await all_refused([
            {"type": "answer", "option": 10**6, "answered": now},
            {"type": "answer", "option": -1, "answered": now},
            {"type": "answer", "option": 10**400, "answered": now},
            {"type": "answer", "option": 0, "answered": now + 1},
            {"type": "answer", "option": 0, "answered": -1},
            {"type": "answer", "option": 0.0, "answered": now},
            {"type": "answer", "option": True, "answered": now},
            {"type": "course", "clicks": [0], "side": "left", "answered": now},  # no course is being set
            {"type": "preview", "clicks": [0], "side": "left"},
            {"type": "place", "x": 1, "y": 2, "heading_deg": 0, "speed": 2},
            {"type": "auto_place"},
            {"type": "ready", "ready": True},
            fleet_message(cfg, HOST_SEAT),
            {"type": "rematch"},
        ])
        pick = random.Random(SEED)
        while "course" not in room.view(room.waiting_on):
            await hub.handle(passcode, tokens[room.waiting_on],
                             {"type": "answer", "option": pick.randrange(len(options(room.view(room.waiting_on)))),
                              "answered": room.answered})
        now, joints = room.answered, len(room.view(room.waiting_on)["course"]["max_clicks"])
        await all_refused([
            {"type": "course", "clicks": [[0]] * joints, "side": None, "answered": now},
            {"type": "course", "clicks": ["0"] * joints, "side": None, "answered": now},
            {"type": "course", "clicks": [None] * joints, "side": None, "answered": now},
            {"type": "course", "clicks": [10**6] * joints, "side": None, "answered": now},
            {"type": "course", "clicks": [0] * (joints + 1), "side": None, "answered": now},
            {"type": "course", "clicks": [0] * 10**4, "side": None, "answered": now},
            {"type": "course", "clicks": [0] * joints, "side": "sideways", "answered": now},
            {"type": "course", "clicks": [0] * joints, "side": None, "answered": now + 1},
            {"type": "course", "clicks": [0] * joints, "side": None, "answered": -1},
            {"type": "course", "clicks": [0] * joints, "side": None, "answered": 1.5},
        ])
        decider = room.waiting_on
        for message in ({"type": "preview", "clicks": [{"a": 1}] * joints, "side": None},
                        {"type": "preview", "clicks": [10**6] * joints, "side": None},
                        {"type": "preview", "clicks": [0] * joints, "side": "sideways"},
                        {"type": "preview", "clicks": [], "side": None}):
            clients[decider].clear()
            clients[1 - decider].clear()
            await hub.handle(passcode, tokens[decider], message)
            got = clients[decider].messages  # refused, or answered as a course that is not legal: never a fault
            assert len(got) == 1 and got[0]["type"] in ("error", "preview"), message
            assert got[0].get("message") != SERVER_FAULT and not got[0].get("result", {}).get("legal"), message
            assert clients[1 - decider].messages == [] and room.answered == now

    asyncio.run(go())


def test_oversized_fleet_refused(cfg, tmp_path, pool):
    async def go():
        hub = new_hub(cfg, tmp_path, pool)
        passcode, tokens, clients = await two_people(hub, cfg)
        message = fleet_message(cfg, HOST_SEAT)
        too_many = message["cards"][:1] * (cfg.fleet_max_cards + 1)
        await hub.handle(passcode, tokens[HOST_SEAT], {**message, "cards": too_many})
        assert str(cfg.fleet_max_cards) in clients[HOST_SEAT].last("error")["message"]

    asyncio.run(go())


# ---- playing ----

def test_reconnect_gets_pending_decision(cfg, tmp_path, pool):
    async def go():
        hub = new_hub(cfg, tmp_path, pool)
        passcode, tokens, clients = await two_people_playing(hub, cfg)
        room = hub.room(passcode)
        decider = room.waiting_on
        hub.disconnect(passcode, clients[decider].connection)  # the tab closes, mid-decision
        hub.disconnect(passcode, clients[decider].connection)  # twice does no harm

        back = await connected(hub, passcode, tokens[decider])
        assert [m["type"] for m in back.messages] == ["lobby", "game"]
        view = back.last("game")["view"]
        assert view == json.loads(json.dumps(room.view(decider)))
        assert view["scene"]["pending"]["player"] == decider and len(options(view)) > 1

        other = clients[1 - decider]
        other.clear()
        clients[decider].clear()
        await hub.handle(passcode, tokens[decider], {"type": "answer", "option": 0, "answered": view["answered"]})
        assert room.answered > view["answered"]
        assert other.last("game")["view"]["answered"] == room.answered  # the opponent is not stuck
        assert back.last("game")["view"]["answered"] == room.answered
        assert clients[decider].messages == []  # the closed connection gets nothing more

    asyncio.run(go())


def test_duplicate_answer_refused(cfg, tmp_path, pool):
    async def go():
        hub = new_hub(cfg, tmp_path, pool)
        passcode, tokens, clients = await two_people_playing(hub, cfg)
        room = hub.room(passcode)
        decider = room.waiting_on
        tabs = [clients[decider], await connected(hub, passcode, tokens[decider])]
        opponent = clients[1 - decider]
        for client in (*tabs, opponent):
            client.clear()
        before = room.answered
        answer = {"type": "answer", "option": 0, "answered": before}
        expected = GameRoom.from_record(room.record(), room.scenario_text)
        expected.answer(decider, 0, before)

        await asyncio.gather(*(hub.handle(passcode, tokens[decider], answer, connection=tab.connection)
                               for tab in tabs))  # a double click, or two tabs

        assert room.answered == expected.answered  # applied exactly once
        errors = [tab.of("error") for tab in tabs]
        assert sorted(map(len, errors)) == [0, 1]
        assert (errors[0] or errors[1]) == [{"type": "error", "message": ALREADY_ANSWERED}]
        assert not opponent.of("error")
        for client in (*tabs, opponent):
            assert len(client.of("game")) == 1  # one change, one new view each

    asyncio.run(go())


def test_preview_goes_to_the_asker(cfg, tmp_path, pool):
    async def go():
        hub = new_hub(cfg, tmp_path, pool)
        passcode, tokens, clients = await two_people_playing(hub, cfg)
        room = hub.room(passcode)
        pick = random.Random(SEED)
        while "course" not in room.view(room.waiting_on):
            await hub.handle(passcode, tokens[room.waiting_on],
                             {"type": "answer", "option": pick.randrange(len(options(room.view(room.waiting_on)))),
                              "answered": room.answered})
        decider, before = room.waiting_on, room.answered
        for client in clients:
            client.clear()
        ask = {"type": "preview", "clicks": [0] * len(room.view(decider)["course"]["max_clicks"]), "side": "left"}
        await hub.handle(passcode, tokens[decider], ask)
        assert [m["type"] for m in clients[decider].messages] == ["preview"]
        assert clients[decider].last("preview")["result"]["legal"] is True
        # the answer names the setting it is about, so a browser that asked again since can tell them apart
        assert (clients[decider].last("preview")["clicks"], clients[decider].last("preview")["side"]) == (
            ask["clicks"], ask["side"])
        await hub.handle(passcode, tokens[1 - decider], ask)
        assert [m["type"] for m in clients[1 - decider].messages] == ["error"]
        assert room.answered == before and len(clients[decider].messages) == 1

        await hub.handle(passcode, tokens[decider], {"type": "course", "clicks": ask["clicks"], "side": "left",
                                                     "answered": before})
        assert room.answered > before and clients[1 - decider].messages[-1]["type"] == "game"

    asyncio.run(go())


def test_server_fault_tells_the_sender_and_resends_the_state(cfg, tmp_path, pool, monkeypatch, caplog):
    async def go():
        hub = new_hub(cfg, tmp_path, pool)
        passcode, tokens, clients = await two_people_playing(hub, cfg)
        room = hub.room(passcode)
        decider, before = room.waiting_on, room.answered

        def disk_full(*args, **kw):
            raise OSError("no space left on device")

        monkeypatch.setattr(Store, "save_game", disk_full)
        for client in clients:
            client.clear()
        await hub.handle(passcode, tokens[decider], {"type": "answer", "option": 0, "answered": before})
        assert "no space left" in caplog.text
        error = clients[decider].of("error")
        assert len(error) == 1 and "no space left" not in error[0]["message"] and not clients[1 - decider].of("error")
        for seat, client in enumerate(clients):  # the answer did apply: nobody is left looking at the old view
            assert client.last("game")["view"] == json.loads(json.dumps(room.view(seat)))

    asyncio.run(go())


# ---- bots ----

def test_a_bot_the_lobby_no_longer_offers_is_still_accepted_and_its_saved_lobby_opens(cfg, tmp_path, pool):
    assert "habit" not in cfg.bots_offered

    async def go():
        hub = new_hub(cfg, tmp_path, pool)
        made = await hub.create(settings(cfg), "Carter")
        passcode, token = made["passcode"], made["token"]
        client = await connected(hub, passcode, token)
        await hub.handle(passcode, token, {"type": "set_bot", "seat": GUEST_SEAT, "bot": "habit",
                                           "faction": factions(cfg)[GUEST_SEAT]})
        assert client.last("lobby")["lobby"]["seats"][GUEST_SEAT]["bot"] == "habit"
        await hub.shutdown()

        hub = new_hub(cfg, tmp_path, pool)
        await hub.start()
        back = await connected(hub, passcode, token)
        assert back.last("lobby")["lobby"]["seats"][GUEST_SEAT]["bot"] == "habit"
        await hub.shutdown()

    asyncio.run(go())


def test_nothing_touches_the_room_while_a_bot_thinks(cfg, tmp_path, monkeypatch):
    thinking, go_on = threading.Event(), threading.Event()
    seen_while_thinking: list[str] = []
    bot_move, view = GameRoom.bot_move, GameRoom.view

    def slow(room: GameRoom) -> None:
        thinking.set()
        assert go_on.wait(timeout=10)
        bot_move(room)
        thinking.clear()

    def watched_view(room: GameRoom, player: int, **kw) -> dict:
        if thinking.is_set():
            seen_while_thinking.append("view")
        return view(room, player, **kw)

    async def go(pool):
        hub = new_hub(cfg, tmp_path, pool)
        passcode, token, client = await person_and_bot(hub, cfg)
        room = hub.room(passcode)
        await person_plays(hub, passcode, token, until=lambda room: True)  # lets a bot that starts take its turn
        monkeypatch.setattr(GameRoom, "bot_move", slow)
        monkeypatch.setattr(GameRoom, "view", watched_view)
        pick = random.Random(SEED)
        while not thinking.is_set():
            if not room.bot_to_move:
                options_now = options(view(room, HOST_SEAT))
                await hub.handle(passcode, token, {"type": "answer", "option": pick.randrange(len(options_now)),
                                                   "answered": room.answered})
            await asyncio.sleep(0.001)
        before = room.answered
        assert client.messages[-1] == {"type": "thinking", "player": GUEST_SEAT}

        late = Client()
        waiting = [asyncio.ensure_future(hub.connect(passcode, token, late.send)),
                   asyncio.ensure_future(hub.handle(passcode, token, {"type": "answer", "option": 0,
                                                                      "answered": before}))]
        done, _ = await asyncio.wait(waiting, timeout=0.05)
        assert not done and late.messages == [] and room.answered == before
        hub.disconnect(passcode, client.connection)  # leaving never waits
        go_on.set()
        await asyncio.gather(*waiting)
        await hub.idle()
        assert seen_while_thinking == [] and room.answered > before
        assert late.of("game") and late.of("game")[0]["view"]["answered"] > before

    with ThreadPoolExecutor(1) as pool:
        try:
            asyncio.run(go(pool))
        finally:
            go_on.set()  # never leave the worker thread waiting


def test_bot_seat_moves_off_loop(cfg, tmp_path, pool, monkeypatch):
    threads: list[int] = []
    bot_move = GameRoom.bot_move

    def watched(room: GameRoom) -> None:
        threads.append(threading.get_ident())
        bot_move(room)

    monkeypatch.setattr(GameRoom, "bot_move", watched)

    async def go():
        hub = new_hub(cfg, tmp_path, pool)
        passcode, token, client = await person_and_bot(hub, cfg)
        room = hub.room(passcode)
        assert room.seats[GUEST_SEAT] == BOT
        await person_plays(hub, passcode, token, until=lambda room: room.over or len(threads) >= 3)
        await hub.idle()
        assert threads and threading.get_ident() not in threads
        assert not room.bot_to_move  # the bot has answered: it is the person's decision again, or the game is over
        assert {"type": "thinking", "player": GUEST_SEAT} in client.messages
        assert client.last("game") == game_message(room, HOST_SEAT)

    asyncio.run(go())


def test_bot_added_to_unready_host_waits(cfg, tmp_path, pool):
    async def go():
        hub = new_hub(cfg, tmp_path, pool)
        passcode, token, client = await person_and_bot(hub, cfg, start=False)
        lobby = client.last("lobby")["lobby"]
        assert lobby["stage"] == Stage.FLEETS and lobby["seats"][GUEST_SEAT]["is_bot"] and not client.of("setup")
        await hub.handle(passcode, token, {"type": "ready", "ready": True})
        assert client.last("lobby")["lobby"]["stage"] == Stage.SETUP
        assert client.last("setup")["setup"]["to_place"] == HOST_SEAT  # the bot has placed, if it was first

    asyncio.run(go())


def test_bot_fault_leaves_lobby_usable(cfg, tmp_path, pool, monkeypatch, caplog):
    bot_move = GameRoom.bot_move
    faults = [RuntimeError("the bot broke")]

    def faulty(room: GameRoom) -> None:
        if faults:
            raise faults.pop()
        bot_move(room)

    monkeypatch.setattr(GameRoom, "bot_move", faulty)

    async def go():
        hub = new_hub(cfg, tmp_path, pool)
        passcode, token, client = await person_and_bot(hub, cfg)
        room = hub.room(passcode)
        await person_plays(hub, passcode, token, until=lambda room: room.bot_to_move or not faults)
        await hub.idle()
        assert not faults and room.bot_to_move  # the bot's turn failed, and is still to be taken
        assert client.messages[-1]["type"] == "error" and "the bot broke" not in client.messages[-1]["message"]
        assert "the bot broke" in caplog.text

        before = room.answered
        await asyncio.wait_for(hub.handle(passcode, token, {"type": "answer", "option": 0, "answered": before}),
                               timeout=5)  # not locked: refused (it is the bot's decision), and the bot is asked again
        await hub.idle()
        assert room.answered > before and not room.bot_to_move
        assert client.last("game")["view"]["answered"] == room.answered

    asyncio.run(go())


def test_start_resumes_pending_bot_turn(cfg, tmp_path, pool):
    async def stops_mid_bot_turn():
        hub = new_hub(cfg, tmp_path, NeverRuns())
        passcode, token, _ = await person_and_bot(hub, cfg)
        pick = random.Random(SEED)
        room = hub.room(passcode)
        while not room.bot_to_move:
            view = room.view(HOST_SEAT)
            await hub.handle(passcode, token, {"type": "answer", "option": pick.randrange(len(options(view))),
                                               "answered": view["answered"]})
        return passcode, token, room.answered

    passcode, token, answered = asyncio.run(stops_mid_bot_turn())

    async def restarted():
        hub = new_hub(cfg, tmp_path, pool)
        assert hub.room(passcode) is None
        await hub.start()
        room = hub.room(passcode)
        assert room.answered == answered
        await hub.idle()
        assert room.answered > answered and not room.bot_to_move
        client = await connected(hub, passcode, token)
        assert client.last("game")["view"] == json.loads(json.dumps(room.view(HOST_SEAT)))

    asyncio.run(restarted())


def test_start_resumes_setup(cfg, tmp_path, pool):
    async def stops_in_setup():
        hub = new_hub(cfg, tmp_path, pool)
        passcode, token, client = await person_and_bot(hub, cfg, start=False)
        await hub.handle(passcode, token, {"type": "ready", "ready": True})
        await hub.handle(passcode, token, {"type": "auto_place"})
        return passcode, token, client.last("setup")

    passcode, token, table = asyncio.run(stops_in_setup())

    async def restarted():
        hub = new_hub(cfg, tmp_path, pool)
        await hub.start()
        client = await connected(hub, passcode, token)
        assert client.last("setup") == table
        while hub.room(passcode) is None:
            await hub.handle(passcode, token, {"type": "auto_place"})
        assert client.last("lobby")["lobby"]["stage"] == Stage.PLAYING

    asyncio.run(restarted())


def test_game_ended_by_update(cfg, tmp_path, pool, caplog):
    async def plays():
        hub = new_hub(cfg, tmp_path, pool)
        passcode, tokens, _ = await two_people_playing(hub, cfg)
        return passcode, tokens

    passcode, tokens = asyncio.run(plays())
    (tmp_path / "data" / passcode / RECORD_FILE).write_text("not a record")

    async def restarted():
        hub = new_hub(cfg, tmp_path, pool)
        await hub.start()
        assert passcode in caplog.text  # the store's account of it goes to the log
        clients = [await connected(hub, passcode, token) for token in tokens]
        for client in clients:
            assert [m["type"] for m in client.messages] == ["lobby", "ended"]
            assert client.last("lobby")["lobby"]["stage"] == Stage.ENDED_BY_UPDATE
            assert "update" in client.last("ended")["message"] and "Error" not in client.last("ended")["message"]
        await hub.handle(passcode, tokens[0], {"type": "answer", "option": 0, "answered": 0})
        assert clients[0].messages[-1]["type"] == "error"
        await hub.handle(passcode, tokens[1], {"type": "rematch"})
        assert all(client.last("lobby")["lobby"]["stage"] == Stage.FLEETS for client in clients)

    asyncio.run(restarted())


# ---- the end of a game ----

def test_finished_sends_summary(cfg, tmp_path, pool, monkeypatch):
    async def go():
        hub = new_hub(cfg, tmp_path, pool)
        passcode, token, client = await person_and_bot(hub, cfg)
        room = hub.room(passcode)
        await person_plays(hub, passcode, token)
        assert room.over
        expected = stats.summary(room.record(), scenario_from_text(room.scenario_text, "the test's scenario"))
        assert expected["finished"]
        assert [m["type"] for m in client.messages[-3:]] == ["lobby", "game", "summary"]
        assert client.last("lobby")["lobby"]["stage"] == Stage.FINISHED
        assert client.last("game")["view"]["scene"]["pending"] is None
        assert client.last("summary")["summary"] == json.loads(json.dumps(expected))
        assert len(client.of("summary")) == 1

        late = await connected(hub, passcode, token)  # the page is opened again later
        assert [m["type"] for m in late.messages] == ["lobby", "game", "summary"]
        await hub.handle(passcode, token, {"type": "answer", "option": 0, "answered": room.answered})
        assert client.messages[-1]["type"] == "error"
        return passcode, token, expected

    passcode, token, expected = asyncio.run(go())

    assert json.loads((tmp_path / "data" / passcode / SUMMARY_FILE).read_text()) == json.loads(json.dumps(expected))

    def worked_out_again(*args, **kw):
        raise AssertionError("the saved summary is the one shown")

    monkeypatch.setattr(hub_module, "summary", worked_out_again)

    async def restarted():
        hub = new_hub(cfg, tmp_path, pool)
        await hub.start()
        client = await connected(hub, passcode, token)
        assert [m["type"] for m in client.messages] == ["lobby", "game", "summary"]
        assert client.last("summary")["summary"] == json.loads(json.dumps(expected))

    asyncio.run(restarted())


def test_summary_is_saved_before_the_lobby_is_finished(cfg, tmp_path, pool, monkeypatch):
    saved: list[str] = []
    save_summary, save_lobby = Store.save_summary, Store.save_lobby

    def watched_summary(store, passcode, summary):
        saved.append("summary")
        save_summary(store, passcode, summary)

    def watched_lobby(store, lobby, setup):
        saved.append(f"lobby {lobby.stage.value}")
        save_lobby(store, lobby, setup)

    monkeypatch.setattr(Store, "save_summary", watched_summary)
    monkeypatch.setattr(Store, "save_lobby", watched_lobby)

    async def go():
        hub = new_hub(cfg, tmp_path, pool)
        passcode, token, client = await person_and_bot(hub, cfg)
        await person_plays(hub, passcode, token)
        assert saved.count("summary") == 1  # worked out and saved once
        assert saved.index("summary") < saved.index(f"lobby {Stage.FINISHED.value}")

    asyncio.run(go())


def test_finished_game_that_cannot_be_replayed_keeps_its_summary(cfg, tmp_path, pool):
    async def plays():
        hub = new_hub(cfg, tmp_path, pool)
        passcode, token, client = await person_and_bot(hub, cfg)
        await person_plays(hub, passcode, token)
        return passcode, token, client.last("summary")

    passcode, token, shown = asyncio.run(plays())
    (tmp_path / "data" / passcode / RECORD_FILE).write_text("not a record")  # as after a change of the rules

    async def restarted():
        hub = new_hub(cfg, tmp_path, pool)
        await hub.start()
        assert hub.room(passcode) is None
        client = await connected(hub, passcode, token)
        assert [m["type"] for m in client.messages] == ["lobby", "summary"]  # no game to show, only its result
        assert client.last("lobby")["lobby"]["stage"] == Stage.FINISHED and client.last("summary") == shown
        await hub.handle(passcode, token, {"type": "answer", "option": 0, "answered": 0})
        assert client.messages[-1]["type"] == "error"
        await hub.handle(passcode, token, {"type": "rematch"})
        assert client.messages[-1]["type"] == "lobby" and client.last("lobby")["lobby"]["stage"] == Stage.FLEETS
        await hub.handle(passcode, token, {"type": "ready", "ready": True})
        while hub.room(passcode) is None:
            await hub.handle(passcode, token, {"type": "auto_place"})
        await hub.idle()
        assert client.last("lobby")["lobby"]["stage"] == Stage.PLAYING

    asyncio.run(restarted())


def test_start_finishes_a_game_that_stopped_before_its_lobby_was_saved_as_finished(cfg, tmp_path, pool):
    async def plays():
        hub = new_hub(cfg, tmp_path, pool)
        passcode, token, client = await person_and_bot(hub, cfg)
        await person_plays(hub, passcode, token)
        return passcode, token, client.last("summary")

    passcode, token, shown = asyncio.run(plays())
    folder = tmp_path / "data" / passcode
    lobby = json.loads((folder / LOBBY_FILE).read_text())
    (folder / LOBBY_FILE).write_text(json.dumps({**lobby, "stage": Stage.PLAYING.value}))
    (folder / SUMMARY_FILE).unlink()  # the server stopped right after saving the last answer

    async def restarted():
        hub = new_hub(cfg, tmp_path, pool)
        await hub.start()
        await hub.idle()
        assert json.loads((folder / SUMMARY_FILE).read_text()) == shown["summary"]
        assert json.loads((folder / LOBBY_FILE).read_text())["stage"] == Stage.FINISHED.value
        client = await connected(hub, passcode, token)
        assert [m["type"] for m in client.messages] == ["lobby", "game", "summary"]
        assert client.last("summary") == shown

    asyncio.run(restarted())


def test_rematch(cfg, tmp_path, pool):
    async def go():
        hub = new_hub(cfg, tmp_path, pool)
        passcode, token, client = await person_and_bot(hub, cfg)
        await hub.handle(passcode, token, {"type": "rematch"})
        assert client.messages[-1]["type"] == "error"  # only once the game is over
        await person_plays(hub, passcode, token)
        store = Store(tmp_path / "data")
        finished = store.load_all()[0][0].lobby
        assert finished.stage is Stage.FINISHED
        client.clear()

        await hub.handle(passcode, token, {"type": "rematch"})
        assert [m["type"] for m in client.messages] == ["lobby"]
        lobby = client.last("lobby")["lobby"]
        assert lobby["stage"] == Stage.FLEETS and lobby["settings"] == finished.settings.to_json()
        assert [s["ready"] for s in lobby["seats"]] == [False, True]  # the person says when; the bot is ready
        assert lobby["seats"][HOST_SEAT]["fleet"] == list(finished.seats[HOST_SEAT].fleet)
        assert hub.room(passcode) is None
        again = store.load_all()[0][0]
        assert again.lobby.stage is Stage.FLEETS and again.lobby.seed != finished.seed and again.setup is None
        assert [(s.name, s.token, s.bot, s.faction, s.fleet) for s in again.lobby.seats] == [
            (s.name, s.token, s.bot, s.faction, s.fleet) for s in finished.seats]

        await hub.handle(passcode, token, {"type": "ready", "ready": True})  # and the next game starts
        while hub.room(passcode) is None:
            await hub.handle(passcode, token, {"type": "auto_place"})
        await hub.idle()
        assert client.last("lobby")["lobby"]["stage"] == Stage.PLAYING and not hub.room(passcode).over
        assert client.last("game")["view"]["answered"] == hub.room(passcode).answered

    asyncio.run(go())


def _titles(scene: dict) -> dict[int, str]:
    return {ship["uid"]: ship["title"] for ship in scene["ships"]}


def test_names_show_to_both_players_from_setup_on(cfg, tmp_path, pool):
    """A name is its owner's alone while fleets are built; from setup on both players see it, also after a restart."""
    names = ("Relentless", '"><b>x</b> \N{ROCKET}')

    async def go():
        hub = new_hub(cfg, tmp_path, pool)
        passcode, tokens, clients = await two_people(hub, cfg)
        for seat in PLAYERS:
            await hub.handle(passcode, tokens[seat], fleet_message(cfg, seat, names[seat]))
        for seat, client in enumerate(clients):
            seats = client.last("lobby")["lobby"]["seats"]
            assert seats[seat]["names"][0] == names[seat] and "names" not in seats[1 - seat]
            assert not any(json.dumps(names[1 - seat]) in json.dumps(message) for message in client.sent)
        for token in tokens:
            await hub.handle(passcode, token, {"type": "ready", "ready": True})
        for client in clients:
            assert [seat["names"][0] for seat in client.last("lobby")["lobby"]["seats"]] == list(names)
        shown = clients[0].last("setup")["setup"]
        assert [fleet[0] for fleet in shown["unplaced_names"]] == list(names)
        assert shown["next"]["given_name"] == names[shown["to_place"]]
        while hub.room(passcode) is None:
            await hub.handle(passcode, tokens[clients[0].last("setup")["setup"]["to_place"]], {"type": "auto_place"})
        table = {ship["owner"]: ship["given_name"] for ship in reversed(clients[1].last("setup")["setup"]["ships"])}
        assert table == dict(enumerate(names))  # each side's first ship
        return passcode, tokens, [_titles(client.last("game")["view"]["scene"]) for client in clients]

    passcode, tokens, titles = asyncio.run(go())
    assert titles[0] == titles[1] and set(names) < set(titles[0].values())

    async def restarted():
        hub = new_hub(cfg, tmp_path, pool)
        await hub.start()
        for token, before in zip(tokens, titles):
            client = await connected(hub, passcode, token)
            assert _titles(client.last("game")["view"]["scene"]) == before

    asyncio.run(restarted())


def test_a_setup_refusal_calls_a_ship_by_its_name(cfg, tmp_path, pool):
    async def go():
        hub = new_hub(cfg, tmp_path, pool)
        passcode, tokens, clients = await two_people(hub, cfg)
        for seat in PLAYERS:
            faction = factions(cfg)[seat]
            card = min((c for c in catalog() if c.kind == "ship" and c.faction == faction), key=lambda c: c.points)
            fleet = {"type": "fleet", "faction": faction, "cards": [card.id] * 2, "names": [f"Leader {seat}", ""]}
            await hub.handle(passcode, tokens[seat], fleet)
            await hub.handle(passcode, tokens[seat], {"type": "ready", "ready": True})
        for _ in PLAYERS:
            await hub.handle(passcode, tokens[clients[0].last("setup")["setup"]["to_place"]], {"type": "auto_place"})
        shown = clients[0].last("setup")["setup"]
        player = shown["to_place"]
        first = next(ship for ship in shown["ships"] if ship["owner"] == player)
        await hub.handle(passcode, tokens[player], {"type": "place", "x": first["x"], "y": first["y"],
                                                    "heading_deg": first["heading_deg"], "speed": first["speed"]})
        assert clients[player].last("error")["message"] == f"That overlaps Leader {player}."

    asyncio.run(go())


def test_names_reach_the_summary_the_replay_and_the_rematch(cfg, tmp_path, pool):
    async def go():
        hub = new_hub(cfg, tmp_path, pool)
        passcode, token, client = await person_and_bot(hub, cfg, start=False)
        await hub.handle(passcode, token, fleet_message(cfg, HOST_SEAT, "Relentless"))
        await hub.handle(passcode, token, {"type": "ready", "ready": True})
        while hub.room(passcode) is None:
            await hub.handle(passcode, token, {"type": "auto_place"})
        await person_plays(hub, passcode, token)
        assert client.last("summary")["summary"]["damage_by_unit"][0]["name"] == "Relentless"
        steps = json.loads(gzip.decompress(await hub.replay(passcode, token)))["steps"]
        assert all(step[scene]["ships"][0]["title"] == "Relentless" for step in steps for scene in ("scene", "open"))
        await hub.handle(passcode, token, {"type": "rematch"})
        assert client.last("lobby")["lobby"]["seats"][HOST_SEAT]["names"][0] == "Relentless"
        assert Store(tmp_path / "data").load_all()[0][0].lobby.seats[HOST_SEAT].names[0] == "Relentless"

    asyncio.run(go())


def test_timeouts_reach_the_saved_game_and_the_replay(cfg, tmp_path, pool):
    async def go():
        hub = new_hub(cfg, tmp_path, pool)
        timed = {**settings(cfg), "move_seconds": cfg.move_timer_max_s}
        passcode, tokens, _ = await two_people_playing(hub, cfg, timed)
        room, pick = hub.room(passcode), random.Random(SEED)
        room.time_out(room.waiting_on, "squadron")
        while not room.over:
            option = pick.randrange(len(room.game.current().options))
            await hub.handle(passcode, tokens[room.waiting_on],
                             {"type": "answer", "option": option, "answered": room.answered})
        assert len(room.timeouts) == 1
        assert Store(tmp_path / "data").load_all()[0][0].room.timeouts == room.timeouts
        steps = json.loads(gzip.decompress(await hub.replay(passcode, tokens[HOST_SEAT])))["steps"]
        assert [line for step in steps for line in step["log"]] == room.view(HOST_SEAT)["log"]

    asyncio.run(go())


def test_a_game_made_with_a_switch_off_is_played_recorded_replayed_and_rematched_with_it_off(cfg, tmp_path, pool):
    """The host's choice of the rules' switches reaches the game, its record, its replay and the next game."""
    feature = next(f for f in list_features(cfg.default_ruleset) if f.default)  # one that is on unless switched off

    async def go():
        hub = new_hub(cfg, tmp_path, pool)
        wanted = {**settings(cfg), "features": {feature.name: False}}
        passcode, token, client = await person_and_bot(hub, cfg, settings_=wanted)
        assert client.last("lobby")["lobby"]["settings"]["features"][feature.name] is False
        room = hub.room(passcode)
        assert dict(room.record().features)[feature.name] is False
        await person_plays(hub, passcode, token)
        record = room.record()
        assert dict(record.features)[feature.name] is False
        assert dict(record_ruleset(record).raw.features)[feature.name] is False  # a replay's rules have it off
        steps = json.loads(gzip.decompress(await hub.replay(passcode, token)))
        assert len(steps["steps"]) == len(record.answers) + 1

        await hub.handle(passcode, token, {"type": "rematch"})
        assert client.last("lobby")["lobby"]["settings"]["features"][feature.name] is False
        await hub.handle(passcode, token, {"type": "ready", "ready": True})
        while hub.room(passcode) is None:
            await hub.handle(passcode, token, {"type": "auto_place"})
        assert dict(hub.room(passcode).record().features)[feature.name] is False
        return passcode, token

    passcode, token = asyncio.run(go())

    async def restarted():  # the game in play goes on with it off after the server restarts
        hub = new_hub(cfg, tmp_path, pool)
        await hub.start()
        assert dict(hub.room(passcode).record().features)[feature.name] is False
        client = await connected(hub, passcode, token)
        assert client.last("lobby")["lobby"]["settings"]["features"][feature.name] is False

    asyncio.run(restarted())


def test_a_game_with_an_unknown_switch_is_refused(cfg, tmp_path, pool):
    async def go():
        hub = new_hub(cfg, tmp_path, pool)
        with pytest.raises(HubError) as refused:
            await hub.create({**settings(cfg), "features": {"no_such": True}}, "Carter")
        assert is_sentence(str(refused.value)) and "'no_such'" in str(refused.value)

    asyncio.run(go())


# ---- faults and stopping ----

def test_fault_after_bot_move_resends_state(cfg, tmp_path, pool, monkeypatch, caplog):
    """The bot moved, then the save failed: the players must see the move, and not be told it did not happen."""
    bot_move, save_game = GameRoom.bot_move, Store.save_game
    armed, fail_next_save, failed = [], [], []

    def watched(room: GameRoom) -> None:
        bot_move(room)
        if armed and not failed and not room.bot_to_move and not room.over:  # the decision is the person's again
            fail_next_save.append(True)

    def disk_full_once(store, *args, **kw):
        if fail_next_save:
            fail_next_save.clear()
            failed.append(True)
            raise OSError("no space left on device")
        save_game(store, *args, **kw)

    monkeypatch.setattr(GameRoom, "bot_move", watched)
    monkeypatch.setattr(Store, "save_game", disk_full_once)

    async def go():
        hub = new_hub(cfg, tmp_path, pool)
        passcode, token, client = await person_and_bot(hub, cfg)
        room = hub.room(passcode)
        await hub.idle()
        armed.append(True)
        client.clear()
        await person_plays(hub, passcode, token, until=lambda room: bool(failed))
        assert "no space left" in caplog.text

        errors = client.of("error")
        assert len(errors) == 1 and errors[0]["message"] not in (BOT_FAULT, SERVER_FAULT)
        assert "no space left" not in errors[0]["message"]
        after = client.messages[client.messages.index(errors[0]) + 1:]
        assert after[-1] == game_message(room, HOST_SEAT)
        view = after[-1]["view"]
        assert view["answered"] == room.answered and view["scene"]["pending"]["player"] == HOST_SEAT
        await hub.handle(passcode, token, {"type": "answer", "option": 0, "answered": view["answered"]})
        assert room.answered > view["answered"] and len(client.of("error")) == 1  # the game goes on
        await hub.idle()

    asyncio.run(go())


def test_game_whose_end_could_not_be_saved_is_finished_when_a_player_connects(cfg, tmp_path, pool, monkeypatch):
    save_summary = Store.save_summary
    faults = [OSError("no space left on device")]

    def disk_full_once(store, passcode, summary):
        if faults:
            raise faults.pop()
        save_summary(store, passcode, summary)

    monkeypatch.setattr(Store, "save_summary", disk_full_once)

    async def go():
        hub = new_hub(cfg, tmp_path, pool)
        passcode, token, client = await person_and_bot(hub, cfg)
        room = hub.room(passcode)
        await person_plays(hub, passcode, token)
        assert not faults and not client.of("summary")
        assert client.last("game")["view"]["answered"] == room.answered  # they do see the last move
        client.clear()
        back = await connected(hub, passcode, token)
        for anyone in (client, back):  # the one who stayed learns it too
            assert [m["type"] for m in anyone.messages] == ["lobby", "game", "summary"]
            assert anyone.last("lobby")["lobby"]["stage"] == Stage.FINISHED
        loaded = Store(tmp_path / "data").load_all()[0][0]
        assert loaded.lobby.stage is Stage.FINISHED and loaded.summary == back.last("summary")["summary"]

    asyncio.run(go())


def test_reply_never_goes_to_another_seats_connection(cfg, tmp_path, pool):
    async def go():
        hub = new_hub(cfg, tmp_path, pool)
        passcode, tokens, clients = await two_people_playing(hub, cfg)
        room = hub.room(passcode)
        pick = random.Random(SEED)
        while "course" not in room.view(room.waiting_on):
            await hub.handle(passcode, tokens[room.waiting_on],
                             {"type": "answer", "option": pick.randrange(len(options(room.view(room.waiting_on)))),
                              "answered": room.answered})
        decider = room.waiting_on
        second_tab = await connected(hub, passcode, tokens[decider])
        mine, theirs = clients[decider], clients[1 - decider]
        ask = {"type": "preview", "clicks": [0] * len(room.view(decider)["course"]["max_clicks"]), "side": None}
        unknown = max(c.connection for c in (*clients, second_tab)) + 1
        for named in (theirs.connection, unknown):  # the opponent's connection, or none at all
            for client in (mine, theirs, second_tab):
                client.clear()
            await hub.handle(passcode, tokens[decider], ask, connection=named)
            assert theirs.messages == []
            assert [m["type"] for m in mine.messages] == ["preview"] == [m["type"] for m in second_tab.messages]
            await hub.handle(passcode, tokens[decider], {"type": "rematch"}, connection=named)  # a refusal
            assert theirs.messages == [] and mine.messages[-1]["type"] == "error" == second_tab.messages[-1]["type"]
        for client in (mine, theirs, second_tab):
            client.clear()
        await hub.handle(passcode, tokens[decider], ask, connection=second_tab.connection)
        assert [m["type"] for m in second_tab.messages] == ["preview"] and mine.messages == [] == theirs.messages

    asyncio.run(go())


def test_connection_whose_state_cannot_be_built_is_not_registered(cfg, tmp_path, pool, monkeypatch):
    async def go():
        hub = new_hub(cfg, tmp_path, pool)
        passcode, tokens, clients = await two_people_playing(hub, cfg)
        room = hub.room(passcode)
        view = GameRoom.view

        def broken(room: GameRoom, player: int, **kw) -> dict:
            raise RuntimeError("the view broke")

        monkeypatch.setattr(GameRoom, "view", broken)
        late = Client()
        with pytest.raises(RuntimeError, match="the view broke"):
            await hub.connect(passcode, tokens[HOST_SEAT], late.send)
        monkeypatch.setattr(GameRoom, "view", view)
        decider = room.waiting_on
        await hub.handle(passcode, tokens[decider], {"type": "answer", "option": 0, "answered": room.answered})
        assert clients[HOST_SEAT].messages[-1]["type"] == "game"
        assert late.messages == []  # it was told it could not connect: it must not be sent to afterwards

    asyncio.run(go())


def test_one_seats_failing_view_does_not_stop_the_others(cfg, tmp_path, pool, monkeypatch, caplog):
    async def go():
        hub = new_hub(cfg, tmp_path, pool)
        passcode, tokens, clients = await two_people_playing(hub, cfg)
        room = hub.room(passcode)
        view = GameRoom.view
        for broken_seat in PLAYERS:  # whichever is sent to first
            def broken(room: GameRoom, player: int, **kw) -> dict:
                if player == broken_seat:
                    raise RuntimeError("the view broke")
                return view(room, player, **kw)

            monkeypatch.setattr(GameRoom, "view", broken)
            for client in clients:
                client.clear()
            decider = room.waiting_on
            await hub.handle(passcode, tokens[decider], {"type": "answer", "option": 0, "answered": room.answered})
            monkeypatch.setattr(GameRoom, "view", view)
            fine = clients[1 - broken_seat]
            assert fine.messages == [game_message(room, 1 - broken_seat)]
            assert clients[broken_seat].messages == [{"type": "error", "message": SERVER_FAULT}]
            assert "the view broke" in caplog.text

    asyncio.run(go())


def test_cancelled_send_still_wakes_the_bot(cfg, tmp_path, pool):
    class Cancelling(Client):
        cancel = False

        async def send(self, message: dict) -> None:
            if self.cancel:
                raise asyncio.CancelledError
            await super().send(message)

    async def go():
        hub = new_hub(cfg, tmp_path, pool)
        passcode, token, _ = await person_and_bot(hub, cfg)
        room = hub.room(passcode)
        await hub.idle()
        client = Cancelling()
        await hub.connect(passcode, token, client.send)
        client.cancel = True
        pick = random.Random(SEED)
        while not room.bot_to_move:  # the answer that hands the decision to the bot is cut off while it is sent
            with pytest.raises(asyncio.CancelledError):
                await hub.handle(passcode, token, {"type": "answer", "option": pick.randrange(
                    len(options(room.view(HOST_SEAT)))), "answered": room.answered})
        client.cancel = False
        await hub.idle()
        assert not room.bot_to_move  # the bot's turn was started all the same

    asyncio.run(go())


def test_start_twice_is_refused(cfg, tmp_path, pool):
    async def go():
        made = await new_hub(cfg, tmp_path, pool).create(settings(cfg), "Carter")
        hub = new_hub(cfg, tmp_path, pool)
        await hub.start()
        client = await connected(hub, made["passcode"], made["token"])
        with pytest.raises(RuntimeError, match="already"):
            await hub.start()
        await hub.handle(made["passcode"], made["token"], fleet_message(cfg, HOST_SEAT))
        assert client.messages[-1]["type"] == "lobby" and len(client.messages) == 2  # still the same lobby

    asyncio.run(go())


def test_failing_prune_is_logged_and_start_goes_on(cfg, tmp_path, pool, monkeypatch, caplog):
    async def go():
        made = await new_hub(cfg, tmp_path, pool).create(settings(cfg), "Carter")

        def broken(store, keep, spare=()):
            raise OSError("the disk went away")

        monkeypatch.setattr(Store, "prune_finished", broken)
        hub = new_hub(cfg, tmp_path, pool)
        await hub.start()
        assert "the disk went away" in caplog.text
        await connected(hub, made["passcode"], made["token"])  # the lobbies were read all the same

        passcode, token, client = await person_and_bot(hub, cfg)  # nor does it spoil the end of a game
        await person_plays(hub, passcode, token)
        assert client.messages[-1]["type"] == "summary" and not client.of("error")

    asyncio.run(go())


def test_shutdown_waits_for_the_bot_and_starts_no_more_turns(cfg, tmp_path, monkeypatch):
    thinking, go_on = threading.Event(), threading.Event()
    moves: list[int] = []
    bot_move = GameRoom.bot_move

    def slow(room: GameRoom) -> None:
        thinking.set()
        assert go_on.wait(timeout=10)
        bot_move(room)
        moves.append(room.answered)
        thinking.clear()

    async def go(pool):
        hub = new_hub(cfg, tmp_path, pool)
        passcode, token, client = await person_and_bot(hub, cfg)
        room = hub.room(passcode)
        await hub.idle()
        monkeypatch.setattr(GameRoom, "bot_move", slow)
        pick = random.Random(SEED)

        async def person_answers() -> None:
            await hub.handle(passcode, token, {"type": "answer", "option": pick.randrange(
                len(options(room.view(HOST_SEAT)))), "answered": room.answered})

        while not thinking.is_set():
            if not room.bot_to_move:
                await person_answers()
            await asyncio.sleep(0.001)
        stopping = asyncio.ensure_future(hub.shutdown())
        done, _ = await asyncio.wait([stopping], timeout=0.05)
        assert not done and not moves  # it waits for the bot that is thinking
        go_on.set()
        await asyncio.wait_for(stopping, timeout=10)
        assert len(moves) == 1 and not thinking.is_set()  # that answer ended, and was the last
        assert Store(tmp_path / "data").load_all()[0][0].room.answered == room.answered  # and it was saved

        while not room.bot_to_move:
            await person_answers()
        await connected(hub, passcode, token)
        await hub.idle()
        assert room.bot_to_move and len(moves) == 1  # no bot turn starts once the hub is stopping
        await hub.shutdown()  # twice does no harm

    with ThreadPoolExecutor(1) as pool:
        try:
            asyncio.run(go(pool))
        finally:
            go_on.set()  # never leave the worker thread waiting


# ---- review leftovers: a failed save of the end, a failing wake, a summary found late ----

def test_lobby_that_could_not_be_saved_as_finished_is_saved_when_a_player_connects(cfg, tmp_path, pool, monkeypatch):
    save_lobby = Store.save_lobby
    faults = [OSError("no space left on device")]

    def disk_full_once(store, lobby, setup):
        if lobby.stage is Stage.FINISHED and faults:
            raise faults.pop()
        save_lobby(store, lobby, setup)

    monkeypatch.setattr(Store, "save_lobby", disk_full_once)

    async def go():
        hub = new_hub(cfg, tmp_path, pool)
        passcode, token, client = await person_and_bot(hub, cfg)
        await person_plays(hub, passcode, token)
        assert not faults
        on_disk = lambda: json.loads((tmp_path / "data" / passcode / LOBBY_FILE).read_text())["stage"]  # noqa: E731
        assert on_disk() == Stage.PLAYING.value
        assert client.last("lobby")["lobby"]["stage"] == Stage.PLAYING  # nobody is told what is not saved
        client.clear()
        back = await connected(hub, passcode, token)
        assert on_disk() == Stage.FINISHED.value  # tried again, and saved this time
        for anyone in (client, back):
            assert [m["type"] for m in anyone.messages] == ["lobby", "game", "summary"]
            assert anyone.last("lobby")["lobby"]["stage"] == Stage.FINISHED

    asyncio.run(go())


def test_connection_is_not_registered_when_waking_the_bot_fails(cfg, tmp_path, pool, monkeypatch):
    async def go():
        hub = new_hub(cfg, tmp_path, pool)
        passcode, tokens, clients = await two_people_playing(hub, cfg)
        room = hub.room(passcode)
        wake = Hub._wake_bot

        def broken(hub: Hub, entry) -> None:
            raise RuntimeError("no task could be started")

        monkeypatch.setattr(Hub, "_wake_bot", broken)
        late = Client()
        with pytest.raises(RuntimeError, match="no task could be started"):
            await hub.connect(passcode, tokens[HOST_SEAT], late.send)
        monkeypatch.setattr(Hub, "_wake_bot", wake)
        told = list(late.messages)
        decider = room.waiting_on
        await hub.handle(passcode, tokens[decider], {"type": "answer", "option": 0, "answered": room.answered})
        assert clients[HOST_SEAT].messages[-1]["type"] == "game"
        assert late.messages == told == []  # it was told it could not connect: nothing is sent to it, then or later

    asyncio.run(go())


def test_summary_found_when_a_player_connects_goes_to_those_already_there(cfg, tmp_path, pool, monkeypatch):
    async def plays():
        hub = new_hub(cfg, tmp_path, pool)
        passcode, token, client = await person_and_bot(hub, cfg)
        await person_plays(hub, passcode, token)
        return passcode, token, client.last("summary")

    passcode, token, shown = asyncio.run(plays())
    (tmp_path / "data" / passcode / SUMMARY_FILE).unlink()  # finished on disk, but its summary is gone
    save_summary = Store.save_summary
    faults = [OSError("no space left on device")] * 2  # when the hub starts, and when the first player connects

    def disk_full_twice(store, code, summary):
        if faults:
            raise faults.pop()
        save_summary(store, code, summary)

    monkeypatch.setattr(Store, "save_summary", disk_full_twice)

    async def restarted():
        hub = new_hub(cfg, tmp_path, pool)
        await hub.start()
        first = await connected(hub, passcode, token)
        assert not faults and [m["type"] for m in first.messages] == ["lobby", "game"]
        first.clear()
        second = await connected(hub, passcode, token)
        assert [m["type"] for m in second.messages] == ["lobby", "game", "summary"] and second.last("summary") == shown
        assert first.messages == [shown]  # the summary alone: the rest they have

    asyncio.run(restarted())


# ---- how long unfinished games are kept ----

def _quiet_since(tmp_path, passcode: str, when: float) -> None:
    """The lobby's files last saved at ``when``: nothing has happened in it since."""
    for saved in (tmp_path / "data" / passcode).iterdir():
        os.utime(saved, (when, when))


def _idle_for(cfg) -> float:
    """Long enough ago that an unfinished game last touched then counts as idle, by the config."""
    return time.time() - cfg.unfinished_games_idle_days * hub_module.SECONDS_PER_DAY - 1


def test_idle_unfinished_games_are_deleted_when_the_hub_starts(cfg, tmp_path, pool):
    async def made():
        hub = new_hub(cfg, tmp_path, pool)
        quiet = await hub.create(settings(cfg), "Carter")
        busy = await hub.create(settings(cfg), "Sam")
        playing, tokens, _ = await two_people_playing(hub, cfg)
        return quiet, busy, playing, tokens

    quiet, busy, playing, tokens = asyncio.run(made())
    for passcode in (quiet["passcode"], playing):
        _quiet_since(tmp_path, passcode, _idle_for(cfg))
    _quiet_since(tmp_path, busy["passcode"], _idle_for(cfg) + 2)  # touched just within the idle time

    async def restarted():
        hub = new_hub(cfg, tmp_path, pool)
        await hub.start()
        for passcode, token in ((quiet["passcode"], quiet["token"]), (playing, tokens[0])):
            assert not (tmp_path / "data" / passcode).exists()
            with pytest.raises(NotFound):
                await hub.connect(passcode, token, Client().send)
        await connected(hub, busy["passcode"], busy["token"])

    asyncio.run(restarted())


def test_a_game_with_a_connected_player_is_never_deleted_as_idle(cfg, tmp_path, pool):
    """While the hub runs, the pruning that follows a new game deletes idle games from the disk and from the
    hub; a game someone is connected to stays, however long nothing has been saved in it."""
    async def go():
        hub = new_hub(cfg, tmp_path, pool)
        await hub.start()
        watched = await hub.create(settings(cfg), "Carter")
        left = await hub.create(settings(cfg), "Sam")
        watcher = await connected(hub, watched["passcode"], watched["token"])
        for made in (watched, left):
            _quiet_since(tmp_path, made["passcode"], _idle_for(cfg))
        await hub.create(settings(cfg), "Ada")  # pruning runs with the existing pruning
        assert not (tmp_path / "data" / left["passcode"]).exists()
        with pytest.raises(NotFound):
            await hub.join(left["passcode"], "Grace", "addr")
        assert (tmp_path / "data" / watched["passcode"]).exists()
        await hub.handle(watched["passcode"], watched["token"], fleet_message(cfg, HOST_SEAT))
        assert watcher.last("lobby")["lobby"]["seats"][HOST_SEAT]["fleet"]

    asyncio.run(go())


def test_finished_games_deleted_from_the_disk_are_dropped_by_the_hub_too(cfg, tmp_path, pool):
    one = dataclasses.replace(cfg, finished_games_kept=1)

    async def go():
        hub = new_hub(one, tmp_path, pool)
        await hub.start()
        games = []
        for _ in range(2):
            passcode, token, client = await person_and_bot(hub, cfg)
            await person_plays(hub, passcode, token)
            hub.disconnect(passcode, client.connection)
            games.append((passcode, token))
            os.utime(tmp_path / "data" / passcode / LOBBY_FILE, (len(games), len(games)))  # the first is older
        passcode, token, _ = await person_and_bot(hub, cfg)  # a game finishing prunes; so does a new one
        assert not (tmp_path / "data" / games[0][0]).exists()
        with pytest.raises(NotFound):
            await hub.connect(*games[0], Client().send)
        assert hub.room(games[0][0]) is None
        await connected(hub, *games[1])

    asyncio.run(go())


def test_rematch_from_a_game_ended_by_an_update(cfg, tmp_path, pool):
    """The sentence the players are shown offers a rematch: it takes them back to fleet building, saved, with the
    same seats and fleets, and whoever connects from then on is no longer told the game was ended."""
    async def plays():
        hub = new_hub(cfg, tmp_path, pool)
        passcode, tokens, _ = await two_people_playing(hub, cfg)
        return passcode, tokens

    passcode, tokens = asyncio.run(plays())
    (tmp_path / "data" / passcode / RECORD_FILE).write_text("not a record")

    async def restarted():
        hub = new_hub(cfg, tmp_path, pool)
        await hub.start()
        host = await connected(hub, passcode, tokens[0])
        assert "rematch" in host.last("ended")["message"]
        await hub.handle(passcode, tokens[0], {"type": "rematch"})
        lobby = host.last("lobby")["lobby"]
        assert lobby["stage"] == Stage.FLEETS and [s["ready"] for s in lobby["seats"]] == [False, False]
        assert lobby["seats"][HOST_SEAT]["fleet"] and all(seat["ships"] for seat in lobby["seats"])
        guest = await connected(hub, passcode, tokens[1])
        assert [m["type"] for m in guest.messages] == ["lobby"]

    asyncio.run(restarted())
    saved = Store(tmp_path / "data").load_all()[0][0]
    assert saved.lobby.stage is Stage.FLEETS and saved.room is None
    assert not (tmp_path / "data" / passcode / RECORD_FILE).exists()


# ---- squadrons ----

SQUADRON_FLEETS = (("victory-ii-class-star-destroyer", ["tie-fighter-squadron"] * 3),
                   ("cr90-corvette-a", ["x-wing-squadron", "y-wing-squadron"]))


async def two_people_with_squadrons(hub: Hub, cfg,
                                    settings_: dict | None = None) -> tuple[str, list[str], list[Client]]:
    """Two people whose fleets are ``SQUADRON_FLEETS``, both ships placed: only squadrons are left."""
    passcode, tokens, clients = await two_people(hub, cfg, settings_)
    for seat, (ship, squadrons) in enumerate(SQUADRON_FLEETS):
        await hub.handle(passcode, tokens[seat], {"type": "fleet", "faction": factions(cfg)[seat], "cards": [ship],
                                                  "squadrons": squadrons})
        await hub.handle(passcode, tokens[seat], {"type": "ready", "ready": True})
    for _ in PLAYERS:
        await hub.handle(passcode, tokens[clients[0].last("setup")["setup"]["to_place"]], {"type": "auto_place"})
    return passcode, tokens, clients


def _squadron_spots(table: dict) -> Iterator[tuple[float, float]]:
    """Places in front of the first ship of the player to place, clear of the squadrons already down."""
    player = table["to_place"]
    ship = next(ship for ship in table["ships"] if ship["owner"] == player)
    step = 2 * table["squadron_radius_mm"]
    for across in range(-6, 7):
        for along in (2, 3, 4, 5, 6):
            x, y = ship["x"] + across * step, ship["y"] + along * step * (1 if player == 0 else -1)
            if all(math.hypot(x - q["x"], y - q["y"]) > step for q in table["squadrons"]):
                yield x, y


async def _place_squadron(hub: Hub, passcode: str, tokens: list[str], clients: list[Client]) -> dict:
    """A squadron of the player to place goes down at the first place the server takes; the message that was taken."""
    table = clients[0].last("setup")["setup"]
    player = table["to_place"]
    for x, y in _squadron_spots(table):
        message = {"type": "place_squadron", "card": table["unplaced_squadrons"][player][0], "x": x, "y": y}
        clients[player].clear()
        await hub.handle(passcode, tokens[player], message)
        if clients[player].messages[-1]["type"] != "error":
            return message
    raise AssertionError("no place was taken")


def test_squadrons_are_placed_in_pairs_and_the_table_reloads_in_the_middle_of_one(cfg, tmp_path, pool):
    async def go():
        hub = new_hub(cfg, tmp_path, pool)
        passcode, tokens, clients = await two_people_with_squadrons(hub, cfg)
        for client, seat in zip(clients, PLAYERS):  # each fleet is shown to both from setup on
            shown = client.last("lobby")["lobby"]["seats"]
            assert [s["squadrons"] for s in shown] == [squadrons for _, squadrons in SQUADRON_FLEETS]
        first = clients[0].last("setup")["setup"]["to_place"]
        placed = await _place_squadron(hub, passcode, tokens, clients)
        table = clients[1 - first].last("setup")["setup"]
        assert (table["to_place"], table["may_place"], len(table["squadrons"])) == (first, ["squadron"], 1)

        # the same message again (a double tap) is refused, to its sender alone, and changes nothing
        await refused_quietly(hub, passcode, tokens[first], clients[first], clients[1 - first], placed)
        await hub.shutdown()

        again = new_hub(cfg, tmp_path, pool)  # the server restarts in the middle of the pair
        await again.start()
        clients = [await connected(again, passcode, token) for token in tokens]
        assert clients[0].last("setup")["setup"] == table
        await _place_squadron(again, passcode, tokens, clients)
        assert clients[0].last("setup")["setup"]["to_place"] == 1 - first
        while again.room(passcode) is None:
            await again.handle(passcode, tokens[clients[0].last("setup")["setup"]["to_place"]], {"type": "auto_place"})
        flown = [s.card_id for s in again.room(passcode).game.state.squadrons]
        assert sorted(flown) == sorted(card for _, squadrons in SQUADRON_FLEETS for card in squadrons)

    asyncio.run(go())


def test_malformed_squadron_places_during_setup(cfg, tmp_path, pool):
    async def go():
        hub = new_hub(cfg, tmp_path, pool)
        passcode, tokens, clients = await two_people_with_squadrons(hub, cfg)
        table = clients[0].last("setup")["setup"]
        placer = table["to_place"]
        card, other = table["unplaced_squadrons"][placer][0], table["unplaced_squadrons"][1 - placer][0]
        x, y = next(_squadron_spots(table))
        bad = [{"type": "place_squadron", "card": card, "x": value, "y": y}
               for value in (float("nan"), float("inf"), float("-inf"), 10**400, 1e308, -1e308, "1", True, None, [1],
                             {})]
        bad += [{"type": "place_squadron", "card": value, "x": x, "y": y}
                for value in (other, "no-such-squadron", "", 3, None, True, [card], {card: 1},
                              SQUADRON_FLEETS[placer][0])]
        bad.append({"type": "place", "x": x, "y": y, "heading_deg": 0, "speed": 1})  # the ships are all placed
        for message in bad:
            await refused_quietly(hub, passcode, tokens[placer], clients[placer], clients[1 - placer], message)
            await refused_quietly(hub, passcode, tokens[1 - placer], clients[1 - placer], clients[placer], message)
        loaded = Store(tmp_path / "data").load_all()[0][0]
        assert loaded.lobby.stage is Stage.SETUP and loaded.setup.to_json() == table  # nothing changed

    asyncio.run(go())


def test_a_bot_places_its_squadrons_and_plays_them(cfg, tmp_path, pool):
    async def go():
        hub = new_hub(cfg, tmp_path, pool)
        passcode, token, client = await person_and_bot(hub, cfg)
        await hub.idle()
        lobby = client.last("lobby")["lobby"]
        assert lobby["seats"][GUEST_SEAT]["squadrons"] and not lobby["seats"][HOST_SEAT]["squadrons"]
        state = hub.room(passcode).game.state
        assert [s.card_id for s in state.squadrons if s.owner == GUEST_SEAT] == lobby["seats"][GUEST_SEAT]["squadrons"]

    asyncio.run(go())


async def asked_for_a_spot(hub: Hub, cfg, settings_: dict | None = None) -> tuple[str, list[str], list[Client]]:
    """Two people whose game with squadrons, in which they did as little as they could (random courses could leave the
    table and end it), now asks one of them where a squadron goes."""
    passcode, tokens, clients = await two_people_with_squadrons(hub, cfg, settings_)
    while (room := hub.room(passcode)) is None:
        await hub.handle(passcode, tokens[clients[0].last("setup")["setup"]["to_place"]], {"type": "auto_place"})
    while (asked := room.game.current()).kind != SQUADRON_MOVE:
        payloads = [option.payload for option in asked.options]
        little = ("move",) if asked.kind == SQUADRON_ACTION else inaction(room.game, asked, cfg.timeout_dial)
        await hub.handle(passcode, tokens[asked.player],
                         {"type": "answer", "option": payloads.index(little), "answered": room.answered})
    return passcode, tokens, clients


async def _answer_at_random(hub: Hub, passcode: str, tokens: list[str], pick: random.Random) -> None:
    room = hub.room(passcode)
    await hub.handle(passcode, tokens[room.waiting_on],
                     {"type": "answer", "option": pick.randrange(len(options(room.view(room.waiting_on)))),
                      "answered": room.answered})


def test_a_free_spot_survives_a_restart_and_is_in_both_players_replays(cfg, tmp_path, pool):
    async def go():
        pick = random.Random(SEED)
        hub = new_hub(cfg, tmp_path, pool)
        passcode, tokens, clients = await asked_for_a_spot(hub, cfg)
        room = hub.room(passcode)
        me, now, other = room.waiting_on, room.answered, clients[1 - room.waiting_on]
        asked = clients[me].last("game")["view"]["scene"]["pending"]
        squadron = next(s for s in room.view(me)["scene"]["squadrons"] if s["uid"] == asked["spot"]["squadron"])
        point = {"x": squadron["centre"][0] + 0.1, "y": squadron["centre"][1] + 0.2}

        # what a spot would do is told to the one who asks, with the point it is about; the other player may not ask
        for client in clients:
            client.clear()
        for x, legal in ((point["x"], True), (0, False)):
            await hub.handle(passcode, tokens[me], {"type": "preview_spot", "x": x, "y": point["y"]})
            told = clients[me].last("preview_spot")
            assert (told["x"], told["y"], told["result"]["legal"]) == (x, point["y"], legal)
        assert is_sentence(told["result"]["reason"])
        assert [m["type"] for m in clients[me].messages] == ["preview_spot"] * 2 and not other.messages
        await refused_quietly(hub, passcode, tokens[1 - me], other, clients[me], {"type": "preview_spot", **point})

        async def refused(seat: int, message: dict) -> None:
            await refused_quietly(hub, passcode, tokens[seat], clients[seat], clients[1 - seat], message)

        no_numbers = (float("nan"), float("inf"), float("-inf"), 10**400, "1", True, None, [1], {})
        for axis in ("x", "y"):
            for value in (*no_numbers, 1e308, -1e308):
                await refused(me, {"type": "spot", **point, axis: value, "answered": now})
            for value in no_numbers:
                await refused(me, {"type": "preview_spot", **point, axis: value})
        for answered in (now - 1, now + 1, -1):
            await refused(me, {"type": "spot", **point, "answered": answered})
        await refused(1 - me, {"type": "spot", **point, "answered": now})
        assert room.answered == now
        assert Store(tmp_path / "data").load_all()[0][0].room.answered == now

        await hub.handle(passcode, tokens[me], {"type": "spot", **point, "answered": now})
        assert room.game.state.history[now] == ("spot", point["x"], point["y"])
        after = room.answered
        await refused(me, {"type": "spot", **point, "answered": now})
        assert room.answered == after
        await hub.shutdown()

        again = new_hub(cfg, tmp_path, pool)  # the server starts again over the same files
        await again.start()
        room = again.room(passcode)
        assert room.answered == after
        assert next(s for s in room.view(me)["scene"]["squadrons"]
                    if s["uid"] == squadron["uid"])["centre"] == list(point.values())
        while not room.over:
            await _answer_at_random(again, passcode, tokens, pick)
        for seat in PLAYERS:
            replay = json.loads(gzip.decompress(await again.replay(passcode, tokens[seat])))
            step = replay["steps"][now + 1]
            assert replay["you"] == seat and step["answer"] is None and step["spot"] == list(point.values())
            assert [line["to"] for line in step["log"] if line["kind"] == "squadron_moved"] == [list(point.values())]

    asyncio.run(go())


def _lost_points(room: GameRoom, by: int) -> tuple[int, int]:
    """What the opponent of player ``by`` scored for ``by``'s ships and for its squadrons, from the final position."""
    ctx, state = room.game.ctx, room.game.state
    return (sum(ctx.cards[s.card_id].points for s in state.ships if s.destroyed and s.owner == by),
            sum(ctx.squadron_cards[s.card_id].points for s in state.squadrons if s.destroyed and s.owner == by))


def test_a_whole_game_with_squadrons_against_a_bot(cfg, tmp_path, pool, caplog):
    """From the first message to the summary, the replay and a rematch, with squadrons on both sides."""
    async def go():
        hub = new_hub(cfg, tmp_path, pool)
        passcode, token, client = await person_and_bot(hub, cfg, start=False)
        ship, squadrons = SQUADRON_FLEETS[HOST_SEAT]
        await hub.handle(passcode, token, {"type": "fleet", "faction": factions(cfg)[HOST_SEAT], "cards": [ship],
                                           "squadrons": squadrons})
        await hub.handle(passcode, token, {"type": "ready", "ready": True})
        while hub.room(passcode) is None:
            await hub.handle(passcode, token, {"type": "auto_place"})
        room = hub.room(passcode)
        owners = {s.uid: s.owner for s in room.game.state.squadrons}
        assert set(owners.values()) == set(PLAYERS)
        await person_plays(hub, passcode, token)
        assert not client.of("error") and not caplog.records, caplog.text
        assert client.last("lobby")["lobby"]["stage"] == Stage.FINISHED

        # every kind of thing a squadron does was done, by squadrons of both sides
        entries = room.view(HOST_SEAT)["log"]
        for kind in ("squadron_activated", "squadron_moved"):
            assert {owners[e["squadron"]] for e in entries if e["kind"] == kind} == set(PLAYERS)
        assert any(e["from"] != e["to"] for e in entries if e["kind"] == "squadron_moved")
        attacks = [e for e in entries if e["kind"] == "attack_declared" and e["attacker"] in owners]
        assert attacks

        shown = client.last("summary")["summary"]
        assert shown == Store(tmp_path / "data").load_all()[0][0].summary
        result = room.record().result
        assert shown["scores"] == list(result.scores) and shown["finished"]
        for player in PLAYERS:
            ships, flown = _lost_points(room, 1 - player)
            assert shown["points_from_squadrons"][player] == flown
            assert shown["points_by_round"][player][-1] == ships + flown == room.game.state.players[player].score
        assert {u["uid"] for u in shown["damage_by_unit"]} >= set(owners)

        told = json.loads(gzip.decompress(await hub.replay(passcode, token)))
        assert len(told["steps"]) == room.answered + 1
        assert not caplog.records, caplog.text

        await hub.handle(passcode, token, {"type": "rematch"})
        lobby = client.last("lobby")["lobby"]
        assert lobby["stage"] == Stage.FLEETS
        assert lobby["seats"][HOST_SEAT]["squadrons"] == squadrons
        await hub.handle(passcode, token, {"type": "ready", "ready": True})
        while hub.room(passcode) is None:
            await hub.handle(passcode, token, {"type": "auto_place"})
        await hub.idle()
        assert {s.owner for s in hub.room(passcode).game.state.squadrons} == set(PLAYERS)
        assert not client.of("error")

    asyncio.run(go())


def test_a_bot_with_more_squadrons_than_its_ship_has_room_for_finishes_setup(cfg, tmp_path, pool):
    """It gets the rule a person gets, and the lobby does not go back to fleet building."""
    async def go():
        hub = new_hub(cfg, tmp_path, pool)
        largest = {**settings(cfg), "points_limit": cfg.points_max}
        passcode, token, client = await person_and_bot(hub, cfg, start=False, settings_=largest)
        seat = hub._entries[passcode].lobby.seats[GUEST_SEAT]
        seat.fleet, seat.names = ("hammerhead-torpedo-corvette",), ("",)
        seat.squadrons = ("z-95-headhunter-squadron",) * 47  # more than random places leave room for round one ship
        await hub.handle(passcode, token, {"type": "ready", "ready": True})
        while hub.room(passcode) is None:
            assert not client.of("error"), client.last("error")
            assert client.last("setup")["setup"]["to_place"] == HOST_SEAT
            await hub.handle(passcode, token, {"type": "auto_place"})
        state = hub.room(passcode).game.state
        assert [s.card_id for s in state.squadrons if s.owner == GUEST_SEAT] == list(seat.squadrons)
        await hub.shutdown()

    asyncio.run(go())


def _lay(entry, table: setup_stage.SetupState) -> None:
    """Put ``table`` in the place of a lobby's setup, with fleets to match."""
    entry.setup = table
    for seat, fleet, squadrons in zip(entry.lobby.seats, table.fleets, table.squadrons):
        seat.fleet, seat.names, seat.squadrons = fleet, ("",) * len(fleet), squadrons


def _no_luck(*args):
    raise ValueError("no legal place in so many attempts")


def test_a_ship_without_room_takes_both_players_back_to_fleets(cfg, tmp_path, pool):
    """A person's zone is full before their last ship: Auto-place ends the setup, and the next one can be finished."""
    async def go():
        hub = new_hub(cfg, tmp_path, pool)
        passcode, tokens, clients = await two_people_with_squadrons(hub, cfg)
        entry = hub._entries[passcode]
        seed = entry.lobby.seed
        _lay(entry, _full_zone(cfg, entry.setup.play_area))
        fleets = [(seat.fleet, seat.squadrons) for seat in entry.lobby.seats]
        x, y = entry.setup.placed_squadrons[0][1].x, entry.setup.placed_squadrons[0][1].y
        await hub.handle(passcode, tokens[0], {"type": "place", "x": x + 60, "y": y, "heading_deg": 90, "speed": 1})
        assert clients[0].last("error")["message"].startswith("That overlaps") and not clients[1].of("error")
        assert entry.lobby.stage is Stage.SETUP  # by hand they are only refused
        await hub.handle(passcode, tokens[0], {"type": "auto_place"})
        for client in clients:
            assert client.last("error")["message"] == (
                "There is no room left in Carter's deployment zone for MC75 Armored Cruiser, so this setup cannot be "
                "finished: it starts again from the fleets.")
            assert is_sentence(client.last("error")["message"])
            lobby = client.messages[-1]["lobby"]
            assert lobby["stage"] == Stage.FLEETS and not any(seat["ready"] for seat in lobby["seats"])
        assert [(seat.fleet, seat.squadrons) for seat in entry.lobby.seats] == fleets and entry.lobby.seed != seed
        saved = Store(tmp_path / "data").load_all()[0][0]
        assert saved.lobby.stage is Stage.FLEETS and saved.setup is None and saved.problem is None

        for seat in PLAYERS:
            await hub.handle(passcode, tokens[seat], fleet_message(cfg, seat))
            await hub.handle(passcode, tokens[seat], {"type": "ready", "ready": True})
        while hub.room(passcode) is None:
            assert entry.lobby.stage is Stage.SETUP
            await hub.handle(passcode, tokens[entry.setup.to_place], {"type": "auto_place"})
        assert entry.lobby.stage is Stage.PLAYING

    asyncio.run(go())


@pytest.mark.parametrize("hole", [True, False])
def test_a_bot_looks_everywhere_before_it_gives_up_on_a_ship(cfg, tmp_path, pool, monkeypatch, hole):
    async def go():
        hub = new_hub(cfg, tmp_path, pool)
        passcode, token, client = await person_and_bot(hub, cfg, start=False)
        await hub.handle(passcode, token, {"type": "ready", "ready": True})
        entry = hub._entries[passcode]
        full = _full_zone(cfg, entry.setup.play_area, GUEST_SEAT, hole=hole)
        ship = full.placed[HOST_SEAT][0]
        _lay(entry, dataclasses.replace(full, placed=((), full.placed[GUEST_SEAT]), turn=HOST_SEAT))
        monkeypatch.setattr(setup_stage, "random_ship_placement", _no_luck)
        await hub.handle(passcode, token, {"type": "place", "x": ship.pose.x, "y": ship.pose.y,
                                           "heading_deg": 90, "speed": ship.speed})
        if hole:
            assert not client.of("error") and hub.room(passcode) is not None
        else:
            name = entry.lobby.seats[GUEST_SEAT].name
            assert client.last("error")["message"].startswith(
                f"There is no room left in {name}'s deployment zone for MC75 Armored Cruiser, so ")
            assert entry.lobby.stage is Stage.FLEETS and entry.setup is None
        await hub.shutdown()

    asyncio.run(go())


def test_a_game_without_squadrons_takes_none(cfg, tmp_path, pool):
    """A fleet with squadrons is kept, but its player cannot be ready; one from before there were any can."""
    async def go():
        hub = new_hub(cfg, tmp_path, pool)
        passcode, tokens, clients = await two_people(hub, cfg, {**settings(cfg), "features": {"squadrons": False}})
        ship, squadrons = SQUADRON_FLEETS[HOST_SEAT]
        fleet = {"type": "fleet", "faction": factions(cfg)[HOST_SEAT], "cards": [ship]}
        await hub.handle(passcode, tokens[HOST_SEAT], {**fleet, "squadrons": squadrons})
        assert clients[HOST_SEAT].last("lobby")["lobby"]["problems"] == [SQUADRONS_OFF]
        await hub.handle(passcode, tokens[HOST_SEAT], {"type": "ready", "ready": True})
        assert clients[HOST_SEAT].last("error")["message"] == f"Your fleet is not ready: {SQUADRONS_OFF}"
        await hub.handle(passcode, tokens[HOST_SEAT], fleet)  # without ``squadrons``: none
        await hub.handle(passcode, tokens[HOST_SEAT], {"type": "ready", "ready": True})
        shown = clients[HOST_SEAT].last("lobby")["lobby"]["seats"][HOST_SEAT]
        assert shown["ready"] and shown["squadrons"] == []

    asyncio.run(go())


def test_a_rematch_keeps_the_squadrons(cfg, tmp_path, pool):
    async def go():
        hub = new_hub(cfg, tmp_path, pool)
        passcode, tokens, clients = await two_people_with_squadrons(hub, cfg)
        while hub.room(passcode) is None:
            await hub.handle(passcode, tokens[clients[0].last("setup")["setup"]["to_place"]], {"type": "auto_place"})
        await hub.shutdown()
        (tmp_path / "data" / passcode / RECORD_FILE).write_text("not a record")  # the quickest way for a game to end
        again = new_hub(cfg, tmp_path, pool)
        await again.start()
        host = await connected(again, passcode, tokens[HOST_SEAT])
        await again.handle(passcode, tokens[HOST_SEAT], {"type": "rematch"})
        lobby = host.last("lobby")["lobby"]
        assert lobby["stage"] == Stage.FLEETS
        assert lobby["seats"][HOST_SEAT]["squadrons"] == SQUADRON_FLEETS[HOST_SEAT][1]
        saved = Store(tmp_path / "data").load_all()[0][0].lobby
        assert [list(seat.squadrons) for seat in saved.seats] == [squadrons for _, squadrons in SQUADRON_FLEETS]

    asyncio.run(go())
