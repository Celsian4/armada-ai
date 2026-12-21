"""One-shot damage cards (spec 5): Comm Noise, Injured Crew, Life Support Failure, Projector Misaligned and Shield
Failure, run at ``damage_card.dealt_faceup`` through Game.

Each test puts the card on top of the damage deck and deals it face up (helpers from test_damage_cards), answers the
card's questions and checks the ship. Amounts come from the card entries' data.
"""

import pytest

from armada.engine.steps import Decision
from armada.rules import checks
from armada.rules.blocks import BLOCK_CHOICE, CHOOSE_NONE
from armada.rules.compiler import BlockCall, Table
from tests.rules.flow.test_attack import payloads
from tests.rules.flow.test_damage_cards import deal, game, on_top, uid_of
from tests.rules.flow.test_phases import CR90, VICTORY, _find
from tests.rules.test_compile_validation import rules_error

NEBULON = "nebulon-b-escort-frigate"


def calls(node):
    """Every block call in a compiled step list, nested lists included, in order."""
    if isinstance(node, tuple):
        for item in node:
            yield from calls(item)
    elif isinstance(node, BlockCall):
        yield node
        yield from calls(tuple(v for _, v in node.args))
    elif isinstance(node, Table):
        yield from calls(tuple(v for _, v in node))


def arg(g, card, block, key):
    """The ``key`` argument of the first ``block`` call in the card's entry."""
    entry = g.ctx.ruleset.entries[f"damage_card.{card}"]
    return next(c for c in calls(entry.steps) if c.name == block).args.get(key)


def dealt(card, ship_id=VICTORY, prepare=None):
    """A game with ``card`` dealt face up to the ship ``ship_id``; ``prepare(ship)`` runs first."""
    g = game()
    uid = uid_of(g, ship_id)
    ship = _find(g.state, uid)
    if prepare:
        prepare(ship)
    on_top(g, uid, [card])
    deal(g, uid)
    return g, ship


def pick(g, payload):
    """Answer the pending decision and run on to the next one."""
    g.apply(payload)
    g.current()


def card_question(g, prompt):
    p = g.current()
    assert isinstance(p, Decision) and p.kind == BLOCK_CHOICE and p.prompt == prompt, p
    return p


def flipped(ship, card):
    return card not in ship.faceup and ship.facedown[-1] == card


# ---- Comm Noise ----

CN = "comm_noise"


def with_dials(ship):
    ship.speed = 2
    ship.dials = ["repair", "navigate"]


def test_comm_noise_opponent_decides_and_card_flips():
    by = arg(game(), CN, "reduce_speed", "by")

    g, ship = dealt(CN, prepare=with_dials)
    p = card_question(g, CN)
    assert p.player == 1 - ship.owner
    assert payloads(p) == ("speed", "dial", CHOOSE_NONE)
    pick(g, "speed")
    assert ship.speed == 2 - by and ship.dials == ["repair", "navigate"]
    assert flipped(ship, CN)

    g, ship = dealt(CN, prepare=with_dials)
    pick(g, "dial")
    p = card_question(g, "command")
    assert p.player == 1 - ship.owner
    pick(g, "concentrate_fire")
    assert ship.dials == ["concentrate_fire", "navigate"]  # the next dial it reveals (RevealDial pops index 0)
    assert ship.speed == 2
    assert flipped(ship, CN)

    g, ship = dealt(CN, prepare=with_dials)
    pick(g, CHOOSE_NONE)
    assert ship.speed == 2 and ship.dials == ["repair", "navigate"]
    assert flipped(ship, CN)


def test_comm_noise_choice_lists_all_commands():
    seen = set()
    for command in game().ctx.ruleset.rules.commands:
        def prepare(ship, command=command):
            ship.dials = [command]
        g, ship = dealt(CN, prepare=prepare)
        pick(g, "dial")
        seen.add(payloads(card_question(g, "command")))
    assert seen == {game().ctx.ruleset.rules.commands}


def test_comm_noise_no_dial_only_speed():
    def prepare(ship):
        ship.speed = 2
        ship.dials = []
    g, ship = dealt(CN, prepare=prepare)
    assert payloads(card_question(g, CN)) == ("speed", CHOOSE_NONE)


def test_comm_noise_never_below_min_speed():
    def prepare(ship):
        ship.speed = game().ctx.ruleset.rules.min_speed
        ship.dials = ["repair"]
    g, ship = dealt(CN, prepare=prepare)
    assert payloads(card_question(g, CN)) == ("dial", CHOOSE_NONE)


# ---- Injured Crew ----

IC = "injured_crew"


def test_injured_crew_discards_chosen_token_then_flips():
    def prepare(ship):
        ship.tokens[0] = (ship.tokens[0][0], "discarded")  # a discarded token is not offered
        ship.tokens[2] = (ship.tokens[2][0], "exhausted")
    g, ship = dealt(IC, prepare=prepare)
    before = list(ship.tokens)
    p = card_question(g, "own_defense_token")
    assert p.player == ship.owner
    assert payloads(p) == tuple(range(1, len(before)))
    pick(g, 1)
    assert ship.tokens[1] == (before[1][0], "discarded")
    assert ship.tokens[2] == before[2]
    assert flipped(ship, IC)


def test_injured_crew_no_tokens_still_flips():
    def prepare(ship):
        ship.tokens = [(t, "discarded") for t, _ in ship.tokens]
    g, ship = dealt(IC, prepare=prepare)
    assert flipped(ship, IC)


# ---- Shield Failure ----

SF = "shield_failure"


def test_shield_failure_up_to_two_distinct_zones():
    amount = arg(game(), SF, "lose_shields", "amount")
    g, ship = dealt(SF)
    before = dict(ship.shields)
    p = card_question(g, "shielded_hull_zone")
    assert p.player == 1 - ship.owner
    assert payloads(p) == tuple(z for z in g.ctx.ruleset.rules.hull_zones if before[z] > 0) + (CHOOSE_NONE,)
    pick(g, "front")
    p = card_question(g, "shielded_hull_zone")
    assert "front" not in payloads(p)
    pick(g, "rear")
    assert ship.shields == {**before, "front": before["front"] - amount, "rear": max(0, before["rear"] - amount)}
    assert flipped(ship, SF)


def test_shield_failure_one_zone_then_stop():
    amount = arg(game(), SF, "lose_shields", "amount")
    g, ship = dealt(SF)
    before = dict(ship.shields)
    pick(g, "left")
    pick(g, CHOOSE_NONE)
    assert ship.shields == {**before, "left": before["left"] - amount}
    assert flipped(ship, SF)


def test_shield_failure_declined_still_flips():
    g, ship = dealt(SF)
    before = dict(ship.shields)
    pick(g, CHOOSE_NONE)
    assert ship.shields == before
    assert flipped(ship, SF)


# ---- Projector Misaligned ----

PM = "projector_misaligned"


def test_projector_misaligned_most_shields_loses_all_tie_asks_owner():
    g, ship = dealt(PM, ship_id=NEBULON)  # front has the most shields, alone
    assert ship.shields["front"] == 0 and min(ship.shields[z] for z in ("left", "right", "rear")) > 0
    assert flipped(ship, PM)

    g, ship = dealt(PM)  # front, left and right tie
    before = dict(ship.shields)
    top = max(before.values())
    p = card_question(g, "lose_most_shielded_zone")
    assert p.player == ship.owner
    assert payloads(p) == tuple(z for z in g.ctx.ruleset.rules.hull_zones if before[z] == top)
    pick(g, "left")
    assert ship.shields == {**before, "left": 0}
    assert flipped(ship, PM)


def test_projector_misaligned_no_shields_does_nothing():
    def prepare(ship):
        ship.shields = {z: 0 for z in ship.shields}
    g, ship = dealt(PM, prepare=prepare)
    assert set(ship.shields.values()) == {0}
    assert flipped(ship, PM)


# ---- Life Support Failure ----

LS = "life_support_failure"


def test_life_support_failure_discards_tokens_and_blocks_new_ones():
    def prepare(ship):
        ship.command_tokens = ["navigate", "repair"]
    g, ship = dealt(LS, ship_id=CR90, prepare=prepare)
    assert ship.command_tokens == []
    assert ship.faceup == [LS]  # it stays face up
    assert not checks.may_gain_command_token(g.state, g.ctx, ship)


# ---- compile checks: group scope, the opponent role, the saved condition ----

DEALT = 'when = "damage_card.dealt_faceup"\n'


@pytest.mark.parametrize(("steps", "field"), [
    # a name saved in a group stays in it
    ('[ { group = [ { choose = "hull_zone", who = "owner", save_as = "z" } ] }, '
     '{ lose_shields = { zone = "z", amount = 1 } } ]', "steps[1].zone"),
    ('[ { if = { saved = { name = "pick", is = "speed" } }, then = [] } ]', "steps[0].if"),
    ('[ { if = { saved = { name = "card" } }, then = [] } ]', "steps[0].if"),
])
def test_oneshot_compile_errors(tmp_path, steps, field):
    err = rules_error(tmp_path, f"[damage_card.t]\n{DEALT}steps = {steps}\n")
    assert (err.entry, err.field) == ("damage_card.t", field), str(err)


def test_opponent_needs_an_owner(tmp_path):
    err = rules_error(tmp_path, '[defense_token.t]\nwhen = "attack.spend_defense_tokens"\n'
                                'steps = [ { choose = "hull_zone", who = "opponent", save_as = "z" } ]\n')
    assert (err.entry, err.field) == ("defense_token.t", "steps[0].who"), str(err)
