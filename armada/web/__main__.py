"""``python -m armada.web [--config PATH] [--port N]``: run the website's server.

One process with one worker: every lobby and game lives in its memory. The address to listen on comes from the
config; ``--port`` replaces the config's port (``0`` takes any free one).

The server's log names each request's address, and a socket's address carries the seat's secret token, so the
token is struck from every log line before it is written.
"""

from __future__ import annotations

import argparse
import copy
import logging
import re
from pathlib import Path
from typing import Any

import uvicorn
from uvicorn.config import LOGGING_CONFIG

from armada.web.app import TOKEN_PARAM, make_app
from armada.web.config import load_web_config

HIDDEN = "hidden"
_TOKEN = re.compile(rf"(\b{TOKEN_PARAM}=)[^&\s\"']+")


def _without_token(value: object) -> object:
    return _TOKEN.sub(rf"\g<1>{HIDDEN}", value) if isinstance(value, str) else value


class HideTokens(logging.Filter):
    """Strike seat tokens from a log line (they are part of a socket's address); every line is still written."""

    def filter(self, record: logging.LogRecord) -> bool:
        record.msg = _without_token(record.msg)
        if isinstance(record.args, tuple):
            record.args = tuple(_without_token(arg) for arg in record.args)
        return True


def log_config() -> dict[str, Any]:
    """Uvicorn's own logging, with tokens hidden by every handler."""
    config = copy.deepcopy(LOGGING_CONFIG)
    config["filters"] = {"hide_tokens": {"()": HideTokens}}
    for handler in config["handlers"].values():
        handler["filters"] = ["hide_tokens"]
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
