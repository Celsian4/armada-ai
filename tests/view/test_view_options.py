"""Every kind of decision the rules can ask has options the page can show: named fields for each payload, or the plain
fallback on purpose. Held over the registry's own list, and over whole games with every squadron card."""

from __future__ import annotations

import pytest

from armada.engine.observation import observe
from armada.engine.setup import new_game
from armada.engine.steps import Chance, Decision
from armada.rules import registry
from armada.rules.compiler import load_ruleset
from armada.seats.random_seat import RandomSeat
from armada.view.options import FIELDS_BY_KIND, OPTIONAL_FIELDS, option_fields
from tests.squadrons import every_card_scenario, flying

RS = "amg-1.6.0"
CTX = flying([]).ctx
DONE, NONE = (("done",), {"kind": "done"}), (("none",), {"kind": "none"})
ZONE = ("front", {"kind": "zone", "zone": "front"})
PLAIN = {"kind": "value"}

# By decision kind (and, for a block's choice, its prompt): payloads the rules offer, and what the page is told.
OFFERED = {
    "use_effect": [(("keyword.assault", ("assault", 2)),
                    {"kind": "entry", "entry": "keyword.assault", "key": ["assault", 2]}), DONE],
    "raid_command": [("repair", {"kind": "command", "command": "repair"})],
    "redirect_amount": [(1, {"kind": "amount", "amount": 1})],
    "spend_points": [((1, "recover_shield"), {"kind": "item", "cost": 1, "item": "recover_shield"}), DONE],
    "change_speed": [(2, {"kind": "speed", "speed": 2})],
    "reroll_dice": [(3, {"kind": "pool_die", "die_index": 3}), DONE],
    "activate_squadron": [(("squadron", 7), {"kind": "squadron", "squadron": 7})],
    "squadron_action": [(("move",), {"kind": "move"}), (("attack",), {"kind": "attack"}), DONE],
    "squadron_move": [(("spot", 400.0, 0.1 + 0.2), {"kind": "spot", "x": 400.0, "y": 0.1 + 0.2})],
    "set_dial": [("navigate", {"kind": "command", "command": "navigate"})],
    "command_squadron": [(("squadron", 7), {"kind": "squadron", "squadron": 7}), NONE],
    "attack_zone": [(("zone", "front"), {"kind": "zone", "zone": "front"}), NONE],
    "attack_target": [(("ship", 1), {"kind": "ship", "ship": 1}),
                      (("squadron", 7), {"kind": "squadron", "squadron": 7}), NONE],
    "defending_zone": [(("zone", "front"), {"kind": "zone", "zone": "front"})],
    "remove_obstructed_die": [(("die", "red"), {"kind": "die", "color": "red"})],
    "spend_accuracy": [(("token", 1), {"kind": "token", "token_index": 1}), DONE],
    "spend_defense_token": [(("token", 1), {"kind": "token", "token_index": 1}), DONE],
    "critical_effect": [("standard", {"kind": "effect", "effect": "standard"})],
    "add_yaw": [(("joint", 1), {"kind": "joint", "joint": 1}), NONE],
    "course": [(("course", (1, 0), "left"), {"kind": "course", "clicks": [1, 0], "side": "left"})],
    "overlap_closest": [(("ship", 1), {"kind": "ship", "ship": 1})],
    "obstacle_order": [(("obstacle", 2), {"kind": "obstacle", "obstacle": 2})],
    "dial_or_token": [("dial", {"kind": "choice", "choice": "dial"})],
    "discard_command_token": [("repair", {"kind": "command", "command": "repair"})],
    "clear_raid_tokens": [(("dial",), {"kind": "choice", "choice": "dial"}),
                          (("token", "repair"), {"kind": "command_token", "command": "repair"}), DONE],
    "use_command": [("not_now", {"kind": "choice", "choice": "not_now"})],
    "overlapped_squadron": [(("squadron", 7), {"kind": "squadron", "squadron": 7})],
    "place_squadron": [(("spot", 1.0, 2.0), {"kind": "spot", "x": 1.0, "y": 2.0})],
    "activate_ship": [(("ship", 1), {"kind": "ship", "ship": 1}), (("pass",), {"kind": "pass"})],
}
CHOSEN = {
    "attack_die": [(2, {"kind": "pool_die", "die_index": 2})],
    "spend_die_for_raid": [(2, {"kind": "pool_die", "die_index": 2})],
    "color_in_pool": [("red", {"kind": "color", "color": "red"})],
    "hull_zone": [ZONE], "adjacent_hull_zone": [ZONE], "shielded_hull_zone": [ZONE], "lose_most_shielded_zone": [ZONE],
    "move_shield from": [ZONE], "move_shield to": [ZONE], "recover_shield": [ZONE],
    "damage_card": [(("faceup", 0, "crew_panic"), {"kind": "faceup", "card_index": 0, "card": "crew_panic"})],
    "discard_damage_card": [(("facedown", 1), {"kind": "facedown", "card_index": 1}),
                            (("faceup", 0, "crew_panic"), {"kind": "faceup", "card_index": 0, "card": "crew_panic"})],
    "joint": [(1, {"kind": "joint", "joint": 1})],
    "remove_die_to_roll": [("red", {"kind": "die", "color": "red"})],
    # On purpose: their labels say it all, and the page words these damage cards' choices by their prompts.
    "comm_noise": [("speed", PLAIN)], "crew_panic": [("damage", PLAIN)], "command": [("repair", PLAIN)],
    "own_defense_token": [(0, PLAIN)],
}


def test_every_kind_the_registry_knows_is_in_these_tables():
    assert set(OFFERED) | {"block_choice"} == set(registry.DECISION_KINDS)
    assert set(registry.CHOICES) <= set(CHOSEN)


@pytest.mark.parametrize("kind, prompt, payload, wanted", [
    *((kind, "", *case) for kind, cases in OFFERED.items() for case in cases),
    *(("block_choice", prompt, *case) for prompt, cases in CHOSEN.items() for case in cases)])
def test_what_the_page_is_told_of_each_payload(kind, prompt, payload, wanted):
    got = option_fields(CTX, Decision(0, kind, prompt, ()), payload)
    assert got == wanted
    required = {"kind", *FIELDS_BY_KIND[got["kind"]]}
    assert required <= set(got) <= required | set(OPTIONAL_FIELDS.get(got["kind"], ()))


@pytest.mark.parametrize("half", [0, 1])
def test_no_decision_of_a_game_with_every_squadron_is_beyond_the_tables(half):
    """What the games offer has the option kinds of the tables and, but for the choices listed, never the fallback."""
    met = set()
    for seed in range(3):
        game = new_game(load_ruleset(RS), every_card_scenario(half), seed, auto_single=False)
        seats = RandomSeat(seed), RandomSeat(seed + 1)
        while (asked := game.current()) is not None:
            if isinstance(asked, Chance):
                game.resolve_chance()
                continue
            cases = CHOSEN[asked.prompt] if asked.kind == "block_choice" else OFFERED[asked.kind]
            kinds = {wanted["kind"] for _, wanted in cases} | {"none", "done"}
            shown = {option_fields(game.ctx, asked, o.payload)["kind"] for o in asked.options}
            assert shown <= kinds, (asked.kind, asked.prompt, shown)
            met.add(asked.kind)
            game.apply(seats[asked.player].choose(observe(game, asked.player), asked))
    assert {"activate_squadron", "squadron_action", "squadron_move", "command_squadron", "place_squadron"} <= met
