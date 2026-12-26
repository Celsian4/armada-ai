"""The display's HTTP server: JSON API over one session, static page, command line (display Task 6).

Review Focus 5: malformed requests get 400/404 with {"error": ...} and the server keeps running.
"""

import http.client
import json
import threading
import urllib.error
import urllib.request

import pytest

from armada.display import __main__ as cli
from armada.display.config import load_display_config
from armada.display.moves import course_payload
from armada.display.server import make_server
from armada.display.session import Session
from armada.engine.records import GameRecord
from armada.engine.steps import Chance, Decision
from armada.geometry import compiled
from armada.rules.flow.maneuver import COURSE
from armada.rulesets.loader import list_features
from armada.seats.registry import HUMAN, seat_names, seat_styles

RS = "amg-1.6.0"
ALL_OFF = {f.name: False for f in list_features(RS)}  # what a record without switches replays as
SCEN = "core_learn"
BOTS = ["random", "random"]
HUMANS = [HUMAN, HUMAN]
BAD_VIEW = 2
BAD_OPTION = -1


@pytest.fixture(scope="module")
def config():
    return load_display_config()


@pytest.fixture
def server(config):
    srv = make_server(config, 0)
    thread = threading.Thread(target=srv.serve_forever)
    thread.start()
    yield srv
    srv.shutdown()
    thread.join()
    srv.server_close()


def call(srv, path, body=None, *, raw=None, method=None):
    """(status, parsed JSON or text) for a request to the live server."""
    url = f"http://127.0.0.1:{srv.server_address[1]}{path}"
    data = raw if raw is not None else (None if body is None else json.dumps(body).encode())
    req = urllib.request.Request(url, data=data, method=method,
                                 headers={"Content-Type": "application/json"} if data is not None else {})
    try:
        with urllib.request.urlopen(req) as r:
            status, text = r.status, r.read().decode()
    except urllib.error.HTTPError as e:
        status, text = e.code, e.read().decode()
        e.close()
    try:
        return status, json.loads(text)
    except ValueError:
        return status, text


def new(srv, seats, seed=0, view="all"):
    status, out = call(srv, "/api/new", {"scenario": SCEN, "ruleset": RS, "seed": seed, "seats": seats, "view": view})
    assert status == 200, out
    return out


def run_to_human(srv, view=0):
    """Advance until a human decision (more than one option) is waiting."""
    while True:
        _, out = call(srv, "/api/advance", {"view": view})
        if out["scene"]["waiting_for_human"]:
            return out


def test_options_report_geometry(server):
    _, opts = call(server, "/api/options")
    assert opts["geometry"] == ("compiled" if compiled() else "pure")


def test_new_advance_state_round_trip(server):
    out = new(server, BOTS)
    assert set(out) == {"scene", "ghosts", "limits"}
    assert out["scene"]["cursor"] == 0
    _, adv = call(server, "/api/advance", {"view": "all"})
    assert adv["scene"]["cursor"] == 1
    _, st = call(server, "/api/state?view=all")
    assert st["scene"]["cursor"] == 1
    assert st["scene"]["seats"] == BOTS
    _, opts = call(server, "/api/options")
    assert SCEN in opts["scenarios"] and RS in opts["rulesets"]
    assert opts["seats"] == seat_names()
    assert set(opts["styles"]) == {"beginner"}  # habit, random and human have none: their style select is greyed
    assert opts["styles"]["beginner"] == [list(c) for c in seat_styles("beginner")]
    cfg = load_display_config()
    assert opts["config"]["playback_speeds"] == list(cfg.playback_speeds)
    assert opts["config"]["follow_deciding_human"] == cfg.follow_deciding_human
    assert opts["config"]["player_colours"] == cfg.page["player_colours"]


def test_answer_by_index_and_course_by_clicks(server):
    new(server, HUMANS)
    out = run_to_human(server)
    session: Session = server.session
    # answer the first human decision by option index
    p = session.game.current()
    before = session.cursor
    status, out = call(server, "/api/answer", {"view": p.player, "option": 0})
    assert status == 200 and out["scene"]["cursor"] == before + 1
    # play on until a course is pending, then answer it by clicks from a ghost
    while True:
        p = session.game.current()
        if isinstance(p, Decision) and p.kind == COURSE and len(p.options) > 1:
            break
        if session.waiting_for_human():
            status, _ = call(server, "/api/answer", {"view": p.player, "option": 0})
            assert status == 200
        else:
            session.advance()
    _, st = call(server, f"/api/state?view={p.player}")
    assert st["ghosts"] and st["limits"] is not None
    ghost = st["ghosts"][-1]
    _, pv = call(server, "/api/preview", {"clicks": ghost["clicks"], "side": ghost["side"]})
    assert pv["legal"] and pv["option_index"] == ghost["option_index"]
    before = session.cursor
    status, out = call(server, "/api/course", {"view": p.player, "clicks": ghost["clicks"], "side": ghost["side"]})
    assert status == 200 and out["scene"]["cursor"] == before + 1
    assert session.cursor == before + 1


def test_seek_and_record_load(server):
    new(server, BOTS, seed=1)
    for _ in range(6):
        call(server, "/api/advance", {"view": "all"})
    _, back = call(server, "/api/seek", {"view": "all", "to": 2})
    assert back["scene"]["cursor"] == 2 and back["scene"]["length"] == 6
    status, rec = call(server, "/api/record")
    assert status == 200 and len(rec["answers"]) == 6
    assert GameRecord.from_json(json.dumps(rec)).seed == 1
    new(server, BOTS, seed=2)
    status, out = call(server, "/api/load", {"record": rec, "seats": HUMANS, "view": "all"})
    assert status == 200
    assert out["scene"]["length"] == 6 and out["scene"]["cursor"] == 6
    assert out["scene"]["seats"] == HUMANS


def test_static_index_served(server):
    status, text = call(server, "/")
    assert status == 200 and "<title>Armada display</title>" in text
    status, text = call(server, "/static/index.html")
    assert status == 200 and "Armada display" in text
    assert call(server, "/static/missing.js")[0] == 404
    assert call(server, "/static/..%2Fconfig.py")[0] == 404
    assert call(server, "/static/../config.py")[0] == 404


def test_bad_requests_return_errors(server):
    new(server, BOTS)
    status, out = call(server, "/api/nope")
    assert status == 404 and "error" in out
    status, out = call(server, "/api/advance", raw=b"not json")
    assert status == 400 and "error" in out
    status, out = call(server, "/api/advance", {"view": BAD_VIEW})
    assert status == 400 and "error" in out
    assert call(server, f"/api/state?view={BAD_VIEW}")[0] == 400
    status, out = call(server, "/api/new", {"scenario": "no_such", "ruleset": RS, "seed": 0, "seats": BOTS, "view": "all"})
    assert status == 400 and "error" in out
    new(server, HUMANS)
    run_to_human(server)
    for option in (BAD_OPTION, 10**6, "x", None, 1.5, True):
        status, out = call(server, "/api/answer", {"view": 0, "option": option})
        assert status == 400 and "error" in out, option
    status, out = call(server, "/api/course", {"view": 0, "clicks": [99], "side": "left"})
    assert status == 400 and "error" in out
    status, out = call(server, "/api/seek", {"view": "all", "to": "x"})
    assert status == 400
    status, _ = call(server, "/api/state?view=all")
    assert status == 200


def test_missing_view_is_400(server):
    new(server, BOTS)
    assert call(server, "/api/state")[0] == 400
    status, out = call(server, "/api/advance", {})
    assert status == 400 and "error" in out
    assert call(server, "/api/state?view=all")[0] == 200


@pytest.mark.parametrize("length", ["-1", "abc"])
def test_bad_content_length_is_400(server, length):
    conn = http.client.HTTPConnection("127.0.0.1", server.server_address[1])
    conn.putrequest("POST", "/api/advance")
    conn.putheader("Content-Type", "application/json")
    conn.putheader("Content-Length", length)
    conn.endheaders()
    r = conn.getresponse()
    assert r.status == 400 and "error" in json.loads(r.read())
    conn.close()
    assert call(server, "/api/state?view=all")[0] == 200


def test_main_no_browser_starts_and_stops(capsys, monkeypatch):
    started = threading.Event()
    holder = {}
    real = cli.serve

    def spy(srv):
        holder["srv"] = srv
        started.set()
        real(srv)

    monkeypatch.setattr(cli, "serve", spy)
    result = {}
    t = threading.Thread(target=lambda: result.update(code=cli.main(["--no-browser", "--port", "0"])))
    t.start()
    assert started.wait(timeout=60)
    status, st = call(holder["srv"], "/api/state?view=all")
    assert status == 200
    holder["srv"].shutdown()
    t.join(timeout=60)
    assert not t.is_alive() and result["code"] == 0
    assert "http://127.0.0.1:" in capsys.readouterr().out


def test_load_rejects_unknown_seat_and_bad_ruleset(server):
    new(server, BOTS, seed=1)
    _, rec = call(server, "/api/record")
    status, out = call(server, "/api/load", {"record": rec, "seats": ["nope", "random"], "view": "all"})
    assert status == 400 and "nope" in out["error"]
    bad = {**rec, "ruleset_ref": "no-such-ruleset"}
    status, out = call(server, "/api/load", {"record": bad, "view": "all"})
    assert status == 400 and "error" in out
    status, out = call(server, "/api/new", {"scenario": SCEN, "ruleset": "no-such-ruleset", "seed": 0,
                                            "seats": BOTS, "view": "all"})
    assert status == 400 and "error" in out


def test_main_unknown_scenario_is_a_clean_error(capsys):
    assert cli.main(["--scenario", "nope", "--no-browser"]) != 0
    err = capsys.readouterr().err
    assert err.startswith("armada.display:") and "Traceback" not in err


@pytest.mark.parametrize("content_type", ["text/plain", "application/x-www-form-urlencoded", None])
def test_post_requires_json_content_type(server, content_type):
    conn = http.client.HTTPConnection("127.0.0.1", server.server_address[1])
    headers = {} if content_type is None else {"Content-Type": content_type}
    conn.request("POST", "/api/advance", body=b'{"view": "all"}', headers=headers)
    r = conn.getresponse()
    assert r.status in (400, 415) and "error" in json.loads(r.read())
    conn.close()


def test_post_accepts_json_with_charset(server):
    conn = http.client.HTTPConnection("127.0.0.1", server.server_address[1])
    conn.request("POST", "/api/advance", body=b'{"view": "all"}',
                 headers={"Content-Type": "application/json; charset=utf-8"})
    r = conn.getresponse()
    assert r.status == 200
    r.read()
    conn.close()


@pytest.mark.parametrize("host", ["evil.example", "evil.example:{port}", "127.0.0.1:1", "localhost"])
def test_foreign_host_header_is_rejected(server, host):
    port = server.server_address[1]
    conn = http.client.HTTPConnection("127.0.0.1", port)
    conn.putrequest("GET", "/api/state?view=all", skip_host=True)
    conn.putheader("Host", host.format(port=port))
    conn.endheaders()
    r = conn.getresponse()
    assert r.status in (400, 403) and "error" in json.loads(r.read())
    conn.close()


def test_localhost_host_header_is_accepted(server):
    port = server.server_address[1]
    conn = http.client.HTTPConnection("127.0.0.1", port)
    conn.putrequest("GET", "/api/state?view=all", skip_host=True)
    conn.putheader("Host", f"localhost:{port}")
    conn.endheaders()
    r = conn.getresponse()
    assert r.status == 200
    r.read()
    conn.close()


def test_main_prints_one_placeholder_note_not_warning_lines():
    import subprocess
    import sys

    proc = subprocess.Popen([sys.executable, "-m", "armada.display", "--no-browser", "--port", "0"],
                            stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
    try:
        first = proc.stdout.readline() + proc.stdout.readline()
    finally:
        proc.terminate()
        _, err = proc.communicate(timeout=60)
    assert first.count("measurements are placeholders (confirmed = false)") == 1
    assert first.index("note:") < first.index("http://127.0.0.1:")
    assert "UnconfirmedMeasurementWarning" not in first + err


def test_styled_seats_are_accepted_and_bad_styles_rejected(server):
    style = seat_styles("beginner")[0][0]
    out = new(server, [f"beginner@{style}", "random"], seed=1)
    assert out["scene"]["seats"] == [f"beginner@{style}", "random"]
    for bad in ("beginner@nope", "random@x", "beginner@"):
        status, out = call(server, "/api/new", {"scenario": SCEN, "ruleset": RS, "seed": 0,
                                                "seats": [bad, "random"], "view": "all"})
        assert status == 400 and "error" in out
    _, rec = call(server, "/api/record")
    status, out = call(server, "/api/load", {"record": rec, "seats": ["beginner@nope", "random"], "view": "all"})
    assert status == 400 and "nope" in out["error"]


def test_new_game_with_features(server):
    status, out = call(server, "/api/new", {"scenario": SCEN, "ruleset": RS, "seed": 0, "seats": BOTS,
                                            "view": "all", "features": {"damage_effects": False}})
    assert status == 200, out
    _, rec = call(server, "/api/record")
    assert rec["features"] == {**{f.name: f.default for f in list_features(RS)}, "damage_effects": False}


def test_new_game_rejects_bad_features(server):
    for features in ({"no_such_feature": True}, {"damage_effects": "yes"}, ["damage_effects"]):
        status, out = call(server, "/api/new", {"scenario": SCEN, "ruleset": RS, "seed": 0, "seats": BOTS,
                                                "view": "all", "features": features})
        assert status == 400 and "error" in out


def test_page_lists_feature_checkboxes(server):
    _, opts = call(server, "/api/options")
    listed = {f["name"]: f for f in opts["features"][RS]}
    assert listed["damage_effects"]["title"] == "Damage card effects"
    assert listed["damage_effects"]["default"] is True
    _, page = call(server, "/static/app.js")
    assert "feature-boxes" in page


def _feature_off_record(config):
    s = Session.new(RS, SCEN, 1, BOTS, config, features=ALL_OFF)
    for _ in range(20):
        assert s.advance()
    return s.record()


def test_load_route_opens_a_feature_off_and_a_legacy_record(server, config):
    rec = json.loads(_feature_off_record(config).to_json())
    for body in (rec, {k: v for k, v in rec.items() if k != "features"}):
        status, out = call(server, "/api/load", {"record": body, "view": "all"})
        assert status == 200, out
        assert out["scene"]["length"] == len(rec["answers"])


def test_main_record_opens_a_feature_off_record(tmp_path, config, monkeypatch):
    path = tmp_path / "off.json"
    path.write_text(_feature_off_record(config).to_json())
    opened = {}

    def stop(srv):
        opened["features"] = srv.session.record().features

    monkeypatch.setattr(cli, "serve", stop)
    assert cli.main(["--record", str(path), "--no-browser", "--port", "0"]) == 0
    assert dict(opened["features"]) == ALL_OFF


@pytest.mark.parametrize("flag", ["--with", "--without"])
def test_main_refuses_feature_flags_with_record(tmp_path, config, capsys, flag):
    path = tmp_path / "off.json"
    path.write_text(_feature_off_record(config).to_json())
    with pytest.raises(SystemExit) as e:
        cli.main(["--record", str(path), flag, "damage_effects", "--no-browser", "--port", "0"])
    assert e.value.code == 2
    assert "--record" in capsys.readouterr().err
