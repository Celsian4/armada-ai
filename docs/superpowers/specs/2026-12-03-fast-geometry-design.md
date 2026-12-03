# Fast geometry design (mypyc build and maneuver-tool cache)

Date: 2026-12-03. Status: draft, awaiting Carter's approval.
Related: [geometry design](2026-12-01-geometry-design.md), [beginner bot design](2026-12-02-beginner-bot-design.md).
Measurements behind this design: [assessment notes](../notes/2026-12-03-c-cpp-assessment.md).

## 1. Intent

Carter, 2026-12-03: "I want to think about updating the Engine's geometry logic. Already, it is fast. But do you or do
you not think that using C or C++ could increase the speed? If so, consider how the geometry logic could be written in
another [language] without disrupting the logic." Earlier he said he wants a faster engine so the search can look
further ahead.

After the assessment, Carter picked (2026-12-03) "mypyc compile, then caching": compile the existing Python geometry
code to C with mypyc, unchanged in logic, then cache the repeated maneuver-tool check. He chose (2026-12-03) an
**opt-in** build: a plain install stays pure Python, and one command compiles.

What we measured (main @ 8f5d111, one core, beginner vs habit, `core_learn`):

- Geometry is about 64% of game time (py-spy). The biggest single cost is `tool_overlaps_final` (27%), called from
  `course_options` for every course and side, every time a course decision comes up.
- mypyc on `primitives.py` and `arcs.py` alone, with no source change: 4 games went from 53.5 s to 30.3 s (1.77x),
  game records hash-identical, 383 geometry/engine/rules tests passing.
- In 2 games, `tool_overlaps_final` was called 238,804 times with only 1,340 distinct inputs (pose included):
  a cache keyed on the exact inputs would answer 99.4% of calls.

## 2. Goals, non-goals, anti-goals

**Goals**

1. One opt-in command compiles every geometry module that benefits (all of `armada/geometry/` except `batch.py`,
   which is NumPy and gains nothing) with mypyc.
2. Compiled and pure-Python geometry give **bit-identical** results: the same seeded game produces the same record,
   move for move, either way. This is the definition of "not disrupting the logic".
3. `tool_overlaps_final` answers repeated calls from a cache keyed on its exact inputs, with identical results.
4. You can always tell which geometry is running, and a stale build (Python source edited after compiling) is never
   used silently.
5. Measured end-to-end speed-up on beginner-vs-habit games, reported in the PR (expected about 2x or better
   combined; not a pass/fail target).

**Non-goals**

- Hand-written C/C++, Cython, Numba or changing the data representation (polygons stay tuples of tuples).
- Compiling the rules engine, bots or anything outside `armada/geometry/` (possible later, separately).
- Changing any bot budget. The beginner keeps 60 iterations, so it plays exactly as now, only faster. Spending the
  saved time on deeper search is a separate decision for Carter.
- Prebuilt wheels or CI builds for other platforms.
- A cache that ignores the ship's pose (see section 4.3: it would be faster still but not bit-identical).

**Anti-goals (a failure even if it is faster)**

- Any change in game results between compiled and pure geometry, on Carter's Apple Silicon Mac or on Linux.
- `pip install` needing a C compiler, or failing without one.
- Editing a geometry `.py` file and unknowingly running the old compiled version.
- Hardcoded numbers: the cache size and build options come from data/config, not literals in code.

## 3. Constraints

- **Floating point.** Apple Silicon's clang may fuse a multiply and an add into one FMA instruction by default, which
  rounds differently from Python. The build must compile with `-ffp-contract=off` and never `-ffast-math` (also on
  Linux, where gcc's default is `-ffp-contract=fast` for GNU C). mypyc must keep calling the same math routines
  Python does where results could differ (the assessment found C's `hypot` differs from Python's `math.hypot` in
  0.6% of cases; the spike's identical records show mypyc's current behaviour is fine, and the parity test guards it).
- **mypyc checks type hints at run time.** Calls that pass a value the hints don't allow crash when compiled (found:
  `final_pose` receives `side=None` at speed 0 though typed `Side`). Four modules (`maneuver`, `ranges`, `sight`,
  `overlap`) need hint fixes before they compile. Fixes change hints (and, where mypy needs it, purely structural
  rewrites like narrowing a union), never behaviour; the pure-Python test suite must pass unchanged before and after.
- **Python 3.12+** (project minimum); Carter runs Anaconda on an Apple Silicon Mac. Compiling needs Xcode's command
  line tools there.
- **No new runtime dependency.** `mypy` (which provides mypyc) is an optional extra, needed only to build.

## 4. Approaches

### 4.1 How to make geometry faster (decided by Carter, 2026-12-03)

| Option | Speed | Risk to results | Cost |
|---|---|---|---|
| **mypyc compile of the existing code (picked)** | measured 1.77x on 2 of 8 modules | measured identical | type-hint fixes, opt-in build step |
| Hand-written C/C++ behind the same API | maybe 30 s -> 21-23 s beyond mypyc, only with shapes stored as C arrays | real: `hypot`, FMA, operation order | rewrite plus per-platform builds |
| NumPy / Numba | NumPy slower per call for 4-corner shapes; Numba similar to C | Numba has the `hypot` issue | heavy dependency |
| Leave as is | none | none | none |

### 4.2 How the compiled version is turned on (decided by Carter, 2026-12-03: opt-in)

- **Opt-in (picked):** `pip install` stays pure Python. One command compiles. Works with no compiler; nothing changes
  until you ask.
- Automatic compile on install: simpler to use, but install fails without a compiler and every edit needs a rebuild.

### 4.3 What the cache keys on (my call, Claude's)

- **Exact inputs, pose included (picked):** identical results by construction; measured 99.4% hit rate.
- Pose-free (shape, speed, course, side only), computed in the ship's own frame: the overlap is physically the same
  wherever the ship stands, so the hit rate is near 100%, but last-bit rounding differs from today's world-frame
  calculation, and the tool touches the base exactly at its edge, where that rounding decides touching vs
  overlapping. Rejected because it breaks goal 2.

## 5. Design

### 5.1 The build command

- `python -m armada.build_fast` compiles the geometry modules with mypyc; `python -m armada.build_fast --clean`
  removes the compiled files. Running with no compiler or no mypy prints what to install and exits non-zero.
- Install extra: `pip install -e '.[fast]'` brings in mypy. (The `test` extra is unchanged.)
- The module list, the extra compiler flags (`-ffp-contract=off`) and anything else tunable live in a data file
  (for example `armada/data/performance.toml`), not in code.
- Compiled files are git-ignored.

### 5.2 Choosing and checking which geometry runs

- `armada.geometry.compiled()` returns whether compiled geometry is loaded.
- Setting `ARMADA_PURE_GEOMETRY=1` loads the pure-Python modules even when a build exists (needed for the parity
  test and for debugging). How this is achieved is the builder's call (for example, building into a separate folder
  that `armada/geometry/__init__.py` puts first on the package path unless the variable is set), but it must be
  proven by a test that imports each mode in a subprocess.
- **Stale builds:** the build records a hash of each source file it compiled. If any compiled module's source has
  changed since, importing `armada.geometry` uses pure Python and warns once, naming `python -m armada.build_fast`.
- The arena prints "geometry: compiled" or "geometry: pure" at the top of its output, and the display shows the same
  in its status area.

### 5.3 Type-hint fixes

- Make the four modules compile (section 3). Each fix is an annotation change or a behaviour-preserving rewrite.
- Every compiled module gets compiled in the same build so cross-module calls stay native.

### 5.4 The maneuver-tool cache

- `tool_overlaps_final` gets a bounded cache keyed on (ship shape identity, pose x, y and heading, speed, course
  clicks, side, tool, epsilon). Results are the same booleans the function returns today.
- The cache size comes from the data file (5.1). When full it evicts least-recently-used entries.
- The cache lives in the process, not in `GameState`, so cloning games for search costs nothing extra and saved games
  are unaffected. Both callers (`course_options` and the display's move preview) use it.

### 5.5 Tests

1. **Parity test** (the key one): play a few seeded beginner-vs-habit games with pure geometry and with compiled
   geometry, each in its own subprocess, and require identical records. Skipped with a clear reason when no build
   exists; marked so it can be run on demand (like the existing `slow` marker).
2. Unit tests for the cache: same answers as the uncached function over hypothesis-generated poses and courses;
   size limit respected.
3. Stale-build detection and `ARMADA_PURE_GEOMETRY` each tested.
4. The whole existing suite passes in pure mode (the default) and in compiled mode.
5. A before/after timing of beginner-vs-habit games goes in the PR description.

### 5.6 Carter's check on his Mac

After the PR is up, Carter runs `pip install -e '.[fast]'`, `python -m armada.build_fast`, and the parity test, on
his Mac, which confirms the FMA setting works on Apple Silicon. (Or Claude runs it there via Remote Control if he
prefers.)

- The merge waits for this check: Linux x86-64 cannot show the FMA risk, because gcc there only emits FMA with a
  `-march` that allows it. The parity test prints the CPU type and Python build (arm64 vs x86_64 under Rosetta), so
  the check counts only when it ran on arm64.
- If parity fails on the Mac and the cause cannot be fixed (e.g. a flag the build does not pass through), the build
  command refuses to compile on that platform with a clear message, and the cache still merges. Pure Python stays
  the default everywhere, so nothing breaks. (My call, Claude's; Carter can override.)
- Anaconda Pythons can record a compiler name that is not installed; the build command should pass the system
  compiler explicitly if needed, and say what to install otherwise.

### 5.7 Reproducing the baseline

The spike (2026-12-03): `pip install mypy` (latest at the time), copy of the repo, `mypyc armada/geometry/primitives.py
armada/geometry/arcs.py` with default flags, then 4 games `beginner` vs `habit`, seeds 100-103, seat A alternating
sides, `core_learn`, via `armada.seats.runner.play`, hashing `repr(record)` of each game in order with SHA-256.
Pure: 53.5 s, compiled: 30.3 s, hash `96e07597699c6ab6` (first 16 hex digits) both ways. The `fast` extra pins
mypy exactly, since mypyc's choice of math routines can change between versions.

## 6. Left to the builder

- The exact mechanism for 5.2's pure/compiled switch and stale detection, and where compiled files go.
- Which mypyc options to pass (keep defaults unless a test shows a need).
- The cache implementation (e.g. `functools.lru_cache` on a keyed helper versus an explicit dict), as long as keys
  are exact and size comes from data.
- Whether `final_pose` also benefits from caching (measure; add only if it helps and keeps parity).
