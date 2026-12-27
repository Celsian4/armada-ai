"""The public log: what happened in a game, as one player may know it, each line with its round and phase.

The engine's own event log (``GameState.events``) holds only what the rules need remembered (dials, damage
cards, destroyed ships, reshuffles). A page that tells the battle wants more: attacks, dice, tokens, shields,
moves. Those are not added to the engine's log (that would change the engine's state for the sake of a page):
they are read off here, from two successive observations of one player. ``changes(ctx, before, after)`` compares
what that player could see before a step and after it, and tells the difference as log lines. So a log holds
nothing its reader could not have seen on the table, and it is the same whenever the same answers are applied
again (a room loaded from its record tells the same log).

One kind of line is not read off the game, because the game does not know of it: that a player's time ran out
(``time_ran_out``). Whoever keeps the time tells it with ``PublicLog.note``, just before the first answer given for
that player.

One step is one answer or one chance outcome. What several rules change within a step is told together, in
this order: the attack (declared, dice, accuracy, defense tokens, the damage total); defense tokens that changed
otherwise (readied, or spent in the step that ended an attack); ships (activated, commands and command tokens,
speed, moves, shields, damage cards discarded); the damage dealt and the engine's own events of the step; the end
of an attack with what it did, and the salvo that answers it if there is one (declared); pass tokens and scores;
then the round and the phase that began.

The step that ends an attack (the engine drops the attack once its damage is suffered) is told from what is on
the table after it: a token of the defender that went from ready to exhausted or exhausted to discarded in that
step was spent in it (``defense_token_spent``), and ``attack_ended`` closes every attack with the damage its
defender suffered from it, shields and damage cards together. That damage may be suffered over more than one
step (a deal can wait for a reshuffle of the deck), so ``changes`` is given the damage told so far for the attack
in progress, and ``attack_damage`` works out the new figure from a step's lines. Lines carry the round and phase
the step began in, except ``round_started`` and ``phase_started``, which carry the new ones. Phases a step
passes through without a decision (the squadron and status phases of a round) get no line; the phase the game
ends in (``over``) gets none either.

A line is ``{"kind", "round", "phase", ...}`` with the fields ``ENTRY_FIELDS`` lists for its kind: ships by uid
(``ship``, ``attacker``, ``defender``), hull zones by name, ``token_index`` an index into the ship's defense tokens.
"""

from __future__ import annotations

import logging
from collections import Counter
from collections.abc import Iterable
from typing import Any

from armada.engine.deck import DECK_RESHUFFLED
from armada.engine.events import Event
from armada.engine.game import EngineContext, Game
from armada.engine.observation import Observation, ShipView, observe
from armada.engine.records import _encode
from armada.engine.steps import Decision
from armada.rules.attack import ATTACK, DAMAGE_CARD_DEALT, FACEDOWN, FACEUP, AttackState
from armada.rules.flow.attack import SPENT
from armada.rules.flow.activation import DIAL_REVEALED, DISCARD_COMMAND_TOKEN, EndActivation
from armada.rules.flow.command_phase import DIAL_SET
from armada.rules.flow.damage import SHIP_DESTROYED
from armada.rules.flow.end import OVER

log = logging.getLogger(__name__)

# The engine's events as lines: the names of an event's data, in order. A redacted event has fewer items, so
# what its reader may not see (the command of the opponent's dial, a face-down card's name) is simply not there.
ENGINE_EVENTS: dict[str, tuple[str, ...]] = {
    DIAL_SET: ("ship", "command"),
    DIAL_REVEALED: ("ship", "command"),
    DAMAGE_CARD_DEALT: ("ship", "face", "card"),  # face: "faceup" or "facedown"
    SHIP_DESTROYED: ("ship",),
    DECK_RESHUFFLED: ("deck",),
}
TIME_RAN_OUT = "time_ran_out"  # a line ``PublicLog.note`` is given: a player's time is up
OTHER_EVENT = "event"  # an engine event this module has no names for: its kind as ``event`` and its ``data``

# Every kind of line: the fields it always has, and those it may have.
ENTRY_FIELDS: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] = {
    "round_started": ((), ()),
    "phase_started": ((), ()),
    "ship_activated": (("ship",), ()),
    "command_resolved": (("ship", "command"), ()),
    "command_token_gained": (("ship", "command"), ()),
    "command_token_spent": (("ship", "command"), ()),
    "command_token_discarded": (("ship", "command"), ()),  # over the ship's limit of tokens
    "speed_changed": (("ship", "speed", "was"), ()),
    "ship_moved": (("ship", "speed", "from", "to"), ()),  # poses: [x mm, y mm, heading radians]
    # attack_kind: "ship", or "salvo" for the attack a defender answers with
    "attack_declared": (("attacker", "attacking_zone", "defender", "defending_zone", "range", "obstructed",
                         "attack_kind"), ()),
    "dice_rolled": (("attacker", "pool"), ()),  # pool: [{color, face}], the attack's pool as rolled
    "dice_changed": (("attacker", "pool"), ()),  # a die added, rerolled or removed: the whole pool after it
    "accuracy_spent": (("attacker", "defender", "token_index", "token_type"), ()),  # the defender's token it locks
    "defense_token_spent": (("ship", "token_index", "token_type", "state"), ()),  # state: what the token is now
    "damage_totaled": (("attacker", "defender", "damage"), ("was",)),  # was: the total before a token changed it
    "shields_lost": (("ship", "zone", "amount", "shields", "attack", "redirected"), ()),  # shields: left there
    "shields_gained": (("ship", "zone", "amount", "shields"), ()),
    "shields_moved": (("ship", "from_zone", "to_zone", "amount"), ()),
    "hull_damaged": (("ship", "amount", "attack"), ("zone",)),  # amount: damage cards; zone: of an attack
    "damage_card_discarded": (("ship", "face"), ("card",)),  # repaired; card: the name of a face-up one
    "defense_token_changed": (("ship", "token_index", "token_type", "state", "was"), ()),  # not spent: readied, ...
    # every attack ends with one: damage is what its defender suffered from it (shields and damage cards);
    # destroyed: the defender is destroyed
    "attack_ended": (("attacker", "attacking_zone", "defender", "defending_zone", "damage", "destroyed"), ()),
    "pass_token_spent": (("player",), ()),
    "score_changed": (("player", "score", "was"), ()),
    TIME_RAN_OUT: (("player",), ()),
    DIAL_SET: (("ship",), ("command",)),
    DIAL_REVEALED: (("ship", "command"), ()),
    DAMAGE_CARD_DEALT: (("ship", "face"), ("card",)),
    SHIP_DESTROYED: (("ship",), ()),
    DECK_RESHUFFLED: (("deck",), ()),
    OTHER_EVENT: (("event", "data"), ()),
}


class PublicLog:
    """The log of a game for each of its players, kept by whoever applies the game's steps.

    Make it once the game is at its first ask, and call ``advance`` after every answer and chance outcome;
    ``note`` adds a line that is not the game's. Each step costs the same however long the game has run: only that
    step's two observations are compared, and ``entries`` hands out the lines from a given index on.

    A fault while telling a step is logged (the game's position only, nothing a player holds) and the step's
    lines for that player are left out: the log goes on from the next step, and the game is not held up by it.
    """

    def __init__(self, game: Game) -> None:
        self._ctx = game.ctx
        self._last = [observe(game, p.index) for p in game.state.players]
        self._entries = [changes(self._ctx, None, obs) for obs in self._last]
        self._suffered = [0 for _ in self._last]  # damage told so far for the attack in progress, per player

    def advance(self, game: Game) -> list[list[dict[str, Any]]]:
        """Note what the step just taken changed, for each player from that player's own observations. Returns
        each player's new lines."""
        added: list[list[dict[str, Any]]] = []
        for player, before in enumerate(self._last):
            lines: list[dict[str, Any]] = []
            try:
                after = observe(game, player)
                self._last[player] = after
                lines = changes(self._ctx, before, after, self._suffered[player])
                self._suffered[player] = attack_damage(lines, self._suffered[player])
            except Exception:
                log.exception("the battle log could not tell a step for player %s (round %s, phase %s)",
                              player, game.state.round, game.state.phase)
                lines = []
            self._entries[player].extend(lines)
            added.append(lines)
        return added

    def note(self, line: dict[str, Any]) -> list[list[dict[str, Any]]]:
        """Add a line that no step of the game tells (``kind`` and its fields, nothing one player may not know) to
        every player's log, with the round and phase the game is in. Returns each player's new lines."""
        added = [[_stamped(obs, dict(line))] for obs in self._last]
        for entries, lines in zip(self._entries, added):
            entries.extend(lines)
        return added

    def entries(self, player: int, start: int = 0) -> list[dict[str, Any]]:
        """The log as ``player`` may read it, oldest first, from line ``start`` on (all of it by default)."""
        return self._entries[player][start:]

    def length(self, player: int) -> int:
        """How many lines ``player``'s log has."""
        return len(self._entries[player])


def changes(ctx: EngineContext, before: Observation | None, after: Observation,
            suffered: int = 0) -> list[dict[str, Any]]:
    """The lines of one step, from what one player saw before it and sees after it; the opening lines of a game
    when there is no ``before``. ``suffered`` is the damage told so far for the attack in progress before the
    step (see ``attack_damage``)."""
    if before is None:
        return [_stamped(after, line) for line in _begun(None, after)]
    ended = _ended_attack(before, after)
    now = _attack_of(after)
    begins = _attack_lines(before, after)
    answered = ended is not None and now is not None and not _same_attack(ended, now)  # by a salvo, declared after it
    lines = [*([] if answered else begins), *_defense_token_lines(before, after, ended),
             *_ship_lines(before, after, ended or now)]
    new_events = after.events[len(before.events):]
    lines += _hull_lines(new_events, ended or now)
    lines += [_event_line(e) for e in new_events]
    if ended is not None:
        defender = next(v for v in after.ships if v.uid == ended.defender)
        lines.append({"kind": "attack_ended", "attacker": ended.attacker, "attacking_zone": ended.attacking_zone,
                      "defender": ended.defender, "defending_zone": ended.defending_zone,
                      "damage": attack_damage(lines, suffered), "destroyed": defender.destroyed})
    if answered:
        lines += begins
    lines += _player_lines(before, after)
    return [_stamped(before, line) for line in lines] + [_stamped(after, line) for line in _begun(before, after)]


def attack_damage(lines: Iterable[dict[str, Any]], suffered: int = 0) -> int:
    """The damage told for the attack in progress after ``lines`` (one step's), when ``suffered`` had been told
    before them: an attack's shields lost and damage cards add to it, a new attack and the end of one start it
    again from 0."""
    for line in lines:
        kind = line["kind"]
        if kind in ("attack_declared", "attack_ended"):
            suffered = 0
        elif kind in ("shields_lost", "hull_damaged") and line["attack"]:
            suffered += line["amount"]
    return suffered


# ---- parts ----

def _stamped(obs: Observation, line: dict[str, Any]) -> dict[str, Any]:
    kind = line.pop("kind")
    return {"kind": kind, "round": obs.round, "phase": obs.phase, **{k: _encode(v) for k, v in line.items()}}


def _begun(before: Observation | None, after: Observation) -> list[dict[str, Any]]:
    if after.phase == OVER:
        return []
    new_round = before is None or after.round != before.round
    new_phase = new_round or after.phase != before.phase  # type: ignore[union-attr]
    return [{"kind": kind} for kind, new in (("round_started", new_round), ("phase_started", new_phase)) if new]


def _attack_of(obs: Observation) -> AttackState | None:
    return dict(obs.bindings).get(ATTACK)  # type: ignore[return-value]


def _ended_attack(before: Observation, after: Observation) -> AttackState | None:
    """The attack the step ended, as it last stood: the one before the step when it is gone after it (or another
    has begun), or the one still bound when the game ended in the middle of it."""
    was, now = _attack_of(before), _attack_of(after)
    if now is not None and after.phase == OVER:
        return now
    if was is not None and (now is None or not _same_attack(was, now)):
        return was
    return None


def _same_attack(a: AttackState, b: AttackState) -> bool:
    return (a.kind, a.attacker, a.attacking_zone, a.defender, a.defending_zone) == (
        b.kind, b.attacker, b.attacking_zone, b.defender, b.defending_zone)


def _pool(a: AttackState) -> list[dict[str, str]]:
    return [{"color": color, "face": face} for color, face in a.pool]


def _attack_lines(before: Observation, after: Observation) -> list[dict[str, Any]]:
    a = _attack_of(after)
    if a is None:
        return []
    was = _attack_of(before)
    out: list[dict[str, Any]] = []
    if was is None or not _same_attack(was, a):
        out.append({"kind": "attack_declared", "attacker": a.attacker, "attacking_zone": a.attacking_zone,
                    "defender": a.defender, "defending_zone": a.defending_zone, "range": a.range,
                    "obstructed": a.obstructed, "attack_kind": a.kind})
        was = None
    old_pool = was.pool if was is not None else ()
    if a.pool != old_pool:
        out.append({"kind": "dice_changed" if old_pool else "dice_rolled", "attacker": a.attacker, "pool": _pool(a)})
    defender = next(v for v in after.ships if v.uid == a.defender)

    def token(i: int) -> tuple[str, str]:
        return defender.tokens[i] if i < len(defender.tokens) else ("", "")

    for i in a.locked_tokens[len(was.locked_tokens) if was is not None else 0:]:
        out.append({"kind": "accuracy_spent", "attacker": a.attacker, "defender": a.defender, "token_index": i,
                    "token_type": token(i)[0]})
    for i in a.spent_tokens[len(was.spent_tokens) if was is not None else 0:]:
        kind, state = token(i)
        if not kind:  # the step ended the game, and the destroyed defender's tokens are gone
            kind, old = next(v for v in before.ships if v.uid == a.defender).tokens[i]
            state = SPENT[old]
        out.append({"kind": "defense_token_spent", "ship": a.defender, "token_index": i, "token_type": kind,
                    "state": state})
    old_damage = was.damage if was is not None else None
    if a.damage is not None and a.damage != old_damage:
        out.append({"kind": "damage_totaled", "attacker": a.attacker, "defender": a.defender, "damage": a.damage,
                    **({} if old_damage is None else {"was": old_damage})})
    return out


def _defense_token_lines(before: Observation, after: Observation,
                         ended: AttackState | None) -> list[dict[str, Any]]:
    """Defense tokens whose state changed in the step and that ``_attack_lines`` has not told as spent. In the
    step that ended an attack (``ended``), a token of its defender that went the way spending takes it was spent
    then; any other change is ``defense_token_changed``."""
    told: set[tuple[int, int]] = set()
    now, was = _attack_of(after), _attack_of(before)
    if now is not None:
        start = len(was.spent_tokens) if was is not None and _same_attack(was, now) else 0
        told = {(now.defender, i) for i in now.spent_tokens[start:]}
    out: list[dict[str, Any]] = []
    for old_ship, ship in zip(before.ships, after.ships):
        if ship.destroyed:
            continue
        for i, ((kind, old), (_, state)) in enumerate(zip(old_ship.tokens, ship.tokens)):
            if old == state or (ship.uid, i) in told:
                continue
            if ended is not None and ended.defender == ship.uid and SPENT.get(old) == state:
                out.append({"kind": "defense_token_spent", "ship": ship.uid, "token_index": i, "token_type": kind,
                            "state": state})
            else:
                out.append({"kind": "defense_token_changed", "ship": ship.uid, "token_index": i,
                            "token_type": kind, "state": state, "was": old})
    return out


def _activating(obs: Observation) -> set[int]:
    return {step.ship for step in obs.stack if isinstance(step, EndActivation)}


def _ship_lines(before: Observation, after: Observation, attack: AttackState | None) -> list[dict[str, Any]]:
    """What changed on the ships; ``attack`` is the attack the step's damage belongs to, if any."""
    out: list[dict[str, Any]] = []
    started = _activating(after) - _activating(before)
    asked = before.pending
    discarding = isinstance(asked, Decision) and asked.kind == DISCARD_COMMAND_TOKEN
    for was, now in zip(before.ships, after.ships):
        uid = now.uid
        if uid in started:
            out.append({"kind": "ship_activated", "ship": uid})
        for command in now.resolved_commands[len(was.resolved_commands):]:
            out.append({"kind": "command_resolved", "ship": uid, "command": command})
        if not now.destroyed:
            out += _token_lines(was, now, discarding)
        if now.speed != was.speed:
            out.append({"kind": "speed_changed", "ship": uid, "speed": now.speed, "was": was.speed})
        if now.pose != was.pose:
            out.append({"kind": "ship_moved", "ship": uid, "speed": now.speed, "from": was.pose, "to": now.pose})
        out += _shield_lines(was, now, attack if attack is not None and attack.defender == uid else None)
        if not now.destroyed:
            gone = Counter(was.faceup) - Counter(now.faceup)
            out += [{"kind": "damage_card_discarded", "ship": uid, "face": FACEUP, "card": card}
                    for card in sorted(gone.elements())]
            out += [{"kind": "damage_card_discarded", "ship": uid, "face": FACEDOWN}
                    for _ in range(was.facedown_count - now.facedown_count)]
    return out


def _token_lines(was: ShipView, now: ShipView, discarding: bool) -> list[dict[str, Any]]:
    had, has = Counter(was.command_tokens), Counter(now.command_tokens)
    lost = "command_token_discarded" if discarding else "command_token_spent"
    return ([{"kind": "command_token_gained", "ship": now.uid, "command": c} for c in sorted((has - had).elements())]
            + [{"kind": lost, "ship": now.uid, "command": c} for c in sorted((had - has).elements())])


def _shield_lines(was: ShipView, now: ShipView, attack: AttackState | None) -> list[dict[str, Any]]:
    """Shields that changed; ``attack`` is the attack this ship is defending against, if any."""
    old = dict(was.shields)
    diffs = [(zone, n - old[zone], n) for zone, n in now.shields if n != old[zone]]
    if attack is None and len(diffs) == 2 and diffs[0][1] == -diffs[1][1]:
        (source, _, _), (target, amount, _) = sorted(diffs, key=lambda d: d[1])
        return [{"kind": "shields_moved", "ship": now.uid, "from_zone": source, "to_zone": target, "amount": amount}]
    out: list[dict[str, Any]] = []
    for zone, change, left in diffs:
        if change > 0:
            out.append({"kind": "shields_gained", "ship": now.uid, "zone": zone, "amount": change, "shields": left})
        else:
            out.append({"kind": "shields_lost", "ship": now.uid, "zone": zone, "amount": -change, "shields": left,
                        "attack": attack is not None,
                        "redirected": attack is not None and zone != attack.defending_zone})
    return out


def _hull_lines(events: Iterable[Event], attack: AttackState | None) -> list[dict[str, Any]]:
    """The damage cards a step dealt, per ship; with the hull zone when they are an attack's on its defender."""
    dealt = Counter(e.data[0] for e in events if e.kind == DAMAGE_CARD_DEALT)
    out = []
    for uid, amount in sorted(dealt.items()):
        attacked = attack is not None and attack.defender == uid
        out.append({"kind": "hull_damaged", "ship": uid, "amount": amount, "attack": attacked,
                    **({"zone": attack.defending_zone} if attacked else {})})  # type: ignore[union-attr]
    return out


def _event_line(e: Event) -> dict[str, Any]:
    names = ENGINE_EVENTS.get(e.kind)
    if names is None or len(e.data) > len(names):
        return {"kind": OTHER_EVENT, "event": e.kind, "data": e.data}
    return {"kind": e.kind, **dict(zip(names, e.data))}


def _player_lines(before: Observation, after: Observation) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    for was, now in zip(before.players, after.players):
        out += [{"kind": "pass_token_spent", "player": now.index} for _ in range(was.pass_tokens - now.pass_tokens)]
        if now.score != was.score:
            out.append({"kind": "score_changed", "player": now.index, "score": now.score, "was": was.score})
    return out
