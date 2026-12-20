"""The store: lobbies, setup tables and games saved in the data dir, and read back when the server starts.

Each lobby has a folder named by its passcode, ``<root>/<passcode>/``, holding ``lobby.json``
(``Lobby.to_storage()``, seat tokens included), ``setup.json`` (``SetupState.to_storage()``) and, once the game
has started, ``scenario.toml`` and ``record.json`` (the game's ``GameRecord``, whose answers rebuild the game).
The hub saves after every change, so a restart or a deploy loses nothing but the answer being made.

A file is written whole to a temp file beside it, flushed to the disk, and then renamed over the old one: a
reader (or a crash) sees the old file or the new one, never half of one.

Reloading never fails on what it finds. A lobby folder that cannot be read at all is left where it is and
reported. A setup table that cannot be read sends its lobby back to fleet building. A game that cannot be
rebuilt (the rules changed under it in a deploy, or its files are damaged) is marked ended by an update; that
stage is saved, so it stays ended.

The store has no locks: the hub calls it for one lobby at a time.
"""

from __future__ import annotations

import json
import os
import shutil
from dataclasses import dataclass
from pathlib import Path
from typing import Any

from armada.engine.records import GameRecord
from armada.web.lobby import Lobby, Stage
from armada.web.room import GameRoom
from armada.web.setup_stage import SetupState

LOBBY_FILE = "lobby.json"
SETUP_FILE = "setup.json"
SCENARIO_FILE = "scenario.toml"
RECORD_FILE = "record.json"
TEMP_SUFFIX = ".tmp"  # a file being written; one left behind by a crash is removed on load
ENCODING = "utf-8"

_BEFORE_SETUP = (Stage.LOBBY, Stage.FLEETS)  # no setup table yet (or no longer, after a rematch)
_WITH_GAME = (Stage.PLAYING, Stage.FINISHED)  # the game's files are read back
_ENDED = (Stage.FINISHED, Stage.ENDED_BY_UPDATE)  # games ``prune_finished`` may delete


@dataclass(frozen=True)
class Loaded:
    """One lobby read back from the data dir."""

    lobby: Lobby
    setup: SetupState | None  # the table, while the lobby is in setup
    room: GameRoom | None  # the game, while it is being played or is finished
    problem: str | None  # what could not be read back, as a sentence; the lobby's stage already reflects it


def _is_folder_name(passcode: object) -> bool:
    """Letters and digits only: nothing that could name another folder (``..``, a path, a hidden file)."""
    return isinstance(passcode, str) and passcode.isascii() and passcode.isalnum()


def _sync_folder(folder: Path) -> None:
    """Flush a folder's list of names to the disk, where the system can (it cannot on Windows)."""
    try:
        fd = os.open(folder, os.O_RDONLY)
    except OSError:
        return
    try:
        os.fsync(fd)
    except OSError:
        pass
    finally:
        os.close(fd)


def _write(path: Path, text: str) -> None:
    """Replace ``path`` with ``text`` in one step; if anything fails, ``path`` is as it was."""
    temp = path.with_name(path.name + TEMP_SUFFIX)
    try:
        with open(temp, "w", encoding=ENCODING) as out:
            out.write(text)
            out.flush()
            os.fsync(out.fileno())
        os.replace(temp, path)
    except BaseException:
        temp.unlink(missing_ok=True)
        raise
    _sync_folder(path.parent)


def _read(path: Path) -> str:
    return path.read_text(encoding=ENCODING)


def _why(error: Exception) -> str:
    """An error as part of a sentence. A missing key's message is only the key, so the kind of error leads."""
    return f"{type(error).__name__}: {error}"


class Store:
    def __init__(self, root: Path) -> None:
        """A store on the folder ``root`` (the config's ``data_dir``); it is made when something is first saved."""
        self._root = Path(root)

    @property
    def root(self) -> Path:
        return self._root

    def _folder(self, passcode: str) -> Path:
        """The lobby's folder; ``ValueError`` for a passcode that is not a plain name, before any file is touched."""
        if not _is_folder_name(passcode):
            raise ValueError(f"a passcode is letters and digits only, got {passcode!r}")
        return self._root / passcode

    def _lobby_folders(self) -> list[Path]:
        if not self._root.is_dir():
            return []
        return sorted(p for p in self._root.iterdir() if p.is_dir() and _is_folder_name(p.name))

    # ---- saving ----

    def save_lobby(self, lobby: Lobby, setup: SetupState | None) -> None:
        """Save the lobby and, when given, its setup table.

        With no table, one saved earlier is removed while the lobby is back before setup (a rematch), and
        kept otherwise.
        """
        folder = self._folder(lobby.passcode)
        folder.mkdir(parents=True, exist_ok=True)
        if setup is not None:
            _write(folder / SETUP_FILE, json.dumps(setup.to_storage()))
        elif lobby.stage in _BEFORE_SETUP:
            (folder / SETUP_FILE).unlink(missing_ok=True)
        _write(folder / LOBBY_FILE, json.dumps(lobby.to_storage()))

    def save_game(self, passcode: str, record: GameRecord, scenario_text: str) -> None:
        """Save a game as it stands: its record, and the scenario the record is played on."""
        folder = self._folder(passcode)
        folder.mkdir(parents=True, exist_ok=True)
        _write(folder / SCENARIO_FILE, scenario_text)
        _write(folder / RECORD_FILE, record.to_json())

    def delete(self, passcode: str) -> None:
        """Remove everything saved for a lobby; nothing happens when nothing is saved."""
        folder = self._folder(passcode)
        if folder.is_dir():
            shutil.rmtree(folder)

    # ---- loading ----

    def load_all(self) -> tuple[list[Loaded], list[str]]:
        """Every saved lobby, and a sentence for each lobby folder that could not be read at all.

        Never raises for what the files hold: see the module docstring for what becomes of each kind of damage.
        """
        loaded: list[Loaded] = []
        problems: list[str] = []
        for folder in self._lobby_folders():
            for stale in folder.glob(f"*{TEMP_SUFFIX}"):
                stale.unlink(missing_ok=True)
            try:
                lobby = _read_lobby(folder)
            except Exception as error:  # whatever a damaged file raises: the other lobbies must still load
                problems.append(f"The saved lobby in folder {folder.name} could not be read ({_why(error)}).")
                continue
            loaded.append(self._load(folder, lobby))
        return loaded, problems

    def _load(self, folder: Path, lobby: Lobby) -> Loaded:
        """The lobby with its table or game; a stage that had to change is saved, so the next load agrees."""
        stage = lobby.stage
        setup: SetupState | None = None
        room: GameRoom | None = None
        problem: str | None = None
        if stage is Stage.SETUP:
            try:
                setup = SetupState.from_storage(json.loads(_read(folder / SETUP_FILE)))
            except Exception as error:  # unvalidated data: a damaged file raises whatever it raises
                problem = (f"The setup of game {lobby.passcode} could not be read back ({_why(error)}), "
                           "so the game has gone back to fleet building.")
                lobby.stage = Stage.FLEETS
                for seat in lobby.seats:  # people say they are ready again, which starts a new setup
                    seat.ready = seat.ready and seat.token is None
        elif stage in _WITH_GAME:
            try:
                room = GameRoom.from_record(GameRecord.from_json(_read(folder / RECORD_FILE)),
                                            _read(folder / SCENARIO_FILE))
            except Exception as error:  # changed rules or answers that no longer fit (ValueError), damaged files
                problem = f"Game {lobby.passcode} could not be continued after an update ({_why(error)})."
                lobby.stage = Stage.ENDED_BY_UPDATE
            else:
                if stage is Stage.PLAYING and room.over:  # stopped between saving the last answer and the stage
                    lobby.stage = Stage.FINISHED
        if lobby.stage is not stage:
            self.save_lobby(lobby, None)
        return Loaded(lobby, setup, room, problem)

    # ---- old games ----

    def prune_finished(self, keep: int) -> None:
        """Delete the oldest ended games beyond the ``keep`` saved most recently. Unfinished games are never
        touched, and neither is a folder whose lobby cannot be read."""
        if keep < 0:
            raise ValueError(f"the number of finished games to keep cannot be negative, got {keep}")
        ended: list[tuple[float, str]] = []
        for folder in self._lobby_folders():
            try:
                lobby = _read_lobby(folder)
                saved = (folder / LOBBY_FILE).stat().st_mtime
            except Exception:  # unreadable: reported by ``load_all``, and left for a person to look at
                continue
            if lobby.stage in _ENDED:
                ended.append((saved, lobby.passcode))
        ended.sort(reverse=True)
        for _, passcode in ended[keep:]:
            self.delete(passcode)


def _read_lobby(folder: Path) -> Lobby:
    """The lobby saved in ``folder``; raises for a missing or damaged file, or one saved under another passcode."""
    data: Any = json.loads(_read(folder / LOBBY_FILE))
    lobby = Lobby.from_storage(data)
    if lobby.passcode != folder.name:
        raise ValueError(f"it is the lobby of passcode {lobby.passcode!r}")
    return lobby
