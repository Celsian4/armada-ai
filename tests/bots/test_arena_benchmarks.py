"""The arena's off-table and stand-off counts, the named test sets, and paired play over them."""

from __future__ import annotations

import tomllib
from collections import Counter
from dataclasses import replace
from pathlib import Path
from statistics import mean, stdev

import pytest

from armada.bots import benchmarks
from armada.bots.arena import arena, arena_games, benchmark_games, main, misplaced_squadrons, off_table
from armada.bots.benchmarks import load_benchmark
from armada.data.cards import load_ship_card
from armada.data.config import load_measurements, load_obstacles
from armada.data.squadrons import load_squadron_card, squadron_ids, squadron_spots
from armada.engine.records import INLINE_SCENARIO, replay
from armada.engine.setup import new_game
from armada.geometry.overlap import components_overlap, in_setup_area
from armada.geometry.ranges import component_distance
from armada.geometry.shapes import Obstacle
from armada.rules.compiler import load_ruleset
from armada.scenarios.scenario import load_scenario, scenario_from_text, scenario_to_toml
from armada.seats.random_seat import RandomSeat
from armada.web.config import load_web_config
from armada.web.fleets import catalog, check_fleet, fleet_rules
from tests.squadrons import every_card_scenario, flying, squadron_scenario

GENERATED = """
[[sets.{name}]]
label = "small duel"
ruleset = "amg-1.6.0"
play_area = "core"
obstacles = ["station"]
placement_seed = 3
fleets = [["{card}"], ["nebulon-b-escort-frigate"]]
"""
SQUADRONS = 'squadrons = [["x-wing-squadron", "corran-horn"], ["tie-fighter-squadron"]]\n'
NAMED = """
[[sets.{name}]]
label = "core"
scenario = "core_learn"
"""
CARD = "cr90-corvette-a"

with (Path(__file__).parent / "data" / "strength.toml").open("rb") as f:
    MIXED = tomllib.load(f)["mixed"]


@pytest.fixture
def write_sets(tmp_path, monkeypatch):
    """``write_sets(text)`` makes ``text`` the test sets file."""
    def write(text: str) -> None:
        path = tmp_path / "benchmarks.toml"
        path.write_text(text)
        monkeypatch.setattr(benchmarks, "BENCHMARKS_FILE", path)
    return write


@pytest.fixture
def tiny(write_sets):
    write_sets(NAMED.format(name="tiny") + GENERATED.format(name="tiny", card=CARD)
               + GENERATED.format(name="one", card=CARD))


# ---- the counts ----

def test_off_table_counts_ships_outside(ruleset):
    game = new_game(ruleset, load_scenario("core_learn"), 0)
    outside, inside = (s for s in game.state.ships if s.owner == 1)
    outside.pose = outside.pose._replace(x=-outside.pose.x)
    outside.destroyed = inside.destroyed = True
    assert off_table(game, 1) == 1
    assert off_table(game, 0) == 0
    outside.destroyed = False  # only destroyed ships count
    assert off_table(game, 1) == 0


def test_arena_off_table_is_the_mean_per_seat():
    result = arena("random", "random", games=4, seed=0)
    sums, games = [0, 0], []
    for a, record in arena_games("random", "random", 4, 0):
        final = replay(record)
        gone = off_table(final, a), off_table(final, 1 - a)
        sums = [sums[0] + gone[0], sums[1] + gone[1]]
        if any(gone):
            games.append((record.seed, a, gone))
    assert sum(sums) > 0  # random seats do fly off, so the check is not empty
    assert result.off_table == (sums[0] / 4, sums[1] / 4)
    assert result.off_table_games == tuple(games)


def test_standoffs_share(tiny):
    result = arena("random", "random", games=0, seed=0, benchmark="tiny")
    scores = [g.record.result.scores for g in benchmark_games("random", "random", "tiny", 0)]
    assert result.standoffs == sum(max(s) == 0 for s in scores) / len(scores)


def test_standoffs_when_nothing_is_destroyed(monkeypatch):
    """Every game ends 0-0, by a stand-in for the played games' scores."""
    from armada.bots import arena as arena_module

    real = arena_module.play

    def scoreless(*args, **kwargs):
        record = real(*args, **kwargs)
        return replace(record, result=replace(record.result, scores=(0, 0)))

    monkeypatch.setattr(arena_module, "play", scoreless)
    assert arena("random", "random", games=2, seed=0).standoffs == 1.0


class CountingSeat(RandomSeat):
    """A random seat that says it had one forced loss as player 0 and none as player 1."""

    def __init__(self, seed: int, player: int) -> None:
        super().__init__(seed * 2 + player)
        self.forced_losses = 1 - player


def counting(*, seed: int, player: int) -> CountingSeat:
    return CountingSeat(seed, player)


def test_forced_off_table_sums_the_seats_own_count(tmp_path, monkeypatch):
    table = tmp_path / "seats.toml"
    table.write_text(f'[seats]\nrandom = "armada.seats.random_seat:factory"\ncounting = "{__name__}:counting"\n')
    monkeypatch.setattr("armada.seats.registry.DEFAULT_TABLE", table)
    assert arena("counting", "random", games=3, seed=0).forced_off_table == (2, 0)  # player 0 in games 0 and 2


class TimedSeat(RandomSeat):
    """A random seat that reports the plan times of a planner: as player 0 two decisions, as player 1 one."""

    def __init__(self, seed: int, player: int) -> None:
        super().__init__(seed * 2 + player)
        self.planned, self.plan_seconds, self.plan_max_seconds = ((2, 1.0, 0.75), (1, 2.0, 2.0))[player]


def timed(*, seed: int, player: int) -> TimedSeat:
    return TimedSeat(seed, player)


def test_plan_times_are_gathered_per_seat(tmp_path, monkeypatch):
    table = tmp_path / "seats.toml"
    table.write_text(f'[seats]\nrandom = "armada.seats.random_seat:factory"\ntimed = "{__name__}:timed"\n')
    monkeypatch.setattr("armada.seats.registry.DEFAULT_TABLE", table)
    result = arena("timed", "random", games=3, seed=0)  # player 0 in games 0 and 2
    assert result.planned == (5, 0)
    assert result.plan_mean_seconds == (pytest.approx(4.0 / 5), 0.0)
    assert result.plan_max_seconds == (2.0, 0.0)


def test_plan_times_come_back_from_the_worker_processes():
    """Only that they arrive: a planner's games can hang on its time cap, so they are not compared with one process."""
    many = arena("medium", "random", games=2, seed=0, jobs=MIXED["jobs"])
    assert many.planned[0] > 0 and many.planned[1] == 0
    assert 0 < many.plan_mean_seconds[0] <= many.plan_max_seconds[0]


# ---- squadrons ----

def test_misplaced_squadrons(ruleset):
    """Off the table, on another squadron or on a ship; one that is destroyed is nowhere."""
    game = new_game(ruleset, squadron_scenario(), 0)
    assert misplaced_squadrons(game) == frozenset()
    a, b, c, d, e = game.state.squadrons
    a.centre = (5.0, 5.0)  # partly over the edge
    b.centre = c.centre[0] + 10.0, c.centre[1]
    d.centre = game.state.ships[0].pose.x, game.state.ships[0].pose.y
    assert misplaced_squadrons(game) == {a.uid, b.uid, c.uid, d.uid}
    c.destroyed = d.destroyed = True
    assert misplaced_squadrons(game) == {a.uid}


def test_a_squadron_still_to_be_placed_is_not_misplaced():
    game = flying([(0, "y-wing-squadron", (400.0, 380.0)), (1, "tie-interceptor-squadron", (400.0, 420.0))], speed=2)
    onto = next(o.payload for o in game.current().options if _asks_after(game, o.payload) == "overlapped_squadron")
    game.apply(onto)
    assert game.current().kind == "overlapped_squadron"
    assert misplaced_squadrons(game) == frozenset()


def _asks_after(game, payload):
    game = game.clone()
    game.apply(payload)
    return game.current().kind


def test_arena_counts_squadrons(monkeypatch):
    from armada.bots import arena as arena_module

    crowd = (benchmarks.Matchup("crowd", every_card_scenario(0)),)
    monkeypatch.setattr(arena_module, "load_benchmark", lambda name: crowd)
    result = arena("random", "random", 0, 0, benchmark="crowd")
    lost = [0, 0]
    for g in benchmark_games("random", "random", "crowd", 0):
        for s in replay(g.record, g.scenario).state.squadrons:
            lost[s.owner != g.a] += s.destroyed
    assert sum(lost) > 0
    assert result.squadrons_lost == (lost[0] / 2, lost[1] / 2)
    assert result.misplaced == (0, 0) and result.misplaced_games == ()
    monkeypatch.setattr(arena_module, "misplaced_squadrons", lambda game: frozenset({game.state.squadrons[0].uid}))
    result = arena("random", "random", 0, 0, benchmark="crowd")  # the first squadron is player 0's
    assert result.misplaced == (1, 1)
    assert result.misplaced_games == ((0, 0, (1, 0)), (0, 1, (0, 1)))


def test_arena_without_squadrons_counts_none():
    result = arena("random", "random", games=1, seed=0)
    assert (result.squadrons_lost, result.misplaced, result.misplaced_games) == (None, (0, 0), ())


# ---- paired play ----

def test_paired_games_swap_sides_on_one_seed(tiny):
    games = list(benchmark_games("random", "random", "tiny", 5))
    assert [(g.a, g.record.seed) for g in games] == [(0, 5), (1, 5), (0, 6), (1, 6)]
    assert [g.record.scenario for g in games] == ["core_learn"] * 2 + [INLINE_SCENARIO] * 2


def test_paired_fields(tiny):
    result = arena("random", "random", games=0, seed=0, benchmark="tiny")
    margins = [g.record.result.scores[g.a] - g.record.result.scores[1 - g.a]
               for g in benchmark_games("random", "random", "tiny", 0)]
    pairs = [mean(margins[:2]), mean(margins[2:])]
    assert result.games == sum(result.wins) == 4
    assert result.paired_margin == pytest.approx(mean(pairs))
    assert result.paired_se == pytest.approx(stdev(pairs) / 2 ** 0.5)
    assert result.matchups_ahead == (sum(p > 0 for p in pairs), 2)


def test_one_matchup_has_no_standard_error(tiny):
    result = arena("random", "random", games=0, seed=0, benchmark="one")
    assert result.games == 2
    assert result.paired_margin is not None and result.paired_se is None


def test_plain_arena_has_no_paired_numbers():
    result = arena("random", "random", games=1, seed=0)
    assert (result.paired_margin, result.paired_se, result.matchups_ahead) == (None, None, None)


def test_benchmark_reproducible(tiny):
    assert arena("random", "random", 0, 2, benchmark="tiny") == arena("random", "random", 0, 2, benchmark="tiny")


@pytest.mark.parametrize("test_set", ("tiny", None))
def test_jobs_do_not_change_the_result(tiny, test_set):
    """Several processes give the result of one, in every field, for a test set and for plain games."""
    jobs = MIXED["jobs"]
    assert jobs > 1

    def run(**kwargs):
        return arena("habit", "random", 3, 2, benchmark=test_set, **kwargs)

    assert run(jobs=jobs) == run() == run(jobs=1)


def test_jobs_give_the_same_games_in_order(tiny):
    def games(**kwargs):
        return [(g.a, g.record, g.scenario, g.forced) for g in
                benchmark_games("random", "habit", "tiny", 0, **kwargs)]

    assert games(jobs=MIXED["jobs"]) == games()


def test_an_error_in_a_worker_is_raised(tiny):
    with pytest.raises(Exception, match="no-such-feature"):
        arena("random", "random", 2, 0, with_=["no-such-feature"], jobs=MIXED["jobs"])


@pytest.mark.parametrize("jobs", (0, -1))
def test_jobs_below_one_is_refused(tiny, jobs, capsys):
    with pytest.raises(ValueError, match="jobs"):
        arena("random", "random", 1, 0, jobs=jobs)
    with pytest.raises(SystemExit):
        main(["random", "random", "--jobs", str(jobs)])
    assert "--jobs" in capsys.readouterr().err


def test_generated_game_replays_from_its_scenario_text(tiny):
    """As on the website: the record is of an inline scenario, whose text beside it is enough to replay it."""
    game = list(benchmark_games("random", "random", "one", 0))[0]
    scenario = scenario_from_text(scenario_to_toml(game.scenario), "the match-up")
    assert scenario == game.scenario
    assert replay(game.record, scenario).result() == game.record.result


def test_benchmark_takes_the_feature_switches(tiny):
    games = benchmark_games("random", "random", "tiny", 0, without=["damage_effects"])
    assert all(dict(g.record.features)["damage_effects"] is False for g in games)


# ---- the sets ----

def test_mixed_set_loads_and_covers():
    matchups = load_benchmark("mixed")
    with benchmarks.BENCHMARKS_FILE.open("rb") as f:
        limits = tomllib.load(f)["limits"]
    assert limits["max_fleet_points"] == load_web_config().default_points
    generated = [m.scenario for m in matchups if not isinstance(m.scenario, str)]
    assert [m.scenario for m in matchups if isinstance(m.scenario, str)] == ["core_learn"]
    assert len({m.label for m in matchups}) == len(matchups)
    rules = fleet_rules("amg-1.6.0")
    fleets = [[load_ship_card(p.card_id) for p in fleet] for s in generated for fleet in s.fleets]
    for fleet in fleets:
        assert limits["min_fleet_points"] <= sum(c.points for c in fleet) <= limits["max_fleet_points"]
        assert len({c.faction for c in fleet}) == 1
    for placed, cards in zip([fleet for s in generated for fleet in s.fleets], fleets, strict=True):
        assert check_fleet([p.card_id for p in placed], cards[0].faction, limits["max_fleet_points"], rules) == []
    cards = [c for fleet in fleets for c in fleet]
    assert {c.size for c in cards} == {"small", "medium", "large"} == {c.size for c in catalog() if c.kind == "ship"}
    assert {c.faction for c in cards} == set(rules.factions)
    assert sum(c.flotilla for c in cards) >= 2
    assert all(s.play_area.name == "standard" and not s.features for s in generated)


def test_squadrons_set_is_well_formed():
    """Eight match-ups of legal fleets with about a third of their points in squadrons, that use every card."""
    matchups = load_benchmark("squadrons")
    with benchmarks.BENCHMARKS_FILE.open("rb") as f:
        limits = tomllib.load(f)["limits"]
    assert len(matchups) == len({m.label for m in matchups}) == 8
    rules, factions, flown = fleet_rules("amg-1.6.0"), [], []
    for s in (m.scenario for m in matchups):
        assert s.play_area.name == "standard" and not s.features
        for ships, squadrons in zip(s.fleets, s.squadrons, strict=True):
            ship_cards = [load_ship_card(p.card_id) for p in ships]
            cards = [load_squadron_card(p.card_id) for p in squadrons]
            points = sum(c.points for c in cards)
            assert limits["min_squadron_points"] <= points <= limits["max_squadron_points"]
            total = points + sum(c.points for c in ship_cards)
            assert limits["min_fleet_points"] <= total <= limits["max_fleet_points"]
            [faction] = {c.faction for c in (*ship_cards, *cards)}
            factions.append(faction)
            assert check_fleet([c.card_id for c in ships], faction, limits["max_fleet_points"], rules) == []
            unique = [c.name for c in cards if c.unique]
            assert len(set(unique)) == len(unique)
            flown += [c.squadron_id for c in cards]
    assert Counter(factions) == dict.fromkeys(rules.factions, 4)
    assert sorted(set(flown)) == squadron_ids()


def test_squadrons_set_places_everything_legally():
    m = load_measurements()
    near = m.distance.band_end_mm[squadron_spots().deployment_distance - 1]
    for matchup in load_benchmark("squadrons"):
        s = matchup.scenario
        game = new_game(load_ruleset(s.ruleset), s, 0)  # refuses a base off the table or on another
        obstacles = [Obstacle.place(load_obstacles()[name], pose) for name, pose in s.obstacles]
        ships = {p: [x.placed(game.ctx.shapes) for x in game.state.ships if x.owner == p] for p in (0, 1)}
        for squadron in game.state.squadrons:
            base = squadron.placed(m)
            assert in_setup_area(base, s.play_area, m.epsilon_mm)
            assert min(component_distance(base, x) for x in ships[squadron.owner]) <= near + m.epsilon_mm
            assert not any(components_overlap(base, o, m.epsilon_mm) for o in obstacles)


@pytest.mark.parametrize("name", ("mixed", "squadrons"))
def test_sets_load_the_same_every_time(name):
    assert load_benchmark(name) == load_benchmark(name)


def test_squadrons_leave_the_rest_of_a_recipe_where_it_was(write_sets):
    write_sets(GENERATED.format(name="tiny", card=CARD) + SQUADRONS + GENERATED.format(name="tiny", card=CARD))
    with_, without = (m.scenario for m in load_benchmark("tiny"))
    assert [[s.card_id for s in fleet] for fleet in with_.squadrons] == [["x-wing-squadron", "corran-horn"],
                                                                         ["tie-fighter-squadron"]]
    assert replace(with_, squadrons=((), ())) == without


def test_unknown_set_is_value_error(tiny):
    with pytest.raises(ValueError, match="nope.*tiny"):
        load_benchmark("nope")


def refused(write_sets, text: str, *words: str) -> None:
    """The set ``bad`` in ``text`` is refused, by a message with its name, the entry's label and ``words``."""
    write_sets(text)
    with pytest.raises(ValueError) as e:
        load_benchmark("bad")
    for word in ("'bad'", "'small duel'", *words):
        assert word in str(e.value)


def test_unknown_card_is_value_error(write_sets):
    refused(write_sets, GENERATED.format(name="bad", card="death-star"), "death-star")


def test_unplaceable_fleet_is_value_error(write_sets):
    crowd = '", "'.join(["victory-ii-class-star-destroyer"] * 60)  # more bases than a deployment zone has room for
    refused(write_sets, GENERATED.format(name="bad", card=crowd), "victory-ii-class-star-destroyer")


@pytest.mark.parametrize(("squadrons", "word"), [
    ('[["death-star"], []]', "death-star"),
    (f'[["{CARD}"], []]', CARD),  # a ship
    ('[["x-wing-squadron"]]', "one list per player"),
    ('[["x-wing-squadron"], 5]', "int"),
    ("7", "int"),
])
def test_bad_squadrons_of_a_recipe_are_value_error(write_sets, squadrons, word):
    refused(write_sets, GENERATED.format(name="bad", card=CARD) + f"squadrons = {squadrons}\n", word)


@pytest.mark.parametrize(("old", "new", "word"), [
    ('play_area = "core"', 'play_area = "moon"', "moon"),
    ('ruleset = "amg-1.6.0"', 'ruleset = "no-such-ruleset"', "no-such-ruleset"),
    ('["station"]', '["comet"]', "comet"),
    ("placement_seed = 3", "", "placement_seed"),
    ("placement_seed = 3", "placement_seed = 3\nspeed = 2", "speed"),
    ("placement_seed = 3", 'placement_seed = 3\nscenario = "core_learn"', "scenario"),
    (f'["{CARD}"]', "[]", "at least one ship"),
    (f'[["{CARD}"], ["nebulon-b-escort-frigate"]]', "5", "int"),
    (f'["{CARD}"]', "7", "int"),
    ('["station"]', "4", "int"),
    ('play_area = "core"', 'play_area = ["core"]', "list"),
    ('ruleset = "amg-1.6.0"', "ruleset = 16", "int"),
    ("placement_seed = 3", "placement_seed = [3]", "seed"),
])
def test_bad_recipe_is_value_error(write_sets, old, new, word):
    text = GENERATED.format(name="bad", card=CARD)
    assert old in text
    refused(write_sets, text.replace(old, new), word)


def test_unknown_scenario_is_value_error(write_sets):
    refused(write_sets, '[[sets.bad]]\nlabel = "small duel"\nscenario = "no-such-scenario"\n', "no-such-scenario")


# ---- the command line ----

def test_cli_benchmark_flag(tiny, capsys):
    assert main(["random", "random", "--benchmark", "tiny"]) == 0
    out = capsys.readouterr().out
    assert "4 games" in out
    for words in ("off the table", "stand-offs", "paired margin", "standard error", "of 2 match-ups"):
        assert words in out


def test_cli_one_matchup_prints_no_standard_error(tiny, capsys):
    assert main(["random", "random", "--benchmark", "one"]) == 0
    out = capsys.readouterr().out
    assert "paired margin" in out and "standard error" not in out


def test_cli_prints_squadrons_only_when_there_are_some(write_sets, capsys):
    write_sets(GENERATED.format(name="tiny", card=CARD) + SQUADRONS + GENERATED.format(name="one", card=CARD))
    assert main(["random", "random", "--benchmark", "tiny"]) == 0
    assert "squadrons lost" in capsys.readouterr().out
    assert main(["random", "random", "--benchmark", "one"]) == 0
    assert "squadron" not in capsys.readouterr().out


def test_cli_plain_run_prints_the_counts(capsys):
    assert main(["random", "random", "--games", "1"]) == 0
    out = capsys.readouterr().out
    assert "off the table" in out and "stand-offs" in out and "paired" not in out


def test_cli_names_the_games_with_a_ship_off_the_table(capsys):
    lost = arena("random", "random", 4, 0).off_table_games
    assert main(["random", "random", "--games", "4", "--seed", "0"]) == 0
    out = capsys.readouterr().out
    assert lost and out.count("left the table with seed") == len(lost)
    assert all(f"left the table with seed {seed}, random as player {a}" in out for seed, a, _ in lost)


def test_cli_unknown_benchmark_is_a_usage_error(capsys):
    with pytest.raises(SystemExit) as e:
        main(["random", "random", "--benchmark", "nope"])
    assert e.value.code == 2
    assert "nope" in capsys.readouterr().err
