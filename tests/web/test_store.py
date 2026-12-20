"""The store: every stage survives a restart, writes are atomic, and bad or outdated files never stop a reload."""

from __future__ import annotations

import json
import os
import random

import pytest

from armada.data.config import load_measurements
from armada.rules.compiler import load_ruleset
from armada.scenarios.scenario import scenario_to_toml
from armada.seats.registry import HUMAN, seat_names
from armada.web.config import load_web_config
from armada.web.fleets import auto_fleet, fleet_rules
from armada.web.lobby import (GUEST_SEAT, Lobby, Settings, Stage, join, new_lobby, play_area, set_bot, set_fleet,
                              set_ready)
from armada.web.room import GameRoom
from armada.web.setup_stage import SetupState, auto_place, start_setup, to_scenario
from armada.web.store import LOBBY_FILE, RECORD_FILE, SCENARIO_FILE, SETUP_FILE, TEMP_SUFFIX, Loaded, Store

SEED = 3
BOT = "random"
NOT_PASSCODES = ["", "..", "../AB", "AB/CD", "AB CD", ".", "AB.CD", "a\\b", "AB\x00"]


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
    """A lobby waiting for its second player, and the host's token."""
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
    assert _only(store).lobby == saved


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


