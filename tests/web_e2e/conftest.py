"""The website in a real browser: a live ``python -m armada.web`` and Chromium driven by Playwright.

Opt in with ``pytest -m e2e tests/web_e2e``; the default run leaves these out. Skipped without Python Playwright
(not a project dependency; ``pip install playwright``). Set ``ARMADA_CHROMIUM`` to a Chromium binary when the
bundled browser is not where Playwright looks for it. Set ``ARMADA_E2E_PICTURES`` to a folder to have the game with
squadrons leave pictures of what it did there. The front end is built once (``npm run build`` in ``web/``)
when ``armada/web/static/index.html`` is missing; nothing is built and no server starts when the tests skip.

The server runs in its own process on a free port with a fresh data dir (the engine's placeholder-measurement
warnings are filtered there, nothing else); a traceback in its output fails the run. Each test gets new browser
contexts (each its own localStorage, so its own seats): ``new_seat`` makes one (``flows.Seat``). A test that needs
other settings than web.toml's starts a server of its own with ``serve`` and a copy made by ``changed_config``.
``hand.Hand`` points at the table itself, with real mouse events or a real finger's.
"""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
import threading
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from typing import Any

import pytest

from armada.web.config import DATA_DIR_ENV, DEFAULT_CONFIG

REPO = Path(__file__).resolve().parents[2]
WEB = REPO / "web"
BUILT_PAGE = REPO / "armada" / "web" / "static" / "index.html"
SERVER_START_S = 60  # how long the server may take to say where it listens
SERVER_STOP_S = 10
_LISTENING = re.compile(r"Uvicorn running on (http://\S+)")
_TRACEBACK = "Traceback"
# The server, run with only the engine's known placeholder-measurement warnings filtered (they repeat per game).
_SERVER = ("import runpy, warnings\n"
           "from armada.data.config import UnconfirmedMeasurementWarning\n"
           "warnings.filterwarnings('ignore', category=UnconfirmedMeasurementWarning)\n"
           "runpy.run_module('armada.web', run_name='__main__', alter_sys=True)\n")


def _npm(npm: str, *args: str) -> None:
    done = subprocess.run([npm, *args], cwd=WEB, capture_output=True, text=True, check=False)
    if done.returncode != 0:
        pytest.fail(f"`npm {' '.join(args)}` in {WEB} failed ({done.returncode}), so the front end could not be "
                    f"built:\n{done.stdout}{done.stderr}", pytrace=False)


@pytest.fixture(scope="session")
def built_page(browser: Any) -> Path:
    """The built front end, built now if it is missing. Asks for the browser first, so a run that skips for want
    of Playwright or Chromium builds nothing."""
    if not BUILT_PAGE.exists():
        npm = shutil.which("npm")
        if npm is None:
            pytest.skip("the front end is not built and npm is not available")
        if not (WEB / "node_modules").exists():
            _npm(npm, "ci")
        _npm(npm, "run", "build")
    return BUILT_PAGE


def changed_config(path: Path, **settings: object) -> Path:
    """Write a copy of web.toml with other values for some settings to ``path``."""
    text = DEFAULT_CONFIG.read_text(encoding="utf-8")
    for key, value in settings.items():
        text, found = re.subn(rf"(?m)^{key} = .*$", f"{key} = {value}", text)
        assert found == 1, f"web.toml has no line for {key}"
    path.write_text(text, encoding="utf-8")
    return path


@pytest.fixture(scope="session")
def site(built_page: Path, tmp_path_factory: pytest.TempPathFactory) -> Iterator[str]:
    """The address of a live server with the settings of web.toml."""
    with serve(tmp_path_factory.mktemp("web_data")) as address:
        yield address


@contextmanager
def serve(data_dir: Path, *flags: str) -> Iterator[str]:
    """Run a server (its own process, any free port) that saves to ``data_dir``; give its address."""
    env = {**os.environ, DATA_DIR_ENV: str(data_dir)}
    proc = subprocess.Popen([sys.executable, "-c", _SERVER, "--port", "0", *flags], cwd=REPO, env=env,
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

    reader = threading.Thread(target=drain, daemon=True)
    reader.start()
    if not found.wait(SERVER_START_S) or not address:
        proc.kill()
        pytest.fail("the server did not start:\n" + "".join(lines))
    try:
        yield address[0]
    finally:
        proc.terminate()
        try:
            proc.wait(SERVER_STOP_S)
        except subprocess.TimeoutExpired:
            proc.kill()
        reader.join(SERVER_STOP_S)
    output = "".join(lines)
    assert _TRACEBACK not in output, "the server logged a traceback:\n" + output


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
def new_seat(browser: Any) -> Iterator[Callable[..., Any]]:
    """Make a player: a browser context of its own (its own seat tokens; ``options`` as Playwright names them, such
    as a phone's screen) with one page."""
    contexts: list[Any] = []
    seats: list[Any] = []

    # flows needs Playwright, which the browser fixture has found
    from tests.web_e2e.flows import Seat

    def make(**options: Any) -> Seat:
        context = browser.new_context(**options)
        contexts.append(context)
        seat = Seat(context.new_page())
        seats.append(seat)
        return seat

    yield make
    for context in contexts:
        context.close()
    for seat in seats:
        assert not seat.page_errors, seat.page_errors
