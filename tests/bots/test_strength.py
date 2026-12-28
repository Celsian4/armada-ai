"""The arena, and strength checks between seat kinds over fixed seeds (thresholds in data/strength.toml)."""

from __future__ import annotations

import tomllib
from dataclasses import replace
from functools import cache
from pathlib import Path

import pytest

from armada.bots.arena import ArenaResult, arena, damage_dealt, main
from armada.bots.benchmarks import load_benchmark
from armada.bots.profiles import load_planner_profile, load_profile
from armada.bots.styles import NEUTRAL, style_names
from armada.engine.records import replay
from armada.geometry import compiled
from armada.seats.random_seat import RandomSeat
from armada.seats.registry import make_seat
from armada.seats.runner import DEFAULT_RULESET, play

with (Path(__file__).parent / "data" / "strength.toml").open("rb") as f:
    STRENGTH = tomllib.load(f)

OFF = ("damage_effects",)  # the strength numbers were tuned on the core game, before the damage cards had effects


def test_arena_counts_games():
    result = arena("random", "random", games=2, seed=0)
    assert sum(result.wins) == 2
    assert result.games == 2


def test_arena_reproducible():
    assert arena("random", "random", games=2, seed=3) == arena("random", "random", games=2, seed=3)


def test_arena_metrics_agree_with_scores():
    result = arena("random", "random", games=2, seed=0)
    assert result.destroyed == result.lost[::-1]  # what one seat destroyed, the other lost
    assert result.mean_margin_a == pytest.approx(result.destroyed[0] - result.destroyed[1])
    for seat in (0, 1):
        assert result.damage_dealt[seat] >= 0
        assert result.damage_dealt[seat] > 0 or result.destroyed[seat] == 0


def test_damage_dealt_counts_destroyed_hull_and_damage_cards():
    for seed in range(2):
        record = play(DEFAULT_RULESET, "core_learn", [make_seat("random", seed, p) for p in (0, 1)], seed)
        game = replay(record)
        cards = game.ctx.cards
        for player in (0, 1):
            enemies = [s for s in game.state.ships if s.owner != player]
            destroyed_hull = sum(cards[s.card_id].hull for s in enemies if s.destroyed)
            on_survivors = sum(len(s.faceup) + len(s.facedown) for s in enemies if not s.destroyed)
            assert damage_dealt(game, player) == destroyed_hull + on_survivors
            assert destroyed_hull > 0 or record.result.scores[player] == 0


def test_hyperpassive_mirror_game_ends():
    """Two bots that gain nothing from hitting still finish the game (Review Focus 3)."""
    result = arena("beginner@hyperpassive", "beginner@hyperpassive", games=1, seed=0)
    assert sum(result.wins) == 1


def test_arena_unknown_seat_kind_raises():
    with pytest.raises(ValueError, match="unknown seat"):
        arena("nobody", "random", games=1, seed=0)


@pytest.mark.parametrize("bad", ["human", "beginner@nope", "random@passive", "habit@aggressive"])
def test_arena_rejects_unplayable_seats(bad):
    with pytest.raises(ValueError):
        arena(bad, "random", games=1, seed=0)


def styled_random(*, seed: int, player: int, style: str | None = None) -> RandomSeat:
    """A quick styled seat for the arena's name handling (the style does not change how it plays)."""
    return RandomSeat(seed * 2 + player)


@pytest.fixture
def quick_styled_table(tmp_path, monkeypatch):
    path = tmp_path / "seats.toml"
    path.write_text(f'[seats]\nquick = {{ factory = "{__name__}:styled_random", '
                    'styles = "armada.bots.styles:style_choices" }\n')
    monkeypatch.setattr("armada.seats.registry.DEFAULT_TABLE", path)


def test_arena_cli_accepts_styled_names(quick_styled_table, capsys):
    assert main(["quick@aggressive", "quick", "--games", "1", "--seed", "0"]) == 0
    assert "quick@aggressive vs quick" in capsys.readouterr().out


def test_arena_cli_rejects_human(capsys):
    with pytest.raises(SystemExit):
        main(["human", "habit", "--games", "1"])
    assert "display" in capsys.readouterr().err


def test_arena_cli(capsys):
    assert main(["random", "random", "--games", "2", "--seed", "0"]) == 0
    out = capsys.readouterr().out
    assert "random vs random" in out
    assert "mean destroyed" in out and "damage dealt" in out


def test_arena_prints_geometry_mode(capsys):
    assert main(["random", "random", "--games", "1"]) == 0
    assert capsys.readouterr().out.splitlines()[0] == f"geometry: {'compiled' if compiled() else 'pure'}"


@pytest.mark.slow
def test_habit_beats_random():
    t = STRENGTH["habit_vs_random"]
    result = arena("habit", "random", games=t["games"], seed=t["seed"], without=OFF)
    assert result.wins[0] / result.games >= t["min_win_rate"], result


@pytest.mark.slow
def test_beginner_beats_random():
    t = STRENGTH["beginner_vs_random"]
    result = arena("beginner", "random", games=t["games"], seed=t["seed"], without=OFF)
    assert result.wins[0] / result.games >= t["min_win_rate"], result


# ---- the paired mixed set ----

@cache
def mixed_result(seat_a: str, seat_b: str, table: str = "mixed") -> ArenaResult:
    """The two seats on the test set of ``table``, mixed unless another is named; played once, several checks read
    it."""
    t = STRENGTH[table]
    return arena(seat_a, seat_b, games=0, seed=t["seed"], benchmark=t["benchmark"], jobs=t["jobs"])


@pytest.mark.mixed
def test_beginner_is_not_clearly_worse_than_habit():
    t = STRENGTH["beginner_vs_habit"]
    result = mixed_result("beginner", "habit")
    assert result.paired_margin >= -t["max_deficit"], result


# ---- the ladder of levels ----

@pytest.mark.mixed
@pytest.mark.parametrize("step", STRENGTH["ladder"]["steps"], ids=lambda s: f"{s['above']}-over-{s['below']}")
def test_ladder_step(step):
    """A guard against a level getting worse than measured, not a proof of the order: see [ladder]."""
    result = mixed_result(step["above"], step["below"])
    assert result.paired_margin >= step["min_margin"], result


@pytest.mark.mixed
@pytest.mark.parametrize("pair", STRENGTH["hard_speed"]["pairs"] or [[]],  # an empty list must fail, not skip
                         ids="-".join)
def test_hard_is_fast_enough(pair):
    """On the games the ladder and the off-table check play anyway, four at once: a decision uses one core."""
    assert pair, "[hard_speed] pairs is empty"
    t = STRENGTH["hard_speed"]
    result = mixed_result(*pair)
    assert result.planned[0] > 0, result
    assert result.plan_mean_seconds[0] <= t["max_mean_s"], result
    assert result.plan_max_seconds[0] <= t["max_decision_s"], result


def test_planner_grid_is_small_and_holds_mediums_share():
    grid = STRENGTH["planner_grid"]
    assert set(grid) == {"close", "course_cap", "plan_share"}
    for values in grid.values():
        assert 0 < len(values) <= 5
        assert values == sorted(set(values))
    assert all(0 < share < 1 for share in grid["plan_share"])
    assert load_planner_profile("medium").planner.plan_share in grid["plan_share"]


# ---- no ship leaves the table ----

def assert_none_off_the_table(result: ArenaResult) -> None:
    assert result.off_table == (0.0, 0.0), (
        f"ships left the table; forced_off_table {result.forced_off_table}; games as (seed, seat A's player index, "
        f"ships of seats A and B): {result.off_table_games}; {result}")


CORE = STRENGTH["off_table_core"]
CORE_PAIRS = ([(seat, seat) for seat in CORE["mirrors"]]
              + [tuple(pair) for pair in CORE["pairs"]]
              + [(f"{CORE['styled']}@{style}", CORE["styled"]) for style in style_names() if style != NEUTRAL])


def test_off_table_assertion_names_the_games():
    """Random seats are not filtered: their lost ships show what the check says when it fails."""
    result = arena("random", "random", games=4, seed=0)
    with pytest.raises(AssertionError) as e:
        assert_none_off_the_table(result)
    assert "forced_off_table (0, 0)" in str(e.value) and str(result.off_table_games) in str(e.value)


@pytest.mark.slow
@pytest.mark.parametrize(("seat_a", "seat_b"), CORE_PAIRS)
def test_no_ship_leaves_the_table_on_core(seat_a, seat_b):
    """With damage card effects on, as the game is played."""
    assert_none_off_the_table(arena(seat_a, seat_b, games=CORE["games"], seed=CORE["seed"], jobs=CORE["jobs"],
                                    with_=("damage_effects",)))


@pytest.mark.mixed
@pytest.mark.parametrize(("seat_a", "seat_b"), [tuple(pair) for pair in STRENGTH["off_table_mixed"]["pairs"]])
def test_no_ship_leaves_the_table_on_mixed(seat_a, seat_b):
    assert_none_off_the_table(mixed_result(seat_a, seat_b))


# ---- with squadrons ----

@pytest.mark.mixed
def test_the_habits_play_squadrons_better_than_chance():
    """Ahead of the same bot with random squadron decisions by more than twice the standard error (design 10)."""
    t = STRENGTH["squadrons"]
    result = mixed_result(*t["yardstick"], "squadrons")
    assert result.paired_margin > t["min_standard_errors"] * result.paired_se, result


SQUADRON_PAIRS = [tuple(pair) for pair in STRENGTH["squadrons"]["pairs"]]


def _known_losses(seat_a: str, seat_b: str) -> dict[tuple[int, int], list[int]]:
    """The ships known to leave the table in games of this pair: (seed, seat A's player index) -> ships of A and B."""
    return {(k["seed"], k["a_plays"]): k["ships"] for k in STRENGTH["squadrons"]["known_off_table"]
            if k["pair"] == [seat_a, seat_b]}


def assert_no_more_off_the_table(result: ArenaResult) -> None:
    """No ship left the table but those that ``strength.toml`` names for this pair, game by game and seat by seat."""
    known = _known_losses(*result.seats)
    beyond = [(seed, a, gone) for seed, a, gone in result.off_table_games
              if any(n > most for n, most in zip(gone, known.get((seed, a), (0, 0)), strict=True))]
    assert not beyond, (f"ships left the table beyond the known {known}; games as (seed, seat A's player index, ships "
                        f"of seats A and B): {beyond}; {result}")


@pytest.mark.mixed
@pytest.mark.parametrize(("seat_a", "seat_b"), SQUADRON_PAIRS)
def test_no_ship_leaves_the_table_with_squadrons(seat_a, seat_b):
    """None but the known loss of hard against medium. That one may be missing: hard reaches its time cap in that game,
    so on a slower machine it can go another way."""
    assert_no_more_off_the_table(mixed_result(seat_a, seat_b, "squadrons"))


KNOWN = (3, 0, (1, 0))  # the known loss, as ``off_table_games`` has it


@pytest.mark.parametrize("games", [(), (KNOWN,)])
def test_the_known_loss_may_happen_or_not(played_by_hard_and_medium, games):
    assert_no_more_off_the_table(replace(played_by_hard_and_medium, off_table_games=games))


@pytest.mark.parametrize("games", [
    (KNOWN, (5, 1, (1, 0))),   # another game as well
    ((3, 1, (1, 0)),),         # the same match-up from the other side
    ((3, 0, (2, 0)),),         # more ships
    ((3, 0, (1, 1)),),         # one of medium's too
    ((3, 0, (0, 1)),),         # one of medium's instead
])
def test_any_other_loss_fails(played_by_hard_and_medium, games):
    with pytest.raises(AssertionError, match="beyond the known"):
        assert_no_more_off_the_table(replace(played_by_hard_and_medium, off_table_games=games))


def test_the_known_loss_is_no_excuse_for_another_pair(played_by_hard_and_medium):
    result = replace(played_by_hard_and_medium, seats=("hard", "habit"), off_table_games=(KNOWN,))
    with pytest.raises(AssertionError, match="beyond the known"):
        assert_no_more_off_the_table(result)


@pytest.fixture(scope="module")
def played_by_hard_and_medium() -> ArenaResult:
    """A result to make up others from: a random game under the names of hard and medium."""
    return replace(arena("random", "random", games=1, seed=0), seats=("hard", "medium"))


def test_the_known_losses_are_of_games_that_are_played():
    t = STRENGTH["squadrons"]
    labels = [matchup.label for matchup in load_benchmark(t["benchmark"])]
    for k in t["known_off_table"]:
        assert k["pair"] in t["pairs"] and labels[k["seed"] - t["seed"]] == k["matchup"]
        assert k["a_plays"] in (0, 1) and len(k["ships"]) == 2 and sum(k["ships"]) > 0


@pytest.mark.mixed
@pytest.mark.parametrize(("seat_a", "seat_b"), SQUADRON_PAIRS)
def test_no_squadron_is_misplaced(seat_a, seat_b):
    """None is ever off the table, or on a ship or another squadron, at any moment of these games."""
    result = mixed_result(seat_a, seat_b, "squadrons")
    assert result.squadrons_lost is not None  # there were some
    assert result.misplaced == (0, 0), f"games as (seed, seat A's player index, squadrons): {result.misplaced_games}"


@pytest.mark.mixed
def test_hard_is_fast_enough_with_squadrons():
    t, speed = STRENGTH["squadrons"], STRENGTH["hard_speed"]
    result = mixed_result(*t["hard_speed_pair"], "squadrons")
    assert result.planned[0] > 0, result
    assert result.plan_mean_seconds[0] <= speed["max_mean_s"], result
    assert result.plan_max_seconds[0] <= speed["max_decision_s"], result


def test_every_level_is_checked_with_squadrons():
    """Each is also in a pair that is held to losing no ship off the table."""
    t = STRENGTH["squadrons"]
    held = [pair for pair in t["pairs"] if not _known_losses(*pair)]
    assert t["yardstick"] in t["pairs"] and t["hard_speed_pair"] in t["pairs"]
    assert {seat for pair in held for seat in pair} == {*STRENGTH["off_table_core"]["mirrors"], t["yardstick"][1]}


# ---- fights ----


@pytest.mark.slow
def test_neutral_beginner_engages_itself():
    """The neutral beginner closes in and fights: against itself, ships are damaged (it used to stop its ships), and
    no more games than measured end with nothing destroyed (a longer run: a share needs more games than a mean)."""
    t = STRENGTH["beginner_mirror"]
    result = arena("beginner", "beginner", games=t["games"], seed=t["seed"], without=OFF)
    assert sum(result.damage_dealt) >= t["min_mean_damage"], result
    result = arena("beginner", "beginner", games=t["standoff_games"], seed=t["seed"], without=OFF, jobs=t["jobs"])
    assert result.standoffs <= t["max_standoff_share"], result


def test_beginner_grid_holds_todays_values():
    """The values the beginner was chosen from: small lists that include the ones it plays with."""
    grid, search = STRENGTH["beginner_grid"], load_profile("beginner").search
    assert set(grid) == {"aggression", "threat"}
    for values, today in ((grid["aggression"], search.aggression), (grid["threat"], search.weights["threat"])):
        assert 0 < len(values) <= 5
        assert values == sorted(set(values))
        assert today in values


def test_a_total_score_step_for_every_neighbouring_pair_of_styles():
    assert len(STRENGTH["style_ordering"]["min_total_step"]) == len(style_names()) - 1


@pytest.mark.styles  # about 24 minutes: the pre-merge / retune check, not part of -m slow
def test_styles_ordered_by_total_score():
    """Each style against the neutral beginner: the total score (destroyed plus lost) changes from each style to the next
    by at least the pinned step (a negative step is a tolerated fall, not a required rise)."""
    t = STRENGTH["style_ordering"]
    names = style_names()
    totals = []
    for name in names:
        seat = t["seat"] if name == NEUTRAL else f"{t['seat']}@{name}"
        r = arena(seat, t["seat"], games=t["games"], seed=t["seed"], without=OFF)
        totals.append(r.destroyed[0] + r.lost[0])
    for i, step in enumerate(t["min_total_step"]):
        assert totals[i + 1] - totals[i] >= step, (names[i], names[i + 1], totals)
