"""The browser page (display Task 7): a Playwright smoke test against a live server.

Skipped without Playwright (not a project dependency). Set ``ARMADA_CHROMIUM`` to a Chromium binary when the
bundled browser is not where Playwright looks for it.
"""

import json
import os
import threading

import pytest

pytest.importorskip("playwright")
from playwright.sync_api import expect, sync_playwright  # noqa: E402

from armada.display.config import load_display_config  # noqa: E402
from armada.display.server import make_server  # noqa: E402
from armada.seats.registry import HUMAN  # noqa: E402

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
