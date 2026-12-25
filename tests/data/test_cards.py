import json
import shutil

import pytest

from armada.data import cards
from armada.data.cards import card_sources, load_ship_card, ship_ids

IMPERIAL_I = "imperial-i-class-star-destroyer"


def _clear_caches():
    cards._ship_index.cache_clear()
    cards.load_ship_card.cache_clear()


@pytest.fixture
def own_dir(tmp_path, monkeypatch):
    """Point our card folder at an empty temporary one for the length of a test."""
    monkeypatch.setattr(cards, "OWN_CARD_DIR", tmp_path)
    _clear_caches()
    yield tmp_path
    _clear_caches()


def _vendored_file(ship_id):
    (path,) = (cards.CARD_DIR / "ship-card").rglob(f"{ship_id}.json")
    return path


def _points(path):
    raw = json.loads(path.read_text())
    return (raw[0] if isinstance(raw, list) else raw)["points"]



def test_speed_chart_conversion():
    vsd = load_ship_card("victory-ii-class-star-destroyer")
    assert max(vsd.speed_chart) == 2
    assert vsd.size == "medium"
    cr90 = load_ship_card("cr90-corvette-a")
    assert sorted(cr90.speed_chart) == [1, 2, 3, 4]
    for card in (vsd, cr90):
        for speed, joints in card.speed_chart.items():
            assert len(joints) == speed
            assert all(v in (0, 1, 2) for v in joints)


def test_card_fields():
    neb = load_ship_card("nebulon-b-escort-frigate")
    assert neb.hull > 0
    assert set(neb.shields) == {"front", "left", "right", "rear"}
    assert set(neb.battery) == {"front", "left", "right", "rear"}
    assert len(neb.anti_squadron) == 3
    assert neb.points > 0


def test_own_card_replaces_vendored():
    (own,) = cards.OWN_CARD_DIR.rglob(f"{IMPERIAL_I}.json")
    assert load_ship_card(IMPERIAL_I).points == _points(own)
    assert _points(own) != _points(_vendored_file(IMPERIAL_I))
    assert card_sources()[IMPERIAL_I] == own


def test_flotilla_defaults_false():
    assert load_ship_card("cr90-corvette-a").flotilla is False


def test_flotilla_flag_read(own_dir):
    source = _vendored_file("cr90-corvette-a")
    raw = json.loads(source.read_text())
    (raw[0] if isinstance(raw, list) else raw)["flotilla"] = True
    (own_dir / source.name).write_text(json.dumps(raw))
    assert load_ship_card("cr90-corvette-a").flotilla is True


def test_ship_ids_is_the_union_sorted(own_dir):
    source = _vendored_file("cr90-corvette-a")
    (own_dir / "faction").mkdir()
    shutil.copy(source, own_dir / "faction" / "only-ours.json")
    shutil.copy(source, own_dir / "faction" / source.name)
    vendored = {p.stem for p in (cards.CARD_DIR / "ship-card").rglob("*.json")}
    assert ship_ids() == sorted(vendored | {"only-ours"})
    assert load_ship_card("only-ours").name == load_ship_card(source.stem).name


def test_same_id_twice_in_one_folder_is_an_error(own_dir):
    source = _vendored_file("cr90-corvette-a")
    paths = [own_dir / name / source.name for name in ("one", "two")]
    for path in paths:
        path.parent.mkdir()
        shutil.copy(source, path)
    with pytest.raises(ValueError) as error:
        ship_ids()
    assert all(str(path) in str(error.value) for path in paths)
