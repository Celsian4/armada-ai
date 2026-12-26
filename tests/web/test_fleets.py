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
from armada.rules.compiler import load_ruleset
from armada.scenarios.scenario import load_scenario
from armada.web.config import load_web_config
from armada.web.fleets import (DEFAULT_RULES, RULES_FILE, CardInfo, FleetRules, auto_fleet, catalog, check_fleet,
                               fleet_rules, load_fleet_rules)

VICTORY = "victory-ii-class-star-destroyer"


@pytest.fixture
def cfg():
    return load_web_config()


@pytest.fixture
def rules(cfg) -> FleetRules:
    return fleet_rules(cfg.default_ruleset)


def _card(card_id: str) -> CardInfo:
    return next(c for c in catalog() if c.id == card_id)


def _cheapest_ship(faction: str) -> CardInfo:
    return min((c for c in catalog() if c.faction == faction and not c.flotilla), key=lambda c: (c.points, c.id))


def _points(card_ids) -> int:
    return sum(_card(i).points for i in card_ids)


def _other(faction: str, rules: FleetRules) -> str:
    return next(f for f in rules.factions if f != faction)


def test_catalog_only_playable():
    cards = catalog()
    assert [c.id for c in cards] == playable_ship_ids()
    assert {c.kind for c in cards} == {"ship"}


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
    assert rules.to_json() == {"one_faction": rules.one_faction, "factions": list(rules.factions),
                               "max_flotillas": rules.max_flotillas}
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
