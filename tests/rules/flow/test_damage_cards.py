"""Damage card entries (spec 5): a face-up card's entries, and the one-shot ``damage_card.dealt_faceup`` moment,
driven through Game with Structural Damage.

Games are the learning scenario. Each test puts the cards it needs on top of the damage deck, pushes a damage
step and runs the game on to its next question. Expected counts come from the Structural Damage entry's data.
"""

import random
from dataclasses import replace

from armada.data.cards import load_ship_card
from armada.engine.observation import determinize, observe
from armada.engine.setup import new_game
from armada.engine.steps import Chance
from armada.rules import registry
from armada.rules.attack import DAMAGE_CARD_DEALT, FACEDOWN, FACEUP
from armada.rules.compiler import load_ruleset
from armada.rules.damage_cards import faceup_entries
from armada.rules.entries import entries_for
from armada.rules.flow.damage import SHIP_DESTROYED
from armada.scenarios.scenario import load_scenario
from tests.engine.test_observation import strings
from tests.rules.flow.test_phases import BASE, CR90, VICTORY, _find

SD = "structural_damage"
DEALT_FACEUP = "damage_card.dealt_faceup"
OFF = {"damage_effects": False}


def game(features=None, seed=0):
    return new_game(load_ruleset(BASE, features=features), load_scenario("core_learn"), seed)


def uid_of(g, card_id):
    return next(s.uid for s in g.state.ships if s.card_id == card_id)


def deck_of(g, uid):
    s = g.state
    return s.decks[s.deck_of_player[_find(s, uid).owner]]


def filler(g):
    return next(c for c in g.ctx.ruleset.deck.cards if c != SD)


def on_top(g, uid, cards):
    """Move one copy of each of ``cards`` from the draw pile to its top, in order."""
    draw = deck_of(g, uid).draw
    for c in cards:
        draw.remove(c)
    draw[:0] = cards


def deal(g, uid, amount=1, faceup=1):
    """Deal ``amount`` damage to ship ``uid`` with no hull zone (the first ``faceup`` cards face up), then run on
    (resolving chance at random) to the next decision."""
    g.state.stack.append(registry.enter(g.ctx, "damage", ship=uid, amount=amount, faceup=faceup))
    while isinstance(g.current(), Chance):
        g.resolve_chance()


def sd_entry(g):
    return g.ctx.ruleset.entries[f"damage_card.{SD}"]


def deals_facedown(g):
    """The Structural Damage entry's face-down deal count (from the data)."""
    call = next(c for c in sd_entry(g).steps if c.name == "deal_damage_card")
    assert call.args.get("faceup") is False
    return call.args.get("count")


def test_structural_damage_deals_one_more_and_flips():
    g = game()
    vsd = uid_of(g, VICTORY)
    fill = filler(g)
    on_top(g, vsd, [SD, fill])
    deal(g, vsd)
    ship = _find(g.state, vsd)
    assert ship.faceup == []
    assert len(ship.facedown) == 1 + deals_facedown(g)
    assert ship.facedown == [fill, SD]  # the flipped card goes after the card it dealt


def test_feature_off_structural_damage_stays_faceup():
    g = game(OFF)
    vsd = uid_of(g, VICTORY)
    on_top(g, vsd, [SD])
    deal(g, vsd)
    ship = _find(g.state, vsd)
    assert ship.faceup == [SD] and ship.facedown == []
    assert f"damage_card.{SD}" not in g.ctx.ruleset.entries


def test_structural_damage_that_destroys_scores_once():
    """Structural Damage deals the card that destroys the ship: destroyed once, scored once, nothing more."""
    g = game()
    cr90 = uid_of(g, CR90)
    ship = _find(g.state, cr90)
    draw = deck_of(g, cr90).draw
    hull = load_ship_card(CR90).hull
    ship.facedown = [c for c in draw if c != SD][:hull - deals_facedown(g)]  # the dealt card destroys it
    for c in ship.facedown:
        draw.remove(c)
    on_top(g, cr90, [SD, filler(g)])
    before = g.state.players[0].score
    deal(g, cr90)
    assert ship.destroyed
    assert g.state.players[0].score - before == load_ship_card(CR90).points
    assert [e.data for e in g.state.events if e.kind == SHIP_DESTROYED] == [(cr90,)]
    assert ship.faceup == [] and ship.facedown == []
    deck = deck_of(g, cr90)
    assert deck.discard_faceup == [SD]  # destroyed before it could flip
    assert len(deck.discard_facedown) == hull  # the cards it held, and the one Structural Damage dealt
    assert g.current() is not None  # the game goes on: player 1 still has a ship


def test_cards_dealt_to_a_ship_destroyed_mid_deal_do_nothing():
    """Structural Damage destroys the ship mid-deal; the rest of the deal deals nothing and no card is lost."""
    g = game()
    cr90 = uid_of(g, CR90)
    ship = _find(g.state, cr90)
    deck = deck_of(g, cr90)
    total = len(deck.draw)
    hull = load_ship_card(CR90).hull
    ship.facedown = [c for c in deck.draw if c != SD][:hull - deals_facedown(g)]
    for c in ship.facedown:
        deck.draw.remove(c)
    total_before = len(deck.draw) + len(ship.facedown) + len(deck.discard_faceup) + len(deck.discard_facedown)
    on_top(g, cr90, [SD, filler(g), filler(g)])
    deal(g, cr90, amount=hull + 2, faceup=1)
    assert ship.destroyed
    assert ship.faceup == [] and ship.facedown == []
    assert len(deck.draw) + len(deck.discard_faceup) + len(deck.discard_facedown) == total_before
    assert total_before == total


def test_chained_structural_damage():
    """Two Structural Damage then a filler; 2 damage, the first card face up: the first deals the second face down
    (no effect), flips, then the rest of the damage deals the filler."""
    g = game()
    vsd = uid_of(g, VICTORY)
    fill = filler(g)
    on_top(g, vsd, [SD, SD, fill])
    deal(g, vsd, amount=2, faceup=1)
    ship = _find(g.state, vsd)
    assert ship.faceup == []
    assert len(ship.facedown) == 2 + deals_facedown(g)
    assert ship.facedown == [SD, SD, fill]  # dealt by the effect, flipped, then the rest of the deal


def test_reshuffle_mid_deal_fires_once():
    """The draw pile is empty: the reshuffle resolves, the card is placed, then the moment opens once."""
    g = game()
    vsd = uid_of(g, VICTORY)
    fill = filler(g)
    deck = deck_of(g, vsd)
    deck.draw.clear()
    deck.discard_facedown[:] = [fill]
    opened = []

    def record(s, ctx, moment, bindings):
        if moment == DEALT_FACEUP:
            opened.append((dict(bindings), list(_find(s, vsd).faceup)))
        return entries_for(s, ctx, moment, bindings)

    g.ctx = replace(g.ctx, entries_for=record)
    g.state.stack.append(registry.enter(g.ctx, "damage", ship=vsd, amount=1, faceup=1))
    assert isinstance(g.current(), Chance) and opened == []
    g.resolve_chance()
    g.current()
    assert opened == [({"card": 0, "owner": _find(g.state, vsd).owner, "ship": vsd}, [fill])]


def test_flipped_card_hidden_in_observation():
    g = game()
    vsd = uid_of(g, VICTORY)
    fill = filler(g)
    on_top(g, vsd, [SD, fill])
    deal(g, vsd)
    ship = _find(g.state, vsd)
    assert ship.facedown == [fill, SD]
    cards = set(g.ctx.ruleset.deck.cards)
    for player in (0, 1):
        obs = observe(g, player)
        view = next(v for v in obs.ships if v.uid == vsd)
        assert view.faceup == () and view.facedown_count == 2
        assert not cards & set(strings(view))
        seen = set()
        for i in range(30):
            d = determinize(obs, g.ctx, random.Random(i))
            dealt = _find(d.state, vsd).facedown
            assert len(dealt) == 2 and set(dealt) <= cards
            seen.add(dealt[1])
        assert len(seen) > 1  # the flipped card's slot holds some unknown card, not the card it was


def test_dealt_events_keep_the_public_faceup_record():
    g = game()
    vsd = uid_of(g, VICTORY)
    on_top(g, vsd, [SD])
    deal(g, vsd)
    kinds = [e.data[1] for e in g.state.events if e.kind == DAMAGE_CARD_DEALT]
    assert kinds == [FACEUP] + [FACEDOWN] * deals_facedown(g)


def test_faceup_entries_in_card_order():
    g = game()
    vsd = uid_of(g, VICTORY)
    ship = _find(g.state, vsd)
    fill = filler(g)
    ship.faceup = [fill, SD, SD]
    entries = (g.ctx.ruleset.entries.get(f"damage_card.{fill}"), sd_entry(g), sd_entry(g))
    assert faceup_entries(g.state, g.ctx, ship) == tuple(t for t in entries if t is not None)
    ship.destroyed = True
    assert faceup_entries(g.state, g.ctx, ship) == ()
    ship.destroyed = False
    assert faceup_entries(g.state, game(OFF).ctx, ship) == ()


def test_pending_window_for_a_destroyed_ship_does_nothing():
    g = game()
    vsd = uid_of(g, VICTORY)
    ship = _find(g.state, vsd)
    ship.faceup = [SD]
    bindings = (("card", 0), ("owner", ship.owner), ("ship", vsd))
    assert len(entries_for(g.state, g.ctx, DEALT_FACEUP, bindings)) == 1
    ship.destroyed = True
    assert entries_for(g.state, g.ctx, DEALT_FACEUP, bindings) == ()
