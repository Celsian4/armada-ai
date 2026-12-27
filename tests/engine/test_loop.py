import dataclasses
import json
import random
from dataclasses import dataclass

import pytest

from armada.engine.game import EngineContext, Game
from armada.engine.records import GameRecord, apply_answers
from armada.engine.state import GameState
from armada.engine.steps import Chance, Decision, Option, Step

DIE_FACES = (1, 2, 3, 4, 5, 6)


def _log(g, entry):
    g.bindings["log"] = g.bindings.get("log", ()) + (entry,)


@dataclass(frozen=True)
class Note(Step):
    text: str

    def run(self, g, ctx):
        _log(g, self.text)


@dataclass(frozen=True)
class Seq(Step):
    steps: tuple

    def run(self, g, ctx):
        g.stack.extend(reversed(self.steps))


@dataclass(frozen=True)
class Ask(Step):
    payloads: tuple

    def run(self, g, ctx):
        g.bindings["runs"] = g.bindings.get("runs", 0) + 1
        return Decision(0, "toy", "pick", tuple(Option(p, str(p)) for p in self.payloads))

    def answer(self, g, ctx, payload):
        _log(g, ("picked", payload))
        g.stack.append(Note(f"after-{payload}"))


@dataclass(frozen=True)
class Roll(Step):
    restricted: bool = False

    def run(self, g, ctx):
        g.bindings["runs"] = g.bindings.get("runs", 0) + 1
        return Chance("die", DIE_FACES if self.restricted else None, "die")

    def validate(self, g, ctx, outcome):
        pass  # any outcome can be supplied when they are not listed

    def answer(self, g, ctx, outcome):
        _log(g, ("rolled", outcome))


def _die(g, rng):
    return rng.choice(DIE_FACES)


def make_game(steps, seed=1, **kw):
    state = GameState(
        ruleset_id="toy", round=1, phase="toy", first_player=0, turn_player=0,
        players=[], ships=[], obstacles=(), decks=[], deck_of_player=(0, 0),
        stack=list(reversed(steps)), rng=random.Random(seed), history=[], events=[], bindings={},
    )
    return Game.from_state(state, EngineContext(samplers={"die": _die}), **kw)


def test_toy_steps_are_frozen_dataclasses():
    for cls in (Note, Seq, Ask, Roll):
        assert dataclasses.is_dataclass(cls) and cls.__dataclass_params__.frozen
    with pytest.raises(dataclasses.FrozenInstanceError):
        Note("a").text = "b"


def test_runs_until_decision():
    g = make_game([Note("a"), Note("b"), Ask((1, 2)), Note("z")], auto_single=False)
    d = g.current()
    assert isinstance(d, Decision)
    assert g.state.bindings["log"] == ("a", "b")
    assert g.state.stack[-1] == Ask((1, 2))  # pending step stays on top
    g.apply(2)
    assert g.current() is None
    assert g.is_over()
    assert g.state.bindings["log"] == ("a", "b", ("picked", 2), "after-2", "z")
    assert g.state.history == [2]


def test_current_does_not_rerun_pending_step():
    g = make_game([Ask((1, 2))])
    first = g.current()
    assert g.current() is first
    assert g.current() is first
    assert g.state.bindings["runs"] == 1
    assert len(g.state.stack) == 1


def test_apply_illegal_raises():
    g = make_game([Ask((1, 2))])
    with pytest.raises(ValueError):
        g.apply(3)
    assert g.state.history == []
    assert isinstance(g.current(), Decision)  # still pending, untouched
    g.apply(1)


def test_apply_records_the_matched_option_payload():
    # True == 1 in Python: the engine must store and act on the option's own payload, not the caller's value.
    g = make_game([Ask((1, 2))])
    g.apply(True)
    assert [type(p) for p in g.state.history] == [int]
    assert type(g.state.bindings["log"][0][1]) is int


def test_apply_and_resolve_on_wrong_pending_kind():
    g = make_game([Roll()])
    with pytest.raises(ValueError):
        g.apply(1)
    g = make_game([Ask((1, 2))])
    with pytest.raises(ValueError):
        g.resolve_chance(None)
    g = make_game([])
    with pytest.raises(ValueError):
        g.apply(1)


def test_single_option_auto_applied():
    g = make_game([Ask((7,)), Note("z")])
    assert g.current() is None
    assert g.state.history == [7]
    assert g.state.bindings["log"] == (("picked", 7), "after-7", "z")


def test_single_option_asked_when_auto_single_off():
    g = make_game([Ask((7,))], auto_single=False)
    d = g.current()
    assert isinstance(d, Decision) and len(d.options) == 1
    assert g.state.history == []
    g.apply(7)
    assert g.state.history == [7]


def test_chance_resolved_by_rng_is_reproducible():
    def play(seed):
        g = make_game([Roll(), Roll(), Roll()], seed=seed)
        while (c := g.current()) is not None:
            assert isinstance(c, Chance)
            g.resolve_chance()
        return g.state.history

    a, b = play(5), play(5)
    assert a == b and len(a) == 3
    assert all(x in DIE_FACES for x in a)
    assert any(play(s) != a for s in range(6, 16))


def test_chance_outcome_supplied():
    g = make_game([Roll(restricted=True), Roll()])
    assert isinstance(g.current(), Chance)
    with pytest.raises(ValueError):
        g.resolve_chance(99)
    state_before = g.state.rng.getstate()
    g.resolve_chance(4)
    assert g.state.rng.getstate() == state_before  # supplying an outcome draws nothing
    g.resolve_chance(99)  # unrestricted outcomes accept anything
    assert g.state.history == [4, 99]
    assert g.state.bindings["log"] == (("rolled", 4), ("rolled", 99))


def test_clone_mid_decision_then_diverge():
    g = make_game([Note("a"), Ask((1, 2)), Roll(), Ask((8, 9)), Note("z")], auto_single=False)
    assert isinstance(g.current(), Decision)
    c = g.clone()
    assert c.current() == g.current()
    assert c.state.bindings["runs"] == 1  # clone did not re-run the pending step
    g.apply(1)
    c.apply(2)
    assert g.state.history == [1] and c.state.history == [2]
    assert isinstance(g.current(), Chance) and isinstance(c.current(), Chance)
    g.resolve_chance(3)
    c.resolve_chance(5)
    g.apply(8)
    c.apply(9)
    assert g.current() is None and c.current() is None
    assert g.state.history == [1, 3, 8]
    assert c.state.history == [2, 5, 9]
    assert g.state.bindings["log"] == (
        "a", ("picked", 1), "after-1", ("rolled", 3), ("picked", 8), "after-8", "z")
    assert c.state.bindings["log"] == (
        "a", ("picked", 2), "after-2", ("rolled", 5), ("picked", 9), "after-9", "z")


def test_clone_mid_chance_has_independent_rng_and_stack():
    g = make_game([Roll(), Roll()], seed=3)
    assert isinstance(g.current(), Chance)
    c = g.clone()
    assert c.state.stack is not g.state.stack
    assert c.state.rng is not g.state.rng
    g.resolve_chance()
    c.resolve_chance()
    assert g.state.history == c.state.history  # same rng state, same draw
    g.resolve_chance()
    assert len(g.state.history) == 2 and len(c.state.history) == 1
    assert len(c.state.stack) == 1 and g.state.stack == []


@dataclass(frozen=True)
class EvenRoll(Step):
    """A chance with unlisted outcomes that accepts only even numbers."""

    def run(self, g, ctx):
        return Chance("die", None, "die")

    def validate(self, g, ctx, outcome):
        if not isinstance(outcome, int) or outcome % 2:
            raise ValueError(f"odd outcome {outcome!r}")

    def answer(self, g, ctx, outcome):
        _log(g, ("rolled", outcome))


@dataclass(frozen=True)
class Breaks(Step):
    """Changes state, pushes a child, then fails: a bug, not a rejection."""

    def run(self, g, ctx):
        return Chance("die", None, "die")

    def validate(self, g, ctx, outcome):
        pass

    def answer(self, g, ctx, outcome):
        _log(g, ("half-done", outcome))
        g.stack.append(Note("child"))
        raise ValueError("broken after changing state")


def test_validate_rejects_a_supplied_outcome_before_anything_changes():
    g = make_game([EvenRoll()])
    pending = g.current()
    with pytest.raises(ValueError, match="odd"):
        g.resolve_chance(3)
    assert g.current() == pending and g.state.history == [] and "log" not in g.state.bindings
    g.resolve_chance(4)
    assert g.state.history == [4] and g.state.bindings["log"] == (("rolled", 4),)


def test_an_answer_failing_after_changing_state_is_not_requeued():
    g = make_game([Breaks()])
    g.current()
    with pytest.raises(ValueError, match="broken"):
        g.resolve_chance(1)
    assert g.state.stack == [Note("child")]  # the failed step is gone, not put back over its child
    assert g.state.history == []


LIMIT = 10.0  # the largest number AskNumber accepts


@dataclass(frozen=True)
class AskNumber(Step):
    """An open decision: it lists some numbers and accepts any ("number", x) up to LIMIT."""

    listed: tuple
    open: bool = True

    def run(self, g, ctx):
        return Decision(0, "number", "pick", tuple(Option(p, str(p)) for p in self.listed), open=self.open)

    def validate(self, g, ctx, payload):
        if not isinstance(payload, tuple) or len(payload) != 2 or type(payload[1]) is not float:
            raise ValueError("not_a_number")
        if payload[1] > LIMIT:
            raise ValueError("too_big")

    def answer(self, g, ctx, payload):
        _log(g, ("picked", payload, g.rng.random()))


LISTED = (("number", 1.0), ("number", 2.0))
FREE = ("number", 0.1 + 0.2)


def _everything(g):
    s = g.state
    return list(s.history), dict(s.bindings), list(s.stack), list(s.events), s.rng.getstate()


def test_a_decision_is_closed_unless_it_says_so():
    assert Decision(0, "toy", "pick", ()).open is False


def test_open_decision_takes_a_listed_answer():
    g = make_game([AskNumber(LISTED)])
    g.apply(("number", True))  # equal to the first option: the option's own payload is kept, as for a closed one
    assert g.state.history == [LISTED[0]] and type(g.state.history[0][1]) is float


def test_open_decision_takes_a_legal_answer_that_is_not_listed():
    g = make_game([AskNumber(LISTED), Note("z")])
    g.apply(FREE)
    assert g.is_over()
    assert g.state.history == [FREE] and g.state.bindings["log"][0][:2] == ("picked", FREE)


@pytest.mark.parametrize("payload, reason", [(("number", 11.0), "too_big"), (("number", 3), "not_a_number"),
                                             ("x", "not_a_number"), (None, "not_a_number"), ([1], "not_a_number")])
def test_open_decision_refuses_an_illegal_answer_and_changes_nothing(payload, reason):
    g = make_game([Note("a"), AskNumber(LISTED), Roll()])
    pending, before = g.current(), _everything(g)
    with pytest.raises(ValueError, match=reason):
        g.apply(payload)
    assert g.current() is pending and _everything(g) == before


@dataclass(frozen=True)
class AskCarelessly(Step):
    """An open decision whose step does not say what it accepts."""

    def run(self, g, ctx):
        return Decision(0, "number", "pick", (Option(LISTED[0], "one"),), open=True)

    def answer(self, g, ctx, payload):
        _log(g, ("picked", payload))


def test_an_open_step_that_does_not_say_what_it_accepts_takes_only_what_it_lists():
    g = make_game([AskCarelessly()])
    pending, before = g.current(), _everything(g)
    with pytest.raises(ValueError, match="AskCarelessly"):
        g.apply(FREE)
    assert g.current() is pending and _everything(g) == before
    g.apply(LISTED[0])
    assert g.state.history == [LISTED[0]]


def test_closed_decision_never_asks_validate():
    g = make_game([AskNumber(LISTED, open=False)])
    before = g.current(), _everything(g)
    with pytest.raises(ValueError, match="illegal payload"):
        g.apply(FREE)
    assert (g.current(), _everything(g)) == before


@pytest.mark.parametrize("listed", [LISTED[:1], ()])
def test_open_decision_with_one_option_or_none_is_asked(listed):
    g = make_game([AskNumber(listed)])  # auto_single is on
    asked = g.current()
    assert isinstance(asked, Decision) and not asked.forced
    assert g.state.history == [] and not g.is_over()
    g.apply(FREE)
    assert g.state.history == [FREE]


def test_forced_is_a_closed_decision_with_one_option():
    def decision(n, open=False):
        return Decision(0, "toy", "pick", tuple(Option(i, "") for i in range(n)), open=open)

    assert decision(1).forced
    assert not any(d.forced for d in (decision(0), decision(2), decision(1, open=True)))


def test_a_record_with_a_free_answer_replays_from_json_to_the_same_state():
    steps = [AskNumber(LISTED), Roll(), AskNumber(LISTED)]
    g = make_game(steps)
    g.apply(FREE)
    g.resolve_chance()
    g.apply(LISTED[1])
    assert g.is_over()
    record = GameRecord("toy", "", "toy", 1, "", tuple(g.state.history), None)
    again = make_game(steps, auto_single=False)
    for _ in apply_answers(again, GameRecord.from_json(json.dumps(json.loads(record.to_json()))).answers):
        pass
    assert again.state.history == g.state.history
    # The replay is handed the roll, so its rng stands one draw behind: compare what the answers themselves did.
    picked = [e[1] for e in g.state.bindings["log"] if e[0] == "picked"]
    assert [e[1] for e in again.state.bindings["log"] if e[0] == "picked"] == picked == [FREE, LISTED[1]]
