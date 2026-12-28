import tomllib
import warnings

import pytest
import shapely

from armada.data import config
from armada.data.cards import load_ship_card, ship_ids
from armada.data.config import (
    PlayArea,
    UnconfirmedMeasurementWarning,
    load_measurements,
    load_obstacles,
    hull_index,
    load_ship_geometry,
    playable_ship_ids,
)
from armada.geometry.primitives import point_in_polygon, polygon_area
from armada.geometry.shapes import ZONES, ShipShape

STARTER_SHIPS = ["victory-ii-class-star-destroyer", "cr90-corvette-a", "nebulon-b-escort-frigate"]


def test_measurements_load_and_warn():
    with warnings.catch_warnings(record=True) as caught:
        warnings.simplefilter("always")
        m = load_measurements()
    assert any(issubclass(w.category, UnconfirmedMeasurementWarning) for w in caught)
    assert m.ruler.long_mm > m.ruler.medium_mm > m.ruler.close_mm > 0
    ends = m.distance.band_end_mm
    assert len(ends) == 5
    assert all(a < b for a, b in zip(ends, ends[1:]))
    assert set(m.bases) == {"small", "medium", "large"}
    assert m.epsilon_mm > 0


def test_play_area_presets():
    m = load_measurements()
    std = PlayArea.from_preset(m)
    assert std.name == m.default_play_area
    assert std.width_mm > std.depth_mm
    assert 0 <= std.setup_x0 < std.setup_x1 <= std.width_mm
    assert 0 <= std.setup_y0 < std.setup_y1 <= std.depth_mm
    core = PlayArea.from_preset(m, "core")
    assert (core.setup_x0, core.setup_x1) == (0.0, core.width_mm)
    assert (core.setup_y0, core.setup_y1) == (0.0, core.depth_mm)


def test_unknown_preset_raises():
    with pytest.raises(KeyError):
        PlayArea.from_preset(load_measurements(), "nope")


def test_custom_play_area():
    pa = PlayArea.custom(900.0, 600.0, setup_margin_x_mm=100.0)
    assert (pa.width_mm, pa.depth_mm) == (900.0, 600.0)
    assert (pa.setup_x0, pa.setup_x1) == (100.0, 800.0)
    assert (pa.setup_y0, pa.setup_y1) == (0.0, 600.0)
    with pytest.raises(ValueError):
        PlayArea.custom(100.0, 100.0, setup_margin_x_mm=60.0)


@pytest.mark.parametrize("ship_id", STARTER_SHIPS)
def test_ship_geometry_zones(ship_id):
    g = load_ship_geometry(ship_id)
    assert g.ship_id == ship_id
    assert set(g.arc_points) == {"front_left", "front_right", "rear_left", "rear_right"}
    assert set(g.inner_points) == {"front", "rear"}
    assert set(g.targeting_points) == {"front", "left", "right", "rear"}
    pts = [*g.inner_points.values(), *g.targeting_points.values(), *g.arc_points.values()]
    for fx, fy in pts:
        assert 0.0 <= fx <= 1.0 and 0.0 <= fy <= 1.0


GEOMETRY_FILES = sorted(config.SHIP_GEOMETRY_DIR.glob("*.toml"))
TOOL_SOURCES = config.DATA_DIR.parents[1] / "tools" / "ship_geometry_sources.toml"


@pytest.mark.parametrize("path", GEOMETRY_FILES, ids=lambda p: p.stem)
def test_every_hull_file_is_sound(path):
    """Read as a file, not through a card: some hulls have no card yet."""
    raw = tomllib.loads(path.read_text())
    sources = tomllib.loads(TOOL_SOURCES.read_text())
    m = load_measurements()
    points = {t: {k: tuple(v) for k, v in raw[t].items()} for t in ("inner_points", "arc_points", "targeting_points")}
    assert set(points["inner_points"]) in config.INNER_POINT_LAYOUTS
    shape = ShipShape.build(config.ShipGeometry(path.stem, path.stem, path.stem, raw["base_size"], **points), m)
    for zone in ZONES:
        assert polygon_area(shape.zones[zone]) > 0, zone
        hull_area = shapely.Polygon(shape.zones[zone]).convex_hull.area
        assert hull_area == pytest.approx(polygon_area(shape.zones[zone])), f"{zone} is not convex"
        assert point_in_polygon(shape.targeting[zone], shape.zones[zone], m.epsilon_mm), zone
    assert sum(polygon_area(z) for z in shape.zones.values()) == pytest.approx(polygon_area(shape.token))
    tolerance = sources["settings"]["mirror_tolerance"]
    pairs = [[points["arc_points"][f"{end}_{side}"] for side in ("left", "right")] for end in ("front", "rear")]
    if "left" in points["inner_points"]:
        pairs.append([points["inner_points"][side] for side in ("left", "right")])
    for (left_x, left_y), (right_x, right_y) in pairs:
        assert left_x == pytest.approx(right_x, abs=tolerance)
        assert left_y == pytest.approx(1 - right_y, abs=tolerance)
    # Fails when a card file was added and the measuring tool was not run again.
    assert raw["cards"] == [c for c in sources["hull"][path.stem]["cards"] if c in ship_ids()]
    for card_id in raw["cards"]:
        assert load_ship_card(card_id).size == raw["base_size"], card_id


def test_hull_files_are_the_sources_hulls():
    assert {p.stem for p in GEOMETRY_FILES} == set(tomllib.loads(TOOL_SOURCES.read_text())["hull"])


def test_geometry_found_by_card():
    g = load_ship_geometry("cr90-corvette-a")
    assert (g.hull, g.ship_id) == ("cr90", "cr90-corvette-a")


def test_two_cards_share_a_hull():
    a, b = load_ship_geometry("cr90-corvette-a"), load_ship_geometry("cr90-corvette-b")
    assert b.ship_id == "cr90-corvette-b"
    assert (a.hull, a.base_size, a.inner_points, a.arc_points, a.targeting_points) == (
        b.hull, b.base_size, b.inner_points, b.arc_points, b.targeting_points)


def test_playable_ships_are_the_cards_hulls_list():
    assert playable_ship_ids() == sorted(hull_index())
    assert {*STARTER_SHIPS, "cr90-corvette-b", "nebulon-b-support-refit",
            "victory-i-class-star-destroyer"} <= set(playable_ship_ids())


@pytest.fixture
def geometry_dir(tmp_path, monkeypatch):
    """An empty geometry folder in place of the packaged one, with nothing cached."""
    monkeypatch.setattr(config, "SHIP_GEOMETRY_DIR", tmp_path)
    hull_index.cache_clear()
    load_ship_geometry.cache_clear()
    yield tmp_path
    hull_index.cache_clear()
    load_ship_geometry.cache_clear()


def _hull_file(folder, hull, cards, art=None):
    """A hull file with ``cr90``'s points, listing ``cards``."""
    packaged = (config.DATA_DIR / "ship_geometry" / "cr90.toml").read_text()
    points = packaged[packaged.index("[inner_points]"):]
    head = f'hull = "{hull}"\ncards = {list(cards)!r}\nbase_size = "small"\n'
    if art:
        head += f'art = "{art}"\n'
    (folder / f"{hull}.toml").write_text(head + points)


def test_card_in_two_hulls_is_an_error(geometry_dir):
    _hull_file(geometry_dir, "one", ["cr90-corvette-a"])
    _hull_file(geometry_dir, "two", ["cr90-corvette-a"])
    with pytest.raises(ValueError) as error:
        load_ship_geometry("cr90-corvette-a")
    for part in ("cr90-corvette-a", "one.toml", "two.toml"):
        assert part in str(error.value)


def test_hull_card_without_card_file_is_an_error(geometry_dir):
    _hull_file(geometry_dir, "one", ["cr90-corvette-a", "a-ship-with-no-card"])
    with pytest.raises(ValueError) as error:
        playable_ship_ids()
    assert "a-ship-with-no-card" in str(error.value) and "one.toml" in str(error.value)


def test_hull_that_is_not_its_files_name_is_an_error(geometry_dir):
    _hull_file(geometry_dir, "one", ["cr90-corvette-a"])
    (geometry_dir / "one.toml").rename(geometry_dir / "other.toml")
    with pytest.raises(ValueError, match="other.toml"):
        hull_index()


@pytest.mark.parametrize("key", ["hull", "cards"])
def test_hull_file_without_a_key_is_an_error_naming_the_file(geometry_dir, key):
    _hull_file(geometry_dir, "one", ["cr90-corvette-a"])
    path = geometry_dir / "one.toml"
    path.write_text("\n".join(line for line in path.read_text().split("\n") if not line.startswith(f"{key} =")))
    with pytest.raises(ValueError, match=f"one.toml: {key} is missing"):
        hull_index()


def _with_inner_points(folder, names):
    """A hull file, "one", whose inner points have these names."""
    _hull_file(folder, "one", ["cr90-corvette-a"])
    path = folder / "one.toml"
    head, rest = path.read_text().split("[inner_points]")
    points = "".join(f"{name} = [0.5, 0.{4 + i}]\n" for i, name in enumerate(names))
    path.write_text(f"{head}[inner_points]\n{points}\n{rest[rest.index('[arc_points]'):]}")


@pytest.mark.parametrize("names", [("front", "rear"), ("right", "left")])
def test_inner_points_lie_along_or_across_the_ship(geometry_dir, names):
    _with_inner_points(geometry_dir, names)
    assert load_ship_geometry("cr90-corvette-a").inner_points == {names[0]: (0.5, 0.4), names[1]: (0.5, 0.5)}


@pytest.mark.parametrize("names", [
    ("front", "left"), ("front",), ("left",), ("front", "rear", "left"), ("front", "rear", "left", "right"),
    ("top", "bottom"), ()])
def test_other_inner_points_are_an_error(geometry_dir, names):
    _with_inner_points(geometry_dir, names)
    with pytest.raises(ValueError, match="one.toml.*inner_points"):
        load_ship_geometry("cr90-corvette-a")


def test_unlisted_card_raises_keyerror_naming_it(geometry_dir):
    _hull_file(geometry_dir, "one", ["cr90-corvette-a"])
    with pytest.raises(KeyError, match="victory-ii-class-star-destroyer"):
        load_ship_geometry("victory-ii-class-star-destroyer")
    assert playable_ship_ids() == ["cr90-corvette-a"]  # a card no hull lists is just not playable


def test_art_defaults_to_hull_and_can_be_named(geometry_dir):
    _hull_file(geometry_dir, "plain", ["cr90-corvette-a"])
    _hull_file(geometry_dir, "borrowed", ["cr90-corvette-b"], art="plain")
    assert load_ship_geometry("cr90-corvette-a").art == "plain"
    assert load_ship_geometry("cr90-corvette-b").art == "plain"
    assert load_ship_geometry("cr90-corvette-b").hull == "borrowed"


def test_obstacles_load():
    obs = load_obstacles()
    assert obs
    for spec in obs.values():
        assert spec.pieces or spec.radius_mm


def test_load_performance():
    from armada.data.config import load_performance

    p = load_performance()
    assert p.modules == ("primitives", "arcs", "ranges", "sight", "overlap", "maneuver")
    assert "batch" not in p.modules
    assert p.extra_compile_args == ("-ffp-contract=off",)
    assert p.forbidden_flags == ("-ffast-math", "-Ofast", "-ffp-contract=fast", "-ffp-contract=on")
    assert p.refuse_platforms == ()
    assert p.tool_overlap_cache_entries == 4096
    assert p.attack_targets_cache_entries > 0
    assert p.squadron_targets_cache_entries > 0
    assert p.engagement_cache_entries > 0


@pytest.mark.parametrize("key", ("tool_overlap_entries", "attack_targets_entries", "squadron_targets_entries",
                                 "engagement_entries"))
def test_load_performance_rejects_negative_cache_entries(tmp_path, key):
    import re

    from armada.data.config import DATA_DIR, load_performance

    text, n = re.subn(rf"^{key} = \d+", f"{key} = -1", (DATA_DIR / "performance.toml").read_text(), flags=re.M)
    assert n == 1
    bad = tmp_path / "performance.toml"
    bad.write_text(text)
    with pytest.raises(ValueError, match=key):
        load_performance(bad)
