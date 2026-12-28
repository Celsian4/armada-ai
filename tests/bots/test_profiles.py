from __future__ import annotations

import re
import shutil
import tomllib
from dataclasses import replace

import pytest

from armada.bots.profiles import (
    BOTS_DIR,
    EXPANSIONS,
    load_habits,
    load_planner_profile,
    load_profile,
    read_profile_raw,
)
from armada.bots.styles import style_names, styled_profile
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


# ---- planner profiles ----

def _copy_planner(tmp_path, old="", new=""):
    """``hard.toml`` beside its habits file, with the text matching ``old`` (a pattern, per line) replaced."""
    shutil.copy(BOTS_DIR / "habits.toml", tmp_path / "habits.toml")
    good = (BOTS_DIR / "hard.toml").read_text()
    text = re.sub(old, new, good, count=1, flags=re.M) if old else good
    assert not old or text != good
    path = tmp_path / "planner.toml"
    path.write_text(text)
    return path


@pytest.mark.parametrize("name", ["hard", "medium"])
def test_planner_profiles_load(name):
    profile, beginner = load_planner_profile(name), load_profile("beginner")
    assert profile.habits == load_habits()
    assert (profile.planner.evaluator, beginner.search.evaluator) == ("material_capped", "material")
    for about_ships in ("damage", "shields", "threat"):  # those about squadrons are each level's own
        assert profile.planner.weights[about_ships] == beginner.search.weights[about_ships]
    assert profile.planner.drive_when == "not_ahead"
    assert profile.planner.rely_on_navigate_token is False


def test_medium_is_hard_with_a_smaller_plan_share():
    hard, medium = load_planner_profile("hard").planner, load_planner_profile("medium").planner
    assert hard.plan_share == 1.0 and 0 < medium.plan_share < 1
    assert replace(medium, plan_share=hard.plan_share) == hard


@pytest.mark.parametrize("load", [load_profile, read_profile_raw, lambda path: styled_profile(path, "aggressive")])
def test_search_loaders_refuse_a_planner_profile(tmp_path, load):
    path = _copy_planner(tmp_path)
    with pytest.raises(ValueError, match=rf"{re.escape(str(path))}.*'planner'"):
        load(path)


def test_planner_loader_refuses_a_search_profile(tmp_path):
    path = _copy_profile(tmp_path, lambda t: t)
    with pytest.raises(ValueError, match=rf"{re.escape(str(path))}.*'search'"):
        load_planner_profile(path)


@pytest.mark.parametrize("load", [load_profile, load_planner_profile])
def test_unknown_profile_kind_rejected(tmp_path, load):
    path = _copy_planner(tmp_path, r"^kind = .*$", 'kind = "oracle"')
    with pytest.raises(ValueError, match="kind.*oracle"):
        load(path)


@pytest.mark.parametrize(
    ("old", "new", "key"),
    [
        (r"^\[planner\]$", "[planner]\nplan_shaer = 1.0", "planner.*plan_shaer"),
        (r"^\[planner\.drive\]", "[planner.drive]\nfihgt = 1.0", "planner.drive.*fihgt"),
        (r"^kind = ", "knid = 3\nkind = ", "knid"),
        (r"^samples = .*$", "", "planner.*samples"),
        (r"^close = .*$", "", "planner.drive.*close"),
        (r"^when = \S+", 'when = "sometimes"', "planner.drive.when.*sometimes"),
        (r"^plan_share = \S+", "plan_share = -0.1", "planner.plan_share"),
        (r"^plan_share = \S+", "plan_share = 1.1", "planner.plan_share"),
        (r"^samples = \S+", "samples = 0", "planner.samples"),
        (r"^samples = \S+", "samples = 1.5", "planner.*samples"),
        (r"^rely_on_navigate_token = .*$", "", "planner.*rely_on_navigate_token"),
        (r"^rely_on_navigate_token = \S+", "rely_on_navigate_token = 0", "planner.*rely_on_navigate_token"),
        (r"^course_cap = \S+", "course_cap = 0", "planner.course_cap"),
        (r"^time_cap_s = \S+", "time_cap_s = -1.0", "planner.time_cap_s"),
        (r"^close = ", "fight = 0.5\nclose = ", "unknown key planner.drive.*fight"),
        (r"^close = \S+", "close = -1.0", "planner.drive.close"),
        (r"^distance_cap_mm = \S+", "distance_cap_mm = 0.0", "planner.drive.distance_cap_mm"),
        (r"^damage = \S+", 'damage = "much"', "planner.weights.*damage"),
    ],
)
def test_bad_planner_settings_rejected(tmp_path, old, new, key):
    path = _copy_planner(tmp_path, old, new)
    with pytest.raises(ValueError, match=key) as error:
        load_planner_profile(path)
    assert str(path) in str(error.value)


def test_planner_time_cap_may_be_zero_or_left_out(tmp_path):
    assert load_planner_profile(_copy_planner(tmp_path, r"^time_cap_s = \S+", "time_cap_s = 0")).planner.time_cap_s == 0
    assert load_planner_profile(_copy_planner(tmp_path, r"^time_cap_s = .*$", "")).planner.time_cap_s is None


# ---- squadrons ----

SQUADRON_KEYS = {"dial_min_ready", "return_fire_weight", "hold_bomber_bonus", "shield_friend_bonus", "finish_bonus",
                 "playout_spots"}


def test_squadron_settings_are_read_and_each_has_a_comment():
    text = (BOTS_DIR / "habits.toml").read_text()
    table = tomllib.loads(text)["squadrons"]
    assert set(table) == SQUADRON_KEYS
    habits = load_habits()
    assert {k: getattr(habits, f"squadrons_{k}") for k in table} == table
    lines = re.split(r"^\[squadrons\]", text, flags=re.M)[1].splitlines()
    for key in table:
        at = next(i for i, line in enumerate(lines) if line.startswith(f"{key} ="))
        assert "#" in lines[at] or lines[at - 1].startswith("#"), key


@pytest.mark.parametrize(("key", "value"), [
    ("dial_min_ready", "0"), ("dial_min_ready", "1.5"), ("return_fire_weight", "-0.1"), ("hold_bomber_bonus", "-1.0"),
    ("shield_friend_bonus", '"much"'), ("finish_bonus", "-0.5"), ("playout_spots", "-1"), ("playout_spots", "true"),
])
def test_bad_squadron_settings_rejected(tmp_path, key, value):
    text = (BOTS_DIR / "habits.toml").read_text()
    changed = re.sub(rf"^{key} = [^ \n]+", f"{key} = {value}", text, flags=re.M)
    assert changed != text
    bad = tmp_path / "habits.toml"
    bad.write_text(changed)
    with pytest.raises(ValueError, match=key):
        load_habits(bad)


def test_unknown_and_missing_squadron_settings_rejected(tmp_path):
    text = (BOTS_DIR / "habits.toml").read_text()
    bad = tmp_path / "habits.toml"
    bad.write_text(text.replace("dial_min_ready", "swarm = 1\ndial_min_ready"))
    with pytest.raises(ValueError, match="swarm"):
        load_habits(bad)
    bad.write_text(re.sub(r"^finish_bonus.*\n", "", text, flags=re.M))
    with pytest.raises(ValueError, match="finish_bonus"):
        load_habits(bad)


def test_habit_for_squadrons_is_required_and_a_bool(tmp_path):
    assert load_profile("beginner").search.habit_for_squadrons is True
    line = r"^habit_for_squadrons = true"
    for new in ("", "habit_for_squadrons = 1"):
        bad = _copy_profile(tmp_path, lambda t: re.sub(line, new, t, flags=re.M))
        with pytest.raises(ValueError, match="habit_for_squadrons"):
            load_profile(bad)


@pytest.mark.parametrize("style", style_names())
def test_no_style_searches_what_the_beginner_leaves_to_the_habits_about_squadrons(style):
    beginner, styled = load_profile("beginner").search, styled_profile("beginner", style).search
    kinds = {k for k in beginner.habit_only if "squadron" in k} | {"reroll_dice", "clear_raid_tokens", "raid_command"}
    assert kinds <= set(beginner.habit_only) and kinds <= set(styled.habit_only)
    assert styled.habit_for_squadrons


@pytest.mark.parametrize("name", ("hard", "medium"))
def test_every_planner_weighs_squadrons(name):
    weights = load_planner_profile(name).planner.weights
    assert weights["squadron_damage"] > 0 and weights["squadron_threat"] > 0
