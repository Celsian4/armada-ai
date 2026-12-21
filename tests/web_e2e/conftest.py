"""The website in a real browser: a live ``python -m armada.web`` and Chromium driven by Playwright.

Opt in with ``pytest -m e2e tests/web_e2e``; the default run leaves these out. Skipped without Python Playwright
(not a project dependency; ``pip install playwright``). Set ``ARMADA_CHROMIUM`` to a Chromium binary when the
bundled browser is not where Playwright looks for it. The front end is built once (``npm run build`` in ``web/``)
when ``armada/web/static/index.html`` is missing.

The server runs in its own process on a free port with a fresh data dir; each test gets new browser contexts
(each its own localStorage, so its own seats): ``new_seat`` makes one (``flows.Seat``).
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import threading
from collections.abc import Callable, Iterator
from pathlib import Path
from typing import Any

import pytest

from armada.web.config import DATA_DIR_ENV

REPO = Path(__file__).resolve().parents[2]
WEB = REPO / "web"
BUILT_PAGE = REPO / "armada" / "web" / "static" / "index.html"
SERVER_START_S = 60  # how long the server may take to say where it listens
SERVER_STOP_S = 10
_LISTENING = re.compile(r"Uvicorn running on (http://\S+)")


@pytest.fixture(scope="session")
def built_page() -> Path:
    """The built front end, built now if it is missing."""
    if not BUILT_PAGE.exists():
        npm = shutil.which("npm")
        if npm is None:
            pytest.skip("the front end is not built and npm is not available")
        if not (WEB / "node_modules").exists():
            subprocess.run([npm, "ci"], cwd=WEB, check=True)
        subprocess.run([npm, "run", "build"], cwd=WEB, check=True)
    return BUILT_PAGE


@pytest.fixture(scope="session")
def site(built_page: Path, tmp_path_factory: pytest.TempPathFactory) -> Iterator[str]:
    """The address of a live server (its own process, any free port, an empty data dir)."""
    env = {**os.environ, DATA_DIR_ENV: str(tmp_path_factory.mktemp("web_data")), "PYTHONWARNINGS": "ignore"}
    proc = subprocess.Popen([sys.executable, "-m", "armada.web", "--port", "0"], cwd=REPO, env=env,
                            stderr=subprocess.PIPE, stdout=subprocess.DEVNULL, text=True)
    assert proc.stderr is not None
    lines: list[str] = []
    found = threading.Event()
    address: list[str] = []

    def drain() -> None:  # keeps the pipe from filling; the lines are there for a failure's message
        assert proc.stderr is not None
        for line in proc.stderr:
            lines.append(line)
            if not found.is_set() and (m := _LISTENING.search(line)):
                address.append(m.group(1))
                found.set()
        found.set()  # the server ended before it listened

    threading.Thread(target=drain, daemon=True).start()
    if not found.wait(SERVER_START_S) or not address:
        proc.kill()
        pytest.fail("the server did not start:\n" + "".join(lines))
    yield address[0]
    proc.terminate()
    try:
        proc.wait(SERVER_STOP_S)
    except subprocess.TimeoutExpired:
        proc.kill()


@pytest.fixture(scope="session")
def browser() -> Iterator[Any]:
    sync_api = pytest.importorskip("playwright.sync_api")
    with sync_api.sync_playwright() as p:
        exe = os.environ.get("ARMADA_CHROMIUM")
        try:
            b = p.chromium.launch(executable_path=exe) if exe else p.chromium.launch()
        except Exception as e:  # noqa: BLE001 - no browser binary where Playwright looks
            pytest.skip(f"no Chromium available; set ARMADA_CHROMIUM ({type(e).__name__})")
        yield b
        b.close()


@pytest.fixture
def new_seat(browser: Any) -> Iterator[Callable[[], Any]]:
    """Make a player: a browser context of its own (its own seat tokens) with one page."""
    contexts: list[Any] = []
    seats: list[Any] = []

    from tests.web_e2e.flows import Seat  # needs Playwright, which the browser fixture has found

    def make() -> Seat:
        context = browser.new_context()
        contexts.append(context)
        seat = Seat(context.new_page())
        seats.append(seat)
        return seat

    yield make
    for context in contexts:
        context.close()
    for seat in seats:
        assert not seat.page_errors, seat.page_errors
