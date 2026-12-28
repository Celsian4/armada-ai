import json
import shutil
from collections import Counter
from dataclasses import FrozenInstanceError

import pytest

from armada.data import cards, squadrons
from armada.data.config import load_measurements
from armada.data.squadrons import load_squadron_card, squadron_ids, squadron_keywords, squadron_spots

FACTION_FOLDERS = {
    "Galactic Empire": "galactic-empire", "Rebel Alliance": "rebel-alliance",
    "Galactic Republic": "galactic-republic", "Separatist Alliance": "separatist-alliance",
}
TYPES = {
    "tie-fighter", "tie-interceptor", "tie-bomber", "tie-advanced", "tie-defender", "tie-phantom", "aggressor",
    "firespray-31", "jumpmaster-5000", "lambda-shuttle", "mandalorian-gauntlet", "vt-49-decimator", "yv-666",
    "a-wing", "b-wing", "e-wing", "x-wing", "y-wing", "z-95", "hwk-290", "lancer", "scurrg-h-6", "vcx-100",
    "yt-1300", "yt-2400",
    "arc-170", "btl-b-y-wing", "delta-7", "v-19-torrent",
    "belbullab-22", "droid-tri-fighter", "hyena-bomber", "vulture",
}
NAMED = {  # the unique cards and the type each flies
    "black-squadron": "tie-fighter", "gamma-squadron": "tie-bomber", "saber-squadron": "tie-interceptor",
    "tempest-squadron": "tie-advanced", "gold-squadron": "y-wing", "green-squadron": "a-wing",
    "dagger-squadron": "b-wing", "rogue-squadron": "x-wing", "corran-horn": "e-wing", "wat-tambor": "belbullab-22",
}
IRREGULAR_TYPES = {  # one model on a single peg (RRG p.10)
    "aggressor", "firespray-31", "jumpmaster-5000", "lambda-shuttle", "mandalorian-gauntlet", "vt-49-decimator",
    "yv-666", "hwk-290", "lancer", "scurrg-h-6", "vcx-100", "yt-1300", "yt-2400",
}
KEYWORDS = {
    "adept", "ai_battery", "ai_anti_squadron", "assault", "bomber", "cloak", "counter", "dodge", "escort", "grit",
    "heavy", "intel", "relay", "rogue", "screen", "snipe", "strategic", "swarm",
}
NUMBERED = {"adept", "ai_battery", "ai_anti_squadron", "counter", "dodge", "relay", "snipe"}
POINTS = {  # where the sources or the pictures disagree: docs/reference/squadron-card-check.md
    "tie-phantom-squadron": 14, "lambda-class-shuttle": 15, "vcx-100-freighter": 15,
    "delta-7-aethersprite-squadron": 17, "belbullab-22-starfighter-squadron": 15, "wat-tambor": 20,
    "aggressor-assault-fighter": 15, "mandalorian-gauntlet-fighter": 18, "e-wing-squadron": 14,
    "lancer-class-pursuit-craft": 14, "vt-49-decimator": 22,
}
CARD = "x-wing-squadron"


def _clear_caches():
    for cached in (squadrons._squadron_index, squadrons.load_squadron_card, squadrons.squadron_keywords,
                   squadrons.squadron_spots):
        cached.cache_clear()


@pytest.fixture
def card_file(tmp_path, monkeypatch):
    """The file of CARD in a temporary card folder that holds no other, for a test to change."""
    (source,) = squadrons.SQUADRON_CARD_DIR.rglob(f"{CARD}.json")
    path = tmp_path / source.parent.name / source.name
    path.parent.mkdir()
    shutil.copy(source, path)
    monkeypatch.setattr(squadrons, "SQUADRON_CARD_DIR", tmp_path)
    _clear_caches()
    yield path
    _clear_caches()


@pytest.fixture
def keyword_file(tmp_path, monkeypatch):
    """A copy of the keyword table, for a test to change."""
    path = tmp_path / "keywords.toml"
    shutil.copy(squadrons.KEYWORD_FILE, path)
    monkeypatch.setattr(squadrons, "KEYWORD_FILE", path)
    _clear_caches()
    yield path
    _clear_caches()


def test_forty_three_cards_by_faction():
    assert len(squadron_ids()) == 43
    assert squadron_ids() == sorted(set(squadron_ids()))
    assert Counter(load_squadron_card(i).faction for i in squadron_ids()) == {
        "Galactic Empire": 17, "Rebel Alliance": 17, "Galactic Republic": 4, "Separatist Alliance": 5}


def test_every_type_is_used_and_no_other():
    assert len(TYPES) == 33
    assert {load_squadron_card(i).type for i in squadron_ids()} == TYPES


def test_the_named_cards_are_the_unique_ones():
    assert {i: load_squadron_card(i).type for i in squadron_ids() if load_squadron_card(i).unique} == NAMED


def test_irregular_goes_by_type():
    assert {load_squadron_card(i).type for i in squadron_ids() if load_squadron_card(i).irregular} == IRREGULAR_TYPES


@pytest.mark.parametrize("squadron_id", squadron_ids())
def test_card_is_complete(squadron_id):
    card = load_squadron_card(squadron_id)
    (path,) = squadrons.SQUADRON_CARD_DIR.rglob(f"{squadron_id}.json")
    assert card.squadron_id == squadron_id
    assert card.name
    assert FACTION_FOLDERS[card.faction] == path.parent.name
    assert card.speed > 0 and card.hull > 0 and card.points > 0
    assert sum(card.anti_squadron) > 0 and sum(card.battery) > 0
    assert card.keywords and card.keywords == tuple(sorted(card.keywords))
    assert card.text == ""


def test_tie_fighter():
    card = load_squadron_card("tie-fighter-squadron")
    assert (card.name, card.speed, card.hull, card.points) == ("TIE Fighter Squadron", 4, 3, 8)
    assert (card.anti_squadron, card.battery) == ((0, 3, 0), (0, 1, 0))
    assert card.keywords == (("swarm", 1),)
    assert card.defense_tokens == ()


def test_x_wing():
    card = load_squadron_card("x-wing-squadron")
    assert (card.name, card.speed, card.hull, card.points) == ("X-wing Squadron", 3, 5, 13)
    assert (card.anti_squadron, card.battery) == ((0, 4, 0), (1, 0, 0))
    assert card.keywords == (("bomber", 1), ("escort", 1))


def test_corran_horn_has_two_braces_and_a_numbered_keyword():
    card = load_squadron_card("corran-horn")
    assert card.defense_tokens == ("brace", "brace")
    assert card.keywords == (("bomber", 1), ("rogue", 1), ("snipe", 4))


@pytest.mark.parametrize("squadron_id", POINTS)
def test_points_where_sources_or_pictures_differ(squadron_id):
    assert load_squadron_card(squadron_id).points == POINTS[squadron_id]


def test_a_stamped_picture_changes_no_keyword():
    assert load_squadron_card("tie-phantom-squadron").keywords == (("cloak", 1),)
    assert load_squadron_card("yv-666").keywords == (("grit", 1), ("heavy", 1), ("rogue", 1))


def test_dagger_squadron_has_no_defense_tokens():
    assert load_squadron_card("dagger-squadron").defense_tokens == ()


def test_card_is_frozen_and_hashable():
    card = load_squadron_card(CARD)
    assert hash(card) == hash(load_squadron_card(CARD))
    with pytest.raises(FrozenInstanceError):
        card.points = 0


@pytest.mark.parametrize("change, message", [
    ({"keywords": {"bomber": 1, "stealth": 1}}, "unknown keyword 'stealth'"),
    ({"keywords": {"bomber": 2}}, "'bomber' takes no number"),
    ({"keywords": {"counter": 0}}, "'counter'"),
    ({"keywords": {"counter": "2"}}, "'counter'"),
    ({"defense_tokens": ["brace", "redirect"]}, "'redirect'"),
    ({"text": "While attacking, win."}, "text"),
    ({"battery": [1, 0]}, "'battery'"),
    ({"anti_squadron": [0, -1, 0]}, "'anti_squadron'"),
    ({"points": "13"}, "'points' must be int"),
    ({"unique": 0}, "'unique' must be bool"),
    ({"cost": 13}, "unknown key 'cost'"),
    ({"faction": "Hutt Cartel"}, "'faction' must be one of Galactic Empire, "),
    ({"faction": "galactic empire"}, "'faction' must be one of"),
    ({"speed": 0}, "'speed' must be 1 or more, got 0"),
    ({"hull": -1}, "'hull' must be 1 or more, got -1"),
    ({"points": 0}, "'points' must be 1 or more, got 0"),
    ({"name": ""}, "'name' is empty"),
    ({"name": "  "}, "'name' is empty"),
], ids=lambda value: next(iter(value)) if isinstance(value, dict) else "")
def test_a_bad_card_is_an_error_naming_its_file(card_file, change, message):
    card_file.write_text(json.dumps(json.loads(card_file.read_text()) | change))
    with pytest.raises(ValueError) as error:
        load_squadron_card(CARD)
    assert str(card_file) in str(error.value)
    assert message in str(error.value)


def test_a_missing_key_is_an_error_naming_the_file(card_file):
    raw = json.loads(card_file.read_text())
    del raw["hull"]
    card_file.write_text(json.dumps(raw))
    with pytest.raises(ValueError) as error:
        load_squadron_card(CARD)
    assert str(card_file) in str(error.value) and "missing key 'hull'" in str(error.value)


@pytest.mark.parametrize("text, message", [
    ('{"name": "X-wing Squadron",', "line 1 column"), ("", "line 1 column"), ("[1, 2]", "must hold a JSON object"),
    ("7", "must hold a JSON object"),
])
def test_a_broken_card_file_is_an_error_naming_it(card_file, text, message):
    card_file.write_text(text)
    with pytest.raises(ValueError) as error:
        load_squadron_card(CARD)
    assert str(card_file) in str(error.value) and message in str(error.value)


def test_same_id_twice_is_an_error(card_file):
    other = card_file.parent.parent / "other" / card_file.name
    other.parent.mkdir()
    shutil.copy(card_file, other)
    with pytest.raises(ValueError) as error:
        squadron_ids()
    assert str(card_file) in str(error.value) and str(other) in str(error.value)
    assert f"squadron card {CARD!r}" in str(error.value)


def test_ship_and_squadron_cards_share_one_folder_index(tmp_path):
    for folder in "ab":
        (tmp_path / folder).mkdir()
        (tmp_path / folder / "one.json").write_text("{}")
    with pytest.raises(ValueError, match="ship card 'one' is in two files"):
        cards.folder_index(tmp_path, "ship card")
    (tmp_path / "b" / "one.json").rename(tmp_path / "b" / "two.json")
    assert cards.folder_index(tmp_path, "ship card") == {
        "one": tmp_path / "a" / "one.json", "two": tmp_path / "b" / "two.json"}
    assert squadrons.folder_index is cards.folder_index


def test_keyword_table():
    keywords = squadron_keywords()
    assert set(keywords) == KEYWORDS
    assert all(keyword.name == name for name, keyword in keywords.items())
    assert {name for name, keyword in keywords.items() if keyword.numbered} == NUMBERED
    assert {name for name, keyword in keywords.items() if not keyword.works} == {"strategic"}
    assert keywords["ai_anti_squadron"].title == "AI: Anti-Squadron"
    assert "until there are objectives" in keywords["strategic"].help


@pytest.mark.parametrize("name", sorted(KEYWORDS))
def test_keyword_help_is_one_or_two_sentences(name):
    keyword = squadron_keywords()[name]
    assert keyword.title and keyword.help.endswith(".")
    assert 1 <= keyword.help.count(". ") + 1 <= 2


def test_every_keyword_is_on_a_card():
    assert {name for i in squadron_ids() for name, _ in load_squadron_card(i).keywords} == KEYWORDS


@pytest.mark.parametrize("line, message", [
    ('icon = "x"', "unknown key 'icon'"), ("works = 1", "'works' must be bool"),
])
def test_a_bad_keyword_table_is_an_error_naming_the_file(keyword_file, line, message):
    key = line.split(" = ")[0]
    kept = [old for old in keyword_file.read_text().split("[ai_battery]")[0].split("\n") if not old.startswith(key)]
    keyword_file.write_text("\n".join([*kept, line]))
    with pytest.raises(ValueError) as error:
        squadron_keywords()
    assert str(keyword_file) in str(error.value) and message in str(error.value)


@pytest.fixture
def spots_file(tmp_path, monkeypatch):
    """A copy of the suggestion settings, for a test to change."""
    path = tmp_path / "spots.toml"
    shutil.copy(squadrons.SPOTS_FILE, path)
    monkeypatch.setattr(squadrons, "SPOTS_FILE", path)
    _clear_caches()
    yield path
    _clear_caches()


def test_spot_settings():
    settings = squadron_spots()
    assert (settings.max_spots, settings.ring_directions) == (24, 8)
    assert list(settings.search_angles_deg) == sorted(settings.search_angles_deg)
    # Else a base left with the gap would not count as touching the ship it is placed beside.
    assert 0 < settings.contact_gap_mm < load_measurements().epsilon_mm


@pytest.mark.parametrize("line, message", [
    ("rings = 2", "unknown key 'rings'"),
    ("max_spots = 0", "'max_spots' must be 1 or more"),
    ("max_spots = 24.0", "'max_spots' must be int"),
    ("ring_directions = -1", "'ring_directions' must be 0 or more"),
    ("contact_gap_mm = 0.0", "'contact_gap_mm' must be a number above 0"),
    ("placement_step_mm = inf", "'placement_step_mm' must be a number above 0"),
    ("placement_step_mm = -1.0", "'placement_step_mm' must be a number above 0"),
    ("deployment_distance = 0", "'deployment_distance' must be 1 or more"),
    ("search_angles_deg = [30.0, 20.0]", "'search_angles_deg'"),
    ("search_angles_deg = [0.0]", "'search_angles_deg'"),
    ("search_angles_deg = [190.0]", "'search_angles_deg'"),
    ('search_angles_deg = ["20"]', "'search_angles_deg'"),
    ("max_spots = ", "Invalid value"),
])
def test_bad_spot_settings_are_an_error_naming_the_file(spots_file, line, message):
    key = line.split(" = ")[0]
    kept = [old for old in spots_file.read_text().split("\n") if not old.startswith(key)]
    spots_file.write_text("\n".join([*kept, line]))
    with pytest.raises(ValueError) as error:
        squadron_spots()
    assert str(spots_file) in str(error.value) and message in str(error.value)
