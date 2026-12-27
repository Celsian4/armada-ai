"""Squadron keywords (squadrons design 7.5): one place where each applies and one where it does not, and the rules' own
cases, on squadrons made for the test. Bomber's critical icons are in flow/test_squadron_attack.py."""

from __future__ import annotations

import itertools
import math
from dataclasses import dataclass, replace

import pytest

from armada.data.squadrons import load_squadron_card, squadron_ids, squadron_keywords
from armada.engine.observation import observe
from armada.engine.steps import Chance, Step
from armada.geometry.overlap import squadron_move_reach
from armada.geometry.primitives import Pose
from armada.rules import checks
from armada.rules.attack import ATTACK, attack_state
from armada.rules.compiler import compile_entry, load_ruleset
from armada.rules.conditions import _squadron
from armada.rules.engagement import engaged_with, held
from armada.rules.flow import enter
from armada.rules.flow.attack import NO_MORE
from armada.rules.flow.attack_targets import squadron_attack_choices, squadron_attack_dice
from armada.rules.flow.damage import HOLD
from armada.rules.flow.squadron_activation import ActivateSquadron
from armada.rules.flow.squadron_command import SquadronCommand
from armada.rules.keywords import friends_at_distance_1, gather_keywords, keyword_value, keywords_of
from tests.rules.flow.test_attack import DONE, NONE, answer, ask, face, payloads, roll
from tests.rules.test_spots import BANDS, M, R, SMALL
from tests.squadrons import table_game

# These come with the attacks and moves of their own that Task 11 builds, which empties this list.
NOT_YET = {"assault"}
MOVE, ATTACK_IT = ("move",), ("attack",)
C = (300.0, 500.0)  # where the squadron a test is about is
FAR = (700.0, 700.0)
SHIPS = ((0, SMALL, Pose(60.0, 60.0, 0.0)), (1, SMALL, Pose(850.0, 60.0, 0.0)))  # in nobody's way
NEAR_SHIP = (SHIPS[0], (1, SMALL, Pose(C[0], C[1] - 21.5 - R - 20.0, 0.0)))  # player 1's is just below C


def around(i, gap=5.0, centre=C):
    """The ``i``-th of six places ``gap`` mm from a base at ``centre``, the first to its right."""
    far, angle = 2 * R + gap, i * math.pi / 3
    return centre[0] + far * math.cos(angle), centre[1] + far * math.sin(angle)


@dataclass(frozen=True)
class Enter(Step):
    """Run the flow module of ``slot``, for ship 0 if it is of one."""

    slot: str
    ship: int | None = None

    def run(self, g, ctx):
        g.stack.append(enter(ctx, self.slot, **({} if self.ship is None else {"ship": self.ship})))


SHIP_ATTACKS, PHASE = Enter("attack", 0), Enter("squadron_phase")


def arena(squadrons, *steps, ships=SHIPS, **options):
    """A game of squadrons (owner, keywords, centre), uids from ``len(ships)`` for player 0's and then player 1's. All
    are alike but for the keywords: three blue dice against squadrons, two against ships, nine hull points."""
    cards = squadron_ids()[:len(squadrons)]
    game = table_game(ships, [(owner, card, centre) for (owner, _, centre), card in zip(squadrons, cards)],
                      *(steps or (ActivateSquadron(2, by_command=False),)), **options)
    made = {card: replace(load_squadron_card(card), keywords=tuple(sorted(words.items())), anti_squadron=(0, 3, 0),
                          battery=(0, 2, 0), speed=3, hull=9, defense_tokens=())
            for (_, words, _), card in zip(squadrons, cards)}
    game.ctx = replace(game.ctx, squadron_cards={**game.ctx.squadron_cards, **made})
    for squadron in game.state.squadrons:
        squadron.hull, squadron.tokens = 9, []
    return game


def hit(g):
    return lambda color: face(g, color, hit=1)


def attack(g, target, zone=None):
    """The active squadron attacks and rolls hits; then the next question."""
    answer(g, "squadron_action", ATTACK_IT)
    answer(g, "attack_target", target)
    if zone is not None:
        answer(g, "defending_zone", ("zone", zone))
    roll(g, hit(g))
    return g.current()


def commanded(uid=2):
    return ActivateSquadron(uid, by_command=True)


def is_held(g, uid=2):
    return held(g.state, g.ctx, uid)


def value(g, uid, name):
    return keyword_value(g.state, g.ctx, uid, name)


def attacked(g):
    """The enemies that uid 2 can attack."""
    return {c.defender for c in squadron_attack_choices(g.state, g.ctx, 2)}


# ---- the entries ----

@pytest.mark.parametrize("ref", ["amg-1.6.0", "tournament-2025"])
def test_every_working_keyword_has_an_entry_and_every_entry_a_keyword(ref):
    entries = {i.partition(".")[2] for i in load_ruleset(ref).entries if i.startswith("keyword.")}
    works = {name for name, keyword in squadron_keywords().items() if keyword.works}
    assert entries | NOT_YET >= works and not entries & NOT_YET
    assert entries <= set(squadron_keywords())
    assert entries - works == {"strategic"}


def test_without_squadrons_there_are_no_keywords():
    entries = load_ruleset("amg-1.6.0", features={"squadrons": False}).entries
    assert not [i for i in entries if i.startswith("keyword.")]


def test_no_card_has_an_ai_value_above_1():
    """All dice that AI adds are of one color, where the rules let each be of another: with one die it is the same."""
    values = [n for i in squadron_ids() for name, n in load_squadron_card(i).keywords if name.startswith("ai_")]
    assert values and max(values) == 1


# ---- who has what ----

def test_friends_at_distance_1_include_the_squadron_itself_and_need_no_line_of_sight():
    edge = (C[0] + 2 * R + BANDS[0], C[1])
    g = arena([(0, {}, C), (0, {}, edge), (0, {}, FAR), (1, {}, around(2))])
    assert friends_at_distance_1(g.state, g.ctx, 2) == (2, 3)
    g.state.ships[0].pose = Pose(C[0] + R + BANDS[0] / 2, C[1], math.pi / 2)  # between them
    assert friends_at_distance_1(g.state, g.ctx, 2) == (2, 3)
    _squadron(g.state, 3).centre = (edge[0] + 0.01, edge[1])
    assert friends_at_distance_1(g.state, g.ctx, 2) == (2,)
    _squadron(g.state, 2).destroyed = True
    assert friends_at_distance_1(g.state, g.ctx, 2) == ()


def test_keywords_are_printed_and_granted_and_gone_with_the_squadron():
    g = arena([(0, {"relay": 2, "swarm": 1}, C), (0, {"intel": 1}, around(0)), (1, {}, around(3))])
    assert keywords_of(g.state, g.ctx, 2) == (("grit", 1), ("relay", 2), ("swarm", 1))
    assert keywords_of(g.state, g.ctx, 3) == (("grit", 1), ("intel", 1))  # it is a friend of itself
    assert keywords_of(g.state, g.ctx, 4) == ()
    assert (value(g, 2, "relay"), value(g, 2, "escort")) == (2, 0)
    _squadron(g.state, 3).destroyed = True
    assert keywords_of(g.state, g.ctx, 2) == (("relay", 2), ("swarm", 1))
    assert keywords_of(g.state, g.ctx, 3) == ()


def test_the_gatherer_names_both_sides_of_an_attack_and_everyone_at_the_end_of_the_phase():
    g = arena([(0, {"swarm": 1}, C), (0, {"grit": 1}, FAR), (1, {"escort": 1, "heavy": 1}, around(0))])

    def gathered(moment, **bound):
        return gather_keywords(g.state, g.ctx, moment, tuple(bound.items()))

    assert gathered("attack.end", attacker=2, defender=4) == (
        (0, ("swarm", 2)), (1, ("escort", 4)), (1, ("heavy", 4)))
    assert gathered("attack.end", attacker=0, defender=4) == ((1, ("escort", 4)), (1, ("heavy", 4)))
    assert gathered("attack.end", attacker=0, defender=1) == ()
    assert [key for _, key in gathered("squadron_phase.end")] == [
        ("swarm", 2), ("grit", 3), ("escort", 4), ("heavy", 4)]
    assert gathered("round.end", round=1) == ()
    _squadron(g.state, 4).destroyed = True
    assert [key for _, key in gathered("squadron_phase.end")] == [("swarm", 2), ("grit", 3)]


def test_standing_rules_have_the_value_filled_in():
    g = arena([(0, {"relay": 2, "screen": 1}, C), (0, {}, FAR)])
    squadron = _squadron(g.state, 2)
    assert [dict(r) for r in checks.standing_rules(g.state, g.ctx, squadron)] == [
        {"may": "relay_commands", "count": 2, "distance": 3}]
    assert checks.may(g.state, g.ctx, squadron, checks.RELAY_COMMANDS).get("count") == 2
    assert checks.may(g.state, g.ctx, squadron, checks.GUARD_SQUADRONS) is None
    assert checks.may(g.state, g.ctx, _squadron(g.state, 3), checks.RELAY_COMMANDS) is None
    assert checks.may(g.state, g.ctx, g.state.ships[0], checks.RELAY_COMMANDS) is None


# ---- Grit, Heavy, Intel: who is held ----

@pytest.mark.parametrize("mine, theirs, wanted", [
    ({}, [{}], True),
    ({}, [{"heavy": 1}], False),
    ({}, [{"heavy": 1}, {"heavy": 1}], False),
    ({}, [{"heavy": 1}, {}], True),
    ({"heavy": 1}, [{}], True),  # its own does not help it
    ({"grit": 1}, [{}], False),
    ({"grit": 1}, [{}, {}], True),
    ({"grit": 1}, [{"heavy": 1}, {}], True),
    ({"grit": 1}, [{"heavy": 1}, {"heavy": 1}], False),
])
def test_who_is_held(mine, theirs, wanted):
    g = arena([(0, mine, C), *((1, words, around(2 * i)) for i, words in enumerate(theirs))])
    assert len(engaged_with(g.state, g.ctx, 2)) == len(theirs)
    assert is_held(g) == wanted
    assert (MOVE in payloads(ask(g, "squadron_action"))) != wanted


def test_an_engaged_squadron_with_grit_really_moves():
    g = arena([(0, {"grit": 1}, C), (1, {}, around(0))])
    answer(g, "squadron_action", MOVE)
    away = next(o.payload for o in ask(g, "squadron_move").options if o.payload[1:] != C)
    g.apply(away)
    assert g.current() is None and _squadron(g.state, 2).centre == away[1:]


def test_intel_gives_grit_to_friends_at_distance_1_and_to_itself():
    enemies = [(1, {}, around(0)), (1, {}, around(0, centre=FAR))]
    g = arena([(0, {}, C), (0, {"intel": 1}, FAR), *enemies])
    assert is_held(g, 2) and not is_held(g, 3)
    _squadron(g.state, 3).centre = around(3)
    assert not is_held(g, 2)
    _squadron(g.state, 5).centre = around(1)
    assert len(engaged_with(g.state, g.ctx, 2)) == 2 and is_held(g, 2)


def test_intel_gives_enemies_nothing():
    g = arena([(0, {"intel": 1}, C), (1, {}, around(0))])
    assert value(g, 3, "grit") == 0 and is_held(g, 3)


def test_two_intel_give_the_effect_of_one_grit():
    g = arena([(0, {"grit": 1}, C), (0, {"intel": 1}, around(3)), (0, {"intel": 1}, around(4)), (1, {}, around(0)),
               (1, {}, around(1))])
    assert value(g, 2, "grit") == 1
    assert is_held(g)  # by two
    _squadron(g.state, 6).destroyed = True
    assert not is_held(g)


# ---- Heavy, Escort: what may be attacked ----

@pytest.mark.parametrize("theirs, ship_too", [
    ([{}], False), ([{"heavy": 1}], True), ([{"heavy": 1}, {"heavy": 1}], True), ([{"heavy": 1}, {}], False),
])
def test_a_squadron_engaged_with_heavy_ones_only_may_attack_ships(theirs, ship_too):
    g = arena([(0, {}, C), *((1, words, around(i)) for i, words in enumerate(theirs))], ships=NEAR_SHIP)
    assert (1 in attacked(g)) == ship_too
    assert attacked(g) - {1} == set(range(3, 3 + len(theirs)))


def test_escort_stops_attacks_on_others_but_not_on_another_escort():
    g = arena([(0, {}, C), (1, {"escort": 1}, around(0)), (1, {}, around(1)), (1, {"escort": 1}, around(2))])
    assert attacked(g) == {3, 5}
    _squadron(g.state, 3).destroyed = _squadron(g.state, 5).destroyed = True
    assert attacked(g) == {4}


def test_escort_does_not_guard_from_beyond_distance_1_nor_on_the_attackers_side():
    beyond = (C[0] + 2 * R + BANDS[0] + 1.0, C[1])
    g = arena([(0, {"escort": 1}, C), (1, {"escort": 1}, beyond), (1, {}, around(2))])
    assert attacked(g) == {4}


def test_an_obstructed_escort_does_not_guard():
    """Player 0's ship lies between: the Escort can be attacked, but it is not engaged."""
    g = arena([(0, {}, (400.0, 340.0)), (1, {"escort": 1}, (400.0, 450.0)), (1, {}, (400.0 + 2 * R, 340.0))],
              ships=((0, SMALL, Pose(400.0, 400.0, 0.0)), SHIPS[1]))
    assert engaged_with(g.state, g.ctx, 2) == (4,)
    assert attacked(g) == {3, 4}


def test_a_heavy_escort_lets_ships_be_attacked_but_guards_its_friends():
    g = arena([(0, {}, C), (1, {"escort": 1, "heavy": 1}, around(0)), (1, {"heavy": 1}, around(1))], ships=NEAR_SHIP)
    assert attacked(g) == {1, 3}


def test_escort_does_not_stop_a_ship():
    ships = ((0, "nebulon-b-escort-frigate", Pose(C[0], C[1], 0.0)), SHIPS[1])
    front = C[0] + 120.0
    g = arena([(1, {"escort": 1}, (front, C[1])), (1, {}, (front + 2 * R + 1, C[1]))], SHIP_ATTACKS, ships=ships)
    answer(g, "attack_zone", ("zone", "front"))
    assert payloads(ask(g, "attack_target")) == (("squadron", 2), ("squadron", 3))


# ---- Swarm, Adept, Dodge, Screen: rerolls ----

def test_swarm_rerolls_one_die_against_a_squadron_engaged_with_another():
    g = arena([(0, {"swarm": 1}, C), (0, {}, around(1)), (1, {}, around(0))])
    asked = attack(g, ("squadron", 4))
    assert (asked.kind, asked.player, payloads(asked)) == ("reroll_dice", 0, (0, 1, 2, DONE))
    g.apply(1)
    assert isinstance(g.current(), Chance)  # one die and no more
    g.resolve_chance(face(g, "blue", accuracy=1))
    g.current()
    assert _squadron(g.state, 4).hull == 9 - 2


@pytest.mark.parametrize("friend", [None, FAR])
def test_swarm_is_not_offered_when_the_defender_is_engaged_only_with_the_attacker(friend):
    g = arena([(0, {"swarm": 1}, C), *([(0, {}, friend)] if friend else []), (1, {}, around(0))])
    asked = attack(g, ("squadron", 4 if friend else 3))
    assert asked is None or asked.kind != "reroll_dice"


def test_swarm_does_nothing_for_the_defender_or_against_a_ship():
    g = arena([(0, {}, C), (0, {}, around(1)), (1, {"swarm": 1}, around(0))])
    assert attack(g, ("squadron", 4)) is None
    g = arena([(0, {"swarm": 1}, C), (0, {}, around(1))], ships=NEAR_SHIP)
    assert attack(g, ("ship", 1), "left").kind == "spend_defense_token"


@pytest.mark.parametrize("target", [("squadron", 3), ("ship", 1)])
def test_adept_rerolls_as_many_dice_as_its_value(target):
    enemy = [(1, {}, around(0))] if target[0] == "squadron" else []
    g = arena([(0, {"adept": 2}, C), *enemy], ships=NEAR_SHIP if not enemy else SHIPS)
    asked = attack(g, target, None if enemy else "left")
    assert (asked.kind, asked.player, dict(asked.context)["left"]) == ("reroll_dice", 0, 2)
    g.apply(0)
    assert payloads(ask(g, "reroll_dice"))[0] == 1
    g.apply(1)
    for _ in range(2):
        assert g.current().kind == "roll_die"
        g.resolve_chance()


def test_adept_does_nothing_for_the_defender():
    g = arena([(0, {}, C), (1, {"adept": 1}, around(0))])
    assert attack(g, ("squadron", 3)) is None


def test_dodge_lets_the_defender_choose_dice_of_a_squadrons_attack():
    g = arena([(0, {}, C), (1, {"dodge": 1}, around(0))])
    asked = attack(g, ("squadron", 3))
    assert (asked.kind, asked.player, dict(asked.context)["left"]) == ("reroll_dice", 1, 1)
    g.apply(2)
    g.resolve_chance(face(g, "blue", accuracy=1))
    assert g.current() is None and _squadron(g.state, 3).hull == 9 - 2


def test_dodge_is_nothing_to_the_attacker_nor_against_a_ship():
    g = arena([(0, {"dodge": 1}, C), (1, {}, around(0))])
    assert attack(g, ("squadron", 3)) is None
    ships = ((0, "nebulon-b-escort-frigate", Pose(C[0], C[1], 0.0)), SHIPS[1])
    g = arena([(1, {"dodge": 1}, (C[0] + 120.0, C[1]))], SHIP_ATTACKS, ships=ships)
    answer(g, "attack_zone", ("zone", "front"))
    answer(g, "attack_target", ("squadron", 2))
    roll(g, hit(g))
    asked = g.current()
    assert asked is None or asked.kind != "reroll_dice"


def screened(friends, own=None):
    """The question after uid 2 attacks a squadron with Screen whose ``friends`` (keywords) are engaged with uid 2."""
    g = arena([(0, {}, C), (1, own or {"screen": 1}, around(0)),
               *((1, words, around(i)) for i, words in enumerate(friends, start=1))])
    assert len(engaged_with(g.state, g.ctx, 2)) == 1 + len(friends)
    return g, attack(g, ("squadron", 3))


@pytest.mark.parametrize("friends, own, dodge", [
    ([{}], None, 1),
    ([{}] * 5, None, 3),  # up to 3
    ([{}] * 2, {"screen": 1, "dodge": 1}, 3),  # it adds to a printed Dodge
    ([{}] * 5, {"screen": 1, "dodge": 1}, 4),
    ([{"screen": 1}, {}], None, 1),  # one with Screen does not count
])
def test_screen_gives_dodge_for_each_friend_engaged_with_the_attacker(friends, own, dodge):
    g, asked = screened(friends, own)
    assert (asked.kind, asked.player, dict(asked.context)["left"]) == ("reroll_dice", 1, dodge)
    assert value(g, 3, "dodge") == dodge


@pytest.mark.parametrize("friends", [[], [{"screen": 1}]])
def test_screen_gives_nothing_without_such_a_friend(friends):
    assert screened(friends)[1] is None


def test_screen_counts_no_friend_that_the_attacker_is_not_engaged_with():
    beside_the_defender = (C[0] + 2 * R + BANDS[0] + 1.0, C[1])
    g = arena([(0, {}, C), (1, {"screen": 1}, around(0)), (1, {}, beside_the_defender)])
    assert friends_at_distance_1(g.state, g.ctx, 3) == (3, 4) and engaged_with(g.state, g.ctx, 2) == (3,)
    assert attack(g, ("squadron", 3)) is None


def test_screen_gives_nothing_outside_an_attack():
    g = arena([(0, {}, C), (1, {"screen": 1}, around(0)), (1, {}, around(1))])
    assert keywords_of(g.state, g.ctx, 3) == (("screen", 1),)


# ---- AI ----

@pytest.mark.parametrize("words, target, by_command, offered", [
    ({"ai_battery": 1}, "ship", True, True),
    ({"ai_battery": 1}, "ship", False, False),  # in the Squadron phase
    ({"ai_battery": 1}, "squadron", True, False),
    ({"ai_anti_squadron": 1}, "squadron", True, True),
    ({"ai_anti_squadron": 1}, "squadron", False, False),
    ({"ai_anti_squadron": 1}, "ship", True, False),
])
def test_ai_adds_a_die_when_a_command_activated_it(words, target, by_command, offered):
    enemy = [(1, {}, around(0))] if target == "squadron" else []
    g = arena([(0, words, C), *enemy], ActivateSquadron(2, by_command), ships=SHIPS if enemy else NEAR_SHIP)
    asked = attack(g, ("squadron", 3) if enemy else ("ship", 1), None if enemy else "left")
    assert (asked is not None and asked.prompt == "color_in_pool") == offered
    if offered:
        assert (asked.player, payloads(asked)) == (0, ("blue", NONE))  # the only color in the pool, or no die
        rolled, declined = len(attack_state(g.state).pool), g.clone()
        g.apply("blue")
        g.resolve_chance(face(g, "blue", hit=1))
        declined.apply(NONE)
        if not enemy:  # the ship's tokens are asked about, with the attack still there to look at
            assert (g.current(), declined.current()) and len(attack_state(g.state).pool) == rolled + 1
            assert len(attack_state(declined.state).pool) == rolled
        else:
            g.current(), declined.current()
            assert (_squadron(g.state, 3).hull, _squadron(declined.state, 3).hull) == (9 - rolled - 1, 9 - rolled)


def test_ai_offers_only_colors_in_the_pool_and_goes_by_its_own_activation():
    g = arena([(0, {"ai_anti_squadron": 1, "swarm": 1}, C), (0, {}, around(1)), (1, {}, around(0))], commanded())
    card = g.state.squadrons[0].card_id
    g.ctx = replace(g.ctx, squadron_cards={
        **g.ctx.squadron_cards, card: replace(g.ctx.squadron_cards[card], anti_squadron=(1, 0, 1))})
    asked = attack(g, ("squadron", 4))
    assert payloads(asked) == ("black", "red", NONE)
    g.apply("black")
    g.resolve_chance(face(g, "black", hit=1))
    assert payloads(ask(g, "reroll_dice")) == (0, 1, 2, DONE)  # Swarm comes after, for the new die too


def asked_after_the_roll(g):
    """What the attacker of uid 4 is asked after its roll, each answered with the first option."""
    attack(g, ("squadron", 4))
    out = []
    while (pending := g.current()) is not None:
        if isinstance(pending, Chance):
            g.resolve_chance()
        else:
            out.append((pending.prompt, dict(pending.context)["x"]))
            g.apply(pending.options[0].payload)
    return [k for k, _ in itertools.groupby(out)]


def test_dice_are_added_before_any_is_rerolled_as_the_entries_say():
    """By name, Adept would come first. The order is the entries' own: another one gives another."""
    words = {"adept": 2, "ai_anti_squadron": 3, "swarm": 1}
    AI, ADEPT, SWARM = ("color_in_pool", 3), ("choose a die to reroll", 2), ("choose a die to reroll", 1)
    squadrons = [(0, words, C), (0, {}, around(1)), (1, {}, around(0))]
    assert asked_after_the_roll(arena(squadrons, commanded())) == [AI, ADEPT, SWARM]
    g = arena(squadrons, commanded())
    swarm = replace(g.ctx.ruleset.entries["keyword.swarm"], order=-1)
    g.ctx = replace(g.ctx, ruleset=replace(g.ctx.ruleset, entries={**g.ctx.ruleset.entries, swarm.id: swarm}))
    assert asked_after_the_roll(g) == [SWARM, AI, ADEPT]


# ---- Snipe ----

NEAR, AT_2 = 2 * R + 5.0, 2 * R + (BANDS[0] + BANDS[1]) / 2  # between the centres, at distance 1 and at distance 2


def right_of(distance, centre=C):
    return centre[0] + distance, centre[1]


@pytest.mark.parametrize("apart, kind, dice, countered", [(NEAR, "squadron", 3, True), (AT_2, "snipe", 2, False)])
def test_snipe_shoots_at_distance_2_with_its_own_dice_and_is_not_countered(apart, kind, dice, countered):
    g = arena([(0, {"snipe": 2}, C), (1, {"counter": 1}, right_of(apart))])
    answer(g, "squadron_action", ATTACK_IT)
    answer(g, "attack_target", ("squadron", 3))
    a = attack_state(g.state)
    assert (a.kind, a.range, a.to_roll) == (kind, "close", ("blue",) * dice)
    roll(g, hit(g))
    asked = g.current()
    assert (asked is not None and asked.kind == "use_effect") == countered
    assert _squadron(g.state, 3).hull == 9 - dice


def test_snipe_is_for_squadrons_only_and_reaches_no_farther_than_distance_2():
    below_2 = (SHIPS[0], (1, SMALL, Pose(C[0], C[1] - 21.5 - AT_2 + R, 0.0)))
    g = arena([(0, {"snipe": 2}, C), (1, {}, right_of(2 * R + BANDS[1] - 0.5))], ships=below_2)
    assert attacked(g) == {3}
    _squadron(g.state, 3).centre = right_of(2 * R + BANDS[1] + 0.5)
    assert attacked(g) == set()


@pytest.mark.parametrize("engaged, other, wanted", [
    ({}, {}, {3, 4}),  # engaged, it may still shoot at distance 2
    ({"escort": 1}, {}, {3}),  # but not past an Escort it is engaged with
    ({"escort": 1}, {"escort": 1}, {3, 4}),
    ({}, {"escort": 1}, {3, 4}),  # one at distance 2 guards nobody
])
def test_an_engaged_sniper(engaged, other, wanted):
    g = arena([(0, {"snipe": 3}, C), (1, engaged, right_of(-NEAR)), (1, other, right_of(AT_2))])
    assert engaged_with(g.state, g.ctx, 2) == (3,)
    assert attacked(g) == wanted


def test_snipe_may_use_swarm():
    g = arena([(0, {"snipe": 3, "swarm": 1}, C), (0, {}, right_of(AT_2 - NEAR)), (1, {}, right_of(AT_2))])
    assert attack(g, ("squadron", 4)).kind == "reroll_dice"


# ---- Counter ----

def countering(uid):
    """The answer that uses Counter for squadron ``uid``."""
    return ("keyword.counter", ("counter", uid))


def exchange(mine, theirs, *more, hulls=(9, 9), by_command=True, **options):
    """Uid 2 attacks uid 3, which has the keywords ``theirs``, and hits with all three dice."""
    steps = options.pop("steps", None) or (ActivateSquadron(2, by_command),)
    g = arena([(0, mine, C), (1, theirs, right_of(NEAR)), *more], *steps, **options)
    for uid, hull in zip((2, 3), hulls):
        _squadron(g.state, uid).hull = hull
    if g.current().kind == "activate_squadron":
        g.apply(("squadron", 2))
    return g, attack(g, ("squadron", 3))


def points(g, uid):
    return g.ctx.squadron_cards[_squadron(g.state, uid).card_id].points


def told(g, *kinds):
    return [(e.kind, e.data[0]) for e in g.state.events if e.kind in kinds]


def test_counter_attacks_the_attacker_with_its_own_dice():
    g, asked = exchange({}, {"counter": 2})
    assert (asked.kind, asked.player, payloads(asked)) == ("use_effect", 1, (countering(3), DONE))
    g.apply(countering(3))
    g.current()
    a = attack_state(g.state)
    assert (a.attacker, a.defender, a.kind, a.range, a.to_roll) == (3, 2, "counter", "close", ("blue",) * 2)
    roll(g, hit(g))
    assert g.current() is None  # engaged, it cannot move
    assert [_squadron(g.state, uid).hull for uid in (2, 3)] == [9 - 2, 9 - 3]
    assert not [k for k in g.state.bindings if k[0] == HOLD]


def test_counter_may_be_declined():
    g, _ = exchange({}, {"counter": 2}, hulls=(9, 3))
    assert g.state.players[0].score == 0
    g.apply(DONE)
    g.current()
    assert _squadron(g.state, 3).destroyed and _squadron(g.state, 2).hull == 9
    assert g.state.players[0].score == points(g, 3)


def test_a_destroyed_squadron_counters_and_is_then_destroyed():
    g, asked = exchange({}, {"counter": 2}, hulls=(9, 2))
    assert _squadron(g.state, 3).hull == 0 and not _squadron(g.state, 3).destroyed
    g.apply(countering(3))
    roll(g, hit(g))
    g.current()
    assert _squadron(g.state, 2).hull == 9 - 2 and _squadron(g.state, 3).destroyed
    assert told(g, "squadron_damaged", "squadron_destroyed") == [
        ("squadron_damaged", 3), ("squadron_damaged", 2), ("squadron_destroyed", 3)]
    assert not [k for k in g.state.bindings if k[0] == HOLD]


@pytest.mark.parametrize("by_command", [True, False])
def test_counter_that_destroys_the_attacker_ends_its_activation(by_command):
    """It has a move left: by command, or as a Rogue in the Squadron phase."""
    g, _ = exchange({} if by_command else {"rogue": 1}, {"counter": 1, "heavy": 1}, hulls=(1, 9), by_command=by_command)
    g.apply(countering(3))
    roll(g, hit(g))
    assert g.current() is None
    assert _squadron(g.state, 2).destroyed and not _squadron(g.state, 3).destroyed
    assert "active_squadron" not in g.state.bindings
    assert [p.score for p in g.state.players] == [0, points(g, 2)]


def test_two_squadrons_that_destroy_each_other_both_score():
    g, _ = exchange({}, {"counter": 1}, hulls=(1, 1))
    g.apply(countering(3))
    roll(g, hit(g))
    assert g.current() is None
    assert [p.score for p in g.state.players] == [points(g, 3), points(g, 2)] and min(points(g, 2), points(g, 3)) > 0
    assert told(g, "squadron_destroyed") == [("squadron_destroyed", 2), ("squadron_destroyed", 3)]


def test_the_squadron_phase_goes_on_when_counter_destroys_a_players_last_squadron():
    g, _ = exchange({}, {"counter": 1}, (1, {}, FAR), hulls=(1, 9), steps=(PHASE,))
    g.apply(countering(3))
    roll(g, hit(g))
    asked = ask(g, "activate_squadron")
    assert (asked.player, payloads(asked)) == (1, (("squadron", 3), ("squadron", 4)))


def test_counter_may_use_swarm_and_the_attackers_command_adds_no_die_to_it():
    """The first attacker is engaged with another squadron too, so Swarm works; it alone was activated."""
    g, _ = exchange({}, {"counter": 2, "swarm": 1, "ai_anti_squadron": 1}, (1, {}, around(2)))
    g.apply(countering(3))
    roll(g, hit(g))
    asked = ask(g, "reroll_dice")
    assert (asked.player, payloads(asked)) == (1, (0, 1, DONE))
    g.apply(0)
    g.resolve_chance(face(g, "blue", accuracy=1))
    g.current()
    assert _squadron(g.state, 2).hull == 9 - 1


def test_no_counter_to_a_counter():
    g, asked = exchange({"counter": 1}, {"counter": 1})
    assert payloads(asked) == (countering(3), DONE)
    g.apply(countering(3))
    roll(g, hit(g))
    assert g.current() is None and _squadron(g.state, 2).hull == 9 - 1


def test_a_counter_does_not_mind_an_escort():
    g = arena([(0, {}, C), (0, {"escort": 1}, around(1)), (1, {"counter": 1}, around(0))])
    assert engaged_with(g.state, g.ctx, 4) == (2, 3)
    attack(g, ("squadron", 4))
    g.apply(countering(4))
    roll(g, hit(g))
    g.current()
    assert _squadron(g.state, 2).hull == 9 - 1


def test_no_counter_to_a_ship():
    ships = ((0, "nebulon-b-escort-frigate", Pose(C[0], C[1], 0.0)), SHIPS[1])
    g = arena([(1, {"counter": 2}, (C[0] + 120.0, C[1]))], SHIP_ATTACKS, ships=ships)
    answer(g, "attack_zone", ("zone", "front"))
    answer(g, "attack_target", ("squadron", 2))
    roll(g, hit(g))
    asked = g.current()
    assert _squadron(g.state, 2).hull < 9 and (asked is None or asked.kind != "use_effect")


def obstructed_exchange(dice, counter):
    """Player 0's ship lies between uid 2, which has ``dice`` blue dice, and uid 3."""
    g = arena([(0, {}, (400.0, 340.0)), (1, {"counter": counter}, (400.0, 450.0))],
              ships=((0, SMALL, Pose(400.0, 400.0, 0.0)), SHIPS[1]))
    card = g.state.squadrons[0].card_id
    g.ctx = replace(g.ctx, squadron_cards={
        **g.ctx.squadron_cards, card: replace(g.ctx.squadron_cards[card], anti_squadron=(0, dice, 0))})
    answer(g, "squadron_action", ATTACK_IT)
    answer(g, "attack_target", ("squadron", 3))
    answer(g, "remove_obstructed_die", ("die", "blue"))
    return g


def test_an_attack_that_rolls_nothing_is_not_countered():
    g = obstructed_exchange(1, 2)
    assert g.current() is None and not [k for k in g.state.bindings if k[0] == HOLD]


@pytest.mark.parametrize("counter", [2, 1])
def test_counter_to_an_obstructed_attack_is_obstructed(counter):
    g = obstructed_exchange(2, counter)
    roll(g, hit(g))
    answer(g, "use_effect", countering(3))
    asked = ask(g, "remove_obstructed_die")
    assert asked.player == 1
    g.apply(("die", "blue"))
    if counter > 1:
        roll(g, hit(g))
    assert g.current() is None and _squadron(g.state, 2).hull == 9 - (counter - 1)


# ---- Cloak ----

PHANTOM = "tie-phantom-squadron"


def to_the_end_of_the_phase(g):
    """Every squadron does nothing; then the next question."""
    while (asked := g.current()) is not None and asked.kind in ("activate_squadron", "squadron_action"):
        g.apply(DONE if asked.kind == "squadron_action" else asked.options[0].payload)
    return asked


def test_two_phantoms_cloak_at_the_end_of_the_phase_one_of_them_engaged():
    g = table_game(SHIPS, [(0, PHANTOM, C), (0, PHANTOM, FAR), (1, "x-wing-squadron", around(0))])
    assert is_held(g, 2) and not is_held(g, 3)
    for uid, centre in ((2, C), (3, FAR)):
        asked = to_the_end_of_the_phase(g)
        assert (asked.kind, asked.player, dict(asked.context)["squadron"]) == ("squadron_move", 0, uid)
        assert payloads(asked)[0] == ("spot", *centre)  # it may stay
        reach = squadron_move_reach(_squadron(g.state, uid).placed(M), 1, M)
        with pytest.raises(ValueError, match="far"):
            g.apply(("spot", centre[0] - reach - 0.1, centre[1]))
        g.apply(("spot", centre[0] - reach, centre[1]))
        assert _squadron(g.state, uid).centre == (centre[0] - reach, centre[1])
    assert to_the_end_of_the_phase(g) is None
    assert not is_held(g, 2)


def test_each_player_cloaks_the_first_player_first_and_a_destroyed_squadron_does_not():
    g = arena([(0, {"cloak": 1}, C), (0, {"cloak": 1}, FAR), (1, {"cloak": 1}, around(0))], PHASE)
    g.state.first_player = 1
    asked = to_the_end_of_the_phase(g)
    _squadron(g.state, 3).destroyed = True
    movers = []
    while asked is not None:
        movers.append((asked.player, dict(asked.context)["squadron"]))
        g.apply(asked.options[0].payload)
        asked = g.current()
    assert movers == [(1, 4), (0, 2)]


def test_a_cloaked_squadron_with_no_room_may_only_stay():
    apart, rows = 2 * R + 1.0, range(-3, 4)  # three rings of others around it, in every place there is
    others = [(1, {}, (C[0] + apart * (i + j / 2), C[1] + apart * j * math.sqrt(3) / 2))
              for i in rows for j in rows if (i or j) and abs(i + j) <= 3]
    g = arena([(0, {"cloak": 1}, C), *others], PHASE)
    asked = to_the_end_of_the_phase(g)
    assert asked.kind == "squadron_move" and payloads(asked) == (("spot", *C),)
    g.apply(("spot", *C))
    assert g.current() is None


# ---- Rogue ----

@pytest.mark.parametrize("first, second", [(MOVE, ATTACK_IT), (ATTACK_IT, MOVE)])
def test_rogue_moves_and_attacks_in_the_squadron_phase_in_either_order(first, second):
    for words, wanted in (({"rogue": 1}, True), ({}, False)):
        g = arena([(0, words, C), (1, {"heavy": 1}, around(0))])
        if first == MOVE:
            answer(g, "squadron_action", MOVE)
            g.apply(ask(g, "squadron_move").options[0].payload)  # it stays
        else:
            attack(g, ("squadron", 3))
        asked = g.current()
        assert (asked is not None) == wanted
        if wanted:
            assert payloads(asked) == (second, DONE)


# ---- Relay ----

CARRIER = "quasar-fire-i-class-cruiser-carrier"
SHIP = Pose(450.0, 200.0, 0.0)
MEDIUM = M.ruler.medium_mm


def relaying(*squadrons, points=4):
    """Player 0's ship commands: ``squadrons`` are (keywords, x, how far beyond the end of its command range)."""
    ships = ((0, CARRIER, SHIP), (1, SMALL, Pose(850.0, 860.0, 0.0)))
    empty = table_game(ships, ())
    side = max(y for _, y in empty.state.ships[0].placed(empty.ctx.shapes).base)
    g = arena([(0, words, (x, side + R + MEDIUM + beyond)) for words, x, beyond in squadrons], SquadronCommand(0),
              ships=ships)
    g.state.bindings[("points", "squadron")] = points
    return g


def offered(g):
    asked = g.current()
    return [] if asked is None else [p[1] for p in payloads(asked) if p != NO_MORE]


def activate(g, uid):
    answer(g, "command_squadron", ("squadron", uid))
    answer(g, "squadron_action", DONE)


OUT = 2 * R + 5.0  # beyond command range, close to one just inside it


def test_relay_2_brings_two_squadrons_and_not_three():
    g = relaying(({"relay": 2}, 450.0, -1.0), ({}, 400.0, OUT), ({}, 450.0, OUT), ({}, 500.0, OUT))
    assert offered(g) == [2, 3, 4, 5]
    activate(g, 3)
    assert offered(g) == [2, 4, 5]
    activate(g, 5)
    assert offered(g) == [2]


def test_one_in_command_range_takes_up_no_relay_and_the_relay_may_have_been_activated():
    g = relaying(({"relay": 1}, 450.0, -1.0), ({}, 400.0, -1.0), ({}, 450.0, OUT), ({}, 500.0, OUT))
    activate(g, 2)
    activate(g, 3)
    assert offered(g) == [4, 5]
    activate(g, 4)
    assert g.current() is None


@pytest.mark.parametrize("beyond, reached", [(-0.5, True), (0.5, False)])
def test_relay_reaches_to_the_end_of_distance_3(beyond, reached):
    g = relaying(({"relay": 1}, 450.0, -1.0), ({}, 450.0, -1.0 + 2 * R + BANDS[2] + beyond))
    assert offered(g) == ([2, 3] if reached else [2])


def test_a_relay_out_of_command_range_or_of_the_enemy_brings_nobody():
    g = relaying(({"relay": 1}, 450.0, 1.0), ({}, 450.0, 1.0 + OUT))
    assert offered(g) == []
    g = relaying(({}, 450.0, -1.0), ({}, 450.0, OUT))
    assert offered(g) == [2]
    g = relaying(({"relay": 1}, 450.0, -1.0), ({}, 450.0, OUT))
    g.state.squadrons[0].owner = 1
    assert offered(g) == []


def two_relays(first, second, *xs):
    """Relays of these values, uids 2 and 3, and from uid 4 on squadrons beyond command range at ``xs``: at 450 both
    relays reach one, at 300 or 260 only the first."""
    g = relaying(({"relay": first}, 370.0, -20.0), ({"relay": second}, 530.0, -20.0), *(({}, x, OUT) for x in xs))
    reach = 2 * R + BANDS[2]
    for relay, wanted in zip(g.state.squadrons, ({450.0, 300.0, 260.0}, {450.0})):
        near = {s.centre[0] for s in g.state.squadrons[2:] if math.dist(relay.centre, s.centre) < reach}
        assert near == wanted & set(xs)
    return g


@pytest.mark.parametrize("order", [(5, 4), (4, 5)])
def test_two_relays_of_1_bring_two_in_either_order(order):
    """Both reach uid 5, only the first reaches uid 4."""
    g = two_relays(1, 1, 300.0, 450.0)
    assert offered(g) == [2, 3, 4, 5]
    activate(g, order[0])
    assert offered(g) == [2, 3, order[1]]
    activate(g, order[1])
    assert offered(g) == [2, 3]


@pytest.mark.parametrize("order", list(itertools.permutations((4, 5, 6))))
def test_relays_of_2_and_1_bring_three_in_any_order(order):
    """The first reaches all three, the second only uid 4."""
    g = two_relays(2, 1, 450.0, 300.0, 260.0)
    for i, uid in enumerate(order):
        assert offered(g) == [2, 3, *sorted(order[i:])]
        activate(g, uid)
    assert offered(g) == [2, 3]


def test_no_more_are_relayed_than_fit_the_relays_that_reach_them():
    g = two_relays(1, 1, 300.0, 260.0, 450.0)
    activate(g, 4)
    assert offered(g) == [2, 3, 6]  # uid 5 could come only through the first, as uid 4 did
    g = two_relays(1, 1, 300.0, 260.0, 450.0)
    activate(g, 6)
    assert offered(g) == [2, 3, 4, 5]
    activate(g, 5)
    assert offered(g) == [2, 3]


@pytest.mark.parametrize("change", ["moved", "destroyed"])
def test_a_relay_that_is_gone_later_still_counts_for_those_it_reached(change):
    def gone(g, uid):
        relay = _squadron(g.state, uid)
        relay.destroyed, relay.centre = change == "destroyed", (850.0, 700.0)

    g = two_relays(1, 1, 300.0, 450.0, 260.0)
    activate(g, 5)  # both reach it
    gone(g, 3)
    assert 4 in offered(g) and 6 in offered(g)  # the second may have brought uid 5
    activate(g, 4)
    assert 6 not in offered(g)
    g = two_relays(1, 1, 300.0, 450.0, 260.0)
    activate(g, 4)
    gone(g, 2)
    assert 5 in offered(g) and 6 not in offered(g)  # it brings nobody any more, and the other has its place left


def test_a_relay_that_comes_near_later_does_not_count_for_those_activated_before():
    g = two_relays(1, 1, 300.0, 260.0)
    activate(g, 4)
    relay = _squadron(g.state, 3)
    relay.centre = (490.0, relay.centre[1])
    reach = 2 * R + BANDS[2]
    assert [math.dist(relay.centre, s.centre) < reach for s in g.state.squadrons[2:]] == [True, False]
    assert offered(g) == [2, 3]  # uid 4 came through the first


def test_a_new_command_has_all_relays_again():
    g = relaying(({"relay": 1}, 450.0, -1.0), ({}, 400.0, OUT), ({}, 450.0, OUT))
    activate(g, 3)
    assert offered(g) == [2]
    g.apply(NO_MORE)
    g.current()
    g.state.bindings[("points", "squadron")] = 1
    g.state.stack.append(SquadronCommand(0))
    assert offered(g) == [2, 4]


# ---- Strategic, and what may be asked of an observation ----

def test_strategic_asks_and_does_nothing():
    g = arena([(0, {"strategic": 1}, C), (1, {}, FAR)], PHASE)
    kinds = []
    while (asked := g.current()) is not None:
        kinds.append(asked.kind)
        g.apply(DONE if asked.kind == "squadron_action" else asked.options[0].payload)
    assert set(kinds) == {"activate_squadron", "squadron_action"}


def with_entry(g, name, **body):
    """Give the game another ``[keyword.<name>]`` than the ruleset's."""
    entries = {**g.ctx.ruleset.entries, f"keyword.{name}": compile_entry("keyword", name, body, None)}
    g.ctx = replace(g.ctx, ruleset=replace(g.ctx.ruleset, entries=entries))


def test_a_kind_that_rolls_a_keywords_value_counts_what_is_granted():
    g = arena([(0, {"snipe": 1}, C), (0, {"intel": 1}, around(3))])
    with_entry(g, "intel", standing={"grant": {"keyword": "snipe", "value": 2, "to": "friends_at_distance_1"}})
    assert squadron_attack_dice(g.state, g.ctx, _squadron(g.state, 2), "snipe", at_squadron=True) == ("blue",) * 3
    assert squadron_attack_dice(g.state, g.ctx, _squadron(g.state, 2), "snipe", at_squadron=False) == ()


BELBULLAB = "belbullab-22-starfighter-squadron"  # it has Screen


def test_screen_can_be_asked_of_an_observation_in_and_outside_an_attack():
    g = table_game(SHIPS, [(0, "x-wing-squadron", C), (1, BELBULLAB, around(0)), (1, "tie-fighter-squadron", around(1))],
                   ActivateSquadron(2, by_command=False))
    assert "screen" in dict(load_squadron_card(BELBULLAB).keywords)
    dodges = []
    answer(g, "squadron_action", ATTACK_IT)
    while g.current() is not None:
        for player in (0, 1):
            seen = observe(g, player)
            assert [keywords_of(seen, g.ctx, uid) for uid in (2, 3, 4)] == [
                keywords_of(g.state, g.ctx, uid) for uid in (2, 3, 4)]
            assert keyword_value(seen, g.ctx, 3, "dodge") == value(g, 3, "dodge") == (ATTACK in g.state.bindings)
            assert [engaged_with(seen, g.ctx, uid) for uid in (2, 3, 4)] == [(3, 4), (2,), (2,)]
        dodges.append(value(g, 3, "dodge"))
        if isinstance(g.current(), Chance):
            g.resolve_chance()
        else:
            g.apply(("squadron", 3) if g.current().kind == "attack_target" else DONE)
    assert {0, 1} == set(dodges)


def test_values_are_the_same_in_an_observation():
    g = arena([(0, {"bomber": 1}, C), (0, {"intel": 1}, around(3)), (1, {}, around(0))])
    for player in (0, 1):
        seen = observe(g, player)
        for uid in (2, 3, 4):
            assert keywords_of(seen, g.ctx, uid) == keywords_of(g.state, g.ctx, uid)
        assert checks.may(seen, g.ctx, _squadron(seen, 2), checks.COUNT_CRITICALS)
        assert not checks.may(seen, g.ctx, _squadron(seen, 4), checks.COUNT_CRITICALS)
