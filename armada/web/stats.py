"""Summary statistics of a game, for the "After the battle" screen.

``summary(record, scenario)`` plays the record again one answer at a time (``moves``) and reads everything from
what each answer changed: a ``Move`` holds a small snapshot of the game before the answer and after it (the game
having run on to its next question), the events in between and, for an attack roll, the dice rolled. Each
statistic is a small function over the list of moves; a new statistic is a new such function.

What the numbers mean:

- **Round of a move**: the round in which its answer was given. All that an answer brings about counts for that
  round, also when the round ends before the next question (a ship destroyed by the last maneuver of a round).
- **Damage**: shields removed plus damage cards dealt. Shields are counted per ship and move as the drop of the
  ship's shield total, so moving a shield between hull zones is not damage; cards are the ``damage_card_dealt``
  events. Repairs are not subtracted: the damage counts as it happens.
- ``damage_by_unit``: damage the defender of an attack takes while that attack is in progress (the ``attack``
  binding names it before the answer) is the attacking ship's. All other damage (obstacles, overlapping ships)
  is in ``other_damage``, by the player who received it. So for each player, the enemy ships' damage plus that
  player's ``other_damage`` is every shield point and damage card their ships lost.
- ``damage_stopped``: by the defending player, for each attack in which the defender spent at least one defense
  token: the damage showing in the pool when the defender was first asked to spend tokens (after accuracy is
  spent), minus the damage the defender then took, when that is more than zero. It is the net effect of all the
  tokens of the attack together: a brace halving, an evade cancelling a die or rerolling it to a lower face
  (an evade reroll that comes out higher lowers the attack's figure, never below zero). Redirected damage is
  still taken, so a redirect stops nothing. An attack still in progress where the record ends is not counted.
- ``dice``: by attacking player, over each attack's first roll of its whole pool (the ``roll`` chance): ``actual``
  is the damage icons showing on those faces as rolled, and ``expected`` the sum of each rolled die's mean
  damage icons over the ruleset's faces for its colour. Dice added or rerolled afterwards (concentrate fire,
  evade) and accuracy spending are not part of it.
- ``points_by_round``: each player's points for destroyed enemy ships, cumulative, one entry per round begun.
  ``scores`` is the game result's (which a ruleset's scoring may floor); for an unfinished record it is the
  points so far, and ``winner`` and ``margin`` are None.
"""

from __future__ import annotations

from collections import Counter
from collections.abc import Hashable, Mapping, Sequence
from dataclasses import dataclass
from typing import Any

from armada.engine.events import Event
from armada.engine.game import Game
from armada.engine.records import GameRecord, check_record_data, record_ruleset
from armada.engine.setup import new_game
from armada.engine.steps import Chance, Decision
from armada.rules.attack import ATTACK, DAMAGE_CARD_DEALT, AttackState, RollPool
from armada.rules.flow.attack import SPEND_DEFENSE_TOKEN
from armada.rules.flow.damage import SHIP_DESTROYED
from armada.rules.flow.round import FIRST_ROUND
from armada.rules.windows import DONE
from armada.scenarios.scenario import Scenario

DAMAGE_ICONS = ("hit", "crit")  # the dice icons the attack flow totals as damage (``TotalDamage``)
Dice = Sequence[tuple[str, str]]  # (colour, face)


# ---- the step loop ----

@dataclass(frozen=True)
class Snapshot:
    """What the statistics read of the game at a question (or at its end)."""

    round: int
    scores: tuple[int, ...]  # points for destroyed enemy ships, by player
    shields: dict[int, int]  # ship uid -> its shields over all hull zones
    attack: AttackState | None  # the attack in progress
    asked: Decision | Chance | None  # None: the game is over


@dataclass(frozen=True)
class Move:
    """One answer of the record and what it changed, up to the next question."""

    before: Snapshot
    answer: Hashable
    after: Snapshot
    events: tuple[Event, ...]  # logged between the two snapshots
    rolled: Dice | None  # the attack pool this answer rolled, when it is an attack's roll

    @property
    def round(self) -> int:
        return self.before.round


def _snapshot(game: Game) -> Snapshot:
    asked = game.current()  # first: runs the game on to its next question
    g = game.state
    return Snapshot(g.round, tuple(p.score for p in g.players),
                    {s.uid: sum(s.shields.values()) for s in g.ships}, g.bindings.get(ATTACK), asked)


def moves(record: GameRecord, scenario: Scenario) -> tuple[Game, list[Move]]:
    """The game of ``record`` as far as it goes, and its answers as moves.

    ValueError when the ruleset or the ship data has changed since the record was made or an answer does not fit
    the game.
    """
    compiled = record_ruleset(record)
    check_record_data(record, scenario.card_ids(), scenario.squadron_ids())
    game = new_game(compiled, scenario, record.seed, auto_single=False)
    out: list[Move] = []
    before = _snapshot(game)
    for i, answer in enumerate(record.answers):
        if before.asked is None:
            raise ValueError(f"the game is over with {len(record.answers) - i} answers left in the record")
        seen = len(game.state.events)
        rolled = None
        if isinstance(before.asked, Chance):
            step = game.state.stack[-1]
            if isinstance(step, RollPool):
                rolled = tuple(zip(step.colors, answer))  # type: ignore[arg-type]
            game.resolve_chance(answer)
        else:
            game.apply(answer)
        after = _snapshot(game)
        out.append(Move(before, answer, after, tuple(game.state.events[seen:]), rolled))
        before = after
    return game, out


# ---- parts the statistics share ----

def _owners(game: Game) -> dict[int, int]:
    return {s.uid: s.owner for s in game.state.ships}


def _damage_taken(move: Move) -> Counter[int]:
    """Damage each ship (by uid) took in the move: the drop of its shields and the damage cards dealt to it."""
    taken: Counter[int] = Counter()
    for uid, shields in move.before.shields.items():
        taken[uid] += max(0, shields - move.after.shields[uid])
    for e in move.events:
        if e.kind == DAMAGE_CARD_DEALT:
            taken[e.data[0]] += 1
    return taken


def _pool_damage(game: Game, dice: Dice) -> int:
    icons = game.ctx.ruleset.dice.icons
    return sum(icons[face][icon] for _, face in dice for icon in DAMAGE_ICONS)


def _attacks(all_moves: Sequence[Move]) -> list[list[Move]]:
    """The moves of each finished attack: those answered while it was in progress. An attack is over when the
    move leaves no attack in progress, or another one: a salvo follows the attack it answers with no question in
    between, and differs from it in kind."""
    out: list[list[Move]] = []
    run: list[Move] = []
    for move in all_moves:
        now, then = move.before.attack, move.after.attack
        if now is not None:
            run.append(move)
            if then is None or (then.kind, then.attacker) != (now.kind, now.attacker):
                out.append(run)
                run = []
    return out


def unit_names(game: Game, given: Mapping[int, str]) -> dict[int, str]:
    """What each ship (by uid) is called: the name its player gave it, or else its card's, numbered from the second
    on when a player has the card several times, in fleet order (named ships counted)."""
    count: Counter[tuple[int, str]] = Counter()
    out = {}
    for ship in game.state.ships:
        count[ship.owner, ship.card_id] += 1
        n = count[ship.owner, ship.card_id]
        name = game.ctx.cards[ship.card_id].name
        out[ship.uid] = given.get(ship.uid) or (name if n == 1 else f"{name} ({n})")
    return out


# ---- the statistics ----

def points_by_round(game: Game, all_moves: Sequence[Move]) -> list[list[int]]:
    rounds = range(FIRST_ROUND, game.state.round + 1)
    return [[sum(m.after.scores[p] - m.before.scores[p] for m in all_moves if m.round <= r) for r in rounds]
            for p in range(len(game.state.players))]


def damage_by_unit(game: Game, all_moves: Sequence[Move],
                   names: Mapping[int, str]) -> tuple[list[dict[str, Any]], list[int]]:
    """(``damage_by_unit``: every ship in fleet order with the damage its attacks did, ``other_damage``)."""
    owners = _owners(game)
    dealt: Counter[int] = Counter()
    other = [0] * len(game.state.players)
    for move in all_moves:
        attack = move.before.attack
        for uid, damage in _damage_taken(move).items():
            if attack is not None and uid == attack.defender:
                dealt[attack.attacker] += damage
            else:
                other[owners[uid]] += damage
    units = [{"player": s.owner, "uid": s.uid, "name": names[s.uid], "damage": dealt[s.uid]}
             for s in game.state.ships]
    return units, other


def ships_lost(game: Game, all_moves: Sequence[Move], names: Mapping[int, str]) -> list[dict[str, Any]]:
    owners = _owners(game)
    return [{"player": owners[e.data[0]], "uid": e.data[0], "name": names[e.data[0]], "round": move.round}
            for move in all_moves for e in move.events if e.kind == SHIP_DESTROYED]


def _spends_token(move: Move) -> bool:
    """The move is the defender spending a defense token (not declining to)."""
    asked = move.before.asked
    return isinstance(asked, Decision) and asked.kind == SPEND_DEFENSE_TOKEN and move.answer != DONE


def damage_stopped(game: Game, all_moves: Sequence[Move]) -> list[int]:
    owners = _owners(game)
    out = [0] * len(game.state.players)
    for attack_moves in _attacks(all_moves):
        # Told from the answers, not from the attack binding: the spend can be the attack's last answer (nothing
        # else to spend, so no further question), and then no binding ever shows the token as spent.
        if not any(_spends_token(m) for m in attack_moves):
            continue
        a = next(m.before.attack for m in attack_moves if isinstance(m.before.asked, Decision)
                 and m.before.asked.kind == SPEND_DEFENSE_TOKEN)  # the first time the defender is asked
        assert a is not None
        showing = _pool_damage(game, [die for i, die in enumerate(a.pool) if i not in a.spent_dice])
        taken = sum(_damage_taken(m)[a.defender] for m in attack_moves)
        out[owners[a.defender]] += max(0, showing - taken)
    return out


def dice(game: Game, all_moves: Sequence[Move]) -> list[dict[str, Any]]:
    owners = _owners(game)
    spec = game.ctx.ruleset.dice.dice
    mean = {color: _pool_damage(game, [(color, f) for f in die.faces]) / len(die.faces)
            for color, die in spec.items()}
    out = [{"player": p, "actual": 0, "expected": 0.0} for p in range(len(game.state.players))]
    for move in all_moves:
        if move.rolled is None or move.before.attack is None:
            continue
        luck = out[owners[move.before.attack.attacker]]
        luck["actual"] += _pool_damage(game, move.rolled)
        luck["expected"] += sum(mean[color] for color, _ in move.rolled)
    return out


def summary(record: GameRecord, scenario: Scenario, names: Mapping[int, str] | None = None) -> dict[str, Any]:
    """The statistics of ``record`` as plain JSON (see the module docstring for what each number means).

    ``scenario`` is the one the record was played on; ``names`` are the names players gave their ships, by uid, which
    the record does not hold. The record may be of an unfinished game: then
    ``finished`` is False, ``winner`` and ``margin`` are None and the rest covers the game so far.
    """
    game, all_moves = moves(record, scenario)
    finished = game.is_over()
    result = game.result() if finished else None
    called = unit_names(game, names or {})
    units, other = damage_by_unit(game, all_moves, called)
    return {
        "finished": finished,
        "scores": list(result.scores) if result else [p.score for p in game.state.players],
        "winner": result.winner if result else None,
        "margin": result.margin if result else None,
        "rounds": game.state.round,
        "points_by_round": points_by_round(game, all_moves),
        "damage_by_unit": units,
        "other_damage": other,
        "ships_lost": ships_lost(game, all_moves, called),
        "damage_stopped": damage_stopped(game, all_moves),
        "dice": dice(game, all_moves),
    }
