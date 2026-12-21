"""The public log: what happened, told from what each player may see, with the round and phase of each line."""

from __future__ import annotations

import json
from collections import Counter

from armada.display.config import load_display_config
from armada.display.session import Session
from armada.engine.observation import observe
from armada.rules.attack import ATTACK
from armada.rules.flow.end import OVER
from armada.view.log import ENTRY_FIELDS, PublicLog, changes

RS = "amg-1.6.0"
SCEN = "core_learn"
SEEDS = (1, 2, 3)
PLAYERS = (0, 1)


def played(seed: int):
    """A whole game between random bots with its log kept: (session, log, attacks seen, positions)."""
    s = Session.new(RS, SCEN, seed, ("random", "random"), load_display_config())
    s.game.current()
    log = PublicLog(s.game)
    attacks, pools = [], []
    last = None
    while s.game.current() is not None and not s.game.is_over():
        if not s.advance():
            break
        log.advance(s.game)
        a = s.game.state.bindings.get(ATTACK)
        if a is not None and (last is None or (last.attacker, last.attacking_zone) != (a.attacker, a.attacking_zone)):
            attacks.append(a)
        if a is not None and a.pool and (last is None or not last.pool):
            pools.append(a.pool)
        last = a
    return s, log, attacks, pools


def test_every_line_has_its_round_and_phase_and_its_kinds_fields():
    seen: Counter[str] = Counter()
    for seed in SEEDS:
        s, log, _, _ = played(seed)
        for player in PLAYERS:
            entries = log.entries(player)
            json.dumps(entries)
            rounds = [e["round"] for e in entries]
            assert rounds == sorted(rounds) and rounds[0] == 1
            assert rounds[-1] <= s.ctx.ruleset.rules.rounds
            for e in entries:
                assert isinstance(e["round"], int) and isinstance(e["phase"], str) and e["phase"] != OVER
                required, optional = ENTRY_FIELDS[e["kind"]]
                fields = set(e) - {"kind", "round", "phase"}
                assert set(required) <= fields <= set(required) | set(optional), e
                seen[e["kind"]] += 1
    wanted = {"round_started", "phase_started", "ship_activated", "ship_moved", "attack_declared", "dice_rolled",
              "accuracy_spent", "defense_token_spent", "damage_totaled", "shields_lost", "hull_damaged",
              "command_token_gained", "command_token_spent", "command_resolved", "speed_changed", "score_changed",
              "dial_set", "dial_revealed", "damage_card_dealt", "ship_destroyed"}
    assert wanted <= set(seen), sorted(wanted - set(seen))
    assert set(seen) <= set(ENTRY_FIELDS)


def test_both_players_read_the_same_log_but_for_the_others_dials():
    for seed in SEEDS:
        s, log, _, _ = played(seed)
        owner = {ship.uid: ship.owner for ship in s.game.state.ships}

        def public(entries):
            return [{k: v for k, v in e.items() if not (e["kind"] == "dial_set" and k == "command")} for e in entries]

        mine, theirs = log.entries(0), log.entries(1)
        assert public(mine) == public(theirs)
        for player, entries in zip(PLAYERS, (mine, theirs)):
            dials = [e for e in entries if e["kind"] == "dial_set"]
            assert dials and all(("command" in e) == (owner[e["ship"]] == player) for e in dials)


def test_the_log_agrees_with_the_game():
    for seed in SEEDS:
        s, log, attacks, pools = played(seed)
        state = s.game.state
        entries = log.entries(0)
        by_kind: dict[str, list[dict]] = {}
        for e in entries:
            by_kind.setdefault(e["kind"], []).append(e)

        declared = by_kind["attack_declared"]
        assert [(e["attacker"], e["attacking_zone"], e["defender"], e["defending_zone"], e["range"], e["obstructed"])
                for e in declared] == [(a.attacker, a.attacking_zone, a.defender, a.defending_zone, a.range,
                                        a.obstructed) for a in attacks]
        rolled = [[(d["color"], d["face"]) for d in e["pool"]] for e in by_kind["dice_rolled"]]
        assert rolled == [list(p) for p in pools]

        # shields: what the log says each change left is what the ship has at the end
        last_shields = {}
        for e in entries:
            if e["kind"] in ("shields_lost", "shields_gained"):
                assert e["amount"] > 0
                last_shields[e["ship"], e["zone"]] = e["shields"]
            if e["kind"] == "shields_moved":
                last_shields.pop((e["ship"], e["from_zone"]), None)
                last_shields.pop((e["ship"], e["to_zone"]), None)
        for (uid, zone), left in last_shields.items():
            assert state.ships[uid].shields[zone] == left
        # hull: every card dealt is counted once
        dealt = Counter(e["ship"] for e in by_kind["damage_card_dealt"])
        hull: Counter[int] = Counter()
        for e in by_kind["hull_damaged"]:
            hull[e["ship"]] += e["amount"]
            if "zone" in e:
                assert e["attack"] and e["zone"] in s.ctx.ruleset.rules.hull_zones
        assert hull == dealt
        # where ships went, how fast, and the score
        for ship in state.ships:
            moves = [e for e in by_kind["ship_moved"] if e["ship"] == ship.uid]
            if moves:
                assert moves[-1]["to"] == list(ship.pose)
                assert all(a["to"] == b["from"] for a, b in zip(moves, moves[1:]))
        for p in state.players:
            scored = [e for e in by_kind.get("score_changed", []) if e["player"] == p.index]
            assert (scored[-1]["score"] if scored else 0) == p.score
        assert len(by_kind["ship_destroyed"]) == sum(ship.destroyed for ship in state.ships)
        assert [e["round"] for e in by_kind["round_started"]] == list(range(1, state.round + 1))
        activated = Counter((e["round"], e["ship"]) for e in by_kind["ship_activated"])
        assert activated and set(activated.values()) == {1}  # a ship activates once a round


def test_changes_is_a_function_of_two_observations():
    s = Session.new(RS, SCEN, 1, ("random", "random"), load_display_config())
    s.game.current()
    first = observe(s.game, 0)
    opening = changes(s.ctx, None, first)
    assert [e["kind"] for e in opening] == ["round_started", "phase_started"]
    assert all((e["round"], e["phase"]) == (first.round, first.phase) for e in opening)
    assert changes(s.ctx, first, first) == []
