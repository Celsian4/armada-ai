"""The lobby model: passcode, seats and their tokens, settings, stages, fleets and ready flags."""

from __future__ import annotations

import dataclasses
import json
import math
import random
from dataclasses import replace

import pytest

from armada.data.config import load_measurements
from armada.rulesets.loader import list_features
from armada.seats.registry import HUMAN, seat_names
from armada.web.config import load_web_config
from armada.web.fleets import auto_fleet, auto_squadrons, catalog, check_fleet, fleet_rules
from armada.web.lobby import (GUEST_SEAT, HOST_SEAT, MM_PER_INCH, Lobby, LobbyError, Settings, Stage,
                              checked_switches, clear_ready, join, new_lobby, normalise_passcode, play_area, rejoin,
                              remove_player, set_bot, set_fleet, set_ready, ship_names)
from tests.web.sentences import is_sentence


LONE_SURROGATE = "\ud800"  # text JSON can carry that cannot be encoded as UTF-8


@pytest.fixture
def cfg():
    return load_web_config()


@pytest.fixture
def rng():
    return random.Random(7)


@pytest.fixture
def settings(cfg) -> Settings:
    return Settings(ruleset=cfg.default_ruleset, points_limit=cfg.points_presets[0],
                    play_area=cfg.play_area_presets[0])


@pytest.fixture
def rules(cfg):
    return fleet_rules(cfg.default_ruleset)


@pytest.fixture
def bot_name() -> str:
    return next(n for n in seat_names() if n != HUMAN)


def _legal_fleet(lobby: Lobby, faction: str) -> tuple[str, ...]:
    return auto_fleet(faction, lobby.settings.points_limit, fleet_rules(lobby.settings.ruleset))


def _too_big_fleet(lobby: Lobby, faction: str) -> list[str]:
    card = next(c for c in catalog() if c.faction == faction and c.points > 0)
    return [card.id] * (lobby.settings.points_limit // card.points + 1)


def _two_players(settings, cfg, rng) -> tuple[Lobby, str, str]:
    lobby, host = new_lobby(settings, "Carter", cfg, rng)
    return lobby, host, join(lobby, "Sam", cfg, rng)


def _keys_and_values_in(data) -> tuple[set[str], list]:
    """Every key and every non-container value anywhere in JSON data."""
    if isinstance(data, dict):
        parts = [_keys_and_values_in(v) for v in data.values()]
        return set(data).union(*(keys for keys, _ in parts)), [v for _, values in parts for v in values]
    if isinstance(data, list):
        parts = [_keys_and_values_in(v) for v in data]
        return set().union(*(keys for keys, _ in parts)), [v for _, values in parts for v in values]
    return set(), [data]


def _tokens_in(data) -> set[str]:
    """Every text value anywhere in JSON data."""
    if isinstance(data, dict):
        return set().union(*(_tokens_in(k) | _tokens_in(v) for k, v in data.items()), set())
    if isinstance(data, list):
        return set().union(*(_tokens_in(v) for v in data), set())
    return {data} if isinstance(data, str) else set()


def test_passcode_alphabet_and_length(settings, cfg, rng):
    for _ in range(20):
        lobby, _token = new_lobby(settings, "Carter", cfg, rng)
        assert len(lobby.passcode) == cfg.passcode_length
        assert set(lobby.passcode) <= set(cfg.passcode_alphabet)


def test_passcode_and_seed_come_from_rng(settings, cfg):
    first, _ = new_lobby(settings, "Carter", cfg, random.Random(3))
    again, _ = new_lobby(settings, "Carter", cfg, random.Random(3))
    other, _ = new_lobby(settings, "Carter", cfg, random.Random(4))
    assert (first.passcode, first.seed) == (again.passcode, again.seed)
    assert (first.passcode, first.seed) != (other.passcode, other.seed)


def test_normalise_passcode(settings, cfg, rng):
    lobby, _token = new_lobby(settings, "Carter", cfg, rng)
    code = lobby.passcode
    half = len(code) // 2
    assert normalise_passcode(code, cfg) == code
    assert normalise_passcode(code.lower(), cfg) == code
    assert normalise_passcode(f"  {code[:half]} - {code[half:]}\n", cfg) == code
    not_in_alphabet = next(c for c in "0O1IL!" if c not in cfg.passcode_alphabet)
    for bad in ("", code[:-1], code + code[0], code[:-1] + not_in_alphabet):
        with pytest.raises(LobbyError):
            normalise_passcode(bad, cfg)


def test_name_trimmed_and_limited(settings, cfg, rng):
    lobby, _token = new_lobby(settings, "  Carter \t the   First  ", cfg, rng)
    assert lobby.seats[HOST_SEAT].name == "Carter the First"
    join(lobby, "x" * (cfg.name_max_chars + 5), cfg, rng)
    assert lobby.seats[GUEST_SEAT].name == "x" * cfg.name_max_chars
    cut_at_a_space = "y" * (cfg.name_max_chars - 1) + " z"
    lobby, _token = new_lobby(settings, cut_at_a_space, cfg, rng)
    assert lobby.seats[HOST_SEAT].name == "y" * (cfg.name_max_chars - 1)


def test_empty_name_refused(settings, cfg, rng):
    for blank in ("", "   ", "\t\n"):
        with pytest.raises(LobbyError):
            new_lobby(settings, blank, cfg, rng)
    lobby, _token = new_lobby(settings, "Carter", cfg, rng)
    with pytest.raises(LobbyError):
        join(lobby, "  ", cfg, rng)
    assert not lobby.seats[GUEST_SEAT].taken


def test_third_join_refused(settings, cfg, rng):
    lobby, _host, _guest = _two_players(settings, cfg, rng)
    with pytest.raises(LobbyError):
        join(lobby, "Third", cfg, rng)
    assert [s.name for s in lobby.seats] == ["Carter", "Sam"]


def test_rejoin_by_token(settings, cfg, rng):
    lobby, host, guest = _two_players(settings, cfg, rng)
    assert host != guest
    assert lobby.host_token == host
    assert rejoin(lobby, host) == HOST_SEAT
    assert rejoin(lobby, guest) == GUEST_SEAT
    for unknown in ("not-a-token", "", None, LONE_SURROGATE, host + LONE_SURROGATE, 7, [host]):
        with pytest.raises(LobbyError):
            rejoin(lobby, unknown)


def test_token_that_cannot_be_encoded_is_no_seat(settings, cfg, rng, rules, bot_name):
    """JSON can carry a lone surrogate (``"\\ud800"``); such a token is a stranger's, never a crash."""
    assert json.loads('"\\ud800"') == LONE_SURROGATE
    lobby, host = new_lobby(settings, "Carter", cfg, rng)
    faction = rules.factions[0]
    for request in (lambda: rejoin(lobby, LONE_SURROGATE),
                    lambda: set_fleet(lobby, LONE_SURROGATE, faction, _legal_fleet(lobby, faction), cfg),
                    lambda: set_ready(lobby, LONE_SURROGATE, False),
                    lambda: set_bot(lobby, LONE_SURROGATE, GUEST_SEAT, bot_name, faction),
                    lambda: remove_player(lobby, LONE_SURROGATE, GUEST_SEAT)):
        with pytest.raises(LobbyError):
            request()
    view = lobby.to_json(LONE_SURROGATE)
    assert not view["is_host"] and not any(seat["is_you"] for seat in view["seats"])
    assert view == lobby.to_json(None)


def test_bot_seat_cannot_be_rejoined(settings, cfg, rng, rules, bot_name):
    lobby, host = new_lobby(settings, "Carter", cfg, rng)
    set_bot(lobby, host, GUEST_SEAT, bot_name, rules.factions[0])
    assert lobby.seats[GUEST_SEAT].token is None
    with pytest.raises(LobbyError):
        rejoin(lobby, None)


def test_tokens_not_leaked(settings, cfg, rng):
    lobby, host, guest = _two_players(settings, cfg, rng)
    for viewer in (host, guest, None, "a-stranger"):
        seen = _tokens_in(json.loads(json.dumps(lobby.to_json(viewer))))
        assert not seen & {host, guest}
    as_host, as_guest = lobby.to_json(host), lobby.to_json(guest)
    assert [s["is_you"] for s in as_host["seats"]] == [True, False]
    assert [s["is_you"] for s in as_guest["seats"]] == [False, True]
    assert as_host["is_host"] and not as_guest["is_host"]
    assert as_host["passcode"] == lobby.passcode
    assert not any(s["is_you"] for s in lobby.to_json(None)["seats"])


def test_view_never_holds_seed_or_host_token(settings, cfg, rng, rules, bot_name):
    lobby, host, guest = _two_players(settings, cfg, rng)
    with_bot, bot_host = new_lobby(settings, "Carter", cfg, rng)
    set_bot(with_bot, bot_host, GUEST_SEAT, bot_name, rules.factions[0])
    for shown, viewers in ((lobby, (host, guest, None, "a-stranger")), (with_bot, (bot_host, None))):
        secret_keys = set(shown.to_storage()) & {"seed", "host_token", "token"}
        assert secret_keys == {"seed", "host_token"}  # the names storage uses for them
        for viewer in viewers:
            keys, values = _keys_and_values_in(json.loads(json.dumps(shown.to_json(viewer))))
            assert not keys & {"seed", "host_token", "token"}
            assert shown.host_token not in values
            assert shown.seed not in values and str(shown.seed) not in values


def test_opponent_fleet_hidden_while_building(settings, cfg, rng, rules):
    lobby, host, guest = _two_players(settings, cfg, rng)
    fleets = [_legal_fleet(lobby, f) for f in rules.factions[:2]]
    set_fleet(lobby, host, rules.factions[0], fleets[0], cfg)
    set_fleet(lobby, guest, rules.factions[1], fleets[1], cfg)
    points = {c.id: c.points for c in catalog()}
    mine, theirs = lobby.to_json(host)["seats"]
    assert mine["fleet"] == list(fleets[0])
    assert "fleet" not in theirs
    assert theirs["ships"] == len(fleets[1])
    assert theirs["points"] == sum(points[i] for i in fleets[1])
    assert theirs["faction"] == rules.factions[1]
    set_ready(lobby, host, True)
    set_ready(lobby, guest, True)
    assert lobby.stage is Stage.SETUP
    assert [s["fleet"] for s in lobby.to_json(host)["seats"]] == [list(f) for f in fleets]


def test_view_lists_own_fleet_problems(settings, cfg, rng, rules):
    lobby, host, guest = _two_players(settings, cfg, rng)
    faction = rules.factions[0]
    too_big = _too_big_fleet(lobby, faction)
    set_fleet(lobby, host, faction, too_big, cfg)
    assert lobby.to_json(host)["problems"] == check_fleet(too_big, faction, settings.points_limit, rules)
    assert lobby.to_json(host)["problems"]
    set_fleet(lobby, guest, faction, _legal_fleet(lobby, faction), cfg)
    assert lobby.to_json(guest)["problems"] == []
    assert lobby.to_json(None)["problems"] == []


def test_custom_area_bounds(settings, cfg, rng):
    low, high = cfg.custom_area_min_in, cfg.custom_area_max_in
    for size in ((low, high), (high, low), (low, low)):
        lobby, _token = new_lobby(Settings(settings.ruleset, settings.points_limit, size), "Carter", cfg, rng)
        area = play_area(lobby.settings, load_measurements())
        assert (area.width_mm, area.depth_mm) == pytest.approx((size[0] * MM_PER_INCH, size[1] * MM_PER_INCH))
    bad_sizes = ((low - 1, low), (low, low - 1), (high + 1, low), (low, high + 1), (low,), (low, low, low),
                 (str(low), low), (True, low), (float("nan"), low), (float("inf"), low))
    for size in bad_sizes:
        with pytest.raises(LobbyError):
            new_lobby(Settings(settings.ruleset, settings.points_limit, size), "Carter", cfg, rng)


def test_play_area_presets(settings, cfg, rng):
    m = load_measurements()
    for name in cfg.play_area_presets:
        lobby, _token = new_lobby(Settings(settings.ruleset, settings.points_limit, name), "Carter", cfg, rng)
        area = play_area(lobby.settings, m)
        assert (area.name, area.width_mm) == (name, m.play_areas[name].width_mm)
    for name in ("no-such-table", ""):
        with pytest.raises(LobbyError):
            new_lobby(Settings(settings.ruleset, settings.points_limit, name), "Carter", cfg, rng)


def test_points_bounds(settings, cfg, rng):
    for points in (cfg.points_min, cfg.points_max):
        lobby, _token = new_lobby(Settings(settings.ruleset, points, settings.play_area), "Carter", cfg, rng)
        assert lobby.settings.points_limit == points
    for points in (cfg.points_min - 1, cfg.points_max + 1, 0, -cfg.points_min, float(cfg.points_min),
                   str(cfg.points_min), True, None):
        with pytest.raises(LobbyError):
            new_lobby(Settings(settings.ruleset, points, settings.play_area), "Carter", cfg, rng)


def _with_timer(settings, seconds) -> Settings:
    return dataclasses.replace(settings, move_seconds=seconds)


def test_move_timer_is_off_unless_asked_for_and_within_the_bounds(settings, cfg, rng):
    for seconds in (cfg.move_timer_min_s, cfg.move_timer_max_s, *cfg.move_timer_presets_s):
        lobby, host = new_lobby(_with_timer(settings, seconds), "Carter", cfg, rng)
        assert lobby.settings.move_seconds == seconds
        assert lobby.to_json(host)["settings"]["move_seconds"] == seconds
        assert Lobby.from_storage(json.loads(json.dumps(lobby.to_storage()))) == lobby
    for off in (settings, _with_timer(settings, None), _with_timer(settings, 0)):
        assert new_lobby(off, "Carter", cfg, rng)[0].settings.move_seconds is None
    custom = Settings(settings.ruleset, settings.points_limit, (cfg.custom_area_min_in, cfg.custom_area_max_in),
                      move_seconds=cfg.move_timer_min_s)  # with a table of its own size too
    assert new_lobby(custom, "Carter", cfg, rng)[0].settings.move_seconds == cfg.move_timer_min_s


@pytest.mark.parametrize("seconds", [29, 1801, -60, True, False, "60", 60.0, 60.5, float("nan"), [60], {}])
def test_a_move_timer_out_of_bounds_or_not_whole_seconds_is_refused(settings, cfg, rng, seconds):
    with pytest.raises(LobbyError) as refused:
        new_lobby(_with_timer(settings, seconds), "Carter", cfg, rng)
    assert str(refused.value) == "A move timer is off, or from 30 seconds to 30 minutes."


def test_the_refusal_of_a_move_timer_says_the_configs_bounds(settings, cfg, rng):
    for low, high, said in ((60, 90, "from 1 minute to 90 seconds"), (1, 120, "from 1 second to 2 minutes")):
        with pytest.raises(LobbyError, match=said):
            new_lobby(_with_timer(settings, high + 1), "Carter",
                      dataclasses.replace(cfg, move_timer_min_s=low, move_timer_max_s=high), rng)


def test_a_lobby_saved_before_there_were_move_timers_has_none(settings, cfg, rng):
    lobby, _host = new_lobby(settings, "Carter", cfg, rng)
    saved = lobby.to_storage()
    del saved["settings"]["move_seconds"]
    assert Lobby.from_storage(saved) == lobby and Lobby.from_storage(saved).settings.move_seconds is None


@pytest.mark.parametrize("damaged", ["abc", "60", [1], {"a": 1}, 0, -5, True, False, 60.0, 0.5, float("nan")])
def test_a_saved_move_timer_that_is_not_a_positive_whole_number_is_read_as_none(settings, cfg, rng, damaged):
    lobby, _host = new_lobby(_with_timer(settings, cfg.move_timer_min_s), "Carter", cfg, rng)
    saved = lobby.to_storage()
    saved["settings"]["move_seconds"] = damaged
    assert Lobby.from_storage(saved).settings == _with_timer(lobby.settings, None)


def test_unknown_ruleset_refused(settings, cfg, rng):
    for ruleset in ("no-such-rules", "", "../builtin/" + cfg.default_ruleset, None):
        with pytest.raises(LobbyError):
            new_lobby(Settings(ruleset, settings.points_limit, settings.play_area), "Carter", cfg, rng)


def test_stage_flow(settings, cfg, rng, rules):
    lobby, host = new_lobby(settings, "Carter", cfg, rng)
    assert lobby.stage is Stage.LOBBY
    guest = join(lobby, "Sam", cfg, rng)
    assert lobby.stage is Stage.FLEETS
    set_fleet(lobby, host, rules.factions[0], _legal_fleet(lobby, rules.factions[0]), cfg)
    set_fleet(lobby, guest, rules.factions[0], _legal_fleet(lobby, rules.factions[0]), cfg)  # mirror match is fine
    set_ready(lobby, host, True)
    assert lobby.stage is Stage.FLEETS
    set_ready(lobby, host, False)
    set_ready(lobby, guest, True)
    assert lobby.stage is Stage.FLEETS
    set_ready(lobby, host, True)
    assert lobby.stage is Stage.SETUP
    for change in (lambda: set_ready(lobby, host, False),
                   lambda: set_fleet(lobby, host, rules.factions[0], _legal_fleet(lobby, rules.factions[0]), cfg),
                   lambda: remove_player(lobby, host, GUEST_SEAT)):
        with pytest.raises(LobbyError):
            change()
    assert lobby.stage is Stage.SETUP


def test_setting_fleet_clears_ready(settings, cfg, rng, rules):
    lobby, host, _guest = _two_players(settings, cfg, rng)
    faction = rules.factions[0]
    set_fleet(lobby, host, faction, _legal_fleet(lobby, faction), cfg)
    set_ready(lobby, host, True)
    assert lobby.seats[HOST_SEAT].ready
    set_fleet(lobby, host, faction, _legal_fleet(lobby, faction), cfg)
    assert not lobby.seats[HOST_SEAT].ready


def test_clear_ready_clears_people_and_leaves_bots_ready(settings, cfg, rng, rules, bot_name):
    people, host, guest = _two_players(settings, cfg, rng)
    for token, faction in zip((host, guest), rules.factions):
        set_fleet(people, token, faction, _legal_fleet(people, faction), cfg)
        set_ready(people, token, True)
    assert all(seat.ready for seat in people.seats)
    fleets = [seat.fleet for seat in people.seats]
    stage = people.stage
    clear_ready(people)
    assert not any(seat.ready for seat in people.seats)
    assert [seat.fleet for seat in people.seats] == fleets and people.stage is stage  # nothing else changes

    with_bot, host = new_lobby(settings, "Carter", cfg, rng)
    set_bot(with_bot, host, GUEST_SEAT, bot_name, rules.factions[GUEST_SEAT])
    set_fleet(with_bot, host, rules.factions[HOST_SEAT], _legal_fleet(with_bot, rules.factions[HOST_SEAT]), cfg)
    set_ready(with_bot, host, True)
    clear_ready(with_bot)
    assert [seat.ready for seat in with_bot.seats] == [False, True]

    waiting, _ = new_lobby(settings, "Carter", cfg, rng)
    clear_ready(waiting)
    assert not any(seat.ready for seat in waiting.seats)  # an empty seat is not ready


def test_ready_must_be_true_or_false(settings, cfg, rng, rules):
    lobby, host, guest = _two_players(settings, cfg, rng)
    faction = rules.factions[0]
    set_fleet(lobby, host, faction, _legal_fleet(lobby, faction), cfg)
    for not_a_bool in (1, 0, "true", "", None, [True]):
        with pytest.raises(LobbyError):
            set_ready(lobby, host, not_a_bool)
        assert lobby.seats[HOST_SEAT].ready is False
    set_ready(lobby, host, True)
    for not_a_bool in (0, "", None):
        with pytest.raises(LobbyError):
            set_ready(lobby, host, not_a_bool)
        assert lobby.seats[HOST_SEAT].ready is True


def test_fleet_with_too_many_cards_refused(settings, cfg, rng, rules):
    lobby, host, _guest = _two_players(settings, cfg, rng)
    faction = rules.factions[0]
    card = next(c for c in catalog() if c.faction == faction)
    at_limit = [card.id] * cfg.fleet_max_cards
    set_fleet(lobby, host, faction, at_limit, cfg)  # stored even though it is over the points limit
    assert lobby.seats[HOST_SEAT].fleet == tuple(at_limit)
    with pytest.raises(LobbyError) as refusal:
        set_fleet(lobby, host, faction, at_limit + [card.id], cfg)
    assert str(cfg.fleet_max_cards) in str(refusal.value)
    with pytest.raises(LobbyError):  # refused for its length before its cards are looked at
        set_fleet(lobby, host, faction, ["no-such-card"] * (cfg.fleet_max_cards + 1), cfg)
    assert lobby.seats[HOST_SEAT].fleet == tuple(at_limit)


def test_bot_fleets_fit_the_card_limit(cfg):
    """The card limit never refuses a fleet the server itself would build."""
    rules = fleet_rules(cfg.default_ruleset)
    for faction in rules.factions:
        assert len(auto_fleet(faction, cfg.points_max, rules)) <= cfg.fleet_max_cards


def test_custom_table_is_at_least_the_smallest_preset(cfg):
    """Obstacles do not fit on a table much smaller than the core set's, so a custom table may not be smaller."""
    areas = load_measurements().play_areas
    smallest = min(min(areas[name].width_mm, areas[name].depth_mm) for name in cfg.play_area_presets)
    assert cfg.custom_area_min_in >= round(smallest / MM_PER_INCH)


def test_illegal_fleet_blocks_ready(settings, cfg, rng, rules):
    lobby, host, guest = _two_players(settings, cfg, rng)
    faction = rules.factions[0]
    with pytest.raises(LobbyError):  # no fleet yet
        set_ready(lobby, host, True)
    too_big = _too_big_fleet(lobby, faction)
    set_fleet(lobby, host, faction, too_big, cfg)
    with pytest.raises(LobbyError) as refusal:
        set_ready(lobby, host, True)
    for problem in check_fleet(too_big, faction, settings.points_limit, rules):
        assert problem in str(refusal.value)
    assert not lobby.seats[HOST_SEAT].ready
    set_fleet(lobby, guest, faction, _legal_fleet(lobby, faction), cfg)
    set_ready(lobby, guest, True)
    assert lobby.stage is Stage.FLEETS


def test_unknown_faction_or_card_refused(settings, cfg, rng, rules):
    lobby, host, _guest = _two_players(settings, cfg, rng)
    faction = rules.factions[0]
    with pytest.raises(LobbyError):
        set_fleet(lobby, host, "Hutt Cartel", _legal_fleet(lobby, faction), cfg)
    with pytest.raises(LobbyError):
        set_fleet(lobby, host, faction, ["no-such-card"], cfg)
    with pytest.raises(LobbyError):
        set_fleet(lobby, host, faction, [7], cfg)
    with pytest.raises(LobbyError):
        set_fleet(lobby, "not-a-token", faction, _legal_fleet(lobby, faction), cfg)
    assert lobby.seats[HOST_SEAT].fleet == ()


def test_only_host_sets_bot(settings, cfg, rng, rules, bot_name):
    faction = rules.factions[0]
    lobby, host, guest = _two_players(settings, cfg, rng)
    with pytest.raises(LobbyError):  # the seat is taken by a person
        set_bot(lobby, host, GUEST_SEAT, bot_name, faction)
    remove_player(lobby, host, GUEST_SEAT)
    for not_host in (guest, "not-a-token", None):
        with pytest.raises(LobbyError):
            set_bot(lobby, not_host, GUEST_SEAT, bot_name, faction)
    assert not lobby.seats[GUEST_SEAT].taken
    set_bot(lobby, host, GUEST_SEAT, bot_name, faction)
    bot = lobby.seats[GUEST_SEAT]
    assert (bot.bot, bot.token, bot.faction, bot.ready) == (bot_name, None, faction, True)
    assert bot.fleet == auto_fleet(faction, settings.points_limit, rules, squadrons=True)
    assert lobby.stage is Stage.FLEETS
    seat_json = lobby.to_json(host)["seats"][GUEST_SEAT]
    assert seat_json["is_bot"] and seat_json["bot"] == bot_name
    set_fleet(lobby, host, faction, _legal_fleet(lobby, faction), cfg)
    set_ready(lobby, host, True)
    assert lobby.stage is Stage.SETUP


def test_bad_bot_requests_refused(settings, cfg, rng, rules, bot_name):
    faction = rules.factions[0]
    lobby, host = new_lobby(settings, "Carter", cfg, rng)
    for seat, name, side in ((HOST_SEAT, bot_name, faction), (GUEST_SEAT, "no-such-bot", faction),
                             (GUEST_SEAT, HUMAN, faction), (GUEST_SEAT, bot_name, "Hutt Cartel"),
                             (len(lobby.seats), bot_name, faction), (-1, bot_name, faction),
                             ("1", bot_name, faction), (GUEST_SEAT, None, faction)):
        with pytest.raises(LobbyError):
            set_bot(lobby, host, seat, name, side)
    assert not lobby.seats[GUEST_SEAT].taken
    assert lobby.stage is Stage.LOBBY


def test_bot_with_no_affordable_ship_refused(settings, cfg, rng, rules, bot_name, monkeypatch):
    def no_fleet(faction, points_limit, rules, squadrons=False):
        raise ValueError("no legal fleet")

    monkeypatch.setattr("armada.web.lobby.auto_fleet", no_fleet)
    lobby, host = new_lobby(settings, "Carter", cfg, rng)
    with pytest.raises(LobbyError):
        set_bot(lobby, host, GUEST_SEAT, bot_name, rules.factions[0])
    assert not lobby.seats[GUEST_SEAT].taken


def test_host_removes_guest(settings, cfg, rng, rules):
    lobby, host, guest = _two_players(settings, cfg, rng)
    for token, seat in ((guest, HOST_SEAT), (guest, GUEST_SEAT), (host, HOST_SEAT), (host, len(lobby.seats))):
        with pytest.raises(LobbyError):
            remove_player(lobby, token, seat)
    remove_player(lobby, host, GUEST_SEAT)
    assert lobby.stage is Stage.LOBBY
    assert not lobby.seats[GUEST_SEAT].taken
    with pytest.raises(LobbyError):
        rejoin(lobby, guest)
    with pytest.raises(LobbyError):  # nobody sits there now
        remove_player(lobby, host, GUEST_SEAT)
    again = join(lobby, "Robin", cfg, rng)
    assert again != guest
    assert (rejoin(lobby, again), lobby.stage) == (GUEST_SEAT, Stage.FLEETS)


def test_json_round_trip(settings, cfg, rng, rules, bot_name):
    custom = Settings(settings.ruleset, settings.points_limit, (cfg.custom_area_min_in, cfg.custom_area_max_in))
    lobby, host, guest = _two_players(custom, cfg, rng)
    set_fleet(lobby, host, rules.factions[0], _legal_fleet(lobby, rules.factions[0]), cfg)
    set_ready(lobby, host, True)
    with_bot, bot_host = new_lobby(settings, "Carter", cfg, rng)
    set_bot(with_bot, bot_host, GUEST_SEAT, bot_name, rules.factions[1])
    waiting, _token = new_lobby(settings, "Carter", cfg, rng)
    for original in (lobby, with_bot, waiting):
        stored = json.loads(json.dumps(original.to_storage()))
        restored = Lobby.from_storage(stored)
        assert restored == original
        assert restored.stage is original.stage
        assert restored.to_storage() == original.to_storage()
    restored = Lobby.from_storage(json.loads(json.dumps(lobby.to_storage())))
    assert (rejoin(restored, host), rejoin(restored, guest)) == (HOST_SEAT, GUEST_SEAT)
    assert restored.to_json(guest) == lobby.to_json(guest)


def test_view_survives_a_saved_card_that_is_gone(settings, cfg, rng, rules):
    lobby, host, _guest = _two_players(settings, cfg, rng)
    fleet = _legal_fleet(lobby, rules.factions[0])
    set_fleet(lobby, host, rules.factions[0], fleet, cfg)
    stored = lobby.to_storage()
    stored["seats"][HOST_SEAT]["fleet"].append("a-card-removed-by-an-update")
    view = Lobby.from_storage(stored).to_json(host)
    assert view["seats"][HOST_SEAT]["ships"] == len(fleet)
    assert view["problems"]


def test_every_viewer_is_told_which_seat_is_the_hosts(settings, cfg, rng, rules, bot_name):
    """``host`` marks the seat of the player who made the game, whoever looks: the page needs no rule of its own."""
    lobby, host, guest = _two_players(settings, cfg, rng)
    for viewer in (host, guest, None, "not a token"):
        view = lobby.to_json(viewer)
        assert [seat["host"] for seat in view["seats"]] == [index == HOST_SEAT for index in range(len(lobby.seats))]
        assert all(type(seat["host"]) is bool for seat in view["seats"])
        assert view["is_host"] == any(seat["host"] and seat["is_you"] for seat in view["seats"])
    alone, token = new_lobby(settings, "Carter", cfg, rng)
    assert [seat["host"] for seat in alone.to_json(token)["seats"]] == [True, False]  # an empty seat is nobody's
    set_bot(alone, token, GUEST_SEAT, bot_name, rules.factions[1])
    assert [seat["host"] for seat in alone.to_json(token)["seats"]] == [True, False]


# ---- the rules' feature switches ----

@pytest.fixture
def feature(cfg):
    """The first switch the default rules declare."""
    return list_features(cfg.default_ruleset)[0]


def test_switches_start_from_the_rules_defaults(settings, cfg, rng):
    lobby, _ = new_lobby(settings, "Carter", cfg, rng)
    assert lobby.settings.switches == {f.name: f.default for f in list_features(cfg.default_ruleset)}
    assert lobby.to_json(None)["settings"]["features"] == lobby.settings.switches


def test_a_chosen_switch_is_kept(settings, cfg, rng, feature):
    wanted = Settings(settings.ruleset, settings.points_limit, settings.play_area, {feature.name: not feature.default})
    lobby, _ = new_lobby(wanted, "Carter", cfg, rng)
    assert lobby.settings.switches[feature.name] is (not feature.default)
    again = Lobby.from_storage(json.loads(json.dumps(lobby.to_storage())))
    assert again.settings == lobby.settings and again.settings.switches == lobby.settings.switches


@pytest.mark.parametrize("asked", [{"no_such": True}, {"": False}])
def test_unknown_switch_refused(settings, cfg, rng, asked):
    with pytest.raises(LobbyError) as refused:
        new_lobby(Settings(settings.ruleset, settings.points_limit, settings.play_area, asked), "Carter", cfg, rng)
    assert is_sentence(str(refused.value)) and repr(next(iter(asked))) in str(refused.value)


def test_switch_that_is_not_on_or_off_refused(settings, cfg, rng, feature):
    for value in ("yes", 1, None, [True]):
        with pytest.raises(LobbyError) as refused:
            new_lobby(Settings(settings.ruleset, settings.points_limit, settings.play_area, {feature.name: value}),
                      "Carter", cfg, rng)
        assert is_sentence(str(refused.value)) and feature.title in str(refused.value)


@pytest.mark.parametrize("asked", ["on", ["on"], 3])
def test_switches_that_are_not_a_table_refused(settings, cfg, rng, asked):
    with pytest.raises(LobbyError) as refused:
        new_lobby(Settings(settings.ruleset, settings.points_limit, settings.play_area, asked), "Carter", cfg, rng)
    assert is_sentence(str(refused.value))


def test_switch_pinned_by_a_scenario_cannot_be_changed(cfg, feature):
    pins = {feature.name: feature.default}
    assert checked_switches(cfg.default_ruleset, {feature.name: feature.default}, pins)[feature.name] is feature.default
    assert checked_switches(cfg.default_ruleset, None, {feature.name: not feature.default})[feature.name] is (
        not feature.default)
    with pytest.raises(LobbyError) as refused:
        checked_switches(cfg.default_ruleset, {feature.name: not feature.default}, pins)
    assert is_sentence(str(refused.value)) and feature.title in str(refused.value)


def test_a_lobby_saved_before_switches_existed_loads_with_the_rules_defaults(settings, cfg, rng):
    lobby, _ = new_lobby(settings, "Carter", cfg, rng)
    saved = lobby.to_storage()
    del saved["settings"]["features"]
    old = Lobby.from_storage(saved)
    assert old.settings.features is None
    assert old.settings.switches == {f.name: f.default for f in list_features(cfg.default_ruleset)}


# ---- ship names ----

AWKWARD_NAME = '"><b>x</b> \N{ROCKET}'  # quotes, markup and an emoji: a name is text, kept as it was typed


@pytest.fixture
def pair(rules) -> tuple[str, str]:
    """Two of the first side's cheapest ship: a legal fleet of two ships that only their names tell apart."""
    card = min((c for c in catalog() if c.faction == rules.factions[0] and c.kind == "ship" and not c.flotilla),
               key=lambda c: c.points)
    return card.id, card.id


def test_a_fleets_names_are_its_owners_and_survive_storage(settings, cfg, rng, rules, pair):
    lobby, host, guest = _two_players(settings, cfg, rng)
    set_fleet(lobby, host, rules.factions[0], pair, cfg, names=["Tantive IV", ""])
    again = Lobby.from_storage(json.loads(json.dumps(lobby.to_storage())))
    assert again == lobby
    for shown in (lobby, again):
        assert shown.to_json(host)["seats"][HOST_SEAT]["names"] == ["Tantive IV", ""]
        for other in (guest, None):
            assert "names" not in shown.to_json(other)["seats"][HOST_SEAT]
            assert "Tantive IV" not in json.dumps(shown.to_json(other))
    set_fleet(lobby, guest, rules.factions[0], pair, cfg, names=["", "Tantive IV"])  # both sides may use a name
    for token in (host, guest):
        set_ready(lobby, token, True)
    assert lobby.stage is Stage.SETUP
    for viewer in (host, guest, None):
        assert [s["names"] for s in lobby.to_json(viewer)["seats"]] == [["Tantive IV", ""], ["", "Tantive IV"]]


def test_a_ship_name_is_trimmed_cut_and_otherwise_kept(settings, cfg, rng, rules, pair):
    lobby, host = new_lobby(settings, "Carter", cfg, rng)

    def kept(*names: str) -> tuple[str, ...]:
        set_fleet(lobby, host, rules.factions[0], pair, cfg, names=list(names))
        assert lobby.to_json(host)["problems"] == []
        return lobby.seats[HOST_SEAT].names

    assert kept("x" * 40, "  Home \t  One ") == ("x" * cfg.ship_name_max_chars, "Home One")
    assert kept("\N{ROCKET}" * 40, "")[0] == "\N{ROCKET}" * cfg.ship_name_max_chars  # counted in characters
    assert kept("   ", "\n") == ("", "")  # only blanks: unnamed, and two unnamed ships do not share a name
    assert kept(AWKWARD_NAME, "") == (AWKWARD_NAME, "")
    card = next(c for c in catalog() if c.id == pair[0])
    assert kept(f"{card.name} 2", "")[0] == f"{card.name} 2"[:cfg.ship_name_max_chars].rstrip()


FAMILY = "\N{MAN}\u200d\N{WOMAN}\u200d\N{GIRL}"  # one emoji: three joined by zero-width joiners
HEART = "\N{HEAVY BLACK HEART}\ufe0f"  # one emoji: a character and the mark that has it drawn in colour
DIRECTIONS = [chr(c) for c in (*range(0x202A, 0x202F), *range(0x2066, 0x206A))]  # embeddings, overrides, isolates


# The page tidies a name the same way before it sends it (web/src/lib/format.ts, ``tidyShipName``), and knows the
# answer to its message by the names in it: the same examples are in format.test.ts.
@pytest.mark.parametrize("typed, kept", [
    ("E\u0301toile", "\u00c9toile"),  # a letter and its accent as one character
    ("\u200b", ""), ("\u200d \u2060\ufeff", ""), ("\x00\x07", ""), ("\u3164", ""), ("\ufe0f", ""),  # nothing to see
    ("\x1cHome\x85One", "Home One"),
    (FAMILY, FAMILY), (HEART, HEART), (f"  {FAMILY}  One ", f"{FAMILY} One"),
    ("\u200b" * 30 + "A", ""),  # nothing to see in what is left once it is cut
    # The marks that give the text after them a direction are dropped: they would turn the words around the name too.
    ("\u202eenO\u202c emoH", "enO emoH"), ("\u2067Home\u2069 One", "Home One"),
    *((f"Ho{mark}me", "Home") for mark in DIRECTIONS), ("".join(DIRECTIONS), ""),
    ("E\u202a\u0301toile", "\u00c9toile"), ("Home \u202d One", "Home One"),  # as if they had never been there
    ("\u202a" * 30 + "A", "A"),
    ("\u17b4", ""), ("\u17b5", ""), ("\U000e0100", ""), ("\U000e01ef", ""),  # marks that show nothing by themselves
    ("\u17b3", "\u17b3"), ("A\U000e0100", "A\U000e0100"),
])
def test_a_ship_name_is_composed_and_has_something_to_see(settings, cfg, rng, rules, pair, typed, kept):
    lobby, host = new_lobby(settings, "Carter", cfg, rng)
    set_fleet(lobby, host, rules.factions[0], pair, cfg, names=[typed, ""])
    assert lobby.seats[HOST_SEAT].names == (kept, "")
    set_fleet(lobby, host, rules.factions[0], pair, cfg, names=[kept, ""])
    assert lobby.seats[HOST_SEAT].names == (kept, "")  # a tidied name is kept as it is


def test_two_ways_to_write_one_name_are_one_name(settings, cfg, rng, rules, pair):
    lobby, host = new_lobby(settings, "Carter", cfg, rng)
    set_fleet(lobby, host, rules.factions[0], pair, cfg, names=["E\u0301toile", "\u00c9toile"])
    assert len(lobby.to_json(host)["problems"]) == 1
    set_fleet(lobby, host, rules.factions[0], pair, cfg, names=["\u200b", "\u200b"])  # two unnamed ships
    assert lobby.to_json(host)["problems"] == []


def test_two_ships_of_a_fleet_may_not_share_a_name(settings, cfg, rng, rules, pair):
    lobby, host, _guest = _two_players(settings, cfg, rng)
    set_fleet(lobby, host, rules.factions[0], pair, cfg, names=["Tantive IV", " tantive iv "])
    (problem,) = lobby.to_json(host)["problems"]
    assert is_sentence(problem) and "Tantive IV" in problem
    with pytest.raises(LobbyError) as refused:
        set_ready(lobby, host, True)
    assert problem in str(refused.value) and not lobby.seats[HOST_SEAT].ready
    set_fleet(lobby, host, rules.factions[0], pair, cfg, names=["Tantive IV", "Tantive V"])
    set_ready(lobby, host, True)
    assert lobby.seats[HOST_SEAT].ready


def test_names_that_do_not_fit_the_fleet_are_refused(settings, cfg, rng, rules, pair):
    lobby, host = new_lobby(settings, "Carter", cfg, rng)
    set_fleet(lobby, host, rules.factions[0], pair, cfg, names=["Tantive IV", ""])
    before = lobby.to_storage()
    for bad in ([], ["one"], ["one", "two", "three"], ["one", 2], ["one", None], "ab", {"0": "one", "1": "two"}, 3):
        with pytest.raises(LobbyError) as refused:
            set_fleet(lobby, host, rules.factions[0], pair, cfg, names=bad)
        assert is_sentence(str(refused.value))
        assert lobby.to_storage() == before


def test_a_fleet_without_names_is_all_unnamed(settings, cfg, rng, rules, pair, bot_name):
    lobby, host = new_lobby(settings, "Carter", cfg, rng)
    assert lobby.to_json(host)["seats"][HOST_SEAT]["names"] == []  # no fleet yet
    set_fleet(lobby, host, rules.factions[0], pair, cfg, names=["Tantive IV", ""])
    set_fleet(lobby, host, rules.factions[0], pair, cfg)
    assert lobby.seats[HOST_SEAT].names == ("", "")
    set_bot(lobby, host, GUEST_SEAT, bot_name, rules.factions[1])
    bot = lobby.seats[GUEST_SEAT]
    assert bot.fleet and bot.names == ("",) * len(bot.fleet)


def test_changing_only_a_name_clears_ready(settings, cfg, rng, rules, pair):
    lobby, host, _guest = _two_players(settings, cfg, rng)
    set_fleet(lobby, host, rules.factions[0], pair, cfg)
    set_ready(lobby, host, True)
    set_fleet(lobby, host, rules.factions[0], pair, cfg, names=["Tantive IV", ""])
    assert not lobby.seats[HOST_SEAT].ready


def test_a_lobby_saved_before_ships_had_names_loads_with_none(settings, cfg, rng, rules, pair):
    lobby, host, _guest = _two_players(settings, cfg, rng)
    set_fleet(lobby, host, rules.factions[0], pair, cfg)
    saved = lobby.to_storage()
    for seat in saved["seats"]:
        del seat["names"]
    old = Lobby.from_storage(saved)
    assert old == lobby and old.seats[HOST_SEAT].names == ("", "")
    assert ship_names(old) == {}


@pytest.mark.parametrize("damaged", [[], ["Tantive IV"], ["a", "b", "c"], "ab", None, ["a", 2], ["a", None],
                                     {"a": 1, "b": 2}, 7])
def test_saved_names_that_do_not_fit_the_fleet_are_read_as_none(settings, cfg, rng, rules, pair, damaged):
    lobby, host, _guest = _two_players(settings, cfg, rng)
    set_fleet(lobby, host, rules.factions[0], pair, cfg, names=["Tantive IV", ""])
    saved = lobby.to_storage()
    saved["seats"][HOST_SEAT]["names"] = damaged
    assert Lobby.from_storage(saved).seats[HOST_SEAT].names == ("", "")


def test_ship_names_run_through_both_fleets_as_the_game_numbers_its_ships(settings, cfg, rng, rules, pair):
    lobby, host, guest = _two_players(settings, cfg, rng)
    set_fleet(lobby, host, rules.factions[0], pair, cfg, names=["", "Tantive IV"])
    set_fleet(lobby, guest, rules.factions[0], pair, cfg, names=["Home One", ""])
    assert ship_names(lobby) == {1: "Tantive IV", 2: "Home One"}


# ---- squadrons ----

TIE, X_WING = "tie-fighter-squadron", "x-wing-squadron"
VICTORY = "victory-ii-class-star-destroyer"
SQUADRONS_OFF = "This game is played without squadrons; take the squadrons out of your fleet."


def _without_squadrons(settings: Settings) -> Settings:
    return replace(settings, features={"squadrons": False})


def test_set_fleet_with_squadrons(settings, cfg, rng, rules):
    lobby, host, guest = _two_players(settings, cfg, rng)
    set_fleet(lobby, host, rules.factions[0], [VICTORY], cfg, names=["Relentless"], squadrons=[TIE, TIE])
    seat = lobby.seats[HOST_SEAT]
    assert (seat.fleet, seat.names, seat.squadrons) == ((VICTORY,), ("Relentless",), (TIE, TIE))
    mine, theirs = (lobby.to_json(token)["seats"][HOST_SEAT] for token in (host, guest))
    assert (mine["ships"], mine["squadron_count"], mine["points"]) == (1, 2, 85 + 2 * 8)
    assert (theirs["ships"], theirs["squadron_count"], theirs["points"]) == (1, 2, 85 + 2 * 8)
    assert mine["squadrons"] == [TIE, TIE] and "squadrons" not in theirs  # hidden while fleets are built
    assert lobby.to_json(host)["problems"] == []
    set_fleet(lobby, host, rules.factions[0], [VICTORY], cfg)  # left out: none
    assert lobby.seats[HOST_SEAT].squadrons == ()


def test_illegal_squadrons_block_ready(settings, cfg, rng, rules):
    lobby, host, _guest = _two_players(settings, cfg, rng)
    set_fleet(lobby, host, rules.factions[0], [VICTORY], cfg, squadrons=[TIE] * 8)
    problem = "The squadrons cost 64 points; at most 60 of a fleet's 180 points may be squadrons."
    assert lobby.to_json(host)["problems"] == [problem]
    with pytest.raises(LobbyError) as refusal:
        set_ready(lobby, host, True)
    assert str(refusal.value) == f"Your fleet is not ready: {problem}"


@pytest.mark.parametrize("bad", [TIE, None, 3, {TIE: 1}, [3], [None], [[TIE]], [True], [math.nan],
                                 [TIE, "no-such-squadron"], [VICTORY]])
def test_hostile_squadrons_change_nothing(settings, cfg, rng, rules, bad):
    lobby, host, _guest = _two_players(settings, cfg, rng)
    set_fleet(lobby, host, rules.factions[0], [VICTORY], cfg, squadrons=[TIE])
    before = lobby.to_storage()
    with pytest.raises(LobbyError) as refusal:
        set_fleet(lobby, host, rules.factions[1], [], cfg, squadrons=bad)
    assert is_sentence(str(refusal.value)) and lobby.to_storage() == before


def test_too_many_squadrons_refused(settings, cfg, rng, rules):
    lobby, host, _guest = _two_players(settings, cfg, rng)
    most = [TIE] * cfg.fleet_max_squadrons
    set_fleet(lobby, host, rules.factions[0], [VICTORY], cfg, squadrons=most)
    with pytest.raises(LobbyError) as refusal:
        set_fleet(lobby, host, rules.factions[0], [VICTORY], cfg, squadrons=[*most, TIE])
    assert str(refusal.value) == f"A fleet can have at most {cfg.fleet_max_squadrons} squadrons."
    assert lobby.seats[HOST_SEAT].squadrons == tuple(most)


def test_squadrons_in_a_game_without_them_block_ready(settings, cfg, rng, rules):
    """The switch turned off with squadrons in a fleet: one sentence, whatever else is wrong with them; none is lost."""
    lobby, host, guest = _two_players(settings, cfg, rng)
    set_fleet(lobby, host, rules.factions[0], [VICTORY], cfg, squadrons=[TIE] * 30)
    lobby.settings = _without_squadrons(lobby.settings)
    assert lobby.to_json(host)["problems"] == [SQUADRONS_OFF] and is_sentence(SQUADRONS_OFF)
    with pytest.raises(LobbyError) as refusal:
        set_ready(lobby, host, True)
    assert SQUADRONS_OFF in str(refusal.value)
    assert lobby.seats[HOST_SEAT].squadrons == (TIE,) * 30
    set_fleet(lobby, host, rules.factions[0], [VICTORY], cfg)
    set_ready(lobby, host, True)
    assert lobby.seats[HOST_SEAT].ready


def test_a_bot_has_squadrons_when_the_game_has(settings, cfg, rng, rules, bot_name):
    for faction in rules.factions:
        lobby, host = new_lobby(settings, "Carter", cfg, rng)
        set_bot(lobby, host, GUEST_SEAT, bot_name, faction)
        bot, limit = lobby.seats[GUEST_SEAT], settings.points_limit
        assert bot.fleet == auto_fleet(faction, limit, rules, squadrons=True)
        cost = {card.id: card.points for card in catalog()}
        left = limit - sum(cost[card] for card in bot.fleet)
        assert bot.squadrons == auto_squadrons(faction, limit, left, rules) != ()
        assert check_fleet(bot.fleet, faction, limit, rules, bot.squadrons) == []

        lobby, host = new_lobby(_without_squadrons(settings), "Carter", cfg, rng)
        set_bot(lobby, host, GUEST_SEAT, bot_name, faction)
        bot = lobby.seats[GUEST_SEAT]
        assert (bot.fleet, bot.squadrons) == (auto_fleet(faction, limit, rules), ())


# A lobby as it was stored before a seat had squadrons. Never made anew from ``to_storage``.
OLD_LOBBY = """{"passcode": "HVUEN8",
 "settings": {"ruleset": "amg-1.6.0", "points_limit": 180, "play_area": "core",
              "features": {"contain_token": true, "damage_effects": true, "flotillas": true, "salvo_token": true,
                           "scatter_token": true, "squadrons": true}, "move_seconds": null},
 "seats": [{"name": "Carter", "token": "a-host-token", "bot": null, "faction": "Galactic Empire",
            "fleet": ["victory-ii-class-star-destroyer"], "names": ["Relentless"], "ready": false},
           {"name": "Sam", "token": "a-guest-token", "bot": null, "faction": "Rebel Alliance",
            "fleet": ["cr90-corvette-a"], "names": [""], "ready": true}],
 "stage": "fleets", "host_token": "a-host-token", "seed": 8744744311366254845}"""


def test_squadrons_are_stored_and_a_lobby_saved_before_them_has_none(settings, cfg, rng, rules):
    lobby, host, _guest = _two_players(settings, cfg, rng)
    set_fleet(lobby, host, rules.factions[0], [VICTORY], cfg, names=["Relentless"], squadrons=[TIE, TIE])
    assert Lobby.from_storage(json.loads(json.dumps(lobby.to_storage()))) == lobby
    old = Lobby.from_storage(json.loads(OLD_LOBBY))
    assert [seat.squadrons for seat in old.seats] == [(), ()]
    assert (old.seats[HOST_SEAT].fleet, old.seats[HOST_SEAT].names) == ((VICTORY,), ("Relentless",))
    assert (old.passcode, old.stage, old.settings.points_limit) == ("HVUEN8", Stage.FLEETS, 180)
    set_ready(old, "a-host-token", True)
    assert old.seats[HOST_SEAT].ready and old.stage is Stage.SETUP


def test_squadrons_do_not_move_the_ships_names(settings, cfg, rng, rules):
    lobby, host, guest = _two_players(settings, cfg, rng)
    for token, faction, card, squadron in ((host, rules.factions[0], VICTORY, TIE),
                                           (guest, rules.factions[1], "cr90-corvette-a", X_WING)):
        set_fleet(lobby, token, faction, [card], cfg, names=[f"{faction} One"], squadrons=[squadron])
    assert ship_names(lobby) == {0: f"{rules.factions[0]} One", 1: f"{rules.factions[1]} One"}
