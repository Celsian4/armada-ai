"""No view of a game room holds what its player may not know (modelled on tests/engine/test_observation.py).

Hidden: the opponent's unrevealed dials, the identity of every face-down damage card (from everyone, its owner
included) and the order of the damage deck. Two checks after every answer of whole games:

* by name: the opponent's ships show no dials, their dial events carry no command, and a damage card id that has
  never been shown face up appears nowhere in the view's JSON;
* by indifference: the view is exactly the same when everything hidden from the player is replaced by something
  else, so it cannot depend on it. This covers what cannot be checked by name (a command or a card id is also a
  word the view may rightly use for the player's own dials and for face-up cards).
"""

from __future__ import annotations

import copy
import dataclasses
import json
import random

from armada.engine.game import Game
from armada.engine.steps import Decision
from armada.rules.attack import DAMAGE_CARD_DEALT, FACEUP
from armada.rules.compiler import load_ruleset
from armada.rules.flow.command_phase import DIAL_SET
from armada.rules.flow.maneuver import COURSE
from armada.scenarios.scenario import load_scenario, scenario_to_toml
from armada.web.room import GameRoom

RS = "amg-1.6.0"
BOT = "random"
SEEDS = (1, 2, 3)
PLAYERS = (0, 1)
COMPILED = load_ruleset(RS)
SCENARIO = load_scenario("core_learn")
TEXT = scenario_to_toml(SCENARIO)


def perturbed(g: Game, player: int, rng: random.Random) -> Game:
    """A clone differing from ``g`` in everything ``player`` may not know: dials, hidden cards, hidden events."""
    g = g.clone()
    s = g.state
    commands = g.ctx.ruleset.rules.commands
    for ship in s.ships:
        if ship.owner != player:
            ship.dials[:] = [rng.choice([c for c in commands if c != d]) for d in ship.dials]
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
    return g


def view_over(room: GameRoom, game: Game, player: int) -> dict:
    """``room``'s view for ``player`` if its game were ``game`` (the room keeps its game in ``_game``)."""
    other = copy.copy(room)
    other._game = game
    assert other.game is game and room.game is not game
    return other.view(player)


def keys(x):
    """Every dict key inside ``x``."""
    if isinstance(x, dict):
        for k, v in x.items():
            yield k
            yield from keys(v)
    elif isinstance(x, list):
        for v in x:
            yield from keys(v)


def never_shown(g: Game) -> set[str]:
    """Card ids lying hidden (face down or in the deck) of which no copy has ever been public."""
    s = g.state
    hidden = {c for deck in s.decks for c in deck.draw + deck.discard_facedown}
    hidden |= {c for ship in s.ships for c in ship.facedown}
    shown = {c for deck in s.decks for c in deck.discard_faceup} | {c for ship in s.ships for c in ship.faceup}
    shown |= {e.data[2] for e in s.events if e.kind == DAMAGE_CARD_DEALT and e.data[1] == FACEUP}
    return hidden - shown


def check_views(room: GameRoom, rng: random.Random, seen: dict[str, int]) -> None:
    g = room.game
    s = g.state
    commands = g.ctx.ruleset.rules.commands
    p = g.current()
    secret_cards = never_shown(g)
    for player in PLAYERS:
        view = room.view(player)
        text = json.dumps(view)
        scene = view["scene"]

        # the opponent's dials
        for ship, shown in zip(s.ships, scene["ships"]):
            assert shown["uid"] == ship.uid
            if ship.owner != player:
                assert shown["dials"] is None
                seen["opponent_dials"] += bool(ship.dials)
            assert shown["dial_count"] == len(ship.dials)
        for e in scene["events"]:
            if e["kind"] == DIAL_SET and s.ships[e["data"][0]].owner != player:
                assert not [c for c in commands if json.dumps(c) in json.dumps(e)], e

        # face-down damage cards and the deck
        assert "facedown" not in set(keys(view))
        leaked = [c for c in secret_cards if json.dumps(c) in text]
        assert not leaked, leaked
        seen["facedown"] += any(ship.facedown for ship in s.ships)

        # a decision hidden from the opponent, and the course tool
        if isinstance(p, Decision):
            mine = p.player == player
            if p.hidden_from_opponent and not mine:
                assert scene["pending"]["options"] is None and "options" not in view
                seen["hidden_decision"] += 1
            if p.kind == COURSE:
                assert ("course" in view) == mine
                seen["course"] += 1
            else:
                assert "course" not in view

        # nothing hidden changes the view
        assert view_over(room, perturbed(g, player, rng), player) == view
    # the check above can fail: a change the player may see does change the view
    if any(ship.dials for ship in s.ships):
        owner = next(ship.owner for ship in s.ships if ship.dials)
        assert view_over(room, perturbed(g, 1 - owner, rng), owner) != room.view(owner)
        seen["sensitive"] += 1


def test_views_never_hold_hidden_info():
    seen = dict.fromkeys(("opponent_dials", "facedown", "hidden_decision", "course", "sensitive"), 0)
    for seed in SEEDS:
        room = GameRoom(COMPILED, SCENARIO, TEXT, seed, (BOT, BOT))
        rng = random.Random(seed)
        check_views(room, rng, seen)
        while not room.over:
            room.bot_move()
            check_views(room, rng, seen)
    assert all(seen.values()), seen  # every kind of hidden thing came up in these games
