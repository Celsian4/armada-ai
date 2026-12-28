import json
from pathlib import Path

import pytest

from armada.rules import compiler, registry
from armada.rules.compiler import BlockCall, CompiledRuleset, EntryTemplate, Table, compile_ruleset, load_ruleset
from armada.rules.registry import ParamType
from armada.rulesets.loader import RulesetError, list_features, load_raw_ruleset

SPEC_EXAMPLES = """
[defense_token.brace]
when  = "attack.spend_defense_tokens"
steps = [ { at = "attack.damage_totaled", do = [ { halve_damage = { round = "up" } } ] } ]

[defense_token.redirect]
when  = "attack.spend_defense_tokens"
steps = [ { choose = "adjacent_hull_zone", who = "defender", save_as = "zone" },
          { at = "attack.apply_damage", do = [ { redirect_damage = { to = "zone" } } ] } ]

[obstacle.debris]
when  = "ship.overlaps_obstacle"
steps = [ { choose = "hull_zone", who = "owner", save_as = "zone" },
          { suffer_damage = { zone = "zone", amount = 2 } } ]

[command.repair]
when  = "activation.after_reveal"
dial  = [ { gain_points = { pool = "repair", amount = "engineering" } } ]
token = [ { gain_points = { pool = "repair", amount = { half = "engineering", round = "up" } } } ]
then  = [ { spend_points = { pool = "repair", menu = [
            { cost = 1, do = "move_shield" },
            { cost = 2, do = "recover_shield" },
            { cost = 3, do = "discard_damage_card" } ] } } ]
"""


@pytest.fixture
def toy_blocks(scratch_registry):
    """Toy versions of the spec 12.4 blocks, so these tests pin the compiler, not the real blocks' schemas.

    The real blocks (armada.rules.blocks) may already be registered; the scratch registry drops them here
    and restores them when the test ends.
    """
    registry.BLOCKS.clear()

    def reg(name, params, needs=()):
        registry.block(name, params, frozenset(needs))(type(name, (), {}))

    reg("halve_damage", {"round": ParamType.STR})
    reg("redirect_damage", {"to": ParamType.NAME}, ["defender"])
    reg("suffer_damage", {"zone": ParamType.NAME, "amount": ParamType.VALUE}, ["ship"])
    reg("gain_points", {"pool": ParamType.STR, "amount": ParamType.VALUE}, ["ship"])
    reg("spend_points", {"pool": ParamType.STR, "menu": ParamType.MENU}, ["ship"])
    reg("add_dice", {"count": ParamType.INT, "color": ParamType.STR})
    reg("toy_when", {"check": ParamType.CONDITION})
    for name in ("move_shield", "recover_shield", "discard_damage_card"):
        reg(name, {}, ["ship"])
    # Toy entry kinds, choose targets and limits too (damage_card stands for a kind with standing entries).
    for table in (registry.ENTRY_KINDS, registry.CHOICES, registry.LIMITS):
        table.clear()
    for kind in ("defense_token", "command", "obstacle", "damage_card"):
        registry.entry_kind(kind)
    registry.choice("hull_zone")(lambda g, ctx, env: ())
    registry.choice("adjacent_hull_zone", frozenset({"defending_zone"}))(lambda g, ctx, env: ())
    registry.limit("once_per_attack")
    compiler.clear_cache()
    yield registry


def raw_with(tmp_path: Path, rules: str, flow: str = "[]"):
    """An overlay of the base ruleset whose only rule entries are ``rules`` (the base's own are removed)."""
    folder = tmp_path / "t"
    folder.mkdir(exist_ok=True)
    base = load_raw_ruleset("amg-1.6.0").rules
    remove = json.dumps([f"{kind}.{name}" for kind in sorted(base) for name in sorted(base[kind])])
    (folder / "ruleset.toml").write_text(
        f'id = "t"\nextends = "amg-1.6.0"\nrules = ["r.toml"]\nflow = {flow}\nremove = {remove}\n')
    (folder / "r.toml").write_text(rules)
    return load_raw_ruleset(folder)


def rules_file(tmp_path: Path) -> str:
    return str((tmp_path / "t" / "r.toml").resolve())


def compile_error(tmp_path, rules: str) -> RulesetError:
    with pytest.raises(RulesetError) as e:
        compile_ruleset(raw_with(tmp_path, rules))
    assert e.value.file == rules_file(tmp_path)
    return e.value


# ---- valid entries ----

def test_valid_entry_compiles_to_expected_template(toy_blocks, tmp_path):
    out = compile_ruleset(raw_with(tmp_path, SPEC_EXAMPLES))
    debris = out.entries["obstacle.debris"]
    assert debris == EntryTemplate(
        id="obstacle.debris", kind="obstacle", when="ship.overlaps_obstacle", condition=None, optional=False,
        cost=(), dial=(), token=(), then=(), limit=None, python=None, summary=None, standing=None,
        steps=(
            BlockCall("choose", Table((("choose", "hull_zone"), ("save_as", "zone"), ("who", "owner")))),
            BlockCall("suffer_damage", Table((("amount", 2), ("zone", "zone")))),
        ),
    )
    assert hash(debris) == hash(out.entries["obstacle.debris"])
    assert list(out.entries) == ["command.repair", "defense_token.brace", "defense_token.redirect", "obstacle.debris"]


def test_spec_examples_compile_with_default_optional(toy_blocks, tmp_path):
    out = compile_ruleset(raw_with(tmp_path, SPEC_EXAMPLES))
    assert out.entries["defense_token.brace"].optional is True
    assert out.entries["defense_token.redirect"].optional is True
    # A command resolves through use_command, which offers not now itself: the window never asks again.
    assert out.entries["command.repair"].optional is False
    brace = out.entries["defense_token.brace"]
    (at,) = brace.steps
    assert at.name == "at"
    assert at.args.get("at") == "attack.damage_totaled"
    assert at.args.get("do") == (BlockCall("halve_damage", Table((("round", "up"),))),)
    repair = out.entries["command.repair"]
    assert repair.token[0].args.get("amount") == Table((("half", "engineering"), ("round", "up")))
    menu = repair.then[0].args.get("menu")
    assert menu[0] == Table((("cost", 1), ("do", (BlockCall("move_shield", Table()),))))
    for t in out.entries.values():
        hash(t)


def test_optional_override_and_other_kinds_default_false(toy_blocks, tmp_path):
    rules = """
[obstacle.debris]
when = "ship.overlaps_obstacle"
optional = true
steps = []
[defense_token.brace]
when = "attack.spend_defense_tokens"
optional = false
steps = []
[damage_card.toy]
when = "activation.start"
steps = []
"""
    out = compile_ruleset(raw_with(tmp_path, rules))
    assert out.entries["obstacle.debris"].optional is True
    assert out.entries["defense_token.brace"].optional is False
    assert out.entries["damage_card.toy"].optional is False


def test_compiled_entries_are_read_only(toy_blocks, tmp_path):
    out = compile_ruleset(raw_with(tmp_path, SPEC_EXAMPLES))
    with pytest.raises(TypeError):
        out.entries["obstacle.extra"] = out.entries["obstacle.debris"]
    with pytest.raises(TypeError):
        del out.entries["obstacle.debris"]


def test_scalar_binds_single_param(toy_blocks, tmp_path):
    rules = '[defense_token.t]\nwhen = "attack.damage_totaled"\nsteps = [ { halve_damage = "up" } ]\n'
    out = compile_ruleset(raw_with(tmp_path, rules))
    assert out.entries["defense_token.t"].steps == (BlockCall("halve_damage", Table((("round", "up"),))),)


def test_if_control_block_and_entry_condition(toy_blocks, tmp_path):
    rules = """
[defense_token.t]
when = "attack.spend_defense_tokens"
if = { range = ["close", "medium"] }
steps = [ { if = { not = { speed = 0 } }, then = [ { halve_damage = "up" } ], else = [] },
          { toy_when = { check = { attacker_size = "larger" } } } ]
limit = "once_per_attack"
"""
    t = compile_ruleset(raw_with(tmp_path, rules)).entries["defense_token.t"]
    assert t.condition == Table((("range", ("close", "medium")),))
    assert t.limit == "once_per_attack"
    assert t.steps[0].name == "if"
    assert t.steps[0].args.get("then") == (BlockCall("halve_damage", Table((("round", "up"),))),)


def test_at_resolves_names_against_later_moment(toy_blocks, tmp_path):
    rules = """
[defense_token.t]
when = "attack.declared"
steps = [ { at = "attack.apply_damage", do = [ { redirect_damage = { to = "defending_zone" } } ] } ]
"""
    compile_ruleset(raw_with(tmp_path, rules))


def test_when_list_entry(toy_blocks, tmp_path):
    rules = """
[obstacle.t]
when = [ "ship.overlaps_obstacle", "ship.overlaps_ship" ]
steps = [ { move_shield = {} } ]
"""
    t = compile_ruleset(raw_with(tmp_path, rules)).entries["obstacle.t"]
    assert t.when == ("ship.overlaps_obstacle", "ship.overlaps_ship") and t.moments == t.when
    assert compile_ruleset(raw_with(tmp_path, SPEC_EXAMPLES)).entries["obstacle.debris"].moments == (
        "ship.overlaps_obstacle",)


def test_standing_entry(toy_blocks, tmp_path):
    rules = """
[damage_card.t]
standing = { cannot = "ready_defense_tokens" }
"""
    out = compile_ruleset(raw_with(tmp_path, rules))
    assert out.entries["damage_card.t"].standing == (Table((("cannot", "ready_defense_tokens"),)),)
    assert out.entries["damage_card.t"].when is None


# ---- errors: file, entry, field ----

@pytest.mark.parametrize(("rules", "entry", "field"), [
    ('[defense_token.t]\nwhen = "attack.end"\nbogus = 1\n', "defense_token.t", "bogus"),
    ('[defense_token.t]\nwhen = "attack.end"\ndial = []\n', "defense_token.t", "dial"),
    ('[defense_token.t]\nwhen = "attack.nope"\nsteps = []\n', "defense_token.t", "when"),
    ('[defense_token.t]\nsteps = []\n', "defense_token.t", "when"),
    ('[defense_token]\nt = 1\n', "defense_token.t", None),
    ('[defense_token.t]\nwhen = "attack.end"\noptional = "yes"\n', "defense_token.t", "optional"),
    ('[defense_token.t]\nwhen = "attack.end"\nlimit = 1\n', "defense_token.t", "limit"),
    ('[defense_token.t]\nwhen = "attack.end"\nsteps = { halve_damage = "up" }\n', "defense_token.t", "steps"),
    # blocks
    ('[obstacle.t]\nwhen = "ship.overlaps_obstacle"\nsteps = [ { halve_damage = "up" }, { nope = 1 } ]\n',
     "obstacle.t", "steps[1]"),
    ('[obstacle.t]\nwhen = "ship.overlaps_obstacle"\nsteps = [ "halve_damage" ]\n', "obstacle.t", "steps[0]"),
    ('[obstacle.t]\nwhen = "ship.overlaps_obstacle"\nsteps = [ { halve_damage = "up", add_dice = 1 } ]\n',
     "obstacle.t", "steps[0]"),
    ('[obstacle.t]\nwhen = "ship.overlaps_obstacle"\nsteps = [ { suffer_damage = { zone = "zone", amount = 2 } } ]\n',
     "obstacle.t", "steps[0].zone"),
    ('[obstacle.t]\nwhen = "ship.overlaps_obstacle"\nsteps = [ { suffer_damage = 2 } ]\n', "obstacle.t", "steps[0]"),
    ('[obstacle.t]\nwhen = "ship.overlaps_obstacle"\nsteps = [ { suffer_damage = { zone = "ship" } } ]\n',
     "obstacle.t", "steps[0].amount"),
    ('[obstacle.t]\nwhen = "ship.overlaps_obstacle"\nsteps = [ { halve_damage = { round = "up", x = 1 } } ]\n',
     "obstacle.t", "steps[0].x"),
    ('[obstacle.t]\nwhen = "ship.overlaps_obstacle"\nsteps = [ { add_dice = { count = "two", color = "red" } } ]\n',
     "obstacle.t", "steps[0].count"),
    ('[obstacle.t]\nwhen = "ship.overlaps_obstacle"\nsteps = [ { add_dice = { count = 1, color = 2 } } ]\n',
     "obstacle.t", "steps[0].color"),
    ('[obstacle.t]\nwhen = "ship.overlaps_obstacle"\nsteps = [ { suffer_damage = { zone = "ship", amount = "bogus" } } ]\n',
     "obstacle.t", "steps[0].amount"),
    ('[obstacle.t]\nwhen = "ship.overlaps_obstacle"\nsteps = [ { suffer_damage = { zone = "ship", amount = { half = 3 } } } ]\n',
     "obstacle.t", "steps[0].amount"),
    ('[obstacle.t]\nwhen = "ship.overlaps_obstacle"\nsteps = [ { toy_when = { check = { nope = 1 } } } ]\n',
     "obstacle.t", "steps[0].check"),
    ('[obstacle.t]\nwhen = "ship.overlaps_obstacle"\nsteps = [ { redirect_damage = "ship" } ]\n',
     "obstacle.t", "steps[0]"),  # needs defender
    # conditions
    ('[defense_token.t]\nwhen = "attack.end"\nif = { nope = 1 }\n', "defense_token.t", "if"),
    ('[defense_token.t]\nwhen = "attack.end"\nif = { range = "far" }\n', "defense_token.t", "if"),
    ('[command.t]\nwhen = "activation.start"\nif = { range = "long" }\n', "command.t", "if"),
    ('[command.t]\nwhen = "activation.start"\nif = { all = [ { speed = 1 }, { nope = 1 } ] }\n',
     "command.t", "if.all[1]"),
    # control blocks
    ('[obstacle.t]\nwhen = "ship.overlaps_obstacle"\nsteps = [ { if = { nope = 1 }, then = [] } ]\n',
     "obstacle.t", "steps[0].if"),
    ('[obstacle.t]\nwhen = "ship.overlaps_obstacle"\nsteps = [ { if = { speed = 1 }, then = [ { nope = 1 } ] } ]\n',
     "obstacle.t", "steps[0].then[0]"),
    ('[obstacle.t]\nwhen = "ship.overlaps_obstacle"\nsteps = [ { if = { speed = 1 }, then = [], else = [ { nope = 1 } ] } ]\n',
     "obstacle.t", "steps[0].else[0]"),
    ('[obstacle.t]\nwhen = "ship.overlaps_obstacle"\nsteps = [ { if = { speed = 1 } } ]\n', "obstacle.t", "steps[0].then"),
    ('[obstacle.t]\nwhen = "ship.overlaps_obstacle"\nsteps = [ { choose = "hull_zone", who = "owner" } ]\n',
     "obstacle.t", "steps[0].save_as"),
    ('[obstacle.t]\nwhen = "ship.overlaps_obstacle"\nsteps = [ { choose = "hull_zone", who = "defender", save_as = "z" } ]\n',
     "obstacle.t", "steps[0].who"),
    ('[obstacle.t]\nwhen = "ship.overlaps_obstacle"\nsteps = [ { choose = "hull_zone", who = [1], save_as = "z" } ]\n',
     "obstacle.t", "steps[0].who"),
    ('[obstacle.t]\nwhen = "ship.overlaps_obstacle"\nsteps = [ { choose = "hull_zone", who = "owner", save_as = "ship" } ]\n',
     "obstacle.t", "steps[0].save_as"),
    ('[obstacle.t]\nwhen = "ship.overlaps_obstacle"\nsteps = [ { choose = "hull_zone", who = "owner", save_as = "z", x = 1 } ]\n',
     "obstacle.t", "steps[0].x"),
    ('[obstacle.t]\nwhen = "ship.overlaps_obstacle"\nsteps = [ { at = "attack.nope", do = [] } ]\n', "obstacle.t", "steps[0].at"),
    ('[defense_token.t]\nwhen = "attack.declared"\nsteps = [ { at = "attack.apply_damage", do = [ { redirect_damage = "obstacle" } ] } ]\n',
     "defense_token.t", "steps[0].do[0].to"),
    ('[obstacle.t]\nwhen = "ship.overlaps_obstacle"\nsteps = [ { if = { speed = 1 }, then = [ { choose = "hull_zone", who = "owner", save_as = "z" } ] }, { suffer_damage = { zone = "z", amount = 1 } } ]\n',
     "obstacle.t", "steps[1].zone"),  # names bound inside a branch do not leak
    # commands
    ('[command.t]\nwhen = "activation.after_reveal"\nthen = [ { spend_points = { pool = "repair", menu = [ { cost = 1, do = "move_shield" }, { cost = 2, do = "move_shield" }, { cost = 3, do = "nope" } ] } } ]\n',
     "command.t", "then[0].menu[2].do"),
    ('[command.t]\nwhen = "activation.after_reveal"\nthen = [ { spend_points = { pool = "repair", menu = [ { cost = "one", do = "move_shield" } ] } } ]\n',
     "command.t", "then[0].menu[0].cost"),
    ('[command.t]\nwhen = "activation.after_reveal"\ndial = [ { gain_points = { pool = "repair", amount = "nope" } } ]\n',
     "command.t", "dial[0].amount"),
    # python entries are not supported yet, whatever their shape
    ('[command.t]\nwhen = "activation.after_reveal"\npython = "m:f"\nsummary = "s"\n', "command.t", "python"),
    ('[obstacle.t]\nwhen = "ship.overlaps_obstacle"\npython = "not a ref"\n', "obstacle.t", "python"),
    ('[obstacle.t]\nwhen = "ship.overlaps_obstacle"\nsteps = [ { choose = "hull_zone", who = "owner", save_as = "z", optional = "yes" } ]\n',
     "obstacle.t", "steps[0].optional"),
    # entry kinds, choose targets and limits are registered names; a command takes dial, token and then only
    ('[defence_token.t]\nwhen = "attack.end"\n', "defence_token.t", None),
    ('[obstacle.t]\nwhen = "ship.overlaps_obstacle"\nsteps = [ { choose = "hul_zone", who = "owner", save_as = "z" } ]\n',
     "obstacle.t", "steps[0].choose"),
    ('[obstacle.t]\nwhen = "ship.overlaps_obstacle"\nsteps = [ { choose = "adjacent_hull_zone", who = "owner", save_as = "z" } ]\n',
     "obstacle.t", "steps[0].choose"),
    ('[defense_token.t]\nwhen = "attack.end"\nlimit = "once_per_atack"\n', "defense_token.t", "limit"),
    ('[command.t]\nwhen = "activation.after_reveal"\nsteps = []\n', "command.t", "steps"),
    ('[command.t]\nwhen = "activation.after_reveal"\ncost = []\n', "command.t", "cost"),
    # at defers within an attack: from an attack moment, to an attack moment
    ('[defense_token.t]\nwhen = "attack.declared"\nsteps = [ { at = "round.end", do = [] } ]\n', "defense_token.t", "steps[0].at"),
    ('[command.t]\nwhen = "activation.after_reveal"\nthen = [ { at = "attack.end", do = [] } ]\n', "command.t", "then[0].at"),
    ('[damage_card.t]\nstanding = "cannot"\n', "damage_card.t", "standing"),
    # when: a moment or a non-empty list of distinct moments; the steps read only names every one of them binds
    ('[obstacle.t]\nwhen = []\n', "obstacle.t", "when"),
    ('[obstacle.t]\nwhen = [ "ship.overlaps_obstacle", "ship.nope" ]\n', "obstacle.t", "when"),
    ('[obstacle.t]\nwhen = [ "ship.overlaps_obstacle", "ship.overlaps_obstacle" ]\n', "obstacle.t", "when"),
    ('[obstacle.t]\nwhen = 1\n', "obstacle.t", "when"),
    ('[obstacle.t]\nwhen = [ "ship.overlaps_obstacle", "ship.overlaps_ship" ]\nsteps = [ { redirect_damage = "obstacle" } ]\n',
     "obstacle.t", "steps[0]"),
    ('[obstacle.t]\nwhen = [ "ship.overlaps_obstacle", "ship.overlaps_ship" ]\nsteps = [ { suffer_damage = { zone = "obstacle", amount = 1 } } ]\n',
     "obstacle.t", "steps[0].zone"),
])
def test_errors_name_file_entry_field(toy_blocks, tmp_path, rules, entry, field):
    err = compile_error(tmp_path, rules)
    assert (err.entry, err.field) == (entry, field), str(err)


# ---- flow, base ruleset, cache ----

def test_unregistered_flow_name(toy_blocks, tmp_path):
    with pytest.raises(RulesetError) as e:
        compile_ruleset(raw_with(tmp_path, "", flow='["round.nope"]'))
    assert (e.value.entry, e.value.field) == ("round.nope", "flow")


def test_base_ruleset_compiles(scratch_registry):
    raw = load_raw_ruleset("amg-1.6.0")
    for name in raw.flow:  # a deterministic stub for every module, real or not (restored afterwards)
        registry.FLOW_MODULES.pop(name, None)
        registry.flow_module(name)(lambda ctx, name=name: registry.FlowModule(name))
    compiler.clear_cache()
    out = load_ruleset("amg-1.6.0")
    assert isinstance(out, CompiledRuleset)
    assert out.flow == raw.flow
    assert out.raw.content_hash == raw.content_hash
    assert out.rules.rounds > 0 and out.dice.dice and out.deck.cards and out.scoring.tie_winner
    assert load_ruleset("amg-1.6.0") is out  # cached by content hash
    compiler.clear_cache()
    assert load_ruleset("amg-1.6.0") is not out


def test_cache_keeps_overlay_identity(scratch_registry, tmp_path):
    raw = load_raw_ruleset("amg-1.6.0")
    for name in raw.flow:  # a deterministic stub for every module, real or not (restored afterwards)
        registry.FLOW_MODULES.pop(name, None)
        registry.flow_module(name)(lambda ctx, name=name: registry.FlowModule(name))
    a = load_ruleset("amg-1.6.0")
    folder = tmp_path / "scen"
    folder.mkdir()
    (folder / "ruleset.toml").write_text('id = "scen"\nextends = "amg-1.6.0"\n')
    b = load_ruleset(folder)
    assert b is not a
    assert b.raw.id == "scen"
    assert b.raw.chain == ("amg-1.6.0", "scen")
    assert load_ruleset(folder) is b


def test_builtins_registered_without_engine_setup():
    """Importing the built-in blocks and flow modules registers every built-in entry kind (damage cards too), so
    compiling the base ruleset never depends on whether engine setup was imported first."""
    import subprocess
    import sys
    code = ("import sys, armada.rules.blocks, armada.rules.flow\n"
            "assert 'armada.engine.setup' not in sys.modules\n"
            "from armada.rules.compiler import load_ruleset\n"
            "load_ruleset('amg-1.6.0')\n")
    out = subprocess.run([sys.executable, "-c", code], capture_output=True, text=True,
                         cwd=Path(__file__).resolve().parents[2])
    assert out.returncode == 0, out.stderr


# ---- standing parameter values: each is checked against its source (range bands, die icons) ----

@pytest.mark.parametrize(("standing", "field"), [
    ('{ cannot = "more_ship_attacks_per_round", max = "1" }', "standing.max"),
    ('{ cannot = "more_ship_attacks_per_round", max = true }', "standing.max"),
    ('{ cannot = "attack_at_range", range = "longg" }', "standing.range"),
    ('{ cannot = "attack_at_range", range = 3 }', "standing.range"),
    ('[ { cannot = "target_obstructed" }, { cannot = "spend_icon", icon = "acuracy" } ]', "standing[1].icon"),
    ('{ cannot = "spend_icon", icon = 1 }', "standing.icon"),
])
def test_standing_parameter_values_are_checked(toy_blocks, tmp_path, standing, field):
    err = compile_error(tmp_path, f"[damage_card.t]\nstanding = {standing}\n")
    assert (err.entry, err.field) == ("damage_card.t", field), str(err)


def test_standing_parameter_values_from_their_sources_compile(toy_blocks, tmp_path):
    from armada.rules.conditions import RANGE_BANDS
    from armada.rulesets.data import ICON_NAMES

    rules = "".join(
        f'[damage_card.r{i}]\nstanding = {{ cannot = "attack_at_range", range = "{band}" }}\n'
        for i, band in enumerate(RANGE_BANDS)) + "".join(
        f'[damage_card.i{i}]\nstanding = {{ cannot = "spend_icon", icon = "{icon}" }}\n'
        for i, icon in enumerate(ICON_NAMES)) + (
        '[damage_card.m]\nstanding = { cannot = "more_ship_attacks_per_round", max = 2 }\n')
    out = compile_ruleset(raw_with(tmp_path, rules))
    assert len(out.entries) == len(RANGE_BANDS) + len(ICON_NAMES) + 1


# ---- every entry as it was ----

@pytest.mark.parametrize("ref", ["amg-1.6.0", "tournament-2025"])
def test_every_entry_from_before_the_keywords_compiles_to_what_it_did(ref):
    """``compiled_entries.json`` holds the ``repr`` of each compiled entry, every feature on, as made at d94fdf3, before
    entry kinds had names of their own and ``add_dice`` took a value, with the later field ``order`` written in at 0:
    they state none. An entry added later is not in it."""
    stored = json.loads((Path(__file__).parent / "compiled_entries.json").read_text())
    entries = load_ruleset(ref, features={f.name: True for f in list_features(ref)}).entries
    assert {i: repr(entries[i]) for i in stored} == stored


@pytest.mark.parametrize("order, wanted", [("", 0), ("order = 2\n", 2), ("order = -1\n", -1)])
def test_an_entry_may_say_its_order(toy_blocks, tmp_path, order, wanted):
    rules = f'[damage_card.t]\nwhen = "attack.end"\n{order}'
    assert compile_ruleset(raw_with(tmp_path, rules)).entries["damage_card.t"].order == wanted


@pytest.mark.parametrize("order", ["true", '"first"', "1.5"])
def test_an_order_is_a_whole_number(toy_blocks, tmp_path, order):
    with pytest.raises(RulesetError) as e:
        compile_ruleset(raw_with(tmp_path, f'[damage_card.t]\nwhen = "attack.end"\norder = {order}\n'))
    assert (e.value.entry, e.value.field) == ("damage_card.t", "order")


# ---- the names an entry kind binds itself ----

@pytest.fixture
def toy_kind(toy_blocks):
    """A kind ``toy`` whose entries know the names ``own`` and ``x``."""
    toy_blocks.entry_kind("toy", ("own", "x"))
    toy_blocks.block("toy_reads", {"n": ParamType.VALUE, "who": ParamType.NAME}, frozenset({"own"}))(type("R", (), {}))
    toy_blocks.permission("toy_may")
    toy_blocks.permission("toy_may_count", "count", "distance")
    return toy_blocks


def test_a_kinds_own_names_are_known_in_every_part_of_its_entries(toy_kind, tmp_path):
    reads = '{ toy_reads = { n = "x", who = "own" } }'
    out = compile_ruleset(raw_with(tmp_path, (
        f'[toy.t]\nwhen = "attack.spend_defense_tokens"\nif = {{ own_is = "defender" }}\ncost = [ {reads} ]\n'
        f'steps = [ {reads}, {{ if = {{ own_is = "attacker" }}, then = [ {reads} ] }},\n'
        f'          {{ at = "attack.end", do = [ {reads} ] }} ]\n'
        f'[toy.no_moment_names]\nwhen = "squadron_phase.end"\nsteps = [ {reads} ]\n')))
    call = BlockCall("toy_reads", Table((("n", "x"), ("who", "own"))))
    assert out.entries["toy.t"].cost == out.entries["toy.no_moment_names"].steps == (call,)
    assert out.entries["toy.t"].steps[2].args.get("do") == (call,)


def test_standing_rules_that_allow_and_grant(toy_kind, tmp_path):
    out = compile_ruleset(raw_with(tmp_path, (
        '[toy.t]\nstanding = [ { may = "toy_may" }, { may = "toy_may_count", count = "x", distance = 3 },\n'
        '  { grant = { keyword = "dodge", value = "x", to = "own", max = 3 } },\n'
        '  { grant = { keyword = "grit", value = 1, to = "friends_at_distance_1" } } ]\n')))
    may, counted, own, friends = out.entries["toy.t"].standing
    assert (may.get("may"), counted.get("count"), counted.get("distance")) == ("toy_may", "x", 3)
    assert own.get("grant") == Table((("keyword", "dodge"), ("max", 3), ("to", "own"), ("value", "x")))
    assert friends.get("grant").get("to") == "friends_at_distance_1"


@pytest.mark.parametrize("rules, entry, field", [
    ('[obstacle.t]\nwhen = "attack.end"\nsteps = [ { toy_reads = { n = 1, who = "attacker" } } ]\n',
     "obstacle.t", "steps[0]"),
    ('[obstacle.t]\nwhen = "ship.overlaps_obstacle"\n'
     'steps = [ { suffer_damage = { zone = "obstacle", amount = "x" } } ]\n',
     "obstacle.t", "steps[0].amount"),
    ('[toy.t]\nwhen = "squadron_phase.end"\nif = { own_is = "attacker" }\n', "toy.t", "if"),
    ('[toy.t]\nwhen = "attack.end"\nif = { own_is = "ship" }\n', "toy.t", "if"),
    ('[toy.t]\nwhen = "attack.end"\nsteps = [ { choose = "hull_zone", who = "own", save_as = "x" } ]\n',
     "toy.t", "steps[0].save_as"),
    ('[toy.t]\nstanding = { may = "toy_may", cannot = "resolve_critical" }\n', "toy.t", "standing"),
    ('[toy.t]\nstanding = { may = "resolve_critical" }\n', "toy.t", "standing.may"),
    ('[toy.t]\nstanding = { cannot = "toy_may" }\n', "toy.t", "standing.cannot"),
    ('[toy.t]\nstanding = { may = "toy_may", max = 1 }\n', "toy.t", "standing.max"),
    ('[toy.t]\nstanding = { may = "toy_may_count", count = 1 }\n', "toy.t", "standing.distance"),
    ('[toy.t]\nstanding = { may = "toy_may_count", count = "y", distance = 3 }\n', "toy.t", "standing.count"),
    ('[toy.t]\nstanding = { may = "toy_may_count", count = 1, distance = 0 }\n', "toy.t", "standing.distance"),
    ('[obstacle.t]\nstanding = { may = "toy_may_count", count = "x", distance = 3 }\n', "obstacle.t", "standing.count"),
    ('[obstacle.t]\nstanding = { grant = { keyword = "grit", value = 1, to = "own" } }\n', "obstacle.t",
     "standing.grant"),
    ('[toy.t]\nstanding = { grant = { keyword = "stealth", value = 1, to = "own" } }\n', "toy.t",
     "standing.grant.keyword"),
    ('[toy.t]\nstanding = { grant = { keyword = "grit", value = 1, to = "enemies" } }\n', "toy.t", "standing.grant.to"),
    ('[toy.t]\nstanding = { grant = { keyword = "grit", value = "y", to = "own" } }\n', "toy.t",
     "standing.grant.value"),
    ('[toy.t]\nstanding = { grant = { keyword = "grit", to = "own" } }\n', "toy.t", "standing.grant.value"),
    ('[toy.t]\nstanding = { grant = { keyword = "grit", value = 1, to = "own", max = "3" } }\n', "toy.t",
     "standing.grant.max"),
    ('[toy.t]\nstanding = { grant = { keyword = "grit", value = 1, to = "own", least = 3 } }\n', "toy.t",
     "standing.grant.least"),
])
def test_errors_about_own_names_and_the_new_standing_rules(toy_kind, tmp_path, rules, entry, field):
    err = compile_error(tmp_path, rules)
    assert (err.entry, err.field) == (entry, field), str(err)
