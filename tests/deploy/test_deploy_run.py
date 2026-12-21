"""``deploy.sh`` run for real against a copy of this repository: release folders, the switch of ``current``,
the wait for an answer, going back after a version that does not start, the question about games in play,
and old versions being deleted.

Each deploy builds a whole release (a Python environment, ``npm ci``, the pages), which takes minutes and
needs the network, so this runs only when asked for: ``ARMADA_DEPLOY_E2E=1 pytest tests/deploy/test_deploy_run.py``.
``systemctl`` is replaced by a small program (``ARMADA_DEPLOY_TEST_SYSTEMCTL``) that starts the real server
from ``current`` on a free port; nothing needs root.
"""

from __future__ import annotations

import os
import random
import shutil
import signal
import socket
import subprocess
import textwrap
import tomllib
import urllib.request
from pathlib import Path

import pytest

from armada.web.config import load_web_config
from armada.web.lobby import Settings, Stage, join, new_lobby
from armada.web.store import Store

pytestmark = pytest.mark.skipif(os.environ.get("ARMADA_DEPLOY_E2E") != "1",
                                reason="builds whole releases (minutes, network): set ARMADA_DEPLOY_E2E=1")

PROJECT = Path(__file__).resolve().parents[2]
BRANCH = "deploy-test"
KEPT = 2
QUICK_TESTS = "tests/web/test_config.py"  # a deploy runs all of tests/web; one file keeps this test's builds short
GIT = ["git", "-c", "user.name=Deploy Test", "-c", "user.email=deploy-test@example.invalid"]

SYSTEMCTL = textwrap.dedent('''\
    #!/usr/bin/env python3
    """Stands in for systemctl: "restart NAME" stops the server it started and starts the one in current,
    unless current is a version named in the file "refuse-to-start"."""
    import os, signal, subprocess, sys, time
    from pathlib import Path
    base = Path(__file__).resolve().parent
    current, pid_file, refused = base / "install" / "current", base / "server.pid", base / "refuse-to-start"
    assert sys.argv[1] == "restart", sys.argv
    def gone(pid):  # no longer running (a stopped process nobody has collected yet counts as gone)
        try:
            return Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[0] == "Z"
        except OSError:
            return True
    if pid_file.exists():
        old = int(pid_file.read_text())
        if not gone(old):
            os.kill(old, signal.SIGTERM)
        while not gone(old):  # like systemctl, start the new server only when the old one has stopped
            time.sleep(0.05)
        pid_file.unlink()
    commit = (current / ".release-commit").read_text().strip()
    if refused.exists() and commit in refused.read_text():
        sys.exit(0)
    log = open(base / "server.log", "a")
    server = subprocess.Popen([str(current / ".venv" / "bin" / "python"), "-m", "armada.web", "--config",
                               str(base / "config" / "web.toml")], cwd=current, stdout=log, stderr=log,
                              start_new_session=True)
    pid_file.write_text(str(server.pid))
''')


def _free_port() -> int:
    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        return probe.getsockname()[1]


class Server:
    """A pretend VPS in a temp folder: the "GitHub" repository, the install, data and config folders."""

    def __init__(self, base: Path) -> None:
        self.base = base
        self.work = base / "work"  # where versions are committed
        self.origin = base / "origin.git"  # what the server downloads from
        self.install = base / "install"
        self.data = base / "data"
        self.config = base / "config"
        self.site = self.config / "site.toml"
        self.port = _free_port()
        self.systemctl = base / "systemctl"

    def git(self, *args: str, cwd: Path | None = None) -> str:
        return subprocess.run([*GIT, *args], cwd=cwd or self.work, check=True, capture_output=True,
                              text=True).stdout.strip()

    def make(self) -> None:
        self.git("clone", "--quiet", str(PROJECT), str(self.work), cwd=self.base)
        self.git("checkout", "--quiet", "-B", BRANCH)
        shutil.copytree(PROJECT / "deploy", self.work / "deploy", dirs_exist_ok=True,  # the scripts as they are now
                        ignore=shutil.ignore_patterns("site.toml", "__pycache__"))
        self.git("add", "-A")
        self.git("commit", "--quiet", "--allow-empty", "-m", "the deploy scripts under test")
        self.git("clone", "--quiet", "--bare", str(self.work), str(self.origin), cwd=self.base)
        self.git("remote", "set-url", "origin", str(self.origin))
        for folder in (self.install / "releases", self.data, self.config):
            folder.mkdir(parents=True)
        self.git("clone", "--quiet", "--bare", str(self.origin), str(self.install / "repo.git"), cwd=self.base)
        self.site.write_text(textwrap.dedent(f'''\
            subdomain = "play.deploy-test.example.org"
            repo_url = "{self.origin}"
            branch = "{BRANCH}"
            install_dir = "{self.install}"
            data_dir = "{self.data}"
            config_dir = "{self.config}"
            port = {self.port}
            releases_kept = {KEPT}
            test_paths = ["{QUICK_TESTS}"]
            '''), encoding="utf-8")
        self.systemctl.write_text(SYSTEMCTL, encoding="utf-8")
        self.systemctl.chmod(0o755)

    def commit(self, path: str, text: str, append: bool = False) -> str:
        """A new version on the branch that writes ``path``; returns its commit."""
        target = self.work / path
        target.parent.mkdir(parents=True, exist_ok=True)
        with target.open("a" if append else "w", encoding="utf-8") as out:
            out.write(text)
        self.git("add", "-A")
        self.git("commit", "--quiet", "-m", f"change {path}")
        self.git("push", "--quiet", "origin", BRANCH)
        return self.git("rev-parse", "HEAD")

    def deploy(self, *options: str, answer: str = "", script: Path | None = None) -> subprocess.CompletedProcess:
        script = script or self.work / "deploy" / "deploy.sh"
        env = {**os.environ, "ARMADA_DEPLOY_TEST_SYSTEMCTL": str(self.systemctl)}
        env.pop("ARMADA_WEB_DATA", None)
        done = subprocess.run([str(script), "--site", str(self.site), *options], input=answer, env=env,
                              capture_output=True, text=True)
        with (self.base / "deploys.log").open("a", encoding="utf-8") as log:  # to read after a failure
            log.write(f"$ deploy.sh {' '.join(options)} (answer {answer!r}) -> exit {done.returncode}\n"
                      f"{done.stdout}{done.stderr}\n")
        return done

    def live(self) -> str:
        """The commit ``current`` points at."""
        return (self.install / "current" / ".release-commit").read_text().strip()

    def releases(self) -> list[str]:
        return sorted((p / ".release-commit").read_text().strip() for p in (self.install / "releases").iterdir())

    def answers(self) -> bool:
        try:
            with urllib.request.urlopen(f"http://127.0.0.1:{self.port}/api/options", timeout=5) as reply:
                return reply.status == 200
        except OSError:
            return False

    def stop(self) -> None:
        pid_file = self.base / "server.pid"
        if pid_file.exists():
            try:
                os.kill(int(pid_file.read_text()), signal.SIGTERM)
            except ProcessLookupError:
                pass


@pytest.fixture
def server(tmp_path):
    made = Server(tmp_path)
    made.make()
    yield made
    made.stop()


def _game_in_play(root: Path) -> None:
    cfg = load_web_config()
    settings = Settings(cfg.default_ruleset, cfg.points_presets[0], cfg.play_area_presets[0])
    lobby, _ = new_lobby(settings, "Carter", cfg, random.Random(1))
    join(lobby, "Sam", cfg, random.Random(1))
    lobby.stage = Stage.PLAYING
    Store(root).save_lobby(lobby, None)


def test_deploys_switch_ask_go_back_and_tidy(server):
    # The first deploy: a release folder, the pages built, this server's settings, and the site answering.
    first = server.git("rev-parse", "HEAD")
    done = server.deploy()
    assert done.returncode == 0, done.stdout + done.stderr
    assert server.live() == first and server.answers()
    current = server.install / "current"
    assert current.is_symlink() and current.resolve().parent == server.install / "releases"
    assert (current / "armada" / "web" / "static" / "index.html").is_file()
    settings = tomllib.loads((server.config / "web.toml").read_text(encoding="utf-8"))
    assert settings["trust_proxy"] is True and settings["port"] == server.port
    assert settings["public_origin"] == "https://play.deploy-test.example.org"
    assert settings["data_dir"] == str(server.data)
    deployed_script = current / "deploy" / "deploy.sh"  # what the installed command runs from here on

    # Nothing new: nothing happens.
    done = server.deploy(script=deployed_script)
    assert done.returncode == 0 and "already live" in done.stdout
    assert server.releases() == [first]

    # A version that does not touch the rules goes live without a question, even with a game in play.
    _game_in_play(server.data)
    second = server.commit("docs/deploy-test-note.txt", "a change outside the rules\n")
    done = server.deploy("--dry-run", script=deployed_script)
    assert done.returncode == 0 and "Nothing was changed" in done.stdout
    assert server.live() == first and server.releases() == [first]
    done = server.deploy(script=deployed_script)
    assert done.returncode == 0, done.stdout + done.stderr
    assert "Deploy anyway" not in done.stdout + done.stderr
    assert server.live() == second and server.answers()
    assert sorted(server.releases()) == sorted([first, second])

    # A version that changes the rules, with a game in play: the deploy asks, and "no" changes nothing.
    _game_in_play(server.data)  # the restart ended the first one, as the question warns
    third = server.commit("armada/engine/deploy_test_note.txt", "a change inside the rules folders\n")
    done = server.deploy(answer="no\n", script=deployed_script)
    assert done.returncode == 0 and "Games in play right now: 1" in done.stdout
    assert "Carter against Sam" in done.stdout and "Nothing was changed" in done.stdout
    assert server.live() == second and third not in server.releases()
    done = server.deploy(answer="", script=deployed_script)  # no answer at all is not a yes
    assert server.live() == second and third not in server.releases()
    done = server.deploy("--dry-run", script=deployed_script)
    assert "would ask" in done.stdout and server.live() == second

    # "yes", but the new version does not start: back to the version before, which answers again.
    (server.base / "refuse-to-start").write_text(third, encoding="utf-8")
    done = server.deploy(answer="yes\n", script=deployed_script)
    assert done.returncode != 0
    assert "back on the version before" in done.stdout + done.stderr
    assert server.live() == second and server.answers()
    assert third not in server.releases()

    # A version whose tests fail never goes live.
    (server.base / "refuse-to-start").unlink()
    broken = server.commit(QUICK_TESTS, "\n\ndef test_broken_on_purpose():\n    assert False\n", append=True)
    done = server.deploy(answer="yes\n", script=deployed_script)
    assert done.returncode != 0 and "NOT installed" in done.stderr
    assert server.live() == second and server.answers() and broken not in server.releases()

    # Mended: it goes live, and only the newest KEPT versions stay on disk.
    (server.work / QUICK_TESTS).write_text(
        (server.work / QUICK_TESTS).read_text(encoding="utf-8").replace("assert False", "assert True"),
        encoding="utf-8")
    mended = server.commit("docs/deploy-test-note.txt", "mended\n")
    done = server.deploy(answer="yes\n", script=deployed_script)
    assert done.returncode == 0, done.stdout + done.stderr
    assert server.live() == mended and server.answers()
    assert sorted(server.releases()) == sorted([second, mended]) and len(server.releases()) == KEPT

    # --rollback goes to the version before and it answers; the next deploy would bring the newest back.
    done = server.deploy("--rollback", script=current.resolve() / "deploy" / "deploy.sh")
    assert done.returncode == 0, done.stdout + done.stderr
    assert server.live() == second and server.answers()
