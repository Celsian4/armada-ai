"""Load measurements, play areas, ship geometry and obstacle outlines from TOML.

Every physical number used by the code lives in the TOML files next to this module.
Tables marked ``confirmed = false`` hold placeholders; loading them emits an
``UnconfirmedMeasurementWarning`` so nobody mistakes them for real measurements.
"""

from __future__ import annotations

import tomllib
import warnings
from collections.abc import Collection
from dataclasses import dataclass
from functools import lru_cache
from pathlib import Path
from typing import Literal

from armada.data.cards import ship_ids

DATA_DIR = Path(__file__).resolve().parent
SHIP_GEOMETRY_DIR = DATA_DIR / "ship_geometry"

Fraction2 = tuple[float, float]


class UnconfirmedMeasurementWarning(UserWarning):
    """A placeholder measurement was loaded."""


def _check_confirmed(table: dict, name: str) -> None:
    if not table.get("confirmed", False):
        warnings.warn(
            f"{name}: placeholder values (confirmed = false)",
            UnconfirmedMeasurementWarning,
            stacklevel=3,
        )


@dataclass(frozen=True)
class RangeRuler:
    close_mm: float
    medium_mm: float
    long_mm: float


@dataclass(frozen=True)
class DistanceBands:
    band_end_mm: tuple[float, ...]
    deployment_distance: int  # deployment zones reach the end of this distance band from a player's long edge
    obstacle_edge_distance: int  # obstacles are placed beyond this distance band of the table edges
    obstacle_spacing_distance: int  # ... and beyond this band of each other


@dataclass(frozen=True)
class BaseSize:
    width_mm: float
    length_mm: float
    token_inset_mm: float


@dataclass(frozen=True)
class SquadronBase:
    diameter_mm: float
    clip_polygon_sides: int

    @property
    def radius_mm(self) -> float:
        return self.diameter_mm / 2


@dataclass(frozen=True)
class ManeuverTool:
    start_length_mm: float
    segment_lengths_mm: tuple[float, ...]
    segment_width_mm: float
    click_deg: float
    notch_from_front_mm: float
    final_heading: Literal["after_joint", "before_joint"]


@dataclass(frozen=True)
class PlayAreaPreset:
    width_mm: float
    depth_mm: float
    setup_margin_x_mm: float
    setup_margin_y_mm: float


@dataclass(frozen=True)
class Measurements:
    ruler: RangeRuler
    distance: DistanceBands
    bases: dict[str, BaseSize]
    squadron_base: SquadronBase
    tool: ManeuverTool
    play_areas: dict[str, PlayAreaPreset]
    default_play_area: str
    epsilon_mm: float
    arc_extent_mm: float

    def __hash__(self) -> int:  # dict fields make the default hash fail; identity is enough
        return id(self)


@dataclass(frozen=True)
class PlayArea:
    """The table for one game: its size and the setup area inside it."""

    name: str
    width_mm: float
    depth_mm: float
    setup_x0: float
    setup_x1: float
    setup_y0: float
    setup_y1: float

    @classmethod
    def from_preset(cls, m: Measurements, name: str | None = None) -> PlayArea:
        key = name or m.default_play_area
        p = m.play_areas[key]
        return cls.custom(p.width_mm, p.depth_mm, p.setup_margin_x_mm, p.setup_margin_y_mm, name=key)

    @classmethod
    def custom(
        cls,
        width_mm: float,
        depth_mm: float,
        setup_margin_x_mm: float = 0.0,
        setup_margin_y_mm: float = 0.0,
        name: str = "custom",
    ) -> PlayArea:
        if width_mm <= 0 or depth_mm <= 0:
            raise ValueError("play area must have positive size")
        if 2 * setup_margin_x_mm >= width_mm or 2 * setup_margin_y_mm >= depth_mm:
            raise ValueError("setup margins leave no setup area")
        return cls(
            name=name,
            width_mm=float(width_mm),
            depth_mm=float(depth_mm),
            setup_x0=float(setup_margin_x_mm),
            setup_x1=float(width_mm - setup_margin_x_mm),
            setup_y0=float(setup_margin_y_mm),
            setup_y1=float(depth_mm - setup_margin_y_mm),
        )


# The two inner points lie along the ship's centre line or side by side, joined by a line. Each arc line starts at
# the one its own name has a part of: "front_left" at "front" or at "left".
INNER_POINT_LAYOUTS = ({"front", "rear"}, {"left", "right"})


def inner_point_of(arc_point: str, inner_points: Collection[str]) -> str:
    """The name of the inner point that the arc line to ``arc_point`` starts at."""
    return next(part for part in arc_point.split("_") if part in inner_points)


@dataclass(frozen=True)
class ShipGeometry:
    """The geometry of the hull that lists a card."""

    ship_id: str  # the card asked for
    hull: str  # the geometry file's name
    art: str  # the hull whose drawing it uses
    base_size: str
    inner_points: dict[str, Fraction2]  # named as in one of INNER_POINT_LAYOUTS
    arc_points: dict[str, Fraction2]
    targeting_points: dict[str, Fraction2]

    def __hash__(self) -> int:
        return hash(self.ship_id)


@dataclass(frozen=True)
class ObstacleSpec:
    name: str
    kind: str
    pieces: tuple[tuple[Fraction2, ...], ...]
    radius_mm: float | None


def _read(path: Path) -> dict:
    with path.open("rb") as f:
        return tomllib.load(f)


def load_measurements(path: Path | None = None) -> Measurements:
    raw = _read(path or DATA_DIR / "measurements.toml")
    for key in ("tolerance", "limits", "range_ruler", "distance", "squadron_base", "maneuver_tool", "play_area"):
        _check_confirmed(raw[key], key)
    for size, table in raw["bases"].items():
        _check_confirmed(table, f"bases.{size}")
    r, d, sq, t, pa = (raw[k] for k in ("range_ruler", "distance", "squadron_base", "maneuver_tool", "play_area"))
    if t["final_heading"] not in ("after_joint", "before_joint"):
        raise ValueError(f"unknown final_heading {t['final_heading']!r}")
    return Measurements(
        ruler=RangeRuler(float(r["close_mm"]), float(r["medium_mm"]), float(r["long_mm"])),
        distance=DistanceBands(
            tuple(float(x) for x in d["band_end_mm"]),
            int(d["deployment_distance"]),
            int(d["obstacle_edge_distance"]),
            int(d["obstacle_spacing_distance"]),
        ),
        bases={
            size: BaseSize(float(b["width_mm"]), float(b["length_mm"]), float(b["token_inset_mm"]))
            for size, b in raw["bases"].items()
        },
        squadron_base=SquadronBase(float(sq["diameter_mm"]), int(sq["clip_polygon_sides"])),
        tool=ManeuverTool(
            start_length_mm=float(t["start_length_mm"]),
            segment_lengths_mm=tuple(float(x) for x in t["segment_lengths_mm"]),
            segment_width_mm=float(t["segment_width_mm"]),
            click_deg=float(t["click_deg"]),
            notch_from_front_mm=float(t["notch_from_front_mm"]),
            final_heading=t["final_heading"],
        ),
        play_areas={
            name: PlayAreaPreset(
                float(p["width_mm"]), float(p["depth_mm"]), float(p["setup_margin_x_mm"]), float(p["setup_margin_y_mm"])
            )
            for name, p in pa["presets"].items()
        },
        default_play_area=pa["default"],
        epsilon_mm=float(raw["tolerance"]["epsilon_mm"]),
        arc_extent_mm=float(raw["limits"]["arc_extent_mm"]),
    )


def _pair(v) -> Fraction2:
    return (float(v[0]), float(v[1]))


@lru_cache(maxsize=None)
def hull_index() -> dict[str, str]:
    """The hull that lists each card, by card id. Every listed card has a card file and is listed once.
    Every hull file is checked here, also one that lists no card."""
    cards = set(ship_ids())
    index: dict[str, str] = {}
    for path in sorted(SHIP_GEOMETRY_DIR.glob("*.toml")):
        raw = _read(path)
        for key in ("hull", "cards"):
            if key not in raw:
                raise ValueError(f"{path.name}: {key} is missing")
        if raw["hull"] != path.stem:
            raise ValueError(f"{path.name}: hull = {raw['hull']!r} is not the file's name")
        if set(raw["inner_points"]) not in INNER_POINT_LAYOUTS:
            layouts = " or ".join(" and ".join(sorted(layout)) for layout in INNER_POINT_LAYOUTS)
            raise ValueError(f"{path.name}: inner_points has {sorted(raw['inner_points'])}, not {layouts}")
        for card_id in raw["cards"]:
            if card_id in index:
                raise ValueError(f"ship card {card_id!r} is listed twice: in {index[card_id]}.toml and {path.name}")
            if card_id not in cards:
                raise ValueError(f"{path.name} lists ship card {card_id!r}, which has no card file")
            index[card_id] = path.stem
    return index


def playable_ship_ids() -> list[str]:
    """The cards the engine can put on the table: those a hull lists."""
    return sorted(hull_index())


@lru_cache(maxsize=None)
def load_ship_geometry(card_id: str) -> ShipGeometry:
    hull = hull_index().get(card_id)
    if hull is None:
        raise KeyError(f"no hull in {SHIP_GEOMETRY_DIR} lists ship card {card_id!r}")
    raw = _read(SHIP_GEOMETRY_DIR / f"{hull}.toml")
    _check_confirmed(raw, f"ship_geometry/{hull}")
    return ShipGeometry(
        ship_id=card_id,
        hull=hull,
        art=raw.get("art", hull),
        base_size=raw["base_size"],
        inner_points={k: _pair(v) for k, v in raw["inner_points"].items()},
        arc_points={k: _pair(v) for k, v in raw["arc_points"].items()},
        targeting_points={k: _pair(v) for k, v in raw["targeting_points"].items()},
    )


def load_obstacles(path: Path | None = None) -> dict[str, ObstacleSpec]:
    raw = _read(path or DATA_DIR / "obstacles.toml")
    out = {}
    for name, table in raw.items():
        _check_confirmed(table, f"obstacles.{name}")
        out[name] = ObstacleSpec(
            name=name,
            kind=table["kind"],
            pieces=tuple(tuple(_pair(p) for p in piece) for piece in table.get("pieces", ())),
            radius_mm=float(table["radius_mm"]) if "radius_mm" in table else None,
        )
    return out


@dataclass(frozen=True)
class Performance:
    """Settings for the opt-in compiled geometry build and the exact caches."""

    modules: tuple[str, ...]
    extra_compile_args: tuple[str, ...]
    forbidden_flags: tuple[str, ...]
    refuse_platforms: tuple[str, ...]
    tool_overlap_cache_entries: int
    attack_targets_cache_entries: int
    squadron_targets_cache_entries: int
    engagement_cache_entries: int


@lru_cache(maxsize=None)
def load_performance(path: Path | None = None) -> Performance:
    raw = _read(path or DATA_DIR / "performance.toml")
    b = raw["build"]

    def cache_entries(key: str) -> int:
        entries = int(raw["cache"][key])
        if entries < 0:
            raise ValueError(f"cache.{key} must be >= 0 (0 disables the cache), got {entries}")
        return entries

    return Performance(
        modules=tuple(str(x) for x in b["modules"]),
        extra_compile_args=tuple(str(x) for x in b["extra_compile_args"]),
        forbidden_flags=tuple(str(x) for x in b["forbidden_flags"]),
        refuse_platforms=tuple(str(x) for x in b["refuse_platforms"]),
        tool_overlap_cache_entries=cache_entries("tool_overlap_entries"),
        attack_targets_cache_entries=cache_entries("attack_targets_entries"),
        squadron_targets_cache_entries=cache_entries("squadron_targets_entries"),
        engagement_cache_entries=cache_entries("engagement_entries"),
    )
