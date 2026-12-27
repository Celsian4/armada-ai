"""How the habits play squadrons: attacks with a squadron on a side, and the decisions about squadrons themselves."""

from __future__ import annotations

import math
import random
from dataclasses import replace

import pytest

from armada.bots.habits import habit_choice
from armada.bots.profiles import load_habits
from armada.engine.steps import Decision, Option
from armada.geometry.primitives import Pose
from armada.rules.blocks import BLOCK_CHOICE, CHOOSE_NONE
from armada.rules.windows import DONE
from tests.squadrons import die, in_attack, table_game

CFG = load_habits()
SHIPS = ((0, "cr90-corvette-a", Pose(100.0, 100.0, math.pi / 2)), (1, "cr90-corvette-a", Pose(800.0, 800.0, 0.0)))
C = (450.0, 450.0)
HIT, CRIT, ACCURACY = {"hit": 1}, {"crit": 1}, {"accuracy": 1}


def ask(g, d, cfg=CFG):
    """The habits' answer: one of the options, found without a random draw and without a change to the game."""
    rng = random.Random(0)
    before, history = rng.getstate(), len(g.state.history)
    answer = habit_choice(g, d, cfg, rng)
    assert answer in [o.payload for o in d.options]
    assert rng.getstate() == before and len(g.state.history) == history
    return answer


def decision(player, kind, prompt, *payloads, **context):
    return Decision(player, kind, prompt, tuple(Option(p, str(p)) for p in payloads), tuple(context.items()))


# ---- an attack with a squadron on a side ----

def fight(mine, theirs, *dice, ships=SHIPS, target=3, **changes):
    """Uid 2, a squadron of player 0, attacks ``target``: uid 3, a squadron of player 1, or ship 1."""
    g = table_game(ships, [(0, mine, C), (1, theirs, (C[0] + 60.0, C[1]))])
    rolled = [die(g, color, **icons) for color, icons in dice]
    return in_attack(g, 2, target, *rolled, zone="front" if target < 2 else None, **changes)


def tokens(g, uid, *names):
    unit = next(u for u in (*g.state.ships, *g.state.squadrons) if u.uid == uid)
    unit.tokens = [(name, "ready") for name in names]
    return decision(1, "spend_defense_token", "spend", *(("token", i) for i in range(len(names))), DONE)


@pytest.mark.parametrize("squadron, spent", [("y-wing-squadron", ("token", 0)), ("tie-fighter-squadron", DONE)])
def test_contain_is_spent_only_against_a_squadron_whose_criticals_count(squadron, spent):
    g = fight(squadron, "x-wing-squadron", ("black", {"hit": 1, "crit": 1}), target=1)
    assert ask(g, tokens(g, 1, "contain")) == spent


def test_a_ship_spends_tokens_against_a_squadron_as_against_a_ship():
    few, enough = CFG.brace_damage_threshold - 1, CFG.brace_damage_threshold
    for hits, spent in ((few, DONE), (enough, ("token", 0))):
        g = fight("y-wing-squadron", "x-wing-squadron", *[("blue", HIT)] * hits, target=1)
        assert ask(g, tokens(g, 1, "brace")) == spent


def test_a_squadron_spends_a_token_on_an_attack_that_would_destroy_it():
    g = fight("tie-fighter-squadron", "corran-horn", ("blue", HIT), ("blue", HIT))
    asked = tokens(g, 3, "brace")
    assert ask(g, asked) == DONE
    g.state.squadrons[1].hull = 2
    assert ask(g, asked) == ("token", 0)
    g = fight("tie-fighter-squadron", "corran-horn", ("blue", CRIT), ("blue", CRIT))  # no damage to a squadron
    g.state.squadrons[1].hull = 1
    assert ask(g, tokens(g, 3, "brace")) == DONE


def test_accuracy_locks_a_squadrons_token():
    g = fight("tie-fighter-squadron", "corran-horn", ("blue", ACCURACY))
    g.state.squadrons[1].tokens = [("evade", "ready"), ("brace", "ready")]
    assert ask(g, decision(0, "spend_accuracy", "spend", ("token", 0), ("token", 1), DONE)) == ("token", 1)


def test_evade_takes_the_die_that_hurts_most():
    crit_and_hits = ("blue", CRIT), ("blue", ACCURACY), ("blue", HIT)
    asked = decision(1, BLOCK_CHOICE, "attack_die", 0, 1, 2)
    assert ask(fight("tie-fighter-squadron", "x-wing-squadron", *crit_and_hits), asked) == 2
    assert ask(fight("y-wing-squadron", "x-wing-squadron", *crit_and_hits, target=1), asked) == 0  # the first of equals
    assert ask(fight("tie-fighter-squadron", "x-wing-squadron", *crit_and_hits, target=1), asked) == 2


def test_an_added_die_is_of_the_best_color_offered():
    g = fight("vulture-class-droid-fighter-squadron", "x-wing-squadron", ("blue", HIT), ("black", HIT))
    asked = decision(0, BLOCK_CHOICE, "color_in_pool", "blue", "black", CHOOSE_NONE, own=2)
    assert ask(g, asked) == "black"


def test_an_obstructed_attack_loses_its_weakest_die():
    g = fight("wat-tambor", "x-wing-squadron", to_roll=("blue", "black"))
    assert ask(g, decision(0, "remove_obstructed_die", "remove", ("die", "blue"), ("die", "black"))) == ("die", "blue")
