from __future__ import annotations

import pytest

from armada.bots.profiles import load_habits, load_profile
from armada.bots.styles import load_style, style_names, styled_habits, styled_profile

NAMES = ["hyperpassive", "passive", "neutral", "aggressive", "hyperaggressive"]


def _style_dir(tmp_path, name, text):
    (tmp_path / f"{name}.toml").write_text(text)
    return tmp_path


def test_style_names_in_order():
    assert style_names() == NAMES
    assert [load_style(n).order for n in NAMES] == sorted(load_style(n).order for n in NAMES)


def test_unknown_style_names_known_ones():
    with pytest.raises(ValueError, match="hyperpassive"):
        load_style("nosuch")


def test_neutral_profile_equals_beginner():
    assert styled_profile("beginner", "neutral") == load_profile("beginner")
    assert styled_profile("beginner", None) == load_profile("beginner")
    assert styled_habits("neutral") == load_habits()


def test_aggressive_overrides_apply():
    style = load_style("aggressive")
    profile = styled_profile("beginner", "aggressive")
    assert profile.search.aggression == style.search["aggression"]
    assert profile.search.habit_only == tuple(style.search["habit_only"])
    assert profile.search.iterations == load_profile("beginner").search.iterations


def test_style_habit_overrides_apply():
    style = load_style("passive")
    profile = styled_profile("beginner", "passive")
    key, value = next(iter(style.habits.items()))
    assert getattr(profile.habits, key) == value
    assert getattr(styled_habits("passive"), key) == value


def test_hyper_styles_fix_aggression_at_the_extremes():
    assert styled_profile("beginner", "hyperpassive").search.aggression == -1.0
    assert styled_profile("beginner", "hyperaggressive").search.aggression == 1.0


def test_unknown_override_key_rejected(tmp_path):
    d = _style_dir(tmp_path, "odd", 'label = "Odd"\norder = 0\n[search.weights]\nbogus = 1.0\n')
    with pytest.raises(ValueError, match=r"odd\.toml.*search\.weights\.bogus"):
        styled_profile("beginner", "odd", d)
    d = _style_dir(tmp_path, "odd2", 'label = "Odd"\norder = 0\n[habits]\nbrace_treshold = 1\n')
    with pytest.raises(ValueError, match=r"odd2\.toml.*habits\.brace_treshold"):
        styled_profile("beginner", "odd2", d)


def test_wrong_type_nested_override_rejected(tmp_path):
    d = _style_dir(tmp_path, "typo", 'label = "T"\norder = 0\n[search.weights]\ndamage = "lots"\n')
    with pytest.raises(ValueError, match=r"typo\.toml.*damage"):
        styled_profile("beginner", "typo", d)
    d = _style_dir(tmp_path, "tbl", 'label = "T"\norder = 0\n[search]\nweights = 2.0\n')
    with pytest.raises(ValueError, match=r"tbl\.toml.*search\.weights"):
        styled_profile("beginner", "tbl", d)


@pytest.mark.parametrize("value", ["1.5", "-1.01"])
def test_aggression_out_of_range_rejected(tmp_path, value):
    d = _style_dir(tmp_path, "wild", f'label = "W"\norder = 0\n[search]\naggression = {value}\n')
    with pytest.raises(ValueError, match="aggression"):
        styled_profile("beginner", "wild", d)


def test_engage_distance_bands_exist():
    """A habit's engage band past the last distance band would read like the last band (beyond it is no band)."""
    from armada.data.config import load_measurements

    bands = len(load_measurements().distance.band_end_mm)
    for name in NAMES:
        assert 1 <= styled_habits(name).engage_distance_band <= bands, name
