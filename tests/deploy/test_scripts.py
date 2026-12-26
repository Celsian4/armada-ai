"""The shell scripts of ``deploy/``: they parse, shellcheck has nothing to say, they hold no site values, and
the service file they install is one systemd accepts. Running them needs a server; ``test_deploy_run.py``
runs ``deploy.sh`` against a pretend one."""

from __future__ import annotations

import os
import re
import grp
import shutil
import socket
import subprocess
import sys
from pathlib import Path

import pytest

DEPLOY = Path(__file__).resolve().parents[2] / "deploy"
sys.path.insert(0, str(DEPLOY))
import render  # noqa: E402  (the deploy folder is not a package)

SCRIPTS = sorted(DEPLOY.glob("*.sh"))
TEMPLATE_NAMES = [path.name for path in DEPLOY.glob("*.in")]  # a script may name a template file


def test_the_scripts_are_there_and_can_be_run():
    assert {path.name for path in SCRIPTS} == {"install.sh", "deploy.sh"}
    for path in (*SCRIPTS, DEPLOY / "render.py"):
        assert os.access(path, os.X_OK), f"{path.name} is not executable"


@pytest.mark.parametrize("script", SCRIPTS, ids=lambda path: path.name)
def test_script_parses_and_stops_at_the_first_error(script):
    done = subprocess.run(["bash", "-n", str(script)], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    assert "set -euo pipefail" in script.read_text(encoding="utf-8")


@pytest.mark.skipif(shutil.which("shellcheck") is None, reason="shellcheck is not installed")
def test_shellcheck_has_nothing_to_say():
    done = subprocess.run(["shellcheck", *map(str, SCRIPTS)], capture_output=True, text=True)
    assert done.returncode == 0, done.stdout


@pytest.mark.parametrize("script", SCRIPTS, ids=lambda path: path.name)
def test_script_holds_no_site_values(script):
    """Every path, name, port and address comes from the site file: none of the example's values is typed in."""
    text = script.read_text(encoding="utf-8")
    for name in TEMPLATE_NAMES:
        text = text.replace(name, "")
    code = "\n".join(line for line in text.splitlines() if not line.lstrip().startswith("#"))
    example = render.example_site()
    values = {**render.values(example), **{f"{key}[{i}]": str(entry) for key, entries in example.items()
                                           if isinstance(entries, list) for i, entry in enumerate(entries)}}
    for key, value in values.items():
        if len(value) <= 3 or key in ("branch", "python_extras") or key.startswith("apt_packages"):
            # short numbers, words too plain to tell, and packages named like the programs the scripts run
            continue
        typed = re.search(rf"(?<![\w.-]){re.escape(value)}(?![\w-])", code)
        assert not typed, f"{script.name} has the value of {key} typed in: {value}"
    assert not re.search(r"(?<![\w.])(127\.0\.0\.1|localhost)", code), f"{script.name} names an address"


def test_deploy_asks_about_games_in_play_and_has_no_way_to_skip_the_question():
    text = (DEPLOY / "deploy.sh").read_text(encoding="utf-8")
    assert "read -r -p" in text
    assert not re.search(r"--(yes|force|assume-yes)\b|\s-y\b", text)


def test_deploy_has_no_test_switch_and_root_runs_nothing_from_the_release_being_built():
    """Tests stand in for root's tools with programs on PATH; the script itself has no way around them. The
    build is handed to a private copy of deploy/ (mktemp), never to the release folder's own copy."""
    text = (DEPLOY / "deploy.sh").read_text(encoding="utf-8")
    assert "ARMADA_DEPLOY_TEST" not in text
    handover = [line for line in text.splitlines() if line.lstrip().startswith("exec ") and "--build" in line]
    assert handover and all("$tools/deploy/deploy.sh" in line for line in handover), handover
    assert "mktemp -d" in text


def _function(script: str, name: str) -> str:
    """The text of one shell function of a deploy script: ``name() {`` to the ``}`` that starts a line, or a
    function on one line."""
    text = (DEPLOY / script).read_text(encoding="utf-8")
    return re.search(rf"^{name}\(\) \{{(\n.*?^\}}| [^\n]*\}})\n", text, re.MULTILINE | re.DOTALL).group(0)


def test_build_steps_end_with_their_processes_and_read_nothing_root_trusts_from_the_release():
    """Every command run as another user runs in a PID and mount namespace of its own (nothing it starts
    outlives it, and it sees only its own processes in /proc); the packaged web.toml is read from root's
    repository, not from the folder the build could change."""
    text = (DEPLOY / "deploy.sh").read_text(encoding="utf-8")
    stop = _function("deploy.sh", "stop_build_processes")  # the one runuser that must see every process
    runuser = [line for line in text.splitlines() if "runuser " in line and not line.lstrip().startswith("#")
               and line not in stop]
    assert runuser and all(re.search(r"unshare (--net )?--pid --fork --kill-child --mount-proc -- .*runuser -u", line)
                           for line in runuser), runuser
    assert 'git_repo show "$new:$packaged_web_config"' in text
    assert '"$release/$packaged_web_config"' not in text


def test_the_build_runs_as_its_own_user_never_as_the_website():
    """The build user is not the website's: it cannot trace or signal the live site, nor read its data. Only
    counting the games in play (the live release's code reading the data folder) runs as the website's user."""
    text = (DEPLOY / "deploy.sh").read_text(encoding="utf-8")
    assert 'as_build "$@"' in _function("deploy.sh", "in_release")
    assert '"$build_user"' in _function("deploy.sh", "as_build")
    assert 'chown -R "$build_user:" "$release"' in text
    assert 'chown -R "$service_user' not in text
    users = re.findall(r"as_(build|service) ", text)
    assert users.count("service") == 1 and "as_service" in _function("deploy.sh", "count_games")


def test_the_release_is_taken_back_out_of_reach_with_no_build_process_left():
    """Before any check, the release is moved into a folder only root can open, and every process of the build
    user is killed; it gets its own name back only once it is root's alone."""
    function = _function("deploy.sh", "take_back")
    steps = [function.index(step) for step in ('mktemp -d "$releases_dir/', 'mv -T "$release"',
                                               "stop_build_processes", "make_root_only", 'mv -T "$held" "$release"')]
    assert steps == sorted(steps), function
    stop = _function("deploy.sh", "stop_build_processes")
    assert 'pkill -KILL -u "$build_user"' in stop and 'pkill -KILL -U "$build_user"' in stop and "ps " in stop
    # kill(-1) as the build user reaches all its processes at once, so none can fork away from the kill.
    assert stop.index('runuser -u "$build_user" -- kill -KILL -1') < stop.index("pkill -KILL")


def test_the_tests_of_a_build_have_no_network():
    """The website's tests (and the settings check after them) run code of the build's in a network namespace
    of their own: only their own loopback is up, so they cannot reach any service of this machine's."""
    offline = _function("deploy.sh", "as_offline")
    assert "unshare --net --pid --fork --kill-child --mount-proc" in offline and "ip link set lo up" in offline
    build = _function("deploy.sh", "build_and_switch")
    tests = [line for line in build.splitlines() if "-m pytest" in line or "ARMADA_WEB_DATA" in line]
    assert len(tests) == 2 and all(line.lstrip().startswith("offline_in_release ") for line in tests), tests
    assert not re.search(r"offline_in_release .*(pip|npm)", build)  # these download


@pytest.mark.skipif(os.geteuid() != 0 or shutil.which("ip") is None, reason="makes a network namespace: needs root")
def test_offline_commands_reach_only_their_own_loopback():
    with socket.socket() as host_service:  # a service of this machine's, on its loopback
        host_service.bind(("127.0.0.1", 0))
        host_service.listen()
        port = host_service.getsockname()[1]
        probe = ("import socket, sys\n"
                 "own = socket.create_server(('127.0.0.1', 0)); socket.create_connection(own.getsockname())\n"
                 "try:\n    socket.create_connection(('127.0.0.1', int(sys.argv[1])), timeout=2)\n"
                 "except OSError:\n    print('refused')\n")
        script = f'{_function("deploy.sh", "as_user")}{_function("deploy.sh", "as_offline")}' \
                 f'as_offline nobody python3 -I -c "$1" "$2"\n'
        done = subprocess.run(["bash", "-c", script, "as_offline", probe, str(port)], capture_output=True, text=True)
    assert done.returncode == 0 and done.stdout == "refused\n", done.stdout + done.stderr


def _compile_step(tmp_path: Path, switch: str, failing: str = "",
                  clean_fails: bool = False) -> tuple[subprocess.CompletedProcess, list[str], Path]:
    """``compile_geometry_in_release`` with stand-ins for the commands run in the release: each is logged, the
    build and ``--clean`` make and remove the build folder, and the command holding ``failing`` fails (with
    ``clean_fails``, so does ``--clean``)."""
    release, log = tmp_path / "release", tmp_path / "commands.log"
    (release / "armada" / "geometry").mkdir(parents=True)
    log.touch()
    script = f'''set -euo pipefail
say() {{ printf '%s\\n' "$*"; }}
{_function("deploy.sh", "fail")}
python_extras=web,test
compile_geometry="$1"
in_release() {{ run download "$@"; }}
offline_in_release() {{ run offline "$@"; }}
run() {{
    local where="$1"; shift
    printf '%s %s\\n' "$where" "$*" >>{log}
    case "$*" in
        *"build_fast --clean") [ -z "$CLEAN_FAILS" ] || return 1; rm -rf {release}/armada/geometry/_build ;;
        *build_fast) mkdir -p {release}/armada/geometry/_build ;;
    esac
    if [ -n "$FAILING" ] && [[ "$*" != *--clean && "$*" == *"$FAILING"* ]]; then return 1; fi
}}
{_function("deploy.sh", "compile_geometry_in_release")}
compile_geometry_in_release
echo went on
'''
    done = subprocess.run(["bash", "-c", script, "compile", switch], capture_output=True, text=True,
                          env={**os.environ, "FAILING": failing, "CLEAN_FAILS": "yes" if clean_fails else ""})
    return done, log.read_text(encoding="utf-8").splitlines(), release / "armada" / "geometry"


def test_without_the_switch_the_deploy_compiles_nothing(tmp_path):
    done, commands, _ = _compile_step(tmp_path, "false")
    assert done.returncode == 0 and done.stdout == "went on\n" and commands == [], done.stderr


def test_with_the_switch_the_release_is_compiled_and_checked(tmp_path):
    done, commands, geometry = _compile_step(tmp_path, "true")
    assert done.returncode == 0 and done.stdout.endswith("went on\n"), done.stderr
    install, build, loaded, parity = commands
    assert install.startswith("download ") and "pip install" in install and "--editable .[web,test,fast,test]" in install
    assert build == "offline .venv/bin/python -m armada.build_fast"
    assert loaded.startswith("offline ") and "compiled()" in loaded  # the parity test skips without a build
    assert parity.startswith("offline ") and "-m pytest -m parity -q" in parity
    assert (geometry / "_build").is_dir() and "pure Python" not in done.stdout


@pytest.mark.parametrize(("failing", "step", "ran"), [
    ("pip install", "installing the compiler packages", 1),
    ("-m armada.build_fast", "compiling", 2),
    ("compiled()", "the parity check", 3),  # built, but not what Python loads
    ("-m parity", "the parity check", 4),
])
def test_a_failed_compile_step_is_said_and_the_deploy_goes_on_pure(tmp_path, failing, step, ran):
    done, commands, geometry = _compile_step(tmp_path, "true", failing)
    assert done.returncode == 0 and done.stdout.endswith("went on\n"), done.stdout + done.stderr
    assert len(commands) == ran + 1 and commands[-1] == "offline .venv/bin/python -m armada.build_fast --clean"
    said = [line for line in done.stdout.splitlines() if "pure Python" in line]
    assert len(said) == 1 and step in said[0], done.stdout
    assert not (geometry / "_build").exists()


def test_a_failed_build_that_cannot_be_removed_stops_the_deploy(tmp_path):
    """What is left of it must never go live."""
    done, commands, _ = _compile_step(tmp_path, "true", "-m parity", clean_fails=True)
    assert done.returncode != 0 and "went on" not in done.stdout and "pure Python" not in done.stdout, done.stdout
    assert commands[-1].endswith("build_fast --clean")
    said = done.stderr.splitlines()
    assert len(said) == 1 and "could not be removed" in said[0] and "the deploy stops" in said[0], done.stderr


def test_the_geometry_is_compiled_between_the_install_and_the_tests():
    """So the website's tests run on the geometry that goes live."""
    build = _function("deploy.sh", "build_and_switch")
    steps = [build.index(step) for step in ('".[$python_extras]"', "compile_geometry_in_release", "-m pytest")]
    assert steps == sorted(steps), build
    assert 'compile_geometry="$(cfg compile_geometry)"' in (DEPLOY / "deploy.sh").read_text(encoding="utf-8")


def test_a_build_that_stops_early_is_cleaned_up():
    """The exit trap of the build stage is set only once the function it names exists, and the release
    folder is attached to it as soon as releases_dir is known."""
    text = (DEPLOY / "deploy.sh").read_text(encoding="utf-8")
    assert text.index("finish_build() {") < text.index("trap finish_build EXIT")
    assert text.index('releases_dir="$(cfg releases_dir)"') < text.index('building="$build"') \
        < text.index('service_user="$(cfg service_user)"')


@pytest.mark.skipif(os.geteuid() != 0 or shutil.which("setfacl") is None,
                    reason="gives files to root and sets an ACL: needs root and setfacl")
def test_without_setfacl_a_release_with_an_acl_is_refused(tmp_path):
    release = tmp_path / "release"
    (release / "web").mkdir(parents=True)
    (release / "web" / "page.js").write_text("ok\n", encoding="utf-8")
    if subprocess.run(["setfacl", "-m", "u:nobody:rwx", str(release / "web")]).returncode != 0:
        pytest.skip("this filesystem has no ACLs")
    tools = tmp_path / "bin"  # every tool the step uses, but not setfacl
    tools.mkdir()
    for name in ("find", "chown", "chmod", "python3"):
        (tools / name).symlink_to(shutil.which(name))
    script = f'fail() {{ echo "$*" >&2; exit 1; }}\n{_function("deploy.sh", "make_root_only")}' \
             'make_root_only "$1"\n'
    has_acl = re.search(r"^has_acl='.*?^'\n", (DEPLOY / "deploy.sh").read_text(encoding="utf-8"),
                        re.MULTILINE | re.DOTALL).group(0)
    done = subprocess.run(["/bin/bash", "-c", has_acl + script, "make_root_only", str(release)],
                          env={"PATH": str(tools)}, capture_output=True, text=True)
    assert done.returncode != 0 and "has an ACL" in done.stderr and "web" in done.stderr, done.stderr


@pytest.mark.parametrize(("kind", "allow", "deny", "allow_after", "deny_after"), [
    ("cron", None, None, None, "builder\n"),  # no lists: everybody may use cron, so a deny list is made
    ("at", None, None, None, None),  # no lists: only root may use at already, and a deny list would let others
    ("cron", None, "daemon\n", None, "daemon\nbuilder\n"),
    ("cron", None, "daemon\nbuilder\n", None, "daemon\nbuilder\n"),  # run again: nothing changes
    ("at", "carter\nbuilder\n", "daemon\n", "carter\n", "daemon\n"),  # an allow list wins: taken off it
    ("cron", None, "daemon", None, "daemon\nbuilder\n"),  # a last line without its line break keeps its name
    ("cron", "carter\n", "daemon\n", "carter\n", "daemon\n"),  # allowed list without the user: nothing changes
])
def test_the_build_user_may_not_leave_jobs_behind(tmp_path, kind, allow, deny, allow_after, deny_after):
    deny_file, allow_file = tmp_path / f"{kind}.deny", tmp_path / f"{kind}.allow"
    for path, text in ((deny_file, deny), (allow_file, allow)):
        if text is not None:
            path.write_text(text, encoding="utf-8")
    opens = "true" if kind == "cron" else "false"
    script = f'{_function("install.sh", "deny_jobs")}deny_jobs builder "$1" {opens}\n'
    done = subprocess.run(["bash", "-c", script, "deny_jobs", str(deny_file)], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    for path, text in ((deny_file, deny_after), (allow_file, allow_after)):
        assert (path.read_text(encoding="utf-8") if path.exists() else None) == text, path.name


@pytest.mark.skipif(os.geteuid() != 0, reason="gives the allow list to another owner: needs root")
def test_taking_the_build_user_off_an_allow_list_keeps_its_owner_and_mode(tmp_path):
    allow = tmp_path / "cron.allow"
    allow.write_text("carter\nbuilder\n", encoding="utf-8")
    os.chown(allow, 0, grp.getgrnam("nogroup" if _has_group("nogroup") else "nobody").gr_gid)
    allow.chmod(0o640)
    before = allow.stat()
    script = f'{_function("install.sh", "deny_jobs")}deny_jobs builder "$1" true\n'
    done = subprocess.run(["bash", "-c", script, "deny_jobs", str(tmp_path / "cron.deny")], capture_output=True,
                          text=True)
    assert done.returncode == 0, done.stderr
    after = allow.stat()
    assert allow.read_text(encoding="utf-8") == "carter\n"
    assert (after.st_uid, after.st_gid, after.st_mode) == (before.st_uid, before.st_gid, before.st_mode)


def _has_group(name: str) -> bool:
    try:
        grp.getgrnam(name)
    except KeyError:
        return False
    return True


@pytest.mark.parametrize(("uid", "shell", "login_defs", "taken"), [
    (995, "/usr/sbin/nologin", None, True),  # a system account (SYS_UID_MAX not said: the usual limit)
    (995, "/bin/false", "SYS_UID_MAX 999\n", True),
    (1000, "/usr/sbin/nologin", None, False),  # somebody's own account
    (995, "/bin/bash", None, False),  # one that can log in
    (995, "/usr/sbin/nologin", "SYS_UID_MAX\t900\n", False),  # above this system's limit
    (0, "/usr/sbin/nologin", None, False),  # root by another name
])
def test_an_account_already_there_is_taken_only_if_it_is_a_system_account(tmp_path, uid, shell, login_defs, taken):
    defs = tmp_path / "login.defs"
    if login_defs is not None:
        defs.write_text(login_defs, encoding="utf-8")
    stubs = f'id() {{ echo {uid}; }}\ngetent() {{ echo "builder:x:{uid}:{uid}::/nonexistent:{shell}"; }}\n'
    script = (f'fail() {{ echo "$*" >&2; exit 1; }}\nlogin_defs="$1"\nsystem_uid_max=999\n{stubs}'
              f'{_function("install.sh", "check_system_account")}check_system_account builder\n')
    done = subprocess.run(["bash", "-c", script, "check", str(defs)], capture_output=True, text=True)
    assert (done.returncode == 0) == taken, done.stderr
    if not taken:
        assert "builder" in done.stderr


def test_install_makes_a_build_user_apart_from_the_website_user():
    text = (DEPLOY / "install.sh").read_text(encoding="utf-8")
    # One loop makes both; neither account's home is a folder it can write (no ~/.ssh/authorized_keys of its
    # own), and older setups are moved over. The build's caches are its HOME only while it builds.
    assert text.count('for user in "$service_user" "$build_user"; do') == 2
    useradd = [line for line in text.splitlines() if line.lstrip().startswith("useradd ")]
    assert len(useradd) == 1 and '--home-dir "$account_home" --no-create-home' in useradd[0]
    assert useradd[0].rstrip().endswith('"$user"')
    assert 'usermod --home "$account_home" "$user"' in text
    assert re.search(r'check_system_account "\$user"\n\s+say "User \$user is already there', text)
    assert 'deny_ssh "$build_user" "$service_user"' in text
    assert 'install -d -m 0700 -o "$build_user" -g "$build_user" "$build_home"' in text
    assert 'deny_jobs "$build_user" "$cron_deny" true' in text
    assert 'deny_jobs "$build_user" "$at_deny" false' in text


@pytest.mark.parametrize(("old", "new", "differ"), [
    ("", "", True),  # neither version known: counts as a change
    ("", "a" * 40, True),
    ("a" * 40, "a" * 40, False),
])
def test_an_unknown_version_counts_as_a_change_of_the_rules(old, new, differ):
    function = _function("deploy.sh", "rules_differ")
    script = f'git_repo() {{ return 0; }}\nrules_paths=(armada/rules)\n{function}rules_differ "$1" "$2"\n'
    done = subprocess.run(["bash", "-c", script, "rules_differ", old, new])
    assert (done.returncode == 0) == differ


@pytest.mark.parametrize("web_server, template", [("bundled", "Caddyfile.in"), ("existing", "Caddyfile.site.in")])
def test_a_deploy_compares_the_caddy_file_this_server_uses(tmp_path, web_server, template):
    """In each mode an outdated file of that mode is told, and the other mode's is not looked at."""
    config = tmp_path / "etc"
    config.mkdir()
    site = tmp_path / "site.toml"
    site.write_text('subdomain = "play.fleet-night.net"\nrepo_url = "git@github.com:a/b.git"\nbranch = "main"\n'
                    f'web_server = "{web_server}"\nconfig_dir = "{config}"\ncaddyfile = "{config}/Caddyfile"\n'
                    f'systemd_dir = "{config}"\n', encoding="utf-8")
    for name in ("Caddyfile", "Caddyfile.site"):
        (config / name).write_text("old", encoding="utf-8")
    script = (f'say() {{ printf "%s\\n" "$*"; }}\nhere={DEPLOY}\nsite={site}\ncurrent_link=/live\n'
              f'cfg() {{ python3 "$here/render.py" --site "$site" get "$1"; }}\n'
              f'{_function("deploy.sh", "warn_if_changed")}warn_if_changed\n')
    done = subprocess.run(["bash", "-euc", script], capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    told = re.findall(r"^Note: (\S+) is not", done.stdout, re.MULTILINE)
    assert told == [str(config / template.removesuffix(".in"))]


def test_with_an_existing_caddy_install_leaves_ports_and_caddy_alone():
    text = (DEPLOY / "install.sh").read_text(encoding="utf-8")
    ports, caddy = re.findall(r'^if \[ "\$web_server" = existing \]; then\n(.*?)^else\n(.*?)^fi$', text, re.M | re.S)
    assert "ss --no-header" in ports[1] and "ss " not in ports[0]
    assert caddy[1].strip() == "install_caddy" and "install_caddy" not in caddy[0]
    assert len(re.findall(r"^\s*install_caddy$", text, re.M)) == 1


def test_caddy_is_restarted_not_reloaded():
    """Caddy's admin API is off (Caddyfile.in), and "systemctl reload caddy" needs it."""
    text = (DEPLOY / "install.sh").read_text(encoding="utf-8")
    assert "systemctl restart caddy" in text and "reload caddy" not in text


SSHD_CONFIG = """Include {dropins}/*.conf
HostKey {key}
PidFile none
UsePAM yes
"""


def _sshd_setup(tmp_path: Path, include: bool) -> tuple[Path, Path]:
    dropins = tmp_path / "sshd_config.d"
    dropins.mkdir()
    key = tmp_path / "host_key"
    subprocess.run(["ssh-keygen", "-q", "-t", "ed25519", "-N", "", "-f", str(key)], check=True)
    config = tmp_path / "sshd_config"
    text = SSHD_CONFIG.format(dropins=dropins, key=key)
    config.write_text(text if include else text.split("\n", 1)[1], encoding="utf-8")
    return config, dropins / "armada-web.conf"


def _deny_ssh(config: Path, dropin: Path, tmp_path: Path) -> subprocess.CompletedProcess:
    log = tmp_path / "systemctl.log"
    script = (f'say() {{ printf "%s\\n" "$*"; }}\nfail() {{ echo "$*" >&2; exit 1; }}\n'
              f'systemctl() {{ echo "$*" >>{log}; }}\n'
              f'sshd_config="$1"\nsshd_dropin="$2"\nsshd_service=ssh\n'
              f'{_function("install.sh", "deny_ssh")}deny_ssh builder website\n')
    return subprocess.run(["bash", "-c", script, "deny_ssh", str(config), str(dropin)], capture_output=True,
                          text=True)


@pytest.mark.skipif(os.geteuid() != 0 or shutil.which("sshd") is None or not Path("/run/sshd").is_dir(),
                    reason="checks a real sshd configuration: needs root and an SSH server")
def test_neither_account_may_log_in_over_ssh(tmp_path):
    config, dropin = _sshd_setup(tmp_path, include=True)
    done = _deny_ssh(config, dropin, tmp_path)
    assert done.returncode == 0, done.stdout + done.stderr
    effective = subprocess.run(["sshd", "-T", "-f", str(config)], capture_output=True, text=True).stdout
    assert {"denyusers builder", "denyusers website"} <= set(effective.splitlines())
    assert (tmp_path / "systemctl.log").read_text(encoding="utf-8") == "try-reload-or-restart ssh\n"
    assert _deny_ssh(config, dropin, tmp_path).returncode == 0  # again: nothing to change, no second reload
    assert (tmp_path / "systemctl.log").read_text(encoding="utf-8") == "try-reload-or-restart ssh\n"
    assert [path.name for path in dropin.parent.iterdir()] == [dropin.name]


@pytest.mark.skipif(os.geteuid() != 0 or shutil.which("sshd") is None or not Path("/run/sshd").is_dir(),
                    reason="checks a real sshd configuration: needs root and an SSH server")
def test_an_sshd_that_does_not_read_the_dropin_folder_is_left_alone(tmp_path):
    config, dropin = _sshd_setup(tmp_path, include=False)
    before = config.read_text(encoding="utf-8")
    done = _deny_ssh(config, dropin, tmp_path)
    assert done.returncode == 0 and "DenyUsers builder website" in done.stdout, done.stdout + done.stderr
    assert not dropin.exists() and config.read_text(encoding="utf-8") == before
    assert not (tmp_path / "systemctl.log").exists()


def test_without_an_ssh_server_nothing_is_written(tmp_path):
    done = _deny_ssh(tmp_path / "no-sshd_config", tmp_path / "armada-web.conf", tmp_path)
    assert done.returncode == 0 and not (tmp_path / "armada-web.conf").exists(), done.stderr


def test_site_file_is_not_committed():
    ignored = (DEPLOY.parent / ".gitignore").read_text(encoding="utf-8").splitlines()
    assert "deploy/site.toml" in ignored


@pytest.mark.skipif(shutil.which("systemd-analyze") is None, reason="systemd's tools are not installed")
def test_systemd_accepts_the_service_file(tmp_path):
    """Rendered for folders that exist here (the program a service starts must be there to be checked)."""
    site_path = tmp_path / "site.toml"
    site_path.write_text('subdomain = "play.fleet-night.net"\nrepo_url = "git@github.com:someone/their-armada.git"\n'
                         f'branch = "main"\ninstall_dir = "{tmp_path}/install"\ndata_dir = "{tmp_path}/data"\n'
                         f'config_dir = "{tmp_path}/config"\n', encoding="utf-8")
    try:
        site = render.load_site(site_path)
    except ValueError as refused:  # temp folders under a home folder, on someone's own machine
        pytest.skip(str(refused))
    python = Path(render.values(site)["current_link"]) / ".venv" / "bin" / "python"
    python.parent.mkdir(parents=True)
    python.symlink_to(sys.executable)
    (tmp_path / "data").mkdir()
    unit = tmp_path / f"{site['service_name']}.service"
    unit.write_text(render.render_template((DEPLOY / "armada-web.service.in").read_text(encoding="utf-8"),
                                           render.values(site)), encoding="utf-8")
    done = subprocess.run(["systemd-analyze", "verify", str(unit)], capture_output=True, text=True)
    assert done.returncode == 0 and unit.name not in done.stderr, done.stderr


# Folders whose code decides what a saved game's answers do when it is rebuilt by replaying them: a change in any
# of them must bring the question about games in play.
REPLAYED_BY = ("armada/rules", "armada/rulesets", "armada/engine", "armada/data", "armada/geometry",
               "armada/scenarios")


def test_the_rules_paths_cover_all_that_replays_a_saved_game():
    assert set(REPLAYED_BY) <= set(render.example_site()["rules_paths"])


@pytest.mark.parametrize(("changed", "differ"), [
    ("armada/geometry/maneuver.py", True),  # where a maneuver is legal and where a ship ends up
    ("armada/scenarios/scenario.py", True),  # how a saved game's scenario is read
    ("docs/a-note.md", False),
])
def test_a_change_under_the_replayed_folders_asks_about_games_in_play(tmp_path, changed, differ):
    """``rules_differ`` with the example site's ``rules_paths``, on a repository with two versions."""
    repo = tmp_path / "repo"
    repo.mkdir()

    def git(*args: str) -> str:
        return subprocess.run(["git", "-C", str(repo), "-c", "user.name=t", "-c", "user.email=t@example.org", *args],
                              check=True, capture_output=True, text=True).stdout.strip()

    git("init", "-q")
    (repo / "README").write_text("one\n")
    git("add", "-A")
    git("commit", "-q", "-m", "one")
    old = git("rev-parse", "HEAD")
    (repo / changed).parent.mkdir(parents=True, exist_ok=True)
    (repo / changed).write_text("two\n")
    git("add", "-A")
    git("commit", "-q", "-m", "two")
    new = git("rev-parse", "HEAD")
    paths = " ".join(render.example_site()["rules_paths"])
    function = _function("deploy.sh", "rules_differ")
    script = f'git_repo() {{ git -C "{repo}" "$@"; }}\nrules_paths=({paths})\n{function}rules_differ "$1" "$2"\n'
    done = subprocess.run(["bash", "-c", script, "rules_differ", old, new])
    assert (done.returncode == 0) == differ
