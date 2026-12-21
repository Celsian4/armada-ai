"""Bots play whole games with the damage card effects on, and the records replay to the same result."""

from __future__ import annotations

import pytest

from armada.bots.habits import CONFIGURED_BLOCK_RULES
from armada.bots.seats import habit_seat
from armada.engine.records import replay
from armada.rules.blocks import BLOCK_CHOICE
from armada.rulesets.loader import list_features
from armada.seats.registry import make_seat
from armada.seats.runner import DEFAULT_RULESET, play

# Seeds whose games reach a damage card's choice (checked below, so a change that stops reaching one fails here).
SEEDS = (2, 3)
# The block choices damage cards ask (Comm Noise, Projector Misaligned's tie, ...): the rules the
# habit bot reads its damage card thresholds for.
DAMAGE_CARD_PROMPTS = frozenset(CONFIGURED_BLOCK_RULES)


class _Spy:
    """A seat that notes each damage card choice it is asked, then answers as ``inner``."""

    def __init__(self, inner, seen: list[str]):
        self.inner, self.seen = inner, seen

    def begin_game(self, ctx, player):
        if hasattr(self.inner, "begin_game"):
            self.inner.begin_game(ctx, player)

    def choose(self, observation, decision):
        if decision.kind == BLOCK_CHOICE and decision.prompt in DAMAGE_CARD_PROMPTS:
            self.seen.append(decision.prompt)
        return self.inner.choose(observation, decision)


@pytest.fixture(scope="module")
def games():
    out = {}
    for seed in SEEDS:
        seen: list[str] = []
        seats = [_Spy(make_seat("beginner", seed, 0), seen), _Spy(habit_seat(seed=seed, player=1), seen)]
        out[seed] = (play(DEFAULT_RULESET, "core_learn", seats, seed, features={"damage_effects": True}), seen)
    return out


def test_a_feature_named_damage_effects_is_on_here():
    assert any(f.name == "damage_effects" for f in list_features(DEFAULT_RULESET))


@pytest.mark.parametrize("seed", SEEDS)
def test_beginner_vs_habit_with_damage_effects_finishes_and_replays(games, seed):
    record, _ = games[seed]
    assert record.result.winner in (0, 1)
    assert dict(record.features)["damage_effects"] is True
    game = replay(record)
    assert game.current() is None
    assert game.result() == record.result


def test_the_games_reach_a_damage_card_choice(games):
    reached = {p for _, seen in games.values() for p in seen}
    assert reached, "no game asked a damage card's choice: pick seeds that do"
    assert reached <= DAMAGE_CARD_PROMPTS
