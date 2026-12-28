"""Local HTTP server for the display: a JSON API over one ``Session`` and the static page.

The server holds one session, guarded by a lock. Every scene-returning route takes ``view`` (a player index or
``"all"``) and answers ``{"scene", "ghosts", "limits"}``. Errors are ``{"error": str}``: 400 for bad requests and
engine refusals, 404 for unknown routes, 500 for anything unexpected (the server keeps running).
"""

from __future__ import annotations

import dataclasses
import json
import re
import threading
from collections.abc import Callable
from http import HTTPStatus
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from urllib.parse import parse_qs, urlsplit

from armada.display.config import DisplayConfig
from armada.display.moves import course_limits, course_payload, ghosts, preview
from armada.display.scene import ALL, scene
from armada.display.session import Session
from armada.engine.records import GameRecord
from armada.engine.steps import Decision
from armada.geometry import compiled
from armada.rules.spots import spot_payload
from armada.rulesets.loader import RulesetError, list_features
from armada.scenarios import scenario as _scenario_module
from armada.seats.registry import HUMAN, seat_names, seat_styles, validate_seat_name
from armada.view.spots import SPOT_REFUSALS, as_spot

HOST = "127.0.0.1"
LOCAL_HOSTS = (HOST, "localhost")
JSON_TYPE = "application/json"
STATIC_DIR = Path(__file__).with_name("static")
RULESETS_DIR = Path(__file__).resolve().parent.parent / "rulesets" / "builtin"
SCENARIOS_DIR = Path(_scenario_module.__file__).parent
INDEX = "index.html"
STATIC_PREFIX = "/static/"
PLAIN_FILENAME = re.compile(r"[A-Za-z0-9_][A-Za-z0-9_.-]*")
CONTENT_TYPES = {".html": "text/html; charset=utf-8", ".js": "text/javascript; charset=utf-8",
                 ".css": "text/css; charset=utf-8", ".json": "application/json", ".svg": "image/svg+xml",
                 ".png": "image/png", ".ico": "image/x-icon"}
DEFAULT_CONTENT_TYPE = "application/octet-stream"

DEFAULT_SCENARIO = "core_learn"
DEFAULT_RULESET = "amg-1.6.0"
DEFAULT_SEED = 0
DEFAULT_SEATS = (HUMAN, "random")


class BadRequest(Exception):
    pass


class NotFound(Exception):
    pass


class Forbidden(Exception):
    pass


class UnsupportedMedia(Exception):
    pass


def scenario_names() -> list[str]:
    return sorted(p.stem for p in SCENARIOS_DIR.glob("*.toml"))


def ruleset_ids() -> list[str]:
    return sorted(p.parent.name for p in RULESETS_DIR.glob("*/ruleset.toml"))


class DisplayServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self, address: tuple[str, int], config: DisplayConfig, session: Session) -> None:
        super().__init__(address, _Handler)
        self.config = config
        self.session = session
        self.lock = threading.Lock()


def make_server(config: DisplayConfig, port: int | None = None, session: Session | None = None) -> DisplayServer:
    """A server on 127.0.0.1. ``port`` 0 picks a free port; ``None`` uses the configured one, or a free one if
    that is taken. ``session`` defaults to a new game of the default scenario."""
    if session is None:
        session = Session.new(DEFAULT_RULESET, DEFAULT_SCENARIO, DEFAULT_SEED, DEFAULT_SEATS, config)
    if port is not None:
        return DisplayServer((HOST, port), config, session)
    try:
        return DisplayServer((HOST, config.port), config, session)
    except OSError:
        return DisplayServer((HOST, 0), config, session)


# ---- request parsing ----

def _view(raw: Any) -> Any:
    if isinstance(raw, str) and raw != ALL:
        if not raw.isdigit():
            raise BadRequest(f"bad view {raw!r}")
        return int(raw)
    if raw is None:
        raise BadRequest("view is required")
    return raw


def _int(body: dict[str, Any], key: str) -> int:
    v = body.get(key)
    if isinstance(v, bool) or not isinstance(v, int):
        raise BadRequest(f"{key} must be an integer")
    return v


def _check_seats(seats: list[str] | tuple[str, ...]) -> None:
    for name in seats:
        try:
            validate_seat_name(name)
        except ValueError as e:
            raise BadRequest(str(e)) from e


def _scene_reply(srv: DisplayServer, view: Any) -> dict[str, Any]:
    s = srv.session
    return {"scene": scene(s, view), "ghosts": ghosts(s), "limits": course_limits(s)}


# ---- routes: each takes (server, body) and returns JSON; callers hold the lock ----

def _options(srv: DisplayServer, body: dict[str, Any]) -> dict[str, Any]:
    c = srv.config
    seats = seat_names()
    styles = {name: [list(choice) for choice in seat_styles(name)] for name in seats}
    return {"geometry": "compiled" if compiled() else "pure",
            "scenarios": scenario_names(), "rulesets": ruleset_ids(), "seats": seats,
            "features": {r: [dataclasses.asdict(f) for f in list_features(r)] for r in ruleset_ids()},
            "styles": {name: choices for name, choices in styles.items() if choices},
            "config": {**c.page, "playback_speeds": list(c.playback_speeds),
                       "follow_deciding_human": c.follow_deciding_human}}


def _state(srv: DisplayServer, body: dict[str, Any]) -> dict[str, Any]:
    return _scene_reply(srv, _view(body.get("view")))


def _new(srv: DisplayServer, body: dict[str, Any]) -> dict[str, Any]:
    seats = body.get("seats")
    if not isinstance(seats, list) or not all(isinstance(x, str) for x in seats):
        raise BadRequest("seats must be a list of names")
    scenario, ruleset = body.get("scenario"), body.get("ruleset")
    if scenario not in scenario_names() or ruleset not in ruleset_ids():
        raise BadRequest("unknown scenario or ruleset")
    _check_seats(seats)
    features = body.get("features", {})
    if not isinstance(features, dict) or not all(isinstance(v, bool) for v in features.values()):
        raise BadRequest("features must map feature names to true or false")
    try:
        srv.session = Session.new(ruleset, scenario, _int(body, "seed"), seats, srv.config, features=features)
    except (RulesetError, ValueError) as e:
        raise BadRequest(str(e)) from e
    return _scene_reply(srv, _view(body.get("view")))


def _advance(srv: DisplayServer, body: dict[str, Any]) -> dict[str, Any]:
    view = _view(body.get("view"))
    scene(srv.session, view)  # reject a bad view before anything changes
    srv.session.advance()
    return _scene_reply(srv, view)


def _answer(srv: DisplayServer, body: dict[str, Any]) -> dict[str, Any]:
    view = _view(body.get("view"))
    scene(srv.session, view)
    p = srv.session.game.current()
    if not isinstance(p, Decision):
        raise BadRequest("no decision is pending")
    index = _int(body, "option")
    if not 0 <= index < len(p.options):
        raise BadRequest(f"option {index} is out of range")
    srv.session.answer(p.options[index].payload)
    return _scene_reply(srv, view)


def _course(srv: DisplayServer, body: dict[str, Any]) -> dict[str, Any]:
    view = _view(body.get("view"))
    scene(srv.session, view)
    clicks, side = body.get("clicks"), body.get("side")
    result = preview(srv.session, clicks, side)
    if not result["legal"]:
        raise BadRequest(result["reason"])
    srv.session.answer(course_payload(clicks, side))
    return _scene_reply(srv, view)


def _spot(srv: DisplayServer, body: dict[str, Any]) -> dict[str, Any]:
    """Put the squadron that is asked about at ``x``, ``y``: a suggested spot or any other legal one."""
    view = _view(body.get("view"))
    scene(srv.session, view)
    p = srv.session.game.current()
    if not isinstance(p, Decision) or not p.open:
        raise BadRequest("no spot is being asked for")
    try:
        spot = as_spot(body.get("x"), body.get("y"))
    except ValueError as e:
        raise BadRequest(SPOT_REFUSALS[str(e)]) from e
    srv.session.answer(spot_payload(spot))
    return _scene_reply(srv, view)


def _seek(srv: DisplayServer, body: dict[str, Any]) -> dict[str, Any]:
    view = _view(body.get("view"))
    scene(srv.session, view)
    srv.session.seek(_int(body, "to"))
    return _scene_reply(srv, view)


def _redecide(srv: DisplayServer, body: dict[str, Any]) -> dict[str, Any]:
    view = _view(body.get("view"))
    scene(srv.session, view)
    srv.session.redecide()
    return _scene_reply(srv, view)


def _preview(srv: DisplayServer, body: dict[str, Any]) -> dict[str, Any]:
    return preview(srv.session, body.get("clicks"), body.get("side"))


def _record(srv: DisplayServer, body: dict[str, Any]) -> dict[str, Any]:
    return json.loads(srv.session.record().to_json())


def _load(srv: DisplayServer, body: dict[str, Any]) -> dict[str, Any]:
    raw, seats = body.get("record"), body.get("seats")
    if not isinstance(raw, dict):
        raise BadRequest("record must be the record's JSON object")
    if seats is not None and (not isinstance(seats, list) or not all(isinstance(x, str) for x in seats)):
        raise BadRequest("seats must be a list of names")
    try:
        record = GameRecord.from_json(json.dumps(raw))
    except (KeyError, TypeError, AttributeError) as e:
        raise BadRequest(f"not a game record: {e!r}") from e
    _check_seats(seats or ())
    try:
        srv.session = Session.from_record(record, srv.config, seats)
    except RulesetError as e:
        raise BadRequest(str(e)) from e
    return _scene_reply(srv, _view(body.get("view")))


Route = Callable[[DisplayServer, dict[str, Any]], dict[str, Any]]
GET_ROUTES: dict[str, Route] = {"/api/options": _options, "/api/state": _state, "/api/record": _record}
POST_ROUTES: dict[str, Route] = {
    "/api/new": _new, "/api/advance": _advance, "/api/answer": _answer, "/api/course": _course,
    "/api/spot": _spot,
    "/api/seek": _seek, "/api/redecide": _redecide, "/api/preview": _preview, "/api/load": _load}


class _Handler(BaseHTTPRequestHandler):
    server: DisplayServer

    def log_message(self, format: str, *args: Any) -> None:  # quiet: the console shows the URL only
        pass

    def do_GET(self) -> None:
        self._handle(GET_ROUTES, self._query)

    def do_POST(self) -> None:
        self._handle(POST_ROUTES, self._json_body)

    def _query(self) -> dict[str, Any]:
        return {k: v[-1] for k, v in parse_qs(urlsplit(self.path).query).items()}

    def _check_host(self) -> None:
        """Only this server's own address: a DNS-rebinding page reaches us under another name."""
        port = self.server.server_address[1]
        if self.headers.get("Host") not in {f"{h}:{port}" for h in LOCAL_HOSTS}:
            raise Forbidden("bad Host header")

    def _json_body(self) -> dict[str, Any]:
        media = (self.headers.get("Content-Type") or "").split(";")[0].strip().lower()
        if media != JSON_TYPE:
            raise UnsupportedMedia(f"Content-Type must be {JSON_TYPE}")
        try:
            length = int(self.headers.get("Content-Length") or 0)
        except ValueError:
            length = -1
        if length < 0:
            raise BadRequest("bad Content-Length")
        try:
            body = json.loads(self.rfile.read(length) or b"{}")
        except ValueError as e:
            raise BadRequest("the body is not JSON") from e
        if not isinstance(body, dict):
            raise BadRequest("the body must be a JSON object")
        return body

    def _handle(self, routes: dict[str, Route], read: Callable[[], dict[str, Any]]) -> None:
        path = urlsplit(self.path).path
        try:
            self._check_host()
            if self.command == "GET" and (path == "/" or path.startswith(STATIC_PREFIX)):
                self._static(INDEX if path == "/" else path[len(STATIC_PREFIX):])
                return
            route = routes.get(path)
            if route is None:
                raise NotFound(f"no such route: {path}")
            body = read()
            with self.server.lock:
                out = route(self.server, body)
            self._send(HTTPStatus.OK, out)
        except NotFound as e:
            self._send(HTTPStatus.NOT_FOUND, {"error": str(e)})
        except Forbidden as e:
            self._send(HTTPStatus.FORBIDDEN, {"error": str(e)})
        except UnsupportedMedia as e:
            self._send(HTTPStatus.UNSUPPORTED_MEDIA_TYPE, {"error": str(e)})
        except (BadRequest, RulesetError, ValueError) as e:  # ValueError: the engine's refusals and bad views
            self._send(HTTPStatus.BAD_REQUEST, {"error": str(e)})
        except Exception as e:  # noqa: BLE001 - the server must keep running
            self._send(HTTPStatus.INTERNAL_SERVER_ERROR, {"error": f"{type(e).__name__}: {e}"})

    def _static(self, name: str) -> None:
        file = STATIC_DIR / name
        if not PLAIN_FILENAME.fullmatch(name) or not file.is_file():
            raise NotFound(f"no such file: {name}")
        self._reply(HTTPStatus.OK, file.read_bytes(), CONTENT_TYPES.get(file.suffix, DEFAULT_CONTENT_TYPE))

    def _send(self, status: HTTPStatus, payload: Any) -> None:
        self._reply(status, json.dumps(payload).encode(), "application/json")

    def _reply(self, status: HTTPStatus, data: bytes, content_type: str) -> None:
        self.send_response(status)
        self.send_header("Content-Type", content_type)
        self.send_header("Content-Length", str(len(data)))
        self.send_header("Cache-Control", "no-store")
        self.end_headers()
        self.wfile.write(data)
