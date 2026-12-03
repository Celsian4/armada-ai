# Keeping Bots on the Table Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Bots stop losing ships off the table: an escape check penalizes positions a ship cannot leave safely next round, and the search expands options in the habit policy's order.

**Architecture:** A pure helper (`armada/bots/escape.py`) grades a ship's position `FREE` / `NEEDS_NAVIGATE` / `TRAPPED` from the engine's course geometry and the ruleset's navigate data. The `material` evaluator, the habit course rule and the habit dial rule read it, with all weights in the bot data files. ISMCTS gains an optional per-node expansion order, which the search seat fills from the habit ranking for configured decision kinds.

**Tech Stack:** Python 3, pytest, existing `armada` engine and geometry.

**Spec:** `docs/superpowers/specs/2026-12-03-offboard-escape-design.md`

## Global Constraints

- No hardcoded numbers: every weight, switch and command name lives in `armada/data/bots/*.toml`; tests compare against config values, not literals (Carter's rule).
- Navigate's speed and yaw change are read from the ruleset entry `command.<escape_command>` (`change_speed.by`, `add_yaw.by` in its `dial` blocks; `change_speed.by` in its `token` blocks), never written in code.
- Speed never leaves `[ruleset.rules.min_speed, top of the ship's speed chart]`; speed 0 counts as staying on the table.
- The escape check ignores ships, obstacles and the tool-overlap rule; it only tests the base against the play area with `inside_play_area(..., ctx.measurements.epsilon_mm)`.
- With the new evaluator weights at 0, `escape_dial = false`, the course penalty for escape levels off (see Task 3) and `ordered_kinds = []`, every bot plays bit-identically to `main` (existing determinism tests keep passing).
- Beginner mean searched-decision time stays within about 10% of today's (~315 ms) on the speed benchmark.
- Default test run: `python -m pytest -q` (about 70 s; skips `slow`, `styles` and benchmarks).

## Review Focus

1. A ship already at speed 0, or whose speed chart lacks `speed + by`: the check must not index a missing chart row; expected `FREE` at speed 0, and only legal speeds tried. (Task 1 test.)
2. A destroyed ship: evaluator and habits must skip it (it is already scored). (Task 2 test.)
3. A ruleset without `command.navigate` (or a renamed escape command): the check degrades to `FREE`/`TRAPPED` with no navigate tier instead of failing. (Task 1 test.)
4. An ordering callback that returns options not in the decision, or misses some: the search must still offer every legal option exactly once. (Task 4 test.)
5. A decision with fewer options than iterations: ordering must not change which option wins when visits differ, only ties and the expansion sequence. (Task 4 test.)

---

### Task 1: Escape check helper

**Files:**
- Create: `armada/bots/escape.py`
- Test: `tests/bots/test_escape.py`

**Interfaces:**
- Produces:
  - `class Escape(IntEnum): FREE = 0; NEEDS_NAVIGATE = 1; TRAPPED = 2`
  - `navigate_change(ctx: EngineContext, command: str) -> tuple[int, int, int]` → `(dial_speed_by, dial_yaw_by, token_speed_by)` from `ctx.ruleset.entries[f"command.{command}"]`; `(0, 0, 0)` when the entry is missing. Cache per `(id(ctx.ruleset), command)` like `die_expected_damage`.
  - `escape_level(ctx: EngineContext, ship: ShipState, command: str) -> Escape` — reads only `ship.pose`, `ship.speed`, `ship.card_id`.
  - `navigate_ready(ship: ShipState, command: str) -> bool` — `command in ship.dials or ship.revealed_dial == command or command in ship.command_tokens`.

- [ ] **Step 1: Write the failing tests** (build the game with the `game_at` fixture, then set a ship's `pose`/`speed` by hand as `tests/bots/test_habits.py` does):
  - `test_ship_in_the_middle_is_free`: CR90 at the table centre, heading +x, speed 2 → `FREE`.
  - `test_fast_ship_facing_near_edge_is_trapped`: CR90 at speed at the chart top, nose 10 mm from the +x edge, heading +x → `TRAPPED` when even `speed - dial_speed_by` with extra yaw cannot stay on; assert that at least one course at `speed - dial_speed_by` was really tried (pick a pose where the result is only `TRAPPED` because of the edge, e.g. place it so speed 1 also exits; assert `escape_level` with speed set to 0 is `FREE`).
  - `test_slow_down_escape_needs_navigate`: a pose/speed where the current speed exits but `speed - 1` stays on → `NEEDS_NAVIGATE`.
  - `test_speed_zero_is_free`: any pose fully on the table, speed 0 → `FREE`.
  - `test_top_speed_does_not_read_missing_chart_row`: ship at its chart's top speed in a `NEEDS_NAVIGATE`-or-worse pose → no `KeyError`.
  - `test_navigate_change_reads_ruleset`: equals the `by` values in `ctx.ruleset.entries["command.navigate"]`; an unknown command gives `(0, 0, 0)` and `escape_level(..., "nope")` never returns `NEEDS_NAVIGATE`.
  - `test_navigate_ready`: true for a navigate dial in `dials`, revealed, or a token; false otherwise.
- [ ] **Step 2: Run** `python -m pytest tests/bots/test_escape.py -q` — expect failures (module missing).
- [ ] **Step 3: Implement** in `armada/bots/escape.py`. Use `legal_clicks`, `final_pose` (`armada.geometry.maneuver`), `PlacedShip` and `inside_play_area`. Tier 1: courses at `ship.speed` from the card's chart. Tier 2: speeds `max(min_speed, s - dial_speed_by) .. min(top, s + dial_speed_by)`, each with `dial_yaw_by` extra clicks on each joint in turn (and on none). Try courses straightest first (sort click tuples by `sum(abs(c))`) and return at the first course whose base stays inside. Speed 0 is on the table if the current base is.
- [ ] **Step 4: Run** the test file — PASS.
- [ ] **Step 5: Commit** `feat(bots): escape check grades whether a ship can stay on the table next round`.

### Task 2: Evaluator escape penalties

**Files:**
- Modify: `armada/bots/evaluate.py` (`material`, `earned`, `EVALUATOR_WEIGHTS`)
- Modify: `armada/data/bots/beginner.toml` (`[search.weights]`: add `trapped`, `needs_navigate`)
- Modify: `armada/bots/profiles.py` (`HabitConfig.escape_command: str`, validated as a string) and `armada/data/bots/habits.toml` (`escape_command = "navigate"`)
- Modify: `armada/bots/seats.py` (`evaluate` passes the escape command)
- Test: `tests/bots/test_evaluate.py`, `tests/bots/test_profiles.py`

**Interfaces:**
- Consumes: Task 1 `escape_level`, `navigate_ready`, `Escape`.
- Produces: `EVALUATOR_WEIGHTS["material"] == ("damage", "shields", "threat", "trapped", "needs_navigate")`. Evaluators keep their signature `(game, player, weights)` plus a keyword `escape_command: str | None = None` on `material`, `earned`, `material_rating` (None: escape terms skipped); `SearchSeat.choose`'s `evaluate` passes `self.profile.habits.escape_command` (one command name for the whole bot, in its habits file).

- [ ] **Step 1: Failing tests:**
  - `test_trapped_ship_costs_its_owner`: hand-place a surviving ship `TRAPPED`; `earned` for its owner's opponent is unchanged and its owner's earned drops by `weights["trapped"] * card.points` (compare a game copy with weight 0 vs the configured weight).
  - `test_needs_navigate_penalty_skipped_with_navigate_ready`: a `NEEDS_NAVIGATE` ship costs `weights["needs_navigate"] * points` without navigate and nothing once a navigate token is added.
  - `test_destroyed_ship_has_no_escape_penalty`.
  - `test_zero_escape_weights_match_old_values`: with both weights 0, `material_rating` equals the value computed by the old formula (existing tests' expected numbers stand).
  - Profile test: habits `escape_command` missing or non-string is rejected with the key named.
- [ ] **Step 2: Run** the two test files — expect failures.
- [ ] **Step 3: Implement.** Only work out escape levels when either weight is nonzero (as `_threats` does for threat). Start `beginner.toml` with `trapped = 1.0` and `needs_navigate = 0.5`, commented as first guesses to be tuned in Task 5.
- [ ] **Step 4: Run** `python -m pytest tests/bots -q` — PASS.
- [ ] **Step 5: Commit** `feat(bots): evaluator charges positions a ship cannot leave safely`.

### Task 3: Habit course and dial rules use the escape check

**Files:**
- Modify: `armada/bots/habits.py` (`_course_score`, `set_dial`)
- Modify: `armada/bots/profiles.py` (`HabitConfig` + `build_habits`: `escape_dial: bool`, `escape_course: bool`)
- Modify: `armada/data/bots/habits.toml` (the two keys, commented)
- Test: `tests/bots/test_habits.py`, `tests/bots/test_profiles.py`

**Interfaces:**
- Consumes: Task 1.
- Produces: `_course_score` unchanged in signature; `HabitConfig` gains the two fields (style files may override them like any habit).

- [ ] **Step 1: Failing tests:**
  - `test_course_avoids_trapped_end_position`: a ship whose straightest course ends on the table but `TRAPPED`, while another course ends `FREE`; with `escape_course = true` the habit picks a course that is not `TRAPPED`.
  - `test_course_needs_navigate_ok_when_navigate_ready`: same with a `NEEDS_NAVIGATE` end and a navigate token held → that end is not penalized.
  - `test_set_dial_navigates_when_escape_needs_it`: an enemy in range (so the old rule picks `dial_near`), ship at a pose where a straight move at its speed ends `NEEDS_NAVIGATE` → `set_dial` returns `escape_command`; with `escape_dial = false` it returns `dial_near`.
  - `test_escape_switches_off_restores_old_choices`: with both switches false, `course` and `set_dial` match their old answers on the `game_at` seeds already used in the file.
  - Profile tests for the two new keys (missing, wrong type).
- [ ] **Step 2: Run** — expect failures.
- [ ] **Step 3: Implement.** In `_course_score`, after the existing penalties, add `offboard_penalty` when `escape_course` and the end position is `TRAPPED`, or `NEEDS_NAVIGATE` without `navigate_ready`. In `set_dial`, before the existing choice: when `escape_dial`, run the ship's straight course (all-zero clicks) at its speed on a pose copy and, if that end is `NEEDS_NAVIGATE` or worse, return the `escape_command` option if offered. Ships with dials set several rounds ahead get the same test (it is a heuristic; note this in the docstring).
- [ ] **Step 4: Run** `python -m pytest tests/bots -q` — PASS.
- [ ] **Step 5: Commit** `feat(bots): habits steer clear of positions they cannot escape and dial navigate to get out`.

### Task 4: Search expands options in the habit's order

**Files:**
- Modify: `armada/bots/ismcts.py` (`Node`, `_select`, `_iterate`, `_search_trees`, `search`)
- Modify: `armada/bots/seats.py` (`SearchSeat.choose` supplies the order)
- Modify: `armada/bots/habits.py` (public `course_ranking(game, decision, cfg) -> list[Hashable]`, best first, ties in option order — `course` then picks `course_ranking(...)[0]`)
- Modify: `armada/bots/profiles.py` (`SearchConfig.ordered_kinds: tuple[str, ...]`), `armada/data/bots/beginner.toml` (`ordered_kinds = ["course"]`)
- Test: `tests/bots/test_ismcts.py`, `tests/bots/test_habits.py`, `tests/bots/test_search_seat.py`

**Interfaces:**
- Produces: `Order = Callable[[SearchGame, Decision], Sequence[Hashable]]`; `search(..., order: Order | None = None)` and `_search_trees(..., order=None)`. A node computes the order once, on its first visit for the decider, and keeps it (`Node.order: tuple[Hashable, ...] | None`). Expansion takes the first unvisited option in that order; options missing from the callback's answer follow in decision order; payloads not in the decision are ignored. `search` returns visits keyed in the root node's order, so `pick`'s first-on-ties follows it.

- [ ] **Step 1: Failing tests:**
  - `test_order_none_is_bit_identical`: the existing toy-game search results with `order=None` equal today's (reuse existing fixtures and expected values).
  - `test_expansion_follows_order_with_few_iterations`: a toy decision with 10 options, `iterations = 3`, `order` reversed → the three visited options are the last three in list order, and `pick` at temperature 0 returns the last option.
  - `test_order_with_unknown_and_missing_payloads`: an order listing a foreign payload and only half the options → every option still visited exactly once with `iterations == len(options)`.
  - `test_order_does_not_override_visits`: with enough iterations that one option clearly wins on reward, a reversed order still picks the winner.
  - `test_course_ranking_first_is_course_choice` in `test_habits.py`.
  - `test_seat_orders_course_by_habit`: a `SearchSeat` whose profile has `iterations = 1` and `ordered_kinds = ["course"]` answers a `course` decision with `course_ranking(...)[0]`.
- [ ] **Step 2: Run** — expect failures.
- [ ] **Step 3: Implement.** In `SearchSeat.choose`, pass `order` only when `s.ordered_kinds` is non-empty; the callback returns `course_ranking(g.game, d, habits-of-d.player)` for kinds in `ordered_kinds` and `[]` otherwise.
- [ ] **Step 4: Run** `python -m pytest tests/bots -q` — PASS.
- [ ] **Step 5: Commit** `fix(bots): search expands options in the habit's order, not list order`.

### Task 5: Measure, tune and record

**Files:**
- Modify: `armada/bots/arena.py` (`ArenaResult.off_table: tuple[float, float]`, mean own ships lost off the table per game: destroyed ships in the final state whose base is not `inside_play_area`; printed per seat)
- Modify: `armada/data/bots/beginner.toml`, `armada/data/bots/habits.toml`, style files only if a style regresses (comments record the measurements, as the threat weight does)
- Test: `tests/bots/test_arena.py` (or the existing arena test location): a finished game with a ship hand-moved off the table and destroyed counts 1 off-table loss; one destroyed by damage counts 0.

- [ ] **Step 1: Failing arena test**, run, implement, pass, commit `feat(arena): report ships lost off the table`.
- [ ] **Step 2: Baseline on `main`** (stash or a worktree): arena, 20 games, seed 0, for `habit habit`, `beginner beginner`, `beginner habit`, `beginner random`, `beginner@aggressive beginner@passive`. Record wins, margin, off-table losses.
- [ ] **Step 3: Same runs on the branch.** Expected: off-table losses fall sharply for every pair; beginner still beats habit and random.
- [ ] **Step 4: Tune** `trapped` / `needs_navigate` (try 0.5, 1.0, 2.0 for `trapped`) only if Step 3 misses; keep the best and record the numbers in the data file comments.
- [ ] **Step 5: Speed check:** `python -m pytest tests/bots/test_bot_benchmarks.py --benchmark-only` (or the speed benchmark the beginner profile comment cites); mean searched-decision time within about 10% of the baseline. If not, profile and cache inside `escape_level` before loosening anything.
- [ ] **Step 6: Full suite** `python -m pytest -q` and the slow strength check `python -m pytest -q -m slow`; run `-m styles` once before merging. Commit `chore(bots): tune escape weights` with the measurements in the message.


> **Deviation (2026-12-03, measured):** the search orders courses by safety penalty only (`course_safety_ranking`), not the habit's full preferred order, because the full order cost strength. The habit course rule also gained `leave_table_penalty`. The escape cost is credited to the opponent's earned (like damage) rather than subtracted from the owner's, so the aggression-weighted total also drops for a side's own trapped ship.
