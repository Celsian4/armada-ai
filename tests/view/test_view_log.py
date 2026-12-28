"""The public log: what happened, told from what each player may see, with the round and phase of each line."""

from __future__ import annotations

import json
from collections import Counter
from functools import lru_cache

from armada.display.config import load_display_config
from armada.display.session import Session
from armada.engine.events import Event
from armada.engine.observation import observe
from armada.engine.setup import new_game
from armada.engine.steps import Chance
from armada.rules.attack import ATTACK
from armada.rules.compiler import load_ruleset
from armada.rules.flow.end import OVER
from armada.rules.flow.squadron_activation import ActivateSquadron
from armada.seats.random_seat import RandomSeat
from armada.view.log import ENTRY_FIELDS, PublicLog, changes
from tests.rules.conftest import scratch_registry  # noqa: F401  (a fixture ``flow`` uses)
from tests.rules.flow.test_attack import (  # noqa: F401  (flow is a fixture)
    CR90, DONE, _doomed, activate, best_face, declare, facing, flow, roll, start, to_tokens,
)
from tests.rules.flow.test_raid_tokens import USE_ASSAULT, assaulting
from tests.rules.flow.test_salvo import CARRIER
from tests.squadrons import END, FAR, SMALL, die, every_card_scenario, table_game

RS = "amg-1.6.0"
SCEN = "core_learn"
SEEDS = (2, 4, 5)  # games that between them have every kind of line and a ship destroyed by an attack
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
        assert [e["attack_kind"] for e in declared] == [a.kind for a in attacks]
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


def test_a_noted_line_is_told_to_both_players_before_the_next_steps_lines():
    s = Session.new(RS, SCEN, 1, ("random", "random"), load_display_config())
    s.game.current()
    log = PublicLog(s.game)
    line = {"kind": "time_ran_out", "player": 1}
    before = [log.entries(player) for player in PLAYERS]
    noted = log.note(line)
    assert noted == [[{"kind": "time_ran_out", "round": 1, "phase": s.game.state.phase, "player": 1}]] * 2
    assert line == {"kind": "time_ran_out", "player": 1}
    s.advance()
    steps = log.advance(s.game)
    assert [log.entries(player) for player in PLAYERS] == [b + n + a for b, n, a in zip(before, noted, steps)]
    assert set(line) - {"kind"} == set(ENTRY_FIELDS["time_ran_out"][0]) and ENTRY_FIELDS["time_ran_out"][1] == ()


def test_changes_is_a_function_of_two_observations():
    s = Session.new(RS, SCEN, 1, ("random", "random"), load_display_config())
    s.game.current()
    first = observe(s.game, 0)
    opening = changes(s.ctx, None, first)
    assert [e["kind"] for e in opening] == ["round_started", "phase_started"]
    assert all((e["round"], e["phase"]) == (first.round, first.phase) for e in opening)
    assert changes(s.ctx, first, first) == []


def played_steps(seed: int):
    """A whole game between random bots, step by step: (session, log, steps), each step
    ``(attack before, attack after, defender's damage so far, the lines player 0 got for it)``."""
    s = Session.new(RS, SCEN, seed, ("random", "random"), load_display_config())
    s.game.current()
    log = PublicLog(s.game)
    steps = []

    def taken(uid: int) -> int:  # shields lost and damage cards, as the table shows them
        ship = s.game.state.ships[uid]
        card = s.ctx.cards[ship.card_id]
        return sum(card.shields.values()) - sum(ship.shields.values()) + len(ship.faceup) + len(ship.facedown)

    while s.game.current() is not None:
        was = s.game.state.bindings.get(ATTACK)
        if not s.advance():
            break
        lines = log.advance(s.game)[0]
        now = s.game.state.bindings.get(ATTACK)
        steps.append((was, now, {ship.uid: taken(ship.uid) for ship in s.game.state.ships}, lines))
    return s, log, steps


def test_every_attack_ends_in_the_log_with_the_damage_it_did():
    destroyed = damaged = 0
    for seed in SEEDS:
        s, log, steps = played_steps(seed)
        for player in PLAYERS:
            kinds = [e["kind"] for e in log.entries(player) if e["kind"] in ("attack_declared", "attack_ended")]
            assert kinds and kinds == ["attack_declared", "attack_ended"] * (len(kinds) // 2), seed
        at_declared = 0  # the defender's damage when the attack in progress was declared
        for i, (was, now, taken, lines) in enumerate(steps):
            if now is not None and was is None:
                at_declared = steps[i - 1][2][now.defender]
            if was is None or now is not None:
                continue
            # the step that ended an attack: it is told in that step's own lines
            ended = [e for e in lines if e["kind"] == "attack_ended"]
            assert len(ended) == 1, lines
            e = ended[0]
            assert (e["attacker"], e["attacking_zone"], e["defender"], e["defending_zone"]) == (
                was.attacker, was.attacking_zone, was.defender, was.defending_zone)
            assert e["destroyed"] == s.game.state.ships[was.defender].destroyed or not e["destroyed"]
            if e["destroyed"]:  # its cards have left the table: the damage is at least what it had left
                destroyed += 1
                assert e["damage"] > 0
            else:
                assert e["damage"] == taken[was.defender] - at_declared
                damaged += e["damage"] > 0
            # what else the step did to the defender is told in it too, before the attack ends
            told = [x for x in lines if x["kind"] in ("shields_lost", "hull_damaged", "defense_token_spent")]
            assert all(x["ship"] == was.defender and lines.index(x) < lines.index(e) for x in told)
    assert damaged and destroyed  # both came up in these games


def test_every_change_of_a_defense_token_is_told():
    readied = 0
    for seed in SEEDS:
        s, log, _ = played_steps(seed)
        for player in PLAYERS:
            last: dict[tuple[int, int], str] = {}
            for e in log.entries(player):
                if e["kind"] in ("defense_token_spent", "defense_token_changed"):
                    last[e["ship"], e["token_index"]] = e["state"]
                    readied += e["kind"] == "defense_token_changed" and e["state"] == "ready"
            for ship in s.game.state.ships:
                if ship.destroyed:
                    continue
                for i, (_, state) in enumerate(ship.tokens):
                    assert last.get((ship.uid, i), "ready") == state, (seed, ship.uid, i)
    assert readied


def test_a_fault_while_telling_a_step_leaves_the_log_going(monkeypatch, caplog):
    import armada.view.log as log_module

    s = Session.new(RS, SCEN, 1, ("random", "random"), load_display_config())
    s.game.current()
    log = PublicLog(s.game)
    opening = log.entries(0)
    real = log_module.changes

    def broken(*args, **kwargs):
        raise RuntimeError("a fault")

    monkeypatch.setattr(log_module, "changes", broken)
    s.advance()
    with caplog.at_level("ERROR", logger=log_module.__name__):
        added = log.advance(s.game)
    assert added == [[], []] and log.entries(0) == opening
    assert caplog.records and "a fault" in caplog.text
    monkeypatch.setattr(log_module, "changes", real)
    while not log.length(0) > len(opening):
        s.advance()
        log.advance(s.game)
    assert log.entries(0, len(opening)) == log.entries(0)[len(opening):]


def test_a_salvo_is_told_after_the_attack_it_answers(flow):  # noqa: F811
    """The step that ends the first attack declares the salvo: each attack's damage is told as its own."""
    g = start(facing(CR90, CARRIER, "close"))
    defender, attacker = _doomed(g, 1), g.state.ships[0]
    activate(g)
    declare(g)
    log = PublicLog(g)

    def step(payload=None):
        g.resolve_chance(payload) if g.current().kind == "roll" else g.apply(payload)
        g.current()
        return log.advance(g)[0]

    def told(lines, *kinds):
        return [e for e in lines if e["kind"] in kinds]

    def best():
        return tuple(best_face(g, c) for c in g.state.stack[-1].colors)

    step(best())
    while g.current().kind != "spend_defense_token":
        step(DONE)
    step(("token", next(i for i, (t, _) in enumerate(defender.tokens) if t == "salvo")))
    lines = step(DONE)
    ended, declared = told(lines, "attack_ended", "attack_declared")
    assert (ended["kind"], ended["attacker"], ended["defender"], ended["destroyed"]) == ("attack_ended", 0, 1, False)
    hull = told(lines, "hull_damaged")
    assert [(e["ship"], e["attack"], e["zone"]) for e in hull] == [(1, True, "front")]
    assert ended["damage"] == hull[0]["amount"] > 0  # the defender had no shields there
    assert (declared["kind"], declared["attack_kind"]) == ("attack_declared", "salvo")
    assert (declared["attacker"], declared["attacking_zone"], declared["defender"], declared["defending_zone"]) == (
        1, "rear", 0, "front")
    assert not told(lines, "ship_destroyed")

    shields = sum(attacker.shields.values())
    lines = step(best())
    while g.current() is not None:
        lines = step(DONE)
    (ended,) = told(lines, "attack_ended")
    lost = shields - sum(attacker.shields.values()) + len(attacker.faceup) + len(attacker.facedown)
    assert (ended["attacker"], ended["defender"], ended["damage"], ended["destroyed"]) == (1, 0, lost, False)
    assert [e["ship"] for e in told(lines, "ship_destroyed")] == [1]
    kinds = [(e["kind"], e.get("attack_kind")) for e in told(log.entries(0), "attack_declared", "attack_ended")]
    assert kinds == [("attack_ended", None), ("attack_declared", "salvo"), ("attack_ended", None)]


def test_a_token_spent_by_the_answer_that_ends_the_game_is_named(flow):  # noqa: F811
    """The defender is destroyed in the same step, so its tokens are gone from what the player sees after it."""
    g = start(facing(CR90, CR90, "close"))
    defender = _doomed(g, 1)
    defender.tokens[:] = [("brace", "ready")]  # nothing is left to ask once it is spent
    activate(g)
    declare(g)
    roll(g, lambda c: best_face(g, c))
    to_tokens(g)
    log = PublicLog(g)
    g.apply(("token", 0))
    assert g.current() is None and defender.destroyed and not defender.tokens
    (spent,) = [e for e in log.advance(g)[0] if e["kind"] == "defense_token_spent"]
    assert (spent["ship"], spent["token_index"], spent["token_type"], spent["state"]) == (1, 0, "brace", "exhausted")


# ---- games with squadrons ----

SQUADRON_GAMES = [(half, seed) for half in (0, 1) for seed in range(3)]
# The rules' own events about squadrons, and the fields their data become.
SQUADRON_EVENTS = {
    "squadron_activated": ("squadron", "by_command"), "squadron_moved": ("squadron", "from", "to"),
    "squadron_placed": ("squadron", "ship", "to"), "squadron_damaged": ("squadron", "amount", "hull"),
    "squadron_recovered": ("squadron", "amount", "hull"), "squadron_destroyed": ("squadron", "owner", "points"),
    "raid_token_gained": ("ship", "command"), "raid_tokens_cleared": ("ship", "commands"),
}


@lru_cache(maxsize=None)
def squadron_steps(half: int, seed: int):
    """A whole game between random bots with half of all squadron cards on the table: (game, both logs, steps), each
    step (attack before, attack after, hull of each squadron after, the lines of player 0)."""
    game = new_game(load_ruleset(RS), every_card_scenario(half), seed, auto_single=False)
    seats = RandomSeat(seed), RandomSeat(seed + 1)
    game.current()
    log, steps = PublicLog(game), []
    while (asked := game.current()) is not None:
        was = game.state.bindings.get(ATTACK)
        if isinstance(asked, Chance):
            game.resolve_chance()
        else:
            game.apply(seats[asked.player].choose(game.observe(asked.player), asked))
        game.current()
        lines = log.advance(game)[0]
        steps.append((was, game.state.bindings.get(ATTACK), {s.uid: s.hull for s in game.state.squadrons}, lines))
    return game, [log.entries(player) for player in PLAYERS], steps


def test_a_game_with_squadrons_is_told_without_a_fault(caplog):
    squadron_steps.cache_clear()  # so that every game's faults, if any, are logged here
    seen, attacks = Counter(), set()
    for half, seed in SQUADRON_GAMES:
        with caplog.at_level("ERROR", logger="armada.view.log"):
            game, logs, _ = squadron_steps(half, seed)
        for entries in logs:
            json.dumps(entries)
            for e in entries:
                required, optional = ENTRY_FIELDS[e["kind"]]
                fields = set(e) - {"kind", "round", "phase"}
                assert set(required) <= fields <= set(required) | set(optional), e
                seen[e["kind"]] += 1
                if e["kind"].startswith("defense_token"):
                    assert ("ship" in e) != ("squadron" in e), e
                if e["kind"] == "attack_declared":
                    attacks.add(e["attack_kind"])
        for kind, names in SQUADRON_EVENTS.items():  # every event of the rules is told, with its data by name
            told = [[e[name] for name in names] for e in logs[0] if e["kind"] == kind]
            assert told == [json.loads(json.dumps(e.data)) for e in game.state.events if e.kind == kind], kind
    assert not caplog.records, caplog.text
    assert "event" not in seen  # no event of the engine is without a name
    rare = {"raid_token_gained", "raid_tokens_cleared"}  # tests of their own
    assert set(SQUADRON_EVENTS) - rare <= set(seen), sorted(set(SQUADRON_EVENTS) - set(seen))
    assert {"ship", "squadron", "snipe", "counter"} <= attacks


def test_every_attack_with_squadrons_ends_with_the_damage_it_did():
    on_squadrons = by_squadrons = 0
    for game in SQUADRON_GAMES:
        state, logs, steps = squadron_steps(*game)[0].state, *squadron_steps(*game)[1:]
        squadrons = {s.uid for s in state.squadrons}
        kinds = [e["kind"] for e in logs[0] if e["kind"] in ("attack_declared", "attack_ended")]
        assert kinds and kinds == ["attack_declared", "attack_ended"] * (len(kinds) // 2)
        declared = None
        hull = {s.uid: squadron_steps(*game)[0].ctx.squadron_cards[s.card_id].hull for s in state.squadrons}
        at_declared: dict[int, int] = {}
        for _, _, now, lines in steps:
            for e in lines:
                if e["kind"] == "attack_declared":
                    declared = e
                    at_declared = dict(hull)
                    hull = {**hull}
                elif e["kind"] == "squadron_damaged":
                    hull[e["squadron"]] = e["hull"]
                elif e["kind"] == "squadron_recovered":
                    hull[e["squadron"]] = e["hull"]
                elif e["kind"] == "attack_ended":
                    ends = ("attacker", "attacking_zone", "defender", "defending_zone")
                    assert [e[k] for k in ends] == [declared[k] for k in ends]
                    by_squadrons += e["attacker"] in squadrons
                    if e["defender"] in squadrons:
                        on_squadrons += 1
                        assert e["damage"] == at_declared[e["defender"]] - hull[e["defender"]]
                        assert e["defending_zone"] is None
            assert hull == now  # the lines keep up with every squadron's hull
    assert on_squadrons and by_squadrons


def test_a_squadrons_defense_tokens_are_told_as_its_own():
    told = Counter()
    for game in SQUADRON_GAMES:
        played, logs, _ = squadron_steps(*game)
        last: dict[tuple[int, int], str] = {}
        for e in logs[1]:
            if e["kind"] in ("defense_token_spent", "defense_token_changed") and "squadron" in e:
                last[e["squadron"], e["token_index"]] = e["state"]
                told[e["kind"]] += 1
        for s in played.state.squadrons:
            for i, (_, state) in enumerate(s.tokens):
                assert last.get((s.uid, i), "ready") == state
    assert told["defense_token_spent"] and told["defense_token_changed"]


def test_a_counter_is_told_after_the_attack_it_answers_while_its_squadron_has_no_hull_left():
    """Its destruction waits for the counter: 0 hull, then the counter, then destroyed."""
    game = table_game([(0, SMALL, END), FAR], [(0, "x-wing-squadron", (600.0, 600.0)),
                                               (1, "tie-interceptor-squadron", (640.0, 600.0))])
    mine, other = game.state.squadrons
    other.hull = 1
    game.state.stack = [ActivateSquadron(mine.uid, by_command=False)]
    game.current()
    log, lines = PublicLog(game), []
    while (asked := game.current()) is not None:
        if isinstance(asked, Chance):
            game.resolve_chance(tuple(die(game, c, hit=1)[1] for c in game.state.stack[-1].colors))
        else:
            wanted = [o.payload for o in asked.options if o.payload in (("attack",), ("squadron", other.uid))
                      or asked.kind == "use_effect" and o.payload != DONE]
            game.apply(wanted[0] if wanted else asked.options[-1].payload)
        lines += log.advance(game)[0]
    wanted = ("attack_declared", "squadron_damaged", "attack_ended", "squadron_destroyed")
    told = [e for e in lines if e["kind"] in wanted]
    assert [(e["kind"], e.get("attack_kind", e.get("squadron", e.get("attacker")))) for e in told] == [
        ("attack_declared", "squadron"), ("squadron_damaged", other.uid), ("attack_ended", mine.uid),
        ("attack_declared", "counter"), ("squadron_damaged", mine.uid),
        ("squadron_destroyed", other.uid), ("attack_ended", other.uid)]
    assert told[1]["hull"] == 0 and told[2]["destroyed"] is False
    assert told[5]["owner"] == 1 and told[5]["points"] == game.ctx.squadron_cards[other.card_id].points


def test_a_raid_token_is_told_with_its_command():
    game, _ = assaulting("hit", "hit")
    log = PublicLog(game)
    for payload in (USE_ASSAULT, 0, "navigate"):
        game.apply(payload)
        game.current()
        lines = log.advance(game)[1]
    assert {"kind": "raid_token_gained", "round": game.state.round, "phase": game.state.phase, "ship": 1,
            "command": "navigate"} in lines


def test_clearing_raid_tokens_is_told_with_the_commands_they_were_for():
    before = table_game([(0, SMALL, END), FAR], [])
    was = before.observe(0)
    before.state.events.append(Event("raid_tokens_cleared", PLAYERS, (0, ("navigate", "repair"))))
    lines = changes(before.ctx, was, before.observe(0))
    assert lines == [{"kind": "raid_tokens_cleared", "round": was.round, "phase": was.phase, "ship": 0,
                      "commands": ["navigate", "repair"]}]


def test_a_ship_only_step_has_no_squadrons_fields():
    s, log, _ = played_steps(SEEDS[0])
    assert not any("squadron" in e for player in PLAYERS for e in log.entries(player))
