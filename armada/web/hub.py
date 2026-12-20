"""The hub: every lobby and game on the server, the messages players send, and what each of them is sent back.

One ``Hub`` owns all lobbies. ``create`` and ``join`` (the HTTP side) hand out a passcode and a seat's secret
token; ``connect`` registers a connection (a ``send`` coroutine) for a seat and sends it the seat's current
state; ``handle`` applies one client message. After every change the hub saves through the store and sends every
connected player of that lobby their own message: nothing is ever built from the true game, every ``game``
message is ``room.view(player)`` and every ``lobby`` message is ``Lobby.to_json(that player's token)``.

Client messages (``type`` and its fields)::

    set_bot {seat, bot, faction}   fleet {faction, cards}   ready {ready}   remove_player {seat}
    place {x, y, heading_deg, speed}   auto_place {}
    answer {option, answered}   course {clicks, side, answered}   preview {clicks, side}
    rematch {}

Server messages::

    lobby {lobby}   setup {setup}   game {view}   summary {summary}   ended {message}   (the state)
    thinking {player}   preview {result}   error {message}

What a connection is sent as state depends on the stage: ``lobby`` while seats and fleets are open; ``setup``
during setup; ``game`` while playing; ``game`` then ``summary`` when finished; ``ended`` when an update ended the
game. A new connection, and every connection when the stage has just changed, gets ``lobby`` first.

Errors. A message that is refused (malformed, not allowed now, not legal) is answered with ``error {message}``
to its sender only, the connection named in ``handle`` or else all of that seat's connections; nothing a browser
sends makes ``handle`` raise. The exceptions are for the caller to turn into an HTTP error or a closed socket:
``NotFound`` (no such game, or the token has no seat in it; from ``join``, ``connect`` and ``handle``),
``RateLimited`` (``join``), and plain ``HubError`` (a refused ``create`` or ``join``). Their text is a sentence
for the player.

Order and threads. One ``asyncio.Lock`` per lobby serialises everything that reads or changes it, ``connect``
included. Bots think in the executor, never on the event loop; the lobby's lock is held across each bot answer,
so nothing reads the room meanwhile (the room has no locks of its own). A bot's turn runs as a task of its own:
``handle`` returns once the person's change is sent, and ``idle()`` waits for the bots. The lock is released
between a bot's answers and is fair, so a player who connects while a bot thinks waits for one answer at most.
A bot that fails is logged and the players are told; it is asked again the next time a player sends a message
or connects.

Saving is synchronous file writing on the event loop: the files are small, and the next message must not be
handled before the last one is saved. A game is saved before its lobby is saved as ``playing``.
"""

from __future__ import annotations

import asyncio
import itertools
import logging
import random
import time
from collections import deque
from collections.abc import Awaitable, Callable
from concurrent.futures import Executor
from dataclasses import dataclass, field
from typing import Any

from armada.data.config import load_measurements
from armada.rules.compiler import load_ruleset
from armada.scenarios.scenario import scenario_from_text, scenario_to_toml
from armada.seats.registry import HUMAN
from armada.web import lobby as lobbies
from armada.web import setup_stage
from armada.web.config import WebConfig
from armada.web.lobby import SEED_BITS, Lobby, LobbyError, Settings, Stage
from armada.web.room import SCENARIO_NAME, GameRoom, RoomError
from armada.web.setup_stage import SetupState
from armada.web.stats import summary
from armada.web.store import Store

log = logging.getLogger(__name__)

SECONDS_PER_MINUTE = 60.0  # unit conversion: join attempts are limited per minute
Send = Callable[[dict[str, Any]], Awaitable[None]]

TOO_MANY_ATTEMPTS = "too many attempts, wait a minute"
NO_SUCH_GAME = "There is no game with that passcode."
NO_SEAT = "You do not have a seat in this game; join it with the passcode."
REMOVED = "The host removed you from this game."
ENDED_BY_UPDATE = "This game was ended by an update to the game. You can start a new one with a rematch."
SERVER_FAULT = "Something went wrong on the server; please try again."
BOT_FAULT = "The bot ran into a problem and has not moved; it will try again when you do something."
NOT_A_MESSAGE = "That is not a message the game understands."
BAD_SETTINGS = "A game's settings are its rules, fleet points and table."
NOT_IN_SETUP = "No ships are being placed right now."
NOT_PLAYING = "No game is being played right now."
NO_REMATCH_YET = "A rematch can start once this game is over."

_OPEN = (Stage.LOBBY, Stage.FLEETS)
_WITH_GAME = (Stage.PLAYING, Stage.FINISHED)
_OVER = (Stage.FINISHED, Stage.ENDED_BY_UPDATE)


class HubError(Exception):
    """A request the hub refuses; the message is a sentence for the player."""


class NotFound(HubError):
    """No game has that passcode, or the token has no seat in it."""


class RateLimited(HubError):
    """Too many join attempts from one address."""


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
    "fleet": {"faction": (_is_text, "text"), "cards": (_is_list, "a list")},
    "ready": {"ready": (_is_yes_no, "true or false")},
    "place": {"x": (_is_number, "a number"), "y": (_is_number, "a number"), "heading_deg": (_is_number, "a number"),
              "speed": (_is_whole, "a whole number")},
    "auto_place": {},
    "answer": {"option": (_is_whole, "a whole number"), "answered": (_is_whole, "a whole number")},
    "course": {"clicks": (_is_list, "a list"), "side": (_is_side, "text or nothing"),
               "answered": (_is_whole, "a whole number")},
    "preview": {"clicks": (_is_list, "a list"), "side": (_is_side, "text or nothing")},
    "rematch": {},
}
_GAME_ANSWERS = ("answer", "course")  # they change the game, not the lobby
_READ_ONLY = ("preview",)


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
            raise _BadMessage(f"A {kind} message needs {name}.")
        if not fits(message[name]):
            raise _BadMessage(f"In a {kind} message, {name} must be {what}.")
        fields[name] = message[name]
    return kind, fields


# ---- one lobby in memory ----

@dataclass
class _Connection:
    seat: int
    send: Send


@dataclass
class _Entry:
    lobby: Lobby
    setup: SetupState | None = None  # while the lobby is in setup
    room: GameRoom | None = None  # while the game is played or finished
    summary: dict[str, Any] | None = None  # of the finished game, worked out once
    lock: asyncio.Lock = field(default_factory=asyncio.Lock)
    connections: dict[int, _Connection] = field(default_factory=dict)
    bot_task: asyncio.Task[None] | None = None
    removed: list[int] = field(default_factory=list)  # connections of a player the host has just removed


class Hub:
    def __init__(self, cfg: WebConfig, store: Store, executor: Executor, *,
                 clock: Callable[[], float] = time.monotonic, rng: random.Random | None = None) -> None:
        """A hub with no lobbies yet; ``start()`` reads the saved ones.

        ``executor`` is where bots think. ``clock`` (seconds) times the join limit; ``rng`` draws passcodes and
        game seeds (seat tokens are secrets and come from the system's own source).
        """
        self._cfg = cfg
        self._store = store
        self._executor = executor
        self._clock = clock
        self._rng = rng or random.Random()
        self._entries: dict[str, _Entry] = {}
        self._connection_ids = itertools.count(1)
        self._join_attempts: dict[str, deque[float]] = {}
        self._bot_tasks: set[asyncio.Task[None]] = set()

    # ---- starting ----

    async def start(self) -> None:
        """Read the saved lobbies back and go on where they stopped: a bot whose turn it is to place a ship or
        to answer is asked again. What could not be read back is logged; old finished games are deleted."""
        self._store.prune_finished(self._cfg.finished_games_kept)
        loaded, problems = self._store.load_all()
        for problem in problems:
            log.warning("%s", problem)
        for item in loaded:
            if item.problem:
                log.warning("%s", item.problem)
            entry = _Entry(item.lobby, item.setup, item.room)
            self._entries[item.lobby.passcode] = entry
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
        """Wait until no bot is thinking or about to (for tests and a clean shutdown)."""
        while self._bot_tasks:
            await asyncio.gather(*self._bot_tasks, return_exceptions=True)

    def room(self, passcode: str) -> GameRoom | None:
        """The game of a lobby, if it has one. For the server's own code and tests: a room is never sent out."""
        entry = self._entries.get(passcode)
        return None if entry is None else entry.room

    # ---- making and joining a lobby ----

    async def create(self, settings: dict[str, Any], name: str) -> dict[str, str]:
        """A new lobby with ``name`` as its host: ``{passcode, token}``. ``settings`` is ``{ruleset, points_limit,
        play_area}`` (the ruleset may be left out for the default). ``HubError`` says what is wrong."""
        if not isinstance(settings, dict) or not {"points_limit", "play_area"} <= set(settings):
            raise HubError(BAD_SETTINGS)
        area = settings["play_area"]
        wanted = Settings(settings.get("ruleset", self._cfg.default_ruleset), settings["points_limit"],
                          tuple(area) if isinstance(area, list) else area)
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
        return {"passcode": lobby.passcode, "token": token}

    async def join(self, passcode: str, name: str, client_addr: str) -> dict[str, str]:
        """Seat ``name`` in the lobby of ``passcode`` (as typed): ``{passcode, token}``.

        At most ``join_attempts_per_minute`` attempts per ``client_addr``, failed or not: then ``RateLimited``.
        """
        self._count_join_attempt(client_addr)
        entry = self._entry(passcode)
        async with entry.lock:
            try:
                token = lobbies.join(entry.lobby, name, self._cfg, self._rng)
            except LobbyError as refusal:
                raise HubError(str(refusal)) from None
            self._save_lobby(entry)
            await self._publish(entry, stage_changed=False)
        return {"passcode": entry.lobby.passcode, "token": token}

    def _count_join_attempt(self, client_addr: str) -> None:
        now = self._clock()
        for addr, times in list(self._join_attempts.items()):  # forget attempts older than a minute
            while times and now - times[0] >= SECONDS_PER_MINUTE:
                times.popleft()
            if not times:
                del self._join_attempts[addr]
        attempts = self._join_attempts.setdefault(client_addr, deque())
        if len(attempts) >= self._cfg.join_attempts_per_minute:
            raise RateLimited(TOO_MANY_ATTEMPTS)
        attempts.append(now)

    # ---- connections ----

    async def connect(self, passcode: str, token: str, send: Send) -> int:
        """Register a connection of the player holding ``token`` and send it the player's current state (the
        pending decision included). Returns the connection's id, for ``disconnect`` and ``handle``.
        ``NotFound`` for an unknown passcode or token."""
        entry = self._entry(passcode)
        self._seat(entry, token)
        async with entry.lock:
            seat = self._seat(entry, token)
            connection = next(self._connection_ids)
            entry.connections[connection] = _Connection(seat, send)
            messages = self._state(entry, seat, with_lobby=True)
            room = entry.room
            if entry.lobby.stage is Stage.PLAYING and room is not None and room.bot_to_move:
                messages.append({"type": "thinking", "player": room.waiting_on})
            await self._send(entry, connection, messages)
            self._wake_bot(entry)
        return connection

    def disconnect(self, passcode: str, connection: int) -> None:
        """Forget a connection; nothing happens when it is already gone."""
        try:
            entry = self._entry(passcode)
        except NotFound:
            return
        entry.connections.pop(connection, None)

    # ---- client messages ----

    async def handle(self, passcode: str, token: str, message: dict[str, Any], *,
                     connection: int | None = None) -> None:
        """Apply one message from the player holding ``token``; see the module docstring for the messages.

        ``connection`` is the connection it came on: a refusal or a preview goes back to it alone (without it,
        to all of that player's connections). ``NotFound`` for an unknown passcode or token; nothing else raises.
        """
        entry = self._entry(passcode)
        self._seat(entry, token)
        async with entry.lock:
            seat = self._seat(entry, token)  # again: the host may have removed them while this waited
            stage = entry.lobby.stage
            kind, reply, refusal, resend = None, None, None, False
            try:
                kind, fields = _checked(message)
                reply = getattr(self, f"_on_{kind}")(entry, seat, token, **fields)
                self._advance(entry)
                if kind in _GAME_ANSWERS:
                    self._game_changed(entry)
                elif kind not in _READ_ONLY:
                    self._save_lobby(entry)
            except (_BadMessage, LobbyError, RoomError) as refused:
                refusal, resend = str(refused), isinstance(refused, _BackToFleets)
            except Exception:  # a fault of the server's, not the player's: they are told, and it is logged
                log.exception("game %s: a %s message failed", entry.lobby.passcode, kind)
                refusal, resend = SERVER_FAULT, True  # it may have failed half way: everyone gets the state again
            try:
                for removed in entry.removed:
                    await self._send(entry, removed, [{"type": "ended", "message": REMOVED}])
                    entry.connections.pop(removed, None)
                entry.removed = []
                if refusal is not None:
                    await self._send_to(entry, seat, connection, [{"type": "error", "message": refusal}])
                    if resend:  # back at fleet building, or a fault that may have changed something
                        await self._publish(entry, stage_changed=True)
                elif reply is not None:
                    await self._send_to(entry, seat, connection, [reply])
                else:
                    await self._publish(entry, stage_changed=entry.lobby.stage is not stage)
                self._wake_bot(entry)
            except Exception:
                log.exception("game %s: sending the state failed", entry.lobby.passcode)

    def _on_set_bot(self, entry: _Entry, player: int, token: str, *, seat: Any, bot: Any, faction: Any) -> None:
        lobbies.set_bot(entry.lobby, token, seat, bot, faction)

    def _on_remove_player(self, entry: _Entry, player: int, token: str, *, seat: Any) -> None:
        lobbies.remove_player(entry.lobby, token, seat)
        entry.removed = [c for c, held in entry.connections.items() if held.seat == seat]

    def _on_fleet(self, entry: _Entry, player: int, token: str, *, faction: str, cards: list[Any]) -> None:
        lobbies.set_fleet(entry.lobby, token, faction, cards, self._cfg)

    def _on_ready(self, entry: _Entry, player: int, token: str, *, ready: bool) -> None:
        lobbies.set_ready(entry.lobby, token, ready)

    def _on_place(self, entry: _Entry, player: int, token: str, *, x: Any, y: Any, heading_deg: Any,
                  speed: Any) -> None:
        entry.setup = setup_stage.place(self._table(entry), player, x, y, heading_deg, speed)

    def _on_auto_place(self, entry: _Entry, player: int, token: str) -> None:
        entry.setup = setup_stage.auto_place(self._table(entry), player, entry.lobby.seed)

    def _on_answer(self, entry: _Entry, player: int, token: str, *, option: Any, answered: Any) -> None:
        self._game(entry).answer(player, option, answered)

    def _on_course(self, entry: _Entry, player: int, token: str, *, clicks: Any, side: Any, answered: Any) -> None:
        self._game(entry).answer_course(player, clicks, side, answered)

    def _on_preview(self, entry: _Entry, player: int, token: str, *, clicks: Any, side: Any) -> dict[str, Any]:
        return {"type": "preview", "result": self._game(entry).preview(player, clicks, side)}

    def _on_rematch(self, entry: _Entry, player: int, token: str) -> None:
        """Back to fleet building with the same settings, seats and fleets, and a new seed for the next game."""
        lobby = entry.lobby
        if lobby.stage not in _OVER:
            raise LobbyError(NO_REMATCH_YET)
        for seat in lobby.seats:
            seat.ready = seat.bot is not None  # people say when they are ready; a bot always is
        lobby.seed = self._rng.getrandbits(SEED_BITS)
        lobby.stage = Stage.FLEETS
        entry.setup = entry.room = entry.summary = None

    # ---- parts ----

    def _entry(self, passcode: object) -> _Entry:
        try:
            return self._entries[lobbies.normalise_passcode(passcode, self._cfg)]  # type: ignore[arg-type]
        except (LobbyError, KeyError):
            raise NotFound(NO_SUCH_GAME) from None

    def _seat(self, entry: _Entry, token: object) -> int:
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
        added to a ready host begins it as well as a ``ready``), place a bot's ship when it is its turn, and
        start the game when every ship is placed.

        If the table cannot be laid or a bot's ship cannot be placed, the lobby goes back to fleet building
        (people are no longer ready, and the seed is drawn again), which is saved, and ``_BackToFleets`` says
        why; a fault of the server's is logged.
        """
        lobby = entry.lobby
        if lobby.stage is not Stage.SETUP:
            return
        try:
            if entry.setup is None:
                area = lobbies.play_area(lobby.settings, load_measurements())
                entry.setup = setup_stage.start_setup(lobby.settings.ruleset, area,
                                                      [seat.fleet for seat in lobby.seats], lobby.seed, self._cfg)
            while (player := entry.setup.to_place) is not None and lobby.seats[player].bot is not None:
                entry.setup = setup_stage.auto_place(entry.setup, player, lobby.seed)
        except Exception as error:
            if not isinstance(error, LobbyError):
                log.exception("game %s: setup failed", lobby.passcode)
            lobby.stage = Stage.FLEETS
            entry.setup = None
            for seat in lobby.seats:
                seat.ready = seat.bot is not None
            lobby.seed = self._rng.getrandbits(SEED_BITS)  # another try lays the table differently
            self._save_lobby(entry)
            raise _BackToFleets(str(error) if isinstance(error, LobbyError) else SERVER_FAULT) from None
        if entry.setup.to_place is None:
            self._start_game(entry)

    def _start_game(self, entry: _Entry) -> None:
        """The game on the finished table, saved before the lobby is (by the caller) as being played."""
        lobby, table = entry.lobby, entry.setup
        assert table is not None
        scenario = setup_stage.to_scenario(table)
        text = scenario_to_toml(scenario)
        room = GameRoom(load_ruleset(lobby.settings.ruleset), scenario, text, lobby.seed,
                        [seat.bot or HUMAN for seat in lobby.seats])
        self._store.save_game(lobby.passcode, room.record(), text)
        entry.room, entry.setup, entry.summary = room, None, None
        lobby.stage = Stage.PLAYING

    def _game_changed(self, entry: _Entry) -> None:
        """Save the game after an answer; a game that is over finishes its lobby."""
        room = entry.room
        assert room is not None
        self._store.save_game(entry.lobby.passcode, room.record(), room.scenario_text)
        if room.over and entry.lobby.stage is Stage.PLAYING:
            entry.lobby.stage = Stage.FINISHED
            self._save_lobby(entry)
            self._store.prune_finished(self._cfg.finished_games_kept)

    def _save_lobby(self, entry: _Entry) -> None:
        self._store.save_lobby(entry.lobby, entry.setup if entry.lobby.stage is Stage.SETUP else None)

    def _summary(self, entry: _Entry) -> dict[str, Any]:
        if entry.summary is None:
            room = entry.room
            assert room is not None
            entry.summary = summary(room.record(), scenario_from_text(room.scenario_text, SCENARIO_NAME))
        return entry.summary

    # ---- sending ----

    def _state(self, entry: _Entry, seat: int, with_lobby: bool) -> list[dict[str, Any]]:
        """The messages that show ``seat`` where the lobby stands (see the module docstring)."""
        lobby = entry.lobby
        stage = lobby.stage
        out: list[dict[str, Any]] = []
        if with_lobby or stage in _OPEN:
            out.append({"type": "lobby", "lobby": lobby.to_json(lobby.seats[seat].token)})
        if stage is Stage.SETUP and entry.setup is not None:
            out.append({"type": "setup", "setup": entry.setup.to_json()})
        elif stage in _WITH_GAME and entry.room is not None:
            out.append({"type": "game", "view": entry.room.view(seat)})
            if stage is Stage.FINISHED:
                out.append({"type": "summary", "summary": self._summary(entry)})
        elif stage is Stage.ENDED_BY_UPDATE:
            out.append({"type": "ended", "message": ENDED_BY_UPDATE})
        return out

    async def _publish(self, entry: _Entry, stage_changed: bool) -> None:
        """Send every connection its seat's state."""
        for connection, held in list(entry.connections.items()):
            await self._send(entry, connection, self._state(entry, held.seat, with_lobby=stage_changed))

    async def _send_all(self, entry: _Entry, message: dict[str, Any]) -> None:
        for connection in list(entry.connections):
            await self._send(entry, connection, [message])

    async def _send_to(self, entry: _Entry, seat: int, connection: int | None,
                       messages: list[dict[str, Any]]) -> None:
        """To the connection a message came on; with none named, to all of the seat's connections."""
        if connection is not None and connection in entry.connections:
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
            entry.connections.pop(connection, None)

    # ---- bots ----

    def _wake_bot(self, entry: _Entry) -> None:
        """Start the bot's turn as a task when a bot must answer and none is already at it."""
        room = entry.room
        if (entry.bot_task is None and entry.lobby.stage is Stage.PLAYING and room is not None
                and room.bot_to_move):
            task = asyncio.get_running_loop().create_task(self._bot_turn(entry))
            entry.bot_task = task
            self._bot_tasks.add(task)
            task.add_done_callback(self._bot_tasks.discard)

    async def _bot_turn(self, entry: _Entry) -> None:
        """Answer for the bot until it is a person's decision or the game is over. Each answer: tell the players
        the bot is thinking, let it think in the executor with the lobby locked, save, send the new views."""
        loop = asyncio.get_running_loop()
        try:
            while True:
                async with entry.lock:
                    room = entry.room
                    if entry.lobby.stage is not Stage.PLAYING or room is None or not room.bot_to_move:
                        return
                    try:
                        await self._send_all(entry, {"type": "thinking", "player": room.waiting_on})
                        await loop.run_in_executor(self._executor, room.bot_move)
                        self._game_changed(entry)
                        await self._publish(entry, stage_changed=entry.lobby.stage is not Stage.PLAYING)
                    except Exception:
                        log.exception("game %s: the bot's turn failed", entry.lobby.passcode)
                        await self._send_all(entry, {"type": "error", "message": BOT_FAULT})
                        return
        finally:
            entry.bot_task = None
