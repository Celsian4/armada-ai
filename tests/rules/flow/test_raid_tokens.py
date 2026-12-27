"""Raid tokens: a squadron with Assault gives them, and a ship with one cannot resolve that command until it is rid of
it (squadrons design 7.5; RRG Raid Tokens), driven through Game."""

from __future__ import annotations

import pytest

from armada.data.cards import load_ship_card
from armada.engine.observation import observe
from armada.engine.steps import Chance
from armada.geometry.primitives import Pose
from armada.rules.attack import attack_state
from armada.rules.conditions import _ship
from armada.rules.flow.damage import destroy
from armada.rules.flow.squadron_activation import ActivateSquadron
from tests.rules.flow.test_attack import DONE, answer, ask, face, payloads, roll
from tests.rules.test_keywords import C, NEAR_SHIP, Enter, SHIPS, arena, around, commanded
from tests.rules.test_spots import SMALL
from tests.squadrons import table_game

ATTACK_IT = ("attack",)
COMMANDS = ("navigate", "squadron", "concentrate_fire", "repair")
USE_ASSAULT = ("keyword.assault", ("assault", 2))
CLEAR_WITH_DIAL = ("dial",)


def with_token(command):
    """The answer that discards the command token ``command`` and its raid token."""
    return ("token", command)


def events(g, kind):
    return [e.data for e in g.state.events if e.kind == kind]


# ---- Assault ----

def assaulting(*faces, raid=(), words=None, ships=NEAR_SHIP):
    """Uid 2, with Assault, has attacked ship 1 and rolled these of a blue die's icons; then the next question."""
    g = arena([(0, words or {"assault": 1}, C)], ships=ships)
    g.state.ships[1].raid_tokens = list(raid)
    answer(g, "squadron_action", ATTACK_IT)
    answer(g, "attack_target", ("ship", 1))
    g.apply(next(o.payload for o in ask(g, "defending_zone").options))
    icons = iter(faces)
    roll(g, lambda color: face(g, color, **{next(icons): 1}))
    return g, g.current()


def test_assault_spends_a_die_with_a_hit_and_gives_a_raid_token():
    g, asked = assaulting("accuracy", "hit")
    assert (asked.kind, asked.player, payloads(asked)) == ("use_effect", 0, (USE_ASSAULT, DONE))
    g.apply(USE_ASSAULT)
    asked = ask(g, "block_choice")
    assert (asked.prompt, asked.player, payloads(asked)) == ("spend_die_for_raid", 0, (1,))  # not the other die
    g.apply(1)
    asked = ask(g, "raid_command")
    assert (asked.player, payloads(asked)) == (0, COMMANDS)
    g.apply("repair")
    g.current()
    assert _ship(g.state, 1).raid_tokens == ["repair"] and events(g, "raid_token_gained") == [(1, "repair")]
    assert attack_state(g.state).spent_dice == (1,)
    assert g.current().kind == "spend_accuracy"  # once, and the other die is still to use


def test_a_die_spent_for_a_raid_token_is_no_damage():
    left = []
    for use in (True, False):
        g, _ = assaulting("hit", "hit")
        shields = sum(_ship(g.state, 1).shields.values())
        if use:
            g.apply(USE_ASSAULT)
            assert payloads(ask(g, "block_choice")) == (0, 1)
            g.apply(0)
        g.apply("navigate" if use else DONE)
        while (asked := g.current()) is not None:
            g.apply(DONE)
        left.append(shields - sum(_ship(g.state, 1).shields.values()))
    assert left == [1, 2]
    assert _ship(g.state, 1).raid_tokens == [] and not events(g, "raid_token_gained")  # declined


@pytest.mark.parametrize("faces, raid, offered", [
    (("accuracy", "crit"), (), False),
    (("hit", "crit"), (), True),
    (("hit", "hit"), COMMANDS[:3], True),
    (("hit", "hit"), COMMANDS, False),  # one of each is all a ship can have
])
def test_assault_is_offered_with_a_hit_and_a_command_to_block(faces, raid, offered):
    _, asked = assaulting(*faces, raid=raid)
    assert (asked is not None and asked.kind == "use_effect") == offered


def asked_after_the_roll(words):
    """The questions a squadron with Assault and ``words``, activated by a command, is asked after it rolled hits
    against ship 1, each answered with its first option, before the defender is."""
    g = arena([(0, {**words, "assault": 1}, C)], commanded(), ships=NEAR_SHIP)
    answer(g, "squadron_action", ATTACK_IT)
    answer(g, "attack_target", ("ship", 1))
    g.apply(next(o.payload for o in ask(g, "defending_zone").options))
    roll(g, lambda color: face(g, color, hit=1))
    asked = []
    while (pending := g.current()).kind != "spend_defense_token":
        if isinstance(pending, Chance):
            g.resolve_chance()
        else:
            asked.append(pending)
            g.apply(pending.options[0].payload)
    return asked


@pytest.mark.parametrize("words, before", [
    ({"adept": 1}, ["reroll_dice"]),
    ({"ai_battery": 1}, ["block_choice"]),
    ({"ai_battery": 1, "adept": 1}, ["block_choice", "reroll_dice"]),
])
def test_assault_comes_after_all_that_changes_the_dice_because_it_is_optional(words, before):
    """It states no order, and would come first by it: what is mandatory at a moment comes before what is optional."""
    asked = asked_after_the_roll(words)
    assert [d.kind for d in asked[:len(before) + 3]] == [*before, "use_effect", "block_choice", "raid_command"]
    assert payloads(asked[len(before)]) == (USE_ASSAULT, DONE)


def test_a_ship_gets_no_second_raid_token_of_a_type():
    g, _ = assaulting("hit", "hit", raid=("squadron", "navigate"))
    g.apply(USE_ASSAULT)
    g.apply(0)
    assert payloads(ask(g, "raid_command")) == ("concentrate_fire", "repair")


def test_assault_is_for_attacks_on_ships():
    g = arena([(0, {"assault": 1}, C), (1, {"assault": 1}, around(0))])
    answer(g, "squadron_action", ATTACK_IT)
    answer(g, "attack_target", ("squadron", 3))
    roll(g, lambda color: face(g, color, hit=1))
    assert g.current() is None


def test_a_flotilla_can_get_one():
    flotilla = "gr-75-medium-transports"
    assert load_ship_card(flotilla).flotilla
    g, asked = assaulting("hit", "hit", ships=(SHIPS[0], (1, flotilla, NEAR_SHIP[1][2])))
    assert asked.kind == "use_effect"
    g.apply(USE_ASSAULT)
    g.apply(0)
    g.apply(ask(g, "raid_command").options[0].payload)
    assert _ship(g.state, 1).raid_tokens == ["navigate"]


def test_the_gauntlet_fighter_has_it():
    g = table_game(NEAR_SHIP, [(0, "mandalorian-gauntlet-fighter", C)], ActivateSquadron(2, by_command=False))
    answer(g, "squadron_action", ATTACK_IT)
    answer(g, "attack_target", ("ship", 1))
    g.apply(ask(g, "defending_zone").options[0].payload)
    roll(g, lambda color: face(g, color, hit=1))
    assert USE_ASSAULT in payloads(ask(g, "use_effect"))


# ---- a ship that has them ----

def activating(dial, raid, tokens=()):
    """Ship 0, with one dial, these raid tokens and these command tokens, activates; an enemy is in front of it."""
    ships = ((0, SMALL, Pose(300.0, 400.0, 0.0)), (1, SMALL, Pose(420.0, 400.0, 0.0)))
    g = table_game(ships, (), Enter("activation", 0), dials={0: [dial]}, tokens={0: tokens})
    g.state.ships[0].raid_tokens = list(raid)
    return g


def commands_offered(g):
    """The commands offered through the rest of the activation, by moment; each is left for later."""
    out = []
    while (asked := g.current()) is not None:
        if asked.kind == "use_command":
            out.append((asked.prompt, payloads(asked)))
            g.apply("not_now")
        elif asked.kind == "attack_zone":
            g.apply(("none",))
        else:
            g.apply(next((o.payload for o in asked.options if o.payload == DONE), asked.options[0].payload))
    return out


def test_a_raid_token_blocks_its_command_by_dial_and_token():
    for raid, wanted in (((), [("repair", ("dial", "token", "both", "not_now"))]), (("repair",), [])):
        g = activating("repair", raid, tokens=("repair",))
        if raid:
            answer(g, "clear_raid_tokens", DONE)
        answer(g, "dial_or_token", "dial")
        assert commands_offered(g) == wanted


def test_a_raid_token_leaves_other_commands_alone():
    g = activating("repair", ("squadron",), tokens=("navigate",))
    answer(g, "clear_raid_tokens", DONE)
    answer(g, "dial_or_token", "dial")
    assert [command for command, _ in commands_offered(g)] == ["repair", "navigate"]
    assert _ship(g.state, 0).raid_tokens == ["squadron"]  # and it stays for the next round


def test_a_raid_token_blocks_a_command_in_an_attack():
    for raid in ((), ("concentrate_fire",)):
        g = activating("concentrate_fire", raid)
        if raid:
            answer(g, "clear_raid_tokens", DONE)
        answer(g, "dial_or_token", "dial")
        answer(g, "attack_zone", ("zone", "front"))
        answer(g, "attack_target", ("ship", 1))
        g.apply(ask(g, "defending_zone").options[0].payload)
        roll(g, lambda color: face(g, color, hit=1))
        assert (g.current().kind == "use_command") == (not raid)


def test_the_revealed_dial_clears_all_of_them():
    g = activating("repair", ("squadron", "navigate"), tokens=("navigate",))
    asked = ask(g, "clear_raid_tokens")
    assert (asked.player, dict(asked.context)["ship"]) == (0, 0)
    assert payloads(asked) == (CLEAR_WITH_DIAL, with_token("navigate"), DONE)
    g.apply(CLEAR_WITH_DIAL)
    assert [command for command, _ in commands_offered(g)] == ["navigate"]  # by its token; the dial is gone
    ship = _ship(g.state, 0)
    assert (ship.raid_tokens, ship.dials, ship.command_tokens) == ([], [], ["navigate"])
    assert events(g, "raid_tokens_cleared") == [(0, ("navigate", "squadron"))]


def test_a_command_token_clears_its_own_and_the_command_can_be_used_in_that_activation():
    g = activating("repair", ("repair", "squadron", "navigate"), tokens=("repair", "squadron"))
    assert payloads(ask(g, "clear_raid_tokens")) == (
        CLEAR_WITH_DIAL, with_token("squadron"), with_token("repair"), DONE)
    g.apply(with_token("repair"))
    assert _ship(g.state, 0).command_tokens == ["squadron"]
    assert payloads(ask(g, "clear_raid_tokens")) == (CLEAR_WITH_DIAL, with_token("squadron"), DONE)
    g.apply(with_token("squadron"))
    assert payloads(ask(g, "clear_raid_tokens")) == (CLEAR_WITH_DIAL, DONE)
    g.apply(DONE)
    assert _ship(g.state, 0).raid_tokens == ["navigate"]
    answer(g, "dial_or_token", "dial")
    assert commands_offered(g) == [("repair", ("dial", "not_now"))]
    assert events(g, "raid_tokens_cleared") == [(0, ("repair",)), (0, ("squadron",))]


def test_after_the_last_one_nothing_more_is_asked_about_them():
    g = activating("repair", ("repair",), tokens=("repair",))
    g.apply(with_token("repair"))
    assert ask(g, "dial_or_token")


def test_without_a_dial_to_reveal_nothing_is_cleared():
    g = activating("repair", ("squadron",), tokens=("squadron",))
    g.state.ships[0].dials = []
    assert g.current().kind != "clear_raid_tokens"


def test_a_destroyed_ship_loses_its_raid_tokens():
    g = activating("repair", ("squadron",))
    destroy(g.state, g.ctx, 0)
    assert _ship(g.state, 0).raid_tokens == []


def test_both_players_see_the_question_and_the_tokens():
    g = activating("repair", ("squadron",))
    for player in (0, 1):
        seen = observe(g, player)
        assert seen.pending == g.current() and seen.ships[0].raid_tokens == ("squadron",)
