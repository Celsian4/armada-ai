"""Ship activation and commands (spec 8.2, 12.4; RRG Ship Activation, Command Dials, Command Tokens, Commands).

The real activation.ship runs; attack, maneuver and damage are forced to stubs. The stub attack opens
attack.resolve_attack_effects with a hand-built AttackState, the stub maneuver opens maneuver.determine_course,
and each ends with a checkpoint decision so tests can look at the state mid-activation.
"""

import math
from dataclasses import dataclass, replace

import pytest

from armada.engine.steps import Chance, Decision, Option, Step
from armada.rules import checks
from armada.rules.attack import ATTACK, AttackState, attack_state
from armada.rules.entries import entries_for
from armada.rules.flow.activation import DIAL_REVEALED
from armada.rules.registry import FlowModule
from armada.rules.windows import DONE, OpenMoment
from armada.rulesets.loader import load_raw_ruleset
from tests.rules.flow.test_phases import BASE, CR90, NEBULON, VICTORY, _find, game

STUBBED = ("attack", "maneuver", "damage")
CHECKPOINT = "checkpoint"
COMMANDS = load_raw_ruleset(BASE).rules["command"]  # the raw command entries, for expected values


@dataclass(frozen=True)
class Checkpoint(Step):
    """A one-option decision, so a test can look at the state at this point."""

    where: str

    def run(self, g, ctx):
        return Decision(0, CHECKPOINT, self.where, (Option(self.where, self.where),))

    def answer(self, g, ctx, payload):
        pass


@dataclass(frozen=True)
class EndStubAttack(Step):
    def run(self, g, ctx):
        del g.bindings[ATTACK]


@dataclass(frozen=True)
class StubAttack(Step):
    """One attack with a one-die pool against the first enemy ship: only Resolve Attack Effects opens."""

    ship: int

    def run(self, g, ctx):
        me = _find(g, self.ship)
        enemy = next(s.uid for s in g.ships if s.owner != me.owner)
        color = next(iter(ctx.ruleset.dice.dice))
        face = sorted(set(ctx.ruleset.dice.dice[color].faces))[0]
        zone = ctx.ruleset.rules.hull_zones[0]
        g.bindings[ATTACK] = AttackState(attacker=self.ship, defender=enemy, attacking_zone=zone,
                                         defending_zone=zone, range="close", obstructed=False,
                                         pool=((color, face),), locked=(), spent_types=(), damage=None,
                                         redirects=(), deferred=())
        bindings = (("attacker", self.ship), ("attacking_zone", zone), ("defender", enemy),
                    ("defending_zone", zone), ("pool", "pool"), ("range", "close"))
        g.stack.extend(reversed([OpenMoment("attack.resolve_attack_effects", bindings), Checkpoint("attack"),
                                 EndStubAttack()]))


@dataclass(frozen=True)
class StubManeuver(Step):
    ship: int

    def run(self, g, ctx):
        bindings = (("owner", _find(g, self.ship).owner), ("ship", self.ship))
        g.stack.extend(reversed([OpenMoment("maneuver.determine_course", bindings), Checkpoint("maneuver")]))


@pytest.fixture
def flow(scratch_registry):
    """Force stubs in place of the attack, maneuver and damage modules (restored afterwards)."""
    for name in load_raw_ruleset(BASE).flow:
        slot = name.split(".")[0]
        if slot in STUBBED:
            scratch_registry.FLOW_MODULES.pop(name, None)
            begin = {"attack": StubAttack, "maneuver": StubManeuver}.get(slot)
            scratch_registry.flow_module(name)(lambda ctx, name=name, begin=begin: FlowModule(name, begin=begin))
    return scratch_registry


# ---- helpers ----

def start(fleet0, fleet1, dials, tokens=None):
    """A game at the first activate_ship decision: ship ``uid``'s dials (top first) are ``dials[uid]`` (others
    take the first option) and its command tokens ``tokens[uid]``."""
    g = game(fleet0, fleet1)
    commands = g.ctx.ruleset.rules.commands
    assert all(c in commands for d in [*dials.values(), *(tokens or {}).values()] for c in d)
    while isinstance(p := g.current(), Decision) and p.kind == "set_dial":
        uid = dict(p.context)["ship"]
        n, plan = len(_find(g.state, uid).dials), dials.get(uid, ())
        g.apply(plan[n] if n < len(plan) else p.options[0].payload)
    for uid, held in (tokens or {}).items():
        _find(g.state, uid).command_tokens = list(held)
    return g


def activate(g, uid=0):
    p = g.current()
    assert p.kind == "activate_ship"
    g.apply(("ship", uid))


def ask(g, kind):
    p = g.current()
    assert isinstance(p, Decision) and p.kind == kind, p
    return p


def payloads(p):
    return tuple(o.payload for o in p.options)


def answer(g, kind, payload):
    ask(g, kind)
    g.apply(payload)


def finish(g, where="maneuver"):
    """Answer the checkpoint ``where`` and run on to the next decision."""
    answer(g, CHECKPOINT, where)
    return g.current()


def engineering(g, uid=0):
    return checks.stat(g.state, g.ctx, _find(g.state, uid), "engineering")


def points(g, pool="repair"):
    return g.state.bindings.get(("points", pool))


def to_checkpoint(g, where):
    """Answer each use_command with not_now until the checkpoint ``where``."""
    while True:
        p = g.current()
        assert isinstance(p, Decision) and p.kind in ("use_command", CHECKPOINT), p
        if p.kind == CHECKPOINT and p.prompt == where:
            return
        g.apply("not_now" if p.kind == "use_command" else p.options[0].payload)


def play_until(g, kind):
    """Answer every decision with its first option (and roll every chance) until a ``kind`` decision."""
    while not (isinstance(p := g.current(), Decision) and p.kind == kind):
        if isinstance(p, Chance):
            g.resolve_chance()
        else:
            g.apply(p.options[0].payload)


# ---- data ----

def test_every_command_has_an_entry(flow):
    g = start([CR90], [CR90], {})
    rs = g.ctx.ruleset
    for c in rs.rules.commands:
        t = rs.entries[f"command.{c}"]
        assert t.when is not None and not t.optional, c
    assert sorted(COMMANDS) == sorted(rs.rules.commands)


# ---- activation order and the dial ----

def test_activation_steps_in_order(flow):
    g = start([CR90], [CR90], {0: ["navigate"]})
    ship = _find(g.state, 0)
    opened = []

    def record(state, ctx, moment, bindings):
        entry = (moment, ship.revealed_dial, sum(e.kind == DIAL_REVEALED for e in state.events))
        if moment != "ship_phase.start" and (not opened or opened[-1][0] != moment):
            opened.append(entry)
        return entries_for(state, ctx, moment, bindings)

    g.ctx = replace(g.ctx, entries_for=record)
    activate(g)
    answer(g, "dial_or_token", "dial")
    to_checkpoint(g, "maneuver")
    assert opened == [("activation.start", None, 0), ("activation.before_reveal", None, 0),
                      ("activation.after_reveal", "navigate", 1),
                      ("attack.resolve_attack_effects", "navigate", 1),
                      ("maneuver.determine_course", "navigate", 1)]
    assert not ship.activated
    finish(g)
    assert ship.activated and ship.revealed_dial is None


@pytest.mark.parametrize("choice", ["dial", "token"])
def test_keep_or_convert(flow, choice):
    g = start([CR90], [CR90], {0: ["repair"]})
    ship = _find(g.state, 0)
    activate(g)
    p = ask(g, "dial_or_token")
    assert (p.player, payloads(p)) == (0, ("dial", "token"))
    assert ship.dials == [] and ship.revealed_dial == "repair"
    event = g.state.events[-1]
    assert (event.kind, event.visible_to, event.data) == ("dial_revealed", (0, 1), (0, "repair"))
    g.apply(choice)
    if choice == "dial":
        assert (ship.revealed_dial, ship.command_tokens) == ("repair", [])
    else:
        assert (ship.revealed_dial, ship.command_tokens) == (None, ["repair"])
    assert ask(g, "use_command").prompt == "repair"  # either half resolves after the reveal


def test_convert_blocked_for_a_duplicate_token(flow):
    g = start([CR90], [CR90], {0: ["repair"]}, tokens={0: ["repair"]})
    activate(g)
    assert payloads(ask(g, "dial_or_token")) == ("dial",)


def test_token_cap_and_no_duplicates(flow):
    g = start([VICTORY], [CR90], {0: ["repair"]})
    commands = g.ctx.ruleset.rules.commands
    ship = _find(g.state, 0)
    cap = checks.stat(g.state, g.ctx, ship, "command")
    assert cap < len(commands)  # so the ship can hold its cap without a repair token
    held = [c for c in commands if c != "repair"][:cap]
    ship.command_tokens = list(held)
    activate(g)
    g.apply("token")
    p = ask(g, "discard_command_token")
    assert (p.player, payloads(p)) == (0, tuple(c for c in commands if c in held + ["repair"]))
    g.apply(held[0])
    assert sorted(ship.command_tokens) == sorted(held[1:] + ["repair"]) and len(ship.command_tokens) == cap
    assert ship.revealed_dial is None
    # After the reveal, each held token's command that resolves then is offered, in the ruleset's command order.
    expected = [c for c in commands if c in ship.command_tokens and COMMANDS[c]["when"] == "activation.after_reveal"]
    assert "repair" in expected
    for command in expected:
        assert ask(g, "use_command").prompt == command
        g.apply("not_now")


# ---- repair ----

def test_repair_dial_points_equal_engineering(flow):
    g = start([NEBULON], [CR90], {0: ["repair"]})
    activate(g)
    answer(g, "dial_or_token", "dial")
    assert payloads(ask(g, "use_command")) == ("dial", "not_now")
    g.apply("dial")
    ask(g, "spend_points")
    assert points(g) == engineering(g)


def _menu():
    return COMMANDS["repair"]["then"][0]["spend_points"]["menu"]


def test_repair_menu_costs_from_data(flow):
    g = start([NEBULON], [CR90], {0: ["repair"]})
    activate(g)
    answer(g, "dial_or_token", "dial")
    answer(g, "use_command", "dial")
    p = ask(g, "spend_points")
    affordable = tuple((m["cost"], m["do"]) for m in _menu() if m["cost"] <= engineering(g))
    assert affordable and payloads(p) == affordable + (DONE,)
    # Spending an item costs its points; the menu then offers what is still affordable.
    cost, do = affordable[0]
    g.apply((cost, do))
    while (q := g.current()).kind != "spend_points":
        g.apply(q.options[0].payload)
    left = engineering(g) - cost
    assert points(g) == left
    assert payloads(g.current()) == tuple((m["cost"], m["do"]) for m in _menu() if m["cost"] <= left) + (DONE,)


def test_repair_token_half_rounded_up(flow):
    g = start([NEBULON], [CR90], {0: ["navigate"]}, tokens={0: ["repair"]})
    activate(g)
    answer(g, "dial_or_token", "dial")
    p = ask(g, "use_command")
    assert (p.prompt, payloads(p)) == ("repair", ("token", "not_now"))
    g.apply("token")
    ask(g, "spend_points")
    assert engineering(g) % 2 == 1  # an odd value, so the rounding shows
    assert points(g) == math.ceil(engineering(g) / 2)
    assert _find(g.state, 0).command_tokens == []


def test_dial_and_token_together_count_once(flow):
    g = start([NEBULON], [CR90], {0: ["repair"]}, tokens={0: ["repair"]})
    ship = _find(g.state, 0)
    activate(g)
    answer(g, "dial_or_token", "dial")
    assert payloads(ask(g, "use_command")) == ("dial", "token", "both", "not_now")
    g.apply("both")
    ask(g, "spend_points")
    assert points(g) == engineering(g) + math.ceil(engineering(g) / 2)
    assert (ship.revealed_dial, ship.command_tokens, ship.resolved_commands) == (None, [], ["repair"])


def test_points_cleared_at_activation_end(flow):
    g = start([NEBULON], [CR90], {0: ["repair"]})
    activate(g)
    answer(g, "dial_or_token", "dial")
    answer(g, "use_command", "dial")
    answer(g, "spend_points", DONE)
    to_checkpoint(g, "maneuver")
    assert points(g) == engineering(g)
    finish(g)
    assert points(g) is None and not any(k[0] == "points" for k in g.state.bindings if isinstance(k, tuple))


def test_resolved_once_per_round_and_reset_next_round(flow):
    g = start([NEBULON], [CR90], {0: ["repair"]}, tokens={0: ["repair"]})
    ship = _find(g.state, 0)
    activate(g)
    answer(g, "dial_or_token", "dial")
    answer(g, "use_command", "dial")
    answer(g, "spend_points", DONE)
    ask(g, CHECKPOINT)  # the token is still held, but repair resolved this round: not offered again
    assert ship.command_tokens == ["repair"] and ship.resolved_commands == ["repair"]
    bindings = (("owner", 0), ("ship", 0))
    assert not any(e.label == "command.repair" for e in entries_for(g.state, g.ctx, "activation.after_reveal",
                                                                     bindings))
    play_until(g, "set_dial")
    assert g.state.round == 2 and all(s.resolved_commands == [] for s in g.state.ships)
    assert [e.label for e in entries_for(g.state, g.ctx, "activation.after_reveal", bindings)] == ["command.repair"]


def test_not_now_leaves_the_command_unresolved(flow):
    g = start([NEBULON], [CR90], {0: ["repair"]})
    ship = _find(g.state, 0)
    activate(g)
    answer(g, "dial_or_token", "dial")
    answer(g, "use_command", "not_now")
    p = ask(g, CHECKPOINT)
    assert p.prompt == "attack" and points(g) is None
    assert (ship.revealed_dial, ship.resolved_commands) == ("repair", [])


def test_unspent_dial_discarded_and_ship_activated(flow):
    g = start([VICTORY], [CR90], {0: ["concentrate_fire"]})
    ship = _find(g.state, 0)
    dials = len(ship.dials)
    activate(g)
    answer(g, "dial_or_token", "dial")
    to_checkpoint(g, "maneuver")
    assert ship.revealed_dial == "concentrate_fire" and not ship.activated
    finish(g)
    assert (ship.revealed_dial, ship.activated, len(ship.dials)) == (None, True, dials - 1)
    assert ship.resolved_commands == []
    assert ask(g, "activate_ship").player == 1


def test_squadron_resolves_with_no_effect(flow):
    g = start([CR90], [CR90], {0: ["squadron"]})
    ship = _find(g.state, 0)
    activate(g)
    answer(g, "dial_or_token", "dial")
    answer(g, "use_command", "dial")
    assert (ship.revealed_dial, ship.resolved_commands) == (None, ["squadron"])
    assert ask(g, CHECKPOINT).prompt == "attack"


# ---- navigate ----

def _navigate(half, block):
    """The ``by`` of ``block`` in the navigate entry's ``half``."""
    return next(c for c in COMMANDS["navigate"][half] if block in c)[block]["by"]


@pytest.mark.parametrize("half", ["dial", "token"])
def test_navigate_changes_speed_and_dial_adds_yaw(flow, half):
    tokens = {0: ["navigate"]} if half == "token" else {}
    g = start([CR90], [CR90], {0: ["navigate" if half == "dial" else "squadron"]}, tokens=tokens)
    ship = _find(g.state, 0)
    activate(g)
    answer(g, "dial_or_token", "dial")
    to_checkpoint(g, "attack")
    g.apply("attack")
    p = ask(g, "use_command")
    assert (p.prompt, payloads(p)) == ("navigate", (half, "not_now"))
    g.apply(half)
    p = ask(g, "change_speed")
    by = _navigate(half, "change_speed")
    speed = ship.speed
    assert payloads(p)[-1] == speed + by
    g.apply(speed + by)
    ask(g, CHECKPOINT)
    assert ship.speed == speed + by
    yaw = g.state.bindings.get(("added_yaw", 0))
    assert yaw == (_navigate("dial", "add_yaw") if half == "dial" else None)
    finish(g)
    assert ("added_yaw", 0) not in g.state.bindings


# ---- concentrate fire ----

def test_concentrate_fire_dial_adds_a_die_of_a_color_in_the_pool(flow):
    g = start([VICTORY], [CR90], {0: ["concentrate_fire"]})
    activate(g)
    answer(g, "dial_or_token", "dial")
    p = ask(g, "use_command")
    assert (p.prompt, payloads(p)) == ("concentrate_fire", ("dial", "not_now"))
    g.apply("dial")
    pool = attack_state(g.state).pool
    p = ask(g, "block_choice")
    assert payloads(p) == tuple(dict.fromkeys(c for c, _ in pool))
    g.apply(pool[0][0])
    chance = g.current()
    assert isinstance(chance, Chance)
    g.resolve_chance(chance.outcomes[-1])
    assert attack_state(g.state).pool == pool + ((pool[0][0], chance.outcomes[-1]),)
    assert ask(g, CHECKPOINT).prompt == "attack"


def test_concentrate_fire_token_rerolls_a_die(flow):
    g = start([VICTORY], [CR90], {0: ["navigate"]}, tokens={0: ["concentrate_fire"]})
    activate(g)
    answer(g, "dial_or_token", "dial")
    p = ask(g, "use_command")
    assert (p.prompt, payloads(p)) == ("concentrate_fire", ("token", "not_now"))
    g.apply("token")
    pool = attack_state(g.state).pool
    assert payloads(ask(g, "block_choice")) == tuple(range(len(pool)))
    g.apply(0)
    chance = g.current()
    g.resolve_chance(chance.outcomes[-1])
    assert attack_state(g.state).pool == ((pool[0][0], chance.outcomes[-1]),) + pool[1:]
    assert _find(g.state, 0).command_tokens == []
