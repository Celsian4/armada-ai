# Fast Geometry Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** An opt-in mypyc build of `armada/geometry/` plus an exact-input cache for `tool_overlaps_final`, both giving bit-identical game results to today's pure Python.

**Architecture:** Hint fixes make all seven scalar geometry modules compile. `python -m armada.build_fast` compiles them into `armada/geometry/_build/` with a source-hash manifest; `armada/geometry/__init__.py` puts that folder first on the package path only when the build is fresh and `ARMADA_PURE_GEOMETRY` is not set. The cache sits inside `armada.geometry.maneuver.tool_overlaps_final`, sized from a data file.

**Tech Stack:** Python 3.12+, mypyc (from `mypy==2.3.1`, optional extra `fast`), setuptools, pytest.

**Spec:** `docs/superpowers/specs/2026-12-03-fast-geometry-design.md` (approved by Carter 2026-12-03). Measurements: `docs/superpowers/notes/2026-12-03-c-cpp-assessment.md`.

## Global Constraints

- Compiled and pure geometry must give bit-identical results: same seeded game, same record.
- `pip install` / `pip install -e .` never compiles and never needs a compiler. Pure Python is the default.
- Compile with `-ffp-contract=off`; never `-ffast-math`. Flags, module list and cache size live in `armada/data/performance.toml`, not code (Carter's rule: no hardcoded numbers).
- Hint fixes change annotations or make behaviour-preserving rewrites only; the existing suite passes unchanged.
- No new runtime dependency; `mypy==2.3.1` (exact pin) only in the `fast` extra.
- Compiled modules: `primitives, shapes, arcs, ranges, sight, overlap, maneuver` (not `batch.py`, not `__init__.py`).
- No bot budget changes; no hand-written C; polygons stay tuples.
- Commits end with the session's attribution lines; work on branch `claude/project-thread-ufxrnq`.

## Review Focus

1. **Editing a geometry `.py` after building** — the stale build must be ignored with one `StaleGeometryBuildWarning` naming `python -m armada.build_fast`, never silently used (Task 2 test `test_stale_manifest_falls_back_to_pure`).
2. **`CFLAGS`/`CPPFLAGS` in the environment containing `-ffast-math` or `-ffp-contract=fast`** (common in conda envs) — the build refuses with a message (Task 2 test `test_build_refuses_fast_math_env`).
3. **No compiler / no mypy installed** — build exits non-zero with what to install, leaves no half-written `_build/` (Task 2 test `test_build_without_mypy_exits_cleanly`).
4. **Cache key collisions**: a different `ShipShape` object, `-0.0` vs `0.0` headings, or a different tool/eps must never return another entry's answer; the shape object itself (not `id()`) is in the key so it can't be garbage-collected and reused (Task 4 tests).
5. **`side=None` at speed 0 and other loose calls** — compiled code must accept every call the engine and display make today (Task 3: whole suite in compiled mode).

---

### Task 1: Hint fixes so all seven modules type-check for mypyc

**Files:**
- Modify: `armada/geometry/maneuver.py` (`final_pose`, `tool_footprint`, `tool_overlaps_final`: `side: Side | None`; behaviour unchanged since speed 0 returns before `side` is used)
- Modify: `armada/geometry/ranges.py`, `armada/geometry/overlap.py`, `armada/geometry/sight.py` (narrow the polygon/circle part unions and the `None` defender; e.g. type `component_parts` parts as a tagged union mypy can narrow on `part[0]`)
- Modify: `armada/geometry/shapes.py` only if needed for the above types
- Test: `tests/geometry/test_typecheck.py`

**Interfaces:**
- Produces: the seven modules pass `mypy` with no errors; public signatures otherwise unchanged.

- [ ] **Step 1: Write the failing test** `test_geometry_modules_typecheck`: skip if `mypy` not importable; run `mypy.api.run([...seven module paths..., "--no-incremental"])` and assert exit status 0 and `"error" not in stdout`.
- [ ] **Step 2: Run** `pytest tests/geometry/test_typecheck.py -v` → FAIL listing errors in `ranges`, `overlap`, `sight`.
- [ ] **Step 3: Fix hints** as listed. No logic change: every rewrite must compute the same values in the same order.
- [ ] **Step 4: Run** `pytest tests/geometry/test_typecheck.py -v` → PASS; `pytest -q` → all pass (same count as before).
- [ ] **Step 5: Commit** `fix(geometry): type hints mypyc can compile (no behaviour change)`.

### Task 2: Performance data file, build command, and the pure/compiled switch

**Files:**
- Create: `armada/data/performance.toml`:
  ```toml
  # Build and cache settings for the opt-in compiled geometry (docs/superpowers/specs/2026-12-03-fast-geometry-design.md).
  [build]
  modules = ["primitives", "shapes", "arcs", "ranges", "sight", "overlap", "maneuver"]
  extra_compile_args = ["-ffp-contract=off"]
  forbidden_flags = ["-ffast-math", "-Ofast", "-ffp-contract=fast", "-ffp-contract=on"]
  refuse_platforms = []          # e.g. ["darwin-arm64"] if parity cannot be fixed there (spec 5.6)

  [cache]
  tool_overlap_entries = 4096    # 2 measured games used 1,340 distinct inputs
  ```
- Modify: `armada/data/config.py` — `@dataclass(frozen=True) class Performance` (`modules: tuple[str, ...]`, `extra_compile_args: tuple[str, ...]`, `forbidden_flags: tuple[str, ...]`, `refuse_platforms: tuple[str, ...]`, `tool_overlap_cache_entries: int`) and `@lru_cache def load_performance(path: Path | None = None) -> Performance`.
- Create: `armada/build_fast.py` — `def main(argv: Sequence[str] | None = None) -> int`; `--clean` removes `armada/geometry/_build/`.
- Modify: `armada/geometry/__init__.py` — the switch; `def compiled() -> bool`; `class StaleGeometryBuildWarning(UserWarning)`.
- Modify: `pyproject.toml` (`fast = ["mypy==2.3.1"]`; add `parity` marker, excluded in `addopts` like `slow`), `.gitignore` (`armada/geometry/_build/`, `build/`).
- Test: `tests/geometry/test_build_switch.py`, `tests/data/test_config.py` (add `test_load_performance`).

**Interfaces:**
- Produces: `armada.data.config.load_performance() -> Performance`; `armada.geometry.compiled() -> bool`; build output `armada/geometry/_build/` holding the compiled extension files and `manifest.json` = `{"sources": {"primitives.py": "<sha256>", ...}, "platform": "<sys.platform>-<platform.machine()>", "python": "<sys.version>"}`; env var `ARMADA_PURE_GEOMETRY=1`.

Switch algorithm (in `__init__.py`, runs at import, keep it cheap: hash 7 small files):
```
build = Path(os.environ.get("ARMADA_GEOMETRY_BUILD_DIR") or Path(__file__).parent / "_build")  # override for tests only
if os.environ.get("ARMADA_PURE_GEOMETRY") != "1" and (build / "manifest.json").exists():
    if manifest sources' sha256 all match the current .py files and manifest python matches sys.version:
        __path__.insert(0, str(build)); sys.path.append(str(build))   # module .so files, and mypyc's shared group lib
    else:
        warnings.warn("compiled geometry is stale ... run python -m armada.build_fast (or --clean)", StaleGeometryBuildWarning)
```
`compiled()` is true when `armada.geometry.primitives.__file__` ends with a suffix in `importlib.machinery.EXTENSION_SUFFIXES`.

Build algorithm: check `mypy` importable and a C compiler available (setuptools' `new_compiler().compiler` / `sysconfig CC` exists on PATH) else print what to install (`pip install -e '.[fast]'`; on macOS `xcode-select --install`) and return 1. Refuse (return 1) if the `CFLAGS` or `CPPFLAGS` environment variables contain any of `forbidden_flags`. Python's own sysconfig flags are not checked; `extra_compile_args` are appended last on the command line, so they override them. Refuse if `<platform>` is in `refuse_platforms`. Run `mypyc.build.mypycify([geometry/<m>.py ...])` with setuptools `build_ext` into a temp dir, setting each extension's `extra_compile_args += performance.extra_compile_args`; move outputs into a fresh `_build/` (write to `_build.tmp` then rename, so a failure leaves no half build), then write `manifest.json`. Print "compiled N modules into ..." and the flags used.

- [ ] **Step 1: Write failing tests** (each in a subprocess with `cwd`=repo and the given env, asserting on JSON printed by `python -c "import armada.geometry as g, json; print(json.dumps(g.compiled()))"`):
  - `test_pure_when_no_build` — `ARMADA_GEOMETRY_BUILD_DIR` = an empty temp dir → `false`.
  - `test_stale_manifest_falls_back_to_pure` — `ARMADA_GEOMETRY_BUILD_DIR` = temp dir holding a fake `manifest.json` with a wrong hash → `false` and stderr contains `StaleGeometryBuildWarning` and `armada.build_fast`.
  - `test_env_forces_pure` (skip unless a fresh build exists) — `ARMADA_PURE_GEOMETRY=1` → `false`; unset → `true`.
  - `test_build_refuses_fast_math_env` — `main([])` with `CFLAGS=-ffast-math` → returns 1, message names the flag, `_build/` unchanged.
  - `test_build_without_mypy_exits_cleanly` — monkeypatch the import check to fail → returns 1, message contains `.[fast]`, no `_build/`.
  - `test_load_performance` — fields match the TOML; modules exclude `batch`.
  Tests must not leave a `_build/` behind or clobber a real one (the build command honours the same `ARMADA_GEOMETRY_BUILD_DIR`).
- [ ] **Step 2: Run** `pytest tests/geometry/test_build_switch.py tests/data/test_config.py -v` → FAIL.
- [ ] **Step 3: Implement** the data file, loader, switch and build command as above.
- [ ] **Step 4: Run** the tests → PASS. Then `python -m armada.build_fast` → succeeds; `python -c "import armada.geometry as g; print(g.compiled())"` → `True`; `python -m armada.build_fast --clean` → `False` again.
- [ ] **Step 5: Commit** `feat(geometry): opt-in mypyc build with stale detection and pure override`.

### Task 3: Parity test, indicators, and the suite in compiled mode

**Files:**
- Create: `tests/geometry/parity_games.py` (script: plays seeds `100..103`, `beginner` vs `habit`, seat A alternating sides, `core_learn`, via `armada.seats.runner.play`; prints JSON `{"hash": sha256 of repr(record) per game in order, "compiled": compiled(), "machine": platform.machine(), "python": sys.version}`)
- Create: `tests/geometry/test_parity.py`
- Modify: `armada/bots/arena.py` `main` — first output line `geometry: compiled` or `geometry: pure`.
- Modify: `armada/display/server.py` `_options` — add `"geometry": "compiled" | "pure"`; `armada/display/static/app.js` + `index.html` — show it in the status/footer area as text "geometry: compiled".
- Tests: `tests/bots/` arena main test, `tests/display/test_server.py` options test.

**Interfaces:**
- Consumes: `armada.geometry.compiled()`, `ARMADA_PURE_GEOMETRY` (Task 2).

- [ ] **Step 1: Write failing tests**
  - `test_parity_pure_vs_compiled` (`@pytest.mark.parity`; skip with reason "no fresh compiled build: run python -m armada.build_fast" unless a fresh build exists): run the script twice in subprocesses, env `ARMADA_PURE_GEOMETRY=1` and unset; assert first reports `compiled is False`, second `compiled is True`, hashes equal; print `machine` and `python` in the assertion message and test output (spec 5.6: the Mac check counts only on `arm64`).
  - `test_arena_prints_geometry_mode` — `main(["random","random","--games","1"])` output's first line is `geometry: pure` or `geometry: compiled` matching `compiled()`.
  - `test_options_report_geometry` — `_options` returns `"geometry"` equal to `"compiled" if compiled() else "pure"`.
- [ ] **Step 2: Run** them → FAIL (parity skips until built).
- [ ] **Step 3: Implement** the script, arena line and display field.
- [ ] **Step 4: Verify** `python -m armada.build_fast && pytest -q` → all pass in compiled mode (fix any runtime type-check crash by correcting hints as in Task 1, never logic); `pytest -m parity -v` → PASS; `python -m armada.build_fast --clean && pytest -q` → all pass in pure mode.
- [ ] **Step 5: Commit** `test(geometry): pure-vs-compiled parity games; show geometry mode in arena and display`.

### Task 4: Exact-input cache for `tool_overlaps_final`

**Files:**
- Modify: `armada/geometry/maneuver.py` — rename the current body to `_tool_overlaps_final_uncached` (same signature); `tool_overlaps_final` looks up a module-level LRU (`collections.OrderedDict`, `move_to_end` on hit, `popitem(last=False)` past the limit) keyed on `(placed.shape, placed.pose.x, placed.pose.y, placed.pose.heading, speed, clicks, side, tool, eps)`; limit read once from `load_performance().tool_overlap_cache_entries`. Add `def clear_tool_overlap_cache() -> None`.
- Test: `tests/geometry/test_maneuver_cache.py`

**Interfaces:**
- Consumes: `load_performance()` (Task 2).
- Produces: `tool_overlaps_final` (unchanged signature and results), `clear_tool_overlap_cache()`. Callers (`rules/flow/maneuver.py`, `display/moves.py`) and tests that monkeypatch `armada.rules.flow.maneuver.tool_overlaps_final` need no change.

- [ ] **Step 1: Write failing tests**
  - `test_cache_matches_uncached` — hypothesis over poses (reuse `tests/geometry/strategies.py`), speeds 1-4 with legal clicks, both sides: `tool_overlaps_final(...) == _tool_overlaps_final_uncached(...)`, called twice each (second call is a hit).
  - `test_cache_respects_limit` — monkeypatch the limit to 3, make 5 distinct calls, assert cache size 3 and the oldest evicted.
  - `test_cache_key_distinguishes_shapes_and_tools` — two `ShipShape`s with different widths at the same pose/course where one overlaps and one does not (or a different `eps`): each returns its own uncached answer.
  - `test_cache_negative_zero_heading` — heading `-0.0` then `0.0`: each equals its uncached answer.
  - `test_clear_tool_overlap_cache` — empties it.
- [ ] **Step 2: Run** `pytest tests/geometry/test_maneuver_cache.py -v` → FAIL (`_tool_overlaps_final_uncached` missing).
- [ ] **Step 3: Implement** the cache as above.
- [ ] **Step 4: Run** the new tests → PASS; `pytest -q` → all pass; `python -m armada.build_fast && pytest -q && pytest -m parity -v` → PASS (parity still identical with the cache on); `--clean` afterwards.
- [ ] **Step 5: Commit** `perf(geometry): exact-input cache for the maneuver-tool overlap check`.

### Task 5: Measure, document, open the PR

**Files:**
- Modify: `README.md` — a short "Faster geometry (optional)" section: `pip install -e '.[fast]'`, `python -m armada.build_fast`, `--clean`, `ARMADA_PURE_GEOMETRY=1`, `pytest -m parity`, macOS needs `xcode-select --install`.
- Modify: `docs/superpowers/notes/2026-12-03-c-cpp-assessment.md` — append the final timings.

- [ ] **Step 1: Time** the 4 parity games (script from Task 3 with `time`) in three configurations on one core: pure without cache (checkout of `main` geometry or cache limit 0 via a temp TOML), pure with cache, compiled with cache. Record wall seconds and the hash (must be identical in all three).
- [ ] **Step 2: Write** the README section and append timings to the notes.
- [ ] **Step 3: Run** `pytest -q` (pure) → pass. Commit `docs: faster geometry how-to and timings`; push the branch.
- [ ] **Step 4: Open the PR** to `main` with the timings table and the Mac check steps from spec 5.6 (install extra, build, `pytest -m parity -v`, confirm the output says `arm64`). The PR waits for Carter's Mac result before merge.
