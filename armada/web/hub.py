"""The hub: every lobby and game on the server, the messages players send, and what each of them is sent back.

One ``Hub`` owns all lobbies. ``create`` and ``join`` (the HTTP side) hand out a passcode and a seat's secret
token; ``connect`` registers a connection (a ``send`` coroutine) for a seat and sends it the seat's current
state; ``handle`` applies one client message; ``check_clock``, which the hub calls itself in time, answers for a
person whose move timer has run out. After every change the hub saves through the store and sends every
connected player of that lobby their own message: nothing is ever built from the true game, every ``game``
message is ``room.view(player)`` and every ``lobby`` message is ``Lobby.to_json(that player's token)``.

Client messages (``type`` and its fields)::

    set_bot {seat, bot, faction}   fleet {faction, cards, names?, squadrons?}   ready {ready}
    remove_player {seat}   place {x, y, heading_deg, speed}   place_squadron {card, x, y}   auto_place {}
    answer {option, answered}   course {clicks, side, answered}   preview {clicks, side}
    spot {x, y, answered}   preview_spot {x, y}   rematch {}

``cards`` are the fleet's ships and ``squadrons`` its squadrons; left out, it has none.
``names`` is one name for each of ``cards`` ("" for an unnamed ship); left out, no ship has one. The names are
the lobby's: the setup table, the game's room, its summary and its replay are given them.
``spot`` puts the squadron the player is asked about at a point, in mm; ``preview_spot`` asks what that would do.

Server messages::

    lobby {lobby}   setup {setup}   game {view, clock}   summary {summary}   ended {message}   (the state)
    thinking {player}   preview {clicks, side, result}   preview_spot {x, y, result}   error {message}

What a connection is sent as state depends on the stage: ``lobby`` while seats and fleets are open; ``setup``
during setup; ``game`` while playing; ``game`` then ``summary`` when finished; ``ended`` when an update ended the
game. A new connection, and every connection when the stage has just changed, gets ``lobby`` first. A finished
game that can no longer be replayed (the rules changed since) has no ``game`` message: its players get ``lobby``
and the ``summary`` that was saved when it finished. If one seat's state cannot be built, that seat's connection
gets ``error`` in its place and the others get theirs.

The summary of a game is worked out once, when the game finishes, and saved before the lobby is saved as
finished; after a restart the saved one is shown. A game found over while its lobby still says it is being
played (the server stopped in between, or a save failed) is finished when the hub starts or a player connects; for
the player the game itself is saved again first, since its last save may be the one that failed.

The move timer. A game made with ``move_seconds`` in its settings has a ``MoveClock`` while the hub holds it: each
person's time for the current turn of the room, not saved, so it is full again after a restart. It runs only while
the game is being played, waits for that person, somebody (either player) is connected and the hub is not stopping;
otherwise it stands still and later goes on from there. A ``game`` message's ``clock`` is ``MoveClock.to_json`` as it
stands when the message is made, or null for a game without a timer or one that is over. While a clock runs, one task
per lobby sleeps until it will be ``move_timer_grace_seconds`` past zero and then calls ``check_clock``, which decides
by the hub's own time: too early, and the task is made anew; else the person's decisions are answered by the room
(``GameRoom.time_out``) until the game asks someone else or a new turn starts, and that is saved, sent, and followed by
the bot like any answer. A person asked again in the turn in which their time ran out is due at once, so they are
answered for at once. If answering fails, what was answered before the fault is saved all the same. If answering or
saving fails, that is logged, the players are told and sent the state again, and both clocks are full again: what is
still to be answered is tried again when they have run out, not at once. In a game that is over no clock starts again,
and the players are told something else: if its end could not be saved, it is finished when a player connects (above).

Errors. A message that is refused (malformed, not allowed now, not legal) is answered with ``error {message}``
to its sender only: the connection named in ``handle`` when it is one of the sender's own, or else all of that
seat's connections. Only when setup cannot begin or go on, which takes the lobby back to fleet building, does the
``error`` that says why go to every connection of both players. Nothing a browser sends makes ``handle`` raise. The
exceptions are for the caller to turn into an HTTP error or a closed socket: ``NotFound`` (no such game, or the token
has no seat in it; from ``join``, ``connect`` and ``handle``), ``RateLimited`` (``join`` and ``create``), and plain
``HubError`` (a refused ``create`` or ``join``). Their text is a sentence for the player.

The replay. ``replay`` (the HTTP side, like ``create`` and ``join``) answers a seated player of a finished game
with the game's position after every answer, as that player saw it and with both sides' hidden information
(``armada.web.replay``): once a game is over nothing in it is hidden any more. It is refused for every other
stage, so it can never show a game that is being played. The record is taken under the lobby's lock; the steps
are built from it, turned into JSON text and compressed, in the executor, outside the lock. A finished game's
replay is built once, for all its seats, and kept for ``replay_cache_seconds`` (at most ``replay_cache_games``
games, the least recently asked for going first); asks that come while it is being built wait for that one build.
A rematch drops it.

Passcode guessing. Joining, a replay asked for with an unknown passcode or token and a socket refused for one
all count against one limit per address (``join_attempts_per_minute``): ``RateLimited`` once it is reached, also
for a socket (``connect``) and a replay. Watching one's own replay again does not count. ``replay`` says the same
``NotFound`` sentence for an unknown passcode and for a token with no seat in the game, so its answer does not tell
which passcodes exist.

Order and threads. One ``asyncio.Lock`` per lobby serialises everything that reads or changes it, ``connect``
included. Bots think in the executor, never on the event loop; the lobby's lock is held across each bot answer,
so nothing reads the room meanwhile (the room has no locks of its own). A bot's turn runs as a task of its own:
``handle`` returns once the person's change is sent, and ``idle()`` waits for the bots. The lock is released
between a bot's answers and is fair, so a player who connects while a bot thinks waits for one answer at most.
A bot that fails is logged and the players are told; it is asked again the next time a player sends a message
or connects. When the bot's answer applied but saving or sending it failed, every player is told so and sent
the state again, as after such a fault in ``handle``, and the bot goes on. ``shutdown()`` lets the answer being
thought out end and starts no more.

The clock is brought up to date under the lock after everything that may have changed the room, before the state is
sent, and its task is made anew each time. A browser's answer and ``check_clock`` that come in the same moment take the
lock one after the other: the second finds the game as the first left it, so the answer is refused as already given,
or the person is no longer due. ``disconnect`` cannot wait for the lock and may come while a bot thinks on another
thread: it only stops the clock, which needs nothing from the room.

Keeping games. The hub keeps the ``finished_games_kept`` most recent ended games and deletes unfinished ones in
which nothing has been saved for ``unfinished_games_idle_days``: when it starts, when a game finishes and when a
game is made. What is deleted from the disk is dropped from the hub too; a game with a player connected is never
deleted.

Saving is synchronous file writing on the event loop: the files are small, and the next message must not be
handled before the last one is saved. A game is saved before its lobby is saved as ``playing``.
"""

from __future__ import annotations

import asyncio
import contextlib
import functools
import gzip
import itertools
import json
import logging
import random
import time
from collections import OrderedDict, deque
from collections.abc import Awaitable, Callable, Mapping, Sequence
from concurrent.futures import Executor
from dataclasses import dataclass, field
from typing import Any

from armada.data.config import load_measurements
from armada.engine.records import GameRecord
from armada.rules.compiler import load_ruleset
from armada.scenarios.scenario import scenario_from_text, scenario_to_toml
from armada.seats.registry import HUMAN
from armada.web import lobby as lobbies
from armada.web import setup_stage
from armada.web.clock import MoveClock
from armada.web.config import WebConfig
from armada.web.lobby import SEED_BITS, Lobby, LobbyError, Settings, Stage
from armada.web.replay import replays
from armada.web.room import SCENARIO_NAME, GameRoom, RoomError
from armada.web.setup_stage import SetupState
from armada.web.stats import summary
from armada.web.store import Store

log = logging.getLogger(__name__)

SECONDS_PER_MINUTE = 60.0  # unit conversion: join and create attempts are limited per minute
SECONDS_PER_DAY = 86400.0  # unit conversion: how long an unfinished game may lie idle is set in days
Send = Callable[[dict[str, Any]], Awaitable[None]]
GZIP_MTIME = 0  # no time in a compressed replay: the same game gives the same bytes

TOO_MANY_ATTEMPTS = "Too many attempts from here; wait a minute and try again."
TOO_MANY_GAMES = "Too many new games from here; wait a minute and try again."
NO_SUCH_GAME = "There is no game with that passcode."
NO_SEAT = "You do not have a seat in this game; join it with the passcode."
REMOVED = "The host removed you from this game."
ENDED_BY_UPDATE = "This game was ended by an update to the game. You can start a new one with a rematch."
SERVER_FAULT = "Something went wrong on the server; please try again."
BOT_FAULT = "The bot ran into a problem and has not moved; it will try again when you do something."
AFTER_BOT_FAULT = "Something went wrong on the server after the bot moved; this is the game as it stands."
ALREADY_STARTED = "the hub has already started"  # for the programmer, not a player
NOT_A_MESSAGE = "That is not a message the game understands."
TIMEOUT_FAULT = "Something went wrong on the server when a player's time ran out, so the clocks start again."
TIMEOUT_END_FAULT = ("Something went wrong on the server when a player's time ran out and the game ended; if its "
                     "summary does not show, reload the page.")
BAD_SETTINGS = "A game's settings are its rules, fleet points and table."
NO_ROOM_FOR_SHIP = ("There is no room left in {player}'s deployment zone for {ship}, so this setup cannot be finished: "
                    "it starts again from the fleets.")
NOT_IN_SETUP = "No fleets are being placed right now."
NOT_PLAYING = "No game is being played right now."
NO_REMATCH_YET = "A rematch can start once this game is over."
REPLAY_NOT_OVER = "The replay can be watched once the game is over."
REPLAY_GONE = "This game can no longer be replayed: the game's rules have changed since it was played."
REPLAY_NOT_FOUND = "There is no finished game with that passcode that you played in."  # unknown passcode or token

_OPEN = (Stage.LOBBY, Stage.FLEETS)
_WITH_GAME = (Stage.PLAYING, Stage.FINISHED)
_OVER = (Stage.FINISHED, Stage.ENDED_BY_UPDATE)


class HubError(Exception):
    """A request the hub refuses; the message is a sentence for the player."""


class NotFound(HubError):
    """No game has that passcode, or the token has no seat in it."""


class RateLimited(HubError):
    """Too many attempts to join a game, or to make one, from one address."""


# ---- the shapes of client messages ----

def _is_whole(value: object) -> bool:
    return type(value) is int  # ``type is``: true/false are not numbers here


def _is_number(value: object) -> bool:
    return type(value) in (int, float)


def _is_text(value: object) -> bool:
    return isinstance(value, str)


def _is_yes_no(value: object) -> bool:
    return isinstance(value, bool)


def _is_list(value: object) -> bool:
    return isinstance(value, list)


def _is_side(value: object) -> bool:
    return value is None or isinstance(value, str)


# type -> each field with its check and what it must be. Sizes and values are the pure modules' to judge
# (a fleet's length against the config, a course against the ship's speed).
_SHAPES: dict[str, dict[str, tuple[Callable[[object], bool], str]]] = {
    "set_bot": {"seat": (_is_whole, "a whole number"), "bot": (_is_text, "text"), "faction": (_is_text, "text")},
    "remove_player": {"seat": (_is_whole, "a whole number")},
    "fleet": {"faction": (_is_text, "text"), "cards": (_is_list, "a list"), "names": (_is_list, "a list"),
              "squadrons": (_is_list, "a list")},
    "ready": {"ready": (_is_yes_no, "true or false")},
    "place": {"x": (_is_number, "a number"), "y": (_is_number, "a number"), "heading_deg": (_is_number, "a number"),
              "speed": (_is_whole, "a whole number")},
    "place_squadron": {"card": (_is_text, "text"), "x": (_is_number, "a number"), "y": (_is_number, "a number")},
    "auto_place": {},
    "answer": {"option": (_is_whole, "a whole number"), "answered": (_is_whole, "a whole number")},
    "course": {"clicks": (_is_list, "a list"), "side": (_is_side, "text or nothing"),
               "answered": (_is_whole, "a whole number")},
    "preview": {"clicks": (_is_list, "a list"), "side": (_is_side, "text or nothing")},
    "spot": {"x": (_is_number, "a number"), "y": (_is_number, "a number"), "answered": (_is_whole, "a whole number")},
    "preview_spot": {"x": (_is_number, "a number"), "y": (_is_number, "a number")},
    "rematch": {},
}
# (type, field): what a message may leave out; every other field must be there.
_OPTIONAL = {("fleet", "names"), ("fleet", "squadrons")}
_GAME_ANSWERS = ("answer", "course", "spot")  # they change the game, not the lobby
_READ_ONLY = ("preview", "preview_spot")


class _BadMessage(Exception):
    """A client message of the wrong shape; the text goes back to its sender."""


class _BackToFleets(LobbyError):
    """Setup could not begin or go on, and the lobby has gone back to fleet building; the text says why."""


def _checked(message: object) -> tuple[str, dict[str, Any]]:
    """The message's type and its fields, when it is one of the known shapes; else ``_BadMessage``."""
    if not isinstance(message, dict):
        raise _BadMessage(NOT_A_MESSAGE)
    kind = message.get("type")
    if not isinstance(kind, str) or kind not in _SHAPES:
        raise _BadMessage(NOT_A_MESSAGE)
    fields = {}
    for name, (fits, what) in _SHAPES[kind].items():
        if name not in message:
            if (kind, name) in _OPTIONAL:
                continue
            raise _BadMessage(f"A {kind} message needs {name}.")
        if not fits(message[name]):
            raise _BadMessage(f"In a {kind} message, {name} must be {what}.")
        fields[name] = message[name]
    return kind, fields


def _fleet_names(lobby: Lobby) -> list[tuple[str, ...]]:
    """Each player's ship names in fleet order, as the setup stage takes them."""
    return [seat.names for seat in lobby.seats]


def _replay_texts(record: GameRecord, scenario_text: str, names: Mapping[int, str],
                  timeouts: tuple[int, ...]) -> tuple[bytes, ...]:
    """Every seat's replay as the gzip-compressed JSON text the route answers with, in seat order. Run in the
    executor: a long game's is megabytes before it is compressed."""
    return tuple(gzip.compress(json.dumps(made, separators=(",", ":")).encode(), mtime=GZIP_MTIME)
                 for made in replays(record, scenario_text, names=names, timeouts=timeouts))


async def _ended(tasks: set[asyncio.Task[None]]) -> None:
    """Wait until every task in ``tasks`` has ended, those added meanwhile included. A task leaves the set only in the
    event loop's pass after it has ended, and waiting for one that has ended does not let that pass come: only those
    that have not are waited for."""
    while running := [task for task in tasks if not task.done()]:
        await asyncio.gather(*running, return_exceptions=True)


def _pass_on(target: asyncio.Future[Any], done: asyncio.Future[Any]) -> None:
    """Give ``target`` the outcome of ``done`` (a build in the executor)."""
    if target.done():
        return
    if done.cancelled():
        target.cancel()
    elif done.exception() is not None:
        target.set_exception(done.exception())  # type: ignore[arg-type]
    else:
        target.set_result(done.result())


def _retrieved(future: asyncio.Future[Any]) -> None:
    """Mark a build's failure as seen even when no ask is left waiting for it (no warning at exit)."""
    if not future.cancelled():
        future.exception()


# ---- one lobby in memory ----

@dataclass
class _Connection:
    seat: int
    send: Send
    log_room: GameRoom | None = None  # the game whose log lines this connection has been sent, and how many
    log_sent: int = 0


@dataclass
class _Replay:
    """A finished game's replay, being built or built: each seat's compressed JSON text."""

    room: GameRoom  # the game it is of (a rematch makes another)
    made_at: float  # the hub's clock when it was asked for first
    texts: asyncio.Future[tuple[bytes, ...]]


@dataclass
class _Entry:
    lobby: Lobby
    setup: SetupState | None = None  # while the lobby is in setup
    room: GameRoom | None = None  # while the game is played or finished
    summary: dict[str, Any] | None = None  # of the finished game, worked out once
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    connections: dict[int, _Connection] = field(default_factory=dict)
    bot_task: asyncio.Task[None] | None = None
    clock: MoveClock | None = None  # of the game in ``room``, when it has a move timer
    clock_task: asyncio.Task[None] | None = None  # sleeps until the running clock is due
    removed: list[int] = field(default_factory=list)  # connections of a player the host has just removed
    gone: bool = False  # deleted as old or idle: whoever was waiting for its lock finds no game


class Hub:
    def __init__(self, cfg: WebConfig, store: Store, executor: Executor, *,
                 clock: Callable[[], float] = time.monotonic, rng: random.Random | None = None) -> None:
        """A hub with no lobbies yet; ``start()`` reads the saved ones.

        ``executor`` is where bots think. ``clock`` (seconds) times the move timers, the join and create limits and
        how long a replay is kept; ``rng`` draws passcodes and game seeds (seat tokens are secrets and come from the
        system's own source).
        """
        self._cfg = cfg
        self._store = store
        self._executor = executor
        self._clock = clock
        self._rng = rng or random.Random()
        self._entries: dict[str, _Entry] = {}
        self._connection_ids = itertools.count(1)
        self._join_attempts: dict[str, deque[float]] = {}
        self._create_attempts: dict[str, deque[float]] = {}
        self._replays: OrderedDict[str, _Replay] = OrderedDict()  # by passcode, least recently asked for first
        self._bot_tasks: set[asyncio.Task[None]] = set()
        self._clock_tasks: set[asyncio.Task[None]] = set()  # those asleep, and those making a person's move
        self._started = False
        self._stopping = False  # after ``shutdown()``: no bot turn starts and no clock runs

    # ---- starting ----

    async def start(self) -> None:
        """Read the saved lobbies back and go on where they stopped: a bot whose turn it is to place a ship or
        to answer is asked again, and a game that is over but was not yet saved as finished (or has no saved
        summary) is finished. What could not be read back is logged; old finished games and idle unfinished ones
        are deleted first (see ``_prune``), and if that fails it is logged and the hub starts all the same.

        Once only: a second call raises ``RuntimeError`` and changes nothing (reading the lobbies again would
        drop the connections and the games in memory).
        """
        if self._started:
            raise RuntimeError(ALREADY_STARTED)
        self._started = True
        self._prune()
        loaded, problems = self._store.load_all()
        for problem in problems:
            log.warning("%s", problem)
        for item in loaded:
            if item.problem:
                log.warning("%s", item.problem)
            entry = _Entry(item.lobby, item.setup, item.room, item.summary)
            entry.clock = self._full_clock(entry)
            self._entries[item.lobby.passcode] = entry
            try:
                self._finish_if_over(entry)
            except Exception:  # one lobby's fault must not keep the others from loading
                log.exception("game %s: its end could not be saved", item.lobby.passcode)
            if entry.lobby.stage is Stage.SETUP:
                try:
                    self._advance(entry)
                    self._save_lobby(entry)
                except _BackToFleets as refusal:
                    log.warning("game %s went back to fleet building: %s", item.lobby.passcode, refusal)
                except Exception:  # one lobby's fault must not keep the others from loading
                    log.exception("game %s: its setup could not be resumed", item.lobby.passcode)
            self._wake_bot(entry)

    async def idle(self) -> None:
        """Wait until no bot is thinking or about to (for tests; a server stops with ``shutdown()``)."""
        await _ended(self._bot_tasks)

    async def shutdown(self) -> None:
        """Stop the bots and the clocks: from now on no bot turn starts and nobody's time runs out, and this waits
        until the bot work that is running has ended (the answer being thought out is applied, saved and sent; the
        rest of that bot's turn is taken when the server next starts), and so has a move that is just being made for
        a person out of time. Call it before shutting the executor down. Players' messages are still handled;
        calling it again does no harm."""
        self._stopping = True
        for entry in self._entries.values():
            self._stop_clock(entry)
        await self.idle()
        await _ended(self._clock_tasks)

    def room(self, passcode: str) -> GameRoom | None:
        """The true game of a lobby, hidden information and all, if it has one. NOT for anything that answers a
        browser: for tests and the server's own checks only. What a player may see is ``room.view(player)``,
        which the hub sends itself."""
        entry = self._entries.get(passcode)
        return None if entry is None else entry.room

    # ---- making and joining a lobby ----

    async def create(self, settings: dict[str, Any], name: str, client_addr: str | None = None) -> dict[str, str]:
        """A new lobby with ``name`` as its host: ``{passcode, token}``. ``settings`` is ``{ruleset, points_limit,
        play_area, features, move_seconds}`` (the ruleset may be left out for the default; ``features`` maps some of
        the rules' switches to on or off, the rest keep the rules' defaults; ``move_seconds`` is the move timer, off
        when it is left out, null or 0). ``HubError`` says what is wrong.

        At most ``create_attempts_per_minute`` attempts per ``client_addr``, refused or not: then
        ``RateLimited``. With no address (tests, the server's own use) there is no limit.
        """
        if client_addr is not None:
            self._count_attempt(self._create_attempts, client_addr, self._cfg.create_attempts_per_minute,
                                TOO_MANY_GAMES)
        if not isinstance(settings, dict) or not {"points_limit", "play_area"} <= set(settings):
            raise HubError(BAD_SETTINGS)
        area = settings["play_area"]
        wanted = Settings(settings.get("ruleset", self._cfg.default_ruleset), settings["points_limit"],
                          tuple(area) if isinstance(area, list) else area, settings.get("features"),
                          settings.get("move_seconds"))
        while True:  # a passcode names one lobby: draw again when it is taken
            try:
                lobby, token = lobbies.new_lobby(wanted, name, self._cfg, self._rng)
            except LobbyError as refusal:
                raise HubError(str(refusal)) from None
            if lobby.passcode not in self._entries:
                break
        entry = _Entry(lobby)
        self._store.save_lobby(lobby, None)
        self._entries[lobby.passcode] = entry
        self._prune()  # the data dir grows here: old games make room
        return {"passcode": lobby.passcode, "token": token}

    async def join(self, passcode: str, name: str, client_addr: str) -> dict[str, str]:
        """Seat ``name`` in the lobby of ``passcode`` (as typed): ``{passcode, token}``.

        At most ``join_attempts_per_minute`` attempts per ``client_addr``, failed or not: then ``RateLimited``.
        """
        self._count_attempt(self._join_attempts, client_addr, self._cfg.join_attempts_per_minute, TOO_MANY_ATTEMPTS)
        entry = self._entry(passcode)
        async with entry.lock:
            if entry.gone:
                raise NotFound(NO_SUCH_GAME)
            try:
                token = lobbies.join(entry.lobby, name, self._cfg, self._rng)
            except LobbyError as refusal:
                raise HubError(str(refusal)) from None
            self._save_lobby(entry)
            await self._publish(entry, stage_changed=False)
        return {"passcode": entry.lobby.passcode, "token": token}

    # ---- the replay of a finished game ----

    async def replay(self, passcode: str, token: str, client_addr: str | None = None) -> bytes:
        """The finished game of ``passcode``, step by step, for the seated player holding ``token``: the JSON
        text (UTF-8) of ``armada.web.replay.replay_steps``, gzip-compressed: the player's own view of each step
        and the true one.

        ``RateLimited`` when ``client_addr`` has reached its limit of passcode attempts (no limit without an
        address). ``NotFound`` with the one sentence ``REPLAY_NOT_FOUND`` for an unknown passcode or token, before
        anything else is said; that counts as one attempt.
        ``HubError`` while the game is not finished (so never for a game being played: nothing of it is read) and
        for a finished game that can no longer be replayed. The replay is built in the executor from the record as
        it stood under the lock, once for all seats, and kept (see the module docstring); a rematch started
        meanwhile does not disturb a build. A build that fails (or whose record cannot be taken) is not kept: every
        ask waiting for it is told, and the next ask builds again.
        """
        limit = self._cfg.join_attempts_per_minute
        if client_addr is not None:
            self._count_attempt(self._join_attempts, client_addr, limit, TOO_MANY_ATTEMPTS, check_only=True)

        def not_found() -> NotFound:
            if client_addr is not None:  # only a failed lookup is an attempt at guessing
                with contextlib.suppress(RateLimited):  # refused as not found all the same
                    self._count_attempt(self._join_attempts, client_addr, limit, TOO_MANY_ATTEMPTS)
            return NotFound(REPLAY_NOT_FOUND)

        try:
            entry = self._entry(passcode)
            self._seat(entry, token)
        except NotFound:
            raise not_found() from None
        async with entry.lock:
            try:
                seat = self._seat(entry, token)
            except NotFound:
                raise not_found() from None
            room = entry.room
            if entry.lobby.stage is not Stage.FINISHED or (room is not None and not room.over):
                raise HubError(REPLAY_NOT_OVER)
            if room is None:
                raise HubError(REPLAY_GONE)
            built, start = self._replay_of(entry.lobby.passcode, room)
            record, scenario_text, names, timeouts = None, "", room.names, room.timeouts
            if start:
                try:
                    record, scenario_text = room.record(), room.scenario_text
                except Exception as failed:  # whoever waits for this build is told, below
                    built.texts.set_exception(failed)
                    start = False
        if start:  # outside the lock: the build reads only what was taken from the room above
            try:
                building = asyncio.get_running_loop().run_in_executor(
                    self._executor, _replay_texts, record, scenario_text, names, timeouts)
            except Exception as refused:  # the executor is shut down: whoever waits is told
                built.texts.set_exception(refused)
            else:
                building.add_done_callback(functools.partial(_pass_on, built.texts))
        try:
            return (await asyncio.shield(built.texts))[seat]
        except ValueError:  # the record no longer fits the rules as they are now
            self._forget_replay(entry.lobby.passcode, built)
            log.exception("game %s: its replay could not be built", entry.lobby.passcode)
            raise HubError(REPLAY_GONE) from None
        except Exception:
            self._forget_replay(entry.lobby.passcode, built)
            raise

    def _replay_of(self, passcode: str, room: GameRoom) -> tuple[_Replay, bool]:
        """The kept replay of ``room``, and whether its build is still to be started (by the caller, once the lock
        is released): a new one is kept at once, so that asks meanwhile wait for the same build. Drops replays
        kept too long, and the least recently asked for beyond the number kept."""
        now = self._clock()
        for code, kept in list(self._replays.items()):
            if now - kept.made_at >= self._cfg.replay_cache_seconds:
                del self._replays[code]
        kept = self._replays.get(passcode)
        start = kept is None or kept.room is not room
        if start:
            texts: asyncio.Future[tuple[bytes, ...]] = asyncio.get_running_loop().create_future()
            texts.add_done_callback(_retrieved)
            kept = self._replays[passcode] = _Replay(room, now, texts)
            # a failure is never kept, also when no ask is left waiting for it (their browsers went away)
            texts.add_done_callback(functools.partial(self._forget_failed_replay, passcode, kept))
        assert kept is not None
        self._replays.move_to_end(passcode)
        while len(self._replays) > self._cfg.replay_cache_games:
            self._replays.popitem(last=False)
        return kept, start

    def _forget_replay(self, passcode: str, built: _Replay) -> None:
        """Drop a replay whose build failed, so that the next ask tries again."""
        if self._replays.get(passcode) is built:
            del self._replays[passcode]

    def _forget_failed_replay(self, passcode: str, built: _Replay, texts: asyncio.Future[Any]) -> None:
        """``_forget_replay`` once ``built``'s build has failed or was cancelled."""
        if texts.cancelled() or texts.exception() is not None:
            self._forget_replay(passcode, built)

    def _count_attempt(self, counted: dict[str, deque[float]], client_addr: str, limit: int, refusal: str,
                       *, check_only: bool = False) -> None:
        """Count one attempt from ``client_addr`` among those ``counted`` (of one kind: trying a passcode, or
        making a game); ``RateLimited`` with ``refusal`` when it has made ``limit`` in the last minute. With
        ``check_only`` the limit is checked and nothing is counted."""
        now = self._clock()
        for addr, times in list(counted.items()):  # forget attempts older than a minute
            while times and now - times[0] >= SECONDS_PER_MINUTE:
                times.popleft()
            if not times:
                del counted[addr]
        attempts = counted.get(client_addr, deque())
        if len(attempts) >= limit:
            raise RateLimited(refusal)
        if not check_only:
            attempts.append(now)
            counted[client_addr] = attempts

    # ---- connections ----

    async def connect(self, passcode: str, token: str, send: Send, client_addr: str | None = None) -> int:
        """Register a connection of the player holding ``token`` and send it the player's current state (the
        pending decision included). Returns the connection's id, for ``disconnect`` and ``handle``.
        ``NotFound`` for an unknown passcode or token, which counts as an attempt against ``client_addr``'s limit
        of passcode attempts; ``RateLimited`` when that limit is reached, before anything is looked up (no limit
        without an address). If the state cannot be built or the bot cannot be started, that fault is raised and
        the connection is not registered: nothing is sent to it, then or later. A move timer that stood still
        because nobody was connected goes on, also in the state that is sent.

        A game found over here is finished (see ``_finish_if_over``): the players already connected are then
        sent the new state, or, when only the summary of a finished game was missing, that summary."""
        limit = self._cfg.join_attempts_per_minute
        if client_addr is not None:
            self._count_attempt(self._join_attempts, client_addr, limit, TOO_MANY_ATTEMPTS, check_only=True)
        try:
            entry = self._entry(passcode)
            self._seat(entry, token)
        except NotFound:
            if client_addr is not None:
                with contextlib.suppress(RateLimited):  # the socket is refused as not found all the same
                    self._count_attempt(self._join_attempts, client_addr, limit, TOO_MANY_ATTEMPTS)
            raise
        async with entry.lock:
            seat = self._seat(entry, token)
            held = _Connection(seat, send)
            stage, had_summary = entry.lobby.stage, entry.summary is not None
            try:
                try:  # left over by a failed save: tried again for whoever comes back
                    if stage is Stage.PLAYING and entry.room is not None and entry.room.over:
                        self._game_changed(entry)  # the game too: its own save may be the one that failed
                    else:
                        self._finish_if_over(entry)
                except Exception:
                    log.exception("game %s: its end could not be saved", entry.lobby.passcode)
                self._update_clock(entry, arriving=True)
                try:
                    messages = self._state(entry, seat, with_lobby=True, held=held)  # before registering: it may raise
                finally:  # before registering as well: when this fails, nothing is sent to the connection later
                    self._wake_bot(entry)
            except Exception:
                self._update_clock(entry)  # nobody has come after all
                raise
            room = entry.room
            if entry.lobby.stage is Stage.PLAYING and room is not None and room.bot_to_move:
                messages.append({"type": "thinking", "player": room.waiting_on})
            if entry.lobby.stage is not stage:  # the game has just been finished: the others learn it too
                await self._publish(entry, stage_changed=True)
            elif entry.summary is not None and not had_summary:  # a finished game's summary, missing until now
                await self._send_all(entry, {"type": "summary", "summary": entry.summary})
            connection = next(self._connection_ids)
            entry.connections[connection] = held
            await self._send(entry, connection, messages)
        return connection

    def disconnect(self, passcode: str, connection: int) -> None:
        """Forget a connection; nothing happens when it is already gone. The move timer stops with the last one."""
        try:
            entry = self._entry(passcode)
        except NotFound:
            return
        self._forget(entry, connection)

    def _forget(self, entry: _Entry, connection: int) -> None:
        """Drop a connection, and stop the clock when nobody is left. A bot may be thinking on another thread, so
        this must not read the room."""
        entry.connections.pop(connection, None)
        if not entry.connections:
            self._stop_clock(entry)

    # ---- client messages ----

    async def handle(self, passcode: str, token: str, message: dict[str, Any], *,
                     connection: int | None = None) -> None:
        """Apply one message from the player holding ``token``; see the module docstring for the messages.

        ``connection`` is the connection it came on: a refusal or a preview goes back to it alone. Without it,
        or when it is not a connection of this player's (unknown, closed, or another seat's: an answer must
        never reach the opponent), they go to all of this player's connections. ``NotFound`` for an unknown
        passcode or token; nothing else raises.
        """
        entry = self._entry(passcode)
        self._seat(entry, token)
        async with entry.lock:
            seat = self._seat(entry, token)  # again: the host may have removed them while this waited
            try:
                await self._handle(entry, seat, token, message, connection)
            finally:  # also when this is cancelled while sending: a bot whose turn it now is must be started
                self._wake_bot(entry)

    async def _handle(self, entry: _Entry, seat: int, token: str, message: object, connection: int | None) -> None:
        """``handle`` with the lobby locked and the sender's seat known."""
        stage = entry.lobby.stage
        kind, reply, refusal, resend, back = None, None, None, False, False
        try:
            kind, fields = _checked(message)
            reply = getattr(self, f"_on_{kind}")(entry, seat, token, **fields)
            self._advance(entry)
            if kind in _GAME_ANSWERS:
                self._game_changed(entry)
            elif kind not in _READ_ONLY:
                self._save_lobby(entry)
        except (_BadMessage, LobbyError, RoomError) as refused:
            refusal, back = str(refused), isinstance(refused, _BackToFleets)
            resend = back
        except Exception:  # a fault of the server's, not the player's: they are told, and it is logged
            log.exception("game %s: a %s message failed", entry.lobby.passcode, kind)
            refusal, resend = SERVER_FAULT, True  # it may have failed half way: everyone gets the state again
        self._update_clock(entry)
        try:
            for removed in entry.removed:
                await self._send(entry, removed, [{"type": "ended", "message": REMOVED}])
                self._forget(entry, removed)
            entry.removed = []
            if refusal is not None:
                told = {"type": "error", "message": refusal}
                if back:  # it has happened to both players
                    await self._send_all(entry, told)
                else:
                    await self._send_to(entry, seat, connection, [told])
                if resend:  # back at fleet building, or a fault that may have changed something
                    await self._publish(entry, stage_changed=True)
            elif reply is not None:
                await self._send_to(entry, seat, connection, [reply])
            else:
                await self._publish(entry, stage_changed=entry.lobby.stage is not stage)
        except Exception:
            log.exception("game %s: sending the state failed", entry.lobby.passcode)

    def _on_set_bot(self, entry: _Entry, player: int, token: str, *, seat: Any, bot: Any, faction: Any) -> None:
        lobbies.set_bot(entry.lobby, token, seat, bot, faction)

    def _on_remove_player(self, entry: _Entry, player: int, token: str, *, seat: Any) -> None:
        lobbies.remove_player(entry.lobby, token, seat)
        entry.removed = [c for c, held in entry.connections.items() if held.seat == seat]

    def _on_fleet(self, entry: _Entry, player: int, token: str, *, faction: str, cards: list[Any],
                  names: list[Any] | None = None, squadrons: Sequence[Any] = ()) -> None:
        lobbies.set_fleet(entry.lobby, token, faction, cards, self._cfg, names=names, squadrons=squadrons)

    def _on_ready(self, entry: _Entry, player: int, token: str, *, ready: bool) -> None:
        lobbies.set_ready(entry.lobby, token, ready)

    def _on_place(self, entry: _Entry, player: int, token: str, *, x: Any, y: Any, heading_deg: Any,
                  speed: Any) -> None:
        entry.setup = setup_stage.place(self._table(entry), player, x, y, heading_deg, speed,
                                        names=_fleet_names(entry.lobby))

    def _on_place_squadron(self, entry: _Entry, player: int, token: str, *, card: Any, x: Any, y: Any) -> None:
        entry.setup = setup_stage.place_squadron(self._table(entry), player, card, x, y,
                                                 names=_fleet_names(entry.lobby))

    def _on_auto_place(self, entry: _Entry, player: int, token: str) -> None:
        try:
            entry.setup = setup_stage.auto_place(self._table(entry), player, entry.lobby.seed,
                                                 names=_fleet_names(entry.lobby))
        except setup_stage.NoRoomForShip as error:
            raise self._back_to_fleets(entry, error) from None

    def _on_answer(self, entry: _Entry, player: int, token: str, *, option: Any, answered: Any) -> None:
        self._game(entry).answer(player, option, answered)

    def _on_course(self, entry: _Entry, player: int, token: str, *, clicks: Any, side: Any, answered: Any) -> None:
        self._game(entry).answer_course(player, clicks, side, answered)

    def _on_preview(self, entry: _Entry, player: int, token: str, *, clicks: Any, side: Any) -> dict[str, Any]:
        """The answer names the setting it is about (as asked), so a browser that has asked again since knows."""
        result = self._game(entry).preview(player, clicks, side)
        return {"type": "preview", "clicks": clicks, "side": side, "result": result}

    def _on_spot(self, entry: _Entry, player: int, token: str, *, x: Any, y: Any, answered: Any) -> None:
        self._game(entry).answer_spot(player, x, y, answered)

    def _on_preview_spot(self, entry: _Entry, player: int, token: str, *, x: Any, y: Any) -> dict[str, Any]:
        """The answer names the point it is about, as asked: a browser may have asked about another one since."""
        result = self._game(entry).preview_spot(player, x, y)
        return {"type": "preview_spot", "x": x, "y": y, "result": result}

    def _on_rematch(self, entry: _Entry, player: int, token: str) -> None:
        """Back to fleet building with the same settings, seats, fleets (squadrons too) and ship names, and a new seed
        for the next game."""
        lobby = entry.lobby
        if lobby.stage not in _OVER:
            raise LobbyError(NO_REMATCH_YET)
        lobbies.clear_ready(lobby)  # people say when they are ready; a bot always is
        lobby.seed = self._rng.getrandbits(SEED_BITS)
        lobby.stage = Stage.FLEETS
        entry.setup = entry.room = entry.summary = entry.clock = None
        self._replays.pop(lobby.passcode, None)

    # ---- parts ----

    def _entry(self, passcode: object) -> _Entry:
        try:
            return self._entries[lobbies.normalise_passcode(passcode, self._cfg)]  # type: ignore[arg-type]
        except (LobbyError, KeyError):
            raise NotFound(NO_SUCH_GAME) from None

    def _seat(self, entry: _Entry, token: object) -> int:
        if entry.gone:
            raise NotFound(NO_SUCH_GAME)
        try:
            return lobbies.rejoin(entry.lobby, token)  # type: ignore[arg-type]
        except LobbyError:
            raise NotFound(NO_SEAT) from None

    def _table(self, entry: _Entry) -> SetupState:
        if entry.lobby.stage is not Stage.SETUP or entry.setup is None:
            raise LobbyError(NOT_IN_SETUP)
        return entry.setup

    def _game(self, entry: _Entry) -> GameRoom:
        if entry.lobby.stage not in _WITH_GAME or entry.room is None:
            raise RoomError(NOT_PLAYING)
        return entry.room

    def _advance(self, entry: _Entry) -> None:
        """Do what follows from the lobby's stage without anyone asking: lay the table when setup begins (a bot
        added to a ready host begins it as well as a ``ready``), place a bot's fleet when it is its turn, and
        start the game when everything is placed.

        If the table cannot be laid or a bot's ship has no place, the lobby goes back to fleet building
        (``_back_to_fleets``: people are no longer ready, and the seed is drawn again), and ``_BackToFleets``
        says why; a fault of the server's is logged.
        """
        lobby = entry.lobby
        if lobby.stage is not Stage.SETUP:
            return
        try:
            if entry.setup is None:
                area = lobbies.play_area(lobby.settings, load_measurements())
                entry.setup = setup_stage.start_setup(lobby.settings.ruleset, area,
                                                      [seat.fleet for seat in lobby.seats], lobby.seed, self._cfg,
                                                      [seat.squadrons for seat in lobby.seats])
            while (player := entry.setup.to_place) is not None and lobby.seats[player].bot is not None:
                entry.setup = setup_stage.auto_place(entry.setup, player, lobby.seed)
        except Exception as error:
            if not isinstance(error, LobbyError):
                log.exception("game %s: setup failed", lobby.passcode)
            raise self._back_to_fleets(entry, error) from None
        if entry.setup.to_place is None:
            self._start_game(entry)

    def _back_to_fleets(self, entry: _Entry, error: Exception) -> _BackToFleets:
        """End a setup that ``error`` keeps from going on: the lobby is back at fleet building, with its fleets, and
        saved. What is returned is for the caller to raise: it tells the players why."""
        lobby = entry.lobby
        lobby.stage = Stage.FLEETS
        entry.setup = None
        lobbies.clear_ready(lobby)
        lobby.seed = self._rng.getrandbits(SEED_BITS)  # another try lays the table differently
        self._save_lobby(entry)
        if isinstance(error, setup_stage.NoRoomForShip):
            return _BackToFleets(NO_ROOM_FOR_SHIP.format(player=lobby.seats[error.player].name, ship=error.ship))
        return _BackToFleets(str(error) if isinstance(error, LobbyError) else SERVER_FAULT)

    def _start_game(self, entry: _Entry) -> None:
        """The game on the finished table, saved before the lobby is (by the caller) as being played."""
        lobby, table = entry.lobby, entry.setup
        assert table is not None
        scenario = setup_stage.to_scenario(table)
        text = scenario_to_toml(scenario)
        compiled = load_ruleset(lobby.settings.ruleset, features=lobby.settings.switches)
        room = GameRoom(compiled, scenario, text, lobby.seed, [seat.bot or HUMAN for seat in lobby.seats],
                        names=lobbies.ship_names(lobby))
        self._store.save_game(lobby.passcode, room.record(), text, room.timeouts)
        entry.room, entry.setup, entry.summary = room, None, None
        entry.clock = self._full_clock(entry)
        lobby.stage = Stage.PLAYING

    def _game_changed(self, entry: _Entry) -> None:
        """Save the game after an answer; a game that is over finishes its lobby."""
        room = entry.room
        assert room is not None
        self._store.save_game(entry.lobby.passcode, room.record(), room.scenario_text, room.timeouts)
        self._finish_if_over(entry)

    def _finish_if_over(self, entry: _Entry) -> None:
        """Finish the lobby of a game that is over: work its summary out, save that, and only then save the
        lobby as finished, so a stop in between leaves a lobby still marked as playing, which is finished here
        the next time round. The lobby is finished in memory only once that save has succeeded: when it fails,
        the stage is as it was and the next call tries again. A finished lobby whose summary was never saved
        has it saved too. Does nothing otherwise, so it is safe to call again after a save that failed."""
        room, lobby = entry.room, entry.lobby
        if room is None or lobby.stage not in _WITH_GAME or not room.over:
            return
        if lobby.stage is Stage.FINISHED and entry.summary is not None:
            return
        if entry.summary is None:
            made = summary(room.record(), scenario_from_text(room.scenario_text, SCENARIO_NAME), names=room.names)
            self._store.save_summary(lobby.passcode, made)
            entry.summary = made  # kept only once saved: a failed save is tried again
        if lobby.stage is Stage.PLAYING:
            lobby.stage = Stage.FINISHED
            try:
                self._save_lobby(entry)
            except BaseException:
                lobby.stage = Stage.PLAYING  # finished only once that is saved: the next call tries again
                raise
            self._prune()

    def _prune(self) -> None:
        """Delete old finished games (beyond ``finished_games_kept``) and unfinished games in which nothing has
        happened for ``unfinished_games_idle_days``, from the disk and from the hub. A game someone is connected
        to, or that a bot or a message is being worked on in, is never deleted. Tidying that fails is logged and
        nothing more."""
        spare = {passcode for passcode, entry in self._entries.items()
                 if entry.connections or entry.bot_task is not None or entry.lock.locked()}
        idle = self._cfg.unfinished_games_idle_days * SECONDS_PER_DAY
        tidying: list[tuple[str, Callable[[], list[str]]]] = [
            ("old finished games", lambda: self._store.prune_finished(self._cfg.finished_games_kept, spare)),
            ("idle unfinished games", lambda: self._store.prune_idle(idle, time.time(), spare)),
        ]
        for what, prune in tidying:
            try:
                gone = prune()
            except Exception:
                log.exception("%s could not be deleted", what)
                continue
            for passcode in gone:
                self._replays.pop(passcode, None)
                entry = self._entries.pop(passcode, None)
                if entry is not None:
                    entry.gone = True

    def _save_lobby(self, entry: _Entry) -> None:
        self._store.save_lobby(entry.lobby, entry.setup if entry.lobby.stage is Stage.SETUP else None)

    # ---- sending ----

    def _state(self, entry: _Entry, seat: int, with_lobby: bool,
               held: _Connection | None = None) -> list[dict[str, Any]]:
        """The messages that show ``seat`` where the lobby stands (see the module docstring). Sent to ``held``, a
        ``game`` message holds only the log lines that connection has not been sent yet (``log_from`` says where
        they start), and the connection is marked as having been sent them; without it, the whole log."""
        lobby = entry.lobby
        stage = lobby.stage
        out: list[dict[str, Any]] = []
        if with_lobby or stage in _OPEN:
            out.append({"type": "lobby", "lobby": lobby.to_json(lobby.seats[seat].token)})
        if stage is Stage.SETUP and entry.setup is not None:
            out.append({"type": "setup", "setup": entry.setup.to_json(names=_fleet_names(lobby))})
        elif stage in _WITH_GAME:
            room = entry.room
            if room is not None:  # a finished game that can no longer be replayed has only its summary
                start = held.log_sent if held is not None and held.log_room is room else 0
                view = room.view(seat, log_from=start)
                if held is not None:
                    held.log_room, held.log_sent = room, view["log_from"] + len(view["log"])
                clock = None if entry.clock is None or room.over else entry.clock.to_json(self._clock())
                out.append({"type": "game", "view": view, "clock": clock})
            if stage is Stage.FINISHED and entry.summary is not None:
                out.append({"type": "summary", "summary": entry.summary})
        elif stage is Stage.ENDED_BY_UPDATE:
            out.append({"type": "ended", "message": ENDED_BY_UPDATE})
        return out

    async def _publish(self, entry: _Entry, stage_changed: bool) -> None:
        """Send every connection its seat's state. A seat whose state cannot be built is sent an ``error`` in
        its place (and the fault is logged); the other connections still get theirs."""
        for connection, held in list(entry.connections.items()):
            try:
                messages = self._state(entry, held.seat, with_lobby=stage_changed, held=held)
            except Exception:
                log.exception("game %s: the state of seat %s could not be built", entry.lobby.passcode, held.seat)
                messages = [{"type": "error", "message": SERVER_FAULT}]
            await self._send(entry, connection, messages)

    async def _send_all(self, entry: _Entry, message: dict[str, Any]) -> None:
        for connection in list(entry.connections):
            await self._send(entry, connection, [message])

    async def _send_to(self, entry: _Entry, seat: int, connection: int | None,
                       messages: list[dict[str, Any]]) -> None:
        """To the connection a message came on, when it is one of the seat's own. With none named, or one that
        is unknown or belongs to the other seat (never trusted: what is sent is for ``seat`` alone), to all of
        the seat's connections."""
        named = None if connection is None else entry.connections.get(connection)
        if named is not None and named.seat == seat:
            assert connection is not None
            targets = [connection]
        else:
            targets = [c for c, held in entry.connections.items() if held.seat == seat]
        for target in targets:
            await self._send(entry, target, messages)

    async def _send(self, entry: _Entry, connection: int, messages: list[dict[str, Any]]) -> None:
        """A connection that cannot be sent to is forgotten: its player gets the state when they connect again."""
        held = entry.connections.get(connection)
        if held is None:
            return
        try:
            for message in messages:
                await held.send(message)
        except Exception:
            log.info("game %s: a connection was lost while sending", entry.lobby.passcode)
            self._forget(entry, connection)

    # ---- the move timer ----

    def _full_clock(self, entry: _Entry) -> MoveClock | None:
        """A clock for the entry's game with everybody's full time; None without a game or a timer."""
        seconds = entry.lobby.settings.move_seconds
        if entry.room is None or seconds is None:
            return None
        return MoveClock(seconds, [seat == HUMAN for seat in entry.room.seats])

    def _update_clock(self, entry: _Entry, *, arriving: bool = False) -> None:
        """Bring the clock in line with the game as it stands, and make the task that waits for it anew. Called with
        the lobby locked, since it reads the room. ``arriving``: somebody is being connected who is not registered
        yet."""
        clock, room = entry.clock, entry.room
        self._cancel_check(entry)
        if clock is None or room is None:
            return
        now = self._clock()
        runs = entry.lobby.stage is Stage.PLAYING and not self._stopping and (arriving or bool(entry.connections))
        clock.update(room.turn, room.waiting_on, runs, now)
        if clock.running is not None:
            task = asyncio.get_running_loop().create_task(
                self._check_later(entry, max(0.0, self._until_due(clock, clock.running, now))))
            entry.clock_task = task
            self._clock_tasks.add(task)
            task.add_done_callback(self._clock_tasks.discard)

    def _stop_clock(self, entry: _Entry) -> None:
        """Let the clock stand still. It reads nothing of the room, so it may be called while a bot thinks."""
        self._cancel_check(entry)
        if entry.clock is not None:
            entry.clock.stop(self._clock())

    def _cancel_check(self, entry: _Entry) -> None:
        if entry.clock_task is not None:
            entry.clock_task.cancel()
            entry.clock_task = None

    def _until_due(self, clock: MoveClock, player: int, now: float) -> float:
        """The seconds until ``player``'s move is made for them; zero or less when it is time."""
        left = clock.left(player, now)
        assert left is not None  # only a person's clock runs
        return left + self._cfg.move_timer_grace_seconds

    async def _check_later(self, entry: _Entry, seconds: float) -> None:
        await asyncio.sleep(seconds)
        entry.clock_task = None  # it no longer sleeps: what follows must not be cancelled half way
        await self.check_clock(entry.lobby.passcode)

    async def check_clock(self, passcode: str) -> None:
        """Make the move of the person the game waits for if their time, and the grace after it, is over by the hub's
        clock; if not, set the task anew that calls this in time. The game is then saved and sent and the bot woken,
        as after an answer. Nothing happens for a game that is not there, has no timer or is not being played, nor
        while nobody is connected; nothing raises (see the module docstring for a fault)."""
        try:
            entry = self._entry(passcode)
        except NotFound:
            return
        async with entry.lock:
            self._update_clock(entry)  # the game may have moved on while this waited
            clock, room = entry.clock, entry.room
            player = None if clock is None else clock.running
            if clock is None or room is None or player is None or self._until_due(clock, player, self._clock()) > 0:
                return
            fault, before = False, room.answered
            try:
                room.time_out(player, self._cfg.timeout_dial)
            except Exception:
                log.exception("game %s: the move of a player out of time failed", entry.lobby.passcode)
                fault = True
            if room.answered > before:  # after a fault too: what was answered before it is shown, so it is saved
                try:
                    self._game_changed(entry)
                except Exception:
                    log.exception("game %s: the move of a player out of time could not be saved", entry.lobby.passcode)
                    fault = True
            if fault:
                entry.clock = self._full_clock(entry)  # so that it is not tried again at once, for ever
            try:
                self._update_clock(entry)
                if fault:
                    await self._send_all(entry, {"type": "error",
                                                 "message": TIMEOUT_END_FAULT if room.over else TIMEOUT_FAULT})
                await self._publish(entry, stage_changed=fault or entry.lobby.stage is not Stage.PLAYING)
            except Exception:
                log.exception("game %s: sending the state failed", entry.lobby.passcode)
            finally:
                self._wake_bot(entry)

    # ---- bots ----

    def _wake_bot(self, entry: _Entry) -> None:
        """Start the bot's turn as a task when a bot must answer and none is already at it."""
        room = entry.room
        if (not self._stopping and entry.bot_task is None and entry.lobby.stage is Stage.PLAYING
                and room is not None and room.bot_to_move):
            task = asyncio.get_running_loop().create_task(self._bot_turn(entry))
            entry.bot_task = task
            self._bot_tasks.add(task)
            task.add_done_callback(self._bot_tasks.discard)

    async def _bot_turn(self, entry: _Entry) -> None:
        """Answer for the bot until it is a person's decision, the game is over or the hub is stopping. Each
        answer: tell the players the bot is thinking, let it think in the executor with the lobby locked, save,
        send the new views.

        Two kinds of fault, both logged. The bot's move failed: the game is as it was, the players are told the
        bot has not moved, and the turn ends (it is taken again when a player does something). The move applied
        but saving or sending it failed: the players are told that and sent the state again, so nobody is left
        on the view from before the move, and the turn goes on.
        """
        loop = asyncio.get_running_loop()
        try:
            while not self._stopping:
                async with entry.lock:
                    room = entry.room
                    if entry.lobby.stage is not Stage.PLAYING or room is None or not room.bot_to_move:
                        return
                    try:
                        await self._send_all(entry, {"type": "thinking", "player": room.waiting_on})
                        await loop.run_in_executor(self._executor, room.bot_move)
                    except Exception:
                        log.exception("game %s: the bot's turn failed", entry.lobby.passcode)
                        await self._send_all(entry, {"type": "error", "message": BOT_FAULT})
                        return
                    self._update_clock(entry)
                    try:
                        self._game_changed(entry)
                        await self._publish(entry, stage_changed=entry.lobby.stage is not Stage.PLAYING)
                    except Exception:
                        log.exception("game %s: the bot moved, but saving or sending that failed",
                                      entry.lobby.passcode)
                        try:
                            await self._send_all(entry, {"type": "error", "message": AFTER_BOT_FAULT})
                            await self._publish(entry, stage_changed=True)
                        except Exception:
                            log.exception("game %s: sending the state failed", entry.lobby.passcode)
                            return
        finally:
            entry.bot_task = None
