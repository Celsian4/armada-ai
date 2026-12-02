import pytest

from armada.engine.steps import Decision, Option
from armada.seats.random_seat import RandomSeat
from armada.seats.registry import HUMAN, load_seat_table, make_seat, seat_names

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
    table = _table(tmp_path, '[seats]\nb = "armada.seats.random_seat:factory"\na = "armada.seats.random_seat:factory"\n')
    assert seat_names(table=table) == [HUMAN, "b", "a"]
    assert isinstance(make_seat("a", 1, 0, table=table), RandomSeat)


def test_passed_table_is_validated():
    with pytest.raises(ValueError, match="x"):
        seat_names(table={"x": "bad"})
    with pytest.raises(ValueError, match=HUMAN):
        make_seat(HUMAN, 0, 0, table={HUMAN: "a:b"})
