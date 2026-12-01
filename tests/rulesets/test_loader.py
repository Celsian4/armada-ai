from pathlib import Path

import pytest

from armada.rulesets.loader import RulesetError, load_raw_ruleset, merge


def make(root: Path, rid: str, manifest: str, **files: str) -> Path:
    folder = root / rid
    folder.mkdir(parents=True, exist_ok=True)
    (folder / "ruleset.toml").write_text(f'id = "{rid}"\n{manifest}')
    for name, text in files.items():
        (folder / name.replace("__", "/")).parent.mkdir(parents=True, exist_ok=True)
        (folder / name.replace("__", "/")).write_text(text)
    return folder


def base(root: Path) -> Path:
    return make(
        root,
        "base",
        'data = ["data.toml"]\nrules = ["rules.toml"]\nflow = ["attack.a", "attack.c"]\n',
        **{
            "data.toml": "[ship.x]\npoints = 85\nhull = 8\nfaces = [1, 2]\n",
            "rules.toml": "[defense_token.scatter]\nkind = 1\n[defense_token.brace]\nkind = 2\n",
        },
    )


def test_builtin_by_id(tmp_path):
    base(tmp_path)
    raw = load_raw_ruleset("base", search=[tmp_path])
    assert raw.id == "base"
    assert raw.chain == ("base",)
    assert raw.data["ship"]["x"]["hull"] == 8
    assert raw.flow == ("attack.a", "attack.c")


def test_folder_path(tmp_path):
    folder = base(tmp_path)
    assert load_raw_ruleset(folder).id == "base"


def test_overlay_changes_one_field(tmp_path):
    base(tmp_path)
    make(tmp_path, "o", 'extends = "base"\ndata = ["d.toml"]\n', **{"d.toml": "[ship.x]\npoints = 90\n"})
    raw = load_raw_ruleset(tmp_path / "o", search=[tmp_path])
    assert raw.data["ship"]["x"]["points"] == 90
    assert raw.data["ship"]["x"]["hull"] == 8


def test_arrays_replace(tmp_path):
    base(tmp_path)
    make(tmp_path, "o", 'extends = "base"\ndata = ["d.toml"]\n', **{"d.toml": "[ship.x]\nfaces = [1]\n"})
    assert load_raw_ruleset(tmp_path / "o", search=[tmp_path]).data["ship"]["x"]["faces"] == [1]


def test_remove(tmp_path):
    base(tmp_path)
    make(tmp_path, "o", 'extends = "base"\nremove = ["defense_token.scatter"]\n')
    raw = load_raw_ruleset(tmp_path / "o", search=[tmp_path])
    assert "scatter" not in raw.rules["defense_token"]
    assert "brace" in raw.rules["defense_token"]


def test_remove_unknown_entry_rejected(tmp_path):
    base(tmp_path)
    make(tmp_path, "o", 'extends = "base"\nremove = ["defense_token.nope"]\n')
    with pytest.raises(RulesetError) as e:
        load_raw_ruleset(tmp_path / "o", search=[tmp_path])
    assert e.value.field == "remove"
    assert "defense_token.nope" in str(e.value)


def test_flow_replace_and_add(tmp_path):
    base(tmp_path)
    make(
        tmp_path,
        "o",
        'extends = "base"\nflow_add = ["x.y"]\n[flow_replace]\n"attack.a" = "attack.b"\n',
    )
    raw = load_raw_ruleset(tmp_path / "o", search=[tmp_path])
    assert raw.flow == ("attack.b", "attack.c", "x.y")


def test_chain_of_two_overlays(tmp_path):
    make(tmp_path, "a", "")
    make(tmp_path, "b", 'extends = "a"\n')
    c = make(tmp_path, "c", 'extends = "b"\n')
    assert load_raw_ruleset(c, search=[tmp_path]).chain == ("a", "b", "c")


def test_cycle_rejected(tmp_path):
    a = make(tmp_path, "a", 'extends = "b"\n')
    make(tmp_path, "b", 'extends = "a"\n')
    with pytest.raises(RulesetError):
        load_raw_ruleset(a, search=[tmp_path])


def test_missing_extends_rejected(tmp_path):
    a = make(tmp_path, "a", 'extends = "ghost"\n')
    with pytest.raises(RulesetError) as e:
        load_raw_ruleset(a, search=[tmp_path])
    assert e.value.field == "extends"


def test_python_dir_needs_permission(tmp_path):
    folder = make(tmp_path, "p", "", **{"python__hook.py": "x = 1\n"})
    with pytest.raises(RulesetError):
        load_raw_ruleset(folder)
    raw = load_raw_ruleset(folder, allow_python=True)
    assert raw.python_dirs == (folder / "python",)


def test_bad_toml_names_file(tmp_path):
    folder = make(tmp_path, "t", 'data = ["bad.toml"]\n', **{"bad.toml": "[ship\nx = \n"})
    with pytest.raises(RulesetError) as e:
        load_raw_ruleset(folder)
    assert e.value.file.endswith("bad.toml")
    assert "bad.toml" in str(e.value)


def test_unknown_manifest_key(tmp_path):
    folder = make(tmp_path, "t", "bogus = 1\n")
    with pytest.raises(RulesetError) as e:
        load_raw_ruleset(folder)
    assert e.value.field == "bogus"


def test_hash_changes_with_content(tmp_path):
    folder = base(tmp_path)
    h1 = load_raw_ruleset(folder).content_hash
    assert load_raw_ruleset(folder).content_hash == h1
    (folder / "data.toml").write_text("[ship.x]\npoints = 86\nhull = 8\nfaces = [1, 2]\n")
    assert load_raw_ruleset(folder).content_hash != h1


def test_merge_does_not_mutate():
    a = {"t": {"x": 1}}
    out = merge(a, {"t": {"y": 2}})
    assert out == {"t": {"x": 1, "y": 2}}
    assert a == {"t": {"x": 1}}


def test_sources_name_the_defining_file(tmp_path):
    folder = base(tmp_path)
    o = make(tmp_path, "o", 'extends = "base"\nrules = ["more.toml"]\nremove = ["defense_token.scatter"]\n',
             **{"more.toml": "[defense_token.brace]\nkind = 3\n[obstacle.debris]\nkind = 4\n"})
    raw = load_raw_ruleset(o, search=[tmp_path])
    assert raw.sources == {
        "defense_token.brace": str((o / "more.toml").resolve()),
        "obstacle.debris": str((o / "more.toml").resolve()),
    }
    assert load_raw_ruleset(folder).sources == {
        "defense_token.brace": str((folder / "rules.toml").resolve()),
        "defense_token.scatter": str((folder / "rules.toml").resolve()),
    }
