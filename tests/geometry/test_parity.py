"""Pure and compiled geometry play identical games (opt-in: ``pytest -m parity``, needs a fresh build).

The machine and Python version are printed even on a pass (capture is disabled for that line), so a run's
output shows whether it was on arm64.
"""
import json
import os
import subprocess
import sys
from pathlib import Path

import pytest

REPO = Path(__file__).resolve().parents[2]
SCRIPT = REPO / "tests" / "geometry" / "parity_games.py"
TIMEOUT = 900  # seconds: the four games take about a minute
PROBE = "import armada.geometry as g; print(g.compiled())"


def _env(pure: bool) -> dict[str, str]:
    env = {k: v for k, v in os.environ.items() if k not in ("ARMADA_PURE_GEOMETRY", "ARMADA_GEOMETRY_BUILD_DIR")}
    env["PYTHONPATH"] = os.pathsep.join(filter(None, [str(REPO), env.get("PYTHONPATH")]))
    if pure:
        env["ARMADA_PURE_GEOMETRY"] = "1"
    return env


def _run(args: list[str], pure: bool) -> str:
    return subprocess.run([sys.executable, *args], cwd=REPO, env=_env(pure), capture_output=True, text=True,
                          check=True, timeout=TIMEOUT).stdout


@pytest.mark.parity
def test_parity_pure_vs_compiled(capsys):
    if _run(["-c", PROBE], pure=False).strip() != "True":
        pytest.skip("no fresh compiled build: run python -m armada.build_fast")
    pure = json.loads(_run([str(SCRIPT)], pure=True))
    fast = json.loads(_run([str(SCRIPT)], pure=False))
    where = f"machine={fast['machine']} python={fast['python']}"
    with capsys.disabled():
        print(f"\n{where}")  # spec 5.6: the Mac check counts only on arm64
    assert pure["compiled"] is False, where
    assert fast["compiled"] is True, where
    assert pure["hash"] == fast["hash"], where
