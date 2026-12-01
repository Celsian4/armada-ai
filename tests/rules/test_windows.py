import dataclasses
import random
from dataclasses import dataclass

import pytest

from armada.data.cards import load_ship_card
from armada.engine.events import Event
from armada.engine.game import EngineContext, Game
from armada.engine.state import GameState, ShipState
from armada.engine.steps import Step
from armada.geometry.primitives import Pose
from armada.rules import checks, windows
from armada.rules.windows import DONE, MomentEntry, OpenMoment

ATTACK_BINDINGS = (
    ("attacker", 1), ("defender", 2), ("attacking_zone", "front"),
    ("defending_zone", "front"), ("pool", ()), ("range", "medium"),
)


@dataclass(frozen=True)
class Note(Step):
    text: str

    def run(self, g, ctx):
        g.events.append(Event("note", (0, 1), (self.text,)))


def notes(g):
    return [e.data[0] for e in g.state.events if e.kind == "note"]


def entry(key, owner, *, optional=False, limit=None):
    return MomentEntry(key=key, owner=owner, optional=optional, limit=limit, label=f"use {key}",
                       steps=(Note(f"{key}-1"), Note(f"{key}-2")))


def provider(*entries):
    def entries_for(g, ctx, moment, bindings):
        return tuple(entries) if moment == "attack.spend_defense_tokens" else ()
    return entries_for


def make_game(steps, entries=(), *, first_player=0, cards=None):
    state = GameState(
        ruleset_id="toy", round=1, phase="toy", first_player=first_player, turn_player=0,
        players=[], ships=[], obstacles=(), decks=[], deck_of_player=(0, 0),
        stack=list(reversed(steps)), rng=random.Random(1), history=[], events=[], bindings={},
    )
    ctx = EngineContext(entries_for=provider(*entries), cards=cards or {})
    return Game.from_state(state, ctx)


def window():
    return OpenMoment("attack.spend_defense_tokens", ATTACK_BINDINGS)


def test_open_moment_is_frozen_dataclass():
    assert dataclasses.is_dataclass(OpenMoment) and OpenMoment.__dataclass_params__.frozen
    assert dataclasses.is_dataclass(MomentEntry) and MomentEntry.__dataclass_params__.frozen


@pytest.mark.parametrize("first", [0, 1])
def test_mandatory_first_player_first(first):
    # Canonical order lists the second player's entries first, to prove the window reorders.
    second = 1 - first
    entries = (entry("s-a", second), entry("s-b", second), entry("f-a", first), entry("f-b", first))
    g = make_game([window(), Note("after")], entries, first_player=first)
    assert g.current() is None
    assert notes(g) == ["f-a-1", "f-a-2", "f-b-1", "f-b-2", "s-a-1", "s-a-2", "s-b-1", "s-b-2", "after"]


def test_optional_offered_until_done():
    entries = (entry("p1-x", 1, optional=True), entry("p0-x", 0, optional=True),
               entry("p0-y", 0, optional=True), entry("m", 1))
    g = make_game([window(), Note("after")], entries, first_player=0)

    d = g.current()
    assert notes(g) == ["m-1", "m-2"]  # mandatory before any offer
    assert (d.kind, d.player) == ("use_effect", 0)
    assert [o.payload for o in d.options] == ["p0-x", "p0-y", DONE]
    assert [o.label for o in d.options] == ["use p0-x", "use p0-y", "done"]

    g.apply("p0-y")
    d = g.current()
    assert notes(g)[-2:] == ["p0-y-1", "p0-y-2"]  # the entry's steps resolve before the next offer
    assert (d.player, [o.payload for o in d.options]) == (0, ["p0-x", DONE])

    g.apply(DONE)
    d = g.current()
    assert (d.player, [o.payload for o in d.options]) == (1, ["p1-x", DONE])

    g.apply("p1-x")  # last entry used: nothing left to offer, the window closes
    assert g.current() is None
    assert notes(g)[-3:] == ["p1-x-1", "p1-x-2", "after"]


def test_done_closes_only_that_players_offers():
    entries = (entry("p0-x", 0, optional=True), entry("p1-x", 1, optional=True))
    g = make_game([window()], entries, first_player=1)
    assert g.current().player == 1
    g.apply(DONE)
    assert g.current().player == 0
    g.apply(DONE)
    assert g.current() is None
    assert notes(g) == []


def test_once_per_attack_limit():
    e = entry("brace", 0, optional=True, limit="once_per_attack")
    g = make_game([window(), window()], (e,))
    g.apply("brace")
    # The second window in the same attack does not offer it again.
    assert g.current() is None
    assert notes(g) == ["brace-1", "brace-2"]
    assert ("used", "once_per_attack", "brace") in g.state.bindings

    windows.clear_limit(g.state, "once_per_attack")
    assert ("used", "once_per_attack", "brace") not in g.state.bindings
    g.state.stack.append(window())
    assert [o.payload for o in g.current().options] == ["brace", DONE]


def test_clear_limit_keeps_other_limits():
    g = make_game([])
    g.state.bindings.update({("used", "once_per_attack", "a"): True,
                             ("used", "once_per_round", "b"): True, "other": 1})
    windows.clear_limit(g.state, "once_per_attack")
    assert g.state.bindings == {("used", "once_per_round", "b"): True, "other": 1}


def test_binding_names_must_match_moment_context():
    g = make_game([OpenMoment("attack.spend_defense_tokens", (("ship", 1), ("owner", 0)))])
    with pytest.raises(ValueError, match="attack.spend_defense_tokens"):
        g.current()


def test_unknown_moment_rejected():
    g = make_game([OpenMoment("attack.no_such_moment", ATTACK_BINDINGS)])
    with pytest.raises(ValueError, match="attack.no_such_moment"):
        g.current()


def test_checks_read_card_data():
    card = load_ship_card("cr90-corvette-a")
    ship = ShipState(uid=1, owner=0, card_id=card.ship_id, pose=Pose(0.0, 0.0, 0.0), speed=0,
                     shields=dict(card.shields), tokens=[], dials=[], revealed_dial=None,
                     command_tokens=[], faceup=[], facedown=[], resolved_commands=[],
                     activated=False, destroyed=False)
    g = make_game([], cards={card.ship_id: card})
    assert checks.stat(g.state, g.ctx, ship, "engineering") == card.engineering
    assert checks.stat(g.state, g.ctx, ship, "command") == card.command
    assert checks.may_spend_accuracy(g.state, g.ctx, ship) is True
    assert checks.may_recover_shields(g.state, g.ctx, ship) is True
    with pytest.raises(ValueError, match="name"):
        checks.stat(g.state, g.ctx, ship, "name")
