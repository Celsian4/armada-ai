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

import httpx2
import pytest
from starlette.testclient import TestClient
from starlette.websockets import WebSocket, WebSocketDisconnect
from websockets.exceptions import ConnectionClosed
from websockets.sync.client import connect

from armada.data.config import load_measurements
from armada.rulesets.loader import BUILTIN_DIR, MANIFEST_NAME, list_features
from armada.seats.registry import HUMAN, STYLE_SEP, seat_names, seat_styles
from armada.web import __main__ as entry_point
from armada.web.__main__ import HIDDEN, HideTokens, log_config
from armada.web.app import (BUILD_COMMAND, INDEX_FILE, NOT_JSON_TYPE, SOCKET_PATH, TOKEN_PARAM, WS_MESSAGE_TOO_BIG,
                            WS_NO_SEAT, WS_SERVER_FAULT, WS_TOO_MANY_ATTEMPTS, WS_TOO_SLOW, make_app)
from armada.web.config import DATA_DIR_ENV, load_web_config
from armada.web.damage_text import damage_cards
from armada.web.fleets import catalog, fleet_rules
from armada.web.hub import NO_SUCH_GAME, NOT_A_MESSAGE, SERVER_FAULT, TOO_MANY_ATTEMPTS, TOO_MANY_GAMES, Hub
from armada.web.store import Store
from tests.web.sentences import is_sentence
from armada.web.lobby import GUEST_SEAT, MM_PER_INCH

INDEX_HTML = "<!doctype html><title>Armada</title><p>the built front end</p>"
SITE = "https://armada.example.com"
ELSEWHERE = "https://elsewhere.example.com"
START_TIMEOUT_S = 60.0  # how long the entry point may take to say it is running
STOP_TIMEOUT_S = 20.0  # how long it may take to stop when told to, before it is killed
CLOSE_TIMEOUT_S = 10.0  # how long the server may take to close a socket it has reason to close
LONG_NAME_CHARS = 5000  # longer than any file system lets one name be
MANY_SEGMENTS = 3000  # a path longer than any file system follows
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
    assert [b["name"] for b in options["bots"]] == list(cfg.bots_offered)
    assert list(options["bot_labels"]) == [name for name in seat_names() if name != HUMAN]  # offered or not
    assert options["bot_labels"] == dict(cfg.bot_labels)
    for bot in options["bots"]:
        styles = seat_styles(bot["name"])
        assert bot["styles"] == [{"name": f"{bot['name']}{STYLE_SEP}{style}", "style": style, "label": label}
                                 for style, label in styles]
    assert any(bot["styles"] for bot in options["bots"])
    assert options["name_max_chars"] == cfg.name_max_chars
    assert options["ship_name_max_chars"] == cfg.ship_name_max_chars
    assert options["passcode_length"] == cfg.passcode_length
    assert options["move_timer"] == {
        "presets": list(cfg.move_timer_presets_s), "min": cfg.move_timer_min_s, "max": cfg.move_timer_max_s,
        "default": cfg.default_move_timer_s, "warn": cfg.move_timer_warn_seconds}


def test_options_list_each_rulesets_switches_with_their_defaults(cfg, tmp_path):
    """The feature switches a new game can be given, by ruleset as the rules' own data declares them."""
    with serve(cfg, tmp_path) as client:
        options = client.get("/api/options").json()
    assert sorted(options["features"]) == sorted(r["id"] for r in options["rulesets"])
    for ruleset, switches in options["features"].items():
        assert switches == [{"name": f.name, "title": f.title, "description": f.description, "default": f.default}
                            for f in list_features(ruleset)]
    assert options["features"][cfg.default_ruleset]  # the default rules have a switch to offer


def test_a_game_made_with_an_unknown_switch_is_refused_with_a_sentence(cfg, tmp_path):
    with serve(cfg, tmp_path) as client:
        response = client.post("/api/lobbies", json={"name": "Sam", "settings": {**settings(cfg),
                                                                                 "features": {"no_such": True}}})
    assert response.status_code == 400
    assert "no_such" in response.json()["error"] and is_sentence(response.json()["error"])


def test_options_carry_the_defaults_of_a_new_game(cfg, tmp_path):
    with serve(cfg, tmp_path) as client:
        options = client.get("/api/options").json()
    assert options["defaults"] == {"points": cfg.default_points, "play_area": cfg.default_play_area,
                                   "bot": cfg.default_bot, "bot_style": cfg.default_bot_style}
    bot = next(b for b in options["bots"] if b["name"] == options["defaults"]["bot"])
    assert options["defaults"]["bot_style"] in [style["style"] for style in bot["styles"]]  # a real style, by name
    assert options["defaults"]["play_area"] in [a["name"] for a in options["play_areas"]["presets"]]
    plain = dataclasses.replace(cfg, default_bot=next(b["name"] for b in options["bots"] if not b["styles"]),
                                default_bot_style="")
    with serve(plain, tmp_path) as client:
        assert client.get("/api/options").json()["defaults"]["bot_style"] is None  # that bot has no styles


def test_options_label_bots_and_tables_from_the_settings(cfg, tmp_path):
    relabelled = dataclasses.replace(
        cfg, bot_labels={name: f"Bot {i}" for i, name in enumerate(cfg.bot_labels)},
        play_area_labels={name: f"Table {i}" for i, name in enumerate(cfg.play_area_labels)})
    with serve(relabelled, tmp_path) as client:
        options = client.get("/api/options").json()
    assert options["bot_labels"] == dict(relabelled.bot_labels)
    assert {b["name"]: b["label"] for b in options["bots"]} == {
        name: relabelled.bot_labels[name] for name in relabelled.bots_offered}
    assert {a["name"]: a["label"] for a in options["play_areas"]["presets"]} == dict(relabelled.play_area_labels)


def test_options_list_each_ruleset_s_sides_as_the_catalog_does(cfg, tmp_path):
    with serve(cfg, tmp_path) as client:
        options = client.get("/api/options").json()
        rules = client.get("/api/catalog").json()["fleet_rules"]
    assert set(options["factions"]) == {r["id"] for r in options["rulesets"]} == set(rules)
    for ruleset, sides in options["factions"].items():
        assert [side["id"] for side in sides] == rules[ruleset]["factions"] == list(fleet_rules(ruleset).factions)
        assert all(isinstance(side["name"], str) and side["name"] for side in sides)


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
    assert body["damage_cards"] == {ruleset: damage_cards(ruleset) for ruleset in rulesets}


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
        {**good, "settings": {**settings(cfg), "move_seconds": cfg.move_timer_max_s + 1}},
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


def test_a_post_that_is_not_declared_json_is_415(cfg, tmp_path):
    """A cross-site form can post only form or plain-text bodies: none of them is taken, whatever they hold."""
    body = json.dumps({"name": "Carter", "settings": settings(cfg)})
    with serve(cfg, tmp_path) as client:
        for path in ("/api/lobbies", "/api/join", "/api/replay"):
            for declared in (None, "text/plain", "application/x-www-form-urlencoded", "multipart/form-data; b=x",
                             "application/jsonx"):
                headers = {} if declared is None else {"content-type": declared}
                response = client.post(path, content=body, headers=headers)
                assert response.status_code == 415, (path, declared)
                assert response.json() == {"error": NOT_JSON_TYPE} and is_sentence(NOT_JSON_TYPE)
        for declared in ("application/json", "Application/JSON; charset=utf-8"):
            assert client.post("/api/lobbies", content=body, headers={"content-type": declared}).status_code == 201


def test_a_server_fault_under_api_is_answered_with_a_json_sentence(cfg, tmp_path, monkeypatch, caplog):
    """A save that fails (the disk is full) is a 500 with the site's own sentence, and is logged without the
    seat's token."""
    with serve(cfg, tmp_path) as client:
        seat = create(client, cfg)

        def full(*args, **kwargs):
            raise OSError("No space left on device")

        monkeypatch.setattr(Store, "save_lobby", full)
        with caplog.at_level(logging.ERROR, logger="armada.web"):
            made = client.post("/api/lobbies", json={"name": "Sam", "settings": settings(cfg)})
            joined = client.post("/api/join", json={"passcode": seat["passcode"], "name": "Sam"})
        for response in (made, joined):
            assert response.status_code == 500 and response.json() == {"error": SERVER_FAULT}
            assert response.headers["content-type"] == "application/json"
        assert "No space left on device" in caplog.text and seat["token"] not in caplog.text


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


def test_sockets_that_guess_count_against_the_passcode_limit(cfg, tmp_path):
    with serve(cfg, tmp_path) as client:
        seat = create(client, cfg)
        for _ in range(cfg.join_attempts_per_minute):
            assert closed_with(client, f"/ws?passcode={seat['passcode']}&token=not-the-token") == WS_NO_SEAT
        assert WS_TOO_MANY_ATTEMPTS == 4429
        assert closed_with(client, ws_url(seat)) == WS_TOO_MANY_ATTEMPTS  # even the right one, from here, now
        response = client.post("/api/join", json={"passcode": seat["passcode"], "name": "Sam"})
        assert response.status_code == 429 and response.json() == {"error": TOO_MANY_ATTEMPTS}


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


def test_a_fault_while_connecting_closes_the_socket_and_the_game_goes_on(cfg, tmp_path, monkeypatch, caplog):
    real_connect = Hub.connect
    faults = [RuntimeError("the state could not be built")]

    async def connect_once_broken(self, passcode, token, send, client_addr=None):
        if faults:
            raise faults.pop()
        return await real_connect(self, passcode, token, send, client_addr)

    monkeypatch.setattr(Hub, "connect", connect_once_broken)
    with serve(cfg, tmp_path) as client:
        seat = create(client, cfg)
        with caplog.at_level(logging.ERROR, logger="armada.web"):
            assert closed_with(client, ws_url(seat)) == WS_SERVER_FAULT
        assert not faults
        failures = [r for r in caplog.records if r.name.startswith("armada.web") and r.exc_info]
        assert len(failures) == 1 and seat["passcode"] in failures[0].getMessage()
        assert seat["token"] not in caplog.text
        with client.websocket_connect(ws_url(seat)) as ws:  # the next try is an ordinary connection
            assert ws.receive_json()["type"] == "lobby"
            ws.send_text("not a message")  # and the only one: the failed one left nothing behind to send to
            assert ws.receive_json() == {"type": "error", "message": NOT_A_MESSAGE}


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
    closing = threading.Event()  # set once the server closes the slow browser's socket
    real_close = WebSocket.close

    async def never_sent(self, data: str) -> None:
        if "slow=1" in str(self.url):
            stalled.set()
            await asyncio.Event().wait()
        await self.send({"type": "websocket.send", "text": data})

    async def seen_closing(self, code: int = 1000, reason: str | None = None) -> None:
        if "slow=1" in str(self.url):
            closing.set()
        await real_close(self, code, reason)

    monkeypatch.setattr(WebSocket, "send_text", never_sent)
    monkeypatch.setattr(WebSocket, "close", seen_closing)
    with serve(cfg, tmp_path) as client:
        seat = create(client, cfg)
        with client.websocket_connect(ws_url(seat)) as healthy:
            healthy.receive_json()
            with client.websocket_connect(ws_url(seat) + "&slow=1") as slow:
                assert stalled.wait(START_TIMEOUT_S)  # the opening lobby message is on its way and stuck
                for _ in range(cfg.ws_send_queue + 1):  # each is answered with an error it never takes
                    slow.send_text("not a message")
                # one more than the queue holds has been asked for: a queue that took them all is not bounded
                assert closing.wait(CLOSE_TIMEOUT_S), "the queue took more than ws_send_queue messages"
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


def test_paths_no_file_system_takes_are_answered_like_any_unknown_path(cfg, tmp_path):
    long_name = "a" * LONG_NAME_CHARS
    deep = "/".join("a" * MANY_SEGMENTS)
    screens = ("/%00", f"/lobby/%00", f"/{long_name}", f"/{deep}")
    files = ("/a%00b.js", f"/{long_name}.js", f"/{deep}/app.js")
    with serve(cfg, tmp_path, static_dir=built(tmp_path)) as client:
        for path in screens:  # no dot in the last part: one of the page's own addresses
            response = client.get(path)
            assert response.status_code == 200 and response.text == INDEX_HTML, path[:20]
        for path in files:
            assert client.get(path).status_code == 404, path[:20]
    with serve(cfg, tmp_path) as client:  # and with no front end built
        for path in (*screens, *files):
            assert client.get(path).status_code == 503, path[:20]


def exactly(client: TestClient, path: str) -> str:
    """The address that asks for ``path`` as written: on its own, a path that begins ``//`` is read as a host."""
    return f"{str(client.base_url).rstrip('/')}{path}"


def allowed(response) -> set[str]:
    """The methods a 405 answer says the address takes."""
    return {method.strip() for method in response.headers["allow"].split(",")}


def test_unknown_api_path_is_json_404_even_with_static_files(cfg, tmp_path):
    for static in (built(tmp_path), tmp_path / "no-static"):
        with serve(cfg, tmp_path, static_dir=static) as client:
            for path in ("/api/nope", "/api", "/api/", "/api/lobbies/ABC234", "/api/options/more", "//api/nope",
                         "//api", "///api/options", "//api/lobbies"):
                response = client.get(exactly(client, path))
                assert response.status_code == 404, path
                assert response.headers["content-type"] == "application/json" and response.json()["error"], path
            assert client.post("/api/nope", json={}).status_code == 404
            assert client.post("/api/nope", json={}).json()["error"]
            assert client.post(exactly(client, "//api/nope"), json={}).status_code == 404
            assert client.post(exactly(client, "//api/nope"), json={}).json()["error"]
            wrong_method = client.post("/api/options", json={})
            assert wrong_method.status_code == 405 and wrong_method.json()["error"]
            assert "GET" in allowed(wrong_method) and "POST" not in allowed(wrong_method)
            for path in ("/api/lobbies", "/api/join"):
                wrong_method = client.get(path)
                assert wrong_method.status_code == 405 and wrong_method.json()["error"], path
                assert allowed(wrong_method) == {"POST"}, path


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
    assert "s3cr-et_x" not in line and line.endswith(f'"WebSocket {SOCKET_PATH}?{HIDDEN}" [accepted]')
    text = f"GET /x?{TOKEN_PARAM}=abc&y=1 and %d"
    plain = logging.LogRecord("uvicorn.error", logging.INFO, __file__, 1, text, (7,), None)
    HideTokens().filter(plain)
    assert "abc" not in plain.getMessage() and plain.getMessage().endswith("&y=1 and 7")


def test_a_socket_address_loses_its_whole_query_however_the_key_is_spelled():
    spelled = "".join(f"%{ord(c):02x}" for c in TOKEN_PARAM[:1]) + TOKEN_PARAM[1:]  # the same key to the server
    path = "/" + "".join(f"%{ord(c):02X}" for c in SOCKET_PATH[1:2]) + SOCKET_PATH[2:]  # and the same address
    assert spelled != TOKEN_PARAM and path != SOCKET_PATH
    for address in (f"{SOCKET_PATH}?{spelled}=s3cr-et_x&passcode=ABC234", f"{path}?{spelled}=s3cr-et_x",
                    f"{path}?passcode=ABC234&{TOKEN_PARAM.upper()}=s3cr-et_x"):
        for message, args in (('%s - "WebSocket %s" [accepted]', ("127.0.0.1:5", address)),
                              ('%s - "%s %s HTTP/%s" %d', ("127.0.0.1:5", "GET", address, "1.1", 404)),
                              (f"a socket at {address} failed", ())):
            record = logging.LogRecord("uvicorn.error", logging.INFO, __file__, 1, message, args, None)
            HideTokens().filter(record)
            line = record.getMessage()
            assert "s3cr-et_x" not in line and f"?{HIDDEN}" in line, line
    other = logging.LogRecord("uvicorn.access", logging.INFO, __file__, 1, '"GET %s"', ("/api/options?x=1",), None)
    HideTokens().filter(other)
    assert other.getMessage() == '"GET /api/options?x=1"'  # only a socket's address is touched


def test_a_quote_in_a_socket_query_does_not_end_the_hidden_part():
    """A browser may put a quote in the query; the server still reads the token that follows it."""
    spelled = "".join(f"%{ord(c):02x}" for c in TOKEN_PARAM[:1]) + TOKEN_PARAM[1:]
    for quote in ("'", '"'):
        for address in (f"{SOCKET_PATH}?a={quote}&{spelled}=s3cr-et_x", f"{SOCKET_PATH}?{quote}{spelled}=s3cr-et_x",
                        f"/x?a=1{quote}{SOCKET_PATH}?{spelled}=s3cr-et_x"):
            for message, args in (('%s - "WebSocket %s" [accepted]', ("127.0.0.1:5", address)),
                                  (f'127.0.0.1:5 - "WebSocket {address}" [accepted]', ()),
                                  (f"a socket at {address} failed", ())):
                record = logging.LogRecord("uvicorn.error", logging.INFO, __file__, 1, message, args, None)
                HideTokens().filter(record)
                line = record.getMessage()
                assert "s3cr-et_x" not in line and f"?{HIDDEN}" in line, line
                assert not args or line.endswith(f'?{HIDDEN}" [accepted]'), line  # the line's own quote stays
    whole = logging.LogRecord("uvicorn.error", logging.INFO, __file__, 1,
                              f'x - "WebSocket {SOCKET_PATH}?a=\'&b=s3cr-et_x" [accepted]', (), None)
    HideTokens().filter(whole)
    assert whole.getMessage() == f'x - "WebSocket {SOCKET_PATH}?{HIDDEN}" [accepted]'  # up to the blank, quote kept


def test_the_apps_own_log_is_written_like_the_servers_and_without_tokens():
    """``armada.web`` loggers: INFO is written, with the server's formatter, by a handler that hides tokens."""
    config = log_config()
    ours, server = config["loggers"]["armada.web"], config["loggers"]["uvicorn"]
    assert ours["handlers"] == server["handlers"] and ours["level"] == server["level"]
    assert all(handler["filters"] for handler in config["handlers"].values())
    script = ("import logging, logging.config\n"
              "from armada.web.__main__ import log_config\n"
              "logging.config.dictConfig(log_config())\n"
              "log = logging.getLogger('armada.web.app')\n"
              f"log.info('told: %s', '{SOCKET_PATH}?%74oken=s3cr-et_x')\n"
              "try:\n    raise RuntimeError('a fault')\n"
              f"except RuntimeError:\n    log.exception('game ABC234: failed, {TOKEN_PARAM}=s3cr-et_x')\n"
              "logging.getLogger('uvicorn.error').info('the server says')\n")
    done = subprocess.run([sys.executable, "-c", script], capture_output=True, text=True, timeout=START_TIMEOUT_S,
                          env={**os.environ, "NO_COLOR": "1"})
    assert done.returncode == 0, done.stderr
    lines = done.stderr.splitlines()
    told = next(line for line in lines if "told:" in line)
    failed = next(line for line in lines if "game ABC234" in line)
    server_line = next(line for line in lines if "the server says" in line)
    prefix = server_line[:server_line.index("the server says")]  # how the server's own INFO lines begin
    assert told == f"{prefix}told: {SOCKET_PATH}?{HIDDEN}"
    assert failed.startswith("ERROR") and "RuntimeError: a fault" in done.stderr
    assert "s3cr-et_x" not in done.stderr + done.stdout


def test_entry_point_gives_the_server_the_configs_limits(monkeypatch, tmp_path):
    """What ``python -m armada.web`` asks of uvicorn; the message limit there stops a huge message being read
    at all (the app's own check comes after the read)."""
    asked: list[dict] = []
    monkeypatch.setattr(entry_point.uvicorn, "run", lambda app, **kw: asked.append({"app": app, **kw}))
    monkeypatch.setenv(DATA_DIR_ENV, str(tmp_path / "data"))
    cfg = load_web_config()
    entry_point.main([])
    entry_point.main(["--port", "0"])
    for call in asked:
        assert call["ws_max_size"] == cfg.max_message_bytes
        assert call["workers"] == 1 and call["proxy_headers"] is False
        assert call["host"] == cfg.host and call["log_config"] == log_config()
    assert [call["port"] for call in asked] == [cfg.port, 0]


def test_entry_point_starts(tmp_path):
    env = {**os.environ, DATA_DIR_ENV: str(tmp_path / "data")}
    server = subprocess.Popen([sys.executable, "-m", "armada.web", "--port", "0"], env=env, text=True,
                              stdout=subprocess.PIPE, stderr=subprocess.STDOUT)  # both logs, as one
    lines: list[str] = []
    addresses: list[str] = []
    settled = threading.Event()  # it says it is running, or it has ended

    def read() -> None:
        for line in server.stdout:
            lines.append(line)
            found = STARTED.search(line)
            if found:
                addresses.append(found.group(1))
                settled.set()
        settled.set()  # its output ended: it has stopped

    reader = threading.Thread(target=read, daemon=True)
    reader.start()
    stopped: int | None = None
    try:
        assert settled.wait(START_TIMEOUT_S), "it did not start in time:\n" + "".join(lines)
        assert addresses, "it stopped before it was running:\n" + "".join(lines)
        address = addresses[0]
        assert not address.endswith(":0")  # it took a free port
        cfg = load_web_config()
        assert address.startswith(f"http://{cfg.host}:")
        with httpx2.Client(base_url=address, trust_env=False) as client:
            assert client.get("/api/options").json()["default_ruleset"] == cfg.default_ruleset
            made = client.post("/api/lobbies", json={"name": "Carter", "settings": settings(cfg)})
            assert made.status_code == 201
            seat = made.json()
        socket_address = address.replace("http", "ws", 1)
        with connect(socket_address + ws_url(seat), proxy=None) as ws:
            assert json.loads(ws.recv(START_TIMEOUT_S))["lobby"]["passcode"] == seat["passcode"]
            ws.send("x" * (cfg.max_message_bytes + 1))  # the server itself refuses a message this large
            with pytest.raises(ConnectionClosed) as closed:
                ws.recv(START_TIMEOUT_S)
            assert closed.value.rcvd.code == WS_MESSAGE_TOO_BIG
        spelled = f"%{ord(TOKEN_PARAM[0]):02x}{TOKEN_PARAM[1:]}"  # the key written another way: the same seat
        with connect(f"{socket_address}{SOCKET_PATH}?passcode={seat['passcode']}&{spelled}={seat['token']}",
                     proxy=None) as ws:
            assert json.loads(ws.recv(START_TIMEOUT_S))["type"] == "lobby"
    finally:  # nothing here raises: a failure above is the one that is reported
        server.terminate()
        try:
            stopped = server.wait(STOP_TIMEOUT_S)
        except subprocess.TimeoutExpired:
            server.kill()
            server.wait()
        reader.join(STOP_TIMEOUT_S)
    assert stopped in (0, -signal.SIGTERM), f"it had to be killed, or failed ({stopped}):\n" + "".join(lines)
    assert (tmp_path / "data" / seat["passcode"]).is_dir()
    log = "".join(lines)
    assert f'"WebSocket {SOCKET_PATH}?{HIDDEN}" [accepted]' in log  # the line is there, without its query
    assert seat["token"] not in log  # a seat's secret is not written to the log
