"""No view of a game room holds what its player may not know (modelled on tests/engine/test_observation.py).

Hidden: the opponent's unrevealed dials, the identity of every face-down damage card (from everyone, its owner
included) and the order of the damage deck. Two checks after every answer of whole games:

* by name: the opponent's ships show no dials, their dial events carry no command, and a damage card id that has
  never been shown face up appears nowhere in the view's JSON;
* by indifference: the view is exactly the same when everything hidden from the player is replaced by something
  else, so it cannot depend on it. This covers what cannot be checked by name (a command or a card id is also a
  word the view may rightly use for the player's own dials and for face-up cards).

What the game table reads is held to both: the attack being resolved (public: the same for both players, and the
engine's own state), the options' payloads (only ever the viewer's own, or of a decision not hidden), the rules
and measures (the same in every view) and the log. The log is kept by the room as the game goes, so replacing
the room's game does not reach it: its lines are checked by name, and its making is checked for indifference
where it is made, by ``changes`` over the player's observations of the games before and after each step with
everything hidden replaced in both.
"""

from __future__ import annotations

import copy
import dataclasses
import json
import random

import pytest

from armada.engine.game import Game
from armada.engine.observation import observe
from armada.engine.steps import Decision
from armada.rules.attack import ATTACK, DAMAGE_CARD_DEALT, FACEDOWN, FACEUP
from armada.rules.compiler import load_ruleset
from armada.rules.flow.command_phase import DIAL_SET
from armada.rules.flow.maneuver import COURSE
from armada.scenarios.scenario import load_scenario, scenario_to_toml
from armada.view.log import attack_damage, changes
from armada.view.spots import preview_spot
from armada.web.room import GameRoom
from tests.squadrons import every_card_scenario

RS = "amg-1.6.0"
BOT = "random"
SEEDS = (1, 2, 3)
PLAYERS = (0, 1)
COMPILED = load_ruleset(RS)
SCENARIO = load_scenario("core_learn")
NAMES = {0: "Relentless", 1: "Tantive IV"}  # one ship of each side: names are public once the game is on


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


# What the views show beyond the position: each must come up in the games played, or its check checked nothing.
TABLE = ("attack", "dice", "payloads", "log_attack", "log_attack_ended", "log_dials", "log_facedown", "log_steps",
         "log_sensitive")


def check_log(room: GameRoom, player: int, log: list[dict], seen: dict[str, int]) -> None:
    """By name: the log tells the opponent's dials only as set, and a face-down card only as dealt."""
    s = room.game.state
    commands = room.game.ctx.ruleset.rules.commands
    for e in log:
        assert {"kind", "round", "phase"} <= set(e)
        if e["kind"] == DIAL_SET and s.ships[e["ship"]].owner != player:
            assert set(e) == {"kind", "round", "phase", "ship"}
            assert not [c for c in commands if json.dumps(c) in json.dumps(e)], e
            seen["log_dials"] += 1
        if e["kind"] == DAMAGE_CARD_DEALT and e["face"] == FACEDOWN:
            assert set(e) == {"kind", "round", "phase", "ship", "face"}
            seen["log_facedown"] += 1
        seen["log_attack"] += e["kind"] == "dice_rolled"
        seen["log_attack_ended"] += e["kind"] == "attack_ended"


def check_step_between(before: Game, after: Game, rng: random.Random, seen: dict[str, int],
                       logs: list[list[dict]]) -> None:
    """The lines the log gains in the step from ``before`` to ``after`` are the same with everything hidden
    replaced, before and after: the log is made of nothing its reader may not know. ``logs`` gathers them (the
    damage of the attack in progress is worked out from them, as the room's log does)."""
    for player in PLAYERS:
        suffered = attack_damage(logs[player])
        told = changes(after.ctx, observe(before, player), observe(after, player), suffered)
        other = changes(after.ctx, observe(perturbed(before, player, rng), player),
                        observe(perturbed(after, player, rng), player), suffered)
        assert told == other
        logs[player] += told
        seen["log_steps"] += bool(told)
        # the check above can fail: replacing what the player may see (their own dial's command) changes the lines
        if any(e["kind"] == DIAL_SET and "command" in e for e in told):
            shown = changes(after.ctx, observe(before, player), observe(perturbed(after, 1 - player, rng), player))
            assert shown != told
            seen["log_sensitive"] += 1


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
            assert shown["given_name"] == NAMES.get(ship.uid)
        for e in scene["events"]:
            if e["kind"] == DIAL_SET and s.ships[e["data"][0]].owner != player:
                assert not [c for c in commands if json.dumps(c) in json.dumps(e)], e

        # face-down damage cards and the deck
        assert "facedown" not in set(keys(view))
        leaked = [c for c in secret_cards if json.dumps(c) in text]
        assert not leaked, leaked
        seen["facedown"] += any(ship.facedown for ship in s.ships)

        # the log
        check_log(room, player, view["log"], seen)

        # the attack is public: the engine's state, the same for both players
        attack = s.bindings.get(ATTACK)
        assert (scene["attack"] is None) == (attack is None)
        if attack is not None:
            assert scene["attack"] == room.view(1 - player)["scene"]["attack"]
            assert [(d["color"], d["face"]) for d in scene["attack"]["pool"]] == list(attack.pool)
            assert "deferred" not in scene["attack"]
            seen["attack"] += 1
            seen["dice"] += bool(attack.pool)
        assert scene["rules"] == room.view(1 - player)["scene"]["rules"]
        assert scene["measures"] == room.view(1 - player)["scene"]["measures"]

        # a decision hidden from the opponent, and the course tool
        if isinstance(p, Decision):
            mine = p.player == player
            if p.hidden_from_opponent and not mine:
                assert scene["pending"]["options"] is None and "options" not in view
                assert "payload" not in set(keys(view))  # no option of anyone's, so no payload either
                seen["hidden_decision"] += 1
            else:
                assert all({"payload", "kind"} <= set(o) for o in scene["pending"]["options"])
                seen["payloads"] += 1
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


def check_squadrons(room: GameRoom, rng: random.Random, seen: dict[str, int]) -> None:
    """Squadrons hide nothing: both players are told the same of them, and of the spot asked for. What a spot of the
    player asked would do depends on nothing hidden from them."""
    shown = [room.view(player)["scene"] for player in PLAYERS]
    assert shown[0]["squadrons"] == shown[1]["squadrons"]
    asked = shown[0]["pending"]
    if asked is None:
        return
    assert (asked["open"], asked["spot"]) == (shown[1]["pending"]["open"], shown[1]["pending"]["spot"])
    seen["engaged"] += any(s["engaged"] for s in shown[0]["squadrons"])
    if asked["open"]:
        spot = rng.choice(asked["options"])
        game = perturbed(room.game, asked["player"], rng)
        assert preview_spot(room.game, spot["x"], spot["y"]) == preview_spot(game, spot["x"], spot["y"])
        seen["spots"] += 1


@pytest.mark.parametrize("scenario, seeds", [(SCENARIO, SEEDS), (every_card_scenario(0), SEEDS[:1])],
                         ids=["ships", "squadrons"])
def test_views_never_hold_hidden_info(scenario, seeds):
    squadrons = ("engaged", "spots") if any(scenario.squadrons) else ()
    seen = dict.fromkeys(("opponent_dials", "facedown", "hidden_decision", "course", "sensitive", *TABLE, *squadrons),
                         0)
    for seed in seeds:
        room = GameRoom(COMPILED, scenario, scenario_to_toml(scenario), seed, (BOT, BOT), names=NAMES)
        rng = random.Random(seed)
        check_views(room, rng, seen)
        logs = [changes(room.game.ctx, None, observe(room.game, player)) for player in PLAYERS]
        while not room.over:
            before = room.game.clone()
            taken = len(before.state.history)
            room.bot_move()
            check_views(room, rng, seen)
            if squadrons:
                check_squadrons(room, rng, seen)
            # the room took the bot's answer and then every step nobody chooses: the log's steps, one by one
            for answer in room.game.state.history[taken:]:
                step = before.clone()
                step.resolve_chance(answer) if not isinstance(step.current(), Decision) else step.apply(answer)
                check_step_between(before, step, rng, seen, logs)
                before = step
        # the log the room sends is those lines and no others: what was checked is what a browser gets
        assert [room.view(player)["log"] for player in PLAYERS] == logs
    assert all(seen.values()), seen  # every kind of hidden thing came up in these games
