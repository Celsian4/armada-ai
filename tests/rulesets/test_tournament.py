"""The tournament-2025 overlay: per-player damage decks, margin-of-victory table, fleet-wipe floor."""

import dataclasses
import random
from collections import Counter
from types import MappingProxyType

import pytest

from armada.data.cards import load_ship_card
from armada.data.config import PlayArea, load_measurements
from armada.engine.observation import determinize
from armada.engine.setup import new_game
from armada.engine.steps import Chance
from armada.rules.compiler import load_ruleset
from armada.geometry.primitives import Pose
from armada.rules.flow.end import OVER, GameResult, check_fleets, result
from armada.rulesets.loader import load_raw_ruleset
from armada.scenarios.scenario import load_scenario
from armada.seats.random_seat import RandomSeat
from armada.seats.runner import play
from tests.rules.flow.test_maneuver import UP, X, place, start, steer, to_maneuver
from tests.rules.flow.test_phases import _find

BASE, TOURNAMENT = "amg-1.6.0", "tournament-2025"
SCENARIO = "core_learn"


def _game(ruleset):
    return new_game(ruleset, load_scenario(SCENARIO), 3)


def _destroy(g, owner, uids=None):
    for s in g.state.ships:
        if s.owner == owner and (uids is None or s.uid in uids):
            s.destroyed = True


def _two_ship_game(ruleset):
    """Two ships a side (only three cards have geometry): player 0 has a Victory and a Nebulon, player 1 two CR90s."""
    sc = load_scenario(SCENARIO)
    template = sc.fleets[0][0]
    names = (("victory-ii-class-star-destroyer", "nebulon-b-escort-frigate"), ("cr90-corvette-a", "cr90-corvette-a"))
    fleets = tuple(tuple(dataclasses.replace(template, card_id=c) for c in pair) for pair in names)
    return new_game(ruleset, dataclasses.replace(sc, fleets=fleets), 3)


def test_overlay_loads_and_hash_differs():
    base, tour = load_raw_ruleset(BASE), load_raw_ruleset(TOURNAMENT)
    assert tour.id == TOURNAMENT and tour.chain == (BASE, TOURNAMENT)
    assert tour.content_hash != base.content_hash
    assert tour.flow == base.flow and tour.rules == base.rules
    assert load_ruleset(TOURNAMENT).raw.content_hash == tour.content_hash


def test_per_player_decks():
    assert load_ruleset(BASE).deck.shared
    compiled = load_ruleset(TOURNAMENT)
    assert not compiled.deck.shared
    g = _game(TOURNAMENT)
    assert g.state.deck_of_player == (0, 1) and len(g.state.decks) == 2
    assert g.state.decks[0] is not g.state.decks[1]
    assert Counter(g.state.decks[0].draw) == Counter(g.state.decks[1].draw) == Counter(compiled.deck.cards)
    assert len(_game(BASE).state.decks) == 1


@pytest.mark.parametrize("winner", [0, 1])
@pytest.mark.parametrize("margin", [0, 59, 60, 300])
def test_tournament_points_table(margin, winner):
    _check_table(margin, winner, margin)


def test_margin_is_capped():
    cap = load_ruleset(TOURNAMENT).scoring.mov_cap
    _check_table(cap, 0, cap + 100)


def _check_table(margin, winner, points):
    spec = load_ruleset(TOURNAMENT).scoring
    row = next(r for r in spec.mov_table if r[0] <= margin <= r[1])
    g = _two_ship_game(TOURNAMENT)
    lost = next(s for s in g.state.ships if s.owner == 1 - winner)  # the loser's first ship is destroyed
    cards = {c: dataclasses.replace(card, points=points if c == lost.card_id else 0) for c, card in g.ctx.cards.items()}
    ctx = dataclasses.replace(g.ctx, cards=MappingProxyType(cards))
    lost.destroyed = True  # one ship each side stays alive, so the fleet-wipe floor does not apply
    r = result(g.state, ctx)
    assert r.scores[winner] == points and r.scores[1 - winner] == 0
    assert r.margin == margin
    assert r.winner == (winner if margin else 1 - g.state.first_player)  # a zero margin is a tie: second player
    assert r.tournament_points == ((row[2], row[3]) if r.winner == 0 else (row[3], row[2]))


def test_fleet_wipe_counts_as_floor():
    spec = load_ruleset(TOURNAMENT).scoring
    g = _game(TOURNAMENT)
    _destroy(g, 1)  # player 1's fleet is wiped; player 0 loses nothing
    r = result(g.state, g.ctx)
    real = sum(g.ctx.cards[s.card_id].points for s in g.state.ships if s.owner == 1)
    assert real < spec.fleet_wipe_floor  # the floor is what matters here
    assert r.scores == (spec.fleet_wipe_floor, 0)
    assert r.winner == 0 and r.margin == min(spec.fleet_wipe_floor, spec.mov_cap)
    row = next(t for t in spec.mov_table if t[0] <= r.margin <= t[1])
    assert r.tournament_points == (row[2], row[3])


def test_base_ruleset_result_unchanged():
    g = _game(BASE)
    assert load_ruleset(BASE).scoring.fleet_wipe_floor is None
    _destroy(g, 1)
    real = sum(g.ctx.cards[s.card_id].points for s in g.state.ships if s.owner == 1)
    assert result(g.state, g.ctx) == GameResult((real, 0), 0, real)
    assert result(g.state, g.ctx).tournament_points is None


def test_tie_gives_second_player_margin_zero():
    g = _game(TOURNAMENT)
    r = result(g.state, g.ctx)  # nothing destroyed: tie at 0
    assert (r.scores, r.margin) == ((0, 0), 0)
    assert r.winner == 1 - g.state.first_player
    row = next(t for t in g.ctx.ruleset.scoring.mov_table if t[0] <= 0 <= t[1])
    expected = (row[2], row[3]) if r.winner == 0 else (row[3], row[2])
    assert r.tournament_points == expected


@pytest.mark.parametrize("first_player", [0, 1])
def test_mutual_destruction_gives_second_player_margin_zero(first_player):
    g = _game(TOURNAMENT)
    g.state.first_player = first_player
    _destroy(g, 0)
    _destroy(g, 1)
    spec = g.ctx.ruleset.scoring
    r = result(g.state, g.ctx)
    assert r.scores == (spec.fleet_wipe_floor, spec.fleet_wipe_floor)
    assert r.winner == 1 - first_player and r.margin == 0
    row = next(t for t in spec.mov_table if t[0] <= 0 <= t[1])
    assert r.tournament_points == ((row[2], row[3]) if r.winner == 0 else (row[3], row[2]))


FLOTILLA, CORVETTE = "gr-75-medium-transports", "cr90-corvette-a"


def _flotilla_game(ruleset):
    """Player 0 has a corvette (uid 0) and a flotilla (uid 1), player 1 a corvette (uid 2)."""
    sc = load_scenario(SCENARIO)
    template = sc.fleets[0][0]
    fleets = tuple(tuple(dataclasses.replace(template, card_id=c) for c in ids)
                   for ids in ((CORVETTE, FLOTILLA), (CORVETTE,)))
    return new_game(ruleset, dataclasses.replace(sc, fleets=fleets), 3)


@pytest.mark.parametrize("ruleset,holds", [(BASE, True), (TOURNAMENT, False)])
def test_whether_flotillas_hold_a_fleet(ruleset, holds):
    assert load_ruleset(ruleset).scoring.flotillas_hold_fleet is holds
    g = _flotilla_game(ruleset)
    _destroy(g, 0, {0})  # only the flotilla is left of player 0's fleet
    assert check_fleets(g.state, g.ctx) is not holds
    assert (g.state.phase == OVER) is not holds


@pytest.mark.parametrize("features", [None, {"flotillas": False}], ids=["flotillas_on", "flotillas_off"])
def test_a_fleet_of_flotillas_has_lost_the_tournament_game(features):
    """The tournament rule is data of its ruleset, not of the ``flotillas`` switch."""
    g = _flotilla_game(load_ruleset(TOURNAMENT, features=features))
    _destroy(g, 0, {0})
    spec = g.ctx.ruleset.scoring
    r = result(g.state, g.ctx)
    assert r.winner == 1
    real = g.ctx.cards[CORVETTE].points
    assert real < spec.fleet_wipe_floor and r.scores == (0, spec.fleet_wipe_floor)


def test_a_fleet_of_flotillas_plays_on_in_the_base_ruleset():
    g = _flotilla_game(BASE)
    _destroy(g, 0, {0})
    assert result(g.state, g.ctx).scores == (0, g.ctx.cards[CORVETTE].points)
    assert not check_fleets(g.state, g.ctx)


@pytest.mark.parametrize("ruleset,over", [(BASE, False), (TOURNAMENT, True)])
def test_destroying_the_last_non_flotilla_ends_the_game_at_once(ruleset, over):
    """Through the engine: the corvette leaves the table and only the flotilla is left of its fleet."""
    depth = PlayArea.from_preset(load_measurements(), "core").depth_mm
    length = load_measurements().bases[load_ship_card(CORVETTE).size].length_mm
    g = start([place(CORVETTE, Pose(X, depth - length, UP), 2), place(FLOTILLA, Pose(700.0, 200.0, UP))],
              [place(CORVETTE, Pose(X + 300, 300, UP))], ruleset=ruleset)
    to_maneuver(g)
    steer(g, (0, 0), "left")
    assert _find(g.state, 0).destroyed
    assert (g.current() is None) is over
    assert (g.state.phase == OVER) is over


def test_determinized_tournament_game_preserves_each_decks_multiset():
    g = _game(TOURNAMENT)
    pick = random.Random(5)

    def multisets(game):
        s = game.state
        return [Counter(d.draw + d.discard_faceup + d.discard_facedown
                        + [c for x in s.ships if s.deck_of_player[x.owner] == i for c in x.faceup + x.facedown])
                for i, d in enumerate(s.decks)]

    checked = 0
    while g.current() is not None:
        p = g.current()
        if isinstance(p, Chance):
            g.resolve_chance()
        else:
            if checked < 40 and any(x.faceup or x.facedown for x in g.state.ships):
                for player in (0, 1):
                    d = determinize(g.observe(player), g.ctx, random.Random(checked))
                    assert multisets(d) == multisets(g)
                checked += 1
            g.apply(pick.choice(p.options).payload)
    assert checked


def test_random_game_plays_to_the_end_with_tournament_points():
    rec = play(TOURNAMENT, SCENARIO, [RandomSeat(1), RandomSeat(2)], 1)
    assert rec.ruleset_id == TOURNAMENT
    assert rec.result.tournament_points is not None and rec.result.winner in (0, 1)
    assert type(rec).from_json(rec.to_json()) == rec
