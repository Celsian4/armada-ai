"""The website's app: the hub behind HTTP routes, one WebSocket per player, and the built front end's files.

Routes::

    GET  /api/options    what a new game can be: rules, their feature switches, sides, fleet points, tables, bots,
                         move timers, what each is called and what the screens start from (from config and the
                         game's data)
    GET  /api/catalog    the ships and squadrons a fleet can hold (a game may be without squadrons: see its settings),
                         and each ruleset's fleet rules and damage cards
    POST /api/lobbies    {name, settings: {ruleset?, points_limit, play_area, features?, move_seconds?}}
                         -> 201 {passcode, token}
    POST /api/join       {passcode, name} -> {passcode, token}
    POST /api/replay     {passcode, token} -> {you, seats, steps}: a finished game, step by step, for one of its
                         players (``armada.web.replay``); gzip when the browser takes it. The seat's token is in
                         the body, never in the address, which proxies log. An unknown passcode or token counts
                         against the address's limit of passcode attempts, like joining
    WS   /ws?passcode=&token=    the hub's messages as JSON text (see ``armada.web.hub``)
    GET  anything else   a file of the built front end, or its ``index.html`` for the page's own addresses

A refused request is answered with ``{"error": sentence}``: 400 for a request the hub refuses or that is not a
JSON object (also a replay asked for before the game is over), 404 for an unknown passcode, a token with no seat
in that game or an unknown ``/api`` address (a replay says the same sentence for an unknown passcode and for a
token with no seat), 405 (with ``Allow``) for an ``/api`` address asked the wrong way, 413 for a body over
``max_message_bytes``, 415 for a POST whose ``Content-Type`` is not ``application/json`` (so a form on another
site cannot post to the API), 429 for too many attempts to join a game, ask for a replay or make one. A fault of
the server's under ``/api`` (a save that fails) is logged and answered 500 with ``SERVER_FAULT``.

The socket. Its ``Origin`` is checked before it is accepted: it must be ``public_origin`` when that is set,
otherwise an address of this machine (or absent: a program, not a browser). A socket for an unknown passcode or
token is accepted and then closed with ``WS_NO_SEAT``, so the page can tell that from a lost connection, and
counts against the address's limit of passcode attempts; from an address over that limit a socket is accepted
and closed with ``WS_TOO_MANY_ATTEMPTS`` before anything is looked up. One whose state the server fails to build
is closed with ``WS_SERVER_FAULT``. The hub
sends while it holds the lobby's lock, so sending never waits for a browser: each connection has a queue of
``ws_send_queue`` messages and a task that writes them out. A browser that falls a whole queue behind is closed
with ``WS_TOO_SLOW``; when it connects again it gets the current state. Text that is not JSON goes to the hub
as no message at all, which the hub answers with an ``error``; a message over ``max_message_bytes`` closes the
socket with ``WS_MESSAGE_TOO_BIG``.

The front end is built into ``static/`` beside this file (``BUILD_COMMAND``); until it is, every page answers
with a line saying so and the API works as usual.
"""

from __future__ import annotations

import asyncio
import contextlib
import gzip
import json
import logging
import tomllib
from collections.abc import AsyncIterator, Awaitable, Callable
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from typing import Any
from urllib.parse import urlsplit

import anyio
from starlette import status
from starlette.applications import Starlette
from starlette.exceptions import HTTPException
from starlette.requests import HTTPConnection, Request
from starlette.responses import FileResponse, JSONResponse, PlainTextResponse, Response
from starlette.routing import Route, WebSocketRoute
from starlette.websockets import WebSocket, WebSocketDisconnect

from armada.data.config import load_measurements
from armada.rulesets.loader import BUILTIN_DIR, MANIFEST_NAME, list_features
from armada.seats.registry import STYLE_SEP, seat_styles
from armada.web.config import WebConfig
from armada.web.damage_text import damage_cards
from armada.web.fleets import catalog, fleet_rules
from armada.web.hub import SERVER_FAULT, Hub, HubError, NotFound, RateLimited
from armada.web.lobby import MM_PER_INCH
from armada.web.store import Store

log = logging.getLogger(__name__)

STATIC_DIR = Path(__file__).with_name("static")  # the built front end (build output, not in the repository)
INDEX_FILE = "index.html"
BUILD_COMMAND = "npm --prefix web run build"
API_PREFIX = "api"
SOCKET_PATH = "/ws"
TOKEN_PARAM = "token"  # the seat's secret in the socket's address; kept out of the log by ``python -m armada.web``
PASSCODE_PARAM = "passcode"
LOCAL_HOSTS = ("localhost", "127.0.0.1", "::1")  # origins let in when no public origin is set
FORWARDED_FOR = "x-forwarded-for"
UNKNOWN_ADDRESS = "unknown"  # a connection whose address the server was not told
BOT_THREAD_PREFIX = "armada-bot"

# WebSocket close codes. 4401 is the website's own (the private range): no such game, or no seat in it.
WS_NO_SEAT = 4401
WS_TOO_MANY_ATTEMPTS = 4429  # the website's own as well: too many passcode attempts from this address
WS_WRONG_ORIGIN = status.WS_1008_POLICY_VIOLATION
WS_MESSAGE_TOO_BIG = status.WS_1009_MESSAGE_TOO_BIG
WS_SERVER_FAULT = status.WS_1011_INTERNAL_ERROR
WS_TOO_SLOW = status.WS_1013_TRY_AGAIN_LATER

NOT_BUILT = ("The website's pages have not been built yet. Build them with:\n\n"
             f"    {BUILD_COMMAND}\n\nThe server itself is running.\n")
NO_SUCH_ADDRESS = "There is nothing at this address."
NO_SUCH_FILE = "There is no such file."
NOT_JSON = "The request must be a JSON object."
NOT_JSON_TYPE = "The request must be sent as JSON (Content-Type: application/json)."
JSON_TYPE = "application/json"  # the one media type a POST is taken in: a cross-site form cannot send it
TOO_LARGE = "The request is too large."
NAME_AND_SETTINGS = "A new game needs your name and its settings."
PASSCODE_AND_NAME = "Joining a game needs its passcode and your name."
PASSCODE_AND_TOKEN = "A replay is asked for with the game's passcode and your seat in it."
GZIP = "gzip"


class _Refused(Exception):
    """A request that is answered with an error: the HTTP status and a sentence for the player."""

    def __init__(self, status_code: int, message: str) -> None:
        super().__init__(message)
        self.status_code = status_code


def _error(status_code: int, message: str) -> JSONResponse:
    return JSONResponse({"error": message}, status_code=status_code)


# ---- what a new game can be ----

def _rulesets() -> list[dict[str, str]]:
    """The built-in rulesets by id, each with the title its manifest gives it."""
    found = []
    for manifest in sorted(BUILTIN_DIR.glob(f"*/{MANIFEST_NAME}")):
        with manifest.open("rb") as f:
            title = tomllib.load(f).get("title")
        ruleset = manifest.parent.name
        found.append({"id": ruleset, "title": title if isinstance(title, str) and title else ruleset})
    return found


def _bots(cfg: WebConfig) -> list[dict[str, Any]]:
    """The bots the lobby offers, in the config's order, with the labels it gives them; a styled bot is asked for
    by a style's ``name``."""
    return [{"name": bot, "label": cfg.bot_labels[bot],
             "styles": [{"name": f"{bot}{STYLE_SEP}{style}", "style": style, "label": label}
                        for style, label in seat_styles(bot)]}
            for bot in cfg.bots_offered]


def _factions(rulesets: list[dict[str, str]]) -> dict[str, list[dict[str, str]]]:
    """The sides a player can choose under each ruleset, from the fleet rules the catalog gives. A side's ``id``
    is what ``set_bot`` and ``fleet`` take; the fleet rules name sides as players say them, so it is also its
    ``name``."""
    return {r["id"]: [{"id": side, "name": side} for side in fleet_rules(r["id"]).factions] for r in rulesets}


def _features(rulesets: list[dict[str, str]]) -> dict[str, list[dict[str, Any]]]:
    """The feature switches a new game can be given under each ruleset, as its manifests declare them: a
    switch's ``name`` is what a game's ``features`` take; its title, description and default are the rules'."""
    return {r["id"]: [{"name": f.name, "title": f.title, "description": f.description, "default": f.default}
                      for f in list_features(r["id"])] for r in rulesets}


def options(cfg: WebConfig) -> dict[str, Any]:
    """What the lobby screens offer, from the config, the rulesets and the seat registry. Nothing about the
    server itself (addresses, folders) belongs here: every visitor can read it."""
    areas = load_measurements().play_areas
    rulesets = _rulesets()
    return {
        "rulesets": rulesets,
        "default_ruleset": cfg.default_ruleset,
        "factions": _factions(rulesets),
        "features": _features(rulesets),
        "defaults": {"points": cfg.default_points, "play_area": cfg.default_play_area, "bot": cfg.default_bot,
                     "bot_style": cfg.default_bot_style or None},  # None: the default bot has no play styles
        "points": {"presets": list(cfg.points_presets), "min": cfg.points_min, "max": cfg.points_max},
        "play_areas": {
            "presets": [{"name": name, "label": cfg.play_area_labels[name],
                         "width_in": areas[name].width_mm / MM_PER_INCH,
                         "length_in": areas[name].depth_mm / MM_PER_INCH} for name in cfg.play_area_presets],
            "custom": {"min_in": cfg.custom_area_min_in, "max_in": cfg.custom_area_max_in},
        },
        "bots": _bots(cfg),
        "bot_labels": dict(cfg.bot_labels),  # every bot's, offered or not: a saved game may name any
        # in seconds; a ``default`` of 0 is off, ``warn`` is when the page draws attention to a clock running out
        "move_timer": {"presets": list(cfg.move_timer_presets_s), "min": cfg.move_timer_min_s,
                       "max": cfg.move_timer_max_s, "default": cfg.default_move_timer_s,
                       "warn": cfg.move_timer_warn_seconds},
        "name_max_chars": cfg.name_max_chars,
        "ship_name_max_chars": cfg.ship_name_max_chars,
        "passcode_length": cfg.passcode_length,
        "passcode_alphabet": cfg.passcode_alphabet,
    }


def _catalog(rulesets: list[dict[str, str]]) -> dict[str, Any]:
    return {"cards": [card.to_json() for card in catalog()],
            "fleet_rules": {r["id"]: fleet_rules(r["id"]).to_json() for r in rulesets},
            "damage_cards": {r["id"]: damage_cards(r["id"]) for r in rulesets}}


# ---- requests ----

async def _json_object(request: Request, cfg: WebConfig) -> dict[str, Any]:
    """The request's body as a JSON object; ``_Refused`` when it is not declared as JSON, is too large or is not
    one."""
    media_type = request.headers.get("content-type", "").partition(";")[0].strip().lower()
    if media_type != JSON_TYPE:
        raise _Refused(status.HTTP_415_UNSUPPORTED_MEDIA_TYPE, NOT_JSON_TYPE)
    declared = request.headers.get("content-length", "")
    if declared.isdigit() and int(declared) > cfg.max_message_bytes:
        raise _Refused(status.HTTP_413_CONTENT_TOO_LARGE, TOO_LARGE)
    body = bytearray()
    async for chunk in request.stream():  # read with a limit: the declared length may be absent or untrue
        body += chunk
        if len(body) > cfg.max_message_bytes:
            raise _Refused(status.HTTP_413_CONTENT_TOO_LARGE, TOO_LARGE)
    try:
        data = json.loads(body)
    except (ValueError, RecursionError):
        data = None
    if not isinstance(data, dict):
        raise _Refused(status.HTTP_400_BAD_REQUEST, NOT_JSON)
    return data


def _client_address(connection: HTTPConnection, cfg: WebConfig) -> str:
    """Whose request this is, for the join limit. Behind a trusted proxy, the last address of
    ``X-Forwarded-For``: the one the proxy saw and wrote (earlier entries are the visitor's to invent)."""
    if cfg.trust_proxy:
        hops = [hop.strip() for value in connection.headers.getlist(FORWARDED_FOR) for hop in value.split(",")]
        hops = [hop for hop in hops if hop]
        if hops:
            return hops[-1]
    return connection.client.host if connection.client else UNKNOWN_ADDRESS


def _takes_gzip(request: Request) -> bool:
    """Whether the asker says it reads gzip (``Accept-Encoding``; a coding with ``q=0`` is one it refuses)."""
    for value in request.headers.getlist("accept-encoding"):
        for coding in value.split(","):
            name, _, params = coding.strip().partition(";")
            if name.strip().lower() == GZIP and params.replace(" ", "").lower() not in ("q=0", "q=0.0"):
                return True
    return False


def _is_api(path: str) -> bool:
    """Whether a request's path is one of the API's, whose answers are JSON: its first part is ``api``, however
    many slashes come before it. The one rule, for the page route and for Starlette's own refusals."""
    return path.strip("/").split("/")[0] == API_PREFIX


def _is_file_under(wanted: Path, folder: Path) -> bool:
    """Whether ``wanted`` is a file inside ``folder``. A path the file system will not even look up (a null
    byte, a name or path too long) is no file."""
    try:
        return wanted.is_relative_to(folder) and wanted.is_file()
    except (ValueError, OSError):
        return False


def _origin_allowed(origin: str | None, cfg: WebConfig) -> bool:
    """Whether a WebSocket from a page at ``origin`` is let in (``None``: no ``Origin`` header was sent)."""
    if cfg.public_origin:
        return origin == cfg.public_origin.rstrip("/")
    if origin is None:  # not a browser; only this machine reaches a server with no public origin
        return True
    try:
        return urlsplit(origin).hostname in LOCAL_HOSTS
    except ValueError:
        return False


_ANSWERED = (_Refused, HubError, HTTPException)  # refusals, which the app's handlers answer


def _answering_faults(endpoint: Callable[[Request], Awaitable[Response]]) -> Callable[[Request], Awaitable[Response]]:
    """``endpoint`` with a fault of the server's answered as JSON (500, ``SERVER_FAULT``) and logged. The log names
    the address and the fault, never the request's body, which holds a seat's token."""
    async def answered(request: Request) -> Response:
        try:
            return await endpoint(request)
        except _ANSWERED:
            raise
        except Exception:
            log.exception("%s %s failed", request.method, request.scope["path"])
            return _error(status.HTTP_500_INTERNAL_SERVER_ERROR, SERVER_FAULT)

    return answered


# ---- one player's socket ----

class _Outbox:
    """The messages still to be written to one browser. ``send`` is what the hub is given: it only queues."""

    def __init__(self, size: int) -> None:
        self._queue: asyncio.Queue[str] = asyncio.Queue(size)
        self.overflowed = asyncio.Event()  # the browser fell a whole queue behind; the connection is closed

    async def send(self, message: dict[str, Any]) -> None:
        """Queue ``message`` as it is now, without waiting. ``ConnectionError`` once the queue is full, which
        makes the hub forget the connection."""
        if not self.overflowed.is_set():
            try:
                self._queue.put_nowait(json.dumps(message, separators=(",", ":")))
                return
            except asyncio.QueueFull:
                self.overflowed.set()
        raise ConnectionError("the browser is not keeping up")

    async def write_to(self, socket: WebSocket) -> None:
        """Write queued messages to ``socket`` for as long as it takes them."""
        while True:
            await socket.send_text(await self._queue.get())


async def _read(socket: WebSocket, hub: Hub, passcode: str, token: str, connection: int,
                cfg: WebConfig) -> int | None:
    """Pass the browser's messages to the hub until the browser leaves (``None``) or the socket must be closed
    (the close code). ``hub.handle`` may wait for a bot's answer; that is not a dead connection."""
    while True:
        frame = await socket.receive()
        if frame["type"] == "websocket.disconnect":
            return None
        text, data = frame.get("text"), frame.get("bytes")
        if len(text.encode() if text is not None else data or b"") > cfg.max_message_bytes:
            return WS_MESSAGE_TOO_BIG
        try:
            message = json.loads(text) if text is not None else None  # the hub's messages are JSON text
        except (ValueError, RecursionError):
            message = None  # not a message: the hub says so to this connection
        try:
            await hub.handle(passcode, token, message, connection=connection)
        except NotFound:  # the host removed this player
            return WS_NO_SEAT


async def _close(socket: WebSocket, code: int) -> None:
    with contextlib.suppress(RuntimeError, OSError, WebSocketDisconnect):  # it may be gone already
        await socket.close(code)


# ---- the app ----

def make_app(cfg: WebConfig, store_root: Path | None = None, static_dir: Path | None = None) -> Starlette:
    """The website's app. Games are saved under ``store_root`` (default: the config's ``data_dir``) and the
    built front end is read from ``static_dir`` (default: ``static/`` beside this file, which need not exist).

    The hub is made when the app starts, on the server's event loop; all lobbies live in this one process.
    """
    static = (static_dir or STATIC_DIR).resolve()
    rulesets = _rulesets()
    offered = options(cfg)
    cards = _catalog(rulesets)

    @contextlib.asynccontextmanager
    async def lifespan(app: Starlette) -> AsyncIterator[None]:
        executor = ThreadPoolExecutor(cfg.bot_workers, thread_name_prefix=BOT_THREAD_PREFIX)
        try:
            hub = Hub(cfg, Store(store_root or cfg.data_dir), executor)
            try:
                await hub.start()
                app.state.hub = hub
                yield
            finally:  # the bot answer being thought out ends and is saved; no more are started
                await hub.shutdown()
        finally:  # a bot turn not started or not finished is taken when the server next starts
            executor.shutdown(wait=False, cancel_futures=True)

    async def get_options(request: Request) -> Response:
        return JSONResponse(offered)

    async def get_catalog(request: Request) -> Response:
        return JSONResponse(cards)

    async def create_lobby(request: Request) -> Response:
        body = await _json_object(request, cfg)
        if not {"name", "settings"} <= set(body):
            raise _Refused(status.HTTP_400_BAD_REQUEST, NAME_AND_SETTINGS)
        seat = await request.app.state.hub.create(body["settings"], body["name"], _client_address(request, cfg))
        return JSONResponse(seat, status_code=status.HTTP_201_CREATED)

    async def join_lobby(request: Request) -> Response:
        body = await _json_object(request, cfg)
        if not {"passcode", "name"} <= set(body):
            raise _Refused(status.HTTP_400_BAD_REQUEST, PASSCODE_AND_NAME)
        seat = await request.app.state.hub.join(body["passcode"], body["name"], _client_address(request, cfg))
        return JSONResponse(seat)

    async def replay(request: Request) -> Response:
        """A finished game step by step. The hub builds the answer's text off the event loop, compressed (it is
        megabytes of numbers); for a browser that does not take gzip it is unpacked, off the loop as well."""
        body = await _json_object(request, cfg)
        if not {PASSCODE_PARAM, TOKEN_PARAM} <= set(body):
            raise _Refused(status.HTTP_400_BAD_REQUEST, PASSCODE_AND_TOKEN)
        text = await request.app.state.hub.replay(body[PASSCODE_PARAM], body[TOKEN_PARAM],
                                                  _client_address(request, cfg))
        headers = {"Vary": "Accept-Encoding", "Cache-Control": "no-store"}
        if _takes_gzip(request):
            headers["Content-Encoding"] = GZIP
        else:
            text = await anyio.to_thread.run_sync(gzip.decompress, text)
        return Response(text, media_type="application/json", headers=headers)

    async def page(request: Request) -> Response:
        """A file of the built front end; for any other address the page itself, which shows the right screen."""
        path = request.path_params["path"]
        asked = request.scope["path"]  # as it was asked for; ``request.url`` reads "//api" as a host's name
        if asked in api_methods:  # an API address that is not for reading
            raise HTTPException(status.HTTP_405_METHOD_NOT_ALLOWED,
                                headers={"Allow": ", ".join(sorted(api_methods[asked]))})
        if _is_api(asked):
            return _error(status.HTTP_404_NOT_FOUND, NO_SUCH_ADDRESS)
        index = static / INDEX_FILE
        if not index.is_file():
            return PlainTextResponse(NOT_BUILT, status_code=status.HTTP_503_SERVICE_UNAVAILABLE)
        try:
            wanted = (static / path).resolve()
        except (ValueError, OSError):  # a null byte, a name too long: nothing the file system holds
            wanted = None
        if wanted is not None and wanted != index and _is_file_under(wanted, static):
            return FileResponse(wanted)
        if wanted != index and "." in path.rsplit("/", 1)[-1]:  # a file that is not there, not a screen
            return PlainTextResponse(NO_SUCH_FILE, status_code=status.HTTP_404_NOT_FOUND)
        return FileResponse(index, headers={"Cache-Control": "no-cache"})  # always the page of the last build

    async def socket(websocket: WebSocket) -> None:
        if not _origin_allowed(websocket.headers.get("origin"), cfg):
            await websocket.close(WS_WRONG_ORIGIN)  # before it is accepted: the browser sees a refused request
            return
        hub: Hub = websocket.app.state.hub
        passcode = websocket.query_params.get(PASSCODE_PARAM, "")
        token = websocket.query_params.get(TOKEN_PARAM, "")
        await websocket.accept()
        outbox = _Outbox(cfg.ws_send_queue)
        try:
            connection = await hub.connect(passcode, token, outbox.send, _client_address(websocket, cfg))
        except NotFound:
            await _close(websocket, WS_NO_SEAT)
            return
        except RateLimited:
            await _close(websocket, WS_TOO_MANY_ATTEMPTS)
            return
        except Exception:  # the state could not be built; the hub has kept nothing of this connection
            log.exception("game %s: a player's socket could not be connected", passcode)
            await _close(websocket, WS_SERVER_FAULT)
            return
        ended: list[int | None] = []  # how each finished part of the connection says the socket should close

        async def read() -> int | None:
            try:
                return await _read(websocket, hub, passcode, token, connection, cfg)
            except Exception:  # a fault of the server's: this player connects again, the others play on
                log.exception("game %s: a player's socket failed", passcode)
                return WS_SERVER_FAULT

        async def write() -> None:
            with contextlib.suppress(RuntimeError, OSError, WebSocketDisconnect):  # the browser is gone
                await outbox.write_to(websocket)

        async def fall_behind() -> int:
            await outbox.overflowed.wait()
            return WS_TOO_SLOW

        try:
            async with anyio.create_task_group() as parts:  # the first part to end stops the other two
                async def run(part: Callable[[], Awaitable[int | None]]) -> None:
                    ended.append(await part())
                    parts.cancel_scope.cancel()

                for part in (read, write, fall_behind):
                    parts.start_soon(run, part)
        finally:
            hub.disconnect(passcode, connection)
        code = WS_TOO_SLOW if outbox.overflowed.is_set() else next((c for c in ended if c is not None), None)
        if code is not None:
            await _close(websocket, code)

    async def refused(request: Request, refusal: Exception) -> Response:
        assert isinstance(refusal, _Refused)
        return _error(refusal.status_code, str(refusal))

    async def hub_refused(request: Request, refusal: Exception) -> Response:
        if isinstance(refusal, NotFound):
            return _error(status.HTTP_404_NOT_FOUND, str(refusal))
        if isinstance(refusal, RateLimited):
            return _error(status.HTTP_429_TOO_MANY_REQUESTS, str(refusal))
        return _error(status.HTTP_400_BAD_REQUEST, str(refusal))

    api = [
        Route(f"/{API_PREFIX}/options", _answering_faults(get_options), methods=["GET"]),
        Route(f"/{API_PREFIX}/catalog", _answering_faults(get_catalog), methods=["GET"]),
        Route(f"/{API_PREFIX}/lobbies", _answering_faults(create_lobby), methods=["POST"]),
        Route(f"/{API_PREFIX}/join", _answering_faults(join_lobby), methods=["POST"]),
        Route(f"/{API_PREFIX}/replay", _answering_faults(replay), methods=["POST"]),
    ]
    api_methods = {route.path: route.methods or set() for route in api}  # what ``Allow`` says of each address

    async def http_error(request: Request, error: Exception) -> Response:
        """Starlette's own refusals: JSON under ``/api`` like every other answer there. A wrong method is 405
        only for an address the API has; for any other it is the same 404 as with the right method."""
        assert isinstance(error, HTTPException)
        path = request.scope["path"]
        if not _is_api(path):
            return PlainTextResponse(error.detail, status_code=error.status_code, headers=error.headers)
        if error.status_code == status.HTTP_405_METHOD_NOT_ALLOWED and path not in api_methods:
            return _error(status.HTTP_404_NOT_FOUND, NO_SUCH_ADDRESS)
        return JSONResponse({"error": error.detail}, status_code=error.status_code, headers=error.headers)

    routes = [*api, WebSocketRoute(SOCKET_PATH, socket), Route("/{path:path}", page, methods=["GET"])]
    handlers = {_Refused: refused, HubError: hub_refused, HTTPException: http_error}
    return Starlette(routes=routes, lifespan=lifespan, exception_handlers=handlers)
