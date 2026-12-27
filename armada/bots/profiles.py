"""Bot profiles and habit thresholds, loaded from ``armada/data/bots``.

A profile file names its habits file and holds the settings of one kind of bot: the search (the default) or, with
``kind = "planner"``, the move planner. Every number a bot uses comes from these files;
unknown or missing keys raise ``ValueError`` naming the file and key.
"""

from __future__ import annotations

import tomllib
from collections.abc import Mapping
from dataclasses import dataclass
from pathlib import Path
from types import MappingProxyType

from armada.data.config import DATA_DIR

BOTS_DIR = DATA_DIR / "bots"
CUTOFFS = ("round_end", "game_end")
LISTED, POLICY_FIRST = EXPANSIONS = ("listed", "policy_first")
SEARCH, PLANNER = PROFILE_KINDS = ("search", "planner")  # a profile's ``kind``; its settings are in the table so named
DRIVE_WHEN = ("not_ahead", "losing", "always", "never")  # when the planner presses for a fight


DAMAGE_CARDS = "damage_cards"  # the habits.toml table of the damage card habits
DAMAGE_CARD_KEYS = {"injured_crew_token_order", "projector_tie_zone_order", "crew_panic_discard_when_shields_below"}
TABLE_SAFETY = "table_safety"  # the habits.toml table of the table safety check
TABLE_SAFETY_KEYS = {"enabled", "node_budget", "fragile_courses"}
SQUADRONS = "squadrons"  # the habits.toml table of the habits about squadrons
SQUADRONS_WHOLE = {"dial_min_ready": 1, "playout_spots": 0}  # its whole numbers, each with the least it may be
SQUADRONS_POINTS = {"return_fire_weight", "hold_bomber_bonus", "shield_friend_bonus", "finish_bonus"}  # 0 or more


@dataclass(frozen=True)
class HabitConfig:
    engage_distance_band: int  # distance band index at or below which an enemy counts as "in range" for dial choice
    repair_shield_fraction: float
    edge_margin_mm: float
    offboard_penalty: float  # score taken off a course that ends near the table edge or overlaps a ship (mm)
    use_yaw: bool  # take added yaw (from navigate) on the first joint instead of declining it
    brace_damage_threshold: int
    token_order: tuple[str, ...]
    accuracy_order: tuple[str, ...]
    eager_tokens: tuple[str, ...]  # defense tokens spent whenever any damage is coming, whatever the threshold
    contain_only_against_critical: bool  # keep contain unless the attacker could resolve a critical effect
    repair_order: tuple[str, ...]  # repair menu items to buy first, in order
    pass_when_nothing_useful: bool
    dial_far: str
    dial_near: str
    dial_repair: str
    injured_crew_token_order: tuple[str, ...]  # Injured Crew: defense token types to discard first, in order
    projector_tie_zone_order: tuple[str, ...]  # Projector Misaligned: which of tied zones loses its shields first
    crew_panic_discard_when_shields_below: int  # Crew Panic: discard the dial once no zone holds this many shields
    table_safety_enabled: bool  # remove options that doom a ship to leave the table (armada/bots/table_safety.py)
    table_safety_node_budget: int  # positions the check looks at in one decision before it gives up
    table_safety_fragile_courses: int  # do not block a fleet mate that has at most this many courses left (0: never)
    # Squadrons (armada/bots/squadron_habits.py); bonuses are in fleet points.
    squadrons_dial_min_ready: int  # set the Squadron dial when it would activate this many with an enemy in reach
    squadrons_return_fire_weight: float  # what enemy fire at a place counts, against the attack from there
    squadrons_hold_bomber_bonus: float  # for each enemy squadron with Bomber that is held at a place
    squadrons_shield_friend_bonus: float  # for a place between a friendly ship and a bomber that can reach it
    squadrons_finish_bonus: float  # share of a target's points on top, when an attack is expected to destroy it
    squadrons_playout_spots: int  # suggested moves weighed inside a playout, besides staying


@dataclass(frozen=True)
class SearchConfig:
    iterations: int
    exploration: float
    temperature: float  # 0 means most-visited
    playout_policy: str
    evaluator: str
    dial_guesser: str
    cutoff: str  # "round_end" or "game_end"
    reward_scale: float
    aggression: float  # -1 (hyperpassive) to 1 (hyperaggressive): weight of the overall-score term in the reward
    opponent_aggression: float  # the aggression the search assumes for the opponent's own tree
    habit_only: tuple[str, ...]
    habit_for_squadrons: bool  # habits also answer the other kinds when a squadron acts or is all there is to choose
    time_cap_s: float | None
    weights: Mapping[str, float]  # evaluator weights, e.g. damage, shields
    # Which of a node's untried options comes next: the first the engine lists, or the playout policy's choice. The
    # policy is asked on each visit that expands a node with several untried options (each visit is another
    # determinization); if its choice there was already tried, one of the untried ones is drawn at random. With
    # "policy_first" the seat also breaks ties among the most visited by the mean reward.
    expansion: str = LISTED

    def __hash__(self) -> int:  # the weights mapping is not hashable
        return hash((self.iterations, self.playout_policy, self.evaluator, self.cutoff))


@dataclass(frozen=True)
class BotProfile:
    name: str
    search: SearchConfig
    habits: HabitConfig


@dataclass(frozen=True)
class PlannerConfig:
    evaluator: str
    weights: Mapping[str, float]  # evaluator weights
    plan_share: float  # the share of activations whose maneuver is planned; the habits answer the others
    rely_on_navigate_token: bool  # whether staying on the table may hang on a navigate token held for a later round
    samples: int  # rolls of the dice averaged for each option
    course_cap: int  # the most courses tried in one decision, besides the habits' choice
    time_cap_s: float | None  # no further option is tried once a decision has taken this long
    drive_when: str  # one of ``DRIVE_WHEN``
    drive_close: float  # cost of each mm between a ship and its nearest enemy beyond the ship's longest range
    drive_distance_cap_mm: float  # a ship farther away than this counts as this far


@dataclass(frozen=True)
class PlannerProfile:
    habits: HabitConfig
    planner: PlannerConfig


def _read(path: Path) -> dict:
    try:
        with path.open("rb") as f:
            return tomllib.load(f)
    except tomllib.TOMLDecodeError as e:
        raise ValueError(f"{path}: {e}") from None


def _check_keys(
    table: dict, path: Path, where: str, required: set[str], optional: frozenset[str] = frozenset(),
) -> None:
    for key in table:
        if key not in required | optional:
            raise ValueError(f"{path}: unknown key {where}{key!r}")
    for key in sorted(required - table.keys()):
        raise ValueError(f"{path}: missing key {where}{key!r}")


def _typed(table: dict, path: Path, key: str, kind: type, where: str = "") -> object:
    value = table[key]
    ok = isinstance(value, (int, float)) and not isinstance(value, bool) if kind is float else isinstance(value, kind)
    if kind is int and isinstance(value, bool):
        ok = False
    if not ok:
        raise ValueError(f"{path}: key {where}{key!r} must be {kind.__name__}, got {value!r}")
    return float(value) if kind is float else value


def _strings(table: dict, path: Path, key: str, where: str = "") -> tuple[str, ...]:
    value = table[key]
    if not isinstance(value, list) or not all(isinstance(v, str) for v in value):
        raise ValueError(f"{path}: key {where}{key!r} must be a list of strings, got {value!r}")
    return tuple(value)


def _weights(table: dict, path: Path, where: str) -> Mapping[str, float]:
    weights = table["weights"]
    if not isinstance(weights, dict):
        raise ValueError(f"{path}: key '{where}weights' must be a table")  # noqa: TRY004
    return MappingProxyType({key: _typed(weights, path, key, float, f"{where}weights.") for key in weights})


def _resolve(name_or_path: str | Path) -> Path:
    p = Path(name_or_path)
    if isinstance(name_or_path, str) and p.parent == Path(".") and p.suffix == "":
        return BOTS_DIR / f"{name_or_path}.toml"
    return p


def load_habits(path: Path | None = None) -> HabitConfig:
    path = path or BOTS_DIR / "habits.toml"
    return build_habits(_read(path), path)


def build_habits(raw: dict, path: Path) -> HabitConfig:
    """Validate a raw habits table (``path`` only names it in errors) and build the config."""
    cards = DAMAGE_CARD_KEYS
    safety = {f"{TABLE_SAFETY}_{k}" for k in TABLE_SAFETY_KEYS}
    squadrons = {f"{SQUADRONS}_{k}" for k in SQUADRONS_WHOLE.keys() | SQUADRONS_POINTS}
    fields = (set(HabitConfig.__dataclass_fields__) - cards - safety - squadrons
              | {DAMAGE_CARDS, TABLE_SAFETY, SQUADRONS})
    _check_keys(raw, path, "", fields)
    if not isinstance(raw[DAMAGE_CARDS], dict):
        raise ValueError(f"{path}: key {DAMAGE_CARDS!r} must be a table")
    _check_keys(raw[DAMAGE_CARDS], path, f"{DAMAGE_CARDS}.", cards)
    for key in ("injured_crew_token_order", "projector_tie_zone_order"):
        _strings(raw[DAMAGE_CARDS], path, key, f"{DAMAGE_CARDS}.")
    _typed(raw[DAMAGE_CARDS], path, "crew_panic_discard_when_shields_below", int, f"{DAMAGE_CARDS}.")
    if raw[DAMAGE_CARDS]["crew_panic_discard_when_shields_below"] < 1:
        raise ValueError(f"{path}: key '{DAMAGE_CARDS}.crew_panic_discard_when_shields_below' must be >= 1")
    if not isinstance(raw[TABLE_SAFETY], dict):
        raise ValueError(f"{path}: key {TABLE_SAFETY!r} must be a table")
    _check_keys(raw[TABLE_SAFETY], path, f"{TABLE_SAFETY}.", TABLE_SAFETY_KEYS)
    _typed(raw[TABLE_SAFETY], path, "enabled", bool, f"{TABLE_SAFETY}.")
    _typed(raw[TABLE_SAFETY], path, "node_budget", int, f"{TABLE_SAFETY}.")
    if raw[TABLE_SAFETY]["node_budget"] < 1:
        raise ValueError(f"{path}: key '{TABLE_SAFETY}.node_budget' must be >= 1")
    _typed(raw[TABLE_SAFETY], path, "fragile_courses", int, f"{TABLE_SAFETY}.")
    if raw[TABLE_SAFETY]["fragile_courses"] < 0:
        raise ValueError(f"{path}: key '{TABLE_SAFETY}.fragile_courses' must be >= 0")
    squadron_settings = _squadron_settings(raw[SQUADRONS], path)
    for key in ("engage_distance_band", "brace_damage_threshold"):
        _typed(raw, path, key, int)
    for key in ("repair_shield_fraction", "edge_margin_mm", "offboard_penalty"):
        _typed(raw, path, key, float)
    for key in ("pass_when_nothing_useful", "use_yaw", "contain_only_against_critical"):
        _typed(raw, path, key, bool)
    for key in ("dial_far", "dial_near", "dial_repair"):
        _typed(raw, path, key, str)
    if raw["engage_distance_band"] < 0:
        raise ValueError(f"{path}: key 'engage_distance_band' must be >= 0")
    if raw["edge_margin_mm"] < 0:
        raise ValueError(f"{path}: key 'edge_margin_mm' must be >= 0")
    if raw["offboard_penalty"] < 0:
        raise ValueError(f"{path}: key 'offboard_penalty' must be >= 0")
    if raw["brace_damage_threshold"] < 0:
        raise ValueError(f"{path}: key 'brace_damage_threshold' must be >= 0")
    if not 0 <= raw["repair_shield_fraction"] <= 1:
        raise ValueError(f"{path}: key 'repair_shield_fraction' must be between 0 and 1")
    return HabitConfig(
        engage_distance_band=raw["engage_distance_band"],
        repair_shield_fraction=float(raw["repair_shield_fraction"]),
        edge_margin_mm=float(raw["edge_margin_mm"]),
        offboard_penalty=float(raw["offboard_penalty"]),
        use_yaw=raw["use_yaw"],
        brace_damage_threshold=raw["brace_damage_threshold"],
        token_order=_strings(raw, path, "token_order"),
        accuracy_order=_strings(raw, path, "accuracy_order"),
        eager_tokens=_strings(raw, path, "eager_tokens"),
        contain_only_against_critical=raw["contain_only_against_critical"],
        repair_order=_strings(raw, path, "repair_order"),
        pass_when_nothing_useful=raw["pass_when_nothing_useful"],
        dial_far=raw["dial_far"],
        dial_near=raw["dial_near"],
        dial_repair=raw["dial_repair"],
        injured_crew_token_order=_strings(raw[DAMAGE_CARDS], path, "injured_crew_token_order", f"{DAMAGE_CARDS}."),
        projector_tie_zone_order=_strings(raw[DAMAGE_CARDS], path, "projector_tie_zone_order", f"{DAMAGE_CARDS}."),
        crew_panic_discard_when_shields_below=raw[DAMAGE_CARDS]["crew_panic_discard_when_shields_below"],
        table_safety_enabled=raw[TABLE_SAFETY]["enabled"],
        table_safety_node_budget=raw[TABLE_SAFETY]["node_budget"],
        table_safety_fragile_courses=raw[TABLE_SAFETY]["fragile_courses"],
        **squadron_settings,
    )


def _squadron_settings(table: object, path: Path) -> dict[str, float]:
    """The checked ``[squadrons]`` table of a habits file, as fields of ``HabitConfig``."""
    if not isinstance(table, dict):
        raise ValueError(f"{path}: key {SQUADRONS!r} must be a table")
    where = f"{SQUADRONS}."
    _check_keys(table, path, where, SQUADRONS_WHOLE.keys() | SQUADRONS_POINTS)
    out = {}
    for key, value in table.items():
        out[f"{SQUADRONS}_{key}"] = _typed(table, path, key, int if key in SQUADRONS_WHOLE else float, where)
        least = SQUADRONS_WHOLE.get(key, 0)
        if not value >= least:
            raise ValueError(f"{path}: key '{where}{key}' must be >= {least}")
    return out


def build_search(raw: dict, path: Path) -> SearchConfig:
    """Validate a raw ``[search]`` table (``path`` only names it in errors) and build the config."""
    fields, optional = set(SearchConfig.__dataclass_fields__), frozenset({"time_cap_s", "expansion"})
    _check_keys(raw, path, "search.", fields - optional, optional)
    _typed(raw, path, "iterations", int, "search.")
    for key in ("exploration", "temperature", "reward_scale", "aggression", "opponent_aggression"):
        _typed(raw, path, key, float, "search.")
    for key in ("aggression", "opponent_aggression"):
        if not -1 <= raw[key] <= 1:
            raise ValueError(f"{path}: key 'search.{key}' must be between -1 and 1")
    for key in ("playout_policy", "evaluator", "dial_guesser", "cutoff"):
        _typed(raw, path, key, str, "search.")
    if raw["iterations"] < 1:
        raise ValueError(f"{path}: key 'search.iterations' must be >= 1")
    if raw["temperature"] < 0:
        raise ValueError(f"{path}: key 'search.temperature' must be >= 0")
    if raw["reward_scale"] <= 0:
        raise ValueError(f"{path}: key 'search.reward_scale' must be > 0")
    if raw["cutoff"] not in CUTOFFS:
        raise ValueError(f"{path}: key 'search.cutoff' must be one of {CUTOFFS}, got {raw['cutoff']!r}")
    habit_for_squadrons = _typed(raw, path, "habit_for_squadrons", bool, "search.")
    expansion = _typed(raw, path, "expansion", str, "search.") if "expansion" in raw else LISTED
    if expansion not in EXPANSIONS:
        raise ValueError(f"{path}: key 'search.expansion' must be one of {EXPANSIONS}, got {expansion!r}")
    time_cap = _typed(raw, path, "time_cap_s", float, "search.") if "time_cap_s" in raw else None
    if time_cap is not None and time_cap <= 0:
        raise ValueError(f"{path}: key 'search.time_cap_s' must be > 0")
    weights = _weights(raw, path, "search.")
    return SearchConfig(
        iterations=raw["iterations"],
        exploration=float(raw["exploration"]),
        temperature=float(raw["temperature"]),
        playout_policy=raw["playout_policy"],
        evaluator=raw["evaluator"],
        dial_guesser=raw["dial_guesser"],
        cutoff=raw["cutoff"],
        reward_scale=float(raw["reward_scale"]),
        aggression=float(raw["aggression"]),
        opponent_aggression=float(raw["opponent_aggression"]),
        habit_only=_strings(raw, path, "habit_only", "search."),
        habit_for_squadrons=habit_for_squadrons,
        time_cap_s=time_cap,
        weights=weights,
        expansion=expansion,
    )


def build_planner(raw: dict, path: Path) -> PlannerConfig:
    """Validate a raw ``[planner]`` table (``path`` only names it in errors) and build the config."""
    _check_keys(raw, path, "planner.", {"evaluator", "weights", "plan_share", "rely_on_navigate_token", "samples",
                                      "course_cap", "drive"}, frozenset({"time_cap_s"}))
    drive = raw["drive"]
    if not isinstance(drive, dict):
        raise ValueError(f"{path}: key 'planner.drive' must be a table")  # noqa: TRY004
    _check_keys(drive, path, "planner.drive.", {"when", "close", "distance_cap_mm"})
    cfg = PlannerConfig(
        evaluator=_typed(raw, path, "evaluator", str, "planner."),
        weights=_weights(raw, path, "planner."),
        plan_share=_typed(raw, path, "plan_share", float, "planner."),
        rely_on_navigate_token=_typed(raw, path, "rely_on_navigate_token", bool, "planner."),
        samples=_typed(raw, path, "samples", int, "planner."),
        course_cap=_typed(raw, path, "course_cap", int, "planner."),
        time_cap_s=_typed(raw, path, "time_cap_s", float, "planner.") if "time_cap_s" in raw else None,
        drive_when=_typed(drive, path, "when", str, "planner.drive."),
        drive_close=_typed(drive, path, "close", float, "planner.drive."),
        drive_distance_cap_mm=_typed(drive, path, "distance_cap_mm", float, "planner.drive."),
    )
    if not 0 <= cfg.plan_share <= 1:
        raise ValueError(f"{path}: key 'planner.plan_share' must be between 0 and 1")
    if cfg.samples < 1:
        raise ValueError(f"{path}: key 'planner.samples' must be >= 1")
    if cfg.course_cap < 1:
        raise ValueError(f"{path}: key 'planner.course_cap' must be >= 1")
    if cfg.time_cap_s is not None and cfg.time_cap_s < 0:
        raise ValueError(f"{path}: key 'planner.time_cap_s' must be >= 0")
    if cfg.drive_when not in DRIVE_WHEN:
        raise ValueError(f"{path}: key 'planner.drive.when' must be one of {DRIVE_WHEN}, got {cfg.drive_when!r}")
    if cfg.drive_close < 0:
        raise ValueError(f"{path}: key 'planner.drive.close' must be >= 0")
    if cfg.drive_distance_cap_mm <= 0:
        raise ValueError(f"{path}: key 'planner.drive.distance_cap_mm' must be > 0")
    return cfg


def read_profile_raw(name_or_path: str | Path, kind: str = SEARCH) -> tuple[Path, dict, Path, dict]:
    """The profile's path and raw table, and its habits file's path and raw table; only the shape is checked, and that
    the profile is of this ``kind`` (one that does not say is a search profile)."""
    path = _resolve(name_or_path)
    raw = _read(path)
    found = raw.get("kind", SEARCH)
    if found not in PROFILE_KINDS:
        raise ValueError(f"{path}: key 'kind' must be one of {PROFILE_KINDS}, got {found!r}")
    if found != kind:
        raise ValueError(f"{path}: this is a {found!r} profile, where a {kind!r} profile is needed")
    _check_keys(raw, path, "", {"habits", kind}, frozenset({"kind"}))
    _typed(raw, path, "habits", str)
    if not isinstance(raw[kind], dict):
        raise ValueError(f"{path}: key {kind!r} must be a table")  # noqa: TRY004
    # a bare name resolves beside the profile file, so a copied profile carries its own habits
    habits_path = path.parent / (raw["habits"] if raw["habits"].endswith(".toml") else f"{raw['habits']}.toml")
    return path, raw, habits_path, _read(habits_path)


def build_profile(path: Path, raw_search: dict, habits_path: Path, raw_habits: dict) -> BotProfile:
    """Validate raw search and habits tables and build the profile named for ``path``."""
    return BotProfile(
        name=path.stem, search=build_search(raw_search, path), habits=build_habits(raw_habits, habits_path)
    )


def load_profile(name_or_path: str | Path) -> BotProfile:
    path, raw, habits_path, raw_habits = read_profile_raw(name_or_path)
    return build_profile(path, raw["search"], habits_path, raw_habits)


def load_planner_profile(name_or_path: str | Path) -> PlannerProfile:
    path, raw, habits_path, raw_habits = read_profile_raw(name_or_path, PLANNER)
    return PlannerProfile(habits=build_habits(raw_habits, habits_path), planner=build_planner(raw[PLANNER], path))
