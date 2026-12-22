"""``deploy.sh`` run for real against a copy of this repository: release folders, the switch of ``current``,
the wait for an answer, going back after a version that does not start, the question about games in play
(before a deploy, again before the switch, and before --rollback), old versions being deleted, and nothing the
build could write reaching what root runs: no planted file or link, no process left running, no folder left
writable by anyone but root, no hard link.

Each deploy builds a whole release (a Python environment, ``npm ci``, the pages), which takes minutes and
needs the network, so this runs only when asked for: ``ARMADA_DEPLOY_E2E=1 pytest tests/deploy/test_deploy_run.py``.
The script has no test switch: programs put first on its PATH stand in for what needs root.

Two runs. The long one (every step above) uses stand-ins: ``systemctl`` starts the real server from ``current``
on a free port, ``runuser`` runs the command as the same user (root, so the stand-in can also play a build that
misbehaves), ``chown`` does nothing, ``install`` leaves out the owner and group, and ``id -u`` says 0. The short
one has only ``systemctl`` stood in (it starts the server as the website's user): one deploy with real users,
a real build user, real ``runuser`` and ``chown``, and a process of the build user's started outside the deploy
(as cron could) that holds a file of the release open.

Both make two real users (``useradd``) for the website and the build, and must run as root: the build runs in
PID and mount namespaces of its own (``unshare``, root only), and the release must end up root's.
"""

from __future__ import annotations

import grp
import json
import os
import random
import shutil
import signal
import socket
import subprocess
import tempfile
import textwrap
import pwd
import tomllib
import urllib.request
import uuid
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
LINGERING = "armada-deploy-test-lingering"  # in the command line of a process the build leaves running
OUTSIDE = "armada-deploy-test-outside"  # in that of the build user's process started outside the deploy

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
    user = base / "server-user"  # when there: the server runs as that user, as the service would
    as_user = (["setpriv", f"--reuid={user.read_text()}", f"--regid={user.read_text()}", "--init-groups", "--"]
               if user.exists() else [])
    log = open(base / "server.log", "a")
    server = subprocess.Popen([*as_user, str(current / ".venv" / "bin" / "python"), "-m", "armada.web", "--config",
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
        given=("$@")
        while [ "$1" != "--" ]; do shift; done
        shift
        if [ "$1" = kill ]; then  # the deploy's kill(-1) as the build user: as root it would end everything
            exec {runuser} "${{given[@]}}"
        fi
        base={base}
        if [[ "$*" == *"-m pytest"* ]]; then
            if [ -d "$base/game-during-build" ]; then
                cp -R "$base/game-during-build/." "$base/data/"
            fi
            if [ -f "$base/plant-during-build" ]; then
                ln -s "$base/victim" .web.toml
                echo 'echo PLANTED' >>deploy/render.py
                exec 7>>deploy/deploy.sh  # a handle kept open past the build, as a lingering process could
                # (it waits until root has taken the release back; its command line names it, to be found later)
                bash -c 'touch "$1/lingering-started"; until [ -f .release-commit ]; do sleep 0.1; done
                         echo "echo PLANTED" >&7; touch "$1/planted-late"' {lingering} "$base" \
                    </dev/null >/dev/null 2>&1 &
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


class Users:
    """The website's user and the build user, made for one test and removed after it."""

    def __init__(self) -> None:
        tag = uuid.uuid4().hex[:8]
        self.service, self.build = f"adt-web-{tag}", f"adt-bld-{tag}"
        for name in (self.service, self.build):
            subprocess.run(["useradd", "--system", "--user-group", "--no-create-home", "--shell", "/usr/sbin/nologin",
                            name], check=True)

    def uid(self, name: str) -> int:
        return pwd.getpwnam(name).pw_uid

    def remove(self) -> None:
        for name in (self.service, self.build):
            subprocess.run(["pkill", "-KILL", "-u", name])
            subprocess.run(["userdel", name], check=True)


@pytest.fixture
def users():
    made = Users()
    yield made
    made.remove()


class Server:
    """A pretend VPS in a temp folder: the "GitHub" repository, the install, data and config folders. With
    ``real_users`` only systemctl is stood in, and the folders belong to whom install.sh gives them."""

    def __init__(self, base: Path, users: Users, real_users: bool = False) -> None:
        self.base = base
        self.users = users
        self.real_users = real_users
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
        self.build_home = self.install / "build-home"
        self.build_home.mkdir()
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
            service_user = "{self.users.service}"
            build_user = "{self.users.build}"
            '''), encoding="utf-8")
        self.tmp.mkdir()
        self.bin.mkdir()
        shims = {"systemctl": SYSTEMCTL} if self.real_users else {**SHIMS, "systemctl": SYSTEMCTL}
        for name, text in shims.items():
            shim = self.bin / name
            shim.write_text(text.format(id=shutil.which("id"), install=shutil.which("install"), base=self.base,
                                        runuser=shutil.which("runuser"), lingering=LINGERING)
                            if name in SHIMS else text, encoding="utf-8")
            shim.chmod(0o755)
        if self.real_users:  # as install.sh makes them
            shutil.chown(self.build_home, self.users.build, self.users.build)
            self.build_home.chmod(0o700)
            shutil.chown(self.data, self.users.service, self.users.service)
            self.data.chmod(0o700)
            shutil.chown(self.config, "root", self.users.service)
            self.config.chmod(0o750)
            (self.base / "server-user").write_text(self.users.service, encoding="utf-8")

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
        if self.real_users:
            env = self._readable_by_others(env)
        done = subprocess.run([str(script), "--site", str(self.site), *options], input=answer, env=env,
                              capture_output=True, text=True)
        with (self.base / "deploys.log").open("a", encoding="utf-8") as log:  # to read after a failure
            log.write(f"$ deploy.sh {' '.join(options)} (answer {answer!r}) -> exit {done.returncode}\n"
                      f"{done.stdout}{done.stderr}\n")
        assert not list(self.tmp.glob("armada-deploy.*")), "a private copy of deploy/ was left behind"
        return done

    def _readable_by_others(self, env: dict[str, str]) -> dict[str, str]:
        """This machine's settings may name files in root's home (a proxy's certificates, say), which the build
        user cannot open: a copy it can read replaces each such file, and a setting naming anything else there
        is left out. (A server's root has no such settings: sudo starts the deploy with a clean environment.)"""
        copies = self.base / "env-files"
        copies.mkdir(exist_ok=True)
        root_home = Path(pwd.getpwuid(0).pw_dir)
        kept = {}
        for name, value in env.items():
            path = Path(value)
            if name == "PATH" or not path.is_absolute() or not path.is_relative_to(root_home):
                kept[name] = value
            elif path.is_file():
                copy = copies / name
                shutil.copyfile(path, copy)
                copy.chmod(0o644)
                kept[name] = str(copy)
        return kept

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
def server(tmp_path, users):
    made = Server(tmp_path, users)
    made.make()
    yield made
    made.stop()


@pytest.fixture
def real_server(users):
    # Not in tmp_path: pytest keeps that under a folder only root can open, and the two users need to reach theirs.
    base = Path(tempfile.mkdtemp(prefix="armada-deploy-e2e-"))
    base.chmod(0o755)
    made = Server(base, users, real_users=True)
    made.make()
    yield made
    made.stop()
    shutil.rmtree(base)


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


def _stat(pid: int) -> list[str]:
    """Fields 3 on of /proc/<pid>/stat (the state is the first; the start time, field 22, is index 19)."""
    return Path(f"/proc/{pid}/stat").read_text().rsplit(")", 1)[1].split()


def _alive(pid: int, started: str) -> bool:
    """Still running: the same process (same start time, so not a new one given the same id) and no zombie."""
    try:
        fields = _stat(pid)
    except OSError:
        return False
    return fields[19] == started and fields[0] != "Z"


def _running_with(marker: str) -> list[int]:
    """The processes (as this machine numbers them) whose command line holds ``marker``, zombies aside."""
    found = []
    for entry in Path("/proc").iterdir():
        try:
            if entry.name.isdigit() and marker.encode() in (entry / "cmdline").read_bytes() \
                    and _stat(int(entry.name))[0] != "Z":
                found.append(int(entry.name))
        except OSError:
            continue
    return found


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
    assert (server.base / "lingering-started").exists()
    assert _running_with(LINGERING) == []  # ended with the build step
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


# Run by the build as part of the website's tests: what can the build user see and open?
PROBE = textwrap.dedent('''\


    def test_deploy_probe_what_the_build_can_reach():
        import json, os
        from pathlib import Path
        import socket
        seen = {{"uid": os.getuid(), "init": Path("/proc/1/comm").read_text().strip(), "commands": []}}
        try:  # a service on this machine's loopback, as the live site, Caddy or sshd are
            socket.create_connection(("127.0.0.1", {host_port}), timeout=2).close()
            seen["host_service"] = "reached"
        except OSError:
            seen["host_service"] = "unreachable"
        for name, folder in (("data", {data!r}), ("config", {config!r})):
            try:
                os.listdir(folder)
                seen[name] = "open"
            except PermissionError:
                seen[name] = "refused"
        for entry in Path("/proc").iterdir():
            try:
                if entry.name.isdigit():
                    seen["commands"].append((entry / "cmdline").read_bytes().decode(errors="replace"))
            except OSError:
                pass
        Path({out!r}).write_text(json.dumps(seen))
''')

# Started as the build user outside any deploy, as a cron job could be: it waits for a release it may write,
# keeps a file of it open, and writes through that once root has taken the release back.
OUTSIDE_SCRIPT = textwrap.dedent('''\
    while :; do
        for release in "$1"/*/; do
            if [ -w "$release/README.md" ]; then exec 7>>"$release/README.md"; break 2; fi
        done
        sleep 0.1
    done
    touch "$2/outside-holds-a-file"
    until [ -f "$release/.release-commit" ]; do sleep 0.1; done
    echo PLANTED >&7
    touch "$2/planted-late"
''')


def test_a_real_build_user_cannot_reach_the_site_and_nothing_of_it_outlives_the_build(real_server):
    server, users = real_server, real_server.users
    probe = server.base / "probe"
    probe.mkdir()
    probe.chmod(0o777)  # where the build user's probe and process report
    host_service = socket.create_server(("127.0.0.1", 0))
    server.commit(QUICK_TESTS, PROBE.format(data=str(server.data), config=str(server.config),
                                            host_port=host_service.getsockname()[1],
                                            out=str(probe / "seen.json")), append=True)
    outside = subprocess.Popen(["setpriv", f"--reuid={users.build}", f"--regid={users.build}", "--init-groups",
                                "bash", "-c", OUTSIDE_SCRIPT, OUTSIDE, str(server.install / "releases"), str(probe)],
                               stdin=subprocess.DEVNULL, start_new_session=True)
    try:
        started = _stat(outside.pid)[19]
        done = server.deploy()
        assert done.returncode == 0, done.stdout + done.stderr
        assert server.answers()
        current = server.install / "current"

        # The build ran as the build user, in namespaces of its own: none of the website's files, no other process.
        seen = json.loads((probe / "seen.json").read_text(encoding="utf-8"))
        assert seen["uid"] == users.uid(users.build) != users.uid(users.service)
        assert seen["data"] == "refused" and seen["config"] == "refused"
        assert seen["init"] != Path("/proc/1/comm").read_text().strip()
        assert not any(OUTSIDE in command for command in seen["commands"])
        assert seen["host_service"] == "unreachable"  # the tests run with no network but their own loopback
        assert (server.build_home / ".npm").is_dir() and (server.build_home / ".cache" / "pip").is_dir()
        assert server.build_home.stat().st_uid == users.uid(users.build)

        # The process started outside got a file of the release open, and was killed before root took it back.
        assert (probe / "outside-holds-a-file").exists()
        assert not _alive(outside.pid, started)
        assert not (probe / "planted-late").exists()
        assert (current / "README.md").read_bytes() == (server.work / "README.md").read_bytes()

        # The release is root's alone; the website's settings are its group's to read; the site runs as its user.
        assert _loose_paths(current.resolve()) == []
        installed = (server.config / "web.toml").stat()
        assert (installed.st_uid, installed.st_gid) == (0, grp.getgrnam(users.service).gr_gid)
        assert installed.st_mode & 0o777 == 0o640
        assert Path(f"/proc/{int((server.base / 'server.pid').read_text())}").stat().st_uid == users.uid(users.service)
        assert [p.name for p in (server.install / "releases").iterdir() if p.name.startswith(".")] == []
    finally:
        host_service.close()
        outside.kill()
        outside.wait()
