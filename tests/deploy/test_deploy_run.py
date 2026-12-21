"""``deploy.sh`` run for real against a copy of this repository: release folders, the switch of ``current``,
the wait for an answer, going back after a version that does not start, the question about games in play
(before a deploy, again before the switch, and before --rollback), old versions being deleted, and nothing the
build could write reaching what root runs: no planted file or link, no process left running, no folder left
writable by anyone but root, no hard link.

Each deploy builds a whole release (a Python environment, ``npm ci``, the pages), which takes minutes and
needs the network, so this runs only when asked for: ``ARMADA_DEPLOY_E2E=1 pytest tests/deploy/test_deploy_run.py``.
The script has no test switch: programs put first on its PATH stand in for what needs root. ``systemctl``
starts the real server from ``current`` on a free port, ``runuser`` runs the command as the same user,
``chown`` does nothing, ``install`` leaves out the owner and group, and ``id -u`` says 0.

It must run as root (uid 0) all the same: the build runs in a PID namespace of its own (``unshare``, root only),
and with ``chown`` doing nothing the release is root's, as deploy.sh checks, only when root made it.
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

pytestmark = [
    pytest.mark.skipif(os.environ.get("ARMADA_DEPLOY_E2E") != "1",
                       reason="builds whole releases (minutes, network): set ARMADA_DEPLOY_E2E=1"),
    pytest.mark.skipif(os.geteuid() != 0, reason="runs deploy.sh as root does (PID namespaces, a root-owned release)"),
]
ACL_NAMES = {"system.posix_acl_access", "system.posix_acl_default"}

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
    base = Path(__file__).resolve().parent.parent  # the stand-ins live in base/bin
    current, pid_file, refused = base / "install" / "current", base / "server.pid", base / "refuse-to-start"
    with open(base / "systemctl.log", "a") as calls:
        calls.write(" ".join(sys.argv[1:]) + "\\n")
    if sys.argv[1] == "reset-failed":
        sys.exit(0)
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


# Stand-ins for the commands that need root. ``runuser`` also plays the part of a build that misbehaves, when
# the test leaves a file asking for it: a game that starts during the build, a build that tries to plant
# files where root will later write or run, one that leaves folders writable by others (and an ACL, when
# setfacl is there), or one that leaves a hard link (it runs in the release folder, as the website's user would).
SHIMS = {
    "id": '#!/bin/sh\nif [ "$*" = "-u" ]; then echo 0; else exec {id} "$@"; fi\n',
    "chown": "#!/bin/sh\nexit 0\n",
    "install": textwrap.dedent("""\
        #!/bin/bash
        args=()
        while [ $# -gt 0 ]; do
            case "$1" in -o | -g) shift ;; *) args+=("$1") ;; esac
            shift
        done
        exec {install} "${{args[@]}}"
        """),
    "runuser": textwrap.dedent("""\
        #!/bin/bash
        while [ "$1" != "--" ]; do shift; done
        shift
        base={base}
        if [[ "$*" == *"-m pytest"* ]]; then
            if [ -d "$base/game-during-build" ]; then
                cp -R "$base/game-during-build/." "$base/data/"
            fi
            if [ -f "$base/plant-during-build" ]; then
                ln -s "$base/victim" .web.toml
                echo 'echo PLANTED' >>deploy/render.py
                exec 7>>deploy/deploy.sh  # a handle kept open past the build, as a lingering process could
                (
                    # its process id as /proc numbers it (the build's own PID namespace numbers it otherwise)
                    cut -d " " -f 4 /proc/self/stat >"$base/lingering.pid"
                    until [ -f .release-commit ]; do sleep 0.1; done  # root has taken the release back
                    echo 'echo PLANTED' >&7
                    touch "$base/planted-late"
                ) </dev/null >/dev/null 2>&1 &
                exec 7>&-
            fi
            if [ -f "$base/loosen-during-build" ]; then
                chmod 777 .
                mkdir -p web/loose && chmod 2775 web/loose && touch web/loose/tool && chmod 6777 web/loose/tool
                if command -v setfacl >/dev/null; then setfacl -m u:nobody:rwx deploy; fi
            fi
            if [ -f "$base/hard-link-during-build" ]; then
                ln "$base/victim" linked-victim
            fi
        fi
        exec "$@"
        """),
}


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
        self.bin = base / "bin"  # stand-ins for systemctl and the other commands that need root
        self.tmp = base / "tmp"  # TMPDIR of the deploys: root's private copies of deploy/ go here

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
        (self.install / "build-home").mkdir()
        self.tmp.mkdir()
        self.bin.mkdir()
        for name, text in {**SHIMS, "systemctl": SYSTEMCTL}.items():
            shim = self.bin / name
            shim.write_text(text.format(id=shutil.which("id"), install=shutil.which("install"), base=self.base)
                            if name in SHIMS else text, encoding="utf-8")
            shim.chmod(0o755)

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
        env = {**os.environ, "PATH": f"{self.bin}{os.pathsep}{os.environ['PATH']}", "TMPDIR": str(self.tmp)}
        env.pop("ARMADA_WEB_DATA", None)
        done = subprocess.run([str(script), "--site", str(self.site), *options], input=answer, env=env,
                              capture_output=True, text=True)
        with (self.base / "deploys.log").open("a", encoding="utf-8") as log:  # to read after a failure
            log.write(f"$ deploy.sh {' '.join(options)} (answer {answer!r}) -> exit {done.returncode}\n"
                      f"{done.stdout}{done.stderr}\n")
        assert not list(self.tmp.glob("armada-deploy.*")), "a private copy of deploy/ was left behind"
        return done

    def restarts_reset_first(self) -> bool:
        """Every restart came right after a reset-failed (a crash-looping version cannot block it)."""
        calls = (self.base / "systemctl.log").read_text(encoding="utf-8").splitlines()
        return all(i > 0 and calls[i - 1].startswith("reset-failed") for i, call in enumerate(calls)
                   if call.startswith("restart"))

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


def _loose_paths(release: Path) -> list[str]:
    """Paths in a release that are not root's alone: another owner or group, writable by group or others
    (symbolic links aside), setuid/setgid, or with an ACL."""
    loose = []
    for path in [release, *release.rglob("*")]:
        info = path.lstat()
        if path.is_symlink():
            bad = info.st_uid != 0 or info.st_gid != 0
        else:
            bad = (info.st_uid != 0 or info.st_gid != 0 or info.st_mode & 0o6022
                   or ACL_NAMES & set(os.listxattr(path)))
        if bad:
            loose.append(str(path))
    return loose


def _alive(pid: int) -> bool:
    try:
        return Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()[0] != "Z"
    except OSError:
        return False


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
    assert server.restarts_reset_first()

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
    # A build that leaves a hard link (it could be a file of the live site's) is refused before the chown.
    (server.base / "victim").write_text("untouched\n", encoding="utf-8")
    (server.base / "hard-link-during-build").touch()
    done = server.deploy(script=deployed_script)
    (server.base / "hard-link-during-build").unlink()
    assert done.returncode != 0 and "hard link" in done.stderr and "NOT installed" in done.stderr
    assert server.live() == first and server.answers() and server.releases() == [first]
    assert (server.base / "victim").stat().st_nlink == 1
    # This build also tries to reach what root uses afterwards: a link where the settings are written, the
    # release's own deploy scripts changed (one through a handle kept open by a process left running), and
    # folders left writable by others (the release itself, a group-writable folder, a setuid file, an ACL).
    (server.base / "plant-during-build").touch()
    (server.base / "loosen-during-build").touch()
    done = server.deploy(script=deployed_script)
    (server.base / "plant-during-build").unlink()
    (server.base / "loosen-during-build").unlink()
    assert done.returncode == 0, done.stdout + done.stderr
    assert "Deploy anyway" not in done.stdout + done.stderr
    assert server.live() == second and server.answers()
    assert sorted(server.releases()) == sorted([first, second])
    assert not _alive(int((server.base / "lingering.pid").read_text()))  # ended with the build step
    assert not (server.base / "planted-late").exists()
    assert (current / "web" / "loose" / "tool").is_file()
    assert _loose_paths(current.resolve()) == []
    assert (server.base / "victim").read_text(encoding="utf-8") == "untouched\n"
    assert not (current / ".web.toml").is_symlink()
    for name in ("deploy.sh", "render.py"):
        assert (current / "deploy" / name).read_bytes() == (server.work / "deploy" / name).read_bytes(), name
    assert "PLANTED" not in done.stdout

    # A version that changes the rules while no game is in play (the restart ended the first one, as the
    # question warns), but a game starts during the build: the deploy asks before the switch.
    third = server.commit("armada/engine/deploy_test_note.txt", "a change inside the rules folders\n")
    _game_in_play(server.base / "game-during-build")
    done = server.deploy(answer="no\n", script=deployed_script)
    shutil.rmtree(server.base / "game-during-build")
    assert done.returncode == 0, done.stdout + done.stderr
    assert "No games are in play" in done.stdout and "Since this deploy began" in done.stdout
    assert "Games in play right now: 1" in done.stdout and "Nothing was changed" in done.stdout
    assert server.live() == second and third not in server.releases()

    # A version that changes the rules, with a game in play: the deploy asks, and "no" changes nothing.
    _game_in_play(server.data)
    done = server.deploy(answer="no\n", script=deployed_script)
    assert done.returncode == 0 and "Games in play right now: 1" in done.stdout
    assert "Carter against Sam" in done.stdout and "Nothing was changed" in done.stdout
    assert "Building" not in done.stdout  # asked before anything was built
    assert server.live() == second and third not in server.releases()
    done = server.deploy(answer="", script=deployed_script)  # no answer at all is not a yes
    assert done.returncode == 0 and "Nothing was changed" in done.stdout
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

    # --rollback to a version with other rules asks about games in play too: no answer, or "no", changes
    # nothing; "yes" goes to the version before and it answers. The next deploy would bring the newest back.
    _game_in_play(server.data)
    for answer in ("", "no\n"):
        done = server.deploy("--rollback", answer=answer, script=current.resolve() / "deploy" / "deploy.sh")
        assert done.returncode == 0 and "Games in play right now: 1" in done.stdout, done.stdout + done.stderr
        assert "Going back changes the game's rules" in done.stdout and "Nothing was changed" in done.stdout
        assert server.live() == mended and server.answers()
    done = server.deploy("--rollback", answer="yes\n", script=current.resolve() / "deploy" / "deploy.sh")
    assert done.returncode == 0, done.stdout + done.stderr
    assert server.live() == second and server.answers()
    assert server.restarts_reset_first()
