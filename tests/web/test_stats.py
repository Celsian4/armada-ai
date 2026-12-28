"""Summary statistics of a game record: scores, points by round, damage by ship, ships lost, damage stopped by
defense tokens and dice luck; for ships alone, and for ships and squadrons.

The records come from rooms played to the end by the ``random`` bot. The checks walk the same records with their
own small loop (``walk``) and compare the summary with what the engine's state and events say.
"""

from __future__ import annotations

import dataclasses
import json
import math
from collections import Counter
from collections.abc import Iterator
from functools import lru_cache

import pytest

from armada.engine.game import Game
from armada.engine.records import GameRecord
from armada.engine.setup import new_game
from armada.engine.steps import Chance, Decision
from armada.geometry.overlap import inside_play_area
from armada.rules.attack import ATTACK, DAMAGE_CARD_DEALT, ROLL
from armada.rules.compiler import load_ruleset
from armada.rules.flow.attack import SPEND_DEFENSE_TOKEN, SpendDefenseToken
from armada.rules.flow.damage import SHIP_DESTROYED
from armada.rules.windows import DONE
from armada.scenarios.scenario import load_scenario, scenario_to_toml
from armada.web import stats
from armada.web.room import GameRoom
from armada.web.stats import summary
from tests.squadrons import END, FAR, SMALL, die, every_card_scenario, in_attack, squadron_scenario, table_game

RS = "amg-1.6.0"
BOT = "random"
COMPILED = load_ruleset(RS)
SCENARIO = load_scenario("core_learn")
TEXT = scenario_to_toml(SCENARIO)
SEEDS = range(1, 6)  # whole random games the properties are checked over
DAMAGE_ICONS = ("hit", "crit")  # the icons the attack flow totals as damage
BRACE = "brace"
# Pinned seeds, found by search; each test asserts the game still has what it was picked for.
LOSS_SEED = 7  # a player loses two ships, in different rounds
BOTH_LOSE_SEED = 10  # each player loses a ship
BRACE_SEED = 4  # has an attack in which the defender spends a brace and no other token, on 2 or more damage
ONE_RED_SEED = 4  # has an attack whose roll is one red die
ROUND_END_SEED = 5  # a ship is destroyed by the last maneuver of a round, which ends before the next question
OBSTACLE_SEED = 0  # ships take damage outside attacks (obstacles)
LAST_SPEND_SEED = 41  # has an attack whose last answer is the defender's only spend, a brace, on 2 or more damage
SALVO_SEED = 3  # in SALVO_SCENARIO: the first salvo in which the first attacker's tokens stop damage
# The learning game with a ship that has a salvo token in place of player 0's.
SALVO_SCENARIO = dataclasses.replace(SCENARIO, fleets=(
    (dataclasses.replace(SCENARIO.fleets[0][0], card_id="providence-class-carrier"),), SCENARIO.fleets[1]))


@lru_cache(maxsize=None)
def finished(seed: int) -> GameRecord:
    """The record of a whole game between two random bots."""
    room = GameRoom(COMPILED, SCENARIO, TEXT, seed, (BOT, BOT))
    while not room.over:
        room.bot_move()
    return GameRecord.from_json(room.record().to_json())  # as the store hands it back


def cut(record: GameRecord, answers: int) -> GameRecord:
    """The record as it stood after its first ``answers`` answers: an unfinished game."""
    return dataclasses.replace(record, answers=record.answers[:answers], result=None)


def walk(record: GameRecord) -> Iterator[tuple[Game, Decision | Chance, int]]:
    """The game before each answer of the record, with what is asked and the answer's index. The caller may
    look at the game again after the next ``next()``: by then the answer is applied and the game has run on."""
    game = new_game(COMPILED, SCENARIO, record.seed, auto_single=False)
    for i, answer in enumerate(record.answers):
        asked = game.current()
        assert asked is not None
        yield game, asked, i
        if isinstance(asked, Chance):
            game.resolve_chance(answer)
        else:
            game.apply(answer)
        game.current()


def end(record: GameRecord) -> Game:
    """The game after every answer of the record."""
    game = new_game(COMPILED, SCENARIO, record.seed, auto_single=False)
    for game, _, _ in walk(record):
        pass  # leaving the loop applies the last answer
    game.current()
    return game


@dataclasses.dataclass(frozen=True)
class Attack:
    """One finished attack of a record, as the engine's state shows it."""

    start: int  # answers given before the attack's first question
    end: int  # answers given when the attack is over
    attacker: int  # uid
    defender: int  # uid
    at_tokens: int | None  # the pool's damage when the defender is first asked to spend tokens; None: never asked
    spent: tuple[str, ...]  # the token types the defender spent


def attacks(record: GameRecord) -> list[Attack]:
    """The finished attacks of the record. What the defender spent is read off its tokens: a token whose state
    an answer changes (to exhausted or discarded) before the game runs on. Not off the attack binding, which
    the game drops when the attack ends, nor after running on, when a destroyed defender has no tokens left."""
    out = []
    start = at_tokens = last = None
    spent: tuple[str, ...] = ()
    game = new_game(COMPILED, SCENARIO, record.seed, auto_single=False)
    for i, answer in enumerate(record.answers):
        asked = game.current()
        attack = game.state.bindings.get(ATTACK)
        if attack is None:
            game.apply(answer)  # between attacks every question is a decision
            continue
        if last is None:
            start = i
        last = attack
        if at_tokens is None and isinstance(asked, Decision) and asked.kind == SPEND_DEFENSE_TOKEN:
            at_tokens = pool_damage(d for j, d in enumerate(attack.pool) if j not in attack.spent_dice)
        tokens = list(game.state.ships[attack.defender].tokens)
        if isinstance(asked, Chance):
            game.resolve_chance(answer)
        else:
            game.apply(answer)
        now = game.state.ships[attack.defender].tokens  # the answer's own change: the game has not run on yet
        assert len(now) == len(tokens)
        spent += tuple(kind for (kind, was), (_, state) in zip(tokens, now) if state != was and kind not in spent)
        game.current()
        if game.state.bindings.get(ATTACK) is None:
            out.append(Attack(start, i + 1, last.attacker, last.defender, at_tokens, spent))
            start = at_tokens = last = None
            spent = ()
    return out


def asked_at(record: GameRecord, index: int) -> Decision | Chance:
    """What answer ``index`` of the record answers."""
    return next(asked for _, asked, i in walk(record) if i == index)


def between(record: GameRecord, start: int, end: int, key: str):
    """``key`` of the summaries of the record cut at ``start`` and at ``end`` answers."""
    return summary(cut(record, start), SCENARIO)[key], summary(cut(record, end), SCENARIO)[key]


def pool_damage(pool) -> int:
    icons = COMPILED.dice.icons
    return sum(icons[face][icon] for _, face in pool for icon in DAMAGE_ICONS)


def die_mean(color: str) -> float:
    faces = COMPILED.dice.dice[color].faces
    return sum(pool_damage([(color, f)]) for f in faces) / len(faces)


def shields(game: Game) -> list[int]:
    return [sum(s.shields.values()) for s in game.state.ships]


def cards_dealt(game: Game) -> list[int]:
    """Damage cards dealt so far to each player's ships."""
    out = [0, 0]
    for e in game.state.events:
        if e.kind == DAMAGE_CARD_DEALT:
            out[game.state.ships[e.data[0]].owner] += 1
    return out


# ---- scores ----

@pytest.mark.parametrize("seed", SEEDS)
def test_scores_match_result(seed):
    record = finished(seed)
    s = summary(record, SCENARIO)
    assert s["finished"] is True
    assert s["scores"] == list(record.result.scores)
    assert s["winner"] == record.result.winner and s["margin"] == record.result.margin
    assert s["rounds"] == end(record).state.round
    assert json.loads(json.dumps(s)) == s  # plain JSON: lists, numbers, strings, None


def test_unfinished_record_has_no_winner():
    record = finished(BOTH_LOSE_SEED)
    lost = [i for game, _, i in walk(record) if any(p.score for p in game.state.players)]
    half = cut(record, lost[0])  # a ship is already destroyed, and the game goes on
    s = summary(half, SCENARIO)
    game = end(half)
    assert not game.is_over()
    assert s["finished"] is False and s["winner"] is None and s["margin"] is None
    assert s["scores"] == [p.score for p in game.state.players] != [0, 0]
    assert s["rounds"] == game.state.round == len(s["points_by_round"][0])
    assert json.loads(json.dumps(s)) == s


def test_record_with_no_answers():
    s = summary(cut(finished(0), 0), SCENARIO)
    assert s["finished"] is False and s["scores"] == [0, 0] and s["ships_lost"] == []
    assert all(u["damage"] == 0 for u in s["damage_by_unit"])
    assert s["damage_stopped"] == [0, 0] and s["other_damage"] == [0, 0]
    assert s["dice"] == [{"player": p, "actual": 0, "expected": 0.0} for p in (0, 1)]


def test_answers_after_the_end_are_refused():
    record = finished(0)
    with pytest.raises(ValueError, match="answers left"):
        summary(dataclasses.replace(record, answers=record.answers + record.answers[-1:]), SCENARIO)


def test_changed_ruleset_is_refused():
    with pytest.raises(ValueError, match="has changed"):
        summary(dataclasses.replace(finished(0), ruleset_hash="another"), SCENARIO)


# ---- points by round, ships lost ----

@pytest.mark.parametrize("seed", SEEDS)
def test_points_by_round_cumulative(seed):
    record = finished(seed)
    s = summary(record, SCENARIO)
    game = end(record)
    points = {(ship.owner, unit["name"]): game.ctx.cards[ship.card_id].points
              for ship, unit in zip(game.state.ships, s["damage_by_unit"])}
    for player, by_round in enumerate(s["points_by_round"]):
        assert len(by_round) == s["rounds"]
        assert by_round == sorted(by_round)
        for i, total in enumerate(by_round):  # round i + 1: the points of the enemy ships lost by then
            assert total == sum(points[lost["player"], lost["name"]] for lost in s["ships_lost"]
                                if lost["player"] != player and lost["round"] <= i + 1)
        assert by_round[-1] == game.state.players[player].score


@pytest.mark.parametrize("seed", SEEDS)
def test_ship_lost_round(seed):
    record = finished(seed)
    s = summary(record, SCENARIO)
    expected = []  # (uid, the round of the answer that destroyed it), in order
    seen, answered_in = 0, 0
    game = None
    for game, _, _ in walk(record):
        expected += [(e.data[0], answered_in) for e in game.state.events[seen:] if e.kind == SHIP_DESTROYED]
        seen, answered_in = len(game.state.events), game.state.round
    game.current()
    expected += [(e.data[0], answered_in) for e in game.state.events[seen:] if e.kind == SHIP_DESTROYED]
    unit = {u["uid"]: u for u in s["damage_by_unit"]}
    assert s["ships_lost"] == [{"player": unit[uid]["player"], "uid": uid, "name": unit[uid]["name"], "round": r}
                               for uid, r in expected]
    assert sorted(uid for uid, _ in expected) == [ship.uid for ship in game.state.ships if ship.destroyed]


def test_ships_lost_cases():
    """What the pinned seeds were picked for."""
    rounds = [lost["round"] for lost in summary(finished(LOSS_SEED), SCENARIO)["ships_lost"]]
    assert len(set(rounds)) > 1 and rounds == sorted(rounds)
    assert {lost["player"] for lost in summary(finished(BOTH_LOSE_SEED), SCENARIO)["ships_lost"]} == {0, 1}


def test_ship_lost_as_the_round_ends_counts_for_that_round():
    record = finished(ROUND_END_SEED)
    rounds = []  # the round at each question
    for game, _, i in walk(record):
        rounds.append(game.state.round)
        if any(ship.destroyed for ship in game.state.ships):
            break
    was, now = rounds[-2:]
    assert now == was + 1  # what the seed was picked for: answer i - 1 destroyed the ship and the round ended
    s = summary(cut(record, i), SCENARIO)
    assert [lost["round"] for lost in s["ships_lost"]] == [was]
    assert s["rounds"] == now
    for by_round in s["points_by_round"]:
        assert len(by_round) == now and by_round[was - 1] == by_round[-1]
    assert sum(by_round[was - 1] for by_round in s["points_by_round"]) > 0


# ---- units ----

def test_units_are_the_ships_in_fleet_order_named_by_their_cards():
    s = summary(finished(0), SCENARIO)
    game = end(finished(0))
    assert [(u["player"], u["uid"], u["name"]) for u in s["damage_by_unit"]] == [
        (ship.owner, ship.uid, game.ctx.cards[ship.card_id].name) for ship in game.state.ships]


def test_a_named_ship_is_called_by_its_name():
    record = finished(LOSS_SEED)
    plain = summary(record, SCENARIO)
    lost = plain["ships_lost"][0]["uid"]
    named = summary(record, SCENARIO, names={lost: "Tantive IV"})

    def renamed(rows: list[dict]) -> list[dict]:
        return [{**row, "name": "Tantive IV"} if row["uid"] == lost else row for row in rows]

    assert named == {**plain, "damage_by_unit": renamed(plain["damage_by_unit"]),
                     "ships_lost": renamed(plain["ships_lost"])}
    assert named != plain


def test_a_name_leaves_the_other_ships_numbers_as_they_were():
    twin = SCENARIO.fleets[1][0]
    scenario = dataclasses.replace(SCENARIO, fleets=(SCENARIO.fleets[0] + (twin,) * 3, SCENARIO.fleets[1]))
    second = len(SCENARIO.fleets[0]) + 1  # its uid: the first side's ships are numbered first
    s = summary(cut(finished(0), 0), scenario, names={second: "Tantive IV"})
    name = end(cut(finished(0), 0)).ctx.cards[twin.card_id].name
    assert [u["name"] for u in s["damage_by_unit"] if u["player"] == 0][-3:] == [name, "Tantive IV", f"{name} (3)"]


def test_same_card_twice_is_numbered():
    lone, twin = SCENARIO.fleets[0][0], SCENARIO.fleets[1][0]
    scenario = dataclasses.replace(SCENARIO, fleets=(SCENARIO.fleets[0] + (lone,), SCENARIO.fleets[1] + (twin, twin)))
    s = summary(cut(finished(0), 0), scenario)
    cards = end(cut(finished(0), 0)).ctx.cards
    first, other = cards[lone.card_id].name, cards[twin.card_id].name
    names = [[u["name"] for u in s["damage_by_unit"] if u["player"] == p] for p in (0, 1)]
    assert names[0] == [first, f"{first} (2)"]
    assert names[1][0] == other and names[1][-2:] == [f"{other} (2)", f"{other} (3)"]
    assert len(set(names[1])) == len(names[1])  # the other cards of the fleet keep their plain names


# ---- damage ----

@pytest.mark.parametrize("seed", SEEDS)
def test_damage_sums_match_hull_and_shields_lost(seed):
    """Per receiving player: the damage the enemy's ships dealt plus the damage from elsewhere is every shield
    that went down and every damage card dealt (repairs put shields back and discard cards, so the loss is
    counted as it happens, not from the final position)."""
    record = finished(seed)
    s = summary(record, SCENARIO)
    lost = [0, 0]
    before = None
    game = None
    for game, _, _ in walk(record):
        now = shields(game)
        for ship, was, left in zip(game.state.ships, before or now, now):
            lost[ship.owner] += max(0, was - left)
        before = now
    game.current()
    for ship, was, left in zip(game.state.ships, before, shields(game)):
        lost[ship.owner] += max(0, was - left)
    dealt = cards_dealt(game)
    assert sum(lost) + sum(dealt) > 0
    for receiver in (0, 1):
        by_attacks = sum(u["damage"] for u in s["damage_by_unit"] if u["player"] != receiver)
        assert by_attacks + s["other_damage"][receiver] == lost[receiver] + dealt[receiver]
    cards = Counter(e.data[0] for e in game.state.events if e.kind == DAMAGE_CARD_DEALT)
    for ship in game.state.ships:  # a destroyed ship was dealt its hull in cards or left the table, and a ship
        if ship.destroyed:         # afloat still holds no more cards than it was dealt
            assert (cards[ship.uid] >= game.ctx.cards[ship.card_id].hull
                    or not inside_play_area(ship.placed(game.ctx.shapes), game.ctx.play_area,
                                            game.ctx.measurements.epsilon_mm))
        else:
            assert len(ship.faceup) + len(ship.facedown) <= cards[ship.uid]
    assert all(u["damage"] >= 0 for u in s["damage_by_unit"]) and min(s["other_damage"]) >= 0


@pytest.mark.parametrize("seed", SEEDS)
def test_damage_of_each_attack_goes_to_the_attacking_ship(seed):
    """Across each attack, the attacker's damage grows by what the defender lost (no repair happens inside an
    attack, so the positions before and after tell) and nothing else changes."""
    record = finished(seed)
    hits = 0
    for attack in attacks(record):
        was, now = end(cut(record, attack.start)), end(cut(record, attack.end))
        owner = now.state.ships[attack.defender].owner
        damage = (shields(was)[attack.defender] - shields(now)[attack.defender]
                  + sum(e.kind == DAMAGE_CARD_DEALT and e.data[0] == attack.defender
                        for e in now.state.events[len(was.state.events):]))
        assert damage >= 0
        hits += damage > 0
        units = between(record, attack.start, attack.end, "damage_by_unit")
        assert {u["uid"]: u["damage"] - u0["damage"] for u0, u in zip(*units)} == {
            ship.uid: damage if ship.uid == attack.attacker else 0 for ship in now.state.ships}
        other = between(record, attack.start, attack.end, "other_damage")
        assert other[0] == other[1]
        assert cards_dealt(now)[1 - owner] == cards_dealt(was)[1 - owner]  # an attack damages only its defender
    assert hits


def test_damage_outside_attacks_is_other_damage():
    record = finished(OBSTACLE_SEED)
    s = summary(record, SCENARIO)
    assert sum(s["other_damage"]) > 0  # what the seed was picked for
    growth = [0, 0]
    edges = [0] + [i for a in attacks(record) for i in (a.start, a.end)] + [len(record.answers)]
    for start, stop in zip(edges[::2], edges[1::2]):  # the stretches of the game between attacks
        was, now = between(record, start, stop, "other_damage")
        units = between(record, start, stop, "damage_by_unit")
        assert units[0] == units[1]
        growth = [g + b - a for g, a, b in zip(growth, was, now)]
    assert growth == s["other_damage"]


# ---- damage stopped by defense tokens ----

def test_damage_stopped_counts_brace():
    record = finished(BRACE_SEED)
    attack = next(a for a in attacks(record) if a.spent == (BRACE,) and a.at_tokens > 1)
    owner = end(record).state.ships[attack.defender].owner
    was, now = between(record, attack.start, attack.end, "damage_stopped")
    # Brace halves the damage, rounded up (defense_tokens.toml): the other half, rounded down, is stopped.
    stopped = attack.at_tokens - math.ceil(attack.at_tokens / 2)
    assert now[owner] - was[owner] == stopped > 0
    assert now[1 - owner] == was[1 - owner]


def ends_on_the_spend(record: GameRecord, attack: Attack) -> bool:
    """The attack's last answer is the defender spending a token: nothing is asked between it and the damage."""
    asked = asked_at(record, attack.end - 1)
    return (isinstance(asked, Decision) and asked.kind == SPEND_DEFENSE_TOKEN
            and record.answers[attack.end - 1] != DONE)


def test_damage_stopped_when_the_spend_is_the_attacks_last_answer():
    """With nothing else to spend the defender is not asked again, so the brace is the attack's last answer."""
    record = finished(LAST_SPEND_SEED)
    found = [a for a in attacks(record)
             if ends_on_the_spend(record, a) and a.spent == (BRACE,) and a.at_tokens > 1]
    assert found  # what the seed was picked for
    for attack in found:
        owner = end(record).state.ships[attack.defender].owner
        was, now = between(record, attack.start, attack.end, "damage_stopped")
        assert now[owner] - was[owner] == attack.at_tokens - math.ceil(attack.at_tokens / 2) > 0
        assert now[1 - owner] == was[1 - owner]


@pytest.mark.parametrize("seed", [*SEEDS, LAST_SPEND_SEED])
def test_damage_stopped_only_where_tokens_are_spent(seed):
    """An attack whose defender spends no token (not asked, or asked and declining) stops nothing; one whose
    defender spends tokens stops the damage that was showing less the damage taken."""
    record = finished(seed)
    spends = 0
    for attack in attacks(record):
        was, now = between(record, attack.start, attack.end, "damage_stopped")
        owner = end(record).state.ships[attack.defender].owner
        stopped = now[owner] - was[owner]
        assert now[1 - owner] == was[1 - owner]
        if not attack.spent:
            assert stopped == 0
            continue
        spends += 1
        before, after = end(cut(record, attack.start)), end(cut(record, attack.end))
        taken = (shields(before)[attack.defender] - shields(after)[attack.defender]
                 + sum(e.kind == DAMAGE_CARD_DEALT and e.data[0] == attack.defender
                       for e in after.state.events[len(before.state.events):]))
        assert stopped == max(0, attack.at_tokens - taken)
    assert spends


def test_unfinished_attack_stops_nothing_yet():
    record = finished(BRACE_SEED)
    attack = next(a for a in attacks(record) if a.spent == (BRACE,) and a.at_tokens > 1)
    was, now = between(record, attack.start, attack.end - 1, "damage_stopped")
    assert was == now


def salvos(record: GameRecord) -> Iterator[tuple[int, int, int, int]]:
    """Each finished salvo of a SALVO_SCENARIO record: the answers given before it and when it is over, the
    ship it shoots at (the first attacker), and the damage that ship's tokens stopped (0 when it spent none)."""
    game = new_game(COMPILED, SALVO_SCENARIO, record.seed, auto_single=False)
    start = showing = None
    spent = False
    for i, answer in enumerate(record.answers):
        asked = game.current()
        attack = game.state.bindings.get(ATTACK)
        if attack is not None and attack.kind == "salvo":
            if start is None:
                start, was = i, (shields(game), len(game.state.events))
            if isinstance(asked, Decision) and asked.kind == SPEND_DEFENSE_TOKEN:
                if showing is None:
                    showing = pool_damage(d for j, d in enumerate(attack.pool) if j not in attack.spent_dice)
                spent = spent or answer != DONE
            defender = attack.defender
        if isinstance(asked, Chance):
            game.resolve_chance(answer)
        else:
            game.apply(answer)
        game.current()
        if start is not None and game.state.bindings.get(ATTACK) is None:
            taken = was[0][defender] - shields(game)[defender] + sum(
                e.kind == DAMAGE_CARD_DEALT and e.data[0] == defender for e in game.state.events[was[1]:])
            yield start, i + 1, defender, max(0, showing - taken) if spent else 0
            start = showing = None
            spent = False


def test_damage_stopped_in_a_salvo_is_counted_for_the_first_attacker():
    """A salvo follows the attack it answers with no question in between, and is an attack of its own."""
    room = GameRoom(COMPILED, SALVO_SCENARIO, scenario_to_toml(SALVO_SCENARIO), SALVO_SEED, (BOT, BOT))
    while not room.over:
        room.bot_move()
    record = room.record()
    start, stop, uid, stopped = next(s for s in salvos(record) if s[3])  # what the seed was picked for
    was, now = (summary(cut(record, n), SALVO_SCENARIO)["damage_stopped"] for n in (start, stop))
    owner = int(uid >= len(SALVO_SCENARIO.fleets[0]))  # uids go in fleet order
    assert now[owner] - was[owner] == stopped > 0
    assert now[1 - owner] == was[1 - owner]


# ---- dice ----

def test_expected_damage_of_known_pool():
    record = finished(ONE_RED_SEED)
    for game, asked, i in walk(record):
        if isinstance(asked, Chance) and asked.kind == ROLL and game.state.stack[-1].colors == ("red",):
            break
    else:
        raise AssertionError("no roll of one red die in this game")
    roller = game.state.ships[game.state.bindings[ATTACK].attacker].owner
    (face,) = record.answers[i]
    was, now = between(record, i, i + 1, "dice")
    assert now[roller]["actual"] - was[roller]["actual"] == pool_damage([("red", face)])
    assert now[roller]["expected"] - was[roller]["expected"] == pytest.approx(die_mean("red"))
    assert 0 < die_mean("red") < max(pool_damage([("red", f)]) for f in COMPILED.dice.dice["red"].faces)
    assert now[1 - roller] == was[1 - roller]


@pytest.mark.parametrize("seed", SEEDS)
def test_dice_count_every_attack_roll(seed):
    record = finished(seed)
    actual, expected = [0, 0], [0.0, 0.0]
    for game, asked, i in walk(record):
        if isinstance(asked, Chance) and asked.kind == ROLL:
            colors = game.state.stack[-1].colors
            roller = game.state.ships[game.state.bindings[ATTACK].attacker].owner
            actual[roller] += pool_damage(zip(colors, record.answers[i]))
            expected[roller] += sum(die_mean(c) for c in colors)
    s = summary(record, SCENARIO)
    assert sum(expected) > 0
    assert [d["player"] for d in s["dice"]] == [0, 1]
    assert [d["actual"] for d in s["dice"]] == actual
    assert [d["expected"] for d in s["dice"]] == pytest.approx(expected)


# ---- games with squadrons ----

SQUADRON_SEEDS = range(3)
SQUADRON_GAMES = [(half, seed) for half in (0, 1) for seed in SQUADRON_SEEDS]


@lru_cache(maxsize=None)
def with_squadrons(half: int, seed: int):
    """The scenario and the record of a whole game between two random bots with half of all squadron cards."""
    scenario = every_card_scenario(half)
    room = GameRoom(COMPILED, scenario, scenario_to_toml(scenario), seed, (BOT, BOT))
    while not room.over:
        room.bot_move()
    return scenario, GameRecord.from_json(room.record().to_json())


def units_of(game: Game) -> dict:
    return {u.uid: u for u in (*game.state.ships, *game.state.squadrons)}


def crits_count(game: Game, attack) -> bool:
    """In words of our own: critical icons are damage to a ship, from a ship or from a squadron with Bomber."""
    units, ships = units_of(game), {s.uid for s in game.state.ships}
    if attack.defender not in ships:
        return False
    return attack.attacker in ships or any(
        name == "bomber" for name, _ in game.ctx.squadron_cards[units[attack.attacker].card_id].keywords)


def shown(faces, crits: bool) -> int:
    icons = COMPILED.dice.icons
    return sum(icons[f]["hit"] + (icons[f]["crit"] if crits else 0) for f in faces)


@dataclasses.dataclass
class Told:
    """What a walk of a game with squadrons counts for itself, by player."""

    lost: list  # shields, damage cards and hull points lost
    actual: list
    expected: list
    stopped: list
    kinds: Counter  # (attacker is a squadron, defender is one, critical icons count) of every roll
    overkill: int = 0  # attacks on a squadron that spent a token and lost all its hull, with more damage showing


def told(scenario, record: GameRecord) -> tuple[Told, Game]:
    game = new_game(COMPILED, scenario, record.seed, auto_single=False)
    out = Told([0, 0], [0, 0], [0.0, 0.0], [0, 0], Counter())
    ships = {s.uid for s in game.state.ships}

    def health() -> dict:
        cards = Counter(e.data[0] for e in game.state.events if e.kind == DAMAGE_CARD_DEALT)
        return {**{s.uid: (sum(s.shields.values()), cards[s.uid]) for s in game.state.ships},
                **{s.uid: (s.hull, 0) for s in game.state.squadrons}}

    current = None  # [attack, damage showing at the defender's first question, spent a token, damage taken]
    for answer in record.answers:
        asked, attack, was = game.current(), game.state.bindings.get(ATTACK), health()
        units = units_of(game)
        if attack is not None:
            if current is None:
                current = [attack, None, False, 0]
            crits = crits_count(game, attack)
            if isinstance(asked, Chance) and asked.kind == ROLL:
                player = units[attack.attacker].owner
                out.actual[player] += shown(answer, crits)
                for color in game.state.stack[-1].colors:
                    faces = COMPILED.dice.dice[color].faces
                    out.expected[player] += shown(faces, crits) / len(faces)
                out.kinds[attack.attacker not in ships, attack.defender not in ships, crits] += 1
            if isinstance(asked, Decision) and asked.kind == SPEND_DEFENSE_TOKEN:
                if current[1] is None:
                    current[1] = shown((f for i, (_, f) in enumerate(attack.pool) if i not in attack.spent_dice),
                                       crits)
                    current.append(None if attack.defender in ships else units[attack.defender].hull)
                current[2] |= answer != DONE
        game.resolve_chance(answer) if isinstance(asked, Chance) else game.apply(answer)
        game.current()
        for uid, (up, cards) in health().items():
            loss = max(0, was[uid][0] - up) + cards - was[uid][1]
            out.lost[units[uid].owner] += loss
            if current is not None and uid == current[0].defender:
                current[3] += loss
        now = game.state.bindings.get(ATTACK)
        if current is not None and (now is None or (now.kind, now.attacker) != (current[0].kind, current[0].attacker)):
            if current[2]:
                _, showing, _, taken, hull = current
                could = showing if hull is None else min(showing, hull)
                out.overkill += hull is not None and showing > hull == taken
                out.stopped[units[current[0].defender].owner] += max(0, could - taken)
            current = None
    return out, game


@pytest.mark.parametrize("half, seed", SQUADRON_GAMES)
def test_the_summary_of_a_game_with_squadrons_adds_up(half, seed):
    scenario, record = with_squadrons(half, seed)
    s = summary(record, scenario)
    own, game = told(scenario, record)
    assert s["finished"] and s["scores"] == list(record.result.scores)
    squadrons = game.state.squadrons
    assert [(u["player"], u["uid"]) for u in s["damage_by_unit"]] == [
        (u.owner, u.uid) for u in (*game.state.ships, *squadrons)]
    for player in (0, 1):
        by_attacks = sum(u["damage"] for u in s["damage_by_unit"] if u["player"] != player)
        assert by_attacks + s["other_damage"][player] == own.lost[player] > 0
        gone = [x for x in squadrons if x.destroyed and x.owner == player]
        assert s["squadrons_lost"][player] == len(gone)
        assert s["points_from_squadrons"][1 - player] == sum(
            game.ctx.squadron_cards[x.card_id].points for x in gone)
        ships = sum(game.ctx.cards[x.card_id].points for x in game.state.ships if x.destroyed and x.owner != player)
        assert (ships + s["points_from_squadrons"][player] == s["points_by_round"][player][-1]
                == game.state.players[player].score)
    assert sum(s["squadrons_lost"]) and sum(u["damage"] for u in s["damage_by_unit"] if u["uid"] >= squadrons[0].uid)
    assert [d["actual"] for d in s["dice"]] == own.actual
    assert [d["expected"] for d in s["dice"]] == pytest.approx(own.expected)
    assert s["damage_stopped"] == own.stopped
    assert json.loads(json.dumps(s)) == s


def test_those_games_have_every_kind_of_attack_the_dice_rule_tells_apart():
    kinds = sum((told(*with_squadrons(*game))[0].kinds for game in SQUADRON_GAMES), Counter())
    assert {(True, True, False), (True, False, False), (True, False, True), (False, True, False)} <= set(kinds)


def test_damage_beyond_a_squadrons_hull_is_not_stopped_by_its_token():
    """It could not have lost more than its hull."""
    game = table_game([(0, SMALL, END), FAR], [(0, "tie-fighter-squadron", (600.0, 600.0)),
                                               (1, "corran-horn", (650.0, 600.0))])
    horn = next(s for s in game.state.squadrons if s.owner == 1)
    horn.hull = 1
    in_attack(game, 2, horn.uid, *[die(game, "blue", hit=1)] * 3)
    game.state.stack = [SpendDefenseToken()]
    asked = game.current()
    assert asked.kind == SPEND_DEFENSE_TOKEN
    assert stats._snapshot(game).showing == 1
    horn.hull = 3
    assert stats._snapshot(game).showing == 3


def test_a_summary_names_squadrons_by_their_cards():
    scenario = squadron_scenario()
    room = GameRoom(COMPILED, scenario, scenario_to_toml(scenario), 0, (BOT, BOT))
    s = summary(room.record(), scenario)
    assert [u["name"] for u in s["damage_by_unit"]][3:] == [
        "TIE Fighter Squadron", "TIE Fighter Squadron (2)", "Black Squadron", "X-wing Squadron", "Corran Horn"]
    assert s["squadrons_lost"] == [0, 0] and s["points_from_squadrons"] == [0, 0]
    ships_only = summary(cut(finished(0), 0), SCENARIO)
    assert ships_only["squadrons_lost"] == [0, 0] and ships_only["points_from_squadrons"] == [0, 0]
