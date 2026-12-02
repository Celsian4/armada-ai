import pytest

from armada.bots.seats import SearchSeat
from armada.bots.styles import style_choices, styled_profile
from armada.engine.steps import Decision, Option
from armada.seats.random_seat import RandomSeat
from armada.seats.registry import (
    HUMAN,
    STYLE_SEP,
    load_seat_table,
    make_seat,
    seat_names,
    seat_styles,
    split_seat,
    validate_seat_name,
)

DECISION = Decision(0, "pick", "pick one", tuple(Option(i, str(i)) for i in range(7)))


def _table(tmp_path, body):
    p = tmp_path / "seats.toml"
    p.write_text(body)
    return load_seat_table(p)


def test_names_include_human_and_random():
    names = seat_names()
    assert names[0] == HUMAN
    assert "random" in names


def test_make_random_matches_runner_seeding():
    seed, player = 5, 1
    seat = make_seat("random", seed, player)
    ref = RandomSeat(seed * 2 + player)
    assert [seat.choose(None, DECISION) for _ in range(20)] == [ref.choose(None, DECISION) for _ in range(20)]


def test_human_is_none():
    assert make_seat(HUMAN, 0, 0) is None


def test_unknown_name_raises_keyerror_listing_names():
    with pytest.raises(KeyError) as e:
        make_seat("nope", 0, 0)
    assert all(n in str(e.value) for n in seat_names())


def test_table_entry_must_be_module_colon_name(tmp_path):
    with pytest.raises(ValueError, match="broken"):
        _table(tmp_path, '[seats]\nbroken = "bad"\n')


def test_human_name_reserved_in_table(tmp_path):
    with pytest.raises(ValueError, match=HUMAN):
        _table(tmp_path, f'[seats]\n{HUMAN} = "armada.seats.random_seat:factory"\n')


def test_custom_table_order_and_factory_called_with_keywords(tmp_path):
    entry = '"armada.seats.random_seat:factory"'
    table = _table(tmp_path, f"[seats]\nb = {entry}\na = {entry}\n")
    assert seat_names(table=table) == [HUMAN, "b", "a"]
    assert isinstance(make_seat("a", 1, 0, table=table), RandomSeat)


def test_passed_table_is_validated():
    with pytest.raises(ValueError, match="x"):
        seat_names(table={"x": "bad"})
    with pytest.raises(ValueError, match=HUMAN):
        make_seat(HUMAN, 0, 0, table={HUMAN: "a:b"})


STYLED = (
    '[seats]\nplain = "armada.seats.random_seat:factory"\n'
    'bot = { factory = "armada.bots.seats:beginner_seat", styles = "armada.bots.styles:style_choices" }\n'
)


def test_split_seat():
    assert split_seat("beginner") == ("beginner", None)
    assert split_seat(f"beginner{STYLE_SEP}aggressive") == ("beginner", "aggressive")
    assert split_seat(f"beginner{STYLE_SEP}") == ("beginner", "")


def test_seat_names_stay_bare():
    assert not any(STYLE_SEP in n for n in seat_names())


def test_seat_styles_follow_style_choices_in_order():
    assert seat_styles("beginner") == style_choices()
    assert seat_styles("random") == [] and seat_styles("habit") == [] and seat_styles(HUMAN) == []


@pytest.mark.parametrize("name", ["habit@aggressive", "habit@neutral"])
def test_habit_seat_has_no_play_styles(name):
    with pytest.raises(ValueError, match=rf"seat 'habit' has no play styles, so '{name}' is not a seat name"):
        validate_seat_name(name)
    with pytest.raises(ValueError, match=name):
        make_seat(name, 0, 0)


def test_styled_table_entry(tmp_path):
    table = _table(tmp_path, STYLED)
    assert seat_names(table=table) == [HUMAN, "plain", "bot"]
    assert seat_styles("bot", table=table) == style_choices()
    assert isinstance(make_seat("bot@passive", 0, 0, table=table), SearchSeat)


@pytest.mark.parametrize("bad", ['{ factory = "bad" }', '{ factory = "a:b", styles = "bad" }', '{ styles = "a:b" }',
                                 '{ factory = "a:b", extra = "a:b" }'])
def test_bad_table_entry_table_rejected(tmp_path, bad):
    with pytest.raises(ValueError, match="broken"):
        _table(tmp_path, f"[seats]\nbroken = {bad}\n")


def test_table_name_with_separator_rejected(tmp_path):
    with pytest.raises(ValueError, match="a@b"):
        _table(tmp_path, '[seats]\n"a@b" = "armada.seats.random_seat:factory"\n')


@pytest.mark.parametrize("name", ["random", "habit", "beginner", HUMAN, "beginner@aggressive", "beginner@neutral"])
def test_valid_names(name):
    validate_seat_name(name)


@pytest.mark.parametrize("name", ["nope", "nope@aggressive", "beginner@nope", "beginner@", "random@aggressive",
                                  "human@aggressive", "beginner@aggressive@passive", "habit@aggressive"])
def test_invalid_names(name):
    with pytest.raises(ValueError):
        validate_seat_name(name)


def test_make_styled_seats():
    bot = make_seat("beginner@aggressive", 0, 1)
    assert isinstance(bot, SearchSeat) and bot.profile == styled_profile("beginner", "aggressive")


def test_neutral_given_explicitly_builds_the_plain_seat():
    assert make_seat("beginner@neutral", 3, 1).profile == make_seat("beginner", 3, 1).profile


def test_make_invalid_style_raises_valueerror():
    with pytest.raises(ValueError):
        make_seat("beginner@nope", 0, 0)
    with pytest.raises(ValueError):
        make_seat("random@aggressive", 0, 0)
