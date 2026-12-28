"""Summary statistics of a game, for the "After the battle" screen.

``summary(record, scenario)`` plays the record again one answer at a time (``moves``) and reads everything from
what each answer changed: a ``Move`` holds a small snapshot of the game before the answer and after it (the game
having run on to its next question), the events in between and, for an attack roll, the dice rolled. Each
statistic is a small function over the list of moves; a new statistic is a new such function.

What the numbers mean:

- **Round of a move**: the round in which its answer was given. All that an answer brings about counts for that
  round, also when the round ends before the next question (a ship destroyed by the last maneuver of a round).
- **Damage**: shields removed plus damage cards dealt, and the hull points a squadron lost. Shields are counted per
  ship and move as the drop of the ship's shield total, so moving a shield between hull zones is not damage; cards
  are the ``damage_card_dealt`` events, a squadron's hull the ``squadron_damaged`` ones. Repairs are not subtracted:
  the damage counts as it happens.
- **Damage showing on dice**: the hit icons, and the critical icons in an attack in which they are damage
  (``counts_criticals``, the attack flow's own rule: never against a squadron, and from a squadron only with the
  keyword that says so).
- ``damage_by_unit``: damage the defender of an attack takes while that attack is in progress (the ``attack``
  binding names it before the answer) is the attacker's, a ship's or a squadron's; the ships are listed first. All
  other damage (obstacles, overlapping ships) is in ``other_damage``, by the player who received it. So for each
  player, the enemy units' damage plus that player's ``other_damage`` is every shield point, damage card and hull
  point their units lost.
- ``squadrons_lost``: how many squadrons each player lost; ``points_from_squadrons``: what each player scored for the
  enemy squadrons destroyed. The rest of a player's points are for the enemy ships in ``ships_lost``.
- ``damage_stopped``: by the defending player, for each attack in which the defender spent at least one defense
  token: the damage showing in the pool when the defender was first asked to spend tokens (after accuracy is
  spent; of a squadron, no more than the hull it had left, as it could not lose more), minus the damage the defender
  then took, when that is more than zero. It is the net effect of all the tokens of the attack together: a brace
  halving, an evade cancelling a die or rerolling it to a lower face (an evade reroll that comes out higher lowers the
  attack's figure, never below zero). Redirected damage is still taken, so a redirect stops nothing. An attack still
  in progress where the record ends is not counted.
- ``dice``: by attacking player, over each attack's first roll of its whole pool (the ``roll`` chance): ``actual``
  is the damage showing on those faces as rolled, and ``expected`` the sum of each rolled die's mean damage in that
  attack over the ruleset's faces for its colour. Dice added or rerolled afterwards (concentrate
  fire, evade) and accuracy spending are not part of it.
- ``points_by_round``: each player's points for destroyed enemy ships and squadrons, cumulative, one entry per
  round begun. ``scores`` is the game result's (which a ruleset's scoring may floor); for an unfinished record it is
  the points so far, and ``winner`` and ``margin`` are None.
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
from armada.rules.flow.attack import SPEND_DEFENSE_TOKEN, counts_criticals, pool_damage
from armada.rules.flow.damage import SHIP_DESTROYED, SQUADRON_DAMAGED, SQUADRON_DESTROYED
from armada.rules.flow.round import FIRST_ROUND
from armada.rules.windows import DONE
from armada.scenarios.scenario import Scenario

HIT, CRITICAL = "hit", "crit"  # the die icons that can be damage (dice.toml)
Dice = Sequence[tuple[str, str]]  # (colour, face)


# ---- the step loop ----

@dataclass(frozen=True)
class Snapshot:
    """What the statistics read of the game at a question (or at its end)."""

    round: int
    scores: tuple[int, ...]  # points for destroyed enemy ships and squadrons, by player
    shields: dict[int, int]  # ship uid -> its shields over all hull zones
    attack: AttackState | None  # the attack in progress
    criticals: bool  # critical icons are damage in that attack
    showing: int | None  # what the defender, asked to spend defense tokens, could lose by the dice showing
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
    attack: AttackState | None = g.bindings.get(ATTACK)
    showing = None
    if attack is not None and isinstance(asked, Decision) and asked.kind == SPEND_DEFENSE_TOKEN:
        hull = next((s.hull for s in g.squadrons if s.uid == attack.defender), None)
        showing = pool_damage(g, game.ctx, attack)
        showing = showing if hull is None else min(showing, hull)
    return Snapshot(g.round, tuple(p.score for p in g.players), {s.uid: sum(s.shields.values()) for s in g.ships},
                    attack, attack is not None and counts_criticals(g, game.ctx, attack), showing, asked)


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
    return {u.uid: u.owner for u in (*game.state.ships, *game.state.squadrons)}


def _damage_taken(move: Move) -> Counter[int]:
    """Damage each ship and squadron (by uid) took in the move: the drop of a ship's shields and the damage cards
    dealt to it, the hull points a squadron lost."""
    taken: Counter[int] = Counter()
    for uid, shields in move.before.shields.items():
        taken[uid] += max(0, shields - move.after.shields[uid])
    for e in move.events:
        if e.kind == DAMAGE_CARD_DEALT:
            taken[e.data[0]] += 1
        elif e.kind == SQUADRON_DAMAGED:
            uid, lost, _ = e.data
            taken[uid] += lost
    return taken


def _damage_on(game: Game, dice: Dice, criticals: bool) -> int:
    """The damage showing on ``dice``, in an attack in which critical icons are damage or not."""
    icons = game.ctx.ruleset.dice.icons
    return sum(icons[face][HIT] + (icons[face][CRITICAL] if criticals else 0) for _, face in dice)


def _attacks(all_moves: Sequence[Move]) -> list[list[Move]]:
    """The moves of each finished attack: those answered while it was in progress. An attack is over when the
    move leaves no attack in progress, or another one: a salvo, or a squadron's counter, follows the attack
    it answers with no question in between, and differs from it in kind."""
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
    """What each ship and squadron (by uid) is called: the name its player gave the ship, or else its card's, numbered
    from the second on when a player has the card several times, in fleet order (named ships counted)."""
    count: Counter[tuple[int, str]] = Counter()
    out = {}
    for unit, cards in (*((s, game.ctx.cards) for s in game.state.ships),
                        *((s, game.ctx.squadron_cards) for s in game.state.squadrons)):
        count[unit.owner, unit.card_id] += 1
        n = count[unit.owner, unit.card_id]
        name = cards[unit.card_id].name
        out[unit.uid] = given.get(unit.uid) or (name if n == 1 else f"{name} ({n})")
    return out


# ---- the statistics ----

def points_by_round(game: Game, all_moves: Sequence[Move]) -> list[list[int]]:
    rounds = range(FIRST_ROUND, game.state.round + 1)
    return [[sum(m.after.scores[p] - m.before.scores[p] for m in all_moves if m.round <= r) for r in rounds]
            for p in range(len(game.state.players))]


def damage_by_unit(game: Game, all_moves: Sequence[Move],
                   names: Mapping[int, str]) -> tuple[list[dict[str, Any]], list[int]]:
    """(``damage_by_unit``: every ship, then every squadron, in fleet order with the damage its attacks did,
    ``other_damage``)."""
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
             for s in (*game.state.ships, *game.state.squadrons)]
    return units, other


def ships_lost(game: Game, all_moves: Sequence[Move], names: Mapping[int, str]) -> list[dict[str, Any]]:
    owners = _owners(game)
    return [{"player": owners[e.data[0]], "uid": e.data[0], "name": names[e.data[0]], "round": move.round}
            for move in all_moves for e in move.events if e.kind == SHIP_DESTROYED]


def squadrons_lost(game: Game, all_moves: Sequence[Move]) -> tuple[list[int], list[int]]:
    """(``squadrons_lost``, ``points_from_squadrons``), each by player."""
    lost, points = [0] * len(game.state.players), [0] * len(game.state.players)
    for move in all_moves:
        for e in move.events:
            if e.kind == SQUADRON_DESTROYED:
                _, owner, worth = e.data
                lost[owner] += 1
                points[1 - owner] += worth
    return lost, points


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
        a, showing = next((m.before.attack, m.before.showing) for m in attack_moves
                          if m.before.showing is not None)  # the first time the defender is asked
        assert a is not None
        taken = sum(_damage_taken(m)[a.defender] for m in attack_moves)
        out[owners[a.defender]] += max(0, showing - taken)
    return out


def dice(game: Game, all_moves: Sequence[Move]) -> list[dict[str, Any]]:
    owners = _owners(game)
    spec = game.ctx.ruleset.dice.dice
    mean = {(color, criticals): _damage_on(game, [(color, f) for f in die.faces], criticals) / len(die.faces)
            for color, die in spec.items() for criticals in (False, True)}
    out = [{"player": p, "actual": 0, "expected": 0.0} for p in range(len(game.state.players))]
    for move in all_moves:
        if move.rolled is None or move.before.attack is None:
            continue
        luck = out[owners[move.before.attack.attacker]]
        luck["actual"] += _damage_on(game, move.rolled, move.before.criticals)
        luck["expected"] += sum(mean[color, move.before.criticals] for color, _ in move.rolled)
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
    lost, points = squadrons_lost(game, all_moves)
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
        "squadrons_lost": lost,
        "points_from_squadrons": points,
        "damage_stopped": damage_stopped(game, all_moves),
        "dice": dice(game, all_moves),
    }
