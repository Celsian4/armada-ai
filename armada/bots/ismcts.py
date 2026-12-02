"""Multiple-observer information-set MCTS (spec 5.3), over any ``SearchGame``.

Each player has a tree keyed by what that player saw: ``(decider, payload)`` for every decision it could see,
``(decider, HIDDEN)`` for an opponent decision hidden from it. Keying by decider keeps one player's options apart
from the other's equal payloads when a hidden choice changes who decides under the same path. All trees descend in
step; the deciding player's tree picks the option by UCB1 with availability counts, so the same node serves every
determinization. Chance is resolved by the game itself and is not a tree level (open loop). Every budget
and constant comes from the ``SearchConfig``.

Each tree is backed up with its owner's own reward (spec 3 of the play styles design), so the search is not zero-sum
unless both aggressions are 0.
"""

from __future__ import annotations

import math
import random
import time
from collections.abc import Callable, Hashable
from dataclasses import dataclass, field

from armada.bots.profiles import SearchConfig
from armada.bots.search_game import SearchGame
from armada.engine.steps import Decision


class _Hidden:
    """The placeholder payload of a decision hidden from a tree's owner; equal to nothing but itself."""

    def __repr__(self) -> str:
        return "<hidden>"


HIDDEN = _Hidden()

Playout = Callable[[SearchGame, Decision, random.Random], Hashable]
Evaluate = Callable[[SearchGame, int], tuple[float, float]]


@dataclass
class Edge:
    visits: int = 0
    total: float = 0.0  # sum of the tree owner's rewards
    available: int = 0  # times the option was legal when its node was visited for the owner's decision
    child: Node | None = None


@dataclass
class Node:
    edges: dict[Hashable, Edge] = field(default_factory=dict)


def _select(node: Node, d: Decision, exploration: float) -> tuple[Hashable, bool]:
    """Count availability for every legal option; return the first unvisited option (expansion) or the UCB best."""
    edges = [node.edges.setdefault((d.player, o.payload), Edge()) for o in d.options]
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


def _reward(diff: float, total: float, aggression: float) -> float:
    """A tree owner's unscaled reward from its own score difference and the overall total.

    The total is added only for a nonzero aggression, so aggression 0 gives exactly the difference, as the zero-sum
    search did (adding ``0.0 * total`` could turn a -0.0 difference into 0.0, or a nan from an infinite total).
    """
    return diff + aggression * total if aggression else diff


def _iterate(g: SearchGame, trees: list[Node], cfg: SearchConfig, rng: random.Random, playout: Playout,
             evaluate: Evaluate, player: int, aggression: tuple[float, float]) -> None:
    root_round = g.round()
    cursors: list[Node | None] = list(trees)
    paths: list[list[Edge]] = [[], []]
    grown = [False, False]  # each tree gains at most one node per iteration
    selecting = True
    while (d := g.pending()) is not None:
        if cfg.cutoff == "round_end" and g.round() > root_round:
            break
        if not isinstance(d, Decision):
            g.resolve_chance()
            continue
        q = d.player
        if selecting and cursors[q] is None:
            selecting = False  # the decider's tree has run out: play out from here
        if not selecting:
            g.apply(playout(g, d, rng))
            continue
        payload, expanded = _select(cursors[q], d, cfg.exploration)
        g.apply(payload)
        for p in (0, 1):
            if cursors[p] is None:
                continue
            key = (q, payload if p == q or not d.hidden_from_opponent else HIDDEN)
            edge = cursors[p].edges.setdefault(key, Edge())
            paths[p].append(edge)
            if edge.child is None:
                if grown[p]:
                    cursors[p] = None
                    continue
                edge.child = Node()
                grown[p] = True
            cursors[p] = edge.child
        if expanded:
            selecting = False
    if g.pending() is None:
        s = g.scores()
        diff, total = s[player] - s[1 - player], s[0] + s[1]
    else:
        diff, total = evaluate(g, player)
    for p in (0, 1):
        r = _reward(diff if p == player else -diff, total, aggression[p]) / cfg.reward_scale
        for edge in paths[p]:
            edge.visits += 1
            edge.total += r


def _search_trees(root_games: Callable[[random.Random], SearchGame], player: int, cfg: SearchConfig,
                 rng: random.Random, playout: Playout, evaluate: Evaluate,
                 aggression: tuple[float, float] = (0.0, 0.0)) -> tuple[dict[Hashable, int], list[Node]]:
    """``search``, also returning both players' trees (for tests)."""
    trees = [Node(), Node()]
    order: dict[Hashable, None] = {}  # root options in first-seen canonical order
    start = time.perf_counter()
    for i in range(cfg.iterations):
        if cfg.time_cap_s is not None and i > 0 and time.perf_counter() - start > cfg.time_cap_s:
            break
        g = root_games(rng)
        d = g.pending()
        if not isinstance(d, Decision) or d.player != player:
            raise ValueError(f"root determinization is not a decision for player {player}: {d!r}")
        for o in d.options:
            order.setdefault(o.payload)
        _iterate(g, trees, cfg, rng, playout, evaluate, player, aggression)
    root = trees[player].edges
    return {k: root[(player, k)].visits if (player, k) in root else 0 for k in order}, trees


def search(root_games: Callable[[random.Random], SearchGame], player: int, cfg: SearchConfig, rng: random.Random,
           playout: Playout, evaluate: Evaluate, aggression: tuple[float, float] = (0.0, 0.0)) -> dict[Hashable, int]:
    """Run up to ``cfg.iterations`` iterations (fewer if ``cfg.time_cap_s`` runs out) and return the visit count of
    every root option, in the root decision's option order.

    ``root_games(rng)`` returns a fresh determinized game whose pending decision is the root decision for ``player``.
    ``playout`` answers decisions past the tree; ``evaluate(g, p)`` estimates, at a cut-off, p's earned-score
    difference and both players' earned total (once the game is over the final scores are used instead). Tree q's
    reward is its own difference plus ``aggression[q]`` (in -1..1) times the total; (0, 0) is the zero-sum search.
    """
    return _search_trees(root_games, player, cfg, rng, playout, evaluate, aggression)[0]


def pick(visits: dict[Hashable, int], temperature: float, rng: random.Random) -> Hashable:
    """The most-visited option (first on ties) at temperature 0, else one drawn with weight visits ** (1/temperature).
    All-zero visits pick the first option."""
    options = list(visits)
    most = max(visits.values())
    if most == 0 or temperature == 0:
        return next(k for k in options if visits[k] == most)
    weights = [(visits[k] / most) ** (1 / temperature) for k in options]  # scaled by the max so it cannot overflow
    x = rng.random() * sum(weights)
    for k, w in zip(options, weights, strict=True):
        x -= w
        if x < 0:
            return k
    return [k for k, w in zip(options, weights, strict=True) if w > 0][-1]  # rounding left x just short of the end
