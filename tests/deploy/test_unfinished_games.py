"""The count of games in play that a deploy shows before a version that changes the rules: read from a data dir
written by the real store, without changing anything in it."""

from __future__ import annotations

import random
import subprocess
import sys
from pathlib import Path

import pytest

from armada.web.config import load_web_config
from armada.web.lobby import Lobby, Settings, Stage, join, new_lobby
from armada.web.store import LOBBY_FILE, Store

DEPLOY = Path(__file__).resolve().parents[2] / "deploy"
sys.path.insert(0, str(DEPLOY))
import unfinished_games  # noqa: E402  (the deploy folder is not a package)

IN_PLAY = (Stage.SETUP, Stage.PLAYING)


@pytest.fixture
def cfg():
    return load_web_config()


@pytest.fixture
def store(tmp_path) -> Store:
    return Store(tmp_path / "data")


def _saved(store: Store, cfg, seed: int, stage: Stage) -> Lobby:
    """A lobby of two people saved at ``stage``. Only the lobby file is written: the count reads nothing else."""
    settings = Settings(cfg.default_ruleset, cfg.points_presets[0], cfg.play_area_presets[0])
    lobby, _ = new_lobby(settings, f"Host{seed}", cfg, random.Random(seed))
    join(lobby, f"Guest{seed}", cfg, random.Random(seed))
    lobby.stage = stage
    store.save_lobby(lobby, None)
    return lobby


def _snapshot(root: Path) -> dict[str, tuple[bytes, int]]:
    return {str(p.relative_to(root)): (p.read_bytes(), p.stat().st_mtime_ns) for p in root.rglob("*") if p.is_file()}


def test_counts_games_in_play_only(store, cfg):
    lobbies = {stage: _saved(store, cfg, seed, stage) for seed, stage in enumerate(Stage)}
    found = unfinished_games.find(store.root)
    assert sorted(game.stage for game in found.games) == sorted(IN_PLAY)
    assert found.unreadable == []
    for game in found.games:
        assert game.players == [seat.name for seat in lobbies[game.stage].seats]


def test_reading_changes_nothing_in_the_data_dir(store, cfg):
    for seed, stage in enumerate(Stage):
        _saved(store, cfg, seed, stage)
    before = _snapshot(store.root)
    unfinished_games.find(store.root)
    assert _snapshot(store.root) == before


def test_a_data_dir_not_made_yet_has_no_games(tmp_path):
    found = unfinished_games.find(tmp_path / "nothing-here")
    assert found.games == [] and found.unreadable == []


def test_a_damaged_lobby_is_reported_not_counted(store, cfg):
    playing = _saved(store, cfg, 1, Stage.PLAYING)
    damaged = _saved(store, cfg, 2, Stage.PLAYING)
    (store.root / damaged.passcode / LOBBY_FILE).write_text("{", encoding="utf-8")
    found = unfinished_games.find(store.root)
    assert [game.players for game in found.games] == [[seat.name for seat in playing.seats]]
    assert found.unreadable == [damaged.passcode]


def test_lines_never_show_a_passcode_or_a_token(store, cfg):
    """What a deploy prints stays in a terminal's history: names and stage only."""
    lobby = _saved(store, cfg, 1, Stage.PLAYING)
    text = "\n".join(unfinished_games.lines(unfinished_games.find(store.root)))
    assert lobby.passcode not in text
    assert all(seat.token not in text for seat in lobby.seats if seat.token)
    assert all(seat.name in text for seat in lobby.seats)


def test_command_prints_the_count_first(store, cfg):
    for seed, stage in enumerate(Stage):
        _saved(store, cfg, seed, stage)
    done = subprocess.run([sys.executable, str(DEPLOY / "unfinished_games.py"), str(store.root)],
                          capture_output=True, text=True)
    assert done.returncode == 0, done.stderr
    count, *rest = done.stdout.splitlines()
    assert int(count) == len(IN_PLAY) == len(rest)
