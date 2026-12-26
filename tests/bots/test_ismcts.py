from __future__ import annotations

import dataclasses
import itertools
import math
import random

import pytest

from armada.bots import ismcts
from armada.bots.ismcts import HIDDEN, _search_trees, pick, search, search_stats
from armada.bots.profiles import load_profile
from armada.bots.styles import styled_profile
from tests.bots.toy_games import (
    CoinGame,
    HiddenGuessGame,
    ImmediateEndGame,
    ManyOptionsGame,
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
    trap = search(lambda r: TrapGame(UNIT), 0, cfg(iterations=BUDGET, expansion="listed"), random.Random(0),
                  random_option, zero_eval, (0.0, 0.0))
    assert trap == {"a": 5, "b": 395}
    coin = search(lambda r: CoinGame(r.getrandbits(32), p_heads=0.5, unit=UNIT), 0,
                  cfg(iterations=BUDGET, expansion="listed"), random.Random(0), random_option,
                  zero_eval)  # aggression defaults to (0, 0)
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


# ---- the order in which options are first tried ----

OPTIONS = 50
FEW = 10  # iterations: far fewer than the options


def many(best=None):
    return lambda r: ManyOptionsGame(OPTIONS, best, UNIT)


def naming(k):
    """A playout policy that always names option ``k``."""
    return lambda g, d, rng: k


def few_stats(expansion, playout, best=None, seed=0):
    stats = search_stats(many(best), 0, cfg(iterations=FEW, expansion=expansion), random.Random(seed), playout,
                         zero_eval)
    visits, means = {k: n for k, (n, _) in stats.items()}, {k: m for k, (_, m) in stats.items()}
    return stats, pick(visits, 0, random.Random(0), means)


def test_policy_first_tries_the_policys_option_first_and_keeps_it_on_a_tie():
    k = OPTIONS - 1
    stats, chosen = few_stats("policy_first", naming(k))
    tried = [o for o, (n, _) in stats.items() if n]
    assert tried[0] == k and len(tried) == FEW
    assert all(stats[o] == (1, 0.0) for o in tried)
    assert chosen == k
    assert list(stats)[:FEW] == tried  # the untried ones follow, in the decision's order
    assert list(stats)[FEW:] == [o for o in range(OPTIONS) if o not in tried]
    assert all(stats[o] == (0, 0.0) for o in list(stats)[FEW:])


def test_policy_first_shuffles_the_rest_with_the_searchs_own_stream():
    def tried(seed):
        return [o for o, (n, _) in few_stats("policy_first", naming(3), seed=seed)[0].items() if n]

    assert tried(1) == tried(1) != tried(2)
    assert tried(1)[1:] != sorted(tried(1)[1:])


def test_a_tried_option_with_a_higher_mean_beats_the_policys():
    better = [o for o, (n, _) in few_stats("policy_first", naming(3))[0].items() if n][-1]  # the last one tried
    stats, chosen = few_stats("policy_first", naming(3), best=better)
    assert stats[better] == (1, 1.0) and stats[3] == (1, 0.0)
    assert chosen == better


def test_policy_is_asked_only_while_a_node_has_a_choice_of_unvisited_options():
    calls = []

    def spy(g, d, rng):
        calls.append(len(d.options))
        return d.options[-1].payload

    n = 3  # one decision per game, so every call is for expansion
    search(lambda r: ManyOptionsGame(n, unit=UNIT), 0, cfg(iterations=BUDGET, expansion="policy_first"),
           random.Random(0), spy, zero_eval)
    assert calls == [n] * (n - 1)  # the last unvisited option needs no asking
    calls.clear()
    search(lambda r: ManyOptionsGame(n, unit=UNIT), 0, cfg(iterations=BUDGET, expansion="listed"), random.Random(0),
           spy, zero_eval)
    assert calls == []


def test_policy_first_also_orders_nodes_below_the_root():
    # The first iteration tries go and grows player 1's reply node; the second tries the reply the policy names.
    _, trees = _search_trees(lambda r: TradeGame(decider=1, unit=UNIT), 0, cfg(iterations=2, expansion="policy_first"),
                             random.Random(0), lambda g, d, rng: d.options[-1].payload, zero_eval)
    reply = trees[1].edges[(0, "go")].child.edges
    assert {k: e.visits for k, e in reply.items()} == {(1, "trade"): 0, (1, "hold"): 1}


def _select_before(node, d, exploration, *_):
    """``_select`` as it was before the expansion setting."""
    edges = [node.edges.setdefault((d.player, o.payload), ismcts.Edge()) for o in d.options]
    for e in edges:
        e.available += 1
    for o, e in zip(d.options, edges, strict=True):
        if e.visits == 0:
            return o.payload, True
    best, best_score = None, -math.inf
    for o, e in zip(d.options, edges, strict=True):
        score = e.total / e.visits + exploration * math.sqrt(math.log(e.available) / e.visits)
        if score > best_score:
            best, best_score = o.payload, score
    return best, False


@pytest.mark.parametrize("make", [
    many(best=FEW), lambda r: TrapGame(UNIT), lambda r: CoinGame(r.getrandbits(32), 0.5, UNIT),
    lambda r: HiddenGuessGame(None, UNIT), lambda r: SwitchGame(r.random() < 1 / 2, UNIT),
    lambda r: ShrinkingOptionsGame(r.random() < 1 / 2, UNIT), lambda r: RoundsGame(3, UNIT),
])
@pytest.mark.parametrize("iterations", [FEW, BUDGET])
def test_listed_searches_exactly_as_before(make, iterations, monkeypatch):
    def run():
        rng = random.Random(0)
        visits, trees = _search_trees(make, 0, cfg(iterations=iterations, expansion="listed"), rng, random_option,
                                      zero_eval)
        return list(visits.items()), trees, rng.getstate()

    now = run()
    monkeypatch.setattr(ismcts, "_select", _select_before)
    assert now == run()


def test_search_stats_agrees_with_search():
    def run(f):
        return f(lambda r: CoinGame(r.getrandbits(32), 0.5, UNIT), 0, cfg(iterations=BUDGET), random.Random(0),
                 random_option, zero_eval)

    visits, stats = run(search), run(search_stats)
    assert list(visits) == ["bet", "safe"]  # the decision's order, whatever was tried first
    assert {k: n for k, (n, _) in stats.items()} == visits
    assert stats["safe"][1] == 0.0 and -1 <= stats["bet"][1] <= 1


def test_pick_breaks_ties_by_mean_then_order():
    visits = {"a": 3, "b": 3, "c": 3, "d": 1}
    assert pick(visits, 0, random.Random(0), {"a": 0.1, "b": 0.5, "c": 0.5, "d": 0.9}) == "b"
    assert pick(visits, 0, random.Random(0)) == "a"
    assert pick({"a": 0, "b": 0}, 0, random.Random(0), {"a": 0.0, "b": 0.0}) == "a"
