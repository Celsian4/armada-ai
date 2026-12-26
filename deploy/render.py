#!/usr/bin/env python3
"""Fill the deploy templates and settings from the site file.

    render.py --site SITE get KEY                  print one value (a list: one entry per line)
    render.py --site SITE template TEMPLATE OUT    write TEMPLATE with every {placeholder} filled
    render.py --site SITE web-config PACKAGED OUT  write the website's settings for this server (OUT must not
                                                   exist yet: it is made new, never written through a link)

The site file (``site.toml``, see ``site.example.toml``) holds every value of a deployment; the shell scripts
and the ``*.in`` templates hold none. ``site.example.toml`` is also the list of what a site file may say: a key
it does not have is refused, a key the site file leaves out takes its value, except the few in ``REQUIRED``,
which have no sensible value on anyone else's server.

``web-config`` writes the settings file the service runs with: the ``web.toml`` packaged with the version
being deployed (so a setting that version added is there), the site file's ``[web]`` table laid over it, and
then what the deployment itself decides (``DEPLOYED``). The server reads that one file whole.

This file runs on the server before anything is installed, with nothing but Python's own library.
"""

from __future__ import annotations

import argparse
import ipaddress
import json
import os
import re
import sys
import tomllib
from pathlib import Path, PurePosixPath
from typing import Any

EXAMPLE_SITE = Path(__file__).with_name("site.example.toml")
ENCODING = "utf-8"
WEB_TABLE = "web"  # the site file's table of website settings
REQUIRED = ("subdomain", "repo_url", "branch")  # a site file must say these itself
NOT_THE_EXAMPLES = ("subdomain", "repo_url")  # and these must differ from the example's
PATH_KEYS = ("install_dir", "data_dir", "config_dir", "deploy_command", "caddyfile", "systemd_dir", "keyring_dir",
             "apt_sources_dir", "cron_deny", "at_deny", "account_home", "login_defs", "sshd_config", "sshd_dropin")
DENY_KEYS = ("cron_deny", "at_deny")  # each beside its .allow file (install.sh reads both)
DENY_SUFFIX = ".deny"
DROPIN_SUFFIX = ".conf"  # sshd's own settings read only the files of its drop-in folder named so
OWN_FOLDERS = ("install_dir", "data_dir", "config_dir")  # each a folder of its own, none inside another
NAME_KEYS = ("service_user", "build_user", "service_name", "sshd_service")
SUPERUSER = "root"
EXISTING_SERVER = "existing"  # a Caddy that was already on the server, perhaps in a container, serves the site
WEB_SERVERS = ("bundled", EXISTING_SERVER)
PRIVATE_NETWORKS = tuple(map(ipaddress.ip_network, ("10.0.0.0/8", "172.16.0.0/12", "192.168.0.0/16")))  # RFC 1918
VERSION_KEYS = ("python_min", "node_min")
HOME_ROOTS = ("/home", "/root", "/run/user")  # the service is shut out of these (ProtectHome in the unit)

# Paths and addresses made from the site's values; templates and scripts ask for them by these names.
DERIVED = {
    "origin": "https://{subdomain}",
    "releases_dir": "{install_dir}/releases",
    "current_link": "{install_dir}/current",
    "repo_dir": "{install_dir}/repo.git",
    "build_home": "{install_dir}/build-home",
    "lock_file": "{install_dir}/deploy.lock",
    "web_config": "{config_dir}/web.toml",
    "site_file": "{config_dir}/site.toml",
    "deploy_key": "{config_dir}/deploy_key",
    "known_hosts": "{config_dir}/known_hosts",
    "site_block": "{config_dir}/Caddyfile.site",
    "unit_file": "{systemd_dir}/{service_name}.service",
    "health_url": "http://{app_host}:{port}{health_path}",
}
# Website settings a deployment decides: the site file's value (or one made from it) for each.
DEPLOYED = {"host": "app_host", "port": "port", "data_dir": "data_dir", "public_origin": "origin"}
BEHIND_PROXY = "trust_proxy"  # always true on the server: Caddy, on the same machine, forwards every visitor

PLACEHOLDER = re.compile(r"\{([a-z][a-z0-9_]*)\}")
_PATH = re.compile(r"/[A-Za-z0-9._/-]+")  # nothing a shell, systemd or Caddy would read as more than a path
_NAME = re.compile(r"[a-z_][a-z0-9_-]*")
_HOSTNAME = re.compile(r"(?=.{1,253}$)([a-z0-9]([a-z0-9-]{0,61}[a-z0-9])?\.)+[a-z]{2,63}")
_VERSION = re.compile(r"\d+(\.\d+)*")
_UMASK = re.compile(r"0[0-7]{3}")
NEW_FILE_FLAGS = os.O_WRONLY | os.O_CREAT | os.O_EXCL | os.O_NOFOLLOW  # a new file, never an existing one or a link
NEW_FILE_MODE = 0o644  # the website's settings hold no secret; the service's copy is installed root:group 0640
_PLAIN = re.compile(r"[^\x00-\x20\x7f{}\"'\\$`%;]+")  # one word with nothing a template's file format acts on
_PLAIN_WORDS = re.compile(r"[^\x00-\x1f\x7f{}\"'\\$`%;]+")  # the same, with blanks


def _read_toml(path: Path) -> dict[str, Any]:
    with path.open("rb") as f:
        return tomllib.load(f)


def example_site() -> dict[str, Any]:
    """The example site file's values: what every key is when a site file does not say."""
    return _read_toml(EXAMPLE_SITE)


def _same_kind(value: Any, example: Any) -> bool:
    if isinstance(example, list):
        return isinstance(value, list) and bool(value) and all(_same_kind(v, example[0]) for v in value)
    return type(value) is type(example)  # ``type is``: true/false are not numbers here


def _kind(example: Any) -> str:
    if isinstance(example, list):
        return f"a list, each entry {_kind(example[0])}"
    return {str: "text in quotes", int: "a whole number", bool: "true or false", dict: "a table"}[type(example)]


def _check(site: dict[str, Any]) -> None:
    """Raise ``ValueError`` naming the first value that could not work, or that would be unsafe in a template."""
    for key, value in site.items():
        words = value if isinstance(value, list) else [value]
        pattern = _PLAIN if key in ("subdomain", "repo_url", "branch", "health_path") else _PLAIN_WORDS
        for word in words:
            if isinstance(word, str) and not pattern.fullmatch(word):
                raise ValueError(f"{key} must be plain text without quotes, braces, line breaks or any of "
                                 f"$ ` % ; \\ in it, got {word!r}")
            if type(word) is int and word <= 0:
                raise ValueError(f"{key} must be greater than zero, got {word}")
    for key in PATH_KEYS:
        path = site[key]
        if not _PATH.fullmatch(path) or ".." in PurePosixPath(path).parts:
            raise ValueError(f"{key} must be a full path starting with / made of letters, digits and . _ - only, "
                             f"got {path!r}")
    for key in OWN_FOLDERS:
        path = PurePosixPath(site[key])
        if any(path.is_relative_to(root) for root in HOME_ROOTS):
            raise ValueError(f"{key} must not be under {', '.join(HOME_ROOTS)}: the website is shut out of people's "
                             f"own folders, got {site[key]!r}")
        for other in OWN_FOLDERS:
            if other != key and path.is_relative_to(PurePosixPath(site[other])):
                raise ValueError(f"{key} must not be inside {other} ({site[other]}): each is a folder of its own, "
                                 "so that a deploy never touches the saved games or the settings")
    for key in NAME_KEYS:
        if not _NAME.fullmatch(site[key]):
            raise ValueError(f"{key} must be a plain lower-case name (letters, digits, - and _), got {site[key]!r}")
    if site["build_user"] == site["service_user"] or SUPERUSER in (site["build_user"], site["service_user"]):
        raise ValueError("build_user and service_user must be two different users, neither of them root: the "
                         f"build must not be able to reach the live site, got {site['build_user']!r} and "
                         f"{site['service_user']!r}")
    for key in DENY_KEYS:
        if not site[key].endswith(DENY_SUFFIX):
            raise ValueError(f"{key} must be a file whose name ends in {DENY_SUFFIX}, got {site[key]!r}")
    if not site["sshd_dropin"].endswith(DROPIN_SUFFIX):
        raise ValueError(f"sshd_dropin must be a file whose name ends in {DROPIN_SUFFIX}, got {site['sshd_dropin']!r}")
    home = PurePosixPath(site["account_home"])
    for key in OWN_FOLDERS:
        if home.is_relative_to(PurePosixPath(site[key])):
            raise ValueError(f"account_home must not be in {key} ({site[key]}): the users must not be able to "
                             f"write their home, got {site['account_home']!r}")
    for key in VERSION_KEYS:
        if not _VERSION.fullmatch(site[key]):
            raise ValueError(f"{key} must be a version number like 3.12, got {site[key]!r}")
    if not _HOSTNAME.fullmatch(site["subdomain"]):
        raise ValueError("subdomain must be the bare address people type, like play.example.org: lower case, no "
                         f"https:// and nothing after the name, got {site['subdomain']!r}")
    if site["web_server"] not in WEB_SERVERS:
        raise ValueError(f"web_server must be one of {', '.join(WEB_SERVERS)}, got {site['web_server']!r}")
    _check_app_host(site["app_host"], site["web_server"] == EXISTING_SERVER)
    if not _UMASK.fullmatch(site["service_umask"]):
        raise ValueError(f"service_umask must be four octal digits like 0077, got {site['service_umask']!r}")
    if not site["health_path"].startswith("/"):
        raise ValueError(f"health_path must start with /, got {site['health_path']!r}")


def _check_app_host(host: str, behind_existing: bool) -> None:
    """Raise ``ValueError`` when the website would listen where the internet could reach it past Caddy. A Caddy
    in a container cannot reach loopback, so behind an existing one a private IPv4 address will do too."""
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        address = None
    if address is not None and address.is_loopback:
        return
    if not behind_existing:
        raise ValueError("app_host must be an address of this machine only (127.0.0.1): Caddy is the only way in "
                         f"from outside, got {host!r}")
    if address is None or address.version != 4 or not any(address in network for network in PRIVATE_NETWORKS):
        raise ValueError("app_host must be 127.0.0.1 or Docker's private address on this server (usually "
                         f"172.17.0.1): Caddy is the only way in from outside, got {host!r}")


def load_site(path: Path) -> dict[str, Any]:
    """The site file at ``path`` over the example's values. ``ValueError`` for an unknown key, a required key
    left out or left as the example has it, a value of the wrong kind, or one that could not work."""
    example = example_site()
    own = _read_toml(Path(path))
    unknown = sorted(set(own) - set(example))
    if unknown:
        raise ValueError(f"unknown settings in {path}: {', '.join(unknown)} (site.example.toml lists every "
                         "setting there is)")
    missing = [key for key in REQUIRED if key not in own]
    if missing:
        raise ValueError(f"{path} must say: {', '.join(missing)}")
    for key, value in own.items():
        if not _same_kind(value, example[key]):
            raise ValueError(f"{key} must be {_kind(example[key])}, got {value!r}")
    for key in NOT_THE_EXAMPLES:
        if own[key] == example[key]:
            raise ValueError(f"{key} is still the example's ({example[key]}): put your own in {path}")
    site = {**example, **own}
    _check(site)
    return site


def values(site: dict[str, Any]) -> dict[str, str]:
    """Every placeholder a template may use, as text: the site's single values and the ``DERIVED`` ones."""
    plain = {key: str(value) for key, value in site.items() if type(value) in (str, int)}
    return {**plain, **{key: form.format(**plain) for key, form in DERIVED.items()}}


def lookup(site: dict[str, Any], key: str) -> list[str]:
    """The value of ``key`` for a shell script, as lines: a list's entries, or the one value."""
    if isinstance(site.get(key), list):
        return [str(entry) for entry in site[key]]
    if type(site.get(key)) is bool:  # a switch, written as TOML writes it; not a template placeholder
        return ["true" if site[key] else "false"]
    known = values(site)
    if key not in known:
        raise ValueError(f"there is no setting called {key!r}")
    return [known[key]]


def render_template(text: str, known: dict[str, str]) -> str:
    """``text`` with every ``{placeholder}`` replaced. ``ValueError`` for a placeholder that is not a setting,
    and for a result that still holds one (a value must never bring braces of its own)."""
    unknown = sorted({name for name in PLACEHOLDER.findall(text) if name not in known})
    if unknown:
        raise ValueError(f"the template has placeholders that are not settings: {', '.join(unknown)}")
    filled = PLACEHOLDER.sub(lambda found: known[found.group(1)], text)
    left = sorted(set(PLACEHOLDER.findall(filled)))
    if left:
        raise ValueError(f"unfilled placeholders after rendering: {', '.join(left)}")
    return filled


# ---- the website's settings ----

def _toml_value(value: Any) -> str:
    if type(value) is bool:
        return "true" if value else "false"
    if type(value) in (int, float):
        return repr(value)
    if isinstance(value, str):
        return json.dumps(value, ensure_ascii=False)  # a JSON string is a TOML basic string
    if isinstance(value, list):
        return f"[{', '.join(_toml_value(entry) for entry in value)}]"
    if isinstance(value, dict):
        return "{ " + ", ".join(f"{json.dumps(k)} = {_toml_value(v)}" for k, v in value.items()) + " }"
    raise ValueError(f"a value of this kind cannot be written to the settings file: {value!r}")


def web_settings(site: dict[str, Any], packaged: dict[str, Any]) -> dict[str, Any]:
    """The website's settings on this server: ``packaged`` (the deployed version's ``web.toml``), the site's
    ``[web]`` table over it, and the deployment's own on top. ``ValueError`` for a ``[web]`` key the packaged
    file does not have, or one the deployment decides."""
    own = site[WEB_TABLE]
    decided = [key for key in own if key in DEPLOYED or key == BEHIND_PROXY]
    if decided:
        raise ValueError(f"[{WEB_TABLE}] must not set {', '.join(decided)}: a deploy sets these from the site "
                         "file's own values (app_host, port, data_dir, subdomain)")
    unknown = sorted(set(own) - set(packaged))
    if unknown:
        raise ValueError(f"[{WEB_TABLE}] has settings this version of the website does not have: "
                         f"{', '.join(unknown)}")
    missing = [key for key in (*DEPLOYED, BEHIND_PROXY) if key not in packaged]
    if missing:
        raise ValueError(f"this version's web.toml has no {', '.join(missing)}; the deploy scripts set them")
    known = values(site)
    deployed = {key: site[source] if source in site else known[source] for key, source in DEPLOYED.items()}
    return {**packaged, **own, **deployed, BEHIND_PROXY: True}


def web_config_text(site: dict[str, Any], packaged: dict[str, Any]) -> str:
    """The settings file of ``web_settings``, checked by reading it back."""
    settings = web_settings(site, packaged)
    lines = ["# Written by deploy/render.py at each deploy: the deployed version's web.toml, the [web] table of",
             f"# {values(site)['site_file']} over it, and this server's address, port and data folder.",
             "# Do not edit: change the site file and deploy again.", ""]
    lines += [f"{key} = {_toml_value(value)}" for key, value in settings.items()]
    text = "\n".join(lines) + "\n"
    if tomllib.loads(text) != settings:
        raise ValueError("the settings file did not read back as written; nothing was changed")
    return text


def write_new(path: Path, text: str) -> None:
    """Write ``text`` to a file that does not exist yet. ``FileExistsError`` when anything is at ``path``, a
    symbolic link included, so that nothing planted there can send the write somewhere else."""
    fd = os.open(path, NEW_FILE_FLAGS, NEW_FILE_MODE)
    with os.fdopen(fd, "w", encoding=ENCODING) as out:
        out.write(text)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description="Fill the deploy templates and settings from the site file.")
    parser.add_argument("--site", type=Path, required=True, help="the site file (site.toml)")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("get", help="print one value").add_argument("key")
    template = commands.add_parser("template", help="fill a template")
    template.add_argument("template", type=Path)
    template.add_argument("out", type=Path)
    web = commands.add_parser("web-config", help="write the website's settings")
    web.add_argument("packaged", type=Path, help="the web.toml of the version being deployed")
    web.add_argument("out", type=Path)
    args = parser.parse_args(argv)
    try:
        site = load_site(args.site)
        if args.command == "get":
            print("\n".join(lookup(site, args.key)))
        elif args.command == "template":
            args.out.write_text(render_template(args.template.read_text(encoding=ENCODING), values(site)),
                                encoding=ENCODING)
        else:
            write_new(args.out, web_config_text(site, _read_toml(args.packaged)))
    except (ValueError, OSError, tomllib.TOMLDecodeError) as error:
        print(f"render.py: {error}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())
