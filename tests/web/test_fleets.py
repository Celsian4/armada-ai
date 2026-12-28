"""The fleet catalog (cards a player can pick) and fleet legality."""

from __future__ import annotations

import json
import subprocess
import sys
from dataclasses import replace
from pathlib import Path
from unittest import mock

import pytest

from armada.data.cards import BATTERY_COLORS, load_ship_card, ship_ids
from armada.data.config import load_measurements, load_ship_geometry, playable_ship_ids
from armada.data.squadrons import load_squadron_card, squadron_ids, squadron_keywords
from armada.rules.compiler import load_ruleset
from armada.scenarios.scenario import load_scenario
from armada.web.config import load_web_config
from armada.web import fleets
from armada.web.fleets import (DEFAULT_RULES, RULES_FILE, CardInfo, FleetRules, SquadronInfo, auto_fleet,
                               auto_squadrons, check_fleet, fleet_rules, load_fleet_rules, squadron_points)
from tests.web.sentences import is_sentence

VICTORY = "victory-ii-class-star-destroyer"
IMPERIAL, REBEL = "Galactic Empire", "Rebel Alliance"
TIE, BLACK, CORRAN = "tie-fighter-squadron", "black-squadron", "corran-horn"
RULESETS = ("amg-1.6.0", "tournament-2025")


@pytest.fixture
def cfg():
    return load_web_config()


@pytest.fixture
def rules(cfg) -> FleetRules:
    return fleet_rules(cfg.default_ruleset)


def catalog() -> list[CardInfo]:
    """The ships of the catalog; the squadrons have tests of their own below."""
    return [card for card in fleets.catalog() if card.kind == "ship"]


def _squadrons() -> dict[str, SquadronInfo]:
    return {card.id: card for card in fleets.catalog() if card.kind == "squadron"}


def _card(card_id: str) -> CardInfo:
    return next(c for c in catalog() if c.id == card_id)


def _cheapest_ship(faction: str) -> CardInfo:
    return min((c for c in catalog() if c.faction == faction and not c.flotilla), key=lambda c: (c.points, c.id))


def _points(card_ids) -> int:
    return sum(_card(i).points for i in card_ids)


def _other(faction: str, rules: FleetRules) -> str:
    return next(f for f in rules.factions if f != faction)


def test_catalog_only_playable():
    cards = fleets.catalog()
    assert [c.id for c in cards] == [*playable_ship_ids(), *squadron_ids()]
    assert {c.kind for c in cards} == {"ship", "squadron"}
    assert len({c.id for c in cards}) == len(cards)


def test_catalog_names_each_cards_hull_art_and_flotilla():
    for info in catalog():
        geometry, card = load_ship_geometry(info.id), load_ship_card(info.id)
        assert (info.hull_id, info.art, info.flotilla) == (geometry.hull, geometry.art, card.flotilla)
        sent = info.to_json()
        assert (sent["hull_id"], sent["art"], sent["flotilla"], sent["hull"]) == (
            geometry.hull, geometry.art, card.flotilla, card.hull)


def test_card_info_matches_card():
    info, card = _card(VICTORY), load_ship_card(VICTORY)
    assert (info.name, info.faction, info.points, info.size) == (card.name, card.faction, 85, card.size)
    assert (info.hull, info.shields["front"]) == (8, 3)
    assert (info.command, info.squadron, info.engineering) == (card.command, card.squadron, card.engineering)
    assert info.battery == {zone: list(dice) for zone, dice in card.battery.items()}
    assert info.anti_squadron == list(card.anti_squadron)
    assert info.speed_chart == {speed: list(joints) for speed, joints in card.speed_chart.items()}
    assert info.defense_tokens == list(card.defense_tokens)
    base = load_measurements().bases[load_ship_geometry(VICTORY).base_size]
    assert load_ship_geometry(VICTORY).base_size == "medium"
    assert info.base_mm == (base.width_mm, base.length_mm)


def test_card_info_to_json():
    info = _card(VICTORY)
    data = json.loads(json.dumps(info.to_json()))  # plain JSON all the way down
    assert data["id"] == VICTORY and data["kind"] == "ship" and data["points"] == info.points
    assert data["dice_colors"] == list(BATTERY_COLORS)
    assert all(len(dice) == len(BATTERY_COLORS) for dice in data["battery"].values())
    assert len(data["anti_squadron"]) == len(BATTERY_COLORS)
    assert data["speed_chart"] == {str(speed): joints for speed, joints in info.speed_chart.items()}
    assert data["base_mm"] == list(info.base_mm)


def test_default_rules(rules):
    assert rules.one_faction is True
    assert rules.factions == ("Galactic Empire", "Rebel Alliance", "Galactic Republic", "Separatist Alliance")
    assert fleet_rules("a-ruleset-with-no-table") == rules
    assert (rules.squadron_share, rules.points_per_ace, rules.unique_squadrons) == ((1, 3), 100, True)
    assert rules.bot_squadron_share == 0.25
    # How bots choose is no business of the page's.
    assert rules.to_json() == {"one_faction": rules.one_faction, "factions": list(rules.factions),
                               "max_flotillas": rules.max_flotillas, "squadron_share": [1, 3], "points_per_ace": 100,
                               "unique_squadrons": True}
    assert set(rules.factions) <= {c.faction for c in catalog()}


def test_every_cards_side_can_be_chosen(rules):
    assert {c.faction for c in catalog()} <= set(rules.factions)


def test_ruleset_table_overrides_default(tmp_path):
    path = tmp_path / "fleet_rules.toml"
    path.write_text(RULES_FILE.read_text() + '\n[mixed]\none_faction = false\n')
    tables = load_fleet_rules(path)
    assert tables["mixed"].one_faction is False
    assert tables["mixed"].factions == tables[DEFAULT_RULES].factions


def test_bad_rules_file_refused(tmp_path):
    path = tmp_path / "fleet_rules.toml"
    path.write_text('[default]\none_faction = true\nfactions = ["A"]\nextra = 1\n')
    with pytest.raises(ValueError, match="extra"):
        load_fleet_rules(path)
    path.write_text('[other]\none_faction = true\n')
    with pytest.raises(ValueError, match=DEFAULT_RULES):
        load_fleet_rules(path)


@pytest.mark.parametrize("ruleset,most", [("amg-1.6.0", 0), ("tournament-2025", 2)])
def test_flotilla_limit(ruleset, most, cfg):
    rules = fleet_rules(ruleset)
    assert rules.max_flotillas == most
    flotilla = next(c for c in catalog() if c.flotilla and c.faction in rules.factions)
    limit = max(cfg.points_presets)
    ship = _cheapest_ship(flotilla.faction).id
    two = check_fleet([ship, *[flotilla.id] * 2], flotilla.faction, limit, rules)
    assert two == []
    three = check_fleet([ship, *[flotilla.id] * 3], flotilla.faction, limit, rules)
    assert three == ([f"A fleet may hold at most {most} flotillas; this one has 3."] if most else [])


def test_auto_fleet_keeps_the_flotilla_limit(cfg):
    rules = fleet_rules("tournament-2025")
    flotilla = min((c for c in catalog() if c.flotilla and c.faction in rules.factions), key=lambda c: c.points)
    ship = replace(_cheapest_ship(flotilla.faction), points=flotilla.points * 4)  # one fits, a second does not
    limit = ship.points + flotilla.points * 3
    with mock.patch("armada.web.fleets._catalog", lambda: (flotilla, ship)):
        fleet = auto_fleet(flotilla.faction, limit, rules)
        assert check_fleet(fleet, flotilla.faction, limit, rules) == []
    assert fleet.count(flotilla.id) == rules.max_flotillas and ship.id in fleet


@pytest.mark.parametrize("ruleset", ["amg-1.6.0", "tournament-2025"])
def test_a_fleet_of_only_flotillas(ruleset, cfg):
    rules = fleet_rules(ruleset)
    holds = load_ruleset(ruleset).scoring.flotillas_hold_fleet
    assert rules.flotillas_hold_fleet == holds
    flotilla = next(c for c in catalog() if c.flotilla and c.faction in rules.factions)
    problems = check_fleet([flotilla.id], flotilla.faction, max(cfg.points_presets), rules)
    assert problems == ([] if holds else ["A fleet needs at least one ship that is not a flotilla."])


def test_auto_fleet_puts_a_holding_ship_in_even_when_a_flotilla_costs_more(cfg):
    rules = fleet_rules("tournament-2025")
    flotilla = next(c for c in catalog() if c.flotilla and c.faction in rules.factions)
    ship = _cheapest_ship(flotilla.faction)
    dear = replace(flotilla, points=ship.points + 1)
    with mock.patch("armada.web.fleets._catalog", lambda: (dear, ship)):
        limit = ship.points + dear.points
        fleet = auto_fleet(flotilla.faction, limit, rules)
        assert check_fleet(fleet, flotilla.faction, limit, rules) == []
    assert ship.id in fleet
    with mock.patch("armada.web.fleets._catalog", lambda: (flotilla,)):
        with pytest.raises(ValueError, match=flotilla.faction):
            auto_fleet(flotilla.faction, max(cfg.points_presets), rules)


@pytest.mark.parametrize("ruleset", ["amg-1.6.0", "tournament-2025"])
def test_a_bot_gets_a_legal_fleet_for_every_side(ruleset, cfg):
    rules = fleet_rules(ruleset)
    assert set(rules.factions) == {c.faction for c in catalog()}
    for faction in rules.factions:
        for limit in cfg.points_presets:
            assert check_fleet(auto_fleet(faction, limit, rules), faction, limit, rules) == []

@pytest.mark.parametrize("value", ['-1', 'true', '"2"'])
def test_bad_flotilla_limit_refused(tmp_path, value):
    path = tmp_path / "fleet_rules.toml"
    path.write_text(RULES_FILE.read_text() + f"\n[mine]\nmax_flotillas = {value}\n")
    with pytest.raises(ValueError, match="max_flotillas"):
        load_fleet_rules(path)


def test_points_over_limit(rules):
    card = _card(VICTORY)
    assert check_fleet([VICTORY], card.faction, card.points, rules) == []
    problems = check_fleet([VICTORY], card.faction, card.points - 1, rules)
    assert len(problems) == 1
    assert str(card.points) in problems[0] and str(card.points - 1) in problems[0]


def test_wrong_faction(rules, cfg):
    card = _card(VICTORY)
    problems = check_fleet([VICTORY], _other(card.faction, rules), max(cfg.points_presets), rules)
    assert len(problems) == 1 and card.name in problems[0] and card.faction in problems[0]


def test_mixed_factions_allowed_when_rules_say_so(rules, cfg):
    mixed = replace(rules, one_faction=False)
    card = _card(VICTORY)
    assert check_fleet([VICTORY], _other(card.faction, rules), max(cfg.points_presets), mixed) == []


def test_unknown_faction_refused(rules, cfg):
    problems = check_fleet([VICTORY], "Nobody", max(cfg.points_presets), rules)
    assert any("Nobody" in p for p in problems)


def test_empty_fleet_refused(rules, cfg):
    problems = check_fleet([], rules.factions[0], min(cfg.points_presets), rules)
    assert len(problems) == 1 and "at least one ship" in problems[0]


def test_unknown_card_refused(rules, cfg):
    card = _card(VICTORY)
    problems = check_fleet([VICTORY, "no-such-card"], card.faction, max(cfg.points_presets), rules)
    assert len(problems) == 1 and "no-such-card" in problems[0]
    # A real card the engine cannot put on the table yet is refused the same way.
    unplaceable = next(i for i in ship_ids()
                       if i not in playable_ship_ids() and load_ship_card(i).faction == card.faction)
    assert check_fleet([unplaceable], card.faction, max(cfg.points_presets), rules)


def test_legal_core_fleets(rules, cfg):
    limit = min(cfg.points_presets)
    for fleet in load_scenario("core_learn").fleets:
        ids = [ship.card_id for ship in fleet]
        assert check_fleet(ids, _card(ids[0]).faction, limit, rules) == []


def test_auto_fleet_legal_and_deterministic(rules, cfg):
    cheapest = {f: min(c.points for c in catalog() if c.faction == f) for f in rules.factions}
    for faction in rules.factions:
        for limit in cfg.points_presets:
            fleet = auto_fleet(faction, limit, rules)
            assert fleet and isinstance(fleet, tuple)
            assert check_fleet(fleet, faction, limit, rules) == []
            assert auto_fleet(faction, limit, rules) == fleet
            assert limit - _points(fleet) < cheapest[faction]  # nothing more of this side fits
            costs = [_card(i).points for i in fleet]
            assert costs == sorted(costs, reverse=True)  # most expensive first


def test_auto_fleet_with_no_legal_fleet(rules):
    faction = rules.factions[0]
    too_small = min(c.points for c in catalog() if c.faction == faction) - 1
    with pytest.raises(ValueError, match=faction):
        auto_fleet(faction, too_small, rules)


def test_fleet_rules_load_with_only_the_fleets_module_imported():
    # Fresh interpreter: the test session has already registered the rule blocks and flow modules.
    code = ("from armada.web.fleets import fleet_rules\n"
            "for ruleset in ('amg-1.6.0', 'tournament-2025'):\n"
            "    fleet_rules(ruleset)\n")
    repo = Path(__file__).resolve().parents[2]
    done = subprocess.run([sys.executable, "-c", code], cwd=repo, capture_output=True, text=True, check=False)
    assert done.returncode == 0, done.stderr


# ---- squadrons ----

def test_a_squadron_of_the_catalog_matches_its_card():
    shown, keywords = _squadrons(), squadron_keywords()
    for squadron_id in squadron_ids():
        info, card = shown[squadron_id], load_squadron_card(squadron_id)
        same = ("name", "faction", "type", "unique", "irregular", "speed", "hull", "points")
        assert [getattr(info, key) for key in same] == [getattr(card, key) for key in same]
        sent = json.loads(json.dumps(info.to_json()))
        assert sent["kind"] == "squadron" and sent["dice_colors"] == list(BATTERY_COLORS)
        assert (sent["anti_squadron"], sent["battery"]) == (list(card.anti_squadron), list(card.battery))
        assert sent["defense_tokens"] == list(card.defense_tokens)
        assert sent["keywords"] == [
            {"name": name, "title": keywords[name].title, "value": value if keywords[name].numbered else None,
             "help": keywords[name].help, "works": keywords[name].works} for name, value in card.keywords]
        assert isinstance(hash(info), int)


@pytest.mark.parametrize("limit,most", [(180, 60), (400, 134), (1000, 334)])
def test_the_squadrons_share_is_rounded_up(rules, limit, most):
    assert squadron_points(limit, rules) == most


def _problems(rules, squadrons, limit=400, faction=IMPERIAL, ships=(VICTORY,)) -> list[str]:
    problems = check_fleet(list(ships), faction, limit, rules, squadrons)
    assert all(is_sentence(text) for text in problems), problems
    return problems


def test_legal_squadrons(rules):
    assert _problems(rules, [TIE, TIE, BLACK, "tie-bomber-squadron"]) == []


def test_squadrons_count_toward_the_total(rules):
    limit = 85 + 2 * 8
    assert _problems(rules, [TIE] * 2, limit) == []
    assert _problems(rules, [TIE] * 2, limit - 1) == [f"The fleet costs {limit} points; the limit is {limit - 1}."]


def test_squadrons_over_their_share(rules):
    assert _problems(rules, [TIE] * 16) == []  # 128 points
    assert _problems(rules, [TIE] * 17) == [
        "The squadrons cost 136 points; at most 134 of a fleet's 400 points may be squadrons."]


def test_a_unique_squadron_twice(rules):
    assert _problems(rules, [BLACK, TIE, BLACK, BLACK]) == [
        "Black Squadron is unique: a fleet may hold 1 of it; this one has 3."]
    assert _problems(replace(rules, unique_squadrons=False), [BLACK] * 2) == []


def test_two_unique_squadrons_of_one_irregular_type(rules):
    """No card is both today, so three are made up."""
    yv = _squadrons()["yv-666"]
    made = tuple(replace(yv, id=name.lower(), name=name, unique=True) for name in ("Bossk", "Moralo", "Latts"))
    cards = (_card(VICTORY), *made, yv)
    with mock.patch("armada.web.fleets._catalog", lambda: cards):
        assert _problems(rules, ["bossk", "yv-666", "yv-666"]) == []
        assert _problems(rules, ["bossk", "moralo", "latts"]) == [
            "Bossk, Moralo and Latts are unique squadrons of one irregular type: a fleet may hold 1 of them; "
            "this one has 3."]
        assert _problems(replace(rules, unique_squadrons=False), ["bossk", "moralo"]) == []
    regular = tuple(replace(card, irregular=False) for card in made)
    with mock.patch("armada.web.fleets._catalog", lambda: (cards[0], *regular)):
        assert _problems(rules, ["bossk", "moralo"]) == []


def test_more_aces_than_the_points_allow(rules):
    ace = _squadrons()["wat-tambor"]
    aces = tuple(replace(ace, id=f"ace-{n}", name=f"Ace {n}", points=1, faction=IMPERIAL) for n in range(5))
    cards = (_card(VICTORY), *aces)
    with mock.patch("armada.web.fleets._catalog", lambda: cards):
        ids = [card.id for card in aces]
        assert _problems(rules, ids[:4]) == []
        assert _problems(rules, ids) == ["This fleet has 5 unique squadrons with defense tokens; with 400 points it "
                                         "may have 4, one for every 100 points."]
        assert _problems(rules, ids[:2], 180) == ["This fleet has 2 unique squadrons with defense tokens; with 180 "
                                                  "points it may have 1, one for every 100 points."]


def test_another_sides_squadron(rules):
    assert _problems(rules, [TIE, CORRAN]) == [
        "Corran Horn belongs to the Rebel Alliance, not the Galactic Empire."]
    assert _problems(replace(rules, one_faction=False), [TIE, CORRAN]) == []


def test_ships_and_squadrons_are_not_taken_for_each_other(rules):
    assert _problems(rules, [VICTORY]) == [f"{VICTORY!r} is not a squadron you can play."]
    assert _problems(rules, [], ships=(VICTORY, TIE)) == [f"{TIE!r} is not a card you can play."]
    assert _problems(rules, [TIE], ships=()) == ["A fleet needs at least one ship."]


# What bots were given before there were squadrons: (faction, points) -> its cards, each with how many.
SHIPS_ONLY = {
    (IMPERIAL, 100): {"venator-ii-class-star-destroyer-imperial": 1},
    (IMPERIAL, 180): {"imperial-ii-class-star-destroyer": 1, "arquitens-class-command-cruiser": 1},
    (IMPERIAL, 400): {"imperial-ii-class-star-destroyer": 3, "gozanti-class-assault-carriers": 1},
    (IMPERIAL, 500): {"imperial-ii-class-star-destroyer": 4},
    (IMPERIAL, 1000): {"imperial-ii-class-star-destroyer": 8, "gozanti-class-assault-carriers": 1},
    (REBEL, 100): {"mc75-ordnance-cruiser": 1},
    (REBEL, 180): {"starhawk-class-battleship-mark-ii": 1, "gr-75-combat-retrofits": 1},
    (REBEL, 400): {"starhawk-class-battleship-mark-ii": 2, "mc75-ordnance-cruiser": 1},
    (REBEL, 500): {"starhawk-class-battleship-mark-ii": 3, "cr90-corvette-a": 1},
    (REBEL, 1000): {"starhawk-class-battleship-mark-ii": 6, "mc75-ordnance-cruiser": 1},
    ("Galactic Republic", 100): {"venator-ii-class-star-destroyer": 1},
    ("Galactic Republic", 180): {"venator-ii-class-star-destroyer": 1, "victory-i-class-star-destroyer-republic": 1},
    ("Galactic Republic", 400): {"venator-ii-class-star-destroyer": 4},
    ("Galactic Republic", 500): {"venator-ii-class-star-destroyer": 5},
    ("Galactic Republic", 1000): {"venator-ii-class-star-destroyer": 10},
    ("Separatist Alliance", 100): {"recusant-class-support-destroyer": 1},
    ("Separatist Alliance", 180): {"providence-class-carrier": 1, "munificent-class-star-frigate": 1},
    ("Separatist Alliance", 400): {"providence-class-carrier": 3, "recusant-class-light-destroyer": 1},
    ("Separatist Alliance", 500): {"providence-class-carrier": 4, "munificent-class-star-frigate": 1},
    ("Separatist Alliance", 1000): {"providence-class-carrier": 9, "hardcell-class-battle-refit": 1},
}


@pytest.mark.parametrize("ruleset", RULESETS)
def test_a_bots_fleet_without_squadrons_is_what_it_was(ruleset):
    rules = fleet_rules(ruleset)
    assert {faction for faction, _ in SHIPS_ONLY} == set(rules.factions)
    for (faction, limit), cards in SHIPS_ONLY.items():
        expected = tuple(card for card, count in cards.items() for _ in range(count))
        assert auto_fleet(faction, limit, rules) == expected
        assert auto_fleet(faction, limit, rules, squadrons=False) == expected


@pytest.mark.parametrize("ruleset", RULESETS)
def test_a_bots_fleet_with_squadrons_is_legal_at_every_limit(ruleset, cfg):
    rules, cards = fleet_rules(ruleset), _squadrons()
    for faction in rules.factions:
        cheapest = min(cards[card].points for card in rules.bot_squadrons[faction])
        for limit in range(cfg.points_min, cfg.points_max + 1, 10):
            ships = auto_fleet(faction, limit, rules, squadrons=True)
            left = limit - _points(ships)
            assert left >= int(limit * rules.bot_squadron_share)
            squadrons = auto_squadrons(faction, limit, left, rules)
            assert squadrons and check_fleet(ships, faction, limit, rules, squadrons) == []
            spent = sum(cards[card].points for card in squadrons)
            assert min(left, squadron_points(limit, rules)) - spent < cheapest  # nothing more of the list fits
            assert len(squadrons) <= cfg.fleet_max_squadrons


def test_a_bots_squadrons_go_round_its_sides_list(rules):
    listed = rules.bot_squadrons[REBEL]
    got = auto_squadrons(REBEL, 400, 100, rules)
    assert got[:len(listed)] == listed and got[len(listed)] == listed[0]
    assert auto_squadrons(REBEL, 400, 100, rules) == got
    assert auto_squadrons(REBEL, 400, 0, rules) == ()


def test_a_bots_unique_squadron_is_taken_once(rules):
    mine = replace(rules, bot_squadrons={IMPERIAL: (BLACK, TIE)})
    assert auto_squadrons(IMPERIAL, 400, 33, mine) == (BLACK, TIE, TIE, TIE)


def test_every_sides_list_mixes_fighters_and_bombers(rules):
    cards = _squadrons()
    assert set(rules.bot_squadrons) == set(rules.factions)
    for faction, listed in rules.bot_squadrons.items():
        assert {cards[card].faction for card in listed} == {faction}
        assert {"bomber" in dict(load_squadron_card(card).keywords) for card in listed} == {True, False}


def test_a_bot_whose_ships_need_every_point_gets_them(rules):
    """The squadrons' share is left only where a ship fits beside it."""
    ship = _cheapest_ship(IMPERIAL)
    cards = (ship, *_squadrons().values())
    with mock.patch("armada.web.fleets._catalog", lambda: cards):
        assert auto_fleet(IMPERIAL, ship.points, rules, squadrons=True) == (ship.id,)


@pytest.mark.parametrize("line", [
    "squadron_share = [3, 1]", "squadron_share = [1]", "squadron_share = [1, 0]", "squadron_share = [true, 3]",
    "squadron_share = 0.3", "points_per_ace = 0", "points_per_ace = true", "squadrons_per_setup_turn = 0",
    "unique_squadrons = 1", "setup_scan_step_mm = 0", "setup_scan_step_mm = -2", "setup_scan_step_mm = nan",
    "setup_scan_step_mm = inf", "setup_scan_step_mm = true", 'setup_scan_step_mm = "2"',
    "setup_scan_heading_deg = 0", "setup_scan_heading_deg = nan", "setup_scan_heading_deg = true",
    "bot_squadron_share = 1.0", "bot_squadron_share = -0.1", "bot_squadron_share = nan", "bot_squadron_share = true",
    'bot_squadrons = ["tie-fighter-squadron"]', 'bot_squadrons = { "Galactic Empire" = ["tie-fighter-squadron"] }',
])
def test_bad_squadron_rules_refused(tmp_path, line):
    path = tmp_path / "fleet_rules.toml"
    path.write_text(RULES_FILE.read_text() + f"\n[mine]\n{line}\n")
    with pytest.raises(ValueError, match=f"\\[mine\\]: {line.split(' =')[0]}"):
        load_fleet_rules(path)


@pytest.mark.parametrize("cards", ["[]", '["no-such-squadron"]', '["x-wing-squadron"]', "[3]",
                                   '["victory-ii-class-star-destroyer"]'])
def test_a_bots_list_holds_squadrons_of_its_side(tmp_path, cards):
    path = tmp_path / "fleet_rules.toml"
    path.write_text(RULES_FILE.read_text() + f'\n[mine]\nfactions = ["Galactic Empire"]\n'
                                             f'bot_squadrons = {{ "Galactic Empire" = {cards} }}\n')
    with pytest.raises(ValueError, match="bot_squadrons"):
        load_fleet_rules(path)
