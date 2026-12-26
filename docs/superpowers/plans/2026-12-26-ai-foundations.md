# AI Foundations Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** No bot flies a ship off the table by choice, a beginner decision is at least 1.5x faster, the fast geometry build works again, and the arena can judge bots fairly on a mixed, paired test set.

**Architecture:** A new bot-side module grades each maneuver-affecting option by whether the ship can stay on the table to the end of the game and filters the decision before the habit policy or the search sees it. Two exact caches/shortcuts speed up the engine without changing any record. The arena gains off-table, stand-off and paired mixed-set reporting; tests are re-measured against the new behaviour.

**Tech Stack:** Python 3.12+, standard library only in engine and bots; pytest; mypyc (optional `fast` extra); bash deploy script.

**Spec:** `docs/superpowers/specs/2026-12-26-ai-foundations-design.md` (read it first; section numbers below refer to it). Lab prototypes for ideas only, never copied: `/mnt/project-files/ai-redesign/lab/` (`lab.py` class `Guard`, `fast.py`).

## Global Constraints

- No hardcoded numbers: every budget, size, count and switch lives in a data file (`armada/data/performance.toml`, `armada/data/bots/*.toml`, `tests/bots/data/*.toml`).
- Every new behaviour can be switched off, and switched off it plays exactly as main does today.
- The rules engine computes nothing differently: game records for the same seats and seeds are identical to main's after Tasks 1 to 3 (bots unchanged there), and `pytest -m parity` passes with the compiled build.
- Python 3.12 must work. No new runtime dependency.
- The safety rule is a filter before scoring, never a penalty or weight. It never grades a position `SAFE` that is not.
- `random` seat and human players are not filtered.
- Follow the repository's style: 120 columns, module docstrings, `from __future__ import annotations`, values read through the existing loaders (`load_performance`, `build_habits`, `build_search`).
- Routine test run is `pytest -q` (excludes slow, styles, parity, e2e, and the new mixed marker). Never skip or weaken an existing test to get green, except as spec 5.6 directs for checks that lose their meaning (expected-failure with measured numbers).
- Commit after each task with a message ending in the two trailer lines the dispatcher gives you.

## Review Focus

1. A ship with speed 0, or already destroyed, or owned by the opponent, reaches the filter: the decision comes back unchanged, no error. (Task 5)
2. A decision where every option is doomed: all options stay, the seat counts one forced loss, the game goes on. (Tasks 5, 6)
3. The attack cache returns a stale answer after a ship moves, is destroyed, or gains a face-up damage card: it must not; records stay identical with the cache on and off. (Task 2)
4. `python -m armada.build_fast` unavailable or failing on the server: the deploy carries on with pure Python and says why. (Task 9)
5. A benchmark entry naming an unknown ship card or a fleet that cannot be placed: a `ValueError` naming the set and the entry, not a traceback from deep in placement. (Task 4)

---

### Task 1: Repair the fast geometry build

**Files:**
- Modify: `armada/data/cards.py` (lines 77-78 and wherever `ShipCard` fields are built from comprehensions)
- Test: `tests/geometry/test_build_types.py` (new)

**Interfaces:**
- Produces: `python -m armada.build_fast` succeeds on main's sources; nothing else changes.

- [ ] **Step 1: Write the failing test** `test_build_modules_type_check`: skip with `pytest.importorskip("mypy")`; run mypy's API (`mypy.api.run`) over the files the build compiles (use the same file list and flags `armada/build_fast.py` uses; import its helper instead of repeating the list) and assert exit status 0, printing mypy's output on failure.
- [ ] **Step 2: Run** `pip install -e '.[fast]' -q && pytest tests/geometry/test_build_types.py -v`. Expected: FAIL naming `armada/data/cards.py` lines 77-78 (`tuple[int, ...]` vs `tuple[int, int, int]`).
- [ ] **Step 3: Fix the types** in `cards.py` with real typing (unpack three values, or a small helper `_triple(seq) -> tuple[int, int, int]` that raises `ValueError` on a wrong length). No `# type: ignore`, no `cast`.
- [ ] **Step 4: Run** the test (PASS), then `python -m armada.build_fast && pytest -m parity -q` (PASS), then `pytest -q` (PASS).
- [ ] **Step 5: Commit** "Repair the fast geometry build after the new ships".

### Task 2: Attack options cache

**Files:**
- Modify: `armada/rules/flow/attack.py` (`targets`), `armada/data/performance.toml` (`[cache] attack_targets_entries`), the performance loader (find with `grep -rn tool_overlap_cache_entries armada`)
- Test: `tests/rules/test_attack_targets_cache.py` (new; put it beside the existing attack tests if they live elsewhere)

**Interfaces:**
- Produces: `targets(g, ctx, uid, zone)` unchanged in signature and result; `clear_attack_targets_cache()` in `armada.rules.flow.attack`; `load_performance().attack_targets_cache_entries: int` (0 disables).

The key must hold every input `targets` reads, exactly: attacker uid and zone; for every ship its uid, owner, card id, destroyed flag and pose (x, y, heading as floats plus their signs, as `tool_overlaps_final` does); every ship's face-up damage cards (standing rules read through `checks.may_attack_at`/`may_target` and `_battery` can depend on them; read `checks.py` and include whatever state those checks consult, including feature switches on `ctx`); the obstacles; and identity of `ctx.ruleset`, `ctx.shapes` and `ctx.measurements` (hold a strong reference in the key or cache per-context so `id` reuse cannot alias). Bounded LRU like `_TOOL_OVERLAP_CACHE`.

- [ ] **Step 1: Write failing tests**: (a) `test_cache_hit_returns_equal_result` twice on one state; (b) `test_moving_a_ship_changes_the_answer`: call, move the target out of arc/range, call again, compare with the cache cleared; (c) same for destroying the target, and for giving the attacker a face-up card that restricts attacks (pick one from `damage_cards.toml` that `may_attack_at` or `may_target` reads); (d) `test_zero_entries_disables` (monkeypatch the loaded limit; the uncached path is taken); (e) `test_records_identical_with_and_without_cache`: play 2 seeded `habit` vs `habit` games on `core_learn` with the cache at its default and at 0 and assert the `GameRecord`s are equal.
- [ ] **Step 2: Run them**; expected FAIL (`clear_attack_targets_cache` not defined).
- [ ] **Step 3: Implement** the cache and the config key with a comment giving the measured distinct-entry count of a beginner game (measure it; pick the size from that, as the tool overlap entry does).
- [ ] **Step 4: Run** the new tests and `pytest -q`. PASS.
- [ ] **Step 5: Measure and note in the commit message** the mean beginner decision time before and after (`pytest tests/bots/test_bot_benchmarks.py --benchmark-only -q`). Commit "Cache attack options between identical positions".

### Task 3: Habit course scoring without copying the game

**Files:**
- Modify: `armada/rules/flow/maneuver.py` (extract from `Move.run`), `armada/bots/habits.py` (`_course_score`, `_edge_gap`, `nearest_enemy_distance` as needed)
- Test: `tests/bots/test_habits.py` (add), `tests/rules/` maneuver tests (add one)

**Interfaces:**
- Produces: `move_end(g: GameState, ctx: EngineContext, ship: ShipState, clicks: tuple[int, ...], side: str | None) -> tuple[Pose, tuple[int, ...]]` in `armada.rules.flow.maneuver`: the pose the ship ends at and the sorted uids of ships overlapped on the way, mutating nothing. `Move.run` calls it. Task 5 uses it too.

- [ ] **Step 1: Write failing tests**: `test_move_end_matches_move_run` (for every course option of each ship in two seeded mid-game states, `move_end` equals what `Move.run` does on a clone: pose and the pushed `ShipOverlap` uids); `test_course_score_does_not_clone` (monkeypatch `Game.clone` to raise; `habits.course` still answers); `test_course_choice_unchanged` (for 30 course decisions gathered from seeded games, the new `course` picks the same payload as the old clone-based scoring, kept in the test file as a reference function).
- [ ] **Step 2: Run**; FAIL (`move_end` missing).
- [ ] **Step 3: Implement.** `_course_score` computes the end pose with `move_end`, then the edge gap and nearest-enemy distance for that pose without mutating the game (compute from a `PlacedShip` at the end pose; do not write `ship.pose`). The score formula and tie order stay exactly as they are.
- [ ] **Step 4: Run** the tests, `pytest -q`, and the record check: `python - <<'E'` script that plays `habit` vs `habit` and `beginner` vs `habit` for seeds 0-1 on `core_learn` at this commit and at `git stash`-free checkout of `main` in a worktree (`git worktree add /tmp/main-ref main`), asserting equal records. Expected: equal.
- [ ] **Step 5: Commit** "Score habit courses without copying the game", with before/after decision time in the message.

### Task 4: Arena: off-table and stand-off counts, test sets, paired play

**Files:**
- Create: `armada/bots/benchmarks.py`, `armada/data/bots/benchmarks.toml`
- Modify: `armada/bots/arena.py`, `README.md` (arena section)
- Test: `tests/bots/test_arena_benchmarks.py` (new), `tests/bots/test_strength.py` (existing arena tests keep passing)

**Interfaces:**
- Produces, in `armada.bots.arena`:
  - `off_table(game: Game, player: int) -> int`: `player`'s destroyed ships whose base is not `inside_play_area` at the final state.
  - `ArenaResult` new fields (all with defaults so existing constructions keep working): `off_table: tuple[float, float] = (0.0, 0.0)` (mean ships per game), `forced_off_table: tuple[int, int] = (0, 0)` (sum of each seat's `forced_losses` attribute if the seat object has one, else 0; Task 6 adds the attribute), `standoffs: float = 0.0` (share of games where neither score is above 0), `paired_margin: float | None = None`, `paired_se: float | None = None`, `matchups_ahead: tuple[int, int] | None = None` (match-ups where A's two-game mean margin is above 0, and their count).
  - `arena(..., benchmark: str | None = None)`: with a benchmark name the `scenario` and `games` arguments are ignored; each match-up is played twice on the same seed (`seed + index`) with the seats swapped; `paired_margin` is the mean over match-ups of A's mean margin from both sides and `paired_se` its standard error (sample standard deviation over match-ups divided by the root of their count; `None` with fewer than 2).
  - CLI: `--benchmark NAME`; prints the new numbers.
- Produces, in `armada.bots.benchmarks`: `load_benchmark(name: str) -> tuple[Matchup, ...]` where `Matchup` is a frozen dataclass `(label: str, scenario: Scenario | str)`; entries in `benchmarks.toml` are either `scenario = "core_learn"` or a recipe `{ruleset, play_area, fleets = [[...], [...]], obstacles = [...], placement_seed}` built with `random_scenario`. Check how `play`/`load_scenario` accept a scenario (name vs object) and extend `arena_games` minimally so a built `Scenario` can be played and recorded the way the website's random games are (see how `armada/web` starts a game from `random_scenario`).

The `mixed` set: `core_learn` plus generated 400 point match-ups on the standard play area, with damage card effects as the scenario default. Choose fleets from the 60 playable cards (`armada/data`, `load_ship_card(...).points`) so that across the set every size (small, medium, large), every faction and at least two flotillas appear, each fleet 380 to 400 points. Start with 8 generated match-ups; Task 8 may resize the set to its time budget.

- [ ] **Step 1: Write failing tests**: `test_off_table_counts_ships_outside` (build a finished toy state: one destroyed ship posed outside, one destroyed inside; expect 1); `test_standoffs_share` and `test_paired_fields` using `random` vs `random` on a tiny benchmark defined in a tmp TOML (monkeypatch the benchmarks path): each match-up yields two games with swapped sides and equal seed, `games == 2 * matchups`, `paired_se is None` for one match-up; `test_benchmark_reproducible` (two runs equal); `test_mixed_set_loads_and_covers` (all sizes and factions present, at least two flotillas, each fleet within the point range read from the TOML's own `[limits]` table); `test_unknown_card_is_value_error` and `test_unplaceable_fleet_is_value_error` (message names the set and the entry label); `test_cli_benchmark_flag` via `main([...])` and `capsys`.
- [ ] **Step 2: Run**; FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** new tests and `pytest -q`; then record the "before" numbers for Task 8: `python -m armada.bots.arena habit habit --games 20`, `beginner beginner --games 20`, and `habit habit --benchmark mixed`, pasted into `.superpowers/sdd/2026-12-26-ai-foundations/before.txt` (git-ignored) and copied to `/mnt/project-files/ai-redesign/before.txt`.
- [ ] **Step 5: Commit** "Arena: off-table and stand-off counts, paired mixed test set".

### Task 5: Table safety check

**Files:**
- Create: `armada/bots/table_safety.py`
- Modify: `armada/bots/profiles.py` (`HabitConfig` gains `table_safety_enabled: bool`, `table_safety_node_budget: int`, read from a `[table_safety]` table with keys `enabled`, `node_budget`, validated like `[damage_cards]`), `armada/data/bots/habits.toml`, every styles file or test fixture that builds a full habits table
- Test: `tests/bots/test_table_safety.py` (new), `tests/bots/test_profiles.py`

**Interfaces:**
- Consumes: `move_end` (Task 3); `course_options`, `yaw_chart`, `added_yaw` from `armada.rules.flow.maneuver`; `inside_play_area`; navigate's effects from the ruleset's command entries (find how `ResolveCommand` reads the `navigate` halves' `change_speed`/`add_yaw` blocks and read the `by` values from there).
- Produces:
  - `class Grade(enum.IntEnum)`: `DOOMED = 0, UNKNOWN = 1, NEEDS_NAVIGATE = 2, SAFE = 3`.
  - `grade_ship(game: Game, uid: int, *, pose: Pose | None = None, speed: int | None = None, moved_this_round: bool, dials: tuple[str, ...] | None = None, navigate_token: bool | None = None, budget: int) -> Grade`: spec 5.1's question, from the given pose/speed (default: the ship's own), with `dials` the ship's remaining queued dials in reveal order (default: its own). Rounds left come from the ruleset's round count and `game.state` round.
  - `safe_options(game: Game, decision: Decision, cfg: HabitConfig) -> tuple[tuple[Option, ...], bool]`: the options to keep (spec 5.2's table and rule) and whether the decision was a forced loss (a maneuver-affecting decision of the deciding player's own ship where every option graded `DOOMED`). Returns `(decision.options, False)` untouched when `cfg.table_safety_enabled` is false, for every other kind, for an opponent's ship, a destroyed ship, or when there is no play area.

Implementation notes the signature does not settle:
- Per-(card id, speed, chart) course tables: list of (relative pose change, clicks, side) with tool-overlapping courses removed, built once and cached; the relative transform is taken from `final_pose` on a ship at the origin. Compose with the current pose for the on-table test using the engine's `inside_play_area` and epsilon.
- Depth-first over rounds, state `(pose, speed, round, navigate_token)`, speed 0 answers safe at once, try courses that end farthest from every edge first, memoise dead states by rounded pose within one call, count nodes against `budget` and return `UNKNOWN` when it runs out with no path found.
- Two passes: unset dials as not-navigate (path found: `SAFE`), then as navigate (path found: `NEEDS_NAVIGATE`), else `DOOMED`.
- Navigate exactly as spec 5.1: dial (speed by its `by`, plus yaw), dial with token (both speed changes), token alone, or bank the dial as a token when none is held and the ship is under `_token_cap`.
- `course` options are graded from the real end pose via `move_end` (off-table end is `DOOMED`); the other kinds take the best grade over what the option leaves possible this round, then recurse.
- Initial `node_budget`: measure the largest node count over the unit tests and 4 seeded games, set the TOML value to about 20 times that, and say so in the TOML comment.

- [ ] **Step 1: Write failing tests** on hand-placed ships built with the helpers in `tests/bots/conftest.py`/`toy_games.py` or a small scenario on `core_learn`'s play area (distances derived from the measurements, not literals): doomed at top speed facing a near edge with no navigate; same ship with a navigate dial to reveal this round is `SAFE`; with only an unset later dial is `NEEDS_NAVIGATE`; with a navigate token is `SAFE`; open water `SAFE`; speed 0 `SAFE`; budget 1 on a hard position gives `UNKNOWN`; last round, already moved: `SAFE`. Property test `test_safe_path_replays_on_engine`: expose the found path from an internal helper and replay it with `move_end` + `inside_play_area` for 50 random poses (seeded). Filter tests per kind (`course`, `add_yaw`, `change_speed`, `use_command` navigate, `dial_or_token` navigate, `set_dial`), plus Review Focus 1 and 2, plus `enabled = false` returns identity, plus a non-navigate `use_command` returns identity. Profile tests: missing/unknown `[table_safety]` keys raise, `node_budget < 1` raises.
- [ ] **Step 2: Run**; FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** `pytest tests/bots -q` then `pytest -q`. PASS.
- [ ] **Step 5: Commit** "Table safety check: grade and filter options that doom a ship".

### Task 6: Seats use the filter

**Files:**
- Modify: `armada/bots/seats.py`, `armada/bots/search_game.py`
- Test: `tests/bots/test_habit_seat.py`, `tests/bots/test_search_seat.py`

**Interfaces:**
- Consumes: `safe_options` (Task 5).
- Produces: `HabitSeat.forced_losses: int` and `SearchSeat.forced_losses: int` (start 0, +1 per forced decision; reset in `begin_game`). `EngineSearchGame(game, root_options: tuple[Option, ...] | None = None)`: when given, its first `pending()` returns the root decision with only those options (use `dataclasses.replace`); after the first `apply` it behaves as before; `clone()` keeps the restriction only if nothing was applied yet.

Behaviour: both seats determinize once for the filter, call `safe_options`, answer at once when one option is left, otherwise run the habit policy or the search on the filtered decision. In `SearchSeat` the filter runs on one determinization (own-ship facts are the same in all), and every root game is wrapped with the kept payloads (match by payload, since each determinization builds its own `Option`s). `habit_only` kinds go through the filter too. Keep the seat's random stream use identical when the filter removes nothing and `enabled` is false (so the off switch replays main exactly): draw the filter's determinization from a separate `random.Random` seeded from the seat seed.

- [ ] **Step 1: Write failing tests**: a seeded position from Task 5's doomed-unless-turning ship: `HabitSeat` and `SearchSeat` both pick an on-table course where main's pick (asserted in the test with the filter disabled via config) flies off; `forced_losses` increments on the all-doomed position and resets on `begin_game`; `test_disabled_filter_replays_main`: with `table_safety_enabled=False` two seeded `beginner` vs `habit` games equal the records produced on the main worktree (store nothing; compute both in the test by toggling the config through a cfg/profile built in the test); `EngineSearchGame` root restriction unit tests (first pending restricted, later ones not, clone before/after apply).
- [ ] **Step 2: Run**; FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** `pytest tests/bots -q`, `pytest -q`; then `python -m armada.bots.arena beginner beginner --games 20` and `habit habit --games 20`: expect off-table 0.0 for both seats. If not 0, stop and debug (superpowers:systematic-debugging); do not change seeds.
- [ ] **Step 5: Commit** "Bots filter out options that doom a ship before choosing".

### Task 7: Search expansion order and tie-break

**Files:**
- Modify: `armada/bots/ismcts.py`, `armada/bots/profiles.py` (`SearchConfig.expansion: str`, allowed `("listed", "policy_first")`, optional key defaulting to `"listed"` when absent), `armada/data/bots/beginner.toml` (`expansion = "policy_first"`), `armada/bots/seats.py`
- Test: `tests/bots/test_ismcts.py`, `tests/bots/test_profiles.py`

**Interfaces:**
- Produces: `search(...) -> dict[Hashable, int]` unchanged; new `search_stats(...) -> dict[Hashable, tuple[int, float]]` (visits, mean reward; 0.0 mean at 0 visits) in root option order of first try; `pick(visits, temperature, rng, means: dict[Hashable, float] | None = None)`: at temperature 0 ties among the most-visited go to the highest mean, then to dictionary order. `_select` with `"policy_first"`: among unvisited options take the playout policy's choice for that decision first, then the rest in an order drawn from the search's `rng`; with `"listed"` exactly today's behaviour and random stream.

- [ ] **Step 1: Write failing tests** on `toy_games.py`: with more options than iterations and a policy that names option k, `"policy_first"` visits k first and `pick` returns k when all tried options tie on visits and reward; a tried option with a higher mean beats k; `"listed"` reproduces today's visit dictionary exactly (compare with a stored expectation computed by the unmodified function kept as a reference copy in the test); unknown `expansion` value raises in `build_search`.
- [ ] **Step 2: Run**; FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** `pytest tests/bots -q`, `pytest -q`.
- [ ] **Step 5: Gate (spec 5.3).** Build the fast geometry, then `python -m armada.bots.arena beginner <profile-file-with-expansion-listed> --benchmark mixed` (make the comparison profile a temp TOML copying `beginner.toml` with `expansion = "listed"`; the registry accepts profile paths, check `make_seat`/`split_seat`, otherwise call `arena` from a short script with seat factories). If `paired_margin < -paired_se`, ship `beginner.toml` with `expansion = "listed"`. Record the numbers in the TOML comment either way.
- [ ] **Step 6: Commit** "Search tries the habit's choice first and breaks ties by reward".

### Task 8: Re-measure the checks, add the off-table checks

**Files:**
- Modify: `tests/bots/data/strength.toml`, `tests/bots/test_strength.py`, `tests/bots/test_styles.py` if thresholds live there, `pyproject.toml` (marker `mixed: the paired mixed-set checks; run with -m mixed before merging a change to the bots (about 30 minutes on 4 cores, compiled geometry)`; exclude it from the default run the same way `slow` is), `armada/data/benchmark_targets.toml`, `armada/data/bots/benchmarks.toml` (resize `mixed` to the time budget), `armada/data/bots/beginner.toml` comments
- Test: the files above

**Interfaces:**
- Consumes: everything before.

- [ ] **Step 1: Add the off-table checks** (data in `strength.toml`, new tables `off_table_core` and `off_table_mixed` with seat lists and game counts): slow test: `habit` mirror, `beginner` mirror and each style against neutral on `core_learn` with damage effects on assert `result.off_table == (0.0, 0.0)`; mixed-set test: `habit` and `beginner` on `mixed` the same. On a non-zero result the assertion message prints `forced_off_table` and the seeds.
- [ ] **Step 2: Replace `beginner_vs_habit`** with a mixed-marked check on `mixed`: `paired_margin >= -max_deficit`, where `max_deficit` in the TOML is set to twice the measured `paired_se`, with the measurement in the comment.
- [ ] **Step 3: Run and re-pin**: `pytest -m slow tests/bots -q`, `pytest -m styles -q`, `pytest -m mixed -q` (compiled geometry; these take long, run them in the background and wait). For each existing threshold apply spec 5.6: ordering still holds → new numbers and comment with the date 2026-12-26; no longer separates → `pytest.mark.xfail(strict=False, reason="…measured numbers…, repaired in step 2 of the AI redesign")` and an entry in `docs/superpowers/notes/2026-12-26-ai-foundations-measurements.md` (create; list every number measured, every check re-pinned and every check set to expected failure). The 9.5 vs 10 style step is handled the same way.
- [ ] **Step 4: Speed target**: run the bot benchmarks, lower `beginner` targets in `benchmark_targets.toml` to the new measurement, and confirm the 1.5x goal against the Task 4 "before" timing with the safety rule on; write both numbers in the notes file. If below 1.5x, profile (`python -m cProfile`) and report in the notes what dominates; do not weaken the goal silently.
- [ ] **Step 5: Run** `pytest -q` (PASS) and commit "Re-measure bot checks; add off-table checks and the mixed marker".

### Task 9: Deploy switch and docs

**Files:**
- Modify: `deploy/deploy.sh`, `deploy/site.example.toml` (`compile_geometry = false` with a comment), the site-file reader used by the deploy (follow how `python_extras` is read and validated), `deploy/README.md`, `README.md` (bots section: the safety rule, its switch, `--benchmark`, the `mixed` marker)
- Test: the deploy's existing test harness (find with `ls tests/deploy* deploy/tests* 2>/dev/null; grep -rn "deploy.sh" tests`), add cases there

**Interfaces:**
- Produces: when `compile_geometry = true`, after the `pip install` step the deploy runs, as the build user in the release: `pip install '.[fast]'` extras, `python -m armada.build_fast`, `pytest -m parity -q`. Any failure prints one line saying which step failed and that the site will run the pure Python geometry, removes any partial build directory (`armada.geometry.build_dir()`), and continues. Default false: no behaviour change.

- [ ] **Step 1: Write failing tests** in the existing deploy test style: switch absent/false → no build command run; true and success → build and parity commands run in order; true and build fails → deploy continues, message printed, build dir absent; a non-boolean value → the same validation error style as other keys.
- [ ] **Step 2: Run**; FAIL.
- [ ] **Step 3: Implement**, `shellcheck deploy/deploy.sh` if available.
- [ ] **Step 4: Run** the deploy tests and `pytest -q`.
- [ ] **Step 5: Commit** "Deploy can compile the fast geometry; document the safety rule and the benchmark".

## Note on the marker name

The mixed-set checks use the pytest marker `mixed` (the spec's first draft said `benchmark`, which the
pytest-benchmark plugin already owns). Add `and not mixed` to `addopts` in `pyproject.toml`.
