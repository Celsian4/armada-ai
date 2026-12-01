"""Speed benchmarks. Run with: pytest tests/geometry/test_benchmarks.py --benchmark-only

Set ARMADA_ENFORCE_BENCH=1 to fail when a query is slower than its target x tolerance.
World shapes are rebuilt for every call (cold cache), as they would be for a new game state.
"""

import math
import os
import tomllib

import pytest

from armada.data.cards import load_ship_card
from armada.data.config import DATA_DIR
from armada.geometry.arcs import in_arc
from armada.geometry.batch import all_final_poses
from armada.geometry.maneuver import final_pose
from armada.geometry.primitives import Pose
from armada.geometry.ranges import attack_range
from armada.geometry.shapes import ZONES, Obstacle, PlacedShip
from armada.geometry.sight import line_of_sight

with (DATA_DIR / "benchmark_targets.toml").open("rb") as f:
    TARGETS = tomllib.load(f)


def check(benchmark, name):
    if os.environ.get("ARMADA_ENFORCE_BENCH") != "1" or benchmark.stats is None:
        return
    mean_us = benchmark.stats.stats.mean * 1e6
    assert mean_us <= TARGETS["targets_us"][name] * TARGETS["tolerance"], f"{name}: {mean_us:.1f} us"


@pytest.fixture
def scene(shapes):
    vsd, cr90, neb = (shapes[k] for k in ("victory-ii-class-star-destroyer", "cr90-corvette-a", "nebulon-b-escort-frigate"))
    enemies = [(cr90 if i % 2 else neb, Pose(400.0 + 60 * i, 250.0 + 40 * (i % 3), math.pi)) for i in range(6)]
    others = [(cr90, Pose(150.0 + 70 * i, 600.0, 0.3)) for i in range(10)]
    obstacles = [
        Obstacle("o", "asteroid", (((x, 450.0), (x + 30, 450.0), (x + 30, 480.0), (x, 480.0)),), None)
        for x in range(100, 700, 100)
    ]
    return vsd, (Pose(300.0, 300.0, 0.0)), enemies, others, obstacles


def test_bench_arc_and_range(benchmark, scene, m):
    vsd, pose, enemies, _, _ = scene
    eshape, epose = enemies[0]

    def run():
        a, d = PlacedShip(vsd, pose), PlacedShip(eshape, epose)
        if in_arc(a, "front", (d, "front"), m.epsilon_mm):
            attack_range(a, "front", (d, "front"), m)

    benchmark(run)
    check(benchmark, "arc_and_range")


def test_bench_line_of_sight(benchmark, scene, m):
    vsd, pose, enemies, others, obstacles = scene
    eshape, epose = enemies[1]

    def run():
        a, d = PlacedShip(vsd, pose), PlacedShip(eshape, epose)
        ships = [PlacedShip(s, p) for s, p in others]
        line_of_sight(a, "front", (d, "front"), ships, obstacles, m.epsilon_mm)

    benchmark(run)
    check(benchmark, "line_of_sight")


def test_bench_final_pose(benchmark, scene, m):
    vsd, pose, *_ = scene
    benchmark(lambda: final_pose(PlacedShip(vsd, pose), 2, (0, 1), "left", m.tool))
    check(benchmark, "final_pose")


def test_bench_all_poses_one_speed(benchmark, shapes, m):
    cr90 = shapes["cr90-corvette-a"]
    chart = load_ship_card("cr90-corvette-a").speed_chart
    benchmark(lambda: all_final_poses(PlacedShip(cr90, Pose(300.0, 300.0, 0.0)), 4, chart, "left", m.tool))
    check(benchmark, "all_poses_one_speed")


def test_bench_all_attack_options(benchmark, scene, m):
    vsd, pose, enemies, others, obstacles = scene

    def run():
        a = PlacedShip(vsd, pose)
        targets = [PlacedShip(s, p) for s, p in enemies]
        ships = [a, *targets, *(PlacedShip(s, p) for s, p in others)]
        for z in ZONES:
            for d in targets:
                for dz in ZONES:
                    if not in_arc(a, z, (d, dz), m.epsilon_mm):
                        continue
                    band, _ = attack_range(a, z, (d, dz), m)
                    if band != "beyond":
                        line_of_sight(a, z, (d, dz), ships, obstacles, m.epsilon_mm)

    benchmark(run)
    check(benchmark, "all_attack_options")
