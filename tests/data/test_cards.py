import json
import shutil
import tomllib
from pathlib import Path

import pytest

from armada.data import cards
from armada.data.cards import ZONES, card_sources, load_ship_card, ship_ids
from armada.data.config import playable_ship_ids
from armada.rules.compiler import load_ruleset
from armada.rulesets import list_features

IMPERIAL_I = "imperial-i-class-star-destroyer"
RULESET = "amg-1.6.0"
OFFICIAL_POINTS = tomllib.loads((Path(__file__).parent / "official_points.toml").read_text())["points"]
FACTIONS = {"Galactic Empire", "Rebel Alliance", "Galactic Republic", "Separatist Alliance"}
FLOTILLAS = {
    "gozanti-class-cruisers", "gozanti-class-assault-carriers", "gozanti-class-cruisers-separatist",
    "gr-75-medium-transports", "gr-75-combat-retrofits",
}
SECOND_FACTION = {  # cards printed for two factions: the second one's id names its faction
    "venator-ii-class-star-destroyer-imperial": ("venator-ii-class-star-destroyer", "Galactic Empire"),
    "providence-class-carrier-rebel": ("providence-class-carrier", "Rebel Alliance"),
    "victory-i-class-star-destroyer-republic": ("victory-i-class-star-destroyer", "Galactic Republic"),
    "gozanti-class-cruisers-separatist": ("gozanti-class-cruisers", "Separatist Alliance"),
}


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


@pytest.mark.parametrize("field", ["attack", "squadron-attack"])
def test_armament_of_the_wrong_length_is_an_error(own_dir, field):
    source = _vendored_file("cr90-corvette-a")
    raw = json.loads(source.read_text())
    card = raw[0] if isinstance(raw, list) else raw
    counts = card[field]["front"] if field == "attack" else card[field]
    counts.append(1)
    (own_dir / source.name).write_text(json.dumps(raw))
    with pytest.raises(ValueError, match="3 dice counts"):
        load_ship_card("cr90-corvette-a")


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


def test_sixty_ships_are_playable():
    assert len(playable_ship_ids()) == 60


@pytest.mark.parametrize("ship_id", playable_ship_ids())
def test_playable_card_is_complete(ship_id):
    card = load_ship_card(ship_id)
    assert card.faction in FACTIONS
    assert card.size in load_ruleset(RULESET).rules.size_classes
    assert set(card.shields) == set(card.battery) == set(ZONES)
    assert sorted(card.speed_chart) == list(range(1, max(card.speed_chart) + 1))
    assert all(len(joints) == speed for speed, joints in card.speed_chart.items())
    assert card.defense_tokens


def test_every_defense_token_has_a_rule():
    every_feature = {f.name: True for f in list_features(RULESET)}
    entries = load_ruleset(RULESET, features=every_feature).entries
    tokens = {t for ship_id in playable_ship_ids() for t in load_ship_card(ship_id).defense_tokens}
    assert {t for t in tokens if f"defense_token.{t}" not in entries} == set()


def test_flotillas():
    assert {i for i in playable_ship_ids() if load_ship_card(i).flotilla} == FLOTILLAS


@pytest.mark.parametrize("ship_id", SECOND_FACTION)
def test_card_of_two_factions(ship_id):
    first, faction = SECOND_FACTION[ship_id]
    assert {ship_id, first} <= set(playable_ship_ids())
    assert load_ship_card(ship_id).faction == faction != load_ship_card(first).faction


@pytest.mark.parametrize("ship_id", OFFICIAL_POINTS)
def test_points_are_official_not_community_edition(ship_id):
    assert load_ship_card(ship_id).points == OFFICIAL_POINTS[ship_id]
