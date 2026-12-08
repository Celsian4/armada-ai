"""Bots play whole games with the damage card effects on, and the records replay to the same result."""

from __future__ import annotations

import pytest

from armada.bots.seats import habit_seat
from armada.engine.records import replay
from armada.rulesets.loader import list_features
from armada.seats.registry import make_seat
from armada.seats.runner import DEFAULT_RULESET, play


def test_a_feature_named_damage_effects_is_on_here():
    assert any(f.name == "damage_effects" for f in list_features(DEFAULT_RULESET))


@pytest.mark.parametrize("seed", (0, 1))
def test_beginner_vs_habit_with_damage_effects_finishes_and_replays(seed):
    seats = [make_seat("beginner", seed, 0), habit_seat(seed=seed, player=1)]
    record = play(DEFAULT_RULESET, "core_learn", seats, seed, features={"damage_effects": True})
    assert record.result.winner in (0, 1)
    assert dict(record.features)["damage_effects"] is True
    game = replay(record)
    assert game.current() is None
    assert game.result() == record.result
