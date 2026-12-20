"""The app: the hub behind HTTP routes, one WebSocket per player, the built front end's files, and the entry point."""

from __future__ import annotations

import asyncio
import dataclasses
import json
import logging
import os
import re
import subprocess
import signal
import sys
import threading
import warnings

import httpx
import pytest
from starlette.exceptions import StarletteDeprecationWarning
from starlette.websockets import WebSocket, WebSocketDisconnect
from websockets.exceptions import ConnectionClosed
from websockets.sync.client import connect

from armada.data.config import load_measurements
from armada.rulesets.loader import BUILTIN_DIR, MANIFEST_NAME
from armada.seats.registry import HUMAN, STYLE_SEP, seat_names, seat_styles
from armada.web.__main__ import HideTokens
from armada.web.app import (BUILD_COMMAND, INDEX_FILE, SOCKET_PATH, TOKEN_PARAM, WS_MESSAGE_TOO_BIG, WS_NO_SEAT,
                            WS_TOO_SLOW, make_app)
from armada.web.config import DATA_DIR_ENV, load_web_config
from armada.web.fleets import catalog, fleet_rules
from armada.web.hub import NO_SUCH_GAME, NOT_A_MESSAGE, TOO_MANY_ATTEMPTS, TOO_MANY_GAMES
from armada.web.lobby import GUEST_SEAT, MM_PER_INCH

with warnings.catch_warnings():  # Starlette wants its test client on httpx2; the project's test extra has httpx
    warnings.simplefilter("ignore", StarletteDeprecationWarning)
    from starlette.testclient import TestClient

INDEX_HTML = "<!doctype html><title>Armada</title><p>the built front end</p>"
SITE = "https://armada.example.com"
ELSEWHERE = "https://elsewhere.example.com"
START_TIMEOUT_S = 60.0  # how long the entry point may take to say it is running
STARTED = re.compile(r"Uvicorn running on (http://\S+)")


@pytest.fixture
def cfg():
    return load_web_config()


def serve(cfg, tmp_path, **kw) -> TestClient:
    """The app over a data dir in ``tmp_path``; use as ``with serve(...) as client`` so that it starts."""
    kw.setdefault("static_dir", tmp_path / "no-static")
    return TestClient(make_app(cfg, store_root=tmp_path / "data", **kw))


def built(tmp_path):
    """A static dir as the front end's build leaves it."""
    static = tmp_path / "static"
    (static / "assets").mkdir(parents=True)
    (static / INDEX_FILE).write_text(INDEX_HTML)
    (static / "assets" / "app.js").write_text("console.log('armada')")
    return static


def settings(cfg) -> dict:
    return {"ruleset": cfg.default_ruleset, "points_limit": cfg.points_presets[0],
            "play_area": cfg.play_area_presets[0]}


def create(client: TestClient, cfg, name: str = "Carter") -> dict:
    response = client.post("/api/lobbies", json={"name": name, "settings": settings(cfg)})
    assert response.status_code == 201, response.text
    return response.json()


def ws_url(seat: dict) -> str:
    return f"/ws?passcode={seat['passcode']}&token={seat['token']}"


def closed_with(client: TestClient, url: str, **kw) -> int:
    """The code a WebSocket to ``url`` is closed with, whether it is refused outright or closed once open."""
    with pytest.raises(WebSocketDisconnect) as closed:
        with client.websocket_connect(url, **kw) as ws:
            ws.receive_json()
    return closed.value.code


# ---- what the lobby screens offer ----

def test_options_lists_bots_and_presets(cfg, tmp_path):
    with serve(cfg, tmp_path) as client:
        response = client.get("/api/options")
    assert response.status_code == 200
    options = response.json()
    rulesets = sorted(p.parent.name for p in BUILTIN_DIR.glob(f"*/{MANIFEST_NAME}"))
    assert sorted(r["id"] for r in options["rulesets"]) == rulesets
    assert all(r["title"] for r in options["rulesets"])
    assert options["default_ruleset"] == cfg.default_ruleset
    assert options["points"] == {"presets": list(cfg.points_presets), "min": cfg.points_min, "max": cfg.points_max}
    areas = load_measurements().play_areas
    assert [a["name"] for a in options["play_areas"]["presets"]] == list(cfg.play_area_presets)
    for area in options["play_areas"]["presets"]:
        assert area["width_in"] == pytest.approx(areas[area["name"]].width_mm / MM_PER_INCH)
        assert area["length_in"] == pytest.approx(areas[area["name"]].depth_mm / MM_PER_INCH)
    assert options["play_areas"]["custom"] == {"min_in": cfg.custom_area_min_in, "max_in": cfg.custom_area_max_in}
    bots = [name for name in seat_names() if name != HUMAN]
    assert bots and [b["name"] for b in options["bots"]] == bots
    for bot in options["bots"]:
        styles = seat_styles(bot["name"])
        assert bot["styles"] == [{"name": f"{bot['name']}{STYLE_SEP}{style}", "style": style, "label": label}
                                 for style, label in styles]
    assert any(bot["styles"] for bot in options["bots"])
    assert options["name_max_chars"] == cfg.name_max_chars
    assert options["passcode_length"] == cfg.passcode_length


def test_options_say_nothing_of_the_server(cfg, tmp_path):
    with serve(cfg, tmp_path) as client:
        text = client.get("/api/options").text
    assert str(cfg.data_dir) not in text and str(tmp_path) not in text and cfg.host not in text


def test_catalog(cfg, tmp_path):
    with serve(cfg, tmp_path) as client:
        response = client.get("/api/catalog")
        rulesets = [r["id"] for r in client.get("/api/options").json()["rulesets"]]
    assert response.status_code == 200
    body = response.json()
    assert body["cards"] == [json.loads(json.dumps(card.to_json())) for card in catalog()]
    assert body["cards"]
    assert body["fleet_rules"] == {ruleset: fleet_rules(ruleset).to_json() for ruleset in rulesets}


# ---- lobbies over HTTP and the socket ----

def test_create_then_ws_receives_lobby(cfg, tmp_path):
    with serve(cfg, tmp_path) as client:
        seat = create(client, cfg)
        assert len(seat["passcode"]) == cfg.passcode_length and seat["token"]
        with client.websocket_connect(ws_url(seat)) as ws:
            message = ws.receive_json()
    assert message["type"] == "lobby"
    lobby = message["lobby"]
    assert lobby["passcode"] == seat["passcode"]
    assert lobby["seats"][0]["name"] == "Carter" and lobby["seats"][0]["is_you"]
    assert seat["token"] not in json.dumps(lobby)


def test_join_reaches_the_host(cfg, tmp_path):
    with serve(cfg, tmp_path) as client:
        host = create(client, cfg)
        with client.websocket_connect(ws_url(host)) as ws:
            ws.receive_json()
            typed = f" {host['passcode'].lower()} "
            response = client.post("/api/join", json={"passcode": typed, "name": "Sam"})
            assert response.status_code == 200, response.text
            guest = response.json()
            assert guest["passcode"] == host["passcode"] and guest["token"] != host["token"]
            assert [s["name"] for s in ws.receive_json()["lobby"]["seats"]] == ["Carter", "Sam"]
            with client.websocket_connect(ws_url(guest)) as theirs:
                seats = theirs.receive_json()["lobby"]["seats"]
                assert [s["is_you"] for s in seats] == [False, True]


def test_lobby_survives_a_restart(cfg, tmp_path):
    with serve(cfg, tmp_path) as client:
        seat = create(client, cfg)
    with serve(cfg, tmp_path) as client:
        with client.websocket_connect(ws_url(seat)) as ws:
            assert ws.receive_json()["lobby"]["passcode"] == seat["passcode"]


def test_create_refusals_are_400(cfg, tmp_path):
    good = {"name": "Carter", "settings": settings(cfg)}
    bad_bodies = [
        {**good, "name": "   "},
        {**good, "settings": {**settings(cfg), "points_limit": cfg.points_max + 1}},
        {**good, "settings": "standard"},
        {"name": "Carter"},
        ["Carter"],
        "Carter",
    ]
    with serve(cfg, tmp_path) as client:
        for body in bad_bodies:
            response = client.post("/api/lobbies", json=body)
            assert response.status_code == 400, body
            assert response.json()["error"], body
        response = client.post("/api/lobbies", content=b"{not json", headers={"content-type": "application/json"})
        assert response.status_code == 400 and response.json()["error"]
        response = client.post("/api/lobbies", content=b"\xff\xfe", headers={"content-type": "application/json"})
        assert response.status_code == 400 and response.json()["error"]


def test_making_too_many_games_is_429(cfg, tmp_path):
    cfg = dataclasses.replace(cfg, create_attempts_per_minute=2)
    body = {"name": "Carter", "settings": settings(cfg)}
    with serve(cfg, tmp_path) as client:
        assert client.post("/api/lobbies", json=body).status_code == 201
        assert client.post("/api/lobbies", json={**body, "name": ""}).status_code == 400  # counted as well
        limited = client.post("/api/lobbies", json=body, headers={"x-forwarded-for": "203.0.113.1"})
        assert limited.status_code == 429 and limited.json() == {"error": TOO_MANY_GAMES}
    with serve(dataclasses.replace(cfg, trust_proxy=True), tmp_path) as client:  # per visitor, as for joining
        for visitor in ("203.0.113.1", "203.0.113.1", "203.0.113.2"):
            assert client.post("/api/lobbies", json=body, headers={"x-forwarded-for": visitor}).status_code == 201
        assert client.post("/api/lobbies", json=body, headers={"x-forwarded-for": "203.0.113.1"}).status_code == 429


def test_request_body_too_large_is_413(cfg, tmp_path):
    body = json.dumps({"name": "C" * cfg.max_message_bytes, "settings": settings(cfg)})
    with serve(cfg, tmp_path) as client:
        response = client.post("/api/lobbies", content=body, headers={"content-type": "application/json"})
        assert response.status_code == 413 and response.json()["error"]


def test_join_error_codes(cfg, tmp_path):
    with serve(cfg, tmp_path) as client:
        host = create(client, cfg)
    unknown = "".join(c for c in cfg.passcode_alphabet if c not in host["passcode"])[0] * cfg.passcode_length
    not_passcodes = (unknown, "", None, 7)
    with serve(dataclasses.replace(cfg, join_attempts_per_minute=len(not_passcodes)), tmp_path) as client:
        for passcode in not_passcodes:
            response = client.post("/api/join", json={"passcode": passcode, "name": "Sam"})
            assert response.status_code == 404, passcode
            assert response.json() == {"error": NO_SUCH_GAME}
        limited = client.post("/api/join", json={"passcode": host["passcode"], "name": "Sam"})
        assert limited.status_code == 429 and limited.json() == {"error": TOO_MANY_ATTEMPTS}
    with serve(cfg, tmp_path) as client:  # a new server has counted no attempts
        response = client.post("/api/join", json={"passcode": host["passcode"], "name": "  "})
        assert response.status_code == 400 and response.json()["error"]
        assert client.post("/api/join", json={"passcode": host["passcode"]}).status_code == 400
        assert client.post("/api/join", json=[host["passcode"], "Sam"]).status_code == 400
        assert client.post("/api/join", json={"passcode": host["passcode"], "name": "Sam"}).status_code == 200
        full = client.post("/api/join", json={"passcode": host["passcode"], "name": "Alex"})
        assert full.status_code == 400 and full.json()["error"]


def test_join_limit_counts_the_forwarded_address_only_behind_a_trusted_proxy(cfg, tmp_path):
    cfg = dataclasses.replace(cfg, join_attempts_per_minute=1)
    assert not cfg.trust_proxy  # the packaged default: a header anyone can write is not believed

    def join(client: TestClient, forwarded: str) -> int:
        body = {"passcode": "", "name": "Sam"}
        return client.post("/api/join", json=body, headers={"x-forwarded-for": forwarded}).status_code

    with serve(cfg, tmp_path) as client:
        assert join(client, "203.0.113.1") == 404
        assert join(client, "203.0.113.2") == 429  # the same peer, whatever the header says
    with serve(dataclasses.replace(cfg, trust_proxy=True), tmp_path) as client:
        assert join(client, "203.0.113.1") == 404
        assert join(client, "203.0.113.2") == 404  # another visitor
        assert join(client, "203.0.113.9, 203.0.113.1") == 429  # the proxy's own entry is the last one
        assert join(client, "203.0.113.1, 203.0.113.3") == 404
        assert client.post("/api/join", json={"passcode": "", "name": "Sam"}).status_code == 404  # no header: the peer


def test_bad_token_closed_4401(cfg, tmp_path):
    with serve(cfg, tmp_path) as client:
        seat = create(client, cfg)
        unknown = "".join(c for c in cfg.passcode_alphabet if c not in seat["passcode"])[0] * cfg.passcode_length
        assert WS_NO_SEAT == 4401
        assert closed_with(client, f"/ws?passcode={seat['passcode']}&token=not-the-token") == WS_NO_SEAT
        assert closed_with(client, f"/ws?passcode={unknown}&token={seat['token']}") == WS_NO_SEAT
        assert closed_with(client, f"/ws?passcode={seat['passcode']}") == WS_NO_SEAT
        assert closed_with(client, "/ws") == WS_NO_SEAT
        with client.websocket_connect(ws_url(seat)) as ws:  # the right ones still work
            assert ws.receive_json()["type"] == "lobby"


def test_removed_player_is_closed_4401_at_their_next_message(cfg, tmp_path):
    with serve(cfg, tmp_path) as client:
        host = create(client, cfg)
        guest = client.post("/api/join", json={"passcode": host["passcode"], "name": "Sam"}).json()
        with client.websocket_connect(ws_url(host)) as ours, client.websocket_connect(ws_url(guest)) as theirs:
            theirs.receive_json()
            ours.send_json({"type": "remove_player", "seat": GUEST_SEAT})
            assert theirs.receive_json()["type"] == "ended"
            theirs.send_json({"type": "ready", "ready": True})
            with pytest.raises(WebSocketDisconnect) as closed:
                theirs.receive_json()
            assert closed.value.code == WS_NO_SEAT


def test_wrong_origin_refused(cfg, tmp_path):
    with serve(dataclasses.replace(cfg, public_origin=SITE), tmp_path) as client:
        seat = create(client, cfg)
        for origin in (ELSEWHERE, SITE + ".evil.example", "http://localhost:5173", "null"):
            with pytest.raises(WebSocketDisconnect):
                with client.websocket_connect(ws_url(seat), headers={"origin": origin}):
                    pytest.fail(f"a socket from {origin} was accepted")
        with pytest.raises(WebSocketDisconnect):
            with client.websocket_connect(ws_url(seat)):
                pytest.fail("a socket with no origin was accepted")
        with client.websocket_connect(ws_url(seat), headers={"origin": SITE}) as ws:
            assert ws.receive_json()["type"] == "lobby"


def test_without_a_public_origin_only_this_machine_is_let_in(cfg, tmp_path):
    assert cfg.public_origin == ""
    with serve(cfg, tmp_path) as client:
        seat = create(client, cfg)
        for origin in ("http://localhost:5173", f"http://127.0.0.1:{cfg.port}", "http://[::1]:5173"):
            with client.websocket_connect(ws_url(seat), headers={"origin": origin}) as ws:
                assert ws.receive_json()["type"] == "lobby", origin
        for origin in (ELSEWHERE, "http://localhost.evil.example", "null"):
            with pytest.raises(WebSocketDisconnect):
                with client.websocket_connect(ws_url(seat), headers={"origin": origin}):
                    pytest.fail(f"a socket from {origin} was accepted")


# ---- what a browser may send on the socket ----

def test_malformed_frame_gets_error_and_socket_stays_usable(cfg, tmp_path):
    with serve(cfg, tmp_path) as client:
        seat = create(client, cfg)
        with client.websocket_connect(ws_url(seat)) as ws:
            ws.receive_json()
            deep = "[" * (cfg.max_message_bytes // 2)  # more brackets than a JSON reader will follow
            for text in ("", "{not json", "ready", "[1, 2", "7", '"ready"', "[]", "null", "{}", '{"type": 3}',
                         "NaN", deep):
                ws.send_text(text)
                assert ws.receive_json() == {"type": "error", "message": NOT_A_MESSAGE}, text[:20]
            ws.send_bytes(b"\x00\x01")
            assert ws.receive_json() == {"type": "error", "message": NOT_A_MESSAGE}
            ws.send_json({"type": "ready", "ready": True})  # refused (no fleet yet), but understood
            refusal = ws.receive_json()
            assert refusal["type"] == "error" and refusal["message"] != NOT_A_MESSAGE
            bot = next(name for name in seat_names() if name != HUMAN)
            faction = fleet_rules(cfg.default_ruleset).factions[0]
            ws.send_json({"type": "set_bot", "seat": GUEST_SEAT, "bot": bot, "faction": faction})
            assert ws.receive_json()["lobby"]["seats"][GUEST_SEAT]["bot"] == bot


def test_oversized_frame_closes_the_socket(cfg, tmp_path):
    with serve(cfg, tmp_path) as client:
        seat = create(client, cfg)
        with client.websocket_connect(ws_url(seat)) as ws:
            ws.receive_json()
            ws.send_text(json.dumps({"type": "ready", "ready": True, "padding": "x" * cfg.max_message_bytes}))
            with pytest.raises(WebSocketDisconnect) as closed:
                ws.receive_json()
            assert closed.value.code == WS_MESSAGE_TOO_BIG
        with client.websocket_connect(ws_url(seat)) as ws:
            ws.receive_json()
            ws.send_bytes(b"x" * (cfg.max_message_bytes + 1))
            with pytest.raises(WebSocketDisconnect) as closed:
                ws.receive_json()
            assert closed.value.code == WS_MESSAGE_TOO_BIG


def test_full_queue_closes_the_connection(cfg, tmp_path, monkeypatch):
    """A browser that takes nothing in: its queue fills, it is closed, and the lobby goes on for the others."""
    stalled = threading.Event()  # set once the server is stuck sending to the slow browser

    async def never_sent(self, data: str) -> None:
        if "slow=1" in str(self.url):
            stalled.set()
            await asyncio.Event().wait()
        await self.send({"type": "websocket.send", "text": data})

    monkeypatch.setattr(WebSocket, "send_text", never_sent)
    with serve(cfg, tmp_path) as client:
        seat = create(client, cfg)
        with client.websocket_connect(ws_url(seat)) as healthy:
            healthy.receive_json()
            with client.websocket_connect(ws_url(seat) + "&slow=1") as slow:
                assert stalled.wait(START_TIMEOUT_S)  # the opening lobby message is on its way and stuck
                for _ in range(cfg.ws_send_queue + 1):  # each is answered with an error it never takes
                    slow.send_text("not a message")
                with pytest.raises(WebSocketDisconnect) as closed:
                    slow.receive_json()
                assert closed.value.code == WS_TOO_SLOW
            healthy.send_text("not a message")
            assert healthy.receive_json() == {"type": "error", "message": NOT_A_MESSAGE}
        with client.websocket_connect(ws_url(seat)) as again:  # connecting again gives the current state
            assert again.receive_json()["type"] == "lobby"


# ---- the front end's files ----

def test_index_fallback(cfg, tmp_path):
    static = built(tmp_path)
    (tmp_path / "secret.txt").write_text("not for the web")
    with serve(cfg, tmp_path, static_dir=static) as client:
        for path in ("/", "/lobby/ABC234", "/game/ABC234/summary", f"/{INDEX_FILE}"):
            response = client.get(path)
            assert response.status_code == 200 and response.text == INDEX_HTML, path
            assert response.headers["content-type"].startswith("text/html")
            assert response.headers["cache-control"] == "no-cache"  # a deploy's new page is fetched at once
        script = client.get("/assets/app.js")
        assert script.status_code == 200 and "armada" in script.text
        assert "javascript" in script.headers["content-type"]
        assert client.get("/assets/gone.js").status_code == 404  # a missing file is not answered with the page
        for path in ("/..%2Fsecret.txt", "/%2e%2e/secret.txt", "/assets/..%2F..%2Fsecret.txt"):
            assert "not for the web" not in client.get(path).text, path
        assert client.get("/api/options").status_code == 200


def test_unknown_api_path_is_json_404_even_with_static_files(cfg, tmp_path):
    for static in (built(tmp_path), tmp_path / "no-static"):
        with serve(cfg, tmp_path, static_dir=static) as client:
            for path in ("/api/nope", "/api", "/api/", "/api/lobbies/ABC234", "/api/options/more"):
                response = client.get(path)
                assert response.status_code == 404, path
                assert response.headers["content-type"] == "application/json" and response.json()["error"], path
            assert client.post("/api/nope", json={}).status_code == 404
            assert client.post("/api/nope", json={}).json()["error"]
            wrong_method = client.post("/api/options", json={})
            assert wrong_method.status_code == 405 and wrong_method.json()["error"]
            assert client.get("/api/lobbies").status_code == 405


def test_app_works_with_no_static_dir(cfg, tmp_path):
    with serve(cfg, tmp_path, static_dir=tmp_path / "no-static") as client:
        for path in ("/", "/lobby/ABC234"):
            page = client.get(path)
            assert page.status_code == 503 and page.headers["content-type"].startswith("text/plain")
            assert BUILD_COMMAND in page.text and BUILD_COMMAND == "npm --prefix web run build"
        assert client.get("/api/options").status_code == 200
        seat = create(client, cfg)
        with client.websocket_connect(ws_url(seat)) as ws:
            assert ws.receive_json()["type"] == "lobby"


def test_default_static_dir_is_the_packaged_one(cfg, tmp_path):
    import armada.web.app as app_module
    assert app_module.STATIC_DIR == (BUILTIN_DIR.parents[1] / "web" / "static")
    with TestClient(make_app(cfg, store_root=tmp_path / "data")) as client:  # built or not, it starts
        assert client.get("/").status_code in (200, 503)


# ---- python -m armada.web ----

def test_log_lines_lose_their_tokens():
    record = logging.LogRecord("uvicorn.error", logging.INFO, __file__, 1, '%s - "WebSocket %s" [accepted]',
                               (("127.0.0.1", 5), f"{SOCKET_PATH}?passcode=ABC234&{TOKEN_PARAM}=s3cr-et_x"), None)
    assert HideTokens().filter(record)
    line = record.getMessage()
    assert "s3cr-et_x" not in line and "passcode=ABC234" in line and line.endswith('" [accepted]')
    text = f"GET /x?{TOKEN_PARAM}=abc&y=1 and %d"
    plain = logging.LogRecord("uvicorn.error", logging.INFO, __file__, 1, text, (7,), None)
    HideTokens().filter(plain)
    assert "abc" not in plain.getMessage() and plain.getMessage().endswith("&y=1 and 7")


def test_entry_point_starts(tmp_path):
    env = {**os.environ, DATA_DIR_ENV: str(tmp_path / "data")}
    server = subprocess.Popen([sys.executable, "-m", "armada.web", "--port", "0"], env=env, text=True,
                              stdout=subprocess.DEVNULL, stderr=subprocess.PIPE)
    lines: list[str] = []
    started = threading.Event()

    def read() -> None:
        for line in server.stderr:
            lines.append(line)
            if STARTED.search(line):
                started.set()

    reader = threading.Thread(target=read, daemon=True)
    reader.start()
    try:
        assert started.wait(START_TIMEOUT_S), "".join(lines)
        address = STARTED.search(lines[-1]).group(1)
        assert not address.endswith(":0")  # it took a free port
        cfg = load_web_config()
        assert address.startswith(f"http://{cfg.host}:")
        with httpx.Client(base_url=address, trust_env=False) as client:
            assert client.get("/api/options").json()["default_ruleset"] == cfg.default_ruleset
            made = client.post("/api/lobbies", json={"name": "Carter", "settings": settings(cfg)})
            assert made.status_code == 201
            seat = made.json()
        with connect(address.replace("http", "ws", 1) + ws_url(seat), proxy=None) as ws:
            assert json.loads(ws.recv(START_TIMEOUT_S))["lobby"]["passcode"] == seat["passcode"]
            ws.send("x" * (cfg.max_message_bytes + 1))  # the server itself refuses a message this large
            with pytest.raises(ConnectionClosed) as closed:
                ws.recv(START_TIMEOUT_S)
            assert closed.value.rcvd.code == WS_MESSAGE_TOO_BIG
    finally:
        server.terminate()
        assert server.wait(START_TIMEOUT_S) in (0, -signal.SIGTERM)
        reader.join(START_TIMEOUT_S)
    assert (tmp_path / "data" / seat["passcode"]).is_dir()
    assert seat["token"] not in "".join(lines)  # a seat's secret is not written to the log
