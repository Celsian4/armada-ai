"""The beginner search seat on the engine: it finishes games, is reproducible, and sees only its observation."""

from __future__ import annotations

import random
import re
import shutil
from dataclasses import replace

import pytest

from armada.bots import seats as seats_module
from armada.bots.evaluate import get_evaluator
from armada.bots.habits import habit_choice
from armada.bots.ismcts import pick, search, search_stats
from armada.bots.profiles import BOTS_DIR, EXPANSIONS, POLICY_FIRST, load_profile
from armada.bots.search_game import EngineSearchGame
from armada.bots.seats import (
    DIAL_GUESSERS,
    PLAYOUT_POLICIES,
    HabitSeat,
    SearchSeat,
    beginner_seat,
)
from armada.bots.styles import style_names, styled_habits
from armada.engine.observation import determinize, observe
from armada.engine.steps import Chance, Decision
from armada.geometry.primitives import Pose
from armada.rules.flow.squadron_activation import ActivateSquadron
from armada.rules.flow.squadron_phase import SquadronPhase
from armada.seats.random_seat import RandomSeat
from armada.seats.runner import main, play
from tests.bots.placed_ships import ONE_COURSE, SOME_COURSES, leaves_the_table, near_the_edge, no_way_out
from tests.squadrons import squadron_scenario, table_game

RS = "amg-1.6.0"
TEST_ITERATIONS = 8  # the tests' own small search budget, so whole games stay quick


@pytest.fixture
def small_path(tmp_path):
    """The path of the beginner profile with a small iteration budget, written beside a copy of its habits file."""
    text = (BOTS_DIR / "beginner.toml").read_text()
    lines = [f"iterations = {TEST_ITERATIONS}" if ln.split("=")[0].strip() == "iterations" else ln
             for ln in text.splitlines()]
    path = tmp_path / "small.toml"
    path.write_text("\n".join(lines) + "\n")
    shutil.copy(BOTS_DIR / "habits.toml", tmp_path / "habits.toml")
    return path


@pytest.fixture
def small_profile(small_path):
    """The beginner profile with a small iteration budget."""
    profile = load_profile(small_path)
    assert profile.search.iterations == TEST_ITERATIONS
    assert profile.search.weights == load_profile("beginner").search.weights
    return profile


def _opponent(kind, seed):
    return RandomSeat(seed + 100) if kind == "random" else HabitSeat(seed + 100)


def _play(profile, opponent, seed, bot_first):
    bot = SearchSeat(seed, profile)
    other = _opponent(opponent, seed)
    return play(RS, "core_learn", [bot, other] if bot_first else [other, bot], seed)


@pytest.mark.parametrize(("opponent", "seed", "bot_first"), [("random", 0, True), ("habit", 1, False)])
def test_beginner_completes_games(small_profile, opponent, seed, bot_first):
    assert _play(small_profile, opponent, seed, bot_first).result.winner in (0, 1)


@pytest.mark.slow
@pytest.mark.parametrize("opponent", ("random", "habit"))
@pytest.mark.parametrize("seed", range(2))
@pytest.mark.parametrize("bot_first", (True, False))
def test_beginner_completes_games_all(small_profile, opponent, seed, bot_first):
    assert _play(small_profile, opponent, seed, bot_first).result.winner in (0, 1)


@pytest.mark.slow
@pytest.mark.parametrize("opponent", ("random", "habit"))
@pytest.mark.parametrize("bot_first", (True, False))
def test_beginner_completes_games_full_budget(opponent, bot_first):
    seed = 0
    bot = beginner_seat(seed=seed, player=0 if bot_first else 1)
    other = _opponent(opponent, seed)
    record = play(RS, "core_learn", [bot, other] if bot_first else [other, bot], seed)
    assert record.result.winner in (0, 1)


def test_beginner_reproducible(small_profile):
    def answers():
        return _play(small_profile, "random", 2, True).answers

    assert answers() == answers()


def _hide_differently(g, player):
    """A clone of ``g`` that differs only in what ``player`` cannot see: the opponent's unrevealed dials and every
    deck's draw order."""
    g2 = g.clone()
    commands = g.ctx.ruleset.rules.commands
    changed = False
    for ship in g2.state.ships:
        if ship.owner != player and ship.dials:
            ship.dials = [next(c for c in commands if c != d) for d in ship.dials]
            changed = True
    for deck in g2.state.decks:
        deck.draw.reverse()
    assert changed, "no opponent dials to change"
    assert any(a.draw != b.draw for a, b in zip(g.state.decks, g2.state.decks, strict=True))
    return g2


@pytest.mark.parametrize(("kind", "seed"), [("attack_zone", 0), ("course", 1)])
def test_no_peeking(game_at, kind, seed):
    g, d = game_at(kind, seed)
    p = d.player
    g2 = _hide_differently(g, p)
    obs, obs2 = observe(g, p), observe(g2, p)
    assert obs == obs2

    def choice(game, obs_):
        seat = SearchSeat(seed)
        seat.begin_game(game.ctx, p)
        return seat.choose(obs_, obs_.pending)

    assert choice(g, obs) == choice(g2, obs2)


def test_habit_only_kinds_skip_search(game_at, tmp_path, monkeypatch):
    text = (BOTS_DIR / "beginner.toml").read_text()
    text = re.sub(r"^habit_only = \[.*?\]", 'habit_only = ["set_dial"]', text, flags=re.M | re.S)
    (tmp_path / "habit_dials.toml").write_text(text)
    shutil.copy(BOTS_DIR / "habits.toml", tmp_path / "habits.toml")
    profile = load_profile(tmp_path / "habit_dials.toml")
    assert "set_dial" in profile.search.habit_only

    def no_search(*_args, **_kwargs):
        raise AssertionError("search ran for a habit-only kind")

    monkeypatch.setattr(seats_module, "search_stats", no_search)
    g, d = game_at("set_dial", 0)
    seat = SearchSeat(0, profile)
    seat.begin_game(g.ctx, d.player)
    payload = seat.choose(observe(g, d.player), d)
    assert payload in {o.payload for o in d.options}


def test_searched_choice_is_legal(game_at, small_profile):
    g, d = game_at("attack_zone", 2)
    seat = SearchSeat(0, small_profile)
    seat.begin_game(g.ctx, d.player)
    assert seat.choose(observe(g, d.player), d) in {o.payload for o in d.options}


def test_engine_search_game_wraps_a_clone(game_at):
    g, d = game_at("course", 0)
    sg = EngineSearchGame(g)
    assert sg.pending() == d
    assert sg.round() == g.state.round
    assert sg.scores() == tuple(float(s) for s in g.result().scores)
    c = sg.clone()
    assert c.game is not g
    c.apply(d.options[0].payload)
    assert g.current() == d  # the original is untouched


def test_engine_search_game_resolves_chance(game_at):
    g, _ = game_at("course", 0)
    sg = EngineSearchGame(g)
    for _ in range(500):
        p = sg.pending()
        if isinstance(p, Chance):
            sg.resolve_chance()
            return
        sg.apply(p.options[0].payload)
    raise AssertionError("no chance reached")


def test_registries():
    assert set(PLAYOUT_POLICIES) >= {"habit", "random"}
    assert DIAL_GUESSERS["uniform"] is None
    profile = load_profile("beginner")
    assert profile.search.playout_policy in PLAYOUT_POLICIES
    assert profile.search.dial_guesser in DIAL_GUESSERS


def test_random_playout_policy_is_legal(game_at):
    g, d = game_at("course", 0)
    payload = PLAYOUT_POLICIES["random"](g, d, load_profile("beginner").habits, random.Random(0))
    assert isinstance(d, Decision) and payload in {o.payload for o in d.options}


def test_unknown_names_raise(small_profile):
    import dataclasses

    bad = dataclasses.replace(small_profile, search=dataclasses.replace(small_profile.search, playout_policy="nope"))
    with pytest.raises(ValueError, match="playout policy"):
        SearchSeat(0, bad)
    bad = dataclasses.replace(small_profile, search=dataclasses.replace(small_profile.search, dial_guesser="nope"))
    with pytest.raises(ValueError, match="dial guesser"):
        SearchSeat(0, bad)


def test_evaluator_weights_must_match_the_evaluator(small_profile):
    import dataclasses

    weights = dict(small_profile.search.weights)
    dropped = next(iter(weights))
    for bad_weights, message in (
        ({k: v for k, v in weights.items() if k != dropped}, f"missing.*{dropped}"),
        ({**weights, "bogus": 1.0}, "unknown.*bogus"),
    ):
        bad = dataclasses.replace(small_profile, search=dataclasses.replace(small_profile.search, weights=bad_weights))
        with pytest.raises(ValueError, match=message):
            SearchSeat(0, bad)


def test_choose_before_begin_game_raises():
    with pytest.raises(RuntimeError, match="begin_game was not called"):
        SearchSeat(0).choose(None, None)


def test_beginner_seat_uses_beginner_profile():
    assert beginner_seat(seed=0, player=1).profile == load_profile("beginner")


@pytest.mark.slow
def test_runner_cli_accepts_beginner():
    assert main(["--seats", "beginner", "random", "--seed", "0"]) == 0


def _answers(first, second, seed):
    return play(RS, "core_learn", [first, second], seed).answers


@pytest.mark.parametrize("seed", range(2))
def test_neutral_style_identical_to_unstyled(small_path, small_profile, seed):
    plain = _answers(SearchSeat(seed, small_profile), HabitSeat(seed + 100), seed)
    assert _answers(SearchSeat(seed, small_path), HabitSeat(seed + 100), seed) == plain
    assert _answers(SearchSeat(seed, small_path, "neutral"), HabitSeat(seed + 100), seed) == plain
    assert _answers(SearchSeat(seed, small_profile, "neutral"), HabitSeat(seed + 100), seed) == plain


@pytest.mark.parametrize("style", style_names())
def test_styled_seats_complete_games(small_path, style):
    bot = SearchSeat(0, small_path, style)
    assert play(RS, "core_learn", [bot, RandomSeat(100)], 0).result.winner in (0, 1)
    habit = HabitSeat(0, cfg=styled_habits(style))  # the habits a styled beginner plays by itself
    assert play(RS, "core_learn", [RandomSeat(100), habit], 0).result.winner in (0, 1)


def test_styled_seat_takes_style_values_from_config(small_path):
    from armada.bots.styles import load_style

    for name in style_names():
        seat = SearchSeat(0, small_path, name)
        assert seat.profile.habits == styled_habits(name)
        assert seat.neutral_habits == load_profile(small_path).habits
        want = load_style(name).search.get("aggression", load_profile(small_path).search.aggression)
        assert seat.profile.search.aggression == want


def test_loaded_profile_rejects_a_real_style(small_profile):
    with pytest.raises(ValueError, match="profile name or path"):
        SearchSeat(0, small_profile, "aggressive")


def test_search_gets_aggression_by_player_index(game_at, small_path, monkeypatch):
    seen = []

    def spy(root, player, cfg, rng, playout, evaluate, aggression=(0.0, 0.0)):
        seen.append((player, aggression))
        return {next(iter(d.options)).payload: (1, 0.0)}

    monkeypatch.setattr(seats_module, "search_stats", spy)
    g, d = game_at("attack_zone", 0)
    seat = SearchSeat(0, small_path, style_names()[-1])
    seat.begin_game(g.ctx, d.player)
    seat.choose(observe(g, d.player), d)
    (player, aggression), = seen
    assert player == d.player
    assert aggression[player] == seat.profile.search.aggression
    assert aggression[1 - player] == seat.profile.search.opponent_aggression


def test_opponent_playouts_use_neutral_habits(game_at, small_path, monkeypatch):
    neutral = load_profile(small_path).habits
    style = next(n for n in style_names() if SearchSeat(0, small_path, n).profile.habits != neutral)
    calls = []

    def spy(game, decision, cfg, rng):
        calls.append((decision.player, cfg))
        return decision.options[0].payload

    monkeypatch.setitem(PLAYOUT_POLICIES, "habit", spy)
    seat = SearchSeat(0, small_path, style)
    g, d = game_at("attack_zone", 0)
    seat.begin_game(g.ctx, d.player)
    seat.choose(observe(g, d.player), d)
    assert {p for p, _ in calls} == {0, 1}
    for player, cfg in calls:
        assert cfg == (seat.profile.habits if player == d.player else seat.neutral_habits)


# ---- the table safety filter ----

def _without_filter(profile):
    return replace(profile, habits=replace(profile.habits, table_safety_enabled=False))


def _choice(seat, g, d):
    seat.begin_game(g.ctx, d.player)
    return seat.choose(observe(g, d.player), d)


@pytest.mark.parametrize("expansion", EXPANSIONS)
@pytest.mark.parametrize("habit_only", (False, True))
@pytest.mark.parametrize("room", (ONE_COURSE, SOME_COURSES))
def test_search_seat_avoids_the_course_that_dooms_the_ship(ruleset, small_profile, room, habit_only, expansion):
    small_profile = _with_expansion(small_profile, expansion)
    if habit_only:
        small_profile = replace(small_profile, search=replace(small_profile.search, habit_only=("course",)))
    g, d = near_the_edge(ruleset, room)
    # With some room the habit rule finds a way out by itself, and so does a search that tries its choice first.
    if not (room == SOME_COURSES and (habit_only or expansion == POLICY_FIRST)):
        assert leaves_the_table(g, _choice(SearchSeat(0, _without_filter(small_profile)), g, d))
    seat = SearchSeat(0, small_profile)
    assert not leaves_the_table(g, _choice(seat, g, d))
    assert seat.forced_losses == 0


def test_search_runs_on_the_kept_options_only_and_not_for_one(ruleset, small_profile, monkeypatch):
    roots = []

    def spy(*args, **kwargs):
        roots.append(search_stats(*args, **kwargs))
        return roots[-1]

    monkeypatch.setattr(seats_module, "search_stats", spy)
    g, d = near_the_edge(ruleset, SOME_COURSES)
    _choice(SearchSeat(0, small_profile), g, d)
    (stats,) = roots
    kept = [o.payload for o in d.options if not leaves_the_table(g, o.payload)]
    assert len(stats) == len(kept) and set(stats) == set(kept)
    assert 1 < len(stats) < len(d.options)
    g, d = near_the_edge(ruleset, ONE_COURSE)
    _choice(SearchSeat(0, small_profile), g, d)
    assert len(roots) == 1


def test_search_seat_counts_forced_losses_per_game(ruleset, small_profile):
    g, d = no_way_out(ruleset)
    seat = SearchSeat(0, small_profile)
    assert seat.forced_losses == 0
    seat.begin_game(g.ctx, d.player)
    for count in (1, 2):
        assert seat.choose(observe(g, d.player), d) in {o.payload for o in d.options}
        assert seat.forced_losses == count
    seat.begin_game(g.ctx, d.player)
    assert seat.forced_losses == 0


def _with_expansion(profile, expansion):
    return replace(profile, search=replace(profile.search, expansion=expansion))


def test_policy_first_asks_the_habits_among_the_kept_options(ruleset, small_profile, monkeypatch):
    g, d = near_the_edge(ruleset, SOME_COURSES)
    kept = [o.payload for o in d.options if not leaves_the_table(g, o.payload)]
    named, asked, roots = kept[-1], [], []

    def policy(game, decision, cfg, rng):
        if (decision.kind, decision.context) == (d.kind, d.context):  # the ship's one course this round
            asked.append([o.payload for o in decision.options])
            return named
        return decision.options[0].payload

    def spy(*args, **kwargs):
        roots.append(search_stats(*args, **kwargs))
        return roots[-1]

    monkeypatch.setitem(PLAYOUT_POLICIES, "habit", policy)
    monkeypatch.setattr(seats_module, "search_stats", spy)
    _choice(SearchSeat(0, _with_expansion(small_profile, "policy_first")), g, d)
    assert asked and all(options == kept for options in asked)
    assert next(iter(roots[0])) == named


def test_mean_reward_breaks_ties_only_with_policy_first(game_at, small_profile, monkeypatch):
    g, d = game_at("course", 0)
    first, better, *rest = (o.payload for o in d.options)
    # As search_stats gives them, in the order tried: "listed" still takes the first the engine lists.
    stats = {better: (1, 0.5), first: (1, 0.0), **{k: (0, 0.0) for k in rest}}
    monkeypatch.setattr(seats_module, "search_stats", lambda *_args: stats)
    small_profile = _without_filter(small_profile)
    assert _choice(SearchSeat(0, _with_expansion(small_profile, "listed")), g, d) == first
    assert _choice(SearchSeat(0, _with_expansion(small_profile, "policy_first")), g, d) == better


def test_disabled_filter_does_not_determinize(game_at, small_profile, monkeypatch):
    streams = []

    def spy(obs, ctx, rng, *args):
        streams.append(rng)
        return determinize(obs, ctx, rng, *args)

    monkeypatch.setattr(seats_module, "determinize", spy)
    g, d = game_at("course", 0)
    off = _without_filter(small_profile)
    for on_seat, off_seat in ((SearchSeat(0, small_profile), SearchSeat(0, off)),
                              (HabitSeat(0, small_profile.habits), HabitSeat(0, off.habits))):
        _choice(on_seat, g, d)
        assert any(rng is on_seat.filter_rng for rng in streams)
        streams.clear()
        _choice(off_seat, g, d)
        assert streams and all(rng is off_seat.rng for rng in streams)
        streams.clear()


class _HabitBefore(HabitSeat):
    """The habit seat's choice as it was before the filter."""

    def choose(self, obs, decision):
        return habit_choice(determinize(obs, self.ctx, self.rng), decision, self.cfg, self.rng)


class _SearchBefore(SearchSeat):
    """The search seat's choice as it was before the filter and the expansion setting, for an unstyled profile with the
    uniform dial guesser."""

    def choose(self, obs, decision):
        s, habits = self.profile.search, self.profile.habits
        if decision.kind in s.habit_only:
            return habit_choice(determinize(obs, self.ctx, self.rng), decision, habits, self.rng)
        visits = search(
            lambda rng: EngineSearchGame(determinize(obs, self.ctx, rng)), obs.player, s, self.rng,
            lambda g, d, rng: habit_choice(g.game, d, habits, rng),
            lambda g, p: get_evaluator(s.evaluator)(g.game, p, s.weights),
        )
        return pick(visits, s.temperature, self.rng)


def test_disabled_filter_replays_main(small_profile):
    small_profile = _with_expansion(small_profile, "listed")
    off = _without_filter(small_profile)

    def records(search_seat, habit_seat, profile):
        return [play(RS, "core_learn", [search_seat(seed, profile), habit_seat(seed + 100, profile.habits)], seed)
                for seed in range(2)]

    before = records(_SearchBefore, _HabitBefore, off)
    assert records(SearchSeat, HabitSeat, off) == before
    assert records(SearchSeat, HabitSeat, small_profile) != before  # the premise: the filter matters in these games


def test_engine_search_game_restricts_the_root_decision_only(game_at):
    g, d = game_at("course", 0)
    kept = d.options[1:]
    sg = EngineSearchGame(g.clone(), kept)
    plain = EngineSearchGame(g.clone())
    assert sg.pending() == sg.pending() == replace(d, options=kept)
    before = sg.clone()
    for game in (sg, plain):
        game.apply(kept[0].payload)
    after = sg.clone()
    assert sg.pending() == after.pending() == plain.pending()
    assert before.pending() == replace(d, options=kept)  # nothing was applied to it
    before.apply(kept[0].payload)
    assert before.pending() == plain.pending()


# ---- squadrons ----

SHIPS = ((0, "cr90-corvette-a", Pose(100.0, 100.0, 0.0)), (1, "cr90-corvette-a", Pose(450.0, 700.0, 0.0)))
SQUADRONS = [(0, "x-wing-squadron", (400.0, 400.0)), (0, "x-wing-squadron", (480.0, 400.0)),
             (1, "tie-fighter-squadron", (400.0, 520.0)), (1, "tie-fighter-squadron", (480.0, 520.0))]


def watched_playouts(monkeypatch):
    """The decisions that playouts answer, noted as they are asked."""
    asked = []

    def policy(game, decision, cfg, rng):
        asked.append(decision)
        return habit_choice(game, decision, cfg, rng)

    monkeypatch.setitem(PLAYOUT_POLICIES, "habit", policy)
    return asked


@pytest.mark.parametrize("expansion", EXPANSIONS)
def test_a_playout_never_answers_an_activate_squadron(small_profile, monkeypatch, expansion):
    """The next squadron to activate is where the evaluator takes over, at every depth, for both players."""
    asked, rated = watched_playouts(monkeypatch), []
    profile = _with_expansion(small_profile, expansion)
    seat = SearchSeat(0, replace(profile, search=replace(profile.search, habit_for_squadrons=False, habit_only=())))
    evaluate = seat.evaluator

    def rate(game, *args):
        rated.append(game.current())
        return evaluate(game, *args)

    seat.evaluator = rate
    g = table_game(SHIPS, SQUADRONS, ActivateSquadron(2, True), SquadronPhase())
    d = g.current()
    assert d.kind == "squadron_action"
    assert _choice(seat, g, d) in {o.payload for o in d.options}
    assert asked and "activate_squadron" not in {x.kind for x in asked}
    assert "activate_squadron" in {x.kind for x in rated if x is not None}


def test_decisions_about_squadrons_skip_the_search(small_profile, monkeypatch):
    searched = []

    def spy(*args, **kwargs):
        searched.append(1)
        return search_stats(*args, **kwargs)

    monkeypatch.setattr(seats_module, "search_stats", spy)
    for habit, count in ((True, 0), (False, 1)):
        profile = replace(small_profile, search=replace(small_profile.search, habit_for_squadrons=habit, habit_only=()))
        g = table_game(SHIPS, SQUADRONS, ActivateSquadron(2, True))
        d = g.current()
        assert _choice(SearchSeat(0, profile), g, d) in {o.payload for o in d.options}
        assert len(searched) == count


def test_a_playout_sees_only_the_first_suggestions_of_a_move(small_profile, monkeypatch):
    asked = watched_playouts(monkeypatch)
    profile = replace(small_profile, search=replace(small_profile.search, habit_for_squadrons=False, habit_only=()))
    g = table_game(SHIPS, SQUADRONS, ActivateSquadron(2, True))
    _choice(SearchSeat(0, profile), g, g.current())
    moves = [d for d in asked if d.kind == "squadron_move"]
    assert moves and {len(d.options) for d in moves} == {1 + profile.habits.squadrons_playout_spots}


def test_beginner_reproducible_with_squadrons(small_profile):
    def answers():
        profile = replace(small_profile, search=replace(small_profile.search, iterations=2))
        return play(RS, squadron_scenario(), [SearchSeat(2, profile), HabitSeat(3)], 2).answers

    assert answers() == answers()
