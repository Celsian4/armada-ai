import dataclasses
import sys
from concurrent.futures import ThreadPoolExecutor

from hypothesis import given, settings
from hypothesis import strategies as st

from armada.geometry import maneuver
from armada.geometry.maneuver import (
    _tool_overlaps_final_uncached,
    clear_tool_overlap_cache,
    legal_clicks,
    tool_overlaps_final,
)
from armada.geometry.primitives import Pose
from armada.geometry.shapes import PlacedShip

from .conftest import STARTER_SHIPS
from .test_maneuver import ORIGIN

SPEED_CHART = {1: (2,), 2: (0, 1), 3: (0, 1, 2), 4: (0, 0, 1, 2)}


def _set_limit(monkeypatch, n):
    monkeypatch.setattr(maneuver, "_cache_limit", n)
    clear_tool_overlap_cache()


@settings(max_examples=60, deadline=None)
@given(
    sid=st.sampled_from(STARTER_SHIPS),
    x=st.floats(-400, 400),
    y=st.floats(-400, 400),
    heading=st.floats(-7, 7),
    speed=st.integers(1, 4),
    side=st.sampled_from(["left", "right"]),
    pick=st.integers(0, 10_000),
)
def test_cache_matches_uncached(shapes, m, sid, x, y, heading, speed, side, pick):
    clicks_all = legal_clicks(SPEED_CHART, speed)
    clicks = clicks_all[pick % len(clicks_all)]
    ship = PlacedShip(shapes[sid], Pose(x, y, heading))
    args = (ship, speed, clicks, side, m.tool, m.epsilon_mm)
    want = _tool_overlaps_final_uncached(*args)
    assert tool_overlaps_final(*args) == want
    assert tool_overlaps_final(*args) == want  # second call is a hit


def test_cache_respects_limit(shapes, m, monkeypatch):
    _set_limit(monkeypatch, 3)
    for i in range(5):
        tool_overlaps_final(PlacedShip(shapes["cr90-corvette-a"], Pose(float(i), 0.0, 0.0)), 2, (0, 0), "left", m.tool, m.epsilon_mm)
    assert len(maneuver._TOOL_OVERLAP_CACHE) == 3
    xs = [k[1] for k in maneuver._TOOL_OVERLAP_CACHE]
    assert xs == [2.0, 3.0, 4.0]  # the two oldest were evicted


def test_cache_hit_refreshes_recency(shapes, m, monkeypatch):
    _set_limit(monkeypatch, 2)
    def call(x):
        tool_overlaps_final(PlacedShip(shapes["cr90-corvette-a"], Pose(x, 0.0, 0.0)), 1, (0,), "left", m.tool, m.epsilon_mm)
    call(0.0)
    call(1.0)
    call(0.0)  # hit: 0.0 is now newest
    call(2.0)  # evicts 1.0
    assert [k[1] for k in maneuver._TOOL_OVERLAP_CACHE] == [0.0, 2.0]


def test_cache_limit_zero_disables(shapes, m, monkeypatch):
    _set_limit(monkeypatch, 0)
    ship = PlacedShip(shapes["cr90-corvette-a"], ORIGIN)
    args = (ship, 2, (0, 0), "left", m.tool, m.epsilon_mm)
    for _ in range(3):
        assert tool_overlaps_final(*args) == _tool_overlaps_final_uncached(*args)
    assert len(maneuver._TOOL_OVERLAP_CACHE) == 0


def test_cache_key_distinguishes_shapes_and_tools(shapes, m, monkeypatch):
    _set_limit(monkeypatch, 64)
    base = shapes["cr90-corvette-a"]
    wide = dataclasses.replace(base, width_mm=base.width_mm * 3)
    a, b = PlacedShip(base, ORIGIN), PlacedShip(wide, ORIGIN)
    cases = [(speed, (c,), side) for speed in (1,) for c in range(-2, 3) for side in ("left", "right")]
    for ship in (a, b, a, b):
        for speed, clicks, side in cases:
            args = (ship, speed, clicks, side, m.tool, m.epsilon_mm)
            assert tool_overlaps_final(*args) == _tool_overlaps_final_uncached(*args)
    # eps is part of the key: a large eps flips this case from overlapping to not
    args = (a, 1, (-2,), "left", m.tool, m.epsilon_mm)
    big = (a, 1, (-2,), "left", m.tool, 100.0)
    assert _tool_overlaps_final_uncached(*args) != _tool_overlaps_final_uncached(*big)
    for _ in range(2):
        for call in (args, big):
            assert tool_overlaps_final(*call) == _tool_overlaps_final_uncached(*call)
    # so is the tool: a much shorter start piece changes which side-courses overlap
    tool2 = dataclasses.replace(m.tool, start_length_mm=m.tool.start_length_mm * 0.01)
    flips = [
        (c, side)
        for c in range(-2, 3)
        for side in ("left", "right")
        if _tool_overlaps_final_uncached(a, 1, (c,), side, m.tool, m.epsilon_mm)
        != _tool_overlaps_final_uncached(a, 1, (c,), side, tool2, m.epsilon_mm)
    ]
    assert flips
    for _ in range(2):
        for tl in (m.tool, tool2):
            for c, side in flips:
                call = (a, 1, (c,), side, tl, m.epsilon_mm)
                assert tool_overlaps_final(*call) == _tool_overlaps_final_uncached(*call)


def test_cache_negative_zero_heading(shapes, m, monkeypatch):
    _set_limit(monkeypatch, 64)
    for heading in (-0.0, 0.0, -0.0):
        ship = PlacedShip(shapes["cr90-corvette-a"], Pose(0.0, 0.0, heading))
        for side in ("left", "right"):
            args = (ship, 1, (2,), side, m.tool, m.epsilon_mm)
            assert tool_overlaps_final(*args) == _tool_overlaps_final_uncached(*args)
    assert len(maneuver._TOOL_OVERLAP_CACHE) == 4  # -0.0 and 0.0 are separate exact inputs


def test_clear_tool_overlap_cache(shapes, m):
    tool_overlaps_final(PlacedShip(shapes["cr90-corvette-a"], ORIGIN), 1, (0,), "left", m.tool, m.epsilon_mm)
    assert len(maneuver._TOOL_OVERLAP_CACHE) > 0
    clear_tool_overlap_cache()
    assert len(maneuver._TOOL_OVERLAP_CACHE) == 0


def test_threads_can_share_the_cache(shapes, m, monkeypatch):
    """The website's bot threads share it: one looks an entry up while others push it out."""
    _set_limit(monkeypatch, 2)
    ships = [PlacedShip(shapes["cr90-corvette-a"], Pose(float(i), 0.0, 0.0)) for i in range(3)]
    calls = [(ship, 1, (c,), "left", m.tool, m.epsilon_mm) for ship in ships for c in (0, -2)]
    want = [_tool_overlaps_final_uncached(*args) for args in calls]
    assert len(set(want)) == 2  # both answers, so a mixed-up entry would show
    threads, rounds = 4, 1000

    def ask(offset):
        order = [(i + offset) % len(calls) for i in range(len(calls))]
        return all(tool_overlaps_final(*calls[i]) == want[i] for _ in range(rounds) for i in (*order, order[-1]))

    interval = sys.getswitchinterval()
    sys.setswitchinterval(1e-6)  # switch threads as often as Python can
    try:
        with ThreadPoolExecutor(threads) as pool:
            assert all(pool.map(ask, range(threads)))
    finally:
        sys.setswitchinterval(interval)
        size = len(maneuver._TOOL_OVERLAP_CACHE)
        clear_tool_overlap_cache()
    assert size <= 2
