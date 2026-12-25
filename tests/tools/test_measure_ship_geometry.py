"""The measuring tool on drawn images: no file of the Vassal module is needed."""

import importlib.util
import sys
from dataclasses import replace
from pathlib import Path

import pytest

np = pytest.importorskip("numpy")
pytest.importorskip("PIL")
from PIL import Image, ImageDraw  # noqa: E402

TOOL = Path(__file__).resolve().parents[2] / "tools" / "measure_ship_geometry.py"
_spec = importlib.util.spec_from_file_location("measure_ship_geometry", TOOL)
tool = importlib.util.module_from_spec(_spec)
sys.modules[_spec.name] = tool
_spec.loader.exec_module(tool)

SIZE = "medium"
LINE = (0, 199, 0, 190)
OTHER_LINE = (0, 0, 230, 190)
YELLOW = (255, 255, 0, 255)

ONE_POINT = {"front": (0.55, 0.5), "rear": (0.55, 0.5)}
ARCS = {"front_left": (0.8, 1.0), "front_right": (0.8, 0.0), "rear_left": (0.2, 1.0), "rear_right": (0.2, 0.0)}
TARGETS = {"front": (0.9, 0.5), "left": (0.5, 0.85), "right": (0.5, 0.15), "rear": (0.1, 0.5)}


@pytest.fixture(scope="module")
def settings():
    return tool.load_settings(tool.load_sources(), SIZE)


def _pixel(settings, fraction, image_size):
    """The pixel position of a token fraction, in an image centred on the base."""
    length, width = settings.token_px
    return ((image_size[0] - 1) / 2 + (0.5 - fraction[1]) * width,
            (image_size[1] - 1) / 2 + (0.5 - fraction[0]) * length)


def _beyond(a, b, times):
    return (a[0] + (b[0] - a[0]) * times, a[1] + (b[1] - a[1]) * times)


def _overlay(settings, segments):
    """An overlay with ``segments`` of (from, to, colour), in token fractions."""
    size = (701, 801)
    image = Image.new("RGBA", size, (0, 0, 0, 51))
    ys, xs = np.indices(size[::-1])
    for a, b, colour in segments:
        (ax, ay), (bx, by) = (_pixel(settings, p, size) for p in (a, b))
        along = ((xs - ax) * (bx - ax) + (ys - ay) * (by - ay)) / ((bx - ax) ** 2 + (by - ay) ** 2)
        along = along.clip(0, 1)
        distance = np.hypot(xs - ax - along * (bx - ax), ys - ay - along * (by - ay))
        layer = Image.new("RGBA", size, colour)  # one pixel wide, with smooth edges as in the module
        layer.putalpha(Image.fromarray(((1 - distance).clip(0, 1) * colour[3]).astype(np.uint8)))
        image.alpha_composite(layer)
    return image


def _arc_segments(inner, arcs, names=tuple(ARCS)):
    return [(inner[n.split("_")[0]], _beyond(inner[n.split("_")[0]], arcs[n], 1.5), LINE) for n in names]


def _base(settings, targets):
    image = Image.new("RGBA", (189, 283), (0, 0, 0, 255))
    draw = ImageDraw.Draw(image)
    for fraction in targets:
        x, y = (round(v) for v in _pixel(settings, fraction, image.size))
        draw.rectangle((x - 1, y - 1, x + 1, y + 1), fill=YELLOW)
    draw.rectangle((36, 42, 57, 63), outline=(255, 0, 0, 255), width=2)
    draw.rectangle((130, 42, 151, 63), outline=YELLOW, width=2)
    return image


def _measure(settings, inner=ONE_POINT, arcs=ARCS, targets=TARGETS, extra=()):
    overlay = _overlay(settings, [*_arc_segments(inner, arcs), *extra])
    return tool.measure_hull(overlay, _base(settings, targets.values()), settings)


def _close(points, expected, tolerance):
    assert set(points) == set(expected)
    for name, point in expected.items():
        assert points[name] == pytest.approx(point, abs=tolerance), name


def test_four_lines_from_one_point(settings):
    m = _measure(settings)
    step = 10**-settings.round_decimals
    _close(m.arc_points, ARCS, step)
    _close(m.inner_points, ONE_POINT, step)
    assert m.inner_points["front"] == m.inner_points["rear"]
    assert tool.check_measurement(m, settings) == []


def test_two_inner_points_joined_by_a_centre_line(settings):
    inner = {"front": (0.65, 0.5), "rear": (0.4, 0.5)}
    m = _measure(settings, inner=inner, extra=[(inner["front"], inner["rear"], LINE)])
    _close(m.inner_points, inner, 10**-settings.round_decimals)
    _close(m.arc_points, ARCS, 10**-settings.round_decimals)
    assert tool.check_measurement(m, settings) == []


def _crosswise(settings, left, right):
    """Two inner points side by side, joined by a crosswise line."""
    corner = {"front_left": left, "front_right": right, "rear_left": left, "rear_right": right}
    segments = [(corner[n], _beyond(corner[n], ARCS[n], 1.5), LINE) for n in ARCS]
    overlay = _overlay(settings, [*segments, (left, right, LINE)])
    return tool.measure_hull(overlay, _base(settings, TARGETS.values()), settings)


@pytest.mark.parametrize("half_gap", [0.03, 0.1])
def test_two_inner_points_joined_by_a_crosswise_line(settings, half_gap):
    inner = {"left": (0.5, 0.5 + half_gap), "right": (0.5, 0.5 - half_gap)}
    m = _crosswise(settings, **inner)
    _close(m.inner_points, inner, 10**-settings.round_decimals)
    _close(m.arc_points, ARCS, 10**-settings.round_decimals)
    assert tool.check_measurement(m, settings) == []


def test_check_reports_inner_points_that_do_not_mirror(settings):
    m = _crosswise(settings, (0.5, 0.6), (0.5, 0.4))
    moved = replace(m, inner_points=m.inner_points | {"left": (0.5 + 3 * settings.mirror_tolerance, 0.6)})
    problems = tool.check_measurement(moved, settings)
    assert len(problems) == 1 and "inner" in problems[0] and "mirror" in problems[0]


def test_lines_may_leave_through_the_front_edge(settings):
    arcs = ARCS | {"front_left": (1.0, 0.9), "front_right": (1.0, 0.1)}
    _close(_measure(settings, arcs=arcs).arc_points, arcs, 10**-settings.round_decimals)


def test_short_line_of_another_colour_is_ignored(settings):
    plain = _measure(settings)
    extra = _measure(settings, extra=[((0.35, 0.2), (0.35, 0.8), OTHER_LINE)])
    assert extra == plain


def test_dots_give_targeting_points_by_position(settings):
    m = _measure(settings)
    length, width = settings.token_px
    for name, expected in TARGETS.items():
        assert m.targeting_points[name][0] == pytest.approx(expected[0], abs=1 / length)
        assert m.targeting_points[name][1] == pytest.approx(expected[1], abs=1 / width)


def test_check_reports_left_right_mismatch(settings):
    m = _measure(settings, arcs=ARCS | {"front_left": (0.8 + 3 * settings.mirror_tolerance, 1.0)})
    problems = tool.check_measurement(m, settings)
    assert len(problems) == 1 and "front_left" in problems[0] and "mirror" in problems[0]


def test_check_reports_targeting_point_outside_its_zone(settings):
    m = _measure(settings)
    moved = replace(m, targeting_points=m.targeting_points | {"front": m.targeting_points["left"]})
    problems = tool.check_measurement(moved, settings)
    assert len(problems) == 1 and "front" in problems[0] and "outside" in problems[0]


@pytest.mark.parametrize("targets", [
    {k: v for k, v in TARGETS.items() if k != "rear"}, TARGETS | {"extra": (0.3, 0.7)}])
def test_check_reports_wrong_number_of_dots(settings, targets):
    problems = tool.check_measurement(_measure(settings, targets=targets), settings)
    assert any(f"{len(targets)} dots" in p for p in problems)


@pytest.mark.parametrize("change", [-1, 1])
def test_check_reports_wrong_number_of_lines(settings, change):
    segments = _arc_segments(ONE_POINT, ARCS)
    segments = segments[:-1] if change < 0 else [*segments, (ONE_POINT["front"], (1.2, 0.5), LINE)]
    m = tool.measure_hull(_overlay(settings, segments), _base(settings, TARGETS.values()), settings)
    assert any(f"{4 + change} arc lines" in p for p in tool.check_measurement(m, settings))


def test_build_file_check_wants_both_images_in_one_piece():
    xml = ('<r><VASSAL.build.widget.PieceSlot entryName="A">x;,arcs_a.png;y;ship_a noFade.png,ship_a yesFade.png;'
           '</VASSAL.build.widget.PieceSlot><VASSAL.build.widget.PieceSlot entryName="B">,arcs_b.png;'
           'ship_b noFade.png</VASSAL.build.widget.PieceSlot></r>')
    assert tool.same_piece(xml, "arcs_a.png", "ship_a yesFade.png")
    assert not tool.same_piece(xml, "arcs_a.png", "ship_b noFade.png")


def test_written_file_lists_only_cards_that_exist(settings, tmp_path):
    import tomllib

    m = _measure(settings)
    source = {"base_size": SIZE, "cards": ["cr90-corvette-a", "a-ship-with-no-card"], "art": "other"}
    raw = tomllib.loads(tool.geometry_toml("some-hull", source, m, "a-source", ["cr90-corvette-a"]))
    assert raw["cards"] == ["cr90-corvette-a"]
    assert (raw["hull"], raw["art"], raw["source"], raw["base_size"], raw["confirmed"]) == (
        "some-hull", "other", "a-source", SIZE, False)
    for table in ("inner_points", "arc_points", "targeting_points"):
        assert {k: tuple(v) for k, v in raw[table].items()} == getattr(m, table)


def test_written_file_keeps_crosswise_inner_points(settings):
    import tomllib

    m = _crosswise(settings, (0.5, 0.6), (0.5, 0.4))
    text = tool.geometry_toml("some-hull", {"base_size": SIZE, "cards": []}, m, "a-source", [])
    assert {k: tuple(v) for k, v in tomllib.loads(text)["inner_points"].items()} == m.inner_points
    assert "(left or right)" in text


def test_preview_draws_a_crosswise_hull(settings):
    m = _crosswise(settings, (0.5, 0.6), (0.5, 0.4))
    base = _base(settings, TARGETS.values())
    picture = tool.preview(base, m, settings, 1)
    x, y = (round(v + 0.5) for v in _pixel(settings, (0.5, 0.55), base.size))
    assert (255, 255, 255, 255) in {picture.getpixel((x, y + d)) for d in (-1, 0, 1)}  # the line between the two
