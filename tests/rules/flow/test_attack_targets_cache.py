"""The attack options cache: ``targets`` answers from it exactly what it would work out afresh (AI foundations spec
5.4). Each state change below is made in place on a state whose answer is already cached, then compared with the
answer of the uncached function."""

from __future__ import annotations

import math
from dataclasses import replace
from types import MappingProxyType

import pytest

from armada.bots.seats import HabitSeat
from armada.data.config import load_measurements, load_obstacles
from armada.geometry.primitives import Pose
from armada.geometry.shapes import Obstacle
from armada.rules.flow import attack_targets
from armada.rules.flow.attack_targets import clear_attack_targets_cache, targets
from armada.seats.runner import play
from tests.rules.flow.test_attack import CR90, UP, VICTORY, X, Y, facing, gap, place, start
from tests.rules.flow.test_phases import BASE, _find

LIMIT = 64  # entries, for tests that need the cache on whatever performance.toml says


@pytest.fixture(autouse=True)
def cache(monkeypatch):
    """The cache, empty and switched on; emptied again afterwards."""
    monkeypatch.setattr(attack_targets, "_targets_cache_limit", LIMIT)
    clear_attack_targets_cache()
    yield attack_targets._TARGETS_CACHE
    clear_attack_targets_cache()


@pytest.fixture
def worked_out(monkeypatch):
    """The (uid, zone) of each call that reached the uncached function."""
    calls, real = [], attack_targets._targets_uncached

    def spy(g, ctx, uid, zone):
        calls.append((uid, zone))
        return real(g, ctx, uid, zone)
    monkeypatch.setattr(attack_targets, "_targets_uncached", spy)
    return calls


def at(band="long"):
    """A Victory (uid 0) facing a CR90 (uid 1) at ``band``."""
    return start(facing(VICTORY, CR90, band))


def ask(g, uid=0, zone="front", ctx=None):
    """What ``targets`` says, checked against the uncached answer."""
    ctx = ctx or g.ctx
    found = targets(g.state, ctx, uid, zone)
    assert found == attack_targets._targets_uncached(g.state, ctx, uid, zone)
    return found


def test_cache_hit_returns_equal_result(worked_out):
    g = at()
    first = targets(g.state, g.ctx, 0, "front")
    assert first
    assert targets(g.state, g.ctx, 0, "front") == first
    assert targets(g.clone().state, g.ctx, 0, "front") == first  # a clone is the same position
    assert worked_out == [(0, "front")]


def test_empty_answers_are_cached(worked_out):
    g = at()
    assert targets(g.state, g.ctx, 0, "rear") == targets(g.state, g.ctx, 0, "rear") == ()
    assert worked_out == [(0, "rear")]


def test_attacker_and_zone_are_in_the_key():
    g = at("close")
    assert {t.defender for t in ask(g, 0)} == {1}
    assert {t.defender for t in ask(g, 1)} == {0}
    assert ask(g, 0, "rear") == ()


def test_moving_a_ship_changes_the_answer():
    """Every move here keeps the signs of the pose, which the key holds apart from the pose itself."""
    g = at()
    assert ask(g)
    target = _find(g.state, 1)
    here = target.pose
    target.pose = here._replace(y=here.y + 2 * gap(VICTORY, CR90, "long"))  # out of range
    assert ask(g) == ()
    target.pose = here
    assert ask(g)
    attacker = _find(g.state, 0)
    attacker.pose = attacker.pose._replace(heading=attacker.pose.heading + math.pi)  # now facing away
    assert ask(g) == ()


def test_destroying_the_target_changes_the_answer():
    g = at()
    assert ask(g)
    _find(g.state, 1).destroyed = True
    assert ask(g) == ()


def test_a_faceup_card_changes_the_answer():
    g = at()
    found = ask(g)
    assert found and {t.range for t in found} == {"long"}
    ship = _find(g.state, 0)
    ship.faceup.append("depowered_armament")
    assert ask(g) == ()
    ship.faceup.pop()
    assert ask(g) == found


def test_changing_sides_changes_the_answer():
    g = at()
    assert ask(g)
    _find(g.state, 1).owner = _find(g.state, 0).owner
    assert ask(g) == ()


def test_another_card_changes_the_answer():
    aside = place(VICTORY, 2 * X, Y, UP)  # a friendly ship that puts the Victory's card in the game
    g = start(facing(CR90, CR90, "long", extra0=(aside,)))
    target = _find(g.state, 2)
    while ask(g):  # step the target just out of the CR90's range
        target.pose = target.pose._replace(y=target.pose.y + 1.0)
    _find(g.state, 0).card_id = VICTORY  # its longer base reaches farther from the same place
    assert ask(g)


def test_obstacles_change_the_answer():
    g = at()
    assert not any(t.obstructed for t in ask(g))
    spec = next(iter(load_obstacles().values()))
    middle = Pose(X, Y + gap(VICTORY, CR90, "long") / 2, 0.0)
    g.state.obstacles = (Obstacle.place(spec, middle),)
    assert any(t.obstructed for t in ask(g))


def test_the_context_is_in_the_key():
    """Another ruleset, card table, shape table or set of measurements never gets this context's answer."""
    g = at()
    assert ask(g)
    ctx = g.ctx
    card = ctx.cards[VICTORY]
    unarmed = replace(card, battery={zone: (0, 0, 0) for zone in card.battery})
    assert ask(g, ctx=replace(ctx, cards=MappingProxyType({**ctx.cards, VICTORY: unarmed}))) == ()
    m = load_measurements()
    short = replace(m, ruler=replace(m.ruler, close_mm=1.0, medium_mm=2.0, long_mm=3.0))
    assert ask(g, ctx=replace(ctx, measurements=short)) == ()
    rear_only = replace(ctx.ruleset, rules=replace(ctx.ruleset.rules, hull_zones=("rear",)))
    assert "front" not in {t.zone for t in ask(g, ctx=replace(ctx, ruleset=rear_only))}
    big = ctx.shapes[VICTORY]
    swapped = MappingProxyType({**ctx.shapes, CR90: big})
    before = len(attack_targets._TARGETS_CACHE)
    ask(g, ctx=replace(ctx, shapes=swapped))
    assert len(attack_targets._TARGETS_CACHE) == before + 1


def test_least_recently_used_entry_goes_first(monkeypatch, worked_out):
    monkeypatch.setattr(attack_targets, "_targets_cache_limit", 2)
    g = at()
    for zone in ("front", "left", "front", "right"):  # front is used again, so left makes room for right
        targets(g.state, g.ctx, 0, zone)
    assert len(attack_targets._TARGETS_CACHE) == 2
    worked_out.clear()
    for zone in ("front", "right", "left"):
        targets(g.state, g.ctx, 0, zone)
    assert worked_out == [(0, "left")]


def test_zero_entries_disables(monkeypatch, worked_out):
    monkeypatch.setattr(attack_targets, "_targets_cache_limit", 0)
    g = at()
    assert targets(g.state, g.ctx, 0, "front") == targets(g.state, g.ctx, 0, "front") != ()
    assert worked_out == [(0, "front")] * 2
    assert len(attack_targets._TARGETS_CACHE) == 0


@pytest.mark.parametrize("seed", range(2))
def test_records_identical_with_and_without_cache(monkeypatch, seed):
    def record(limit):
        monkeypatch.setattr(attack_targets, "_targets_cache_limit", limit)
        clear_attack_targets_cache()
        return play(BASE, "core_learn", [HabitSeat(seed), HabitSeat(seed + 100)], seed)

    cached = record(-1)  # -1: load the size from performance.toml
    assert len(attack_targets._TARGETS_CACHE) > 0
    assert record(0) == cached
    assert len(attack_targets._TARGETS_CACHE) == 0
