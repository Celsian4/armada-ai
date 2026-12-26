"""The deploy templates and the site file: every placeholder is filled from the site file, nothing else is in
a template, and the web settings of a deploy are the packaged ones with the site's own laid over them."""

from __future__ import annotations

import contextlib
import http.client
import re
import shutil
import socket
import subprocess
import sys
import time
import tomllib
from pathlib import Path

import pytest

from armada.web.config import DEFAULT_CONFIG, load_web_config

DEPLOY = Path(__file__).resolve().parents[2] / "deploy"
sys.path.insert(0, str(DEPLOY))
import render  # noqa: E402  (the deploy folder is not a package: its scripts run on the VPS before anything is installed)

TEMPLATES = sorted(DEPLOY.glob("*.in"))
SUBDOMAIN = "play.fleet-night.net"
REPO = "git@github.com:someone/their-armada.git"
OWN_VALUES = f'subdomain = "{SUBDOMAIN}"\nrepo_url = "{REPO}"\nbranch = "main"\n'
PLACEHOLDER = re.compile(r"\{[a-z][a-z0-9_]*\}")


LOG_SKIP_SINCE = (2, 8)  # the Caddy version that named the directive so


def _caddy_version() -> tuple[int, ...]:
    """The installed Caddy's version, or () without one."""
    if shutil.which("caddy") is None:
        return ()
    said = subprocess.run(["caddy", "version"], capture_output=True, text=True).stdout
    found = re.match(r"v?(\d+)\.(\d+)", said)
    return tuple(int(part) for part in found.groups()) if found else ()


def _site_file(tmp_path: Path, text: str = OWN_VALUES) -> Path:
    path = tmp_path / "site.toml"
    path.write_text(text, encoding="utf-8")
    return path


@pytest.fixture
def site(tmp_path) -> dict:
    return render.load_site(_site_file(tmp_path))


@pytest.fixture
def example() -> dict:
    return render.example_site()


# ---- the site file ----

def test_example_documents_every_key_with_a_comment():
    lines = render.EXAMPLE_SITE.read_text(encoding="utf-8").splitlines()
    for number, line in enumerate(lines):
        if re.match(r"[a-z_]+ *=", line):
            above = lines[number - 1].lstrip() if number else ""
            assert "#" in line or above.startswith("#"), f"no comment for: {line}"


def test_site_file_needs_only_the_owners_values(site, example):
    assert site["subdomain"] == SUBDOMAIN
    assert {key: site[key] for key in example if key not in render.REQUIRED} \
        == {key: example[key] for key in example if key not in render.REQUIRED}


@pytest.mark.parametrize("missing", ["subdomain", "repo_url", "branch"])
def test_missing_required_key_is_named(tmp_path, missing):
    text = "".join(line + "\n" for line in OWN_VALUES.splitlines() if not line.startswith(missing))
    with pytest.raises(ValueError, match=missing):
        render.load_site(_site_file(tmp_path, text))


def test_unknown_site_key_is_refused(tmp_path):
    with pytest.raises(ValueError, match="unknown.*subdomian"):
        render.load_site(_site_file(tmp_path, OWN_VALUES + 'subdomian = "x.example.org"\n'))


def test_values_left_as_in_the_example_are_refused(tmp_path, example):
    text = OWN_VALUES.replace(SUBDOMAIN, example["subdomain"])
    with pytest.raises(ValueError, match="subdomain.*example"):
        render.load_site(_site_file(tmp_path, text))


@pytest.mark.parametrize("line, named", [
    ('port = "8780"', "port"),
    ("port = true", "port"),
    ("releases_kept = 0", "releases_kept"),
    ('install_dir = "opt/armada"', "install_dir"),
    ('install_dir = "/home/carter/armada"', "install_dir"),
    ('data_dir = "/root/data"', "data_dir"),
    ('data_dir = "/var/lib/armada web"', "data_dir"),
    ('service_user = "root; rm"', "service_user"),
    ('app_host = "0.0.0.0"', "app_host"),
    ('app_host = "172.17.0.1"', "app_host"),  # not loopback: only behind an existing Caddy
    ('web_server = "nginx"', "web_server"),
    ('subdomain = "https://play.example.org"', "subdomain"),
    ('subdomain = "play.example.org/x"', "subdomain"),
    ('branch = "main\\nExecStart=/bin/sh"', "branch"),
    ('rules_paths = ["armada/rules", 3]', "rules_paths"),
    ('service_umask = "077"', "service_umask"),
    ('service_umask = "0088"', "service_umask"),
    ('build_user = "armada-web"', "build_user"),  # the website's own user: the build could reach the live site
    ('build_user = "root"', "build_user"),
    ('at_deny = "/etc/at.allow"', "at_deny"),
    ('sshd_dropin = "/etc/ssh/sshd_config.d/armada-web"', "sshd_dropin"),  # sshd includes only *.conf there
    ('account_home = "/var/lib/armada-web"', "account_home"),  # the data folder: the website could write it
    ('account_home = "/opt/armada-web/build-home"', "account_home"),  # inside install_dir: the build's caches
])
def test_senseless_site_values_are_refused(tmp_path, line, named):
    key = line.split(" =")[0]
    text = "".join(row + "\n" for row in OWN_VALUES.splitlines() if not row.startswith(key)) + line + "\n"
    with pytest.raises(ValueError, match=named):
        render.load_site(_site_file(tmp_path, text))


@pytest.mark.parametrize("host, taken", [
    ("127.0.0.1", True), ("172.17.0.1", True), ("192.168.1.5", True),
    ("0.0.0.0", False), ("8.8.8.8", False), ("169.254.1.1", False), ("fd00::1", False), ("docker0", False),
])
def test_behind_an_existing_caddy_the_site_may_listen_on_a_private_address_only(tmp_path, host, taken):
    path = _site_file(tmp_path, OWN_VALUES + f'web_server = "{render.EXISTING_SERVER}"\napp_host = "{host}"\n')
    if taken:
        assert render.load_site(path)["app_host"] == host
    else:
        with pytest.raises(ValueError, match="app_host"):
            render.load_site(path)


def test_data_dir_inside_the_install_dir_is_refused(tmp_path, example):
    inside = f'{example["install_dir"]}/data'
    with pytest.raises(ValueError, match="data_dir"):
        render.load_site(_site_file(tmp_path, OWN_VALUES + f'data_dir = "{inside}"\n'))


# ---- templates ----

def test_there_are_templates():
    assert {path.name for path in TEMPLATES} >= {"armada-web.service.in", "Caddyfile.in", "Caddyfile.site.in"}


@pytest.mark.parametrize("template", TEMPLATES, ids=lambda path: path.name)
def test_template_renders_with_the_example_site_file(template, example):
    text = render.render_template(template.read_text(encoding="utf-8"), render.values(example))
    assert not PLACEHOLDER.search(text)


@pytest.mark.parametrize("template", TEMPLATES, ids=lambda path: path.name)
def test_template_holds_no_site_values(template, example):
    """A template names things only through placeholders: none of the example's own values is typed into it."""
    text = template.read_text(encoding="utf-8")
    for key, value in render.values(example).items():
        if len(value) <= 3:  # a short number would match by accident (the port check below covers numbers)
            continue
        typed = re.search(rf"(?<![\w{{]){re.escape(value)}(?![\w}}])", text)  # as a word of its own
        assert not typed, f"{template.name} has the value of {key} typed in"
    assert not re.search(r"\b\d{4,5}\b", text), f"{template.name} has a number that looks like a port"


def test_caddyfile_names_the_subdomain_and_the_apps_address(site):
    text = render.render_template((DEPLOY / "Caddyfile.in").read_text(encoding="utf-8"), render.values(site))
    assert re.search(rf"^{re.escape(SUBDOMAIN)} \{{$", text, re.MULTILINE)
    assert f"reverse_proxy {site['app_host']}:{site['port']}" in text


def test_caddyfile_has_no_access_log(site):
    """A socket's address carries the seat token in its query, so Caddy must write no request lines at all."""
    text = render.render_template((DEPLOY / "Caddyfile.in").read_text(encoding="utf-8"), render.values(site))
    directives = [line.split("#")[0].strip() for line in text.splitlines()]
    site_block = directives[directives.index(f"{SUBDOMAIN} {{"):]
    assert not any(line.startswith("log") for line in site_block)
    assert "exclude http.log.error" in directives  # Caddy's error lines name the whole address too


def test_caddys_admin_api_is_closed(site):
    """Caddy's admin API takes a new configuration from anyone on this machine (a build's process included)
    and could send the site's traffic, seat tokens and all, elsewhere: it is switched off."""
    text = render.render_template((DEPLOY / "Caddyfile.in").read_text(encoding="utf-8"), render.values(site))
    directives = [line.split("#")[0].strip() for line in text.splitlines()]
    assert "admin off" in directives[:directives.index(f"{SUBDOMAIN} {{")]


@pytest.mark.skipif(shutil.which("caddy") is None, reason="caddy is not installed")
def test_caddy_accepts_the_caddyfile(site, tmp_path):
    import json
    path = tmp_path / "Caddyfile"
    path.write_text(render.render_template((DEPLOY / "Caddyfile.in").read_text(encoding="utf-8"),
                                           render.values(site)), encoding="utf-8")
    done = subprocess.run(["caddy", "adapt", "--config", str(path), "--adapter", "caddyfile"],
                          capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    config = json.loads(done.stdout)
    assert config["logging"]["logs"]["default"]["exclude"] == ["http.log.error"]
    assert config["admin"]["disabled"] is True
    servers = config["apps"]["http"]["servers"]
    assert all("logs" not in server for server in servers.values())  # no access log
    (server,) = servers.values()
    assert server["routes"][0]["match"] == [{"host": [SUBDOMAIN]}]
    assert f'"dial": "{site["app_host"]}:{site["port"]}"' in json.dumps(config)


OTHER_SITE = "other.fleet-night.net"
TOKEN = "a-secret-seat-token"


def _free_port() -> int:
    with socket.socket() as s:
        s.bind(("127.0.0.1", 0))
        return s.getsockname()[1]


@pytest.mark.skipif(_caddy_version() < LOG_SKIP_SINCE, reason="needs a Caddy that knows log_skip")
def test_an_existing_caddy_keeps_seat_tokens_out_of_its_logs_and_still_logs_its_other_site(tmp_path):
    """The block for an existing Caddy, in a file with another site that is logged, while the website is down."""
    door = _free_port()
    path = _site_file(tmp_path, OWN_VALUES + f'web_server = "{render.EXISTING_SERVER}"\nport = {_free_port()}\n')
    block = render.render_template((DEPLOY / "Caddyfile.site.in").read_text(encoding="utf-8"),
                                   render.values(render.load_site(path)))
    block = block.replace(f"\n{SUBDOMAIN} {{", f"\nhttp://{SUBDOMAIN}:{door} {{")  # no certificate in a test
    caddyfile, log = tmp_path / "Caddyfile", tmp_path / "log"
    caddyfile.write_text(f"{{\n\tadmin off\n}}\nhttp://{OTHER_SITE}:{door} {{\n\tlog\n\trespond ok\n}}\n{block}",
                         encoding="utf-8")
    with log.open("wb") as out:
        caddy = subprocess.Popen(["caddy", "run", "--config", str(caddyfile), "--adapter", "caddyfile"],
                                 stdout=out, stderr=out)
    try:
        def ask(host: str, target: str) -> int:
            with contextlib.closing(http.client.HTTPConnection("127.0.0.1", door, timeout=5)) as connection:
                connection.request("GET", target, headers={"Host": host})
                return connection.getresponse().status

        deadline = time.monotonic() + 10
        while True:
            try:
                assert ask(OTHER_SITE, "/other-page") == 200
                break
            except ConnectionError:
                assert time.monotonic() < deadline, log.read_text(encoding="utf-8")
                time.sleep(0.05)
        assert ask(SUBDOMAIN, f"/ws?passcode=ABCDEF&token={TOKEN}") == 502
    finally:
        caddy.terminate()
        caddy.wait(timeout=10)
    text = log.read_text(encoding="utf-8")
    assert "/other-page" in text
    assert TOKEN not in text


def test_the_block_for_an_existing_caddy_has_what_keeps_tokens_out_of_its_logs(site):
    text = render.render_template((DEPLOY / "Caddyfile.site.in").read_text(encoding="utf-8"), render.values(site))
    lines = [line.strip() for line in text.splitlines() if not line.startswith("#")]
    assert lines[0] == f"{SUBDOMAIN} {{"
    assert "log_skip" in lines and "handle_errors {" in lines and "log" not in lines
    assert f"reverse_proxy {site['app_host']}:{site['port']}" in lines


def test_service_starts_after_docker_whose_address_it_may_listen_on(site):
    text = render.render_template((DEPLOY / "armada-web.service.in").read_text(encoding="utf-8"),
                                  render.values(site))
    (after,) = [line for line in text.splitlines() if line.startswith("After=")]
    assert "docker.service" in after


def test_service_runs_the_site_as_its_own_user_with_the_rendered_settings(site):
    text = render.render_template((DEPLOY / "armada-web.service.in").read_text(encoding="utf-8"),
                                  render.values(site))
    values = render.values(site)
    assert f"User={site['service_user']}" in text
    assert f"-m armada.web --config {values['web_config']}" in text
    assert "Restart=on-failure" in text
    assert f"ReadWritePaths={site['data_dir']}" in text
    for line in ("NoNewPrivileges=true", "PrivateTmp=true", "ProtectSystem=strict", "ProtectHome=true"):
        assert line in text


def test_service_keeps_its_files_private_and_its_limits_come_from_the_site_file(site):
    text = render.render_template((DEPLOY / "armada-web.service.in").read_text(encoding="utf-8"),
                                  render.values(site))
    unit, service = text.split("[Service]")[0], text.split("[Service]")[1].split("[Install]")[0]
    assert f"UMask={site['service_umask']}" in service
    assert f"TimeoutStopSec={site['stop_timeout_seconds']}" in service
    assert f"StartLimitIntervalSec={site['start_limit_interval_seconds']}" in unit  # [Unit], not [Service]
    assert f"StartLimitBurst={site['start_limit_burst']}" in unit


def test_unknown_placeholder_is_refused(site):
    with pytest.raises(ValueError, match="no_such_thing"):
        render.render_template("listen {port} {no_such_thing}", render.values(site))


def test_placeholder_arriving_through_a_value_is_refused(site):
    values = {**render.values(site), "branch": "{port}"}
    with pytest.raises(ValueError, match="unfilled"):
        render.render_template("branch {branch}", values)


# ---- the web settings of a deploy ----

def _packaged() -> dict:
    with DEFAULT_CONFIG.open("rb") as f:
        return tomllib.load(f)


def _rendered(site: dict, packaged: dict) -> dict:
    return tomllib.loads(render.web_config_text(site, packaged))


def test_web_settings_are_the_packaged_ones_with_the_deployments_own(site):
    packaged = _packaged()
    rendered = _rendered(site, packaged)
    deployed = {"host": site["app_host"], "port": site["port"], "data_dir": site["data_dir"],
                "public_origin": f"https://{SUBDOMAIN}", "trust_proxy": True}
    assert rendered == {**packaged, **deployed}


def test_rendered_web_settings_load_in_the_server(site, tmp_path, monkeypatch):
    monkeypatch.delenv("ARMADA_WEB_DATA", raising=False)
    path = tmp_path / "web.toml"
    path.write_text(render.web_config_text(site, _packaged()), encoding="utf-8")
    cfg = load_web_config(path)
    assert cfg.trust_proxy and cfg.public_origin == f"https://{SUBDOMAIN}"
    assert cfg.data_dir == Path(site["data_dir"])  # absolute: not beside the settings file
    assert cfg.host == site["app_host"] and cfg.port == site["port"]


def test_a_key_new_in_the_packaged_settings_appears(site):
    """A deploy of a version whose web.toml has a new required key: the rendered file has it, with no change
    to the site file."""
    packaged = {**_packaged(), "new_limit": 7, "new_names": ["a", "b"], "new_labels": {"a": "A"}}
    rendered = _rendered(site, packaged)
    assert (rendered["new_limit"], rendered["new_names"], rendered["new_labels"]) == (7, ["a", "b"], {"a": "A"})


def test_the_owners_web_override_wins(tmp_path):
    packaged = _packaged()
    kept = packaged["finished_games_kept"] + 1
    site = render.load_site(_site_file(tmp_path, OWN_VALUES + f"[web]\nfinished_games_kept = {kept}\n"))
    rendered = _rendered(site, packaged)
    assert rendered["finished_games_kept"] == kept
    assert rendered["passcode_length"] == packaged["passcode_length"]


def test_unknown_web_override_is_refused(tmp_path):
    site = render.load_site(_site_file(tmp_path, OWN_VALUES + "[web]\nfinished_games_keept = 3\n"))
    with pytest.raises(ValueError, match="finished_games_keept"):
        render.web_config_text(site, _packaged())


@pytest.mark.parametrize("key", ["host", "port", "data_dir", "public_origin", "trust_proxy"])
def test_web_override_of_a_deployment_setting_is_refused(tmp_path, key):
    """These come from the site file's own keys; a second value in [web] could only disagree."""
    value = {"host": '"0.0.0.0"', "port": "81", "data_dir": '"x"', "public_origin": '""', "trust_proxy": "false"}
    site = render.load_site(_site_file(tmp_path, OWN_VALUES + f"[web]\n{key} = {value[key]}\n"))
    with pytest.raises(ValueError, match=key):
        render.web_config_text(site, _packaged())


def test_text_with_quotes_and_backslashes_survives(site):
    packaged = {**_packaged(), "passcode_alphabet": 'AB"\\C\té'}
    assert _rendered(site, packaged)["passcode_alphabet"] == 'AB"\\C\té'


# ---- the command line the shell scripts use ----

def _run(*args: str) -> subprocess.CompletedProcess:
    return subprocess.run([sys.executable, str(DEPLOY / "render.py"), *args], capture_output=True, text=True)


def test_get_prints_one_value_and_lists_line_by_line(tmp_path, site):
    path = str(_site_file(tmp_path))
    assert _run("--site", path, "get", "port").stdout == f"{site['port']}\n"
    assert _run("--site", path, "get", "web_config").stdout == f"{site['config_dir']}/web.toml\n"
    assert _run("--site", path, "get", "rules_paths").stdout.split() == site["rules_paths"]


@pytest.mark.parametrize(("line", "said"), [("", "false"), ("compile_geometry = false\n", "false"),
                                             ("compile_geometry = true\n", "true")])
def test_get_says_whether_to_compile_the_geometry(tmp_path, line, said):
    """Off unless the site file switches it on, so an existing server's deploys do not change."""
    assert render.lookup(render.load_site(_site_file(tmp_path, OWN_VALUES + line)), "compile_geometry") == [said]


@pytest.mark.parametrize("value", ['"yes"', '"true"', "1", "[true]"])
def test_compile_geometry_takes_only_true_or_false(tmp_path, value):
    with pytest.raises(ValueError, match="compile_geometry must be true or false"):
        render.load_site(_site_file(tmp_path, OWN_VALUES + f"compile_geometry = {value}\n"))


def test_get_of_an_unknown_key_fails_loudly(tmp_path):
    done = _run("--site", str(_site_file(tmp_path)), "get", "prot")
    assert done.returncode != 0 and "prot" in done.stderr and done.stdout == ""


def test_a_bad_site_file_fails_with_one_plain_line(tmp_path):
    done = _run("--site", str(_site_file(tmp_path, OWN_VALUES + "prot = 1\n")), "get", "port")
    assert done.returncode != 0 and "Traceback" not in done.stderr and "prot" in done.stderr


def test_template_and_web_config_commands_write_files(tmp_path):
    site_path = str(_site_file(tmp_path))
    unit, web = tmp_path / "unit", tmp_path / "web.toml"
    assert _run("--site", site_path, "template", str(DEPLOY / "armada-web.service.in"), str(unit)).returncode == 0
    assert _run("--site", site_path, "web-config", str(DEFAULT_CONFIG), str(web)).returncode == 0
    assert "[Service]" in unit.read_text(encoding="utf-8")
    assert tomllib.loads(web.read_text(encoding="utf-8"))["trust_proxy"] is True


def test_web_config_is_written_only_as_a_new_file_never_through_a_link(tmp_path):
    """deploy.sh writes it as root into a release the website's user built: whatever is at that name is not
    written to, a symbolic link planted there least of all."""
    site_path = str(_site_file(tmp_path))
    victim = tmp_path / "victim"
    victim.write_text("untouched\n", encoding="utf-8")
    link, existing = tmp_path / "link.toml", tmp_path / "existing.toml"
    link.symlink_to(victim)
    existing.write_text("old\n", encoding="utf-8")
    dangling = tmp_path / "dangling.toml"
    dangling.symlink_to(tmp_path / "nothing-here")
    for out in (link, existing, dangling):
        done = _run("--site", site_path, "web-config", str(DEFAULT_CONFIG), str(out))
        assert done.returncode != 0 and "Traceback" not in done.stderr, out.name
    assert victim.read_text(encoding="utf-8") == "untouched\n"
    assert existing.read_text(encoding="utf-8") == "old\n"
    assert not (tmp_path / "nothing-here").exists()
