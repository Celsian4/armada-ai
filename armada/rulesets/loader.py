"""Load a ruleset folder (manifest plus TOML files), resolving ``extends`` overlays.

A ruleset folder holds ``ruleset.toml`` (the manifest) and the TOML files it lists.
Built-in rulesets live in ``builtin/<id>/``. An overlay names its base with
``extends`` and changes only what it lists; tables merge recursively, scalars and
arrays replace.
"""

from __future__ import annotations

import copy
import hashlib
import json
import tomllib
from collections.abc import Sequence
from dataclasses import dataclass
from dataclasses import field as dc_field
from pathlib import Path

BUILTIN_DIR = Path(__file__).resolve().parent / "builtin"
MANIFEST_NAME = "ruleset.toml"
MANIFEST_KEYS = frozenset({"id", "title", "extends", "data", "rules", "flow", "remove", "flow_replace", "flow_add"})


class RulesetError(Exception):
    """A ruleset could not be loaded; names the file, entry and field at fault."""

    def __init__(self, message: str, *, file: str | None = None, entry: str | None = None, field: str | None = None):
        super().__init__(message)
        self.message = message
        self.file = file
        self.entry = entry
        self.field = field

    def __str__(self) -> str:
        return f"{self.message} (file={self.file}, entry={self.entry}, field={self.field})"


@dataclass(frozen=True)
class RawRuleset:
    id: str
    chain: tuple[str, ...]
    data: dict
    rules: dict
    flow: tuple[str, ...]
    python_dirs: tuple[Path, ...]  # always empty: a python/ folder fails to load until it is supported
    content_hash: str
    sources: dict[str, str] = dc_field(default_factory=dict)  # "kind.name" -> rules file (last layer) defining it
    ref: str = ""  # how to load this ruleset again: a builtin's id, otherwise the leaf folder's absolute path

    def __hash__(self) -> int:  # dict fields make the default hash fail
        return hash(self.content_hash)


def merge(base: dict, overlay: dict) -> dict:
    """Return ``base`` with ``overlay`` applied: tables merge recursively, anything else replaces."""
    out = copy.deepcopy(base)
    for key, value in overlay.items():
        if isinstance(value, dict) and isinstance(out.get(key), dict):
            out[key] = merge(out[key], value)
        else:
            out[key] = copy.deepcopy(value)
    return out


def _read_toml(path: Path) -> dict:
    try:
        with path.open("rb") as f:
            return tomllib.load(f)
    except tomllib.TOMLDecodeError as e:
        raise RulesetError(f"invalid TOML: {e}", file=str(path)) from e
    except OSError as e:
        raise RulesetError(f"cannot read file: {e}", file=str(path)) from e


def _is_str_list(value: object) -> bool:
    return isinstance(value, list) and all(isinstance(v, str) for v in value)


# Manifest key -> (check, what it must be). ``data`` and ``rules`` are checked where their files are listed.
_MANIFEST_TYPES = {
    "id": (lambda v: isinstance(v, str), "a string"),
    "title": (lambda v: isinstance(v, str), "a string"),
    "extends": (lambda v: isinstance(v, str), "a ruleset id (a string)"),
    "flow": (_is_str_list, "a list of flow module names"),
    "flow_add": (_is_str_list, "a list of flow module names"),
    "remove": (_is_str_list, 'a list of entry ids such as "defense_token.brace"'),
    "flow_replace": (lambda v: isinstance(v, dict) and all(isinstance(x, str) for x in v.values()),
                     'a table of flow module names, old = "new"'),
}


def _check_manifest(manifest: dict, manifest_path: Path) -> None:
    for key, value in manifest.items():
        if key not in MANIFEST_KEYS:
            raise RulesetError(f"unknown manifest key {key!r}", file=str(manifest_path), field=key)
        if key in _MANIFEST_TYPES:
            ok, what = _MANIFEST_TYPES[key]
            if not ok(value):
                raise RulesetError(f"{key} must be {what}, got {value!r}", file=str(manifest_path), field=key)


def _is_ruleset_dir(p: Path) -> bool:
    return (p / MANIFEST_NAME).is_file()


def _find_by_id(ruleset_id: str, search: Sequence[Path], *, field: str, file: str | None) -> Path:
    for root in (BUILTIN_DIR, *search):
        candidate = Path(root) / ruleset_id
        if _is_ruleset_dir(candidate):
            return candidate
    raise RulesetError(f"ruleset {ruleset_id!r} not found", file=file, entry=ruleset_id, field=field)


def _resolve_ref(ref: str | Path, search: Sequence[Path]) -> Path:
    if isinstance(ref, str) and (BUILTIN_DIR / ref / MANIFEST_NAME).is_file():
        return BUILTIN_DIR / ref
    if isinstance(ref, Path) or "/" in ref or "\\" in ref:
        folder = Path(ref)
        if not _is_ruleset_dir(folder):
            raise RulesetError(f"no {MANIFEST_NAME} in folder", file=str(Path(ref) / MANIFEST_NAME))
        return folder
    return _find_by_id(ref, search, field="ref", file=None)


def _file_list(manifest: dict, key: str, folder: Path, manifest_path: Path) -> list[Path]:
    names = manifest.get(key, [])
    if not isinstance(names, list) or not all(isinstance(n, str) for n in names):
        raise RulesetError("expected a list of file names", file=str(manifest_path), field=key)
    out = []
    for name in names:
        path = (folder / name).resolve()
        if not path.is_relative_to(folder.resolve()):
            raise RulesetError(f"file {name!r} is outside the ruleset folder", file=str(manifest_path), field=key)
        out.append(path)
    return out


def _remove_entries(rules: dict, entries: list, manifest_path: Path) -> dict:
    out = copy.deepcopy(rules)
    for item in entries:
        kind, _, name = str(item).partition(".")
        if not name or name not in out.get(kind, {}):
            raise RulesetError(f"cannot remove unknown entry {item!r}", file=str(manifest_path), entry=str(item), field="remove")
        del out[kind][name]
    return out


def _record_sources(sources: dict[str, str], text: dict, path: Path) -> None:
    for kind, table in text.items():
        if isinstance(table, dict):
            for name in table:
                sources[f"{kind}.{name}"] = str(path)


def _apply_flow(flow: tuple[str, ...], manifest: dict, manifest_path: Path) -> tuple[str, ...]:
    if "flow" in manifest:
        flow = tuple(manifest["flow"])
    replace = manifest.get("flow_replace", {})
    for old in replace:
        if old not in flow:
            raise RulesetError(f"flow step {old!r} not found", file=str(manifest_path), entry=old, field="flow_replace")
    flow = tuple(replace.get(step, step) for step in flow)
    return flow + tuple(manifest.get("flow_add", ()))


def load_raw_ruleset(ref: str | Path, *, allow_python: bool = False, search: Sequence[Path] = ()) -> RawRuleset:
    """Load ``ref`` (a builtin id, an id found in ``search``, or a folder path) with its ``extends`` chain."""
    leaf = _resolve_ref(ref, search)
    folders: list[Path] = []  # leaf first
    seen: list[str] = []
    folder = leaf
    manifests: dict[Path, dict] = {}
    while True:
        manifest_path = folder / MANIFEST_NAME
        manifest = _read_toml(manifest_path)
        _check_manifest(manifest, manifest_path)
        rid = manifest.get("id", folder.name)
        if rid in seen:
            raise RulesetError(
                f"extends cycle: {' -> '.join([*seen, rid])}", file=str(manifest_path), entry=rid, field="extends"
            )
        seen.append(rid)
        folders.append(folder)
        manifests[folder] = manifest
        if "extends" not in manifest:
            break
        folder = _find_by_id(str(manifest["extends"]), search, field="extends", file=str(manifest_path))

    data: dict = {}
    rules: dict = {}
    flow: tuple[str, ...] = ()
    python_dirs: list[Path] = []
    sources: dict[str, str] = {}
    for folder in reversed(folders):  # base first
        manifest = manifests[folder]
        manifest_path = folder / MANIFEST_NAME
        if "remove" in manifest:
            rules = _remove_entries(rules, manifest["remove"], manifest_path)
            for item in manifest["remove"]:
                sources.pop(str(item), None)
        for path in _file_list(manifest, "data", folder, manifest_path):
            data = merge(data, _read_toml(path))
        for path in _file_list(manifest, "rules", folder, manifest_path):
            text = _read_toml(path)
            rules = merge(rules, text)
            _record_sources(sources, text, path)
        flow = _apply_flow(flow, manifest, manifest_path)
        py = folder / "python"
        if py.is_dir():
            if not allow_python and not folder.resolve().is_relative_to(BUILTIN_DIR):
                raise RulesetError(
                    "ruleset contains python/ code; pass allow_python=True to load it", file=str(py), field="python"
                )
            # The python/ escape hatch (spec 11, 12.1) is a later task: fail rather than silently skip the code.
            raise RulesetError("python/ code in rulesets is not supported yet", file=str(py), field="python")

    content = {"data": data, "rules": rules, "flow": list(flow)}
    digest = hashlib.sha256(json.dumps(content, sort_keys=True, default=str).encode()).hexdigest()
    return RawRuleset(
        id=seen[0],
        chain=tuple(reversed(seen)),
        data=data,
        rules=rules,
        flow=flow,
        python_dirs=tuple(python_dirs),
        content_hash=digest,
        sources=dict(sorted(sources.items())),
        ref=leaf.name if leaf.resolve().parent == BUILTIN_DIR else str(leaf.resolve()),
    )
