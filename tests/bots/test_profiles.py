from __future__ import annotations

import re
import shutil

import pytest

from armada.bots.profiles import BOTS_DIR, EXPANSIONS, load_habits, load_profile
from armada.rules.compiler import load_ruleset


def _copy_profile(tmp_path, edit):
    shutil.copy(BOTS_DIR / "habits.toml", tmp_path / "habits.toml")
    text = edit((BOTS_DIR / "beginner.toml").read_text())
    bad = tmp_path / "bad.toml"
    bad.write_text(text)
    return bad


def test_beginner_profile_loads():
    p = load_profile("beginner")
    assert p.name == "beginner"
    assert p.search.iterations >= 1 and p.search.reward_scale > 0
    assert p.search.playout_policy == "habit" and p.search.dial_guesser == "uniform"
    assert p.search.cutoff in ("round_end", "game_end")
    assert p.search.time_cap_s is None
    assert p.habits == load_habits()


def test_unknown_key_rejected(tmp_path):
    bad = _copy_profile(tmp_path, lambda t: t.replace("[search]\n", "[search]\nitterations = 3\n"))
    with pytest.raises(ValueError, match="itterations"):
        load_profile(bad)


def test_missing_key_rejected(tmp_path):
    bad = _copy_profile(tmp_path, lambda t: "\n".join(ln for ln in t.splitlines() if not ln.startswith("exploration")))
    with pytest.raises(ValueError, match="exploration"):
        load_profile(bad)


def test_unknown_habit_key_rejected(tmp_path):
    bad = tmp_path / "habits.toml"
    bad.write_text((BOTS_DIR / "habits.toml").read_text() + "brace_treshold = 1\n")
    with pytest.raises(ValueError, match="brace_treshold"):
        load_habits(bad)


@pytest.mark.parametrize(
    ("old", "new", "key"),
    [
        ("iterations = 60", "iterations = 0", "iterations"),
        ("temperature = 0.0", "temperature = -1.0", "temperature"),
        ("reward_scale = 100.0", "reward_scale = 0.0", "reward_scale"),
        ('cutoff = "round_end"', 'cutoff = "never"', "cutoff"),
    ],
)
def test_out_of_range_values_rejected(tmp_path, old, new, key):
    bad = _copy_profile(tmp_path, lambda t: t.replace(old, new))
    with pytest.raises(ValueError, match=key):
        load_profile(bad)


def test_time_cap_optional_and_read(tmp_path):
    bad = _copy_profile(tmp_path, lambda t: t.replace("[search.weights]", "time_cap_s = 2.5\n\n[search.weights]"))
    assert load_profile(bad).search.time_cap_s == 2.5


def test_expansion_optional_and_checked(tmp_path):
    def with_line(line):
        return _copy_profile(tmp_path, lambda t: re.sub(r"^expansion = .*\n(\s+#.*\n)*", line, t, flags=re.M))

    assert load_profile("beginner").search.expansion in EXPANSIONS
    assert load_profile(with_line("")).search.expansion == "listed"
    for name in EXPANSIONS:
        assert load_profile(with_line(f'expansion = "{name}"\n')).search.expansion == name
    for wrong in ('"habit_first"', "3"):
        with pytest.raises(ValueError, match="search.*expansion"):
            load_profile(with_line(f"expansion = {wrong}\n"))


def test_token_order_names_ruleset_tokens():
    entries = load_ruleset("amg-1.6.0").entries
    names = {k.removeprefix("defense_token.") for k in entries if k.startswith("defense_token.")}
    habits = load_habits()
    assert names
    assert set(habits.token_order) == names  # every defense token of the ruleset has a habit
    assert set(habits.accuracy_order) == names


def test_contain_habit_is_read_and_checked(tmp_path):
    assert isinstance(load_habits().contain_only_against_critical, bool)
    bad = tmp_path / "habits.toml"
    good = (BOTS_DIR / "habits.toml").read_text()
    bad.write_text(re.sub(r"^contain_only_against_critical = \w+", "contain_only_against_critical = 3", good, flags=re.M))
    with pytest.raises(ValueError, match="contain_only_against_critical"):
        load_habits(bad)


def test_dials_are_ruleset_commands():
    commands = set(load_ruleset("amg-1.6.0").rules.commands)
    habits = load_habits()
    assert {habits.dial_far, habits.dial_near, habits.dial_repair} <= commands


def test_eager_tokens_and_repair_order_are_named_in_the_ruleset():
    ruleset = load_ruleset("amg-1.6.0")
    tokens = {k.removeprefix("defense_token.") for k in ruleset.entries if k.startswith("defense_token.")}
    command = ruleset.entries["command.repair"]
    items = {"+".join(c.name for c in item.get("do")) for call in command.then for item in call.args.get("menu")}
    habits = load_habits()
    assert habits.eager_tokens and set(habits.eager_tokens) <= tokens
    assert habits.repair_order and set(habits.repair_order) <= items


def test_movement_habits_are_read_and_checked(tmp_path):
    habits = load_habits()
    assert habits.offboard_penalty > 0 and isinstance(habits.use_yaw, bool)
    bad = tmp_path / "habits.toml"
    good = (BOTS_DIR / "habits.toml").read_text()
    bad.write_text(good.replace("offboard_penalty = 100000.0", "offboard_penalty = -1.0"))
    with pytest.raises(ValueError, match="offboard_penalty"):
        load_habits(bad)
    bad.write_text((BOTS_DIR / "habits.toml").read_text().replace("use_yaw = false", "use_yaw = 3"))
    with pytest.raises(ValueError, match="use_yaw"):
        load_habits(bad)


@pytest.mark.parametrize("key", ["aggression", "opponent_aggression"])
@pytest.mark.parametrize("value", ["1.5", "-1.5"])
def test_aggression_out_of_range_rejected(tmp_path, key, value):
    bad = _copy_profile(tmp_path, lambda t: re.sub(rf"^{key} = \S+", f"{key} = {value}", t, flags=re.M))
    with pytest.raises(ValueError, match=key):
        load_profile(bad)


@pytest.mark.parametrize("value", [-1.0, 1.0])
def test_extreme_aggression_allowed(tmp_path, value):
    bad = _copy_profile(tmp_path, lambda t: re.sub(r"^aggression = \S+", f"aggression = {value}", t, flags=re.M))
    assert load_profile(bad).search.aggression == value


def test_table_safety_settings_are_read(tmp_path):
    habits = load_habits()
    assert habits.table_safety_enabled is True and habits.table_safety_node_budget >= 1
    assert habits.table_safety_fragile_courses >= 1
    path = tmp_path / "habits.toml"
    good = (BOTS_DIR / "habits.toml").read_text()
    path.write_text(re.sub(r"^enabled = true", "enabled = false", good, flags=re.M))
    assert load_habits(path).table_safety_enabled is False


@pytest.mark.parametrize(
    ("line", "new", "key"),
    [
        ("enabled", "", "table_safety.*enabled"),
        ("node_budget", "", "table_safety.*node_budget"),
        ("enabled", "enabled = 1", "table_safety.*enabled"),
        ("node_budget", "node_budget = 0", "table_safety.*node_budget"),
        ("node_budget", "node_budget = 2.5", "table_safety.*node_budget"),
        ("node_budget", "node_budget = 5\nnode_bugdet = 5", "table_safety.*node_bugdet"),
        ("fragile_courses", "", "table_safety.*fragile_courses"),
        ("fragile_courses", "fragile_courses = -1", "table_safety.*fragile_courses"),
        ("fragile_courses", "fragile_courses = 2.5", "table_safety.*fragile_courses"),
        (r"\[table_safety\]", "table_safety = 3", "table_safety"),
        (r"\[table_safety\]", "", "table_safety|enabled"),
    ],
)
def test_bad_table_safety_settings_rejected(tmp_path, line, new, key):
    path = tmp_path / "habits.toml"
    good = (BOTS_DIR / "habits.toml").read_text()
    bad = re.sub(rf"^{line}.*$", new, good, flags=re.M)
    assert bad != good
    path.write_text(bad)
    with pytest.raises(ValueError, match=key):
        load_habits(path)
