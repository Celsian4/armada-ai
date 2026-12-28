"""The store: lobbies, setup tables and games saved in the data dir, and read back when the server starts.

Each lobby has a folder named by its passcode, ``<root>/<passcode>/``, holding ``lobby.json``
(``Lobby.to_storage()``, seat tokens included), ``setup.json`` (``SetupState.to_storage()``), once the game
has started ``scenario.toml``, ``record.json`` (the game's ``GameRecord``, whose answers rebuild the game) and, once a
player's time has run out, ``timeouts.json`` (``GameRoom.timeouts``: at which of those answers, for the battle log),
and once it has finished ``summary.json`` (the summary the players were shown). The hub saves after every
change, so a restart or a deploy loses nothing but the answer being made. A lobby saved back before setup (a
rematch) has the files of its last game removed, so they are never taken for the next game's.

A file is written whole to a temp file beside it, flushed to the disk, and then renamed over the old one: a
reader (or a crash) sees the old file or the new one, never half of one. Lobby folders and the files in them
are made for the server's user alone, because ``lobby.json`` holds the seat tokens.

Reloading never fails on what it finds. A lobby folder that cannot be read at all is left where it is and
reported. A setup table that cannot be read sends its lobby back to fleet building. A game in play that cannot
be rebuilt (the rules changed under it in a deploy, or its files are damaged) is marked ended by an update; that
stage is saved, so it stays ended. A finished game that cannot be rebuilt stays finished when its summary was
saved: the players keep their result, though the game can no longer be replayed. A summary that cannot be read
counts as not saved. Timeouts that cannot be read, or that were never saved, count as none: the game is whole without
them. Those beside a game without a move timer are not its own and are not read. A disk error while tidying a lobby's
folder or saving a corrected stage is reported too.
A game's ships take their names from its lobby; a lobby saved before ships could be named has none. A lobby saved
before its settings held the rules' feature switches takes those of its game's record when it has a game that can be
rebuilt, and the rules' defaults otherwise. One saved before games could have a move timer has none. A lobby or a setup
table saved before there were squadrons has none, and the table goes on with the turn its ships are at.

Old games. ``prune_finished`` keeps the most recently saved ended games and deletes the rest; ``prune_idle``
deletes unfinished games in which nothing has been saved for a while. Both say which passcodes they deleted, and
spare the ones they are told to (games someone is connected to).

The store has no locks: the hub calls it for one lobby at a time.
"""

from __future__ import annotations

import json
import os
import shutil
from collections.abc import Collection, Sequence
from dataclasses import dataclass, replace
from pathlib import Path
from typing import Any

from armada.engine.records import GameRecord, record_switches
from armada.web.lobby import Lobby, Stage, clear_ready, ship_names
from armada.web.room import GameRoom
from armada.web.setup_stage import SetupState

LOBBY_FILE = "lobby.json"
SETUP_FILE = "setup.json"
SCENARIO_FILE = "scenario.toml"
RECORD_FILE = "record.json"
TIMEOUTS_FILE = "timeouts.json"
SUMMARY_FILE = "summary.json"
TEMP_SUFFIX = ".tmp"  # a file being written; one left behind by a crash is removed on load
ENCODING = "utf-8"
FOLDER_MODE = 0o700  # a lobby's folder: the server's user only
FILE_MODE = 0o600  # a saved file: the server's user only (``lobby.json`` holds the seat tokens)

_BEFORE_SETUP = (Stage.LOBBY, Stage.FLEETS)  # no setup table yet (or no longer, after a rematch)
_WITH_GAME = (Stage.PLAYING, Stage.FINISHED)  # the game's files are read back
# Of one game; the next game must not find them.
_GAME_FILES = (RECORD_FILE, SCENARIO_FILE, TIMEOUTS_FILE, SUMMARY_FILE)
_ENDED = (Stage.FINISHED, Stage.ENDED_BY_UPDATE)  # games ``prune_finished`` may delete


@dataclass(frozen=True)
class Loaded:
    """One lobby read back from the data dir."""

    lobby: Lobby
    setup: SetupState | None  # the table, while the lobby is in setup
    room: GameRoom | None  # the game, while it is being played or is finished
    problem: str | None  # what went wrong, as sentences for the log; the lobby's stage already reflects it
    summary: dict[str, Any] | None = None  # the saved summary of a finished game; None when there is none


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
        with os.fdopen(os.open(temp, os.O_WRONLY | os.O_CREAT | os.O_TRUNC, FILE_MODE), "w",
                       encoding=ENCODING) as out:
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


def _read_summary(folder: Path) -> dict[str, Any] | None:
    """The summary saved in ``folder``; None when there is none or it cannot be read."""
    try:
        data: Any = json.loads(_read(folder / SUMMARY_FILE))
    except Exception:  # missing, or damaged in whatever way
        return None
    return data if isinstance(data, dict) else None


def _read_timeouts(folder: Path) -> tuple[int, ...]:
    """The timeouts saved in ``folder``; none when they were never saved or are not a list of answer indexes."""
    try:
        data: Any = json.loads(_read(folder / TIMEOUTS_FILE))
    except Exception:  # missing, or damaged in whatever way
        return ()
    if not isinstance(data, list) or not all(type(index) is int and index >= 0 for index in data):
        return ()
    return tuple(data)


def _remove_game_files(folder: Path) -> None:
    for name in _GAME_FILES:
        (folder / name).unlink(missing_ok=True)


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

    def _made_folder(self, passcode: str) -> Path:
        """The lobby's folder, made if it is not there yet."""
        folder = self._folder(passcode)
        self._root.mkdir(parents=True, exist_ok=True)
        folder.mkdir(mode=FOLDER_MODE, exist_ok=True)
        return folder

    def _lobby_folders(self) -> list[Path]:
        if not self._root.is_dir():
            return []
        return sorted(p for p in self._root.iterdir() if p.is_dir() and _is_folder_name(p.name))

    # ---- saving ----

    def save_lobby(self, lobby: Lobby, setup: SetupState | None) -> None:
        """Save the lobby and, when given, its setup table.

        While the lobby is back before setup (a rematch), what was saved of its last game is removed: the
        table (unless one is given), the record, the scenario, the timeouts and the summary. From setup on they are
        kept.
        The lobby is written first, so a stop in between leaves files nobody reads, which the next load removes.
        """
        folder = self._made_folder(lobby.passcode)
        if setup is not None:
            _write(folder / SETUP_FILE, json.dumps(setup.to_storage()))
        _write(folder / LOBBY_FILE, json.dumps(lobby.to_storage()))
        if lobby.stage in _BEFORE_SETUP:
            if setup is None:
                (folder / SETUP_FILE).unlink(missing_ok=True)
            _remove_game_files(folder)

    def save_game(self, passcode: str, record: GameRecord, scenario_text: str, timeouts: Sequence[int] = ()) -> None:
        """Save a game as it stands: its record, the scenario the record is played on, and the room's ``timeouts``
        when it has any.

        The record is written last: after a stop in between, the timeouts may name an answer the record does not
        have, which a room made from them ignores."""
        folder = self._made_folder(passcode)
        _write(folder / SCENARIO_FILE, scenario_text)
        if timeouts:
            _write(folder / TIMEOUTS_FILE, json.dumps(list(timeouts)))
        else:
            (folder / TIMEOUTS_FILE).unlink(missing_ok=True)
        _write(folder / RECORD_FILE, record.to_json())

    def save_summary(self, passcode: str, summary: dict[str, Any]) -> None:
        """Save the summary of a finished game, so its players keep their result even when a later update
        means the game can no longer be replayed. The hub calls this once, when the game finishes."""
        _write(self._made_folder(passcode) / SUMMARY_FILE, json.dumps(summary))

    def delete(self, passcode: str) -> None:
        """Remove everything saved for a lobby; nothing happens when nothing is saved."""
        folder = self._folder(passcode)
        if folder.is_dir():
            shutil.rmtree(folder)

    # ---- loading ----

    def load_all(self) -> tuple[list[Loaded], list[str]]:
        """Every saved lobby, and sentences for the log about lobby folders: one for each that could not be
        read at all (its lobby is not among those returned), or that could not be tidied (its lobby is).

        Never raises for what a lobby's folder holds or for a disk error in it: see the module docstring for
        what becomes of each kind of damage.
        """
        loaded: list[Loaded] = []
        problems: list[str] = []
        for folder in self._lobby_folders():
            try:
                for stale in folder.glob(f"*{TEMP_SUFFIX}"):
                    stale.unlink(missing_ok=True)
            except OSError as error:
                problems.append(f"A half-written file in the folder of lobby {folder.name} could not be removed "
                                f"({_why(error)}).")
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
        summary: dict[str, Any] | None = None
        if stage is Stage.SETUP:
            try:
                setup = SetupState.from_storage(json.loads(_read(folder / SETUP_FILE)))
            except Exception as error:  # unvalidated data: a damaged file raises whatever it raises
                problem = (f"The setup of game {lobby.passcode} could not be read back ({_why(error)}), "
                           "so the game has gone back to fleet building.")
                lobby.stage = Stage.FLEETS
                clear_ready(lobby)  # people say they are ready again, which starts a new setup
        elif stage in _WITH_GAME:
            try:
                record = GameRecord.from_json(_read(folder / RECORD_FILE))
                # Without a timer nobody's time ran out: a file there is the last game's, left by a rematch started
                # under a version that did not know of timeouts.
                timeouts = () if lobby.settings.move_seconds is None else _read_timeouts(folder)
                room = GameRoom.from_record(record, _read(folder / SCENARIO_FILE), names=ship_names(lobby),
                                            timeouts=timeouts)
            except Exception as error:  # changed rules or answers that no longer fit (ValueError), damaged files
                summary = _read_summary(folder) if stage is Stage.FINISHED else None
                if summary is not None:  # the players keep their result
                    problem = (f"The finished game {lobby.passcode} can no longer be replayed ({_why(error)}); "
                               "its saved summary is still shown.")
                else:
                    problem = (f"The saved game {lobby.passcode} could not be read back ({_why(error)}), "
                               "so it has been ended.")
                    lobby.stage = Stage.ENDED_BY_UPDATE
            else:
                if lobby.settings.features is None:  # saved before switches were settings: the record has them
                    ref = record.ruleset_ref or record.ruleset_id
                    lobby.settings = replace(lobby.settings, features=record_switches(record, ref))
                if stage is Stage.PLAYING and room.over:  # stopped between saving the last answer and the stage
                    lobby.stage = Stage.FINISHED
                if lobby.stage is Stage.FINISHED:
                    summary = _read_summary(folder)
        try:
            if lobby.stage is not stage:
                self.save_lobby(lobby, None)
            elif stage in _BEFORE_SETUP:  # left by a stop between a rematch's lobby save and its tidying
                _remove_game_files(folder)
        except OSError as error:
            unsaved = (f"What changed for lobby {lobby.passcode} on loading could not be saved ({_why(error)}), "
                       "so the next start will find it as this one did.")
            problem = unsaved if problem is None else f"{problem} {unsaved}"
        return Loaded(lobby, setup, room, problem, summary)

    # ---- old games ----

    def _saved_lobbies(self) -> list[tuple[Path, Lobby]]:
        """Each lobby folder with its lobby; a folder whose lobby cannot be read is left out (``load_all``
        reports it, and it is left for a person to look at)."""
        found = []
        for folder in self._lobby_folders():
            try:
                found.append((folder, _read_lobby(folder)))
            except Exception:
                continue
        return found

    def prune_finished(self, keep: int, spare: Collection[str] = ()) -> list[str]:
        """Delete the oldest ended games beyond the ``keep`` saved most recently, except those whose passcode is
        in ``spare``; the passcodes deleted. Unfinished games are never touched, and neither is a folder whose
        lobby cannot be read."""
        if keep < 0:
            raise ValueError(f"the number of finished games to keep cannot be negative, got {keep}")
        ended: list[tuple[float, str]] = []
        for folder, lobby in self._saved_lobbies():
            try:
                saved = (folder / LOBBY_FILE).stat().st_mtime
            except OSError:
                continue
            if lobby.stage in _ENDED:
                ended.append((saved, lobby.passcode))
        ended.sort(reverse=True)
        gone = [passcode for _, passcode in ended[keep:] if passcode not in spare]
        for passcode in gone:
            self.delete(passcode)
        return gone

    def prune_idle(self, idle_seconds: float, now: float, spare: Collection[str] = ()) -> list[str]:
        """Delete every unfinished game (lobby, fleets, setup or playing) in whose folder nothing has been saved
        for ``idle_seconds`` or more before ``now`` (seconds since the epoch, as file times are), except those
        whose passcode is in ``spare``; the passcodes deleted. A folder whose lobby cannot be read is left."""
        gone = []
        for folder, lobby in self._saved_lobbies():
            if lobby.stage in _ENDED or lobby.passcode in spare:
                continue
            try:
                touched = max(saved.stat().st_mtime for saved in folder.iterdir())
            except (OSError, ValueError):
                continue
            if now - touched >= idle_seconds:
                gone.append(lobby.passcode)
        for passcode in gone:
            self.delete(passcode)
        return gone


def _read_lobby(folder: Path) -> Lobby:
    """The lobby saved in ``folder``; raises for a missing or damaged file, or one saved under another passcode."""
    data: Any = json.loads(_read(folder / LOBBY_FILE))
    lobby = Lobby.from_storage(data)
    if lobby.passcode != folder.name:
        raise ValueError(f"it is the lobby of passcode {lobby.passcode!r}")
    return lobby
