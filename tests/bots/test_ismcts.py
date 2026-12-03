from __future__ import annotations

import dataclasses
import itertools
import math
import random

import pytest

from armada.bots.ismcts import HIDDEN, _search_trees, pick, search
from armada.bots.profiles import load_profile
from armada.bots.styles import styled_profile
from tests.bots.toy_games import (
    CoinGame,
    HiddenGuessGame,
    ImmediateEndGame,
    RoundsGame,
    ShrinkingOptionsGame,
    SwitchGame,
    TradeGame,
    TrapGame,
)

BUDGET = 400  # the tests' own search budget: enough for the toy games to settle
BASE = load_profile("beginner").search
UNIT = BASE.reward_scale  # toy scores in reward_scale units keep rewards in -1..1


def cfg(**changes):
    return dataclasses.replace(BASE, **changes)


def first_option(g, d, rng):
    return d.options[0].payload


def random_option(g, d, rng):
    return rng.choice(d.options).payload


def zero_eval(g, p):
    return (0.0, 0.0)


def style_aggression(style):
    return styled_profile("beginner", style).search.aggression


def test_finds_safe_move_against_reply():
    v = search(lambda r: TrapGame(UNIT), 0, cfg(iterations=BUDGET, temperature=0), random.Random(0), first_option,
               zero_eval)
    assert list(v) == ["a", "b"]
    assert sum(v.values()) == BUDGET
    assert pick(v, 0, random.Random(0)) == "b"


def test_hidden_opponent_choice_not_peeked():
    v, trees = _search_trees(lambda r: HiddenGuessGame(secret=r.choice(["h0", "h1"]), unit=UNIT), 0,
                            cfg(iterations=BUDGET), random.Random(0), random_option, zero_eval)
    assert list(v) == ["g0", "g1"]
    # Every determinization shares the one root node, so no guess can follow the secret: each iteration's reward is a
    # fair +-1 coin whatever the search picks, and the pooled root value is a mean of BUDGET such coins (standard
    # deviation 1/sqrt(BUDGET) = 0.05). A search that peeked would match the secret and score near +1. A quarter (five
    # standard deviations) separates the two robustly. Visit shares are no test: UCB at the profile's exploration
    # settles on one of two equal arms (most seeds give splits far beyond any fixed tolerance).
    # This pooled value is only a sanity check; the real no-peek guard is the structural HIDDEN-key test below.
    root = trees[0].edges.values()
    assert sum(e.visits for e in root) == BUDGET
    assert abs(sum(e.total for e in root) / BUDGET) <= 1 / 4


def test_hidden_pick_inside_tree_is_keyed_as_hidden():
    v, trees = _search_trees(lambda r: HiddenGuessGame(secret=None, unit=UNIT), 0, cfg(iterations=BUDGET),
                            random.Random(0), random_option, zero_eval)
    assert v == {"open": BUDGET}
    after_open = trees[0].edges[(0, "open")].child
    assert set(after_open.edges) == {(1, HIDDEN)}  # player 0's tree never sees h0/h1
    guess = after_open.edges[(1, HIDDEN)].child
    assert set(guess.edges) == {(0, "g0"), (0, "g1")}
    depth = len(HiddenGuessGame(secret=None).script)  # early iterations grow the path, one node per tree each
    assert BUDGET - depth <= sum(e.visits for e in guess.edges.values()) < BUDGET
    # player 1 sees its own pick, and sees player 0's (visible) moves
    p1_pick = trees[1].edges[(0, "open")].child
    assert set(p1_pick.edges) == {(1, "h0"), (1, "h1")}


def test_edges_keyed_by_decider_when_payloads_overlap():
    v, trees = _search_trees(lambda r: SwitchGame(r.random() < 1 / 2, UNIT), 0, cfg(iterations=BUDGET),
                             random.Random(0), first_option, zero_eval)
    assert v == {"go": BUDGET}
    node = trees[0].edges[(0, "go")].child
    own = {k: e for k, e in node.edges.items() if k[0] == 0}
    theirs = {k: e for k, e in node.edges.items() if k[0] == 1}
    assert set(own) == {(0, i) for i in range(3)} and set(theirs) == {(1, i) for i in range(3)}
    for e in own.values():
        assert 0 < e.visits <= e.available  # the opponent's equal payloads never land on player 0's own edges
    for e in theirs.values():
        assert e.available == 0 and e.visits > 0  # followed, never selected from, in player 0's tree
    children = [e.child for e in node.edges.values()]
    assert len({id(c) for c in children}) == len(children)  # no subtree is shared between the two deciders
    # player 0 learns its own best pick (2) and that the opponent's 2 is the worst for it
    assert max(own, key=lambda k: own[k].visits) == (0, 2)
    assert theirs[(1, 2)].total / theirs[(1, 2)].visits < 0


def test_option_illegal_in_this_determinization_never_applied():
    flags = itertools.cycle([False, True])  # first determinization lacks c
    v = search(lambda r: ShrinkingOptionsGame(next(flags), UNIT), 0, cfg(iterations=BUDGET, temperature=0),
               random.Random(0), first_option, zero_eval)  # ShrinkingOptionsGame raises on an illegal apply
    assert list(v) == ["a", "b", "c"]
    assert sum(v.values()) == BUDGET
    assert pick(v, 0, random.Random(0)) == "c"  # availability counts keep c from being punished for its absences


def test_immediate_end_game_no_error():
    v = search(lambda r: ImmediateEndGame(UNIT), 0, cfg(iterations=BUDGET), random.Random(0), first_option, zero_eval)
    assert list(v) == ["p", "q"]
    assert sum(v.values()) == BUDGET


def test_chance_resolved_with_game_rng():
    def coin(p_heads):
        return search(lambda r: CoinGame(r.getrandbits(32), p_heads, UNIT), 0, cfg(iterations=BUDGET), random.Random(0),
                      first_option, zero_eval)

    good, bad = coin(0.9), coin(0.1)
    assert pick(good, 0, random.Random(0)) == "bet"
    assert pick(bad, 0, random.Random(0)) == "safe"


def test_same_seed_same_visits():
    def run(seed):
        return search(lambda r: CoinGame(r.getrandbits(32), p_heads=0.5, unit=UNIT), 0, cfg(iterations=BUDGET),
                      random.Random(seed), random_option, zero_eval)

    assert run(3) == run(3)


def test_round_end_cutoff_uses_evaluator():
    calls = []

    def counting_eval(g, p):
        calls.append(g.round())
        return (0.0, 0.0)

    search(lambda r: RoundsGame(rounds=3, unit=UNIT), 0, cfg(iterations=BUDGET, cutoff="round_end"), random.Random(0),
           first_option, counting_eval)
    assert calls == [1] * BUDGET  # stops as soon as the root round is over
    calls.clear()
    search(lambda r: RoundsGame(rounds=3, unit=UNIT), 0, cfg(iterations=BUDGET, cutoff="game_end"), random.Random(0),
           first_option, counting_eval)
    assert calls == []  # every iteration reaches the end of the game and uses the scores


def test_evaluator_reward_signs():
    def favours_a(g, p):  # player 0 is up a unit after "a"
        gain = UNIT if g.moves[0] == "a" else -UNIT
        return (gain if p == 0 else -gain, UNIT)

    v = search(lambda r: RoundsGame(rounds=3, unit=UNIT), 0, cfg(iterations=BUDGET, temperature=0), random.Random(0),
               first_option, favours_a)
    assert pick(v, 0, random.Random(0)) == "a"


def test_zero_aggression_matches_old_rewards():
    # Visits recorded from the search before per-player rewards (zero-sum, the opponent's tree negated): with
    # aggression (0, 0) both trees must get exactly the old rewards, so the same seed gives the same visits.
    trap = search(lambda r: TrapGame(UNIT), 0, cfg(iterations=BUDGET), random.Random(0), random_option, zero_eval,
                  (0.0, 0.0))
    assert trap == {"a": 5, "b": 395}
    coin = search(lambda r: CoinGame(r.getrandbits(32), p_heads=0.5, unit=UNIT), 0, cfg(iterations=BUDGET),
                  random.Random(0), random_option, zero_eval)  # aggression defaults to (0, 0)
    assert coin == {"bet": 112, "safe": 288}


@pytest.mark.parametrize(("style", "choice"), [("hyperaggressive", "trade"), ("aggressive", "trade"),
                                               ("passive", "hold"), ("hyperpassive", "hold")])
def test_aggression_decides_an_even_trade(style, choice):
    a = style_aggression(style)
    v = search(lambda r: TradeGame(unit=UNIT), 0, cfg(iterations=BUDGET), random.Random(0), first_option, zero_eval,
               (a, 0.0))
    assert pick(v, 0, random.Random(0)) == choice


def test_neutral_indifferent_to_an_even_trade():
    v = search(lambda r: TradeGame(unit=UNIT), 0, cfg(iterations=BUDGET), random.Random(0), first_option, zero_eval,
               (style_aggression("neutral"), 0.0))
    assert all(n > 0 for n in v.values())


@pytest.mark.parametrize(("style", "choice"), [("hyperaggressive", "trade"), ("hyperpassive", "hold")])
def test_opponent_tree_uses_its_own_aggression(style, choice):
    _, trees = _search_trees(lambda r: TradeGame(decider=1, unit=UNIT), 0, cfg(iterations=BUDGET), random.Random(0),
                             first_option, zero_eval, (0.0, style_aggression(style)))
    reply = trees[1].edges[(0, "go")].child.edges
    assert max(("trade", "hold"), key=lambda k: reply[(1, k)].visits) == choice


def _edges(node):
    for e in node.edges.values():
        yield e
        if e.child is not None:
            yield from _edges(e.child)


@pytest.mark.parametrize("style", ["hyperaggressive", "hyperpassive"])
def test_hyper_aggression_rewards_finite(style):  # Review Focus 3
    a = style_aggression(style)
    games = [(lambda r: TrapGame(UNIT), zero_eval), (lambda r: TradeGame(decider=1, unit=UNIT), zero_eval),
             (lambda r: RoundsGame(rounds=3, unit=UNIT), lambda g, p: (0.0, 2 * UNIT))]  # the last ends at a cut-off
    for make, evaluate in games:
        v, trees = _search_trees(make, 0, cfg(iterations=BUDGET, cutoff="round_end"), random.Random(0),
                                 random_option, evaluate, (a, a))
        assert sum(v.values()) == BUDGET
        assert pick(v, 0, random.Random(0)) in v
        assert all(math.isfinite(e.total) for t in trees for e in _edges(t))


def test_time_cap_stops_early_after_one_iteration():
    v = search(lambda r: TrapGame(UNIT), 0, cfg(iterations=BUDGET, time_cap_s=1e-9), random.Random(0), first_option,
               zero_eval)
    assert sum(v.values()) == 1


def test_root_must_be_players_decision():
    with pytest.raises(ValueError, match="root"):
        search(lambda r: TrapGame(UNIT), 1, cfg(iterations=BUDGET), random.Random(0), first_option, zero_eval)
    over = ImmediateEndGame(UNIT)
    over.apply("p")
    with pytest.raises(ValueError, match="root"):
        search(lambda r: over.clone(), 0, cfg(iterations=BUDGET), random.Random(0), first_option, zero_eval)


def test_pick_temperature_zero_is_argmax_first_on_ties():
    assert pick({"a": 1, "b": 3, "c": 3}, 0, random.Random(0)) == "b"
    assert pick({"a": 0, "b": 0}, 0, random.Random(0)) == "a"
    assert pick({"a": 0, "b": 0}, BASE.temperature, random.Random(0)) == "a"


def test_pick_samples_proportionally():
    rng = random.Random(0)
    draws = [pick({"a": 3, "b": 1}, 1, rng) for _ in range(2000)]
    assert abs(draws.count("a") / len(draws) - 0.75) <= 0.05


def test_pick_low_temperature_does_not_overflow():
    assert pick({"a": BUDGET, "b": BUDGET - 1}, 1e-3, random.Random(0)) in ("a", "b")


# ---- option order ----

class ManyOptionsGame:
    """One decision for player 0 among ``payloads``; option ``i`` scores ``rewards[i]`` (in reward_scale units)."""

    def __init__(self, payloads, rewards):
        self.payloads, self.rewards, self.moves = tuple(payloads), dict(zip(payloads, rewards, strict=True)), []

    def clone(self):
        c = object.__new__(type(self))
        c.__dict__ = {k: list(v) if isinstance(v, list) else v for k, v in self.__dict__.items()}
        return c

    def pending(self):
        from armada.engine.steps import Decision, Option
        if self.moves:
            return None
        return Decision(0, "many", "many", tuple(Option(p, p) for p in self.payloads))

    def apply(self, payload):
        self.moves.append(payload)

    def resolve_chance(self):
        raise AssertionError("no chance here")

    def round(self):
        return 0

    def scores(self):
        return (self.rewards[self.moves[0]] * UNIT, 0.0)


OPTIONS = tuple(f"o{i}" for i in range(10))


def _many(order, iterations, rewards=None):
    rewards = rewards or [0.0] * len(OPTIONS)
    return search(lambda r: ManyOptionsGame(OPTIONS, rewards), 0, cfg(iterations=iterations, temperature=0),
                  random.Random(0), first_option, zero_eval, order=order)


def test_order_none_is_bit_identical():
    explicit = search(lambda r: TrapGame(UNIT), 0, cfg(iterations=BUDGET), random.Random(0), first_option,
                      zero_eval, order=None)
    default = search(lambda r: TrapGame(UNIT), 0, cfg(iterations=BUDGET), random.Random(0), first_option,
                     zero_eval)
    assert explicit == default
    assert list(default) == ["a", "b"]
    assert _many(None, 3) == dict.fromkeys(OPTIONS, 0) | {"o0": 1, "o1": 1, "o2": 1}


def test_expansion_follows_order_with_few_iterations():
    iterations = 3
    v = _many(lambda g, d: [o.payload for o in reversed(d.options)], iterations)
    assert list(v) == list(reversed(OPTIONS))
    assert [k for k, n in v.items() if n] == list(reversed(OPTIONS))[:iterations]
    assert pick(v, 0, random.Random(0)) == OPTIONS[-1]


def test_order_with_unknown_and_missing_payloads():
    half = list(OPTIONS[len(OPTIONS) // 2:])[::-1]
    v = _many(lambda g, d: ["foreign", *half], len(OPTIONS))
    assert set(v) == set(OPTIONS)
    assert all(n == 1 for n in v.values())
    assert list(v)[:len(half)] == half
    assert list(v)[len(half):] == list(OPTIONS[:len(OPTIONS) // 2])


def test_order_does_not_override_visits():
    winner = OPTIONS[0]
    rewards = [1.0] + [0.0] * (len(OPTIONS) - 1)
    v = _many(lambda g, d: [o.payload for o in reversed(d.options)], BUDGET, rewards)
    assert pick(v, 0, random.Random(0)) == winner


def test_node_asks_the_order_once():
    calls = []

    def order(g, d):
        calls.append(d.kind)
        return [o.payload for o in reversed(d.options)]

    _many(order, len(OPTIONS) * 2)
    assert len(calls) == 1
