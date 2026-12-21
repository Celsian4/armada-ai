"""The public log: what happened in a game, as one player may know it, each line with its round and phase.

The engine's own event log (``GameState.events``) holds only what the rules need remembered (dials, damage
cards, destroyed ships, reshuffles). A page that tells the battle wants more: attacks, dice, tokens, shields,
moves. Those are not added to the engine's log (that would change the engine's state for the sake of a page):
they are read off here, from two successive observations of one player. ``changes(ctx, before, after)`` compares
what that player could see before a step and after it, and tells the difference as log lines. So a log holds
nothing its reader could not have seen on the table, and it is the same whenever the same answers are applied
again (a room loaded from its record tells the same log).

One step is one answer or one chance outcome. What several rules change within a step is told together, in
this order: the attack (declared, dice, accuracy, defense tokens, the damage total); ships (activated, commands
and command tokens, speed, moves, shields, damage cards discarded); the damage dealt and the engine's own events
of the step; pass tokens and scores; then the round and the phase that began. Lines carry the round and phase
the step began in, except ``round_started`` and ``phase_started``, which carry the new ones. Phases a step
passes through without a decision (the squadron and status phases of a round) get no line; the phase the game
ends in (``over``) gets none either.

A line is ``{"kind", "round", "phase", ...}`` with the fields ``ENTRY_FIELDS`` lists for its kind: ships by uid
(``ship``, ``attacker``, ``defender``), hull zones by name, ``token_index`` an index into the ship's defense tokens.
"""

from __future__ import annotations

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
from armada.rules.flow.activation import DIAL_REVEALED, DISCARD_COMMAND_TOKEN, EndActivation
from armada.rules.flow.command_phase import DIAL_SET
from armada.rules.flow.damage import SHIP_DESTROYED
from armada.rules.flow.end import OVER

# The engine's events as lines: the names of an event's data, in order. A redacted event has fewer items, so
# what its reader may not see (the command of the opponent's dial, a face-down card's name) is simply not there.
ENGINE_EVENTS: dict[str, tuple[str, ...]] = {
    DIAL_SET: ("ship", "command"),
    DIAL_REVEALED: ("ship", "command"),
    DAMAGE_CARD_DEALT: ("ship", "face", "card"),  # face: "faceup" or "facedown"
    SHIP_DESTROYED: ("ship",),
    DECK_RESHUFFLED: ("deck",),
}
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
    "attack_declared": (("attacker", "attacking_zone", "defender", "defending_zone", "range", "obstructed"), ()),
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
    "pass_token_spent": (("player",), ()),
    "score_changed": (("player", "score", "was"), ()),
    DIAL_SET: (("ship",), ("command",)),
    DIAL_REVEALED: (("ship", "command"), ()),
    DAMAGE_CARD_DEALT: (("ship", "face"), ("card",)),
    SHIP_DESTROYED: (("ship",), ()),
    DECK_RESHUFFLED: (("deck",), ()),
    OTHER_EVENT: (("event", "data"), ()),
}


class PublicLog:
    """The log of a game for each of its players, kept by whoever applies the game's steps.

    Make it once the game is at its first ask, and call ``advance`` after every answer and chance outcome.
    """

    def __init__(self, game: Game) -> None:
        self._ctx = game.ctx
        self._last = [observe(game, p.index) for p in game.state.players]
        self._entries = [changes(self._ctx, None, obs) for obs in self._last]

    def advance(self, game: Game) -> None:
        """Note what the step just taken changed, for each player from that player's own observations."""
        for player, before in enumerate(self._last):
            after = observe(game, player)
            self._entries[player].extend(changes(self._ctx, before, after))
            self._last[player] = after

    def entries(self, player: int) -> list[dict[str, Any]]:
        """The whole log as ``player`` may read it, oldest first."""
        return list(self._entries[player])


def changes(ctx: EngineContext, before: Observation | None, after: Observation) -> list[dict[str, Any]]:
    """The lines of one step, from what one player saw before it and sees after it; the opening lines of a game
    when there is no ``before``."""
    if before is None:
        return [_stamped(after, line) for line in _begun(None, after)]
    lines = [*_attack_lines(before, after), *_ship_lines(before, after)]
    new_events = after.events[len(before.events):]
    lines += _hull_lines(new_events, _attack_of(after) or _attack_of(before))
    lines += [_event_line(e) for e in new_events]
    lines += _player_lines(before, after)
    return [_stamped(before, line) for line in lines] + [_stamped(after, line) for line in _begun(before, after)]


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


def _same_attack(a: AttackState, b: AttackState) -> bool:
    return (a.attacker, a.attacking_zone, a.defender, a.defending_zone) == (
        b.attacker, b.attacking_zone, b.defender, b.defending_zone)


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
                    "obstructed": a.obstructed})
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
        out.append({"kind": "defense_token_spent", "ship": a.defender, "token_index": i, "token_type": token(i)[0],
                    "state": token(i)[1]})
    old_damage = was.damage if was is not None else None
    if a.damage is not None and a.damage != old_damage:
        out.append({"kind": "damage_totaled", "attacker": a.attacker, "defender": a.defender, "damage": a.damage,
                    **({} if old_damage is None else {"was": old_damage})})
    return out


def _activating(obs: Observation) -> set[int]:
    return {step.ship for step in obs.stack if isinstance(step, EndActivation)}


def _ship_lines(before: Observation, after: Observation) -> list[dict[str, Any]]:
    out: list[dict[str, Any]] = []
    started = _activating(after) - _activating(before)
    attack = _attack_of(after) or _attack_of(before)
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
