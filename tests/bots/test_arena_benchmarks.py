"""The arena's off-table and stand-off counts, the named test sets, and paired play over them."""

from __future__ import annotations

import tomllib
from dataclasses import replace
from statistics import mean, stdev

import pytest

from armada.bots import benchmarks
from armada.bots.arena import arena, arena_games, benchmark_games, main, off_table
from armada.bots.benchmarks import load_benchmark
from armada.data.cards import load_ship_card
from armada.engine.records import INLINE_SCENARIO, replay
from armada.engine.setup import new_game
from armada.scenarios.scenario import load_scenario, scenario_from_text, scenario_to_toml
from armada.seats.random_seat import RandomSeat
from armada.web.config import load_web_config
from armada.web.fleets import catalog, fleet_rules

GENERATED = """
[[sets.{name}]]
label = "small duel"
ruleset = "amg-1.6.0"
play_area = "core"
obstacles = ["station"]
placement_seed = 3
fleets = [["{card}"], ["nebulon-b-escort-frigate"]]
"""
NAMED = """
[[sets.{name}]]
label = "core"
scenario = "core_learn"
"""
CARD = "cr90-corvette-a"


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
    sums = [0, 0]
    for a, record in arena_games("random", "random", 4, 0):
        final = replay(record)
        sums[0] += off_table(final, a)
        sums[1] += off_table(final, 1 - a)
    assert sum(sums) > 0  # random seats do fly off, so the check is not empty
    assert result.off_table == (sums[0] / 4, sums[1] / 4)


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
    fleets = [[load_ship_card(p.card_id) for p in fleet] for s in generated for fleet in s.fleets]
    for fleet in fleets:
        assert limits["min_fleet_points"] <= sum(c.points for c in fleet) <= limits["max_fleet_points"]
        assert len({c.faction for c in fleet}) == 1
    cards = [c for fleet in fleets for c in fleet]
    assert {c.size for c in cards} == {"small", "medium", "large"} == {c.size for c in catalog()}
    assert {c.faction for c in cards} == set(fleet_rules("amg-1.6.0").factions)
    assert sum(c.flotilla for c in cards) >= 2
    assert all(s.play_area.name == "standard" and not s.features for s in generated)


def test_sets_load_the_same_every_time():
    assert load_benchmark("mixed") == load_benchmark("mixed")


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


@pytest.mark.parametrize(("old", "new", "word"), [
    ('play_area = "core"', 'play_area = "moon"', "moon"),
    ('ruleset = "amg-1.6.0"', 'ruleset = "no-such-ruleset"', "no-such-ruleset"),
    ('["station"]', '["comet"]', "comet"),
    ("placement_seed = 3", "", "placement_seed"),
    ("placement_seed = 3", "placement_seed = 3\nspeed = 2", "speed"),
    ("placement_seed = 3", 'placement_seed = 3\nscenario = "core_learn"', "scenario"),
    (f'["{CARD}"]', "[]", "at least one ship"),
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


def test_cli_plain_run_prints_the_counts(capsys):
    assert main(["random", "random", "--games", "1"]) == 0
    out = capsys.readouterr().out
    assert "off the table" in out and "stand-offs" in out and "paired" not in out


def test_cli_unknown_benchmark_is_a_usage_error(capsys):
    with pytest.raises(SystemExit) as e:
        main(["random", "random", "--benchmark", "nope"])
    assert e.value.code == 2
    assert "nope" in capsys.readouterr().err
