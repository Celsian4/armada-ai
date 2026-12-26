"""The damage cards' titles and text as the website serves them, and what each ruleset does with each card."""

import json

import pytest

from armada.rulesets.data import damage_deck_spec
from armada.rules.compiler import load_ruleset
from armada.web.damage_text import damage_cards, load_overrides

RULESETS = ("amg-1.6.0", "tournament-2025")


@pytest.mark.parametrize("ruleset", RULESETS)
def test_every_card_of_the_deck_has_a_title_and_plain_text(ruleset):
    cards = damage_cards(ruleset)
    assert set(cards) == set(damage_deck_spec(load_ruleset(ruleset).raw).cards)
    for card in cards.values():
        assert card["title"] and card["text"]
        assert "[" not in card["text"] and "]" not in card["text"]


def test_text_is_the_card_s_own_but_for_the_brackets_and_the_misprint():
    cards = damage_cards("amg-1.6.0")
    assert cards["blinded_gunners"]["text"] == "While attacking, you cannot spend accuracy icons."
    assert cards["capacitor_failure"]["text"].endswith("you cannot spend redirect tokens.")


@pytest.mark.parametrize("ruleset", RULESETS)
def test_what_each_card_does_is_read_from_the_rules(ruleset):
    cards = damage_cards(ruleset)
    squadrons_only = cards.pop("point_defense_failure")
    assert squadrons_only["works"] is False and squadrons_only["switch"] is None
    assert all(card["works"] is True and card["switch"] == "damage_effects" for card in cards.values())


def test_an_override_for_a_card_that_is_not_in_the_deck_is_refused(tmp_path):
    path = tmp_path / "text.toml"
    path.write_text('[no_such_card]\ntext = "x"\n')
    with pytest.raises(ValueError, match="no_such_card"):
        damage_cards("amg-1.6.0", overrides=load_overrides(path))


def test_the_answer_is_plain_json():
    assert json.loads(json.dumps(damage_cards("amg-1.6.0"))) == damage_cards("amg-1.6.0")


def test_a_caller_cannot_spoil_the_next_answer():
    spoiled = damage_cards("amg-1.6.0")
    spoiled["blinded_gunners"]["text"] = "x"
    del spoiled["capacitor_failure"]
    cards = damage_cards("amg-1.6.0")
    assert "accuracy" in cards["blinded_gunners"]["text"] and "capacitor_failure" in cards
