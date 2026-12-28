"""Whole-game invariants: random scenarios, random seats, every invariant checked after every answer.

The games of ``test_game_invariants`` use the three ships of the learning scenario. Those of
``test_every_card_plays_and_replays`` deal every playable card out to fleets, with every feature on and with the
features added for them off, and replay each game's record. The last games also have squadrons, which move
and attack, in the Squadron phase and by the Squadron command, and which ships move over; in some of them
every squadron card flies once, so every keyword is there: under both rulesets and every combination of the
switches that squadrons meet.
"""

import dataclasses
import itertools
import math
import random
from functools import lru_cache

import pytest
from hypothesis import given, settings
from hypothesis import strategies as st

from armada.data.cards import load_ship_card
from armada.data.config import PlayArea, load_measurements, playable_ship_ids
from armada.data.squadrons import load_squadron_card, squadron_ids, squadron_keywords
from armada.engine.observation import determinize, observe
from armada.engine.records import INLINE_SCENARIO, GameRecord, make_record, replay
from armada.engine.setup import new_game
from armada.engine.steps import Chance
from armada.geometry.primitives import circle_overlaps_polygon
from armada.rules.attack import ATTACK, ROLL, attack_state
from armada.rules.blocks import CHOOSE_NONE
from armada.rules.compiler import load_ruleset
from armada.rulesets.loader import list_features
from armada.scenarios.random_scenario import random_scenario
from armada.scenarios.scenario import load_scenario
from armada.rules.flow.damage import is_held
from armada.rules.flow.ship_phase import ACTIVATE_SHIP, PASS
from armada.rules.flow.attack import NO_MORE
from armada.rules.flow.squadron_activation import ACTIVE_SQUADRON, SQUADRON_ACTION, SQUADRON_MOVE
from armada.rules.flow.squadron_command import COMMAND_SQUADRON, in_command_range
from armada.rules.flow.squadron_overlap import PLACE_SQUADRON, PlaceOverlapped, PlaceSquadron
from armada.rules.flow.squadron_phase import ACTIVATE_SQUADRON
from armada.rules.keywords import RAID_TOKEN_GAINED
from armada.rules.windows import DONE
from armada.seats.random_seat import RandomSeat
from tests.squadrons import crowd_cards, scatter_squadrons

RS = "amg-1.6.0"
RULESET = load_ruleset(RS)
BASE = load_scenario("core_learn")
FLEETS = tuple(tuple(p.card_id for p in f) for f in BASE.fleets)
KINDS = tuple(o[0] for o in BASE.obstacles)
PA = PlayArea.from_preset(load_measurements(), "core")
TOKEN_STATES = ("ready", "exhausted", "discarded")
# The switches added with the larger catalog: off, its ships play without their new tokens and flotilla rules.
NEW_FEATURES = ("scatter_token", "contain_token", "salvo_token", "flotillas")
RULESETS = {"all_on": {f.name: True for f in list_features(RS)}}
RULESETS["new_off"] = RULESETS["all_on"] | dict.fromkeys(NEW_FEATURES, False)
FAST = settings(max_examples=20, deadline=None, derandomize=True)
SLOW = settings(max_examples=200, deadline=None, derandomize=True)


def snapshot(g):
    """Everything in the state that can differ, with the rng reduced to its state."""
    s = g.state
    fields = {f.name: getattr(s, f.name) for f in dataclasses.fields(s) if f.name != "rng"}
    fields["rng"] = s.rng.getstate()
    return fields


def end_state(g):
    """``snapshot`` for two games built apart. A replay is fed the recorded dice and deals, so its rng is left
    where it started; obstacles are new objects that compare by identity, so they are compared as written."""
    fields = snapshot(g)
    del fields["rng"]
    fields["obstacles"] = repr(fields["obstacles"])
    return fields


def check_state(g, ctx, tracker):
    s = g.state
    assert s.round <= ctx.ruleset.rules.rounds
    commands = set(ctx.ruleset.rules.commands)
    for ship in s.ships:
        card = ctx.cards[ship.card_id]
        assert set(ship.shields) == set(card.shields)
        for zone, value in ship.shields.items():
            assert 0 <= value <= card.shields[zone], (ship.uid, zone, value)
        # A destroyed ship's tokens are removed (see damage.py); a live ship keeps its card's tokens.
        assert [t for t, _ in ship.tokens] == ([] if ship.destroyed else list(card.defense_tokens))
        assert all(state in TOKEN_STATES for _, state in ship.tokens)
        assert len(ship.dials) <= card.command
        assert set(ship.dials) <= commands
        assert set(ship.raid_tokens) <= commands and len(set(ship.raid_tokens)) == len(ship.raid_tokens)
        if ship.destroyed:
            assert not ship.dials and not ship.command_tokens and not ship.raid_tokens, ship.uid
    for squadron in s.squadrons:
        card = ctx.squadron_cards[squadron.card_id]
        # One whose hull is gone is destroyed, unless its destruction waits for its answer to the attack in progress.
        assert 0 <= squadron.hull <= card.hull
        waits = is_held(s, squadron.uid) and ATTACK in s.bindings
        assert not squadron.hull if squadron.destroyed else squadron.hull or waits
        assert [t for t, _ in squadron.tokens] == ([] if squadron.destroyed else list(card.defense_tokens))
    tracker.check(s)
    # clone equals original, and its pending question matches
    c = g.clone()
    assert snapshot(c) == snapshot(g)
    assert c.current() == g.current()
    for player in (0, 1):
        g.observe(player)


class ActivationTracker:
    """Counts activations independently of ``ship.activated``: each ``activate_ship`` answer that names a ship
    is one activation start. Per round, no ship starts twice; the ships flagged activated never shrink and are
    the ships that started, less those destroyed during their own activation (never marked) and the one in progress."""

    def __init__(self):
        self.round = None
        self.starts = {}
        self.flagged = 0

    def note_answer(self, g, pending, payload):
        if pending.kind == ACTIVATE_SHIP and payload != PASS:
            uid = payload[1]
            self.starts[uid] = self.starts.get(uid, 0) + 1
            assert self.starts[uid] == 1, f"ship {uid} started a second activation in round {g.state.round}"

    def check(self, s):
        if s.round != self.round:  # a new round: the status phase cleared the flags
            self.round, self.flagged = s.round, 0
            self.starts = {}
            return
        flagged = {x.uid for x in s.ships if x.activated}
        assert len(flagged) >= self.flagged, "activated flags were cleared within a round"
        self.flagged = len(flagged)
        assert flagged <= set(self.starts)
        # Started but not flagged: ships destroyed in their own activation, plus the one activation in progress.
        pending = {uid for uid in set(self.starts) - flagged if not s.ships[uid].destroyed}
        assert len(pending) <= 1, pending

def note_reached(g, pending, payload, reached):
    """Add to ``reached`` what this answer shows the game got to: a salvo attack, or the type of a token spent."""
    attack = g.state.bindings.get(ATTACK)
    if attack is not None and attack.kind == "salvo":
        reached.add("salvo_attack")
    if pending.kind == "spend_defense_token" and payload[0] == "token":
        reached.add(g.state.ships[attack_state(g.state).defender].tokens[payload[1]][0])


class SquadronTracker:
    """Counts squadron activations and placements, and checks where the bases are, by plain distances of its own: after
    every answer, once the game has run on to its next question, all are on the table and none overlaps a ship or
    another base. Only squadrons under a ship that still wait to be placed beside it are off the table meanwhile."""

    def __init__(self):
        self.started = set()  # (round, uid)
        self.commanded = 0  # of those, the ones a Squadron command activated
        self.moved = 0  # moves to another place
        self.placed = 0

    def note_answer(self, g, pending, payload):
        """Before the answer: count what it is about."""
        if pending.kind in (ACTIVATE_SQUADRON, COMMAND_SQUADRON) and payload != NO_MORE:
            self.commanded += pending.kind == COMMAND_SQUADRON
            start = g.state.round, payload[1]
            assert start not in self.started, f"squadron {payload[1]} activated twice in round {g.state.round}"
            self.started.add(start)
        elif pending.kind == SQUADRON_MOVE:
            squadron = next(s for s in g.state.squadrons if s.uid == dict(pending.context)["squadron"])
            self.moved += squadron.centre != payload[1:]
        elif pending.kind == PLACE_SQUADRON:
            self.placed += 1

    def check(self, g):
        m, area = g.ctx.measurements, g.ctx.play_area
        radius, eps = m.squadron_base.radius_mm, m.epsilon_mm
        waiting = {uid for step in g.state.stack if isinstance(step, (PlaceOverlapped, PlaceSquadron))
                   for uid in step.waiting}
        in_play = [s for s in g.state.squadrons if not s.destroyed and s.uid not in waiting]
        bases = [ship.placed(g.ctx.shapes).base for ship in g.state.ships if not ship.destroyed]
        for i, squadron in enumerate(in_play):
            (x, y), edge = squadron.centre, radius - eps
            assert edge <= x <= area.width_mm - edge and edge <= y <= area.depth_mm - edge
            for other in in_play[:i]:
                assert math.dist(squadron.centre, other.centre) >= 2 * radius - eps
            for base in bases:
                assert not circle_overlaps_polygon(squadron.centre, radius, base, eps)


def play_checked(seed, scenario=None, ruleset=RULESET, reached=None, squadrons=None):
    """A whole random-seat game, checked after every answer: of ``scenario``, or of a random one of the three
    ships."""
    scenario = scenario or random_scenario(RS, FLEETS, PA, random.Random(seed), KINDS)
    g = new_game(ruleset, scenario, seed, auto_single=False)  # every answer reaches the tracker
    seats = (RandomSeat(seed), RandomSeat(seed + 1))
    tracker = ActivationTracker()
    squadrons = squadrons or SquadronTracker()
    check_state(g, g.ctx, tracker)
    while (pending := g.current()) is not None:
        if isinstance(pending, Chance):
            g.resolve_chance()
        else:
            payload = seats[pending.player].choose(g.observe(pending.player), pending)
            tracker.note_answer(g, pending, payload)
            squadrons.note_answer(g, pending, payload)
            if reached is not None:
                note_reached(g, pending, payload, reached)
            g.apply(payload)
        check_state(g, g.ctx, tracker)
        squadrons.check(g)
    ctx = g.ctx
    lost = ([(x.owner, ctx.cards[x.card_id].points) for x in g.state.ships if x.destroyed]
            + [(x.owner, ctx.squadron_cards[x.card_id].points) for x in g.state.squadrons if x.destroyed])
    score = [sum(points for owner, points in lost if owner != p) for p in (0, 1)]
    assert [x.score for x in g.state.players] == score
    r = g.result()
    floor = ctx.ruleset.scoring.fleet_wipe_floor
    if floor is None:
        assert list(r.scores) == score
    else:
        assert all(rs >= sc for rs, sc in zip(r.scores, score))
        assert all(rs == sc or rs == floor for rs, sc in zip(r.scores, score))
    assert r.winner in (0, 1)
    assert g.state.round <= ctx.ruleset.rules.rounds
    return g


def deal_fleets(seed=0):
    """Every playable card once, shuffled and dealt out as pairs of two-ship fleets, one pair per game."""
    cards = playable_ship_ids()
    random.Random(seed).shuffle(cards)
    per_side = 2
    per_game = 2 * per_side
    cards += cards[:-len(cards) % per_game]  # the last game is filled up from the start of the deck
    return tuple((tuple(cards[i:i + per_side]), tuple(cards[i + per_side:i + per_game]))
                 for i in range(0, len(cards), per_game))


DEALT = deal_fleets()


def test_dealt_fleets_hold_every_playable_card():
    assert {card for game in DEALT for fleet in game for card in fleet} == set(playable_ship_ids())


def test_new_off_switches_off_exactly_the_new_features():
    assert set(NEW_FEATURES) <= set(RULESETS["all_on"])
    ruleset = load_ruleset(RS, features=RULESETS["new_off"])
    assert {name for name, on in ruleset.raw.features if not on} == set(NEW_FEATURES)


@lru_cache(maxsize=None)
def play_dealt(game, switches):
    """Dealt game ``game`` under ``switches``, played once: the ruleset, scenario, finished game and what it
    reached (``note_reached``)."""
    ruleset = load_ruleset(RS, features=RULESETS[switches])
    scenario = random_scenario(RS, DEALT[game], PA, random.Random(game), KINDS)
    reached = set()
    played = play_checked(game, scenario, ruleset, reached)
    return ruleset, scenario, played, frozenset(reached)


def test_the_dealt_games_reach_the_new_tokens():
    reached = frozenset().union(*(play_dealt(game, "all_on")[3] for game in range(len(DEALT))))
    assert {"salvo_attack", "contain", "scatter"} <= reached


@pytest.mark.parametrize("switches", RULESETS)
@pytest.mark.parametrize("game", range(len(DEALT)))
def test_every_card_plays_and_replays(game, switches):
    ruleset, scenario, played, _ = play_dealt(game, switches)
    assert played.is_over()
    record = make_record(played, ruleset, INLINE_SCENARIO, game)
    again = replay(GameRecord.from_json(record.to_json()), scenario)
    assert again.result() == record.result
    assert end_state(again) == end_state(played)


@given(st.integers(0, 2**32))
@FAST
def test_game_invariants(seed):
    play_checked(seed)


@pytest.mark.slow
@given(st.integers(0, 2**32))
@SLOW
def test_game_invariants_many(seed):
    play_checked(seed)


def test_tracker_catches_a_second_activation_with_the_flag_still_set():
    class P:
        kind = ACTIVATE_SHIP

    g = new_game(RULESET, random_scenario(RS, FLEETS, PA, random.Random(0), KINDS), 0)
    t = ActivationTracker()
    t.note_answer(g, P, ("ship", 0))
    with pytest.raises(AssertionError, match="second activation"):
        t.note_answer(g, P, ("ship", 0))


# ---- games with squadrons ----

SIZES = ((3, 5), (6, 6), (4, 0))  # squadrons of each player


def squadron_game(seed, sizes):
    pick = random.Random(seed)
    return scatter_squadrons(random_scenario(RS, FLEETS, PA, pick, KINDS), sizes, pick)


@lru_cache(maxsize=None)
def play_squadron_game(seed, sizes):
    """The scenario and the finished game, played once."""
    scenario, tracker = squadron_game(seed, sizes), KeywordTracker()
    played = play_checked(seed, scenario, squadrons=tracker)
    assert played.is_over() and tracker.moved > 0
    return scenario, played, tracker


def test_squadrons_attack_squadrons_and_ships_in_these_games():
    seen = set()
    for sizes in SIZES:
        for seed in range(3):
            scenario, played, _ = play_squadron_game(seed, sizes)
            game, ships = new_game(RULESET, scenario, seed, auto_single=False), len(played.state.ships)
            for payload in played.state.history:
                if isinstance(game.current(), Chance):
                    game.resolve_chance(payload)
                else:
                    game.apply(payload)
                attack = game.state.bindings.get(ATTACK)
                if attack is not None:
                    seen.add((attack.kind, attack.attacker < ships, attack.defender < ships))
    assert {("squadron", False, False), ("squadron", False, True), ("ship", True, False)} <= seen


def test_ships_command_squadrons_in_these_games():
    assert sum(play_squadron_game(seed, sizes)[2].commanded for sizes in SIZES for seed in range(3)) > 0


def test_ships_move_over_squadrons_in_these_games():
    assert sum(play_squadron_game(seed, sizes)[2].placed for sizes in SIZES for seed in range(3)) > 0


def test_every_combination_of_the_switches_about_attacks_plays_with_squadrons():
    for i, (effects, salvo) in enumerate(itertools.product((False, True), repeat=2)):
        ruleset = load_ruleset(RS, features={"damage_effects": effects, "salvo_token": salvo})
        pick = random.Random(i)
        scenario = scatter_squadrons(random_scenario(RS, DEALT[i], PA, pick, KINDS), (5, 5), pick)
        played = play_checked(i, scenario, ruleset)
        again = replay(GameRecord.from_json(make_record(played, ruleset, INLINE_SCENARIO, i).to_json()), scenario)
        assert end_state(again) == end_state(played)


# Every squadron card once: fleets of a ship of each faction, and which of the faction's cards fly with it.
EVERY_CARD = (("gladiator-i-class-star-destroyer", "assault-frigate-mark-ii-a", slice(0, None, 2)),
              ("gladiator-i-class-star-destroyer", "assault-frigate-mark-ii-a", slice(1, None, 2)),
              ("munificent-class-comms-frigate", "acclamator-i-class-assault-ship", slice(None)))


class KeywordTracker(SquadronTracker):
    """Notes what the keywords did too (``reached``) and which kinds were asked (``asked``), and checks what holds of
    every question: each suggested spot is legal, and a game made from what a player sees looks the same to that
    player."""

    def __init__(self):
        super().__init__()
        self.reached = set()
        self.asked = set()

    def note_answer(self, g, pending, payload):
        super().note_answer(g, pending, payload)
        self.asked.add(pending.kind)
        step, context = g.state.stack[-1], dict(pending.context)
        if pending.open:
            for option in pending.options:
                step.validate(g.state, g.ctx, option.payload)
        obs = g.observe(pending.player)
        assert observe(determinize(obs, g.ctx, random.Random(0), auto_single=False), pending.player) == obs
        if pending.kind == "reroll_dice" and payload != DONE:
            self.reached.add("reroll")
        elif pending.kind == COMMAND_SQUADRON and payload != NO_MORE:
            if not in_command_range(g.state, g.ctx, step.ship, payload[1]):
                self.reached.add("relay")
        elif pending.kind == "block_choice" and pending.prompt == "color_in_pool" and "own" in context:
            if payload != CHOOSE_NONE:
                self.reached.add("ai_die")
        elif pending.kind == SQUADRON_ACTION and step.done and not step.by_command and payload != DONE:
            self.reached.add("rogue")
        elif pending.kind == SQUADRON_MOVE and ACTIVE_SQUADRON not in g.state.bindings:
            squadron = next(s for s in g.state.squadrons if s.uid == context["squadron"])
            if squadron.centre != payload[1:]:
                self.reached.add("cloak")

    def check(self, g):
        super().check(g)
        pending = g.current()
        if isinstance(pending, Chance) and pending.kind == ROLL:  # the dice of an attack
            self.reached.add(attack_state(g.state).kind)


# The switches that squadrons meet, and the rulesets that have them.
SQUADRON_SWITCHES = ("squadrons", "damage_effects", "salvo_token")
COMBINATIONS = [(ref, dict(zip(SQUADRON_SWITCHES, on)))
                for ref in (RS, "tournament-2025") for on in itertools.product((True, False), repeat=3)]


@lru_cache(maxsize=None)
def play_keyword_game(game, combination=0):
    """Game ``game`` of ``EVERY_CARD`` under ``COMBINATIONS[combination]``: its ruleset, its scenario, the finished game
    and its tracker. Without squadrons only its ships play."""
    *ships, part = EVERY_CARD[game]
    cards = tuple([i for i in squadron_ids() if load_squadron_card(i).faction == load_ship_card(ship).faction][part]
                  for ship in ships)
    ref, features = COMBINATIONS[combination]
    ruleset, pick = load_ruleset(ref, features=features), random.Random(game)
    scenario = random_scenario(RS, tuple((ship,) * 2 for ship in ships), PA, pick, KINDS)
    if features["squadrons"]:
        scenario = crowd_cards(scenario, cards, pick)
    tracker = KeywordTracker()
    played = play_checked(game, scenario, ruleset, squadrons=tracker)
    return ruleset, scenario, played, tracker


def test_these_fleets_hold_every_squadron_card_and_so_every_keyword():
    cards = [s.card_id for game in range(len(EVERY_CARD)) for s in play_keyword_game(game)[2].state.squadrons]
    assert sorted(cards) == squadron_ids()
    assert {name for card in cards for name, _ in load_squadron_card(card).keywords} == set(squadron_keywords())


def test_the_keywords_do_what_they_do_in_these_games():
    """No raid token is cleared in them: tests/rules/flow/test_raid_tokens.py has that."""
    games = [play_keyword_game(game, combination)[2:]
             for game in range(len(EVERY_CARD)) for combination in range(len(COMBINATIONS))]
    games += [play_squadron_game(seed, sizes)[1:] for sizes in SIZES for seed in range(3)]
    reached = set().union(*(tracker.reached | {e.kind for e in played.state.events} for played, tracker in games))
    assert {"reroll", "relay", "ai_die", "rogue", "counter", "snipe", "cloak", RAID_TOKEN_GAINED} <= reached


@pytest.mark.parametrize("combination", range(len(COMBINATIONS)))
@pytest.mark.parametrize("game", range(len(EVERY_CARD)))
def test_games_with_every_keyword_play_and_replay(game, combination):
    ruleset, scenario, played, tracker = play_keyword_game(game, combination)
    assert played.is_over()
    if played.state.squadrons:
        assert "reroll_dice" in tracker.asked
    record = make_record(played, ruleset, INLINE_SCENARIO, game)
    again = replay(GameRecord.from_json(record.to_json()), scenario)
    assert again.result() == record.result
    assert end_state(again) == end_state(played)


def test_ships_damage_and_destroy_squadrons_in_these_games():
    kinds = {e.kind for sizes in SIZES for seed in range(3) for e in play_squadron_game(seed, sizes)[1].state.events}
    assert {"squadron_damaged", "squadron_destroyed"} <= kinds


@pytest.mark.parametrize("seed", range(3))
@pytest.mark.parametrize("sizes", SIZES)
def test_games_with_squadrons_play_and_replay(sizes, seed):
    scenario, played, _ = play_squadron_game(seed, sizes)
    record = make_record(played, RULESET, INLINE_SCENARIO, seed)
    again = replay(GameRecord.from_json(record.to_json()), scenario)
    assert again.result() == record.result
    assert end_state(again) == end_state(played)


def play_on(g, seed):
    seats = (RandomSeat(seed), RandomSeat(seed + 1))
    while (pending := g.current()) is not None:
        if isinstance(pending, Chance):
            g.resolve_chance()
        else:
            g.apply(seats[pending.player].choose(g.observe(pending.player), pending))
    return snapshot(g)


def test_a_clone_in_the_middle_of_a_move_plays_on_the_same():
    """As another clone, and, from the last such moment, as the game itself."""
    g, seat, moves = new_game(RULESET, squadron_game(7, (4, 4)), 7), RandomSeat(7), 0
    while (pending := g.current()) is not None and moves < 6:
        if isinstance(pending, Chance):
            g.resolve_chance()
            continue
        if pending.kind == SQUADRON_MOVE:
            moves += 1
            copy, before = g.clone(), snapshot(g)
            ended = play_on(copy, moves)
            assert snapshot(g) == before  # nothing of the copy's game reached this one
            assert play_on(g.clone(), moves) == ended
            if moves == 6:
                assert play_on(g, moves) == ended
                return
        g.apply(seat.choose(g.observe(pending.player), pending))
    pytest.fail("the game ended before its sixth move of a squadron")
