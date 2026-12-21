"""``python -m armada.web [--config PATH] [--port N]``: run the website's server.

One process with one worker: every lobby and game lives in its memory. The address to listen on comes from the
config; ``--port`` replaces the config's port (``0`` takes any free one).

The server's log names each request's address, and a socket's address carries the seat's secret token, so a
socket address loses its whole query (everything up to the next blank), and any ``token=...`` its value, in
every log line before it is written. The app's own log (``armada.web``) is written by the same handler, in the
same form.
"""

from __future__ import annotations

import argparse
import copy
import logging
import re
from pathlib import Path
from typing import Any
from urllib.parse import unquote

import uvicorn
from uvicorn.config import LOGGING_CONFIG

from armada.web.app import SOCKET_PATH, TOKEN_PARAM, make_app
from armada.web.config import load_web_config

HIDDEN = "hidden"
APP_LOGGER = "armada.web"  # the parent of every logger of the website's own modules
SERVER_LOGGER = "uvicorn"  # the app's log is written as this one's is
_TOKEN = re.compile(rf"(\b{TOKEN_PARAM}=)[^&\s\"']+")
_ADDRESS = re.compile(r"(/[^\s?]*)\?(\S+)")  # a path and its query, anywhere in a line: up to the next blank
_QUOTES = "\"'"  # what a log line may close an address with


def _without_socket_query(found: re.Match[str]) -> str:
    """A socket's address without its query: everything after the ``?`` up to the next blank or the end, since
    a query can hold anything (a quote too) and still be read by the server. Only a quote at its very end
    stays, as the line's own. The key of the token can be spelled in ways the server reads and a pattern does
    not (``%74oken=``), and so can the path, so the path is read as the server reads it. What follows the
    ``?`` of any other address is searched again: a socket's address may stand right behind it."""
    path, query = found.group(1), found.group(2)
    if not unquote(path).rstrip("/").endswith(SOCKET_PATH):
        return f"{path}?{_ADDRESS.sub(_without_socket_query, query)}"
    return f"{path}?{HIDDEN}{query[-1] if query[-1] in _QUOTES else ''}"


def _without_token(value: object) -> object:
    if not isinstance(value, str):
        return value
    return _TOKEN.sub(rf"\g<1>{HIDDEN}", _ADDRESS.sub(_without_socket_query, value))


class HideTokens(logging.Filter):
    """Strike seat tokens from a log line (they are part of a socket's address); every line is still written."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.msg = _without_token(record.msg)
        if isinstance(record.args, tuple):
            record.args = tuple(_without_token(arg) for arg in record.args)
        return True


def log_config() -> dict[str, Any]:
    """Uvicorn's own logging with tokens hidden by every handler, and the app's log written like the server's:
    the same handler, so the same form and the same filter, from the same level up."""
    config = copy.deepcopy(LOGGING_CONFIG)
    config["filters"] = {"hide_tokens": {"()": HideTokens}}
    for handler in config["handlers"].values():
        handler["filters"] = ["hide_tokens"]
    config["loggers"][APP_LOGGER] = copy.deepcopy(config["loggers"][SERVER_LOGGER])
    return config


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="python -m armada.web", description="Run the Armada website's server.")
    parser.add_argument("--config", type=Path, help="the settings file (default: the packaged web.toml)")
    parser.add_argument("--port", type=int, help="the port to listen on instead of the config's; 0 for any free one")
    args = parser.parse_args(argv)
    cfg = load_web_config(args.config)
    uvicorn.run(
        make_app(cfg),
        host=cfg.host,
        port=cfg.port if args.port is None else args.port,
        workers=1,  # lobbies and games are in this process's memory
        proxy_headers=False,  # the app reads the forwarded address itself, when the config trusts the proxy
        ws_max_size=cfg.max_message_bytes,
        log_config=log_config(),
    )


if __name__ == "__main__":
    main()
