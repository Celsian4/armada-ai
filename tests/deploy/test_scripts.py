"""The shell scripts of ``deploy/``: they parse, shellcheck has nothing to say, they hold no site values, and
the service file they install is one systemd accepts. Running them needs a server; ``test_deploy_run.py``
runs ``deploy.sh`` against a pretend one."""

from __future__ import annotations

import os
import re
import shutil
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
    runuser = [line for line in text.splitlines() if "runuser " in line and not line.lstrip().startswith("#")]
    assert runuser and all("unshare --pid --fork --kill-child --mount-proc -- runuser" in line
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


def test_install_makes_a_build_user_apart_from_the_website_user():
    text = (DEPLOY / "install.sh").read_text(encoding="utf-8")
    assert re.search(r'useradd .*"\$build_user"', text) and re.search(r'useradd .*"\$service_user"', text)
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
