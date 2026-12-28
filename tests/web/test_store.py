"""The store: every stage survives a restart, writes are atomic, and bad or outdated files never stop a reload."""

from __future__ import annotations

import gzip
import json
import os
import random
import stat
from dataclasses import replace

import pytest

from armada.data.config import load_measurements
from armada.engine.records import record_switches
from armada.rules.compiler import load_ruleset
from armada.rulesets.loader import list_features
from armada.scenarios.scenario import scenario_from_text, scenario_to_toml
from armada.seats.registry import HUMAN, seat_names
from armada.web.config import load_web_config
from armada.web.fleets import auto_fleet, fleet_rules
from armada.web.lobby import (GUEST_SEAT, SQUADRONS, Lobby, Settings, Stage, join, new_lobby, play_area, set_bot,
                              set_fleet, set_ready, ship_names)
from armada.web.replay import replays
from armada.web.room import GameRoom
from armada.web.setup_stage import SetupState, auto_place, place_squadron, start_setup, to_scenario
from armada.web.stats import summary as summary_of
from armada.web.store import (FILE_MODE, FOLDER_MODE, LOBBY_FILE, RECORD_FILE, SCENARIO_FILE, SETUP_FILE,
                              SUMMARY_FILE, TEMP_SUFFIX, TIMEOUTS_FILE, Loaded, Store)
from tests.engine.ship_only_games import DATA_DIR as SHIP_ONLY_GAMES

SEED = 3
BOT = "random"
NOT_PASSCODES = ["", "..", "../AB", "AB/CD", "AB CD", ".", "AB.CD", "a\\b", "AB\x00"]
SUMMARY = {"winner": 0, "scores": [120, 45], "rounds": [{"round": 1, "damage": [3, 1]}]}  # the store does not
# look inside a summary: any JSON object stands for the hub's
NOT_SUMMARIES = ["", "{", "[]", "null", '"text"', "3", "\ufffd\x00"]


@pytest.fixture
def cfg():
    return load_web_config()


@pytest.fixture
def store(tmp_path) -> Store:
    return Store(tmp_path / "data")


# ---- real lobbies at each stage ----

def _fleet(lobby: Lobby, faction: str) -> tuple[str, ...]:
    return auto_fleet(faction, lobby.settings.points_limit, fleet_rules(lobby.settings.ruleset))


def _lobby(cfg, seed: int = SEED) -> tuple[Lobby, str]:
    """A lobby waiting for its second player, and the host's token. It has no move timer."""
    settings = Settings(cfg.default_ruleset, cfg.points_presets[0], cfg.play_area_presets[0])
    return new_lobby(settings, "Carter", cfg, random.Random(seed))


def _fleets_lobby(cfg, seed: int = SEED) -> tuple[Lobby, tuple[str, str]]:
    """A lobby with two people building fleets, and their tokens."""
    lobby, host = _lobby(cfg, seed)
    return lobby, (host, join(lobby, "Sam", cfg, random.Random(seed)))


def _setup_lobby(cfg, seed: int = SEED, bot: str | None = None) -> tuple[Lobby, SetupState]:
    """A lobby in setup (the guest a person, or ``bot``) with the obstacles down and one ship placed."""
    factions = fleet_rules(cfg.default_ruleset).factions
    if bot is None:
        lobby, tokens = _fleets_lobby(cfg, seed)
    else:
        lobby, host = _lobby(cfg, seed)
        set_bot(lobby, host, GUEST_SEAT, bot, factions[GUEST_SEAT])
        tokens = (host,)
    for token, faction in zip(tokens, factions):
        set_fleet(lobby, token, faction, _fleet(lobby, faction), cfg)
        set_ready(lobby, token, True)
    assert lobby.stage is Stage.SETUP
    setup = start_setup(lobby.settings.ruleset, play_area(lobby.settings, load_measurements()),
                        [seat.fleet for seat in lobby.seats], lobby.seed, cfg)
    return lobby, auto_place(setup, setup.to_place, lobby.seed)


def _playing_lobby(cfg, seed: int = SEED, bot: str | None = None) -> tuple[Lobby, SetupState, GameRoom]:
    """A lobby whose game has just started."""
    lobby, setup = _setup_lobby(cfg, seed, bot)
    while setup.to_place is not None:
        setup = auto_place(setup, setup.to_place, lobby.seed)
    scenario = to_scenario(setup)
    room = GameRoom(load_ruleset(lobby.settings.ruleset), scenario, scenario_to_toml(scenario), lobby.seed,
                    [seat.bot or HUMAN for seat in lobby.seats])
    lobby.stage = Stage.PLAYING
    return lobby, setup, room


def _step(room: GameRoom, pick: random.Random) -> None:
    """One answer: a bot's own, or a random option for a person."""
    if room.bot_to_move:
        room.bot_move()
    else:
        options = room.game.current().options
        room.answer(room.waiting_on, pick.randrange(len(options)), room.answered)


def _play(room: GameRoom, until=lambda room: False) -> None:
    pick = random.Random(SEED)
    while not room.over and not until(room):
        _step(room, pick)


def _save(store: Store, lobby: Lobby, setup: SetupState | None = None, room: GameRoom | None = None) -> None:
    store.save_lobby(lobby, setup)
    if room is not None:
        store.save_game(lobby.passcode, room.record(), room.scenario_text)


def _only(store: Store) -> Loaded:
    """The one saved lobby, read back by a new store on the same folder (as after a restart)."""
    loaded, problems = Store(store.root).load_all()
    assert problems == [] and len(loaded) == 1
    return loaded[0]


def _folder(store: Store, lobby: Lobby):
    return store.root / lobby.passcode


def _finished_lobby(cfg, store: Store, seed: int = SEED, summary: bool = True) -> tuple[Lobby, GameRoom]:
    """A game played to its end against a bot and saved as the hub saves it, with or without its summary."""
    lobby, setup, room = _playing_lobby(cfg, seed, bot=BOT)
    _play(room)
    lobby.stage = Stage.FINISHED
    _save(store, lobby, setup, room)
    if summary:
        store.save_summary(lobby.passcode, SUMMARY)
    return lobby, room


# ---- round trips ----

def test_nothing_saved_loads_nothing(store):
    assert store.load_all() == ([], [])


def test_round_trip_each_stage(cfg, store):
    waiting, _ = _lobby(cfg, seed=1)
    building, _ = _fleets_lobby(cfg, seed=2)
    placing, setup = _setup_lobby(cfg, seed=3)
    playing, played_setup, live = _playing_lobby(cfg, seed=4)
    _play(live, until=lambda room: room.answered >= 12)
    finished, _, done = _playing_lobby(cfg, seed=5, bot=BOT)
    _play(done)
    finished.stage = Stage.FINISHED
    assert waiting.stage is Stage.LOBBY and building.stage is Stage.FLEETS and not live.over and done.over
    _save(store, waiting)
    _save(store, building)
    _save(store, placing, setup)
    _save(store, playing, played_setup, live)
    _save(store, finished, None, done)

    loaded, problems = Store(store.root).load_all()
    assert problems == []
    by_code = {entry.lobby.passcode: entry for entry in loaded}
    assert len(by_code) == len(loaded) == 5
    for lobby in (waiting, building, placing, playing, finished):
        back = by_code[lobby.passcode]
        assert back.lobby == lobby and back.problem is None  # tokens and seed included
    assert by_code[placing.passcode].setup == setup
    for lobby in (waiting, building, placing):
        assert by_code[lobby.passcode].room is None
    for lobby in (waiting, building, playing, finished):
        assert by_code[lobby.passcode].setup is None
    for lobby, room in ((playing, live), (finished, done)):
        back_room = by_code[lobby.passcode].room
        assert back_room.record() == room.record() and back_room.scenario_text == room.scenario_text
        assert back_room.over == room.over and back_room.seats == room.seats
        for player in range(len(room.seats)):
            assert back_room.view(player) == room.view(player)


def test_saving_again_replaces_what_was_saved(cfg, store):
    lobby, setup, room = _playing_lobby(cfg)
    _save(store, lobby, setup, room)
    _play(room, until=lambda room: room.answered >= 8)
    _save(store, lobby, setup, room)
    assert _only(store).room.record() == room.record()


def test_playing_with_a_finished_record_loads_as_finished(cfg, store):
    """The server stopped after the last answer was saved but before the lobby's stage was."""
    lobby, setup, room = _playing_lobby(cfg, bot=BOT)
    _play(room)
    _save(store, lobby, setup, room)
    back = _only(store)
    assert back.lobby.stage is Stage.FINISHED and back.room.over and back.problem is None
    assert _only(store).lobby.stage is Stage.FINISHED  # the corrected stage was saved


def test_finished_game_loads_with_its_saved_summary(cfg, store):
    lobby, room = _finished_lobby(cfg, store)
    back = _only(store)
    assert back.lobby == lobby and back.problem is None
    assert back.room.record() == room.record() and back.summary == SUMMARY


def test_finished_game_with_no_saved_summary_loads_without_one(cfg, store):
    lobby, room = _finished_lobby(cfg, store, summary=False)
    back = _only(store)
    assert back.lobby == lobby and back.room.over and back.summary is None and back.problem is None


def test_summary_is_only_returned_for_a_finished_game(cfg, store):
    lobby, setup, room = _playing_lobby(cfg)
    _save(store, lobby, setup, room)
    store.save_summary(lobby.passcode, SUMMARY)  # not something the hub does: a game in play has no summary
    assert _only(store).summary is None


def test_playing_with_a_finished_record_loads_with_its_saved_summary(cfg, store):
    """The server stopped after the summary was saved but before the lobby's stage was."""
    lobby, setup, room = _playing_lobby(cfg, bot=BOT)
    _play(room)
    _save(store, lobby, setup, room)
    store.save_summary(lobby.passcode, SUMMARY)
    back = _only(store)
    assert back.lobby.stage is Stage.FINISHED and back.room.over and back.summary == SUMMARY
    assert back.problem is None


def test_saving_a_summary_again_replaces_it(cfg, store):
    lobby, _ = _finished_lobby(cfg, store)
    newer = {**SUMMARY, "winner": 1}
    store.save_summary(lobby.passcode, newer)
    assert _only(store).summary == newer


def _timed_out_lobby(cfg, store) -> tuple[Lobby, GameRoom]:
    """A game with a move timer in play, saved, in which both people ran out of time setting their first dials."""
    lobby, setup, room = _playing_lobby(cfg)
    lobby.settings = replace(lobby.settings, move_seconds=cfg.move_timer_min_s)
    for _ in room.seats:
        room.time_out(room.waiting_on, "squadron")
    assert len(room.timeouts) == 2
    store.save_lobby(lobby, setup)
    store.save_game(lobby.passcode, room.record(), room.scenario_text, room.timeouts)
    return lobby, room


def test_a_game_with_timeouts_loads_with_them(cfg, store):
    _, room = _timed_out_lobby(cfg, store)
    back = _only(store).room
    assert back.timeouts == room.timeouts and all(back.view(player) == room.view(player) for player in (0, 1))


def test_timeouts_are_a_file_only_when_there_are_any(cfg, store):
    lobby, room = _timed_out_lobby(cfg, store)
    path = _folder(store, lobby) / TIMEOUTS_FILE
    assert json.loads(path.read_text(encoding="utf-8")) == list(room.timeouts)
    store.save_game(lobby.passcode, room.record(), room.scenario_text)  # none now: the old file must not stay
    assert not path.exists() and _only(store).room.timeouts == ()
    store.save_game(lobby.passcode, room.record(), room.scenario_text)
    assert not path.exists()


def test_a_game_saved_before_there_were_timeouts_loads_without_any(cfg, store):
    lobby, room = _timed_out_lobby(cfg, store)
    (_folder(store, lobby) / TIMEOUTS_FILE).unlink()
    back = _only(store)
    assert back.problem is None and back.room.timeouts == () and back.room.record() == room.record()


@pytest.mark.parametrize("damaged", ["", "{", "{}", "null", "3", '"0"', '["0"]', "[true]", "[1.0]", "[null]", "[[0]]",
                                     "[0, -1]", "[1000000]", "\ufffd\x00"])
def test_a_game_whose_timeouts_cannot_be_read_loads_without_any(cfg, store, damaged):
    lobby, room = _timed_out_lobby(cfg, store)
    (_folder(store, lobby) / TIMEOUTS_FILE).write_text(damaged, encoding="utf-8")
    back = _only(store)
    assert back.problem is None and back.lobby.stage is Stage.PLAYING
    assert back.room.timeouts == () and back.room.record() == room.record()


def test_a_game_without_a_move_timer_loads_without_timeouts(cfg, store):
    """A rematch started under the version before move timers: it saved the lobby without one, and left the last
    game's timeouts, which it did not know, beside the new record."""
    lobby, room = _timed_out_lobby(cfg, store)
    path = _folder(store, lobby) / LOBBY_FILE
    saved = json.loads(path.read_text(encoding="utf-8"))
    del saved["settings"]["move_seconds"]
    path.write_text(json.dumps(saved), encoding="utf-8")
    assert (path.parent / TIMEOUTS_FILE).exists()
    back = _only(store)
    assert back.problem is None and back.room.record() == room.record()
    assert back.room.timeouts == () and not any(line["kind"] == "time_ran_out" for line in back.room.view(0)["log"])


def test_rematch_drops_the_old_game(cfg, store):
    """A stop between "the rematch's lobby saved as playing" and its first game save must not bring the
    previous game back as the new one's result."""
    lobby, _ = _finished_lobby(cfg, store)
    folder = _folder(store, lobby)
    lobby.stage = Stage.FLEETS
    store.save_lobby(lobby, None)
    assert [p.name for p in folder.iterdir()] == [LOBBY_FILE]
    back = _only(store)
    assert back.lobby.stage is Stage.FLEETS and back.room is None and back.summary is None

    lobby.stage = Stage.PLAYING
    store.save_lobby(lobby, None)
    back = _assert_ended(store, lobby)  # as any game in play with no record: not the old finished game
    assert back.summary is None


@pytest.mark.parametrize("stage", [Stage.LOBBY, Stage.FLEETS])
def test_lobby_saved_before_setup_has_no_game_files(cfg, store, stage):
    lobby, _ = _finished_lobby(cfg, store)
    lobby.stage = stage
    store.save_lobby(lobby, None)
    assert [p.name for p in _folder(store, lobby).iterdir()] == [LOBBY_FILE]


def test_game_files_left_by_a_stop_during_a_rematch_are_removed_on_load(cfg, store):
    """The rematch's lobby was saved, and the server stopped before the old game's files were removed."""
    lobby, room = _finished_lobby(cfg, store)
    lobby.stage = Stage.FLEETS
    store.save_lobby(lobby, None)
    store.save_game(lobby.passcode, room.record(), room.scenario_text)  # the old files, as if never removed
    store.save_summary(lobby.passcode, SUMMARY)
    back = _only(store)
    assert back.lobby == lobby and back.room is None and back.summary is None and back.problem is None
    assert [p.name for p in _folder(store, lobby).iterdir()] == [LOBBY_FILE]


@pytest.mark.parametrize("stage", [Stage.SETUP, Stage.PLAYING, Stage.FINISHED, Stage.ENDED_BY_UPDATE])
def test_saving_a_lobby_from_setup_on_keeps_the_game_files(cfg, store, stage):
    lobby, _ = _finished_lobby(cfg, store)
    before = sorted(p.name for p in _folder(store, lobby).iterdir())
    lobby.stage = stage
    store.save_lobby(lobby, None)
    assert sorted(p.name for p in _folder(store, lobby).iterdir()) == before


def test_rematch_drops_the_old_setup(cfg, store):
    lobby, setup = _setup_lobby(cfg)
    store.save_lobby(lobby, setup)
    lobby.stage = Stage.FLEETS
    store.save_lobby(lobby, None)
    assert not (_folder(store, lobby) / SETUP_FILE).exists()
    back = _only(store)
    assert back.lobby.stage is Stage.FLEETS and back.setup is None and back.problem is None


def test_saving_a_game_in_play_keeps_its_setup_file(cfg, store):
    lobby, setup, room = _playing_lobby(cfg)
    _save(store, lobby, setup, room)
    store.save_lobby(lobby, None)
    assert (_folder(store, lobby) / SETUP_FILE).exists()


def test_delete(cfg, store):
    gone, _ = _lobby(cfg, seed=1)
    kept, _ = _lobby(cfg, seed=2)
    _save(store, gone)
    _save(store, kept)
    store.save_summary(gone.passcode, SUMMARY)
    store.delete(gone.passcode)
    store.delete(gone.passcode)  # nothing left to delete: no error
    assert not _folder(store, gone).exists()
    assert _only(store).lobby == kept


# ---- passcodes are folder names ----

@pytest.mark.parametrize("bad", NOT_PASSCODES)
def test_passcode_that_is_not_a_plain_name_is_refused(cfg, store, tmp_path, bad):
    lobby, setup, room = _playing_lobby(cfg)
    lobby.passcode = bad
    before = sorted(tmp_path.rglob("*"))
    with pytest.raises(ValueError):
        store.save_lobby(lobby, setup)
    with pytest.raises(ValueError):
        store.save_game(bad, room.record(), room.scenario_text)
    with pytest.raises(ValueError):
        store.save_summary(bad, SUMMARY)
    with pytest.raises(ValueError):
        store.delete(bad)
    assert sorted(tmp_path.rglob("*")) == before  # nothing was written or removed anywhere


def test_delete_cannot_leave_the_data_dir(cfg, store, tmp_path):
    lobby, _ = _lobby(cfg)
    _save(store, lobby)
    outside = tmp_path / "outside"
    outside.mkdir()
    for bad in ("..", "../outside", str(outside)):
        with pytest.raises(ValueError):
            store.delete(bad)
    assert outside.exists() and _folder(store, lobby).exists()


def test_other_things_in_the_data_dir_are_ignored(cfg, store):
    lobby, _ = _lobby(cfg)
    _save(store, lobby)
    (store.root / "notes.txt").write_text("not a lobby")
    (store.root / ".hidden").mkdir()
    (store.root / "not a passcode").mkdir()
    assert _only(store).lobby == lobby


# ---- atomic writes ----

def test_atomic_write_leaves_old_file_on_crash(cfg, store, monkeypatch):
    lobby, tokens = _fleets_lobby(cfg)
    _save(store, lobby)
    saved = Lobby.from_storage(lobby.to_storage())
    faction = fleet_rules(cfg.default_ruleset).factions[0]
    set_fleet(lobby, tokens[0], faction, _fleet(lobby, faction), cfg)
    assert lobby != saved

    def crash(src, dst):
        raise OSError("the disk went away")

    with monkeypatch.context() as patched:
        patched.setattr(os, "replace", crash)
        with pytest.raises(OSError):
            store.save_lobby(lobby, None)
    assert [p.name for p in _folder(store, lobby).iterdir()] == [LOBBY_FILE]  # the temp file is gone too
    assert _only(store).lobby == saved


def test_failed_summary_write_leaves_the_old_summary(cfg, store, monkeypatch):
    lobby, _ = _finished_lobby(cfg, store)
    before = sorted(p.name for p in _folder(store, lobby).iterdir())

    def crash(src, dst):
        raise OSError("the disk went away")

    with monkeypatch.context() as patched:
        patched.setattr(os, "replace", crash)
        with pytest.raises(OSError):
            store.save_summary(lobby.passcode, {**SUMMARY, "winner": 1})
    assert sorted(p.name for p in _folder(store, lobby).iterdir()) == before
    assert _only(store).summary == SUMMARY


def test_temp_files_left_by_a_crash_are_cleaned_up_on_load(cfg, store):
    lobby, _ = _lobby(cfg)
    _save(store, lobby)
    stale = _folder(store, lobby) / (LOBBY_FILE + TEMP_SUFFIX)
    stale.write_text('{"half": ')
    assert _only(store).lobby == lobby
    assert not stale.exists()
    assert [p.name for p in _folder(store, lobby).iterdir()] == [LOBBY_FILE]


def test_a_save_leaves_only_the_named_files(cfg, store):
    lobby, setup, room = _playing_lobby(cfg)
    _save(store, lobby, setup, room)
    assert sorted(p.name for p in _folder(store, lobby).iterdir()) == sorted(
        [LOBBY_FILE, SETUP_FILE, SCENARIO_FILE, RECORD_FILE])
    store.save_summary(lobby.passcode, SUMMARY)
    assert sorted(p.name for p in _folder(store, lobby).iterdir()) == sorted(
        [LOBBY_FILE, SETUP_FILE, SCENARIO_FILE, RECORD_FILE, SUMMARY_FILE])


# ---- only the server's user can read what is saved (lobby.json holds the seat tokens) ----

@pytest.mark.skipif(os.name != "posix", reason="file modes are POSIX")
def test_saved_files_and_folders_are_owner_only(cfg, store):
    lobby, setup, room = _playing_lobby(cfg)
    old_mask = os.umask(0)  # so the modes seen are the store's own, not the test runner's mask
    try:
        _save(store, lobby, setup, room)
        store.save_summary(lobby.passcode, SUMMARY)
        _save(store, lobby, setup, room)  # saving over a file keeps it owner-only
    finally:
        os.umask(old_mask)
    folder = _folder(store, lobby)
    assert stat.S_IMODE(folder.stat().st_mode) == FOLDER_MODE
    files = sorted(folder.iterdir())
    assert len(files) == 5
    for path in files:
        assert stat.S_IMODE(path.stat().st_mode) == FILE_MODE, path.name
    for mode in (FOLDER_MODE, FILE_MODE):
        assert mode & (stat.S_IRWXG | stat.S_IRWXO) == 0  # nothing for the group or anyone else


@pytest.mark.skipif(os.name != "posix", reason="file modes are POSIX")
def test_folder_made_by_a_summary_or_game_save_is_owner_only(cfg, store):
    lobby, setup, room = _playing_lobby(cfg)
    other, _ = _lobby(cfg, seed=SEED + 1)
    old_mask = os.umask(0)
    try:
        store.save_game(lobby.passcode, room.record(), room.scenario_text)
        store.save_summary(other.passcode, SUMMARY)
    finally:
        os.umask(old_mask)
    for made in (lobby, other):
        assert stat.S_IMODE(_folder(store, made).stat().st_mode) == FOLDER_MODE


# ---- files that cannot be used ----

def _edit_record(store: Store, lobby: Lobby, **changes) -> None:
    path = _folder(store, lobby) / RECORD_FILE
    path.write_text(json.dumps({**json.loads(path.read_text()), **changes}))


def _assert_ended(store: Store, lobby: Lobby) -> Loaded:
    back = _only(store)
    assert back.lobby.stage is Stage.ENDED_BY_UPDATE and back.room is None
    assert back.problem and lobby.passcode in back.problem
    assert back.lobby.seats == lobby.seats  # the players can still come back and read the message
    again = _only(store)  # the ended stage was saved: it stays ended, and is not tried again
    assert again.lobby.stage is Stage.ENDED_BY_UPDATE and again.room is None
    return back


def test_changed_ruleset_marks_game_ended(cfg, store):
    lobby, setup, room = _playing_lobby(cfg)
    _play(room, until=lambda room: room.answered >= 6)
    _save(store, lobby, setup, room)
    _edit_record(store, lobby, ruleset_hash="the hash of older rules")
    _assert_ended(store, lobby)


def _drop_data_hash(store: Store, lobby: Lobby) -> None:
    """The record as one made before records named their ship data."""
    path = _folder(store, lobby) / RECORD_FILE
    record = json.loads(path.read_text())
    del record["data_hash"]
    path.write_text(json.dumps(record))


def test_game_in_play_whose_record_has_no_ship_data_hash_is_ended(cfg, store):
    lobby, setup, room = _playing_lobby(cfg)
    _play(room, until=lambda room: room.answered >= 6)
    _save(store, lobby, setup, room)
    _drop_data_hash(store, lobby)
    assert "ship data" in _assert_ended(store, lobby).problem


def test_finished_game_whose_record_has_no_ship_data_hash_keeps_its_summary(cfg, store):
    lobby, _ = _finished_lobby(cfg, store)
    _drop_data_hash(store, lobby)
    _assert_kept_finished(store, lobby)


def test_answers_that_no_longer_fit_mark_game_ended(cfg, store):
    lobby, setup, room = _playing_lobby(cfg)
    _play(room, until=lambda room: room.answered >= 6)
    _save(store, lobby, setup, room)
    answers = json.loads((_folder(store, lobby) / RECORD_FILE).read_text())["answers"]
    _edit_record(store, lobby, answers=[*answers[:2], "not an answer", *answers[3:]])
    _assert_ended(store, lobby)


@pytest.mark.parametrize("text", ["", "{", "[]", "null", '{"seed": 1}'])
def test_corrupt_record_marks_game_ended(cfg, store, text):
    lobby, setup, room = _playing_lobby(cfg)
    _save(store, lobby, setup, room)
    (_folder(store, lobby) / RECORD_FILE).write_text(text)
    _assert_ended(store, lobby)


@pytest.mark.parametrize("missing", [RECORD_FILE, SCENARIO_FILE])
def test_missing_game_file_marks_game_ended(cfg, store, missing):
    lobby, setup, room = _playing_lobby(cfg)
    _save(store, lobby, setup, room)
    (_folder(store, lobby) / missing).unlink()
    _assert_ended(store, lobby)


def test_corrupt_scenario_marks_game_ended(cfg, store):
    lobby, setup, room = _playing_lobby(cfg)
    _save(store, lobby, setup, room)
    (_folder(store, lobby) / SCENARIO_FILE).write_text("ruleset = [")
    _assert_ended(store, lobby)


def _assert_kept_finished(store: Store, lobby: Lobby) -> None:
    for _ in range(2):  # nothing is saved back, so the second load agrees with the first
        back = _only(store)
        assert back.lobby == lobby and back.lobby.stage is Stage.FINISHED
        assert back.room is None and back.summary == SUMMARY
        assert back.problem and lobby.passcode in back.problem and "replayed" in back.problem


def test_finished_game_keeps_its_summary_when_the_ruleset_changes(cfg, store):
    lobby, _ = _finished_lobby(cfg, store)
    _edit_record(store, lobby, ruleset_hash="the hash of older rules")
    _assert_kept_finished(store, lobby)


@pytest.mark.parametrize("missing", [RECORD_FILE, SCENARIO_FILE])
def test_finished_game_keeps_its_summary_when_a_game_file_is_gone(cfg, store, missing):
    lobby, _ = _finished_lobby(cfg, store)
    (_folder(store, lobby) / missing).unlink()
    _assert_kept_finished(store, lobby)


def test_finished_game_with_no_summary_is_ended_when_the_ruleset_changes(cfg, store):
    lobby, _ = _finished_lobby(cfg, store, summary=False)
    _edit_record(store, lobby, ruleset_hash="the hash of older rules")
    back = _assert_ended(store, lobby)
    assert back.summary is None


@pytest.mark.parametrize("text", NOT_SUMMARIES)
def test_damaged_summary_is_treated_as_absent(cfg, store, text):
    lobby, room = _finished_lobby(cfg, store)
    (_folder(store, lobby) / SUMMARY_FILE).write_text(text, encoding="utf-8")
    back = _only(store)  # the game still replays: the hub works the summary out again
    assert back.lobby == lobby and back.room.record() == room.record()
    assert back.summary is None and back.problem is None

    _edit_record(store, lobby, ruleset_hash="the hash of older rules")
    back = _assert_ended(store, lobby)  # and with no game either, there is nothing left to show
    assert back.summary is None


def test_summary_that_is_a_folder_is_treated_as_absent(cfg, store):
    lobby, _ = _finished_lobby(cfg, store, summary=False)
    (_folder(store, lobby) / SUMMARY_FILE).mkdir()
    back = _only(store)
    assert back.room.over and back.summary is None and back.problem is None


def test_game_in_play_is_ended_by_a_changed_ruleset_even_with_a_summary(cfg, store):
    lobby, setup, room = _playing_lobby(cfg)
    _save(store, lobby, setup, room)
    store.save_summary(lobby.passcode, SUMMARY)
    _edit_record(store, lobby, ruleset_hash="the hash of older rules")
    back = _assert_ended(store, lobby)
    assert back.summary is None


def test_problem_says_the_game_could_not_be_read_back_and_why(cfg, store):
    lobby, setup, room = _playing_lobby(cfg)
    _save(store, lobby, setup, room)
    (_folder(store, lobby) / RECORD_FILE).unlink()
    problem = _only(store).problem
    assert "could not be read back" in problem and "FileNotFoundError" in problem
    assert "after an update" not in problem  # a missing file is not an update


# ---- disk errors while loading ----

def test_temp_folder_that_cannot_be_removed_is_reported_not_raised(cfg, store):
    good, _ = _lobby(cfg, seed=1)
    odd, _ = _lobby(cfg, seed=2)
    _save(store, good)
    _save(store, odd)
    stuck = _folder(store, odd) / ("x" + TEMP_SUFFIX)
    stuck.mkdir()  # not a file: it cannot be unlinked
    loaded, problems = Store(store.root).load_all()
    assert sorted(entry.lobby.passcode for entry in loaded) == sorted([good.passcode, odd.passcode])
    assert all(entry.problem is None for entry in loaded)
    assert len(problems) == 1 and odd.passcode in problems[0]
    assert stuck.exists()


def test_stage_that_cannot_be_saved_back_is_reported_not_raised(cfg, store, monkeypatch):
    good, _ = _lobby(cfg, seed=1)
    lobby, setup = _setup_lobby(cfg, seed=2)
    _save(store, good)
    _save(store, lobby, setup)
    (_folder(store, lobby) / SETUP_FILE).unlink()

    def crash(src, dst):
        raise PermissionError("the folder is read-only")

    with monkeypatch.context() as patched:
        patched.setattr(os, "replace", crash)
        loaded, problems = Store(store.root).load_all()
    assert problems == []
    by_code = {entry.lobby.passcode: entry for entry in loaded}
    assert by_code[good.passcode].lobby == good and by_code[good.passcode].problem is None
    back = by_code[lobby.passcode]
    assert back.lobby.stage is Stage.FLEETS and back.setup is None  # what the hub goes on with
    assert "PermissionError" in back.problem and "could not be saved" in back.problem
    assert "fleet building" in back.problem  # the first problem is still told


def test_ended_stage_that_cannot_be_saved_back_is_reported_not_raised(cfg, store, monkeypatch):
    lobby, setup, room = _playing_lobby(cfg)
    _save(store, lobby, setup, room)
    (_folder(store, lobby) / RECORD_FILE).unlink()

    def crash(src, dst):
        raise OSError("the disk is full")

    with monkeypatch.context() as patched:
        patched.setattr(os, "replace", crash)
        back = _only(store)
    assert back.lobby.stage is Stage.ENDED_BY_UPDATE and back.room is None
    assert "could not be read back" in back.problem and "could not be saved" in back.problem


@pytest.mark.parametrize("text", [None, "", "{", "[]", '{"ruleset": "x"}', '{"fleets": 3}'])
def test_setup_that_cannot_be_read_goes_back_to_fleets(cfg, store, text):
    lobby, setup = _setup_lobby(cfg)
    _save(store, lobby, setup)
    path = _folder(store, lobby) / SETUP_FILE
    path.unlink() if text is None else path.write_text(text)
    back = _only(store)
    assert back.lobby.stage is Stage.FLEETS and back.setup is None and back.room is None
    assert back.problem and lobby.passcode in back.problem
    assert [seat.fleet for seat in back.lobby.seats] == [seat.fleet for seat in lobby.seats]
    assert not any(seat.ready for seat in back.lobby.seats)  # people say again when they are ready
    again = _only(store)  # saved as it was loaded: no second problem
    assert again.lobby == back.lobby and again.problem is None


@pytest.mark.parametrize("text", [None, "", "{", "[]", '{"passcode": "AB"}', "\ufffd\x00"])
def test_lobby_that_cannot_be_read_is_skipped_and_reported(cfg, store, text):
    good, _ = _lobby(cfg, seed=1)
    bad, _ = _lobby(cfg, seed=2)
    _save(store, good)
    _save(store, bad)
    path = _folder(store, bad) / LOBBY_FILE
    path.unlink() if text is None else path.write_text(text)
    loaded, problems = Store(store.root).load_all()
    assert [entry.lobby for entry in loaded] == [good]
    assert len(problems) == 1 and bad.passcode in problems[0]
    assert _folder(store, bad).exists()  # left for a person to look at


def test_lobby_saved_under_another_name_is_skipped_and_reported(cfg, store):
    lobby, _ = _lobby(cfg, seed=1)
    _save(store, lobby)
    moved = store.root / "MOVED"
    _folder(store, lobby).rename(moved)
    loaded, problems = Store(store.root).load_all()
    assert loaded == [] and len(problems) == 1 and moved.name in problems[0]


# ---- a restart during a bot's turn ----

def test_reload_resumes_bot_turn(cfg, store):
    assert BOT in seat_names()
    lobby, setup, room = _playing_lobby(cfg, bot=BOT)
    _play(room, until=lambda room: room.bot_to_move and room.answered >= 4)
    assert room.bot_to_move
    _save(store, lobby, setup, room)

    back = _only(store)
    assert back.problem is None and back.lobby.stage is Stage.PLAYING
    assert back.room.bot_to_move and back.room.waiting_on == room.waiting_on
    before = back.room.answered
    back.room.bot_move()  # the bot is asked again
    assert back.room.answered > before
    _play(back.room)  # and the game goes on to its end
    assert back.room.over and back.room.record().result is not None


# ---- old finished games ----

def _saved_at(store: Store, lobby: Lobby, when: int) -> None:
    os.utime(_folder(store, lobby) / LOBBY_FILE, (when, when))


def test_prune_keeps_newest_finished(cfg, store):
    ended = []
    for seed, stage in enumerate([Stage.FINISHED, Stage.ENDED_BY_UPDATE, Stage.FINISHED, Stage.FINISHED]):
        lobby, _ = _fleets_lobby(cfg, seed)
        lobby.stage = stage
        ended.append(lobby)
    waiting, _ = _lobby(cfg, seed=10)
    building, _ = _fleets_lobby(cfg, seed=11)
    placing, setup = _setup_lobby(cfg, seed=12)
    playing, played_setup, room = _playing_lobby(cfg, seed=13)
    unfinished = [waiting, building, placing, playing]
    for lobby in (*ended, waiting, building):
        _save(store, lobby)
        if lobby.stage is Stage.FINISHED:
            store.save_summary(lobby.passcode, SUMMARY)
    _save(store, placing, setup)
    _save(store, playing, played_setup, room)
    for age, lobby in enumerate(unfinished):  # the unfinished games are the oldest of all
        _saved_at(store, lobby, 1000 + age)
    order = [2, 0, 3, 1]  # oldest first, as indexes into ``ended``; not the order they were saved in
    for age, index in enumerate(order):
        _saved_at(store, ended[index], 2000 + age)
    keep = 2
    newest = {ended[index].passcode for index in order[-keep:]}

    store.prune_finished(keep)
    left = {p.name for p in store.root.iterdir()}
    assert left == newest | {lobby.passcode for lobby in unfinished}

    store.prune_finished(keep)  # nothing more to delete
    assert {p.name for p in store.root.iterdir()} == left
    store.prune_finished(len(ended) + 1)
    assert {p.name for p in store.root.iterdir()} == left
    store.prune_finished(0)
    assert {p.name for p in store.root.iterdir()} == {lobby.passcode for lobby in unfinished}


def test_prune_leaves_folders_it_cannot_read(cfg, store):
    lobby, _ = _lobby(cfg)
    _save(store, lobby)
    (_folder(store, lobby) / LOBBY_FILE).write_text("{")
    store.prune_finished(0)
    assert _folder(store, lobby).exists()


def test_prune_refuses_a_negative_count(store):
    with pytest.raises(ValueError):
        store.prune_finished(-1)




# ---- unfinished games nobody has touched for a long time ----

IDLE_SECONDS = 3600  # the tests' own idle time; the server's is the config's
NOW = 2_000_000_000.0  # the tests' wall clock


def _touched_at(store: Store, lobby: Lobby, when: float) -> None:
    """Every file of the lobby's folder last saved at ``when``."""
    for saved in _folder(store, lobby).iterdir():
        os.utime(saved, (when, when))


def test_prune_idle_deletes_unfinished_games_quiet_for_the_idle_time(cfg, store):
    waiting, _ = _lobby(cfg, seed=10)
    building, _ = _fleets_lobby(cfg, seed=11)
    placing, setup = _setup_lobby(cfg, seed=12)
    playing, played_setup, room = _playing_lobby(cfg, seed=13)
    recent, _ = _fleets_lobby(cfg, seed=14)
    spared, _ = _fleets_lobby(cfg, seed=15)
    moved, moved_setup, moved_room = _playing_lobby(cfg, seed=16)
    finished, _ = _finished_lobby(cfg, store, seed=17)
    for lobby in (waiting, building, recent, spared):
        _save(store, lobby)
    _save(store, placing, setup)
    _save(store, playing, played_setup, room)
    _save(store, moved, moved_setup, moved_room)
    old = NOW - IDLE_SECONDS
    for lobby in (waiting, building, placing, playing, spared, moved, finished):
        _touched_at(store, lobby, old)
    _touched_at(store, recent, old + 1)
    os.utime(_folder(store, moved) / RECORD_FILE, (old + 1, old + 1))  # its lobby is old, its game was just played

    gone = store.prune_idle(IDLE_SECONDS, NOW, spare={spared.passcode})
    assert sorted(gone) == sorted(lobby.passcode for lobby in (waiting, building, placing, playing))
    left = {p.name for p in store.root.iterdir()}
    assert left == {lobby.passcode for lobby in (recent, spared, moved, finished)}  # a finished game is never idle
    assert store.prune_idle(IDLE_SECONDS, NOW) == [spared.passcode]


def test_prune_idle_leaves_folders_it_cannot_read(cfg, store):
    lobby, _ = _lobby(cfg)
    _save(store, lobby)
    (_folder(store, lobby) / LOBBY_FILE).write_text("{")
    _touched_at(store, lobby, NOW - IDLE_SECONDS)
    assert store.prune_idle(IDLE_SECONDS, NOW) == []
    assert _folder(store, lobby).exists()


def test_prune_finished_says_which_games_it_deleted_and_spares_those_asked(cfg, store):
    ended = []
    for seed in range(3):
        lobby, _ = _fleets_lobby(cfg, seed)
        lobby.stage = Stage.FINISHED
        _save(store, lobby)
        _saved_at(store, lobby, 1000 + seed)
        ended.append(lobby)
    assert store.prune_finished(1, spare={ended[0].passcode}) == [ended[1].passcode]
    assert {p.name for p in store.root.iterdir()} == {ended[0].passcode, ended[2].passcode}


# ---- lobbies saved before the rules' switches were settings ----

def _without_switches(store: Store, lobby: Lobby) -> None:
    """The lobby's file as it was saved before its settings held feature switches."""
    path = _folder(store, lobby) / LOBBY_FILE
    data = json.loads(path.read_text())
    del data["settings"]["features"]
    path.write_text(json.dumps(data))


def test_game_saved_before_switches_were_settings_keeps_the_switches_of_its_record(cfg, store):
    feature = list_features(cfg.default_ruleset)[0]
    flipped = {feature.name: not feature.default}
    lobby, setup = _setup_lobby(cfg, seed=4)
    while setup.to_place is not None:
        setup = auto_place(setup, setup.to_place, lobby.seed)
    scenario = to_scenario(setup)
    room = GameRoom(load_ruleset(lobby.settings.ruleset, features=flipped), scenario, scenario_to_toml(scenario),
                    lobby.seed, [HUMAN, HUMAN])
    lobby.stage = Stage.PLAYING
    _save(store, lobby, None, room)
    _without_switches(store, lobby)
    back = _only(store)
    assert back.lobby.settings.switches == record_switches(room.record(), lobby.settings.ruleset)
    assert back.lobby.settings.switches[feature.name] is (not feature.default)


def test_lobby_saved_before_switches_were_settings_takes_the_rules_defaults(cfg, store):
    lobby, _ = _fleets_lobby(cfg, seed=2)
    _save(store, lobby)
    _without_switches(store, lobby)
    back = _only(store)
    assert back.lobby.settings.switches == {f.name: f.default for f in list_features(cfg.default_ruleset)}


def test_a_reloaded_game_has_the_names_of_its_lobby(cfg, store):
    lobby, _, room = _playing_lobby(cfg)
    lobby.seats[GUEST_SEAT].names = ("Tantive IV", *lobby.seats[GUEST_SEAT].names[1:])
    _save(store, lobby, None, room)
    back = _only(store)
    assert back.lobby == lobby and back.problem is None
    assert back.room.names == ship_names(lobby) == {len(lobby.seats[0].fleet): "Tantive IV"}


def test_a_game_saved_before_ships_had_names_loads_and_plays_on(cfg, store):
    lobby, _, room = _playing_lobby(cfg)
    _save(store, lobby, None, room)
    path = _folder(store, lobby) / LOBBY_FILE
    data = json.loads(path.read_text())
    for seat in data["seats"]:
        del seat["names"]
    path.write_text(json.dumps(data))
    back = _only(store)
    assert back.problem is None and back.room.names == {}
    _step(back.room, random.Random(SEED))
    assert back.room.answered > room.answered


# ---- squadrons ----

def test_a_table_in_the_middle_of_a_pair_of_squadrons_is_read_back(cfg, store):
    lobby, _ = _setup_lobby(cfg)
    squadrons = (("tie-fighter-squadron",) * 3, ("x-wing-squadron",) * 2)
    for seat, cards in zip(lobby.seats, squadrons):
        seat.squadrons = cards
    setup = start_setup(lobby.settings.ruleset, play_area(lobby.settings, load_measurements()),
                        [(seat.fleet[0],) for seat in lobby.seats], lobby.seed, cfg, squadrons)
    setup = auto_place(auto_place(setup, setup.to_place, lobby.seed), 1 - setup.to_place, lobby.seed)
    player = setup.to_place
    pair = auto_place(setup, player, lobby.seed).placed_squadrons[player]
    setup = place_squadron(setup, player, pair[0].card_id, pair[0].x, pair[0].y)
    assert (setup.to_place, setup.turn_squadrons) == (player, 1)
    _save(store, lobby, setup)
    loaded = _only(store)
    assert loaded.problem is None and (loaded.lobby, loaded.setup) == (lobby, setup)
    assert place_squadron(loaded.setup, player, pair[1].card_id, pair[1].x, pair[1].y).to_place == 1 - player


# A lobby in setup and its table, as their files were written before there were squadrons. Never made anew from
# ``to_storage``.
OLD_LOBBY_FILE = """{"passcode": "HVUEN8",
 "settings": {"ruleset": "amg-1.6.0", "points_limit": 180, "play_area": "core",
              "features": {"contain_token": true, "damage_effects": true, "flotillas": true, "salvo_token": true,
                           "scatter_token": true}, "move_seconds": null},
 "seats": [{"name": "Carter", "token": "a-host-token", "bot": null, "faction": "Galactic Empire",
            "fleet": ["arquitens-class-command-cruiser", "arquitens-class-command-cruiser"], "names": ["Hand", ""],
            "ready": true},
           {"name": "Sam", "token": "a-guest-token", "bot": null, "faction": "Rebel Alliance",
            "fleet": ["cr90-corvette-a"], "names": [""], "ready": true}],
 "stage": "setup", "host_token": "a-host-token", "seed": 8744744311366254845}"""
OLD_SETUP_FILE = """{"ruleset": "amg-1.6.0",
 "play_area": {"name": "core", "width_mm": 914.4, "depth_mm": 914.4,
               "setup_x0": 0.0, "setup_x1": 914.4, "setup_y0": 0.0, "setup_y1": 914.4},
 "obstacles": [{"name": "station", "pose": [571.25, 326.5, 3.97]}],
 "fleets": [["arquitens-class-command-cruiser", "arquitens-class-command-cruiser"], ["cr90-corvette-a"]],
 "placed": [[{"card": "arquitens-class-command-cruiser", "pose": [43.0, 35.500001, 1.5707963267948966], "speed": 1}],
            []],
 "first_player": 0}"""


def test_a_lobby_and_a_table_saved_before_there_were_squadrons_load(cfg, store):
    folder = store.root / "HVUEN8"
    folder.mkdir(parents=True)
    (folder / LOBBY_FILE).write_text(OLD_LOBBY_FILE)
    (folder / SETUP_FILE).write_text(OLD_SETUP_FILE)
    loaded = _only(store)
    assert loaded.problem is None and loaded.lobby.stage is Stage.SETUP
    assert [(seat.fleet, seat.names, seat.squadrons) for seat in loaded.lobby.seats] == [
        (("arquitens-class-command-cruiser",) * 2, ("Hand", ""), ()), (("cr90-corvette-a",), ("",), ())]
    saved = json.loads(OLD_LOBBY_FILE)["settings"]["features"]
    assert SQUADRONS not in saved  # a switch the file does not name is at the rules' default
    assert loaded.lobby.settings.switches == {f.name: f.default for f in list_features("amg-1.6.0")} | saved
    setup = loaded.setup
    assert (setup.to_place, setup.may_place, setup.squadrons) == (1, ("ship",), ((), ()))
    assert [len(fleet) for fleet in setup.placed] == [1, 0]
    _save(store, loaded.lobby, setup)  # and written as such files are now, it is the same, with every switch named
    loaded.lobby.settings = replace(loaded.lobby.settings, features=loaded.lobby.settings.switches)
    assert (_only(store).lobby, _only(store).setup) == (loaded.lobby, setup)


# A game that main played before there were squadrons (``tests/engine/ship_only_games.py``: its record and scenario are
# only read here), and its summary as main's ``stats.summary`` made it at 493ce60 with player 0's ship named "Hand".
# Never made anew.
MAIN_GAME = SHIP_ONLY_GAMES / "medium-core_learn.json.gz"
MAIN_SUMMARY = """{"finished": true, "scores": [44, 85], "winner": 1, "margin": 41, "rounds": 4,
 "points_by_round": [[0, 0, 44, 44], [0, 0, 0, 85]],
 "damage_by_unit": [{"player": 0, "uid": 0, "name": "Hand", "damage": 8},
                    {"player": 1, "uid": 1, "name": "CR90 Corvette A", "damage": 2},
                    {"player": 1, "uid": 2, "name": "Nebulon-B Escort Frigate", "damage": 14}],
 "other_damage": [0, 1],
 "ships_lost": [{"player": 1, "uid": 1, "name": "CR90 Corvette A", "round": 3},
                {"player": 0, "uid": 0, "name": "Hand", "round": 4}],
 "damage_stopped": [1, 3],
 "dice": [{"player": 0, "actual": 11, "expected": 14.25}, {"player": 1, "actual": 11, "expected": 10.5}]}"""
MAIN_CUT = 54  # so many answers into it, in an attack, player 0 is asked which defense token to spend


def _main_wrote(store: Store, stage: Stage, answers: int | None = None) -> dict:
    """The folder of ``MAIN_GAME`` as main's store wrote it with its lobby at ``stage``; the record as written.

    With ``answers`` the record ends after so many of them and has no result, as main saved it at that point. On the
    website people play, so the record's seats, which name the bots that played, are people here."""
    game = json.loads(gzip.decompress(MAIN_GAME.read_bytes()))
    record = {**game["record"], "seats": [HUMAN, HUMAN]}
    if answers is not None:
        record |= {"answers": record["answers"][:answers], "result": None}
    lobby = json.loads(OLD_LOBBY_FILE)
    lobby["stage"] = stage.value
    lobby["seats"][0] |= {"fleet": ["victory-ii-class-star-destroyer"], "names": ["Hand"]}
    lobby["seats"][1] |= {"fleet": ["cr90-corvette-a", "nebulon-b-escort-frigate"], "names": ["", ""]}
    folder = store.root / lobby["passcode"]
    folder.mkdir(parents=True)
    (folder / LOBBY_FILE).write_text(json.dumps(lobby))
    (folder / SCENARIO_FILE).write_text(game["scenario"])
    (folder / RECORD_FILE).write_text(json.dumps(record))
    if stage is Stage.FINISHED:
        (folder / SUMMARY_FILE).write_text(json.dumps(json.loads(MAIN_SUMMARY)))
    return record


def test_a_game_in_progress_that_main_wrote_loads_and_plays_on(store):
    _main_wrote(store, Stage.PLAYING, MAIN_CUT)
    loaded = _only(store)
    room = loaded.room
    assert loaded.problem is None and loaded.lobby.stage is Stage.PLAYING
    assert (room.answered, room.waiting_on, room.over) == (MAIN_CUT, 0, False)
    assert record_switches(room.record(), "amg-1.6.0")[SQUADRONS] is False  # the rules it was started under

    told = json.loads(gzip.decompress(MAIN_GAME.read_bytes()))["record"]["answers"]
    options = [json.loads(json.dumps(option.payload)) for option in room.game.current().options]
    room.answer(0, options.index(told[MAIN_CUT]), MAIN_CUT)  # what was answered on main is still offered
    assert json.loads(room.record().to_json())["answers"][:MAIN_CUT + 1] == told[:MAIN_CUT + 1]
    _play(room)
    assert room.over and summary_of(room.record(), scenario_from_text(room.scenario_text, "the test"))["finished"]


def test_a_finished_game_that_main_wrote_loads_with_its_summary_and_replay(store):
    wrote = _main_wrote(store, Stage.FINISHED)
    loaded = _only(store)
    room, kept = loaded.room, json.loads(MAIN_SUMMARY)
    assert loaded.problem is None and loaded.lobby.stage is Stage.FINISHED and room.over
    assert loaded.summary == kept and not {"squadrons_lost", "points_from_squadrons"} & kept.keys()
    again = json.loads(room.record().to_json())
    assert {key: again[key] for key in ("answers", "result", "ruleset_hash", "data_hash")} == {
        key: wrote[key] for key in ("answers", "result", "ruleset_hash", "data_hash")}

    made = summary_of(room.record(), scenario_from_text(room.scenario_text, "the test"), names=room.names)
    assert made == kept | {"squadrons_lost": [0, 0], "points_from_squadrons": [0, 0]}
    for replay in replays(room.record(), room.scenario_text, names=room.names, timeouts=room.timeouts):
        assert len(replay["steps"]) == len(wrote["answers"]) + 1
        for step in replay["steps"]:
            assert step["spot"] is None and step["scene"]["squadrons"] == step["open"]["squadrons"] == []
