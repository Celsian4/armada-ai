import dataclasses
import json

import pytest

from armada.display.config import DisplayConfig, load_display_config
from armada.display.session import CourseEntry, Session
from armada.engine.records import GameRecord, replay
from armada.engine.steps import Chance, Decision, Option, Step
from armada.rules.flow import maneuver
from armada.rulesets.loader import list_features
from armada.seats.random_seat import factory as random_factory
from armada.seats.registry import HUMAN, make_seat
from armada.seats.runner import play

RS = "amg-1.6.0"
DEFAULTS = {f.name: f.default for f in list_features(RS)}
ALL_OFF = dict.fromkeys(DEFAULTS, False)  # what a record without switches replays as
SCEN = "core_learn"
SEED = 3
TINY_SNAPSHOTS = 3


@pytest.fixture(scope="module")
def tiny() -> DisplayConfig:
    return dataclasses.replace(load_display_config(), snapshot_every=TINY_SNAPSHOTS)


def _random(tiny, seed=SEED) -> Session:
    return Session.new(RS, SCEN, seed, ("random", "random"), tiny)


def _run(s: Session) -> Session:
    while s.advance():
        pass
    return s


def _full(tiny, seed=SEED) -> Session:
    return _run(_random(tiny, seed))


def _live_until(tiny, n, seed=SEED) -> Session:
    s = _random(tiny, seed)
    while s.cursor < n and s.advance():
        pass
    return s


def _rng(s):
    return s.game.state.rng.getstate()


def _first_chance_after(s: Session, start: int) -> int:
    """The first timeline index >= start whose step is a chance (seeks ``s`` there)."""
    for k in range(start, s.length):
        s.seek(k)
        if isinstance(s.game.current(), Chance):
            return k
    raise AssertionError("no chance found")


def _multi_option_decision_index(s: Session, start: int) -> int:
    for k in range(start, s.length):
        s.seek(k)
        p = s.game.current()
        if isinstance(p, Decision) and len(p.options) > 1:
            return k
    raise AssertionError("no multi-option decision")


def test_random_vs_random_runs_to_end_and_matches_play(tiny):
    s = _full(tiny)
    ref = play(RS, SCEN, [random_factory(SEED, 0), random_factory(SEED, 1)], SEED)
    assert s.game.is_over()
    assert s.record().answers == ref.answers
    assert s.record().result == ref.result
    assert s.cursor == s.length == len(ref.answers)
    assert not s.advance()


def test_human_seat_waits(tiny):
    s = Session.new(RS, SCEN, SEED, (HUMAN, "random"), tiny)
    _run(s)
    p = s.game.current()
    assert isinstance(p, Decision) and p.player == 0 and len(p.options) > 1
    assert s.waiting_for_human()
    before = s.cursor
    assert not s.advance() and s.cursor == before


@dataclasses.dataclass(frozen=True)
class AskOpen(Step):
    """An open decision of player 0 that lists one answer."""

    def run(self, g, ctx):
        return Decision(0, "toy", "pick", (Option("listed", "listed"),), open=True)

    def answer(self, g, ctx, payload):
        pass


def test_an_open_decision_with_one_option_waits_for_its_human(tiny):
    s = Session.new(RS, SCEN, SEED, (HUMAN, "random"), tiny)
    s.game.state.stack.append(AskOpen())
    s.game._pending = None
    assert s.waiting_for_human() and not s.advance() and s.cursor == 0
    s.answer("listed")
    assert s.cursor == 1


def test_answer_rejects_unoffered_payload(tiny):
    s = Session.new(RS, SCEN, SEED, (HUMAN, "random"), tiny)
    _run(s)
    cursor, length, rng, obs = s.cursor, s.length, _rng(s), s.game.observe(0)
    with pytest.raises(ValueError):
        s.answer(("not", "an", "option"))
    assert (s.cursor, s.length, _rng(s), s.game.observe(0)) == (cursor, length, rng, obs)


def test_seek_back_and_forward_matches_straight_replay(tiny):
    s = _full(tiny)
    for n in (0, 1, tiny.snapshot_every, s.length // 2, s.length, s.length // 3, 2):
        s.seek(n)
        ref = _live_until(tiny, n)
        assert s.cursor == ref.cursor == n
        assert s.game.observe(0) == ref.game.observe(0)
        assert _rng(s) == _rng(ref)
    s.seek(s.length + 10)
    assert s.cursor == s.length
    s.seek(-5)
    assert s.cursor == 0


def test_same_answers_after_rewind_keep_same_dice(tiny):
    s = _full(tiny)
    original = s.record().answers
    k = _first_chance_after(s, s.length // 2) - 1
    s.seek(k)
    while s.cursor < s.length:
        p = s.game.current()
        if isinstance(p, Decision):
            s.answer(original[s.cursor])
        else:
            assert s.advance()
    assert s.record().answers == original
    assert s.length == len(original)


def _diverge(tiny):
    s = _full(tiny)
    original = s.record().answers
    k = _multi_option_decision_index(s, s.length // 3)
    other = next(o.payload for o in s.game.current().options if o.payload != original[k])
    s.answer(other)
    _run(s)
    return original, k, s.record().answers


def test_divergent_answer_reseeds_reproducibly(tiny):
    original, k, a = _diverge(tiny)
    _, _, b = _diverge(tiny)
    assert a == b
    assert a[:k] == original[:k] and a[k] != original[k]


def test_branch_drops_snapshots_after_cursor(tiny):
    """Review Focus 1: rewind into a pending human decision and answer differently."""
    s = Session.new(RS, SCEN, SEED, (HUMAN, "random"), tiny)
    # play the human's moves by always taking the first option, the bot plays itself
    while not s.game.is_over():
        if s.waiting_for_human():
            s.answer(s.game.current().options[0].payload)
        else:
            assert s.advance()
    original = s.record().answers
    k = _multi_option_decision_index(s, s.length // 2)
    while s.game.current().player != 0:
        k = _multi_option_decision_index(s, k + 1)
    rng_before = _rng(s)
    other = s.game.current().options[-1].payload
    assert other != original[k]
    s.answer(other)
    assert s.length == s.cursor == k + 1
    assert all(i <= s.cursor for i in s._snapshots)
    assert all(i <= s.cursor for i in s._rng_states)
    assert all(i < s.cursor for i in s.course_log)
    assert all(i <= s.cursor for i in s.rounds.values())
    assert _rng(s) != rng_before  # reseeded at the branch
    # play on; every position on the new timeline matches a straight replay of it
    while not s.game.is_over():
        if s.waiting_for_human():
            s.answer(s.game.current().options[0].payload)
        else:
            assert s.advance()
    rec = s.record()
    assert rec.answers[:k] == original[:k] and rec.answers[k] == other
    for n in (k + 1 + TINY_SNAPSHOTS, k - 1, s.length):
        s.seek(n)
        ref = replay(dataclasses.replace(rec, answers=rec.answers[:n], result=None), partial=True)
        assert s.game.observe(0) == ref.observe(0)


class CountingSeat:
    built = []

    def __init__(self, seed, player):
        self.inner = random_factory(seed, player)
        self.begun = []
        CountingSeat.built.append(self)

    def begin_game(self, ctx, player):
        self.begun.append((ctx, player))

    def choose(self, obs, decision):
        return self.inner.choose(obs, decision)


def counting_factory(seed, player):
    return CountingSeat(seed, player)


def test_bots_rebuilt_on_rewind(tiny, tmp_path):
    table = tmp_path / "seats.toml"
    table.write_text(f'[seats]\ncounting = "{__name__}:counting_factory"\n')
    from armada.seats.registry import load_seat_table

    t = load_seat_table(table)
    CountingSeat.built = []
    s = Session.new(RS, SCEN, SEED, ("counting", "counting"), tiny,
                    seat_factory=lambda name, seed, player: make_seat(name, seed, player, table=t))
    assert len(CountingSeat.built) == 2
    first = list(CountingSeat.built)
    _run(s)
    s.seek(s.length // 2)
    assert len(CountingSeat.built) == 4
    assert all(seat not in first for seat in CountingSeat.built[2:])
    for player, seat in enumerate(CountingSeat.built[2:]):
        assert seat.begun == [(s.ctx, player)]
    assert all(len(seat.begun) == 1 for seat in CountingSeat.built)
    s.seek(s.length)  # forward: no rebuild
    assert len(CountingSeat.built) == 4


def test_unknown_seat_name_rejected(tiny):
    with pytest.raises(KeyError):
        Session.new(RS, SCEN, SEED, ("nope", "random"), tiny)


def test_record_mid_game_round_trip(tiny):
    s = _full(tiny)
    s.seek(s.length // 2)
    rec = GameRecord.from_json(s.record().to_json())
    assert rec.answers == s.record().answers and rec.seats == ("random", "random")
    s.seek(s.length)
    mid = _live_until(tiny, s.length // 2)
    rec = mid.record()
    assert rec.result is None
    loaded = Session.from_record(rec, tiny)
    assert loaded.cursor == loaded.length == mid.length
    assert loaded.game.observe(0) == mid.game.observe(0)
    assert loaded.seats == ("random", "random")


def _bot_to_move_record(tiny):
    s = Session.new(RS, SCEN, SEED, (HUMAN, "random"), tiny)
    while not s.game.is_over():
        p = s.game.current()
        if isinstance(p, Decision) and p.player == 1 and len(p.options) > 1 and s.cursor > s.length // 2 + 40:
            break
        if s.waiting_for_human():
            s.answer(s.game.current().options[0].payload)
        else:
            assert s.advance()
    assert not s.game.is_over()
    return s.record()


def test_load_partial_then_continue_is_reproducible(tiny):
    """Review Focus 2: a record saved mid-game with a bot to move, loaded and continued."""
    rec = _bot_to_move_record(tiny)
    assert rec.result is None and rec.seats == (HUMAN, "random")

    def cont():
        s = Session.from_record(GameRecord.from_json(rec.to_json()), tiny, seats=("random", "random"))
        assert s.cursor == s.length == len(rec.answers)
        assert not s.waiting_for_human()
        return _run(s).record()

    a, b = cont(), cont()
    assert a.answers == b.answers and a.answers[:len(rec.answers)] == rec.answers
    assert len(a.answers) > len(rec.answers) and a.result is not None
    assert any(isinstance(replay(dataclasses.replace(a, answers=a.answers[:i], result=None),
                                 partial=True).current(), Chance)
               for i in range(len(rec.answers), len(a.answers)))


def test_rounds_index(tiny):
    s = _full(tiny)
    first = {}
    for n in range(s.length + 1):
        g = replay(dataclasses.replace(s.record(), answers=s.record().answers[:n], result=None), partial=True)
        first.setdefault(g.state.round, n)
    assert s.rounds == first
    assert 1 in s.rounds


def test_course_log_records_course_answers(tiny):
    s = _full(tiny)
    rec = s.record()
    courses = 0
    for i, answer in enumerate(rec.answers):
        g = replay(dataclasses.replace(rec, answers=rec.answers[:i], result=None), partial=True)
        p = g.current()
        if isinstance(p, Decision) and p.kind == maneuver.COURSE:
            courses += 1
            ship = dict(p.context)["ship"]
            assert s.course_log[i] == CourseEntry(i, ship, g.state.ships[ship].pose, answer[1], answer[2])
    assert courses and len(s.course_log) == courses


def test_config_loads_and_rejects_unknown_keys(tmp_path):
    cfg = load_display_config()
    assert cfg.snapshot_every > 0 and cfg.port > 0 and cfg.playback_speeds
    assert all(isinstance(v, float) for v in cfg.playback_speeds)
    assert isinstance(cfg.follow_deciding_human, bool) and "overlays" in cfg.page
    bad = tmp_path / "display.toml"
    bad.write_text('port = 1\nsnapshot_every = 2\nplayback_speeds = [1]\nfollow_deciding_human = true\n'
                   'page = {}\nbogus = 3\n')
    with pytest.raises(ValueError, match="bogus"):
        load_display_config(bad)
    bad.write_text('port = 1\n')
    with pytest.raises(ValueError, match="snapshot_every"):
        load_display_config(bad)


def test_loads_from_different_save_points_reseed_differently(tiny):
    """The divergence reseed includes the divergence index: two saves continued after loading get different
    dice streams (and each is reproducible)."""
    full = _full(tiny)
    rec = full.record()

    def reseeded_state(n):
        part = dataclasses.replace(rec, answers=rec.answers[:n], result=None)
        s = Session.from_record(part, tiny)
        assert s.advance()  # the first new answer is a divergence: reseeds
        return _rng(s)

    a, b = full.length // 3, full.length // 2
    assert reseeded_state(a) == reseeded_state(a)
    assert reseeded_state(a) != reseeded_state(b)


def test_session_new_with_features(tiny):
    off = Session.new(RS, SCEN, SEED, ("random", "random"), tiny, features={"damage_effects": False})
    assert dict(off.record().features) == {**DEFAULTS, "damage_effects": False}
    default = _random(tiny)
    assert dict(default.record().features) == DEFAULTS


def _off_record(tiny):
    s = Session.new(RS, SCEN, SEED, ("random", "random"), tiny, features=ALL_OFF)
    for _ in range(40):
        assert s.advance()
    return s.record()


def test_from_record_opens_a_record_made_with_a_feature_off(tiny):
    rec = _off_record(tiny)
    assert dict(rec.features) == ALL_OFF
    loaded = Session.from_record(GameRecord.from_json(rec.to_json()), tiny)
    assert loaded.length == len(rec.answers)
    assert loaded.record().features == rec.features
    assert loaded.game.ctx.ruleset.raw.content_hash == rec.ruleset_hash


def test_from_record_opens_a_legacy_record_without_features(tiny):
    rec = dataclasses.replace(_off_record(tiny), features=None)
    legacy = json.loads(rec.to_json())
    del legacy["features"]
    loaded = Session.from_record(GameRecord.from_json(json.dumps(legacy)), tiny)
    assert loaded.length == len(rec.answers)
    assert loaded.game.ctx.ruleset.raw.features == tuple((f.name, False) for f in list_features(RS))
