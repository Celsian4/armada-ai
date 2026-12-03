# Geometry in C/C++: assessment (2026-12-03)

Measured on main @ 8f5d111, Python 3.13, one core, beginner (60 iterations) vs habit, core_learn, seeds 100+.

## Where the time goes
- py-spy sampling of 2 games: geometry (inclusive) = 63.6% of wall time.
  - tool_overlaps_final 26.8%, attack_range 11.8%, components_overlap 9.2%, line_of_sight 5.6%,
    in_arc 4.0%, component_distance 3.6%, final_pose 2.3%.
- Amdahl ceiling: even free geometry gives at most ~2.8x on a whole game.

## Experiment: compile the existing Python to C with mypyc (no source changes)
- Compiled primitives.py + arcs.py only.
- 4 games: 53.5 s -> 30.3 s (1.77x). Game records hash-identical (96e07597699c6ab6), so move-for-move identical.
- 383 geometry/engine/rules tests pass against the compiled build.
- Per call: polygons_overlap 6.6 -> 1.2 us; polygon_distance 8.3 -> 0.8 us; transform_polygon 0.9 -> 0.3 us.
- maneuver/ranges/sight/overlap did not compile as-is: mypyc enforces type hints at runtime
  (e.g. final_pose got side=None where it is typed str). Needs small typing fixes, not logic changes.

## Hand-written C (same tuple-based API)
- SAT overlap core in C: ~0.4 us per call through ctypes with pre-built arrays (mostly call overhead).
- Converting Python tuples to C arrays per call: ~2 us via ctypes; a proper extension maybe ~0.3-0.5 us.
- So C beats mypyc by a lot only if shapes live as C arrays and whole queries run in C (API/data change).
- Estimated best case after mypyc: geometry ~11 s of the 30.3 s; hand C might get the game to ~21-23 s.

## Float parity hazards for hand C/C++ (or numba)
- C libm hypot != Python math.hypot in 6,137 of 1,000,000 random cases (last bit). Used 10 places in geometry.
- FMA contraction / fast-math change rounding: need -ffp-contract=off, no -ffast-math, same operation order.
- A last-bit change can flip a touch-vs-overlap test at eps, which changes replays from the same seed.

## Other options
- NumPy: slower than plain Python per call for 4-corner shapes; already used in batch.py for many options at once.
- Numba: same libm hypot issue, heavy LLVM dependency, JIT warm-up, tuples-of-tuples awkward.
- Config: compiled code still takes all values from TOML at runtime; no hardcoding needed.

## Final timings (2026-12-03)
4 parity games (seeds 100-103, beginner vs habit, `tests/geometry/parity_games.py`), wall-clock, one run each
(compiled runs repeated once: 41.2/41.0 s and 37.6/38.8 s), x86_64, Python 3.13. Game-record hash identical in all four
configurations: `96e07597699c6ab6...` (same prefix as the spike).

| Configuration | Wall time | Speed-up vs pure, no cache |
|---|---|---|
| Pure, no cache | 56.1 s | 1.00x |
| Pure + cache | 41.9 s | 1.34x |
| Compiled (6 modules, shapes interpreted), no cache | 30.9 s | 1.82x |
| Compiled (6 modules, shapes interpreted) + cache | 26.7 s | 2.10x |
| Compiled, all 7 modules, no cache (for the record) | 41.2 s | 1.36x |
| Compiled, all 7 modules + cache (for the record) | 37.6 s | 1.49x |

`shapes` is left interpreted: compiling it made games about 13 s slower (its `cached_property` classes are used
heavily from interpreted code). The default module list in `armada/data/performance.toml` therefore has six modules.
Hash was identical (`96e07597...`) with and without `shapes`.
