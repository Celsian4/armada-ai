#!/usr/bin/env python3
"""List the games in play in a data dir: ``python unfinished_games.py DATA_DIR``.

``deploy.sh`` runs this with the Python of the version that is live (the one that wrote the data dir), as the
website's user, before it deploys a version that changes the rules: a game in play is rebuilt by replaying its
saved answers, and one the new rules cannot replay is ended. It prints the number of such games on the first
line, then one line for each (who is playing and how far the game is, never its passcode or a seat token),
then one line if some saved lobbies could not be read.

A game counts from the moment its setup starts until it finishes. Lobbies still waiting or building fleets
hold no game yet, and finished games keep their saved result whatever the rules become. Nothing is written:
each ``lobby.json`` is read with the website's own ``Lobby.from_storage``, not the store's loading, which
tidies and saves as it goes.
"""

from __future__ import annotations

import json
import sys
from dataclasses import dataclass, field
from pathlib import Path

from armada.web.lobby import Lobby, Stage
from armada.web.store import ENCODING, LOBBY_FILE

IN_PLAY = (Stage.SETUP, Stage.PLAYING)
STAGE_WORDS = {Stage.SETUP: "placing ships", Stage.PLAYING: "playing"}
EMPTY_SEAT = "(empty seat)"


@dataclass(frozen=True)
class Game:
    players: list[str]  # the seats' names, host first
    stage: Stage


@dataclass(frozen=True)
class Found:
    games: list[Game] = field(default_factory=list)
    unreadable: list[str] = field(default_factory=list)  # names of lobby folders whose lobby could not be read


def find(root: Path) -> Found:
    """The games in play saved under ``root`` (the website's data dir), and the lobby folders that could not be
    read. A data dir that does not exist yet has neither."""
    found = Found()
    if not root.is_dir():
        return found
    for folder in sorted(p for p in root.iterdir() if p.is_dir() and (p / LOBBY_FILE).exists()):
        try:
            lobby = Lobby.from_storage(json.loads((folder / LOBBY_FILE).read_text(encoding=ENCODING)))
        except Exception:  # damaged in whatever way: the website reports it in its own log when it starts
            found.unreadable.append(folder.name)
            continue
        if lobby.stage in IN_PLAY:
            found.games.append(Game([seat.name or EMPTY_SEAT for seat in lobby.seats], lobby.stage))
    return found


def lines(found: Found) -> list[str]:
    """What the deploy prints: the count, each game, and a word about lobbies that could not be read."""
    out = [str(len(found.games))]
    out += [f"  {' against '.join(game.players)} ({STAGE_WORDS[game.stage]})" for game in found.games]
    if found.unreadable:
        out.append(f"  ({len(found.unreadable)} saved lobbies could not be read and are not counted.)")
    return out


def main(argv: list[str]) -> int:
    if len(argv) != 1:
        print("usage: unfinished_games.py DATA_DIR", file=sys.stderr)
        return 2
    print("\n".join(lines(find(Path(argv[0])))))
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))
