import warnings

import pytest

from armada.data.config import (
    PlayArea,
    UnconfirmedMeasurementWarning,
    load_measurements,
    load_obstacles,
    load_ship_geometry,
)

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


def test_obstacles_load():
    obs = load_obstacles()
    assert obs
    for spec in obs.values():
        assert spec.pieces or spec.radius_mm


def test_load_performance():
    from armada.data.config import load_performance

    p = load_performance()
    assert p.modules == ("primitives", "shapes", "arcs", "ranges", "sight", "overlap", "maneuver")
    assert "batch" not in p.modules
    assert p.extra_compile_args == ("-ffp-contract=off",)
    assert p.forbidden_flags == ("-ffast-math", "-Ofast", "-ffp-contract=fast", "-ffp-contract=on")
    assert p.refuse_platforms == ()
    assert p.tool_overlap_cache_entries == 4096


def test_load_performance_rejects_negative_cache_entries(tmp_path):
    import pytest

    from armada.data.config import DATA_DIR, load_performance

    text = (DATA_DIR / "performance.toml").read_text().replace("tool_overlap_entries = 4096", "tool_overlap_entries = -1")
    bad = tmp_path / "performance.toml"
    bad.write_text(text)
    with pytest.raises(ValueError, match="tool_overlap_entries"):
        load_performance(bad)
