"""Stopping a deploy while it compiles the geometry: Ctrl-C (a signal to the whole process group, as a terminal
sends it) or a kill of the deploy itself ends it there, as in any other build step. ``deploy.sh`` runs for real in
its own namespaces against the pretend server of ``test_deploy_run.py``, but every command of the build user's is
stood in (nothing is downloaded or built), so this runs in seconds."""

from __future__ import annotations

import os
import shutil
import signal
import subprocess
import sys
import textwrap
import time
from pathlib import Path
from types import SimpleNamespace

import pytest

from tests.deploy.test_deploy_run import Server

pytestmark = pytest.mark.skipif(os.geteuid() != 0 or shutil.which("ip") is None or shutil.which("unshare") is None,
                                reason="runs deploy.sh in namespaces of its own: needs root and iproute2")
PATIENCE = 60  # seconds before a deploy that does not get there, or does not stop, fails the test

# Logs each command and succeeds, except the first whose text holds what the file "stop-at" says: that one waits
# until it is interrupted, and then exits with the status in "exit-status", or until the file "go-on" is there.
RUNUSER = textwrap.dedent('''\
    #!{python} -I
    import sys, time
    from pathlib import Path
    base = Path({base!r})
    command = " ".join(sys.argv[sys.argv.index("--") + 1:])
    with open(base / "commands.log", "a") as log:
        log.write(command.replace("\\n", " ") + "\\n")
    if (base / "stop-at").read_text() in command and not (base / "waiting").exists():
        try:
            (base / "waiting").touch()
            while not (base / "go-on").exists():
                time.sleep(0.02)
        except KeyboardInterrupt:
            sys.exit(int((base / "exit-status").read_text()))
''')


@pytest.fixture
def server(tmp_path):
    """A server with a live release and ``compile_geometry`` on."""
    made = Server(tmp_path, SimpleNamespace(service="adt-web", build="adt-bld"))
    made.make()
    with made.site.open("a", encoding="utf-8") as site:
        site.write("compile_geometry = true\n")
    shim = made.bin / "runuser"
    shim.write_text(RUNUSER.format(python=sys.executable, base=str(tmp_path)), encoding="utf-8")
    old = made.install / "releases" / "20260101-000000-old"
    old.mkdir()
    (old / ".release-commit").write_text(made.git("rev-parse", "HEAD") + "\n", encoding="utf-8")
    (made.install / "current").symlink_to(old)
    return made


def _wait_for(path: Path, deploy: subprocess.Popen) -> None:
    deadline = time.monotonic() + PATIENCE
    while not path.exists():
        assert deploy.poll() is None and time.monotonic() < deadline, "the deploy never got to the step"
        time.sleep(0.02)


@pytest.mark.parametrize(("stop_at", "sent", "exit_status"), [
    ("web,test,fast,test", signal.SIGINT, 1),  # pip catches Ctrl-C and exits like any failure
    ("-m armada.build_fast", signal.SIGINT, 130),
    ("compiled()", signal.SIGINT, 130),
    ("-m parity", signal.SIGINT, 2),  # so does pytest
    ("web,test,fast,test", signal.SIGTERM, 0),
    ("-m parity", signal.SIGTERM, 0),
])
def test_an_interrupted_compile_stops_the_deploy(server, stop_at, sent, exit_status):
    base, live = server.base, (server.install / "current").resolve()
    (base / "stop-at").write_text(stop_at, encoding="utf-8")
    (base / "exit-status").write_text(str(exit_status), encoding="utf-8")
    env = {**os.environ, "PATH": f"{server.bin}{os.pathsep}{os.environ['PATH']}", "TMPDIR": str(server.tmp)}
    deploy = subprocess.Popen([str(server.work / "deploy" / "deploy.sh"), "--site", str(server.site), "--again"],
                              env=env, stdin=subprocess.DEVNULL, stdout=subprocess.PIPE, stderr=subprocess.PIPE,
                              text=True, start_new_session=True)  # a process group of its own, as at a terminal
    try:
        _wait_for(base / "waiting", deploy)
        if sent == signal.SIGINT:
            os.killpg(deploy.pid, sent)
        else:  # a plain kill reaches the deploy alone; the step it waits for then ends by itself
            os.kill(deploy.pid, sent)
            (base / "go-on").touch()
        out, err = deploy.communicate(timeout=PATIENCE)
    finally:
        (base / "go-on").touch()  # nothing is left waiting, whatever happened
        if deploy.poll() is None:
            os.killpg(deploy.pid, signal.SIGKILL)

    assert deploy.returncode == 128 + sent, out + err
    commands = (base / "commands.log").read_text(encoding="utf-8").splitlines()
    assert stop_at in commands[-1], commands  # no later step ran, not even the removal of the build
    assert "The new version was NOT installed" in err and "not compiled" not in out, out + err
    assert (server.install / "current").resolve() == live
    assert list((server.install / "releases").iterdir()) == [live]  # the half-built release is gone
    assert not (base / "systemctl.log").exists()  # the website was not restarted
    assert not list(server.tmp.glob("armada-deploy.*"))
