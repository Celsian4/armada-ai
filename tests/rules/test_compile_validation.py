"""Overlay typos fail at load with a RulesetError naming the file, entry and field (plan Review Focus 5).

Each overlay extends the real base ruleset and is loaded with ``load_ruleset`` against the real registries
(flow modules, blocks, choices, limits and entry kinds), so a typo that used to compile and only fail mid-game
(or never fire) is caught here.
"""

from pathlib import Path

import pytest

import armada.rules.blocks  # noqa: F401  (registers the real blocks and choices)
import armada.rules.flow  # noqa: F401  (registers the real flow modules, entry kinds and limits)
from armada.rules.compiler import load_ruleset
from armada.rulesets.loader import RulesetError

BASE = "amg-1.6.0"


def overlay(tmp_path: Path, rules: str = "", manifest: str = "", **data: str) -> Path:
    folder = tmp_path / "o"
    folder.mkdir(exist_ok=True)
    files = [f'"{name}.toml"' for name in data]
    (folder / "ruleset.toml").write_text(
        f'id = "o"\nextends = "{BASE}"\nrules = ["r.toml"]\ndata = [{", ".join(files)}]\n{manifest}')
    (folder / "r.toml").write_text(rules)
    for name, text in data.items():
        (folder / f"{name}.toml").write_text(text)
    return folder


def load_error(tmp_path: Path, rules: str = "", manifest: str = "", **data: str) -> RulesetError:
    folder = overlay(tmp_path, rules, manifest, **data)
    with pytest.raises(RulesetError) as e:
        load_ruleset(folder)
    return e.value


def rules_error(tmp_path: Path, rules: str) -> RulesetError:
    err = load_error(tmp_path, rules)
    assert err.file == str((tmp_path / "o" / "r.toml").resolve()), str(err)
    return err


def test_clean_overlay_loads(tmp_path):
    assert load_ruleset(overlay(tmp_path)).raw.id == "o"


# ---- a. entry kinds ----

def test_unknown_entry_kind_rejected(tmp_path):
    err = rules_error(tmp_path, '[defence_token.brace]\nwhen = "attack.spend_defense_tokens"\nsteps = []\n')
    assert (err.entry, err.field) == ("defence_token.brace", None)
    assert "defence_token" in err.message


@pytest.mark.parametrize("kind", ["defense_token", "command", "obstacle", "squadron_obstacle"])
def test_known_entry_kinds_accepted(tmp_path, kind):
    load_ruleset(overlay(tmp_path, f'[{kind}.extra]\nwhen = "attack.spend_defense_tokens"\n'))


# ---- b. choose targets and their needs ----

@pytest.mark.parametrize(("rules", "entry", "field"), [
    ('[defense_token.t]\nwhen = "attack.spend_defense_tokens"\n'
     'steps = [ { choose = "hul_zone", who = "defender", save_as = "z" } ]\n', "defense_token.t", "steps[0].choose"),
    # adjacent_hull_zone needs defending_zone: not bound when a ship overlaps an obstacle
    ('[obstacle.t]\nwhen = "ship.overlaps_obstacle"\n'
     'steps = [ { choose = "adjacent_hull_zone", who = "owner", save_as = "z" } ]\n', "obstacle.t", "steps[0].choose"),
    # damage_card and joint need a ship or a defender
    ('[obstacle.t]\nwhen = "round.end"\nsteps = [ { choose = "damage_card", who = "round", save_as = "c" } ]\n',
     "obstacle.t", "steps[0].choose"),
    ('[obstacle.t]\nwhen = "round.end"\nsteps = [ { choose = "joint", who = "round", save_as = "j" } ]\n',
     "obstacle.t", "steps[0].choose"),
])
def test_choose_target_and_needs_checked(tmp_path, rules, entry, field):
    err = rules_error(tmp_path, rules)
    assert (err.entry, err.field) == (entry, field), str(err)


def test_choose_needs_met_by_ship_or_defender(tmp_path):
    load_ruleset(overlay(tmp_path, """
[obstacle.t]
when = "ship.overlaps_obstacle"
steps = [ { choose = "damage_card", who = "owner", save_as = "c" }, { choose = "joint", who = "owner", save_as = "j" } ]
[defense_token.t]
when = "attack.spend_defense_tokens"
steps = [ { choose = "damage_card", who = "defender", save_as = "c" },
          { choose = "adjacent_hull_zone", who = "defender", save_as = "z" } ]
"""))


# ---- c. limits ----

def test_unknown_limit_rejected(tmp_path):
    err = rules_error(tmp_path, '[defense_token.t]\nwhen = "attack.spend_defense_tokens"\nlimit = "once_per_atack"\n')
    assert (err.entry, err.field) == ("defense_token.t", "limit")


def test_registered_limit_accepted(tmp_path):
    out = load_ruleset(overlay(tmp_path, '[defense_token.t]\nwhen = "attack.spend_defense_tokens"\n'
                                         'limit = "once_per_attack"\n'))
    assert out.entries["defense_token.t"].limit == "once_per_attack"


# ---- d. command entries take dial, token and then only ----

@pytest.mark.parametrize("key", ["steps", "cost"])
def test_command_rejects_steps_and_cost(tmp_path, key):
    err = rules_error(tmp_path, f'[command.t]\nwhen = "activation.after_reveal"\n{key} = []\n')
    assert (err.entry, err.field) == ("command.t", key)


# ---- e. at defers within an attack ----

@pytest.mark.parametrize(("rules", "entry", "field"), [
    # the at target is not an attack moment
    ('[defense_token.t]\nwhen = "attack.spend_defense_tokens"\nsteps = [ { at = "round.end", do = [] } ]\n',
     "defense_token.t", "steps[0].at"),
    # the entry's own moment is not an attack moment: no attack to defer within
    ('[command.t]\nwhen = "activation.after_reveal"\n'
     'then = [ { at = "attack.apply_damage", do = [ { halve_damage = "up" } ] } ]\n', "command.t", "then[0].at"),
    ('[obstacle.t]\nwhen = "ship.overlaps_obstacle"\n'
     'steps = [ { if = { speed = 1 }, then = [ { at = "attack.end", do = [] } ] } ]\n',
     "obstacle.t", "steps[0].then[0].at"),
])
def test_at_must_defer_within_an_attack(tmp_path, rules, entry, field):
    err = rules_error(tmp_path, rules)
    assert (err.entry, err.field) == (entry, field), str(err)


# ---- f. scoring ----

TOURNAMENT_SCORING = """
[scoring]
mov_cap = 400
mov_floor = 0
mov_table = [[0, 59, 6, 5], [60, 139, 7, 4], [140, 400, 10, 1]]
"""


def test_valid_mov_table_loads(tmp_path):
    out = load_ruleset(overlay(tmp_path, scoring=TOURNAMENT_SCORING))
    assert out.scoring.mov_table[-1] == (140, 400, 10, 1)


@pytest.mark.parametrize(("scoring", "field"), [
    ('[scoring]\ntie_winner = "fist_player"\n', "tie_winner"),
    ('[scoring]\nmutual_destruction_winner = "nobody"\n', "mutual_destruction_winner"),
    # a gap (60 missing), an overlap, a table short of the cap, one starting above the floor, a reversed row
    ('[scoring]\nmov_cap = 400\nmov_table = [[0, 59, 6, 5], [61, 400, 10, 1]]\n', "mov_table"),
    ('[scoring]\nmov_cap = 400\nmov_table = [[0, 59, 6, 5], [59, 400, 10, 1]]\n', "mov_table"),
    ('[scoring]\nmov_cap = 400\nmov_table = [[0, 59, 6, 5], [60, 399, 10, 1]]\n', "mov_table"),
    ('[scoring]\nmov_cap = 400\nmov_table = [[1, 400, 6, 5]]\n', "mov_table"),
    ('[scoring]\nmov_cap = 400\nmov_table = [[0, 400, 6, 5], [401, 300, 1, 1]]\n', "mov_table"),
    # a table needs a cap: an uncapped margin cannot be covered
    ('[scoring]\nmov_table = [[0, 59, 6, 5]]\n', "mov_table"),
    ('[scoring]\nmov_cap = 400\nmov_table = [[0, 400, 6]]\n', "mov_table"),
])
def test_scoring_validated_at_load(tmp_path, scoring, field):
    err = load_error(tmp_path, scoring=scoring)
    assert (err.file, err.field) == ("scoring.toml", field), str(err)


# ---- g. "the ship" needs a ship or a defender ----

@pytest.mark.parametrize(("rules", "entry", "field"), [
    ('[obstacle.t]\nwhen = "round.end"\nif = { speed = 1 }\n', "obstacle.t", "if"),
    ('[obstacle.t]\nwhen = "round.end"\nif = { not = { has_token = "brace" } }\n', "obstacle.t", "if"),
    ('[obstacle.t]\nwhen = "round.end"\nsteps = [ { deal_damage_card = { faceup = true, count = 1 } } ]\n',
     "obstacle.t", "steps[0]"),
    ('[obstacle.t]\nwhen = "round.end"\nsteps = [ { discard_damage_card = {} } ]\n', "obstacle.t", "steps[0]"),
    ('[obstacle.t]\nwhen = "round.end"\nsteps = [ { suffer_damage = { zone = "round", amount = 1 } } ]\n',
     "obstacle.t", "steps[0]"),
    # a condition inside an if block
    ('[obstacle.t]\nwhen = "ship_phase.start"\nsteps = [ { if = { speed = 1 }, then = [] } ]\n',
     "obstacle.t", "steps[0].if"),
])
def test_ship_reads_need_ship_or_defender(tmp_path, rules, entry, field):
    err = rules_error(tmp_path, rules)
    assert (err.entry, err.field) == (entry, field), str(err)


def test_quantity_about_the_ship_needs_ship_or_defender(scratch_registry, tmp_path):
    from armada.rules import registry
    from armada.rules.registry import ParamType

    registry.block("toy_value", {"amount": ParamType.VALUE}, frozenset())(type("ToyValue", (), {}))
    err = rules_error(tmp_path, '[obstacle.t]\nwhen = "round.end"\nsteps = [ { toy_value = { amount = '
                                '{ half = "engineering", round = "up" } } } ]\n')
    assert (err.entry, err.field) == ("obstacle.t", "steps[0].amount"), str(err)
    load_ruleset(overlay(tmp_path, '[obstacle.t]\nwhen = "ship.overlaps_obstacle"\n'
                                   'steps = [ { toy_value = { amount = "engineering" } } ]\n'))


def test_ship_reads_accepted_with_ship_or_defender(tmp_path):
    load_ruleset(overlay(tmp_path, """
[obstacle.t]
when = "ship.overlaps_obstacle"
if = { speed = 1 }
steps = [ { deal_damage_card = { faceup = true, count = 1 } } ]
[defense_token.t]
when = "attack.spend_defense_tokens"
if = { has_token = "brace" }
steps = [ { discard_damage_card = {} } ]
"""))


# ---- who attacks whom ----

@pytest.mark.parametrize(("moment", "condition", "good"), [
    ("attack.before_roll", '{ attacker_is = "squadron" }', True),
    ("attack.before_roll", '{ not = { defender_is = "ship" } }', True),
    ("attack.before_roll", '{ defender_is = "squadrons" }', False),
    ("maneuver.executed", '{ defender_is = "ship" }', False),  # nobody attacks there
    ("maneuver.executed", '{ attacker_is = "ship" }', False),
])
def test_attacker_is_and_defender_is_are_checked_at_load(tmp_path, moment, condition, good):
    rules = f'[damage_card.t]\nwhen = "{moment}"\nif = {condition}\nsteps = []\n'
    if good:
        load_ruleset(overlay(tmp_path, rules))
    else:
        err = rules_error(tmp_path, rules)
        assert err.entry == "damage_card.t" and err.field.startswith("if"), str(err)


# ---- python entries are not supported yet ----

def test_python_entry_rejected(tmp_path):
    err = rules_error(tmp_path, '[obstacle.t]\nwhen = "round.end"\npython = "m:f"\nsummary = "s"\n')
    assert (err.entry, err.field) == ("obstacle.t", "python")
    assert "not supported yet" in err.message
