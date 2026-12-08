"""``python -m armada.display``: start the display server and open the page."""

from __future__ import annotations

import argparse
import sys
import warnings
import webbrowser
from collections.abc import Sequence
from pathlib import Path

from armada.data.config import UnconfirmedMeasurementWarning
from armada.display.config import load_display_config
from armada.display.server import (DEFAULT_RULESET, DEFAULT_SCENARIO, DEFAULT_SEED, DEFAULT_SEATS, DisplayServer,
                                   make_server)
from armada.display.session import Session
from armada.engine.records import GameRecord
from armada.rulesets.loader import RulesetError


def serve(server: DisplayServer) -> None:
    """Handle requests until the server is shut down."""
    server.serve_forever()


def main(argv: Sequence[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python -m armada.display", description="Armada game display")
    ap.add_argument("--scenario", default=DEFAULT_SCENARIO)
    ap.add_argument("--ruleset", default=DEFAULT_RULESET)
    ap.add_argument("--seed", type=int, default=DEFAULT_SEED)
    ap.add_argument("--seats", nargs="+", default=None, metavar="NAME",
                    help=f"default: {' '.join(DEFAULT_SEATS)}, or the record's seats with --record")
    ap.add_argument("--with", dest="with_", action="append", default=[], metavar="NAME", help="switch a feature on")
    ap.add_argument("--without", action="append", default=[], metavar="NAME", help="switch a feature off")
    ap.add_argument("--record", type=Path, help="load this saved game instead of starting a new one")
    ap.add_argument("--port", type=int, help="default: the configured port, or a free one if it is taken")
    ap.add_argument("--no-browser", action="store_true")
    args = ap.parse_args(argv)
    if args.record is not None and (args.with_ or args.without):
        ap.error("--with and --without cannot be used with --record: a record replays with its own switches")
    config = load_display_config()
    try:
        with warnings.catch_warnings(record=True) as caught:
            warnings.simplefilter("always", UnconfirmedMeasurementWarning)
            if args.record is not None:
                session = Session.from_record(GameRecord.from_json(args.record.read_text()), config, args.seats)
            else:
                features = {**dict.fromkeys(args.with_, True), **dict.fromkeys(args.without, False)}
                if both := sorted(set(args.with_) & set(args.without)):
                    raise ValueError(f"feature {both[0]!r} is both switched on and off")
                session = Session.new(args.ruleset, args.scenario, args.seed, args.seats or DEFAULT_SEATS, config,
                                      features=features)
        for w in caught:  # anything but the placeholder note keeps its normal warning
            if not issubclass(w.category, UnconfirmedMeasurementWarning):
                warnings.warn_explicit(w.message, w.category, w.filename, w.lineno)
        placeholders = sum(issubclass(w.category, UnconfirmedMeasurementWarning) for w in caught)
        if placeholders:
            print(f"note: {placeholders} measurements are placeholders (confirmed = false)", flush=True)
        warnings.filterwarnings("ignore", category=UnconfirmedMeasurementWarning)  # New game / Load: already noted
    except (ValueError, KeyError, OSError, RulesetError) as e:
        print(f"armada.display: {e}", file=sys.stderr)
        return 2
    server = make_server(config, args.port, session)
    try:
        url = f"http://{server.server_address[0]}:{server.server_address[1]}/"
        print(f"Armada display at {url}", flush=True)
        if not args.no_browser:
            webbrowser.open(url)
        try:
            serve(server)
        except KeyboardInterrupt:
            pass
    finally:
        server.server_close()
    return 0


if __name__ == "__main__":
    sys.exit(main())
