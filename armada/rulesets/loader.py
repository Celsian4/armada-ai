"""Load a ruleset folder (manifest plus TOML files), resolving ``extends`` overlays.

A ruleset folder holds ``ruleset.toml`` (the manifest) and the TOML files it lists.
Built-in rulesets live in ``builtin/<id>/``. An overlay names its base with
``extends`` and changes only what it lists; tables merge recursively, scalars and
arrays replace.

The manifest's ``features`` are parts that can be switched on and off. A feature's ``rules_with`` table lists rules
files that load only when another feature is on as well.
"""

from __future__ import annotations

import copy
import hashlib
import json
import tomllib
from collections.abc import Mapping, Sequence
from dataclasses import dataclass
from dataclasses import field as dc_field
from pathlib import Path

BUILTIN_DIR = Path(__file__).resolve().parent / "builtin"
MANIFEST_NAME = "ruleset.toml"
MANIFEST_KEYS = frozenset({"id", "title", "extends", "data", "rules", "flow", "remove", "flow_replace", "flow_add", "features"})
FEATURE_KEYS = frozenset(
    {"title", "description", "default", "rules", "data", "flow_replace", "flow_add", "requires", "rules_with"}
)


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
    features: tuple[tuple[str, bool], ...] = ()  # every feature declared in the chain with its switch, by name

    def __hash__(self) -> int:  # dict fields make the default hash fail
        return hash(self.content_hash)


@dataclass(frozen=True)
class FeatureInfo:
    name: str
    title: str
    description: str
    default: bool
    requires: tuple[str, ...]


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
    _check_features(manifest.get("features", {}), manifest_path)


_FEATURE_TYPES = {
    "title": (lambda v: isinstance(v, str), "a string"),
    "description": (lambda v: isinstance(v, str), "a string"),
    "default": (lambda v: isinstance(v, bool), "true or false"),
    "rules": (_is_str_list, "a list of file names"),
    "data": (_is_str_list, "a list of file names"),
    "requires": (_is_str_list, "a list of feature names"),
    "flow_add": (_is_str_list, "a list of flow module names"),
    "flow_replace": _MANIFEST_TYPES["flow_replace"],
    "rules_with": (lambda v: isinstance(v, dict) and all(_is_str_list(x) for x in v.values()),
                   'a table of lists of file names, feature = ["file.toml"]'),
}


def _check_features(features: object, manifest_path: Path) -> None:
    if not isinstance(features, dict) or not all(isinstance(v, dict) for v in features.values()):
        raise RulesetError("features must be a table of feature tables", file=str(manifest_path), field="features")
    for name, table in features.items():
        for key, value in table.items():
            if key not in FEATURE_KEYS:
                raise RulesetError(f"unknown feature key {key!r}", file=str(manifest_path), entry=name, field=key)
            ok, what = _FEATURE_TYPES[key]
            if not ok(value):
                raise RulesetError(
                    f"{key} must be {what}, got {value!r}", file=str(manifest_path), entry=name, field=key
                )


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


def _remove_entries(rules: dict, entries: list, manifest_path: Path, skippable: frozenset[str] = frozenset()) -> dict:
    out = copy.deepcopy(rules)
    for item in entries:
        kind, _, name = str(item).partition(".")
        if not name or name not in out.get(kind, {}):
            if str(item) in skippable:
                continue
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


def _read_chain(ref: str | Path, search: Sequence[Path]) -> tuple[Path, list[Path], list[str], dict[Path, dict]]:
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
    return leaf, folders, seen, manifests


_LAYERED_KEYS = ("data", "rules", "flow_replace", "flow_add", "rules_with")


def _merged_features(folders: list[Path], manifests: dict[Path, dict]) -> dict[str, dict]:
    """The features tables of the chain merged base first (tables by key; each key's value replaces the base's).

    The result also carries ``_origin``: for each of the ``_LAYERED_KEYS`` that a feature names, the layer folder
    that named it last (its files are read relative to that folder).
    """
    out: dict[str, dict] = {}
    for folder in reversed(folders):
        for name, table in manifests[folder].get("features", {}).items():
            merged = out.setdefault(name, {"_origin": {}})
            for key, value in table.items():
                merged[key] = copy.deepcopy(value)
                if key in _LAYERED_KEYS:
                    merged["_origin"][key] = folder
    return out


def list_features(ref: str | Path, *, search: Sequence[Path] = ()) -> tuple[FeatureInfo, ...]:
    """The features ``ref`` declares across its whole ``extends`` chain, by name; reads manifests only."""
    _, folders, _, manifests = _read_chain(ref, search)
    merged = _merged_features(folders, manifests)
    return tuple(
        FeatureInfo(
            name=name, title=t.get("title", name), description=t.get("description", ""),
            default=t.get("default", False), requires=tuple(t.get("requires", ())),
        )
        for name, t in sorted(merged.items())
    )


def _resolve_switches(merged: dict[str, dict], chosen: Mapping[str, bool] | None, leaf: Path) -> dict[str, bool]:
    file = str(leaf / MANIFEST_NAME)
    chosen = chosen or {}
    for name in chosen:
        if name not in merged:
            raise RulesetError(f"unknown feature {name!r}", file=file, entry=name, field="features")
    on = {name: bool(chosen.get(name, t.get("default", False))) for name, t in merged.items()}
    for name, t in merged.items():
        if not on[name]:
            continue
        for need in t.get("requires", ()):
            if need not in on:
                raise RulesetError(f"feature {name!r} requires unknown feature {need!r}", file=file, entry=name, field="requires")
            if not on[need]:
                raise RulesetError(f"feature {name!r} requires feature {need!r}, which is off", file=file, entry=name, field="requires")
    return on


def _check_rules_with(merged: dict[str, dict]) -> None:
    for name, table in merged.items():
        for other in table.get("rules_with", {}):
            if other == name or other not in merged:
                what = "the feature itself" if other == name else "an unknown feature"
                raise RulesetError(
                    f"feature {name!r}: rules_with names {what}, {other!r}",
                    file=str(table["_origin"]["rules_with"] / MANIFEST_NAME), entry=name, field="rules_with",
                )


def _read_rules_with(name: str, files: list[str], folder: Path) -> list[tuple[Path, dict]]:
    """The files of one ``rules_with`` list of feature ``name``, as (path, parsed text)."""
    try:
        paths = _file_list({"rules_with": files}, "rules_with", folder, folder / MANIFEST_NAME)
        return [(path, _read_toml(path)) for path in paths]
    except RulesetError as e:
        message = f"feature {name!r}, rules_with: {e.message}"
        raise RulesetError(message, file=e.file, entry=name, field="rules_with") from e


def _off_feature_entries(merged: dict[str, dict], on: dict[str, bool]) -> frozenset[str]:
    """Ids ("kind.name") defined by the rules files that the switches leave unloaded.

    Those are the ``rules`` of features that are off, and the ``rules_with`` files whose two features are not both
    on. Reading them here means a missing file is reported whatever the switches.
    """
    texts: list[dict] = []
    for name, table in merged.items():
        if not on[name] and "rules" in table:
            folder = table["_origin"]["rules"]
            texts += [_read_toml(path) for path in _file_list(table, "rules", folder, folder / MANIFEST_NAME)]
        for other, files in table.get("rules_with", {}).items():
            if not (on[name] and on[other]):
                texts += [text for _, text in _read_rules_with(name, files, table["_origin"]["rules_with"])]
    return frozenset(
        f"{kind}.{entry}"
        for text in texts for kind, entries in text.items() if isinstance(entries, dict)
        for entry in entries
    )


def load_raw_ruleset(
    ref: str | Path, *, allow_python: bool = False, search: Sequence[Path] = (),
    features: Mapping[str, bool] | None = None,
) -> RawRuleset:
    """Load ``ref`` (a builtin id, an id found in ``search``, or a folder path) with its ``extends`` chain.

    ``features`` switches the named features on or off; the rest keep their declared default.
    """
    leaf, folders, seen, manifests = _read_chain(ref, search)
    merged_features = _merged_features(folders, manifests)
    _check_rules_with(merged_features)
    on = _resolve_switches(merged_features, features, leaf)
    off_entries = _off_feature_entries(merged_features, on)

    data: dict = {}
    rules: dict = {}
    flow: tuple[str, ...] = ()
    python_dirs: list[Path] = []
    sources: dict[str, str] = {}
    for folder in reversed(folders):  # base first
        manifest = manifests[folder]
        manifest_path = folder / MANIFEST_NAME
        if "remove" in manifest:
            rules = _remove_entries(rules, manifest["remove"], manifest_path, off_entries)
            for item in manifest["remove"]:
                sources.pop(str(item), None)
        for path in _file_list(manifest, "data", folder, manifest_path):
            data = merge(data, _read_toml(path))
        for path in _file_list(manifest, "rules", folder, manifest_path):
            text = _read_toml(path)
            rules = merge(rules, text)
            _record_sources(sources, text, path)
        flow = _apply_flow(flow, manifest, manifest_path)
        for fname in manifest.get("features", {}):  # in this layer's order; only the lists this layer named last
            table = merged_features[fname]
            if not on[fname]:
                continue
            mine = {k: table[k] for k in _LAYERED_KEYS if table["_origin"].get(k) == folder}
            for path in _file_list(mine, "data", folder, manifest_path):
                data = merge(data, _read_toml(path))
            for path in _file_list(mine, "rules", folder, manifest_path):
                text = _read_toml(path)
                rules = merge(rules, text)
                _record_sources(sources, text, path)
            for other, files in mine.get("rules_with", {}).items():
                if on[other]:
                    for path, text in _read_rules_with(fname, files, folder):
                        rules = merge(rules, text)
                        _record_sources(sources, text, path)
            flow = _apply_flow(flow, {k: mine[k] for k in ("flow_replace", "flow_add") if k in mine}, manifest_path)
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
        features=tuple(sorted(on.items())),
        ref=leaf.name if leaf.resolve().parent == BUILTIN_DIR else str(leaf.resolve()),
    )
