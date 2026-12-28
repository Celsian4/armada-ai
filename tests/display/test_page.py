"""The browser page (display Tasks 7 and 8): Playwright smoke tests against a live server.

Skipped without Playwright (not a project dependency). Set ``ARMADA_CHROMIUM`` to a Chromium binary when the
bundled browser is not where Playwright looks for it.
"""

import json
import os
import threading
import urllib.request

import pytest

pytest.importorskip("playwright")
from playwright.sync_api import expect, sync_playwright  # noqa: E402

from armada.display.config import load_display_config  # noqa: E402
from armada.display.server import make_server  # noqa: E402
from armada.display.session import Session  # noqa: E402
from armada.rules.blocks import CHANGE_SPEED  # noqa: E402
from armada.seats.registry import HUMAN  # noqa: E402
from armada.view.spots import SPOT_REFUSALS  # noqa: E402
from tests.display.test_squadrons import free_spot, to_a_move  # noqa: E402

pytestmark = pytest.mark.slow

SCEN = "core_learn"
BOT = "random"
STEPS = 5


@pytest.fixture(scope="module")
def server():
    srv = make_server(load_display_config(), 0)
    thread = threading.Thread(target=srv.serve_forever)
    thread.start()
    yield srv
    srv.shutdown()
    thread.join()
    srv.server_close()


@pytest.fixture(scope="module")
def browser():
    with sync_playwright() as p:
        exe = os.environ.get("ARMADA_CHROMIUM")
        try:
            b = p.chromium.launch(executable_path=exe) if exe else p.chromium.launch()
        except Exception as e:  # noqa: BLE001 - no browser binary where Playwright looks
            pytest.skip(f"no Chromium available; set ARMADA_CHROMIUM ({type(e).__name__})")
        yield b
        b.close()


@pytest.fixture
def page(server, browser):
    pg = browser.new_page()
    errors: list[str] = []
    pg.on("pageerror", lambda e: errors.append(str(e)))
    pg.goto(f"http://127.0.0.1:{server.server_address[1]}/")
    expect(pg.locator("#cursor")).to_contain_text("/")
    yield pg
    pg.close()
    assert not errors


def _new_game(page, seats):
    page.select_option("#new-scenario", SCEN)
    for player, name in enumerate(seats):
        page.select_option(f"#seat-{player}", name)
    page.click("#new-start")
    expect(page.locator("#cursor")).to_have_text("0 / 0")


def test_page_watch_random_game(page, server):
    _new_game(page, [BOT, BOT])
    for _ in range(STEPS):
        page.click("#btn-forward")
    expect(page.locator("#cursor")).to_have_text(f"{STEPS} / {STEPS}")
    page.click("#btn-back")
    expect(page.locator("#cursor")).to_have_text(f"{STEPS - 1} / {STEPS}")
    page.click("#view-1")
    expect(page.locator("#view-1")).to_have_attribute("aria-pressed", "true")
    ships = len(server.session.game.state.ships)
    expect(page.locator("#table g[data-testid=ship]")).to_have_count(ships)


def test_page_branch_asks_inline_then_discards(page, server):
    _new_game(page, [HUMAN, HUMAN])
    options = page.locator("#decision button[data-option]")
    expect(options.first).to_be_visible()
    assert options.count() > 1
    options.nth(0).click()
    expect(page.locator("#cursor")).to_have_text("1 / 1")
    first = server.session.record().answers[0]
    page.click("#btn-back")
    expect(page.locator("#cursor")).to_have_text("0 / 1")
    # the recorded answer replays without asking
    options.nth(0).click()
    expect(page.locator("#cursor")).to_have_text("1 / 1")
    page.click("#btn-back")
    expect(page.locator("#cursor")).to_have_text("0 / 1")
    # a different answer asks first, inline
    options.nth(1).click()
    confirm = page.locator("#branch-confirm")
    expect(confirm).to_contain_text("This discards 1 later step")
    page.click("#branch-cancel")
    expect(confirm).to_have_count(0)
    expect(page.locator("#cursor")).to_have_text("0 / 1")
    options.nth(1).click()
    page.click("#branch-ok")
    expect(page.locator("#cursor")).to_have_text("1 / 1")
    assert server.session.record().answers[0] != first


def test_page_save_and_load_record(page, server, tmp_path):
    _new_game(page, [BOT, BOT])
    for _ in range(STEPS):
        page.click("#btn-forward")
    expect(page.locator("#cursor")).to_have_text(f"{STEPS} / {STEPS}")
    with page.expect_download() as got:
        page.click("#save-record")
    path = tmp_path / "game.json"
    got.value.save_as(path)
    saved = json.loads(path.read_text())
    assert len(saved["answers"]) == STEPS and saved["seats"] == [BOT, BOT]

    _new_game(page, [HUMAN, HUMAN])
    page.set_input_files("#load-file", str(path))
    expect(page.locator("#seat-0")).to_have_value(BOT)
    page.click("#load-go")
    expect(page.locator("#cursor")).to_have_text(f"{STEPS} / {STEPS}")
    assert list(server.session.seats) == [BOT, BOT]


def test_page_branch_confirm_dropped_on_navigation(page, server):
    """A pending branch confirmation belongs to its position: moving the cursor drops it."""
    _new_game(page, [HUMAN, HUMAN])
    options = page.locator("#decision button[data-option]")
    for step in (1, 2):
        options.nth(0).click()
        expect(page.locator("#cursor")).to_have_text(f"{step} / {step}")
    page.click("#btn-back")
    expect(page.locator("#cursor")).to_have_text("1 / 2")
    options.nth(1).click()
    expect(page.locator("#branch-confirm")).to_have_count(1)
    page.click("#btn-back")
    expect(page.locator("#cursor")).to_have_text("0 / 2")
    expect(page.locator("#branch-confirm")).to_have_count(0)


# ---------- moving ships by hand (Task 8) ----------

def _api(server, path, body=None):
    url = f"http://127.0.0.1:{server.server_address[1]}{path}"
    data = None if body is None else json.dumps(body).encode()
    req = urllib.request.Request(url, data, {"Content-Type": "application/json"} if data else {})
    with urllib.request.urlopen(req) as res:
        return json.loads(res.read())


def _drive_to_course(server, player=0):
    """Answer the human's decisions (fastest speed offered, else the first option) and advance the bot until
    ``player`` must choose a course; return that state."""
    while True:
        st = _api(server, "/api/state?view=all")
        sc = st["scene"]
        assert not sc["game_over"]
        p = sc["pending"]
        if p and p["type"] == "decision" and p["player"] == player:
            if p["is_course"]:
                return st
            last = len(p["options"]) - 1
            _api(server, "/api/answer", {"view": "all", "option": last if p["kind"] == CHANGE_SPEED else 0})
        else:
            _api(server, "/api/advance", {"view": "all"})


def _set_joint(page, joint, target):
    value = page.locator(f"#joint-{joint}-value")
    while int(value.inner_text()) != target:
        page.click(f"#joint-{joint}-{'plus' if int(value.inner_text()) < target else 'minus'}")


def _set_course(page, clicks, side):
    for j, c in enumerate(clicks):
        _set_joint(page, j, c)
    if side is not None:
        page.click(f"#side-{side}")
        expect(page.locator(f"#side-{side}")).to_have_attribute("aria-pressed", "true")


def _floats(points):
    return [float(v) for pair in points.split() for v in pair.split(",")]


def _human_at_course(page, server):
    _new_game(page, [HUMAN, BOT])
    st = _drive_to_course(server)
    page.reload()
    expect(page.locator("#course-panel")).to_be_visible()
    return st


def test_page_human_moves_ship(page, server):
    st = _human_at_course(page, server)
    limits, ghosts, sc = st["limits"], st["ghosts"], st["scene"]
    assert limits["speed"] >= 1
    expect(page.locator("#layer-ghosts [data-testid=ghost]")).to_have_count(len(ghosts))
    # the panel starts on an offered course, so Confirm is possible at once
    expect(page.locator("#course-confirm")).to_be_enabled()

    # beyond the speed chart is impossible: the buttons stop at -max..+max
    for j, most in enumerate(limits["max_clicks"]):
        _set_joint(page, j, most)
        expect(page.locator(f"#joint-{j}-plus")).to_be_disabled()
        _set_joint(page, j, -most)
        expect(page.locator(f"#joint-{j}-minus")).to_be_disabled()

    # a side the engine does not offer for these clicks: Confirm off, the engine's reason shown
    offered = {(tuple(g["clicks"]), g["side"]) for g in ghosts}
    clicks, side = next((c, s) for c, _ in offered for s in limits["sides"] if (c, s) not in offered)
    _set_course(page, clicks, side)
    reason = _api(server, "/api/preview", {"clicks": list(clicks), "side": side})["reason"]
    expect(page.locator("#course-reason")).to_have_text(reason)
    expect(page.locator("#course-confirm")).to_be_disabled()

    # an offered course: the tool and the engine's actual end are drawn, Confirm moves the ship there
    target = ghosts[-1]
    _set_course(page, target["clicks"], target["side"])
    expect(page.locator("#course-confirm")).to_be_enabled()
    expect(page.locator("#course-reason")).to_have_text("")
    assert page.locator("#layer-tool [data-testid=tool-rect]").count() == limits["speed"]
    actual = _floats(page.locator("#layer-tool [data-testid=tool-actual]").get_attribute("points"))
    page.click("#course-confirm")
    expect(page.locator("#cursor")).to_have_text(f"{sc['cursor'] + 1} / {sc['length'] + 1}")
    after = _api(server, "/api/state?view=all")["scene"]
    ship = next(s for s in after["ships"] if s["uid"] == limits["ship"])
    assert [v for p in ship["base"] for v in p] == pytest.approx(actual)
    # the last move stays as a trace
    expect(page.locator("#layer-trace [data-testid=trace-start]")).to_have_count(1)
    expect(page.locator("#layer-trace [data-testid=trace-planned]")).to_have_count(1)


def test_page_hover_ghost_previews_and_course_branch_asks(page, server):
    st = _human_at_course(page, server)
    ghosts, sc = st["ghosts"], st["scene"]
    # hovering a ghost draws that course's tool
    page.locator("#layer-ghosts [data-testid=ghost]").last.dispatch_event("mouseenter")
    expect(page.locator("#layer-tool [data-testid=tool-rect]")).to_have_count(st["limits"]["speed"])
    page.locator("#layer-ghosts [data-testid=ghost]").last.dispatch_event("mouseleave")
    first = ghosts[0]
    _set_course(page, first["clicks"], first["side"])
    page.click("#course-confirm")
    expect(page.locator("#cursor")).to_have_text(f"{sc['cursor'] + 1} / {sc['cursor'] + 1}")
    page.click("#btn-back")
    expect(page.locator("#cursor")).to_have_text(f"{sc['cursor']} / {sc['cursor'] + 1}")
    # a different course inside the timeline asks inline before discarding
    other = ghosts[-1]
    _set_course(page, other["clicks"], other["side"])
    expect(page.locator("#course-confirm")).to_be_enabled()
    page.click("#course-confirm")
    expect(page.locator("#branch-confirm")).to_contain_text("This discards 1 later step")
    page.click("#branch-ok")
    expect(page.locator("#cursor")).to_have_text(f"{sc['cursor'] + 1} / {sc['cursor'] + 1}")
    assert server.session.record().answers[-1] == ("course", tuple(other["clicks"]), other["side"])


def test_banner_says_whose_turn_and_help_toggles(page, server):
    banner = page.locator("#banner")
    help_panel = page.locator("#help")
    expect(help_panel).to_be_visible()  # first load
    page.click("#help-close")
    expect(help_panel).to_be_hidden()
    page.click("#help-toggle")
    expect(help_panel).to_be_visible()
    page.click("#help-toggle")
    expect(help_panel).to_be_hidden()

    _new_game(page, [HUMAN, BOT])
    expect(banner).to_have_text("Your turn (P0): choose in the Decision box below")
    expect(page.locator("#decision")).to_have_class("panel your-turn")

    _new_game(page, [BOT, BOT])
    expect(banner).to_contain_text("Bot's turn (P0, random): press > to step or Play to run")
    expect(page.locator("#decision")).not_to_have_class("panel your-turn")
    page.click("#btn-forward")
    page.click("#btn-back")
    expect(banner).to_contain_text("Replaying step 0 of 1: press > to continue")


def test_layout_holds_after_help_is_dismissed(page):
    page.set_viewport_size({"width": 1400, "height": 900})
    page.click("#help-close")
    expect(page.locator("#help")).to_be_hidden()
    viewport_h = page.viewport_size["height"]
    table = page.locator("#table").bounding_box()
    bar = page.locator("#bar").bounding_box()
    assert table["height"] > viewport_h / 2
    assert bar["y"] + bar["height"] >= viewport_h - 1


def _styled(server, base):
    """Two distinct non-default style names of ``base``, read from the options the page gets."""
    return [name for name, _ in _api(server, "/api/options")["styles"][base]]


def test_page_style_select_follows_seat_and_starts_styled_game(page, server):
    styles = _styled(server, "beginner")
    other = next(s for s in styles if s != "neutral")
    page.select_option("#seat-0", "random")
    expect(page.locator("#style-0")).to_be_disabled()
    page.select_option("#seat-0", "beginner")
    expect(page.locator("#style-0")).to_be_enabled()
    assert page.locator("#style-0 option").evaluate_all("o => o.map(x => x.value)") == styles
    expect(page.locator("#style-0")).to_have_value("neutral")
    page.select_option("#style-0", other)
    page.select_option("#seat-1", BOT)
    page.click("#new-start")
    expect(page.locator("#cursor")).to_have_text("0 / 0")
    expect(page.locator("body")).to_contain_text(f"beginner@{other}")
    assert list(server.session.seats) == [f"beginner@{other}", BOT]
    page.select_option("#seat-0", "random")  # switching seat resets the style select
    expect(page.locator("#style-0")).to_be_disabled()
    page.select_option("#seat-0", "beginner")
    expect(page.locator("#style-0")).to_have_value("neutral")


def test_page_load_record_splits_styles_and_warns_on_unknown(page, server, tmp_path):
    other = next(s for s in _styled(server, "beginner") if s != "neutral")
    _new_game(page, [BOT, BOT])
    record = _api(server, "/api/record")

    def load(seat):
        path = tmp_path / f"{seat}.json"
        path.write_text(json.dumps({**record, "seats": [seat, BOT]}))
        page.set_input_files("#load-file", str(path))

    load(f"beginner@{other}")
    expect(page.locator("#seat-0")).to_have_value("beginner")
    expect(page.locator("#style-0")).to_have_value(other)
    page.click("#load-go")
    expect(page.locator("#seat-pickers")).to_be_visible()
    page.wait_for_function("() => document.body.textContent.includes('P0: beginner@')")
    assert list(server.session.seats) == [f"beginner@{other}", BOT]

    load("beginner@unknown")
    expect(page.locator("#seat-0")).to_have_value("beginner")
    expect(page.locator("#style-0")).to_have_value("neutral")
    expect(page.locator("#status")).to_contain_text("unknown")


# ---------- squadrons ----------

def _at_a_squadron_move(page, server):
    """The page at a human's squadron move, in a game of the scenario with squadrons."""
    s = server.session = Session.new("amg-1.6.0", "core_squadrons", 1, (HUMAN, HUMAN), load_display_config())
    decision = to_a_move(s)
    page.goto(page.url)
    expect(page.locator("#spot-form")).to_be_visible()
    return s, decision


def test_page_draws_and_lists_squadrons(page, server):
    s, decision = _at_a_squadron_move(page, server)
    squadrons = s.game.state.squadrons
    expect(page.locator("#layer-squadrons g.squadron")).to_have_count(len(squadrons))
    drawn = page.locator("#layer-squadrons circle.base").evaluate_all(
        "all => all.map(c => ['cx', 'cy'].map(a => Number(c.getAttribute(a))))")
    assert drawn == [list(q.centre) for q in squadrons]
    listed = page.locator("#squadrons .ship-card")
    expect(listed).to_have_count(len(squadrons))
    uid = dict(decision.context)["squadron"]
    row = [q.uid for q in squadrons].index(uid)
    expect(listed.nth(row)).to_contain_text(f"Squadron {row + 1} #{uid} · P{decision.player}")
    expect(listed.first).to_contain_text("hull 3 of 3")
    page.locator("#decision button[data-option]").first.hover()
    expect(page.locator(f"#layer-squadrons g.squadron[data-uid='{uid}']")).to_have_class("squadron highlight")


def test_page_offers_the_suggested_spots(page, server):
    s, decision = _at_a_squadron_move(page, server)
    spots = page.locator("#layer-ghosts [data-testid=spot]")
    expect(spots).to_have_count(len(decision.options))
    expect(page.locator("#decision button[data-option]")).to_have_count(len(decision.options))
    at, last = s.cursor, len(decision.options) - 1
    page.locator(f"#layer-ghosts [data-testid=spot][data-option='{last}']").click()
    expect(page.locator("#cursor")).to_have_text(f"{at + 1} / {at + 1}")
    assert s.record().answers[at] == decision.options[last].payload


def test_page_takes_a_typed_spot_or_says_why_not(page, server):
    s, _ = _at_a_squadron_move(page, server)
    at, (x, y) = s.cursor, free_spot(s)

    def put(x, y):
        page.fill("#spot-x", str(x))
        page.fill("#spot-y", str(y))
        page.click("#spot-go")

    put(-100, y)
    expect(page.locator("#status")).to_have_text(SPOT_REFUSALS["off_table"])
    assert s.length == at
    put(x, y)
    expect(page.locator("#cursor")).to_have_text(f"{at + 1} / {at + 1}")
    assert s.record().answers[at][1:] == (x, y)
    # Back at the same decision another spot asks first, as another option does.
    page.click("#btn-back")
    put(x, y)
    expect(page.locator("#branch-confirm")).to_contain_text("another spot than the recorded one")
    page.click("#branch-ok")
    expect(page.locator("#cursor")).to_have_text(f"{at + 1} / {at + 1}")


def test_page_without_squadrons_shows_none_of_it(page, server):
    _new_game(page, [HUMAN, BOT])
    expect(page.locator("#squadrons")).to_be_hidden()
    expect(page.locator("#layer-squadrons > *")).to_have_count(0)
    expect(page.locator("#spot-form")).to_have_count(0)
