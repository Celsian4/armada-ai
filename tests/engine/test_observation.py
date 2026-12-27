"""Observations and determinization (spec 9): what a player may know, and full games that match it.

Games are the learning scenario, every decision answered at random and chance sampled, snapshotted at each point
where the game asks something. Hidden information: the opponent's unrevealed dials (private to their owner), and the
damage deck order and face-down card identities (hidden from everyone).
"""

import dataclasses
import random
from collections import Counter

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from armada.engine.deck import DECK_RESHUFFLED, ReshuffleDeck
from armada.engine.events import Event
from armada.engine.observation import Observation, ShipView, determinize, determinize_from, observe
from armada.engine.setup import new_game
from armada.engine.steps import Chance, Decision
from armada.rules.attack import DAMAGE_CARD_DEALT, FACEDOWN, FACEUP, deal_cards
from armada.rules.compiler import load_ruleset
from armada.rules.flow.activation import DIAL_REVEALED
from armada.rules.flow.command_phase import DIAL_SET, SET_DIAL
from armada.rules.flow.end import OVER
from armada.rules.windows import OpenMoment
from armada.scenarios.scenario import load_scenario
from tests.squadrons import squadron_scenario

BASE = "amg-1.6.0"
SEEDS = range(6)
SETTINGS = settings(max_examples=40, deadline=None, derandomize=True)


def scenario():
    return load_scenario("core_learn")


def step(g, pick):
    p = g.current()
    if isinstance(p, Chance):
        g.resolve_chance()
    else:
        g.apply(pick.choice(p.options).payload)


def snapshots(seed, damage_effects=True):
    """A clone of the game at every point where it asks something, until it ends."""
    g = new_game(load_ruleset(BASE, features={"damage_effects": damage_effects}), scenario(), seed)
    pick = random.Random(seed)
    out = []
    while g.current() is not None:
        out.append(g.clone())
        step(g, pick)
    out.append(g)
    return out


_STATES: dict[bool, list] = {}


def all_states(damage_effects=True):
    """Snapshots of a few whole games, built once per feature switch (Hypothesis tests cannot take fixtures per
    example)."""
    if damage_effects not in _STATES:
        _STATES[damage_effects] = [s for seed in SEEDS for s in snapshots(seed, damage_effects)]
    return _STATES[damage_effects]


@pytest.fixture(params=[True, False], ids=["damage_effects", "no_damage_effects"])
def states(request):
    return all_states(request.param)


def first(states, cond):
    return next(s for s in states if cond(s))


def opponent_has_dials(g, player=0):
    return any(s.owner != player and s.dials for s in g.state.ships)


def has_facedown(g):
    return any(s.facedown for s in g.state.ships)


def perturb(g, player, rng):
    """A clone differing from ``g`` only in what ``player`` may not know."""
    g = g.clone()
    s = g.state
    commands = g.ctx.ruleset.rules.commands
    for ship in s.ships:
        if ship.owner != player:
            ship.dials[:] = [rng.choice(commands) for _ in ship.dials]
    for d, deck in enumerate(s.decks):
        ships = [x for x in s.ships if s.deck_of_player[x.owner] == d]
        pool = deck.draw + [c for x in ships for c in x.facedown] + deck.discard_facedown
        rng.shuffle(pool)
        it = iter(pool)
        deck.draw[:] = [next(it) for _ in deck.draw]
        for x in ships:
            x.facedown[:] = [next(it) for _ in x.facedown]
        deck.discard_facedown[:] = [next(it) for _ in deck.discard_facedown]
    s.events[:] = [e if player in e.visible_to else dataclasses.replace(e, data=("perturbed", i))
                   for i, e in enumerate(s.events)]
    s.history[:] = [("perturbed", i) for i in range(rng.randrange(5))]
    s.rng.seed(rng.random())
    return g


def strings(x):
    """Every string inside ``x``: dataclass fields, tuples, lists and dicts, recursively."""
    if isinstance(x, str):
        yield x
    elif dataclasses.is_dataclass(x) and not isinstance(x, type):
        for f in dataclasses.fields(x):
            yield from strings(getattr(x, f.name))
    elif isinstance(x, (tuple, list, frozenset, set)):
        for v in x:
            yield from strings(v)
    elif isinstance(x, dict):
        for k, v in x.items():
            yield from strings(k)
            yield from strings(v)


def deck_multisets(g):
    s = g.state
    out = []
    for d, deck in enumerate(s.decks):
        ships = [x for x in s.ships if s.deck_of_player[x.owner] == d]
        out.append(Counter(deck.draw + deck.discard_faceup + deck.discard_facedown
                           + [c for x in ships for c in x.faceup + x.facedown]))
    return out


# ---- what an observation shows ----

def test_opponent_dials_hidden(states):
    g = first(states, opponent_has_dials)
    obs = observe(g, 0)
    for ship, view in zip(g.state.ships, obs.ships):
        assert view.uid == ship.uid and view.dial_count == len(ship.dials)
        if ship.owner == 0:
            assert view.dials == tuple(ship.dials)
        else:
            assert view.dials is None
    assert any(v.dial_count for v in obs.ships if v.owner == 1)


def test_facedown_hidden_from_owner(states):
    g = first(states, has_facedown)
    for player in (0, 1):
        obs = observe(g, player)
        for ship, view in zip(g.state.ships, obs.ships):
            assert view.facedown_count == len(ship.facedown)
            assert view.faceup == tuple(ship.faceup)
        assert "facedown" not in {f.name for f in dataclasses.fields(ShipView)}
        assert obs.discard_facedown_counts == tuple(len(d.discard_facedown) for d in g.state.decks)
        assert obs.deck_counts == tuple(len(d.draw) for d in g.state.decks)


def test_history_absent(states):
    names = {f.name for f in dataclasses.fields(Observation)}
    assert "history" not in names and "rng" not in names
    g = first(states, lambda g: opponent_has_dials(g) and g.state.history)
    assert observe(g, 0) == observe(perturb(g, 0, random.Random(1)), 0)


def test_observation_hashable(states):
    for g in states[::7]:
        for player in (0, 1):
            hash(observe(g, player))


def _strip_faceup_refs(key, g, cards):
    """``key`` with each ``(slug, ship uid, face-up index)`` naming the face-up card at that position cut out."""
    if isinstance(key, tuple):
        if (len(key) == 3 and key[0] in cards and all(isinstance(x, int) for x in key[1:])
                and g.state.ships[key[1]].faceup[key[2]] == key[0]):
            return ()
        return tuple(_strip_faceup_refs(x, g, cards) for x in key)
    return key


def test_no_damage_card_ids_on_the_stack_or_in_bindings(states):
    """No step or binding holds a damage card id: cards are named by position, never identity. The one exception is
    a window's ``done`` key for a face-up card's entry, which holds ``(slug, ship uid, face-up index)`` naming the
    face-up card at that position (a one-shot card's window, such as Shield Failure or Comm Noise)."""
    cards = set(states[0].ctx.ruleset.deck.cards)
    for g in states:
        obs = observe(g, 0)
        for s in obs.stack:
            if isinstance(s, OpenMoment):
                done = tuple(_strip_faceup_refs(k, g, cards) for k in s.done)
                assert not cards & set(strings(done)), s.done
                s = dataclasses.replace(s, done=())
            assert not cards & set(strings(s)), s
        assert not cards & set(strings(obs.bindings)), obs.bindings


def test_pending_decision_shows_no_facedown_identity(states):
    """A pending choice of damage card names face-down cards by index only."""
    for g in states:
        p = observe(g, 0).pending
        if isinstance(p, Decision):
            facedown = [c for s in g.state.ships for c in s.facedown]
            faceup = [c for s in g.state.ships for c in s.faceup]
            leaked = set(strings(p.options)) & (set(facedown) - set(faceup))
            assert not leaked, p


# ---- the event log (Review Focus 1) ----

def test_event_log_redacted(states):
    g = first(states, lambda g: has_facedown(g) and any(e.kind == DIAL_REVEALED for e in g.state.events))
    true = g.state.events
    facedown = [e for e in true if e.kind == DAMAGE_CARD_DEALT and e.data[1] == FACEDOWN]
    assert facedown
    for player in (0, 1):
        seen = observe(g, player).events
        assert len(seen) == len(true)
        for t, e in zip(true, seen):
            assert e.kind == t.kind
            if t.kind == DAMAGE_CARD_DEALT and t.data[1] == FACEDOWN:
                assert e.data == (t.data[0], FACEDOWN)  # "a face-down card", even to its owner
            elif t.kind == DIAL_SET:
                owner = g.state.ships[t.data[0]].owner
                assert e.data == (t.data if owner == player else (t.data[0],))  # "a dial was set"
            else:
                assert e == t  # dial_revealed, ship_destroyed, face-up cards: public
        assert any(e.kind == DIAL_REVEALED and len(e.data) == 2 for e in seen)


def test_dial_set_events():
    g = new_game(BASE, scenario(), 0)
    p = g.current()
    assert p.kind == SET_DIAL and p.hidden_from_opponent
    g.apply("repair")
    e = g.state.events[-1]
    uid = dict(p.context)["ship"]
    assert e == Event(DIAL_SET, (p.player,), (uid, "repair"), (uid,))
    assert observe(g, p.player).events[-1] == e
    assert "repair" not in observe(g, 1 - p.player).events[-1].data


def test_deal_events():
    g = new_game(BASE, scenario(), 0)
    s = g.state
    ship = s.ships[0]
    top = s.decks[0].draw[:2]
    deal_cards(s, ship, 1, True)
    deal_cards(s, ship, 1, False)
    up, down = s.events[-2:]
    assert up == Event(DAMAGE_CARD_DEALT, (0, 1), (ship.uid, FACEUP, top[0]))
    assert down.kind == DAMAGE_CARD_DEALT and down.visible_to == ()
    assert down.data == (ship.uid, FACEDOWN, top[1]) and down.redacted == (ship.uid, FACEDOWN)
    for player in (0, 1):
        assert observe(g, player).events[-2:] == (up, Event(DAMAGE_CARD_DEALT, (), (ship.uid, FACEDOWN),
                                                            (ship.uid, FACEDOWN)))


def test_reshuffle_event_is_public_without_order():
    g = new_game(BASE, scenario(), 0)
    deck = g.state.decks[0]
    deck.discard_facedown[:] = deck.draw
    deck.draw.clear()
    g.state.stack.append(ReshuffleDeck(0))
    assert isinstance(g.current(), Chance)
    g.resolve_chance()
    e = g.state.events[-1]
    assert e == Event(DECK_RESHUFFLED, (0, 1), (0,))
    for player in (0, 1):
        assert observe(g, player).events[-1] == e


# ---- hidden changes leave the observation unchanged ----

@pytest.mark.parametrize("damage_effects", [True, False])
@SETTINGS
@given(st.data())
def test_hidden_changes_do_not_change_observation(damage_effects, data):
    states = all_states(damage_effects)
    g = states[data.draw(st.integers(0, len(states) - 1), label="state")]
    player = data.draw(st.sampled_from((0, 1)), label="player")
    rng = random.Random(data.draw(st.integers(0, 2**32), label="perturbation"))
    assert observe(perturb(g, player, rng), player) == observe(g, player)


@SETTINGS
@given(st.lists(st.sampled_from(("navigate", "squadron", "concentrate_fire", "repair")), min_size=8, max_size=8))
def test_opponent_dial_choices_do_not_change_observation(dials):
    """Played for real: whatever player 1 sets, player 0's view is the same until a dial is revealed."""

    def run(choices):
        g = new_game(BASE, scenario(), 3)
        choices, used = iter(choices), []
        while (p := g.current()).kind == SET_DIAL:
            used += [] if p.player == 0 else [next(choices)]
            g.apply("navigate" if p.player == 0 else used[-1])
        return g, used

    (base, base_used), (other, used) = run(("repair",) * len(dials)), run(dials)
    assert used  # player 1 set dials before player 0's next decision
    assert observe(other, 0) == observe(base, 0)
    assert (observe(other, 1) == observe(base, 1)) == (used == base_used)  # but player 1 sees their own


# ---- determinization ----

def test_determinize_round_trip(states):
    for i, g in enumerate(states[::3]):
        for player in (0, 1):
            obs = observe(g, player)
            d = determinize(obs, g.ctx, random.Random(i))
            assert observe(d, player) == obs


def test_determinize_preserves_card_multiset(states):
    deck = Counter(states[0].ctx.ruleset.deck.cards)
    for i, g in enumerate(states[::3]):
        assert deck_multisets(g) == [deck] * len(g.state.decks)
        d = determinize(observe(g, i % 2), g.ctx, random.Random(i))
        assert deck_multisets(d) == [deck] * len(g.state.decks)


def test_determinize_samples_hidden_dials_and_cards(states):
    g = first(states, lambda g: opponent_has_dials(g) and has_facedown(g))
    obs = observe(g, 0)
    commands = g.ctx.ruleset.rules.commands
    results = [determinize(obs, g.ctx, random.Random(i)) for i in range(20)]
    for d in results:
        for true, ship in zip(g.state.ships, d.state.ships):
            assert len(ship.dials) == len(true.dials) and set(ship.dials) <= set(commands)
            if true.owner == 0:
                assert ship.dials == true.dials
            assert ship.faceup == true.faceup and len(ship.facedown) == len(true.facedown)
        assert d.state.history == []
    assert len({tuple(tuple(s.dials) for s in d.state.ships) for d in results}) > 1
    assert len({tuple(d.state.decks[0].draw) for d in results}) > 1
    a, b = (determinize(obs, g.ctx, random.Random(7)) for _ in range(2))
    assert a.state.ships[1].dials == b.state.ships[1].dials and a.state.decks[0].draw == b.state.decks[0].draw


def test_determinize_uses_dial_sampler(states):
    g = first(states, opponent_has_dials)
    obs = observe(g, 0)
    calls = []

    def sampler(o, view, rng):
        calls.append(view.uid)
        return ("repair",) * view.dial_count

    d = determinize(obs, g.ctx, random.Random(0), dial_sampler=sampler)
    hidden = [v for v in obs.ships if v.dials is None]
    assert calls == [v.uid for v in hidden]
    for v in hidden:
        assert d.state.ships[v.uid].dials == ["repair"] * v.dial_count


def test_determinize_rejects_bad_sampler(states):
    g = first(states, opponent_has_dials)
    with pytest.raises(ValueError):
        determinize(observe(g, 0), g.ctx, random.Random(0), dial_sampler=lambda o, v, r: ("repair",) * (v.dial_count + 1))


def test_determinize_from_matches_observation(states):
    g = first(states, has_facedown)
    d = determinize_from(g, 1, random.Random(0))
    assert observe(d, 1) == observe(g, 1)


def test_determinized_game_plays_to_game_over(states):
    for i, g in enumerate(states[::25]):
        d = determinize(observe(g, i % 2), g.ctx, random.Random(i))
        pick = random.Random(i)
        while d.current() is not None:
            step(d, pick)
        assert d.state.phase == OVER


# ---- squadrons and raid tokens: public ----

def squadron_states():
    """Snapshots of a game with squadrons on both sides, of which some are hurt, spent, activated or destroyed, and
    with raid tokens on a ship of each player. Nothing in the rules does that yet, so the test does."""
    g = new_game(BASE, squadron_scenario(), 0)
    pick = random.Random(0)
    out = []
    while g.current() is not None:
        s = g.state
        squadron = pick.choice(s.squadrons)
        squadron.hull = pick.randint(0, g.ctx.squadron_cards[squadron.card_id].hull)
        squadron.destroyed = squadron.hull == 0
        squadron.activated = pick.random() < 0.5
        squadron.tokens = [(kind, pick.choice(("ready", "exhausted", "discarded"))) for kind, _ in squadron.tokens]
        squadron.centre = (squadron.centre[0] + pick.random(), squadron.centre[1])
        pick.choice(s.ships).raid_tokens.append(pick.choice(g.ctx.ruleset.rules.commands))
        out.append(g.clone())
        step(g, pick)
    return out


def test_squadrons_and_raid_tokens_are_public():
    for g in squadron_states()[::5]:
        a, b = observe(g, 0), observe(g, 1)
        assert a.squadrons == b.squadrons and len({v.owner for v in a.squadrons}) == 2
        for squadron, view in zip(g.state.squadrons, a.squadrons, strict=True):
            for f in dataclasses.fields(squadron):
                value = getattr(squadron, f.name)
                assert getattr(view, f.name) == (tuple(value) if f.name == "tokens" else value)
        for obs in (a, b):
            assert [v.raid_tokens for v in obs.ships] == [tuple(s.raid_tokens) for s in g.state.ships]
            hash(obs)


def test_determinize_round_trip_with_squadrons():
    states = squadron_states()
    assert any(s.activated for g in states for s in g.state.squadrons)
    assert any(s.destroyed for g in states for s in g.state.squadrons)
    for i, g in enumerate(states[::3]):
        for player in (0, 1):
            obs = observe(g, player)
            d = determinize(obs, g.ctx, random.Random(i))
            assert observe(d, player) == obs
            assert d.state.squadrons == g.state.squadrons
            assert all(mine is not true for mine, true in zip(d.state.squadrons, g.state.squadrons))


def test_a_game_without_squadrons_shows_none():
    obs = observe(new_game(BASE, scenario(), 0), 0)
    assert obs.squadrons == () and all(v.raid_tokens == () for v in obs.ships)
