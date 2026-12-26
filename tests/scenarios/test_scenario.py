import math
from dataclasses import replace

import pytest

from armada.data.cards import load_ship_card, ship_ids
from armada.data.config import PlayArea, load_measurements, load_obstacles, playable_ship_ids
from armada.engine.deck import RESHUFFLE, ReshuffleDeck, draw_card
from armada.engine.setup import build_context, new_game, pass_tokens
from armada.engine.state import DeckState
from armada.engine.steps import Chance
from armada.geometry.overlap import components_overlap, in_deployment_zone, inside_play_area
from armada.geometry.primitives import Pose
from armada.geometry.shapes import Obstacle, PlacedShip
from armada.rules import registry
from armada.rules.attack import ROLL, DealCards
from armada.rules.compiler import load_ruleset
from armada.rules.entries import entries_for
from armada.rulesets.loader import RulesetError
from armada.scenarios import SCENARIO_DIR, Scenario, ShipPlacement, load_scenario
from tests.scenarios.conftest import BASE, ToyStart

CORE_SHIPS = ("victory-ii-class-star-destroyer", "cr90-corvette-a", "nebulon-b-escort-frigate")


def placement(card_id, x, y, heading, speed=None):
    card = load_ship_card(card_id)
    return ShipPlacement(card_id, Pose(x, y, heading), min(card.speed_chart) if speed is None else speed)


def toy_scenario(n0, n1, first_player=0):
    """``n0`` ships for player 0 and ``n1`` for player 1, spaced along the table (geometry is not checked)."""
    fleets = tuple(tuple(placement(CORE_SHIPS[(p + i) % len(CORE_SHIPS)], 100.0 * (i + 1), 100.0 + 500.0 * p,
                                   math.pi / 2 if p == 0 else -math.pi / 2) for i in range(n))
                   for p, n in enumerate((n0, n1)))
    return Scenario(BASE, PlayArea.from_preset(load_measurements(), "core"), fleets, (), first_player)


# ---- scenario files ----

def test_core_learn_loads():
    s = load_scenario("core_learn")
    assert s == load_scenario(SCENARIO_DIR / "core_learn.toml")
    assert s.ruleset == BASE
    assert s.play_area == PlayArea.from_preset(load_measurements(), "core")
    assert [p.card_id for p in s.fleets[0]] == ["victory-ii-class-star-destroyer"]
    assert sorted(p.card_id for p in s.fleets[1]) == ["cr90-corvette-a", "nebulon-b-escort-frigate"]
    assert s.first_player in (0, 1)
    obstacles = load_obstacles()
    assert s.obstacles and all(name in obstacles for name, _ in s.obstacles)


def test_core_learn_is_legal(stub_flow):
    s = load_scenario("core_learn")
    m = load_measurements()
    ctx = build_context(load_ruleset(BASE), [p.card_id for f in s.fleets for p in f], s.play_area)
    ships = [(owner, p, PlacedShip(ctx.shapes[p.card_id], p.pose)) for owner, fleet in enumerate(s.fleets)
             for p in fleet]
    specs = load_obstacles()
    obstacles = [Obstacle.place(specs[name], pose) for name, pose in s.obstacles]
    for owner, p, placed in ships:
        assert p.speed in load_ship_card(p.card_id).speed_chart
        assert inside_play_area(placed, s.play_area, m.epsilon_mm)
        assert in_deployment_zone(placed, s.play_area, owner, m)
    for o in obstacles:
        assert inside_play_area(o, s.play_area, m.epsilon_mm)
    parts = [placed for _, _, placed in ships] + obstacles
    for i, a in enumerate(parts):
        for b in parts[i + 1:]:
            assert not components_overlap(a, b, m.epsilon_mm), (a, b)


def write(tmp_path, body):
    path = tmp_path / "s.toml"
    path.write_text(body)
    return path


GOOD_FLEETS = """
[[fleet]]
ships = [ { card = "cr90-corvette-a", x = 300.0, y = 80.0, heading_deg = 90.0, speed = 2 } ]
[[fleet]]
ships = [ { card = "cr90-corvette-a", x = 300.0, y = 830.0, heading_deg = -90.0, speed = 2 } ]
"""


def test_custom_play_area_and_degrees(tmp_path):
    play_area = 'play_area = { width_mm = 900.0, depth_mm = 800.0 }\n'
    s = load_scenario(write(tmp_path, f'ruleset = "{BASE}"\nfirst_player = 1\n' + play_area + GOOD_FLEETS))
    assert s.play_area == PlayArea.custom(900.0, 800.0)
    assert s.first_player == 1 and s.obstacles == ()
    assert s.fleets[1][0] == ShipPlacement("cr90-corvette-a", Pose(300.0, 830.0, math.radians(-90.0)), 2)


HEAD = f'ruleset = "{BASE}"\nfirst_player = 0\nplay_area = "core"\n'
ONE_FLEET = '[[fleet]]\nships = [ { card = "cr90-corvette-a", x = 1.0, y = 1.0, heading_deg = 0.0, speed = 1 } ]\n'
BAD_OBSTACLE = '[[obstacle]]\nname = "moon"\nx = 1.0\ny = 1.0\nheading_deg = 0.0\n'


@pytest.mark.parametrize(("body", "field"), [
    ('first_player = 0\nplay_area = "core"\n' + GOOD_FLEETS, "ruleset"),
    (HEAD.replace("first_player = 0", "first_player = 2") + GOOD_FLEETS, "first_player"),
    (HEAD.replace('"core"', '"nowhere"') + GOOD_FLEETS, "play_area"),
    (HEAD + GOOD_FLEETS.replace("speed = 2", "speed = 9", 1), "fleet[0].ships[0].speed"),
    (HEAD + GOOD_FLEETS.replace("cr90-corvette-a", "x-wing", 1), "fleet[0].ships[0].card"),
    (HEAD + ONE_FLEET, "fleet"),
    (HEAD + GOOD_FLEETS + BAD_OBSTACLE, "obstacle[0].name"),
    (HEAD + 'colour = "red"\n' + GOOD_FLEETS, "colour"),
])
def test_scenario_errors_name_file_and_field(tmp_path, body, field):
    path = write(tmp_path, body)
    with pytest.raises(RulesetError) as e:
        load_scenario(path)
    assert (e.value.file, e.value.field) == (str(path), field)


def test_a_card_no_hull_lists_is_refused_by_name(tmp_path):
    unlisted = sorted(set(ship_ids()) - set(playable_ship_ids()))[0]  # a card file, but no geometry to place it with
    path = write(tmp_path, HEAD + GOOD_FLEETS.replace("cr90-corvette-a", unlisted, 1))
    with pytest.raises(RulesetError, match=unlisted) as e:
        load_scenario(path)
    assert e.value.field == "fleet[0].ships[0].card"


def test_missing_scenario_names_file():
    with pytest.raises(RulesetError) as e:
        load_scenario("no_such_scenario")
    assert e.value.file == str(SCENARIO_DIR / "no_such_scenario.toml")


# ---- new_game ----

def test_pass_tokens(stub_flow):
    rules = load_ruleset(BASE).rules
    fewer, more = 1, 2  # this test's fleets
    # The second player has fewer ships: the difference.
    g = new_game(BASE, toy_scenario(more, fewer, first_player=0), seed=1)
    assert [p.pass_tokens for p in g.state.players] == [0, more - fewer]
    # The first player has fewer ships: the difference, less the ruleset's reduction for the first player.
    g = new_game(BASE, toy_scenario(fewer, more, first_player=0), seed=1)
    assert [p.pass_tokens for p in g.state.players] == [more - fewer - rules.first_player_pass_token_reduction, 0]
    assert pass_tokens((fewer, more), 1, rules) == (more - fewer, 0)  # the fewer ships, but second player
    g = new_game(BASE, toy_scenario(more, more, first_player=1), seed=1)
    assert [p.pass_tokens for p in g.state.players] == [0, 0]


def test_ships_start_at_max_shields_ready_tokens(stub_flow):
    s = load_scenario("core_learn")
    g = new_game(BASE, s, seed=3)
    order = [(owner, p) for owner, fleet in enumerate(s.fleets) for p in fleet]
    assert [ship.uid for ship in g.state.ships] == list(range(len(order)))
    for ship, (owner, p) in zip(g.state.ships, order):
        card = load_ship_card(p.card_id)
        assert (ship.owner, ship.card_id, ship.pose, ship.speed) == (owner, p.card_id, p.pose, p.speed)
        assert ship.shields == card.shields and ship.shields is not card.shields
        assert ship.tokens == [(t, "ready") for t in card.defense_tokens]
        assert (ship.dials, ship.revealed_dial, ship.command_tokens, ship.faceup, ship.facedown,
                ship.resolved_commands, ship.activated, ship.destroyed) == ([], None, [], [], [], [], False, False)
    assert g.state.first_player == s.first_player
    assert [o.name for o in g.state.obstacles] == [name for name, _ in s.obstacles]


def test_defense_tokens_use_rules_vocabulary():
    """Card tokens are named as the rule entries name them (``defense_token.<type>``)."""
    tokens = {t for c in CORE_SHIPS for t in load_ship_card(c).defense_tokens}
    assert tokens and all(t == t.lower() for t in tokens)


def test_same_seed_same_deck_order(stub_flow):
    s = load_scenario("core_learn")
    rs = load_ruleset(BASE)
    a, b, c = (new_game(rs, s, seed=k) for k in (5, 5, 6))
    assert [d.draw for d in a.state.decks] == [d.draw for d in b.state.decks]
    assert a.state.decks[0].draw != c.state.decks[0].draw
    assert rs.deck.shared and len(a.state.decks) == 1 and a.state.deck_of_player == (0, 0)
    assert sorted(a.state.decks[0].draw) == sorted(rs.deck.cards)
    assert a.state.rng.getstate() == b.state.rng.getstate()


def test_one_deck_per_player_when_not_shared(stub_flow):
    rs = load_ruleset(BASE)
    rs = replace(rs, deck=replace(rs.deck, shared=False))
    g = new_game(rs, load_scenario("core_learn"), seed=5)
    assert g.state.deck_of_player == (0, 1) and len(g.state.decks) == 2
    assert all(sorted(d.draw) == sorted(rs.deck.cards) for d in g.state.decks)
    assert g.state.decks[0].draw != g.state.decks[1].draw


def test_new_game_pushes_the_first_flow_modules_start(stub_flow):
    g = new_game(BASE, load_scenario("core_learn"), seed=1, auto_single=False)
    assert g.state.stack == [ToyStart()] and g.auto_single is False
    assert g.current().kind == "toy"
    assert g.state.ruleset_id == load_ruleset(BASE).raw.id


def test_new_game_needs_a_startable_first_flow_module(stub_flow):
    registry.FLOW_MODULES.pop(stub_flow[0])
    registry.flow_module(stub_flow[0])(lambda ctx: registry.FlowModule(stub_flow[0]))
    with pytest.raises(ValueError, match=stub_flow[0]):
        new_game(BASE, load_scenario("core_learn"), seed=1)


def test_build_context(stub_flow):
    rs = load_ruleset(BASE)
    s = load_scenario("core_learn")
    ids = sorted({p.card_id for f in s.fleets for p in f})
    ctx = build_context(rs, ids, s.play_area)
    assert ctx.ruleset is rs and ctx.play_area == s.play_area
    assert ctx.measurements == load_measurements()
    assert sorted(ctx.shapes) == ids == sorted(ctx.cards)
    assert all(ctx.cards[i] == load_ship_card(i) and ctx.shapes[i].ship_id == i for i in ids)
    assert set(ctx.samplers) == {f"die:{c}" for c in rs.dice.dice} | {ROLL, RESHUFFLE}
    assert ctx.entries_for is entries_for
    assert {"suffer_damage", "deal_damage_card", "choose"} <= set(registry.BLOCKS)
    assert new_game(rs, s, seed=1).ctx.shapes.keys() == ctx.shapes.keys()


# ---- the damage deck running out (Review Focus 4) ----

def deck_game(stub_flow, draw, faceup, facedown, steps, seed=11):
    g = new_game(BASE, load_scenario("core_learn"), seed=seed)
    g.state.decks[0] = DeckState(list(draw), list(faceup), list(facedown))
    g.state.stack = list(reversed(steps))
    return g


def test_draw_card_pops_the_top_and_refuses_an_empty_deck(stub_flow):
    g = deck_game(stub_flow, ["a", "b"], [], [], [])
    assert draw_card(g.state, 0) == "a" and g.state.decks[0].draw == ["b"]
    g.state.decks[0].draw.clear()
    with pytest.raises(ValueError):
        draw_card(g.state, 0)


def test_reshuffle_when_deck_empty(stub_flow):
    g = deck_game(stub_flow, ["a"], ["x", "y"], ["z"], [DealCards(0, 3, False)])
    ship = g.state.ships[0]
    p = g.current()
    assert ship.facedown == ["a"]  # dealt before the deck ran out
    assert p == Chance(RESHUFFLE, None, RESHUFFLE)
    twin = g.clone()
    g.resolve_chance()
    twin.resolve_chance()
    assert g.current() is None and twin.current() is None  # the rest of the deal ran after the reshuffle
    deck = g.state.decks[0]
    assert (deck.discard_faceup, deck.discard_facedown) == ([], [])
    assert sorted(ship.facedown[1:] + deck.draw) == ["x", "y", "z"] and len(ship.facedown) == 3
    assert (ship.facedown, deck.draw) == (twin.state.ships[0].facedown, twin.state.decks[0].draw)
    assert g.state.history == twin.state.history and sorted(g.state.history[-1]) == ["x", "y", "z"]


def test_reshuffle_supplied_outcome_must_be_a_permutation_of_the_discards(stub_flow):
    g = deck_game(stub_flow, [], ["x", "y"], ["z"], [DealCards(0, 1, True)])
    pending = g.current()
    for bad in (("x", "y"), ("x", "x", "z"), ("x", "y", "z", "w"), "xyz", ["z", "y", "x"], (1, "x", "y"),
                ((), "x", "y")):
        with pytest.raises(ValueError):
            g.resolve_chance(bad)
        assert g.current() == pending  # still waiting on the reshuffle, nothing changed
    assert g.state.decks[0] == DeckState([], ["x", "y"], ["z"])
    g.resolve_chance(("z", "y", "x"))
    assert g.current() is None
    assert g.state.ships[0].faceup == ["z"] and g.state.decks[0] == DeckState(["y", "x"], [], [])


def test_no_cards_anywhere_raises(stub_flow):
    g = deck_game(stub_flow, [], [], [], [DealCards(0, 1, False)])
    with pytest.raises(ValueError):
        g.current()
    with pytest.raises(ValueError):
        ReshuffleDeck(0).run(g.state, g.ctx)


def test_reshuffle_refuses_a_deck_with_cards(stub_flow):
    g = deck_game(stub_flow, ["a"], ["x"], [], [])
    with pytest.raises(ValueError):
        ReshuffleDeck(0).run(g.state, g.ctx)
