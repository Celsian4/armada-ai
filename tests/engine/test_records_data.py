"""A record names the ship data it was made with, and replaying it under other data is refused."""

import json
import shutil
import tomllib
from dataclasses import replace

import pytest

from armada.data import cards, config, squadrons
from armada.display.config import load_display_config
from armada.display.session import Session
from armada.engine.records import GameRecord, check_record_data, replay, ship_data_hash
from armada.scenarios.scenario import load_scenario, scenario_to_toml
from armada.seats.random_seat import RandomSeat
from armada.seats.runner import play
from armada.web import stats
from armada.web.replay import replays
from armada.web.room import GameRoom
from tests.squadrons import squadron_scenario

RS = "amg-1.6.0"
SCENARIO = "core_learn"
REFUSED = "ship data"
OTHER = "0" * 64
# ``ship_data_hash`` of SCENARIO's cards on main before the squadron base was corrected from 38.0 to 34.6 mm. Old
# records hold it, so it may change only with these ships' cards, hulls or the other measurements.
SHIP_ONLY_HASH = "75d271103616d3be08e4b63916a3115d2e34606a21ae61917932d9a09670b1bc"
SQUADRON_IDS = ("tie-fighter-squadron", "x-wing-squadron")


def _clear():
    for cached in (cards._ship_index, cards.load_ship_card, config.hull_index, config.load_ship_geometry,
                   squadrons._squadron_index, squadrons.load_squadron_card):
        cached.cache_clear()


@pytest.fixture(scope="module")
def record() -> GameRecord:
    return play(RS, SCENARIO, [RandomSeat(1), RandomSeat(2)], 5)


@pytest.fixture
def card_ids() -> tuple[str, ...]:
    return load_scenario(SCENARIO).card_ids()


@pytest.fixture
def data_copy(tmp_path, monkeypatch):
    """Copies of the hull geometry, our card folder, the measurements and the squadron cards, which a test may
    change."""
    geometry, own, data = tmp_path / "geometry", tmp_path / "cards", tmp_path / "data"
    squadron_cards = tmp_path / "squadron_cards"
    shutil.copytree(config.SHIP_GEOMETRY_DIR, geometry)
    shutil.copytree(cards.OWN_CARD_DIR, own)
    shutil.copytree(squadrons.SQUADRON_CARD_DIR, squadron_cards)
    data.mkdir()
    for table in config.DATA_DIR.glob("*.toml"):
        shutil.copy(table, data)
    monkeypatch.setattr(config, "SHIP_GEOMETRY_DIR", geometry)
    monkeypatch.setattr(cards, "OWN_CARD_DIR", own)
    monkeypatch.setattr(config, "DATA_DIR", data)
    monkeypatch.setattr(squadrons, "SQUADRON_CARD_DIR", squadron_cards)
    _clear()
    yield geometry, own, data, squadron_cards
    _clear()


def test_a_record_names_the_data_of_its_ships_and_replays(record, card_ids):
    assert record.data_hash == ship_data_hash(card_ids)
    assert json.loads(record.to_json())["data_hash"] == record.data_hash
    again = GameRecord.from_json(record.to_json())
    assert again == record
    check_record_data(again, card_ids)
    assert replay(again).result() == record.result


def test_a_record_from_before_the_hash_reads_as_having_none(record):
    d = json.loads(record.to_json())
    del d["data_hash"]
    assert GameRecord.from_json(json.dumps(d)).data_hash is None


@pytest.mark.parametrize("data_hash", [None, OTHER], ids=["missing", "other"])
def test_every_replay_refuses_other_ship_data(record, data_hash):
    stale = replace(record, data_hash=data_hash)
    scenario = load_scenario(SCENARIO)
    text = scenario_to_toml(scenario)
    seated = replace(stale, seats=("random", "random"))
    for replayed in (lambda: replay(stale),
                     lambda: GameRoom.from_record(seated, text),
                     lambda: replays(seated, text),
                     lambda: stats.moves(stale, scenario),
                     lambda: Session.from_record(seated, load_display_config())):
        with pytest.raises(ValueError, match=REFUSED):
            replayed()


def test_hash_ignores_order_and_repetition(card_ids):
    assert len(set(card_ids)) > 1
    assert ship_data_hash(card_ids) == ship_data_hash([*reversed(card_ids), *card_ids])
    assert ship_data_hash(card_ids) != ship_data_hash(card_ids[:1])


def test_hash_changes_with_a_point_of_a_hull(data_copy, card_ids):
    geometry = data_copy[0]
    before = ship_data_hash(card_ids)
    path = geometry / f"{config.load_ship_geometry(card_ids[0]).hull}.toml"
    raw = tomllib.loads(path.read_text())
    name, (x, y) = next(iter(raw["arc_points"].items()))
    head, table = path.read_text().split("[arc_points]")
    lines = table.split("\n")
    at = next(i for i, line in enumerate(lines) if line.split("=")[0].strip() == name)
    lines[at] = f"{name} = [{x + 0.001}, {y}]"
    path.write_text(head + "[arc_points]" + "\n".join(lines))
    _clear()
    assert ship_data_hash(card_ids) != before


def test_hash_changes_with_a_cards_points(data_copy, card_ids):
    own = data_copy[1]
    before = ship_data_hash(card_ids)
    source = cards.card_sources()[card_ids[0]]
    raw = json.loads(source.read_text())
    card = raw[0] if isinstance(raw, list) else raw
    card["points"] = int(card["points"]) + 1
    target = source if source.is_relative_to(own) else own / source.name
    target.write_text(json.dumps(raw))
    _clear()
    assert ship_data_hash(card_ids) != before


def test_hash_changes_with_a_measurement(data_copy, card_ids):
    path = data_copy[2] / "measurements.toml"
    before = ship_data_hash(card_ids)
    path.write_text(path.read_text() + "\n[added_table]\nvalue = 1\n")
    assert ship_data_hash(card_ids) != before


def _rewrite_card(own, card_id, change):
    """Change the file of ``card_id`` in our (copied) card folder, or put a changed copy of the vendored one there."""
    source = cards.card_sources()[card_id]
    raw = json.loads(source.read_text())
    change(raw[0] if isinstance(raw, list) else raw)
    (source if source.is_relative_to(own) else own / source.name).write_text(json.dumps(raw))
    _clear()


@pytest.mark.parametrize("key, value", [("name", "Another name"), ("slots", ["Turbolasers", "Title"])])
def test_hash_ignores_a_cards_display_fields(data_copy, card_ids, key, value):
    before = ship_data_hash(card_ids)
    _rewrite_card(data_copy[1], card_ids[0], lambda card: card.update({key: value}))
    assert getattr(cards.load_ship_card(card_ids[0]), key) == (tuple(value) if key == "slots" else value)
    assert ship_data_hash(card_ids) == before


def test_hash_ignores_the_drawing_a_hull_uses(data_copy, card_ids):
    before = ship_data_hash(card_ids)
    hull = config.load_ship_geometry(card_ids[0]).hull
    path = data_copy[0] / f"{hull}.toml"
    lines = [line for line in path.read_text().split("\n") if not line.startswith("art =")]
    path.write_text("\n".join(['art = "another"', *lines]))
    _clear()
    assert config.load_ship_geometry(card_ids[0]).art == "another"
    assert ship_data_hash(card_ids) == before


def test_hash_changes_with_a_cards_hull_points(data_copy, card_ids):
    before = ship_data_hash(card_ids)
    _rewrite_card(data_copy[1], card_ids[0], lambda card: card.update(hull=int(card["hull"]) + 1))
    assert ship_data_hash(card_ids) != before


def _set_squadron_base(data, line):
    """Replace the line of ``[squadron_base]`` that sets ``line``'s key in the (copied) measurements."""
    path = data / "measurements.toml"
    head, table = path.read_text().split("[squadron_base]")
    lines = table.split("\n")
    at = next(i for i, old in enumerate(lines) if old.split("=")[0].strip() == line.split("=")[0].strip())
    lines[at] = line
    path.write_text(head + "[squadron_base]" + "\n".join(lines))


def _rewrite_squadron(folder, squadron_id, **change):
    (path,) = folder.rglob(f"{squadron_id}.json")
    path.write_text(json.dumps(json.loads(path.read_text()) | change))
    _clear()


def test_hash_of_ships_only_is_what_it_was_before_the_squadron_base_was_corrected(card_ids):
    assert config.load_measurements().squadron_base.diameter_mm == 34.6
    assert ship_data_hash(card_ids) == SHIP_ONLY_HASH
    assert ship_data_hash(card_ids, ()) == SHIP_ONLY_HASH


@pytest.mark.parametrize("line", ["diameter_mm = 40.0", "clip_polygon_sides = 64", "confirmed = true"])
def test_the_squadron_base_counts_only_in_a_game_with_squadrons(data_copy, card_ids, line):
    before = ship_data_hash(card_ids, SQUADRON_IDS)
    _set_squadron_base(data_copy[2], line)
    assert ship_data_hash(card_ids) == SHIP_ONLY_HASH
    assert ship_data_hash(card_ids, SQUADRON_IDS) != before


def test_hash_changes_with_the_squadrons_in_the_game(card_ids):
    hashes = [ship_data_hash(card_ids, ids) for ids in ((), SQUADRON_IDS[:1], SQUADRON_IDS[1:], SQUADRON_IDS)]
    assert len(set(hashes)) == len(hashes)


def test_hash_ignores_order_and_repetition_of_squadrons(card_ids):
    assert (ship_data_hash(card_ids, SQUADRON_IDS)
            == ship_data_hash(card_ids, [*reversed(SQUADRON_IDS), *SQUADRON_IDS]))


@pytest.mark.parametrize("change", [{"points": 14}, {"hull": 6}, {"keywords": {"bomber": 1}}],
                         ids=["points", "hull", "keywords"])
def test_hash_changes_with_a_squadron_card(data_copy, card_ids, change):
    before = ship_data_hash(card_ids, SQUADRON_IDS)
    _rewrite_squadron(data_copy[3], "x-wing-squadron", **change)
    assert ship_data_hash(card_ids, SQUADRON_IDS) != before
    assert ship_data_hash(card_ids) == SHIP_ONLY_HASH


def test_hash_ignores_a_squadrons_name(data_copy, card_ids):
    before = ship_data_hash(card_ids, SQUADRON_IDS)
    _rewrite_squadron(data_copy[3], "x-wing-squadron", name="Another name")
    assert squadrons.load_squadron_card("x-wing-squadron").name == "Another name"
    assert ship_data_hash(card_ids, SQUADRON_IDS) == before


def _every_replay(record, scenario):
    """Every way to play a record again, each called with no argument."""
    text, config = scenario_to_toml(scenario), load_display_config()
    return (lambda: replay(record, scenario), lambda: GameRoom.from_record(record, text),
            lambda: replays(record, text), lambda: stats.moves(record, scenario),
            lambda: Session.from_record(record, config, scenario=scenario))


@pytest.fixture(scope="module")
def squadron_record() -> GameRecord:
    return replace(play(RS, squadron_scenario(), [RandomSeat(1), RandomSeat(2)], 5), seats=("random", "random"))


def test_a_record_names_the_data_of_its_squadrons_and_every_replay_takes_it(squadron_record):
    scenario = squadron_scenario()
    assert squadron_record.data_hash == ship_data_hash(scenario.card_ids(), scenario.squadron_ids())
    assert squadron_record.data_hash != ship_data_hash(scenario.card_ids())
    for replayed in _every_replay(squadron_record, scenario):
        replayed()
    room = GameRoom.from_record(squadron_record, scenario_to_toml(scenario))
    assert room.record().data_hash == squadron_record.data_hash
    session = Session.from_record(squadron_record, load_display_config(), scenario=scenario)
    assert session.record().data_hash == squadron_record.data_hash


def test_every_replay_refuses_other_squadron_data(data_copy, squadron_record):
    _rewrite_squadron(data_copy[3], "x-wing-squadron", hull=6)
    for replayed in _every_replay(squadron_record, squadron_scenario()):
        with pytest.raises(ValueError, match=REFUSED):
            replayed()


def test_every_replay_refuses_another_squadron_base(data_copy, squadron_record):
    _set_squadron_base(data_copy[2], "diameter_mm = 40.0")
    for replayed in _every_replay(squadron_record, squadron_scenario()):
        with pytest.raises(ValueError, match=REFUSED):
            replayed()
