"""Measure ship token geometry (arc lines and targeting points) from the Armada Vassal module's images.

A development tool, not part of the installed package. See tools/README.md.

    python tools/measure_ship_geometry.py --images DIR --build-file FILE [--hull NAME] [--write] [--preview DIR]
"""

from __future__ import annotations

import argparse
import colorsys
import re
import sys
import tomllib
import warnings
from collections.abc import Iterable
from dataclasses import dataclass, field
from pathlib import Path

import numpy as np
from PIL import Image, ImageDraw

from armada.data.cards import ship_ids
from armada.data.config import (
    SHIP_GEOMETRY_DIR,
    Fraction2,
    Measurements,
    ShipGeometry,
    UnconfirmedMeasurementWarning,
    inner_point_of,
    load_measurements,
)
from armada.geometry.primitives import point_in_polygon
from armada.geometry.shapes import ShipShape

SOURCES = Path(__file__).resolve().parent / "ship_geometry_sources.toml"
SIDES = ("left", "right")
ENDS = ("front", "rear")

Pixel = tuple[float, float]  # x to the right, y down
Line = tuple[np.ndarray, np.ndarray]  # a point on the line and its unit direction, both (x, y)


@dataclass(frozen=True)
class MeasureSettings:
    """How to read one hull's images: the sources file's ``[settings]`` and the hull's base."""

    base_size: str
    measurements: Measurements
    source: str
    px_per_mm: float
    round_decimals: int
    mirror_tolerance: float
    alpha_min: int
    saturation_min: float
    hue_tolerance_deg: float
    line_reach_mm: float
    line_pixels_min: int
    junction_clear_px: float
    fit_trim_px: float
    same_point_mm: float
    dot_colour: dict[str, int]
    dot_size_px: dict[str, int]

    @property
    def base_px(self) -> tuple[float, float]:
        """Length and width of the base in the images."""
        base = self.measurements.bases[self.base_size]
        return base.length_mm * self.px_per_mm, base.width_mm * self.px_per_mm

    @property
    def token_px(self) -> tuple[float, float]:
        """Length and width of the token in the images."""
        inset = 2 * self.measurements.bases[self.base_size].token_inset_mm * self.px_per_mm
        length, width = self.base_px
        return length - inset, width - inset


@dataclass(frozen=True)
class HullMeasurement:
    """Points as token fractions (fx 0 rear to 1 front, fy 0 right to 1 left).

    Empty when the images do not show four lines or four dots; the counts say what was found.
    """

    lines: int
    dots: int
    # ``front`` and ``rear``, or ``left`` and ``right``: where the two arc lines on that part of the ship meet.
    inner_points: dict[str, Fraction2] = field(default_factory=dict)
    arc_points: dict[str, Fraction2] = field(default_factory=dict)
    targeting_points: dict[str, Fraction2] = field(default_factory=dict)


def load_sources(path: Path = SOURCES) -> dict:
    with path.open("rb") as f:
        return tomllib.load(f)


def load_settings(sources: dict, base_size: str) -> MeasureSettings:
    with warnings.catch_warnings():
        warnings.simplefilter("ignore", UnconfirmedMeasurementWarning)
        measurements = load_measurements()
    return MeasureSettings(base_size=base_size, measurements=measurements, **sources["settings"])


# --- Pixels and token fractions. The token is centred in both images. ---


def _centre(size: tuple[int, int]) -> Pixel:
    return (size[0] - 1) / 2, (size[1] - 1) / 2


def _fraction(p: Iterable[float], size: tuple[int, int], s: MeasureSettings) -> Fraction2:
    (x, y), (cx, cy), (length, width) = p, _centre(size), s.token_px
    fx, fy = 0.5 + (cy - y) / length, 0.5 + (cx - x) / width
    return round(float(fx), s.round_decimals) + 0.0, round(float(fy), s.round_decimals) + 0.0  # + 0.0: no -0.0


def _pixel(f: Fraction2, size: tuple[int, int], s: MeasureSettings) -> Pixel:
    (cx, cy), (length, width) = _centre(size), s.token_px
    return cx + (0.5 - f[1]) * width, cy + (0.5 - f[0]) * length


def _groups(mask: np.ndarray) -> list[np.ndarray]:
    """The connected groups of set pixels (diagonals connect), each an array of (x, y)."""
    ys, xs = np.nonzero(mask)
    left = set(zip(xs.tolist(), ys.tolist()))
    groups = []
    while left:
        todo = [left.pop()]
        group = []
        while todo:
            x, y = todo.pop()
            group.append((x, y))
            near = {(x + dx, y + dy) for dx in (-1, 0, 1) for dy in (-1, 0, 1)} & left
            left -= near
            todo.extend(near)
        groups.append(np.array(group))
    return groups


# --- Arc lines ---


def _hues(rgb: np.ndarray) -> np.ndarray:
    return np.array([colorsys.rgb_to_hsv(*pixel)[0] * 360 for pixel in rgb / 255])


def _line_mask(overlay: Image.Image, s: MeasureSettings) -> np.ndarray:
    """The pixels of the arc lines: strongly coloured, of the image's main line colour, near the base."""
    a = np.asarray(overlay.convert("RGBA")).astype(float)
    high, low = a[..., :3].max(axis=2), a[..., :3].min(axis=2)
    mask = (a[..., 3] >= s.alpha_min) & (high - low >= s.saturation_min * np.maximum(high, 1))
    ys, xs = np.indices(mask.shape)
    (cx, cy), (length, width) = _centre(overlay.size), s.base_px
    beyond = np.hypot(np.maximum(abs(xs - cx) - width / 2, 0), np.maximum(abs(ys - cy) - length / 2, 0))
    mask &= beyond <= s.line_reach_mm * s.px_per_mm
    if not mask.any():
        return mask
    hues = _hues(a[mask][:, :3])

    def off(hue: float) -> np.ndarray:
        return abs((hues - hue + 180) % 360 - 180)

    main = max(np.unique(hues.round()), key=lambda h: np.count_nonzero(off(h) <= s.hue_tolerance_deg))
    mask[mask] = off(main) <= s.hue_tolerance_deg
    return mask


def _count_lines(mask: np.ndarray, s: MeasureSettings) -> int:
    """How many lines cross the token's edge."""
    ys, xs = np.indices(mask.shape)
    (cx, cy), (length, width) = _centre(mask.shape[::-1]), s.token_px
    outside = np.maximum(abs(xs - cx) - width / 2, abs(ys - cy) - length / 2)
    return len(_groups(mask & (abs(outside) <= 1)))


def _fit(points: np.ndarray, weights: np.ndarray, s: MeasureSettings) -> Line | None:
    """The line through most of the points: least squares, dropping the points far from it."""
    keep = np.ones(len(points), dtype=bool)
    while keep.sum() >= s.line_pixels_min:
        centre = np.average(points[keep], axis=0, weights=weights[keep])
        d = points[keep] - centre
        direction = np.linalg.eigh((d * weights[keep, None]).T @ d)[1][:, 1]
        distance = abs((points - centre) @ np.array([-direction[1], direction[0]]))
        limit = max(s.fit_trim_px, 2 * float(np.median(distance[keep])))
        better = keep & (distance <= limit)
        if better.sum() == keep.sum():
            return centre, direction
        keep = better
    return None


def _meet(a: Line, b: Line) -> np.ndarray:
    (p, d), (q, e) = a, b
    t = np.linalg.solve(np.column_stack((d, -e)), q - p)[0]
    return p + t * d


def _arc_lines(overlay: Image.Image, mask: np.ndarray, s: MeasureSettings) -> dict[tuple[str, str], Line]:
    """The fitted line of each (end, side) that can be fitted."""
    ys, xs = np.nonzero(mask)
    points = np.column_stack((xs, ys)).astype(float)
    weights = np.asarray(overlay.convert("RGBA"))[mask][:, 3].astype(float)
    dx = points[:, 0] - _centre(overlay.size)[0]
    clear = s.junction_clear_px
    lines = {}
    for side, out in zip(SIDES, (-dx, dx)):
        # Closest to the centre line, past any line along it, the side's two lines are nearest each other.
        near = points[(out > clear) & (out <= 2 * clear), 1]
        if not len(near):
            continue
        middle = (near.min() + near.max()) / 2
        for end, ahead in zip(ENDS, (middle - points[:, 1], points[:, 1] - middle)):
            chosen = (out > clear) & (ahead > clear)
            line = _fit(points[chosen], weights[chosen], s)
            if line is not None:
                lines[end, side] = line
    return lines


def _edge_point(inner: np.ndarray, line: Line, side: str, size: tuple[int, int], s: MeasureSettings) -> np.ndarray:
    """Where the line from ``inner`` out to ``side`` crosses the token's edge."""
    direction = line[1]
    if (direction[0] > 0) != (side == "right"):
        direction = -direction
    length, width = s.token_px
    half = np.array([width, length]) / 2
    edge = np.array(_centre(size)) + np.where(direction > 0, half, -half)
    with np.errstate(divide="ignore"):
        return inner + direction * np.min((edge - inner) / direction)


def _measure_arcs(overlay: Image.Image, s: MeasureSettings) -> tuple[int, dict, dict]:
    mask = _line_mask(overlay, s)
    count = _count_lines(mask, s)
    lines = _arc_lines(overlay, mask, s)
    if count != len(ENDS) * len(SIDES) or len(lines) != count:
        return count if count != len(ENDS) * len(SIDES) else len(lines), {}, {}
    inner = {end: _meet(lines[end, "left"], lines[end, "right"]) for end in ENDS}
    ahead = inner["rear"][1] - inner["front"][1]  # y runs down
    if np.hypot(*(inner["front"] - inner["rear"])) <= s.same_point_mm * s.px_per_mm:
        inner = dict.fromkeys(ENDS, (inner["front"] + inner["rear"]) / 2)
    elif ahead < 0:
        # The front lines would meet behind the rear ones: they stop before that, at a line across the ship.
        inner = {side: _meet(lines["front", side], lines["rear", side]) for side in SIDES}
    arcs = {}
    for end in ENDS:
        for side in SIDES:
            name = f"{end}_{side}"
            arcs[name] = _edge_point(inner[inner_point_of(name, inner)], lines[end, side], side, overlay.size, s)
    return (count, {k: _fraction(p, overlay.size, s) for k, p in inner.items()},
            {k: _fraction(p, overlay.size, s) for k, p in arcs.items()})


# --- Targeting points ---


def _measure_dots(base: Image.Image, s: MeasureSettings) -> tuple[int, dict]:
    red, green, blue = np.moveaxis(np.asarray(base.convert("RGBA")).astype(float)[..., :3], 2, 0)
    yellow = np.minimum(red, green) - blue
    mask = (yellow >= s.dot_colour["yellow_min"]) & (abs(red - green) <= s.dot_colour["red_green_max"])
    dots = []
    for group in _groups(mask):
        spans = np.ptp(group, axis=0) + 1
        if s.dot_size_px["min"] <= spans.min() and spans.max() <= s.dot_size_px["max"]:
            dots.append(np.average(group, axis=0, weights=yellow[group[:, 1], group[:, 0]]))
    if len(dots) != len(ENDS) + len(SIDES):
        return len(dots), {}
    front, *beside, rear = sorted(dots, key=lambda p: p[1])
    left, right = sorted(beside, key=lambda p: p[0])
    found = {"front": front, "left": left, "right": right, "rear": rear}
    return len(dots), {zone: _fraction(p, base.size, s) for zone, p in found.items()}


# --- One hull ---


def measure_hull(overlay: Image.Image, base: Image.Image, settings: MeasureSettings) -> HullMeasurement:
    lines, inner, arcs = _measure_arcs(overlay, settings)
    dots, targeting = _measure_dots(base, settings)
    return HullMeasurement(lines, dots, inner, arcs, targeting)


def check_measurement(m: HullMeasurement, settings: MeasureSettings) -> list[str]:
    """What is wrong with a measurement; empty when it is sound."""
    problems = []
    if not m.arc_points:
        problems.append(f"found {m.lines} arc lines, not {len(ENDS) * len(SIDES)}")
    if not m.targeting_points:
        problems.append(f"found {m.dots} dots, not {len(ENDS) + len(SIDES)}")
    if problems:
        return problems
    pairs = [(f"{end}_left", f"{end}_right", m.arc_points) for end in ENDS]
    if set(SIDES) <= set(m.inner_points):
        pairs.append(("inner left", "inner right", {f"inner {side}": m.inner_points[side] for side in SIDES}))
    for left, right, points in pairs:
        (lx, ly), (rx, ry) = points[left], points[right]
        off = max(abs(lx - rx), abs(ly - (1 - ry)))
        if off > settings.mirror_tolerance:
            problems.append(f"{left} and {right} do not mirror each other: {off:.3f} apart")
    shape = ShipShape.build(
        ShipGeometry("measured", "measured", "measured", settings.base_size,
                     m.inner_points, m.arc_points, m.targeting_points), settings.measurements)
    for zone, point in shape.targeting.items():
        if not point_in_polygon(point, shape.zones[zone], settings.measurements.epsilon_mm):
            problems.append(f"the {zone} targeting point is outside the {zone} hull zone")
    return problems


def same_piece(build_file: str, overlay: str, base_image: str) -> bool:
    """Whether a piece of the module uses both images."""
    pieces = re.findall(r"<VASSAL\.build\.widget\.PieceSlot\b.*?</VASSAL\.build\.widget\.PieceSlot>", build_file, re.S)
    names = [set(re.split(r"[,;/\\\t>]", piece)) for piece in pieces]
    return any({overlay, base_image} <= found for found in names)


GEOMETRY_FILE = """\
# Ship token geometry, one file per hull; a new card of the hull is one more name in ``cards``.
# Points are fractions of the printed token:
#   fx = 0 at the rear edge, 1 at the front edge; fy = 0 at the right edge, 1 at the left edge.
# Arc lines run from an inner point ({inner}) out to a point on the token edge.
# Written by tools/measure_ship_geometry.py: change tools/ship_geometry_sources.toml and run it again.
# ``confirmed`` stays false: these are measured from fan-made images, not from the real token.
"""


def geometry_toml(hull: str, source: dict, m: HullMeasurement, origin: str, existing_cards: Iterable[str]) -> str:
    """The geometry file's text. Lists only the hull's cards that have a card file."""
    known = set(existing_cards)
    cards = "".join(f'    "{c}",\n' for c in source["cards"] if c in known)
    head = GEOMETRY_FILE.format(inner=" or ".join(m.inner_points))
    out = [head, f'hull = "{hull}"\n', f"cards = [\n{cards}]\n" if cards else "cards = []\n"]
    if "art" in source:
        out.append(f'art = "{source["art"]}"  # the hull whose drawing it uses\n')
    out.append(f'source = "{origin}"\nbase_size = "{source["base_size"]}"\nconfirmed = false\n')
    for table in ("inner_points", "arc_points", "targeting_points"):
        out.append(f"\n[{table}]\n")
        out.extend(f"{name} = [{fx}, {fy}]\n" for name, (fx, fy) in getattr(m, table).items())
    return "".join(out)


def preview(base: Image.Image, m: HullMeasurement, s: MeasureSettings, scale: int) -> Image.Image:
    """The base image enlarged, with the token edge, the measured lines and the measured points over it."""
    picture = base.convert("RGBA").resize((base.width * scale, base.height * scale), Image.Resampling.NEAREST)
    draw = ImageDraw.Draw(picture)

    def at(f: Fraction2) -> Pixel:
        x, y = _pixel(f, base.size, s)
        return (x + 0.5) * scale, (y + 0.5) * scale

    draw.rectangle((*at((1.0, 1.0)), *at((0.0, 0.0))), outline="cyan")
    if m.inner_points:
        draw.line([at(p) for p in m.inner_points.values()], fill="white")
    for name, point in m.arc_points.items():
        draw.line([at(m.inner_points[inner_point_of(name, m.inner_points)]), at(point)], fill="magenta")
    for point in m.targeting_points.values():
        x, y = at(point)
        r = 1.5 * scale
        draw.ellipse((x - r, y - r, x + r, y + r), outline="magenta")
        draw.line((x - r, y, x + r, y), fill="magenta")
        draw.line((x, y - r, x, y + r), fill="magenta")
    return picture


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    parser.add_argument("--images", type=Path, required=True, help="folder with the module's images")
    parser.add_argument("--build-file", type=Path, required=True, help="the module's buildFile.xml")
    parser.add_argument("--hull", help="measure only this hull")
    parser.add_argument("--write", action="store_true", help="write armada/data/ship_geometry/<hull>.toml")
    parser.add_argument("--preview", type=Path, help="folder for pictures of the result (never commit them)")
    parser.add_argument("--preview-scale", type=int, default=4, help="how many times the previews are enlarged")
    args = parser.parse_args(argv)

    sources = load_sources()
    if args.hull and args.hull not in sources["hull"]:
        parser.error(f"no hull {args.hull!r} in {SOURCES.name}")
    build_file = args.build_file.read_text(encoding="utf-8")
    failed = 0
    for hull, source in sources["hull"].items():
        if args.hull not in (None, hull):
            continue
        settings = load_settings(sources, source["base_size"])
        base = Image.open(args.images / source["base_image"])
        m = measure_hull(Image.open(args.images / source["overlay"]), base, settings)
        problems = check_measurement(m, settings)
        if not same_piece(build_file, source["overlay"], source["base_image"]):
            problems.append(f"no piece of the module uses both {source['overlay']} and {source['base_image']}")
        print(f"{hull}: {'; '.join(problems) or 'ok'}")
        for table in ("inner_points", "arc_points", "targeting_points"):
            print("   ", table, *(f"{k}={v}" for k, v in getattr(m, table).items()))
        if args.preview:
            args.preview.mkdir(parents=True, exist_ok=True)
            preview(base, m, settings, args.preview_scale).save(args.preview / f"{hull}.png")
        if problems:
            failed += 1
        elif args.write:
            text = geometry_toml(hull, source, m, settings.source, ship_ids())
            (SHIP_GEOMETRY_DIR / f"{hull}.toml").write_text(text)
    return 1 if failed else 0


if __name__ == "__main__":
    sys.exit(main())
