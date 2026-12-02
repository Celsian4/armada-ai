# Bot Play Styles Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Five play styles (hyperpassive, passive, neutral, aggressive, hyperaggressive) for the habit and beginner bots, chosen per seat as `<seat>@<style>` from a second dropdown in the display, `--seats` and the arena.

**Architecture:** Style files in `armada/data/bots/styles/` overlay a bot's profile and habits. The search rewards each player by `(earned[p] − earned[o]) + a_p × (earned[p] + earned[o])`, with the bot's own aggression and the opponent assumed neutral; playouts use styled habits for the bot's side and neutral habits for the opponent. The seat registry parses `name@style`; runner and arena move onto the registry.

**Tech Stack:** Python 3.12 standard library, pytest; the display page is plain JS (`armada/display/static/app.js`).

**Spec:** `docs/superpowers/specs/2026-12-02-bot-play-styles-design.md` (approved by Carter 2026-12-02). Read it before any task.

## Global Constraints

- No numbers in code (Carter's rule): aggression values, habit overrides and thresholds live in TOML; tests read expected values from config.
- Neutral must play exactly as today: `beginner` and `beginner@neutral` give identical game records to the current `beginner` for the same seeds.
  (Changed 2026-12-02 by Carter's choice: neutral now closes in through the evaluator's threat term; `beginner` and `beginner@neutral` still play identically. See spec section 2, goal 2.)
- Existing seat names, records and saved games keep working; neutral is sent as the plain seat name.
- Bots see only observations, the context, their seed and profile (unchanged anti-goal); reproducible with seeded rngs.
- Every style stays within the beginner's time target (about 0.5 s per searched decision on one core).
- Commits end with the session's attribution lines; branch `claude/project-thread-y5sd2h`.

## Review Focus

1. `beginner@` (empty style), `beginner@unknown`, `random@aggressive`, `human@passive`: clear errors naming the seat and the known styles, never a crash or silent neutral. Test in Task 4.
2. A saved game whose seat names include a style that this install doesn't have: the display must warn and fall back (as it does for unknown seats), not fail to load. Test in Task 5.
3. Aggression exactly ±1 (hyper styles): rewards must stay finite and the search must still return legal choices; a hyperpassive bot that never attacks must not stall the game. Test in Tasks 2 and 6.
4. A style file overriding a key that doesn't exist, or a nested key with the wrong type: rejected at load naming file and key. Test in Task 1.
5. Neutral regression: the neutral beginner's choices are byte-identical to today's. Test in Task 3.

---

### Task 1: Style files and loading

**Files:**
- Create: `armada/bots/styles.py`, `armada/data/bots/styles/{hyperpassive,passive,neutral,aggressive,hyperaggressive}.toml`
- Modify: `armada/bots/profiles.py` (new search keys; build a profile from a raw dict), `armada/data/bots/beginner.toml` (`aggression = 0.0`, `opponent_aggression = 0.0`), `pyproject.toml` (package-data `bots/styles/*.toml`)
- Test: `tests/bots/test_styles.py`, `tests/bots/test_profiles.py`

**Interfaces:**
- `SearchConfig` gains `aggression: float` and `opponent_aggression: float`, each validated in [−1, 1].
- `@dataclass(frozen=True) class Style`: `name: str`, `label: str`, `order: int`, `search: Mapping` (overrides), `habits: Mapping` (overrides).
- `style_names() -> list[str]` (sorted by `order`), `load_style(name: str) -> Style` (ValueError naming known styles on unknown).
- `styled_profile(profile: str | Path, style: str | None) -> BotProfile`: loads the profile and its habits as raw TOML, deep-merges the style's `[search]` onto the profile's `[search]` and the style's `[habits]` onto the habits table, then validates through the existing loaders. A style key not present in the base (at any depth) raises ValueError naming the style file and dotted key. `style=None` or `"neutral"` gives a profile equal to `load_profile(profile)`.
- `styled_habits(style: str | None) -> HabitConfig` for the habit bot (habit overrides only).
- Style file shape: `label`, `order`, optional `[search]`, optional `[habits]`. Starting values (tuned in Task 6): hyperpassive `aggression = -1.0`, passive `-0.5`, neutral `0.0`, aggressive `0.5`, hyperaggressive `1.0`; habit overrides as first guesses with comments (e.g. `engage_distance_band` lower for passive styles, higher for aggressive).

- [ ] **Step 1: Failing tests:** `test_style_names_in_order` (five names, order from files); `test_neutral_profile_equals_beginner`; `test_aggressive_overrides_apply` (aggression and an overridden habit read back from the style file); `test_unknown_override_key_rejected` and `test_wrong_type_nested_override_rejected` (tmp style dir; Review Focus 4); `test_aggression_out_of_range_rejected`.
- [ ] **Step 2: Run** `python -m pytest tests/bots/test_styles.py tests/bots/test_profiles.py -q` — Expected: FAIL.
- [ ] **Step 3: Implement.** `styles.py` takes an optional `styles_dir: Path` for tests.
- [ ] **Step 4: Run** — Expected: PASS.
- [ ] **Step 5: Commit** `feat(bots): play style files and styled profiles`.

---

### Task 2: Per-player rewards in the evaluator and search

**Files:**
- Modify: `armada/bots/evaluate.py`, `armada/bots/ismcts.py`, `armada/bots/search_game.py` (if `scores()` docs change), `tests/bots/toy_games.py`
- Test: `tests/bots/test_evaluate.py`, `tests/bots/test_ismcts.py`

**Interfaces:**
- `EVALUATORS[name]` becomes `(game, weights) -> tuple[float, float]`: each player's *earned* (score plus weighted damage and shield credit on the other side's surviving ships). `material(game, player, weights)` stays as `earned[p] − earned[o]` for callers and tests.
- `search(root_games, player, cfg, rng, playout, evaluate, aggression: tuple[float, float] = (0.0, 0.0))`; `evaluate(g) -> tuple[float, float]`. Each tree owner q's reward: `(e[q] − e[o] + aggression[q] × (e[q] + e[o])) / cfg.reward_scale`, with `e = g.scores()` at game end, else `evaluate(g)`.
- With aggression (0, 0) the rewards equal today's for both trees (the opponent's reward is the exact negation).

- [ ] **Step 1: Failing tests:** `test_earned_difference_equals_material`; `test_zero_aggression_matches_old_rewards` (same visits as the pre-change search on TrapGame for a fixed seed — record the expected visits from the current code before changing it); new toy `TradeGame` (option `trade`: both sides earn +2; option `hold`: both 0): aggressive player (a = 1) picks `trade`, passive (a = −1) picks `hold`, neutral indifferent (both visited); `test_hyper_aggression_rewards_finite` (Review Focus 3).
- [ ] **Step 2: Run** `python -m pytest tests/bots/test_ismcts.py tests/bots/test_evaluate.py -q` — Expected: new tests FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** the two files plus `tests/bots/test_search_seat.py` — Expected: PASS (SearchSeat adapted minimally to the new evaluate signature here; styles wiring is Task 3).
- [ ] **Step 5: Commit** `feat(bots): per-player rewards with aggression in the search`.

---

### Task 3: Styled seats

**Files:**
- Modify: `armada/bots/seats.py`
- Test: `tests/bots/test_search_seat.py`, `tests/bots/test_habit_seat.py`

**Interfaces:**
- `SearchSeat(seed, profile="beginner", style: str | None = None)` uses `styled_profile`; passes `aggression = (own, opponent_aggression)` ordered by player index; playout uses the styled habits for decisions of its own player and neutral habits (`load_profile(profile).habits`) for the opponent's.
- `HabitSeat(seed, cfg=None, style: str | None = None)`; `habit_seat(*, seed, player, style=None)`, `beginner_seat(*, seed, player, style=None)`.

- [ ] **Step 1: Failing tests:** `test_neutral_style_identical_to_unstyled` (record answers of beginner vs habit and beginner@neutral vs habit for 1 seed, small-iteration tmp profile: equal; Review Focus 5); `test_styled_seats_complete_games` (each style vs random, 1 game, small budget); `test_opponent_playouts_use_neutral_habits` (spy on the policy: configs passed for opponent decisions equal neutral habits).
- [ ] **Step 2: Run** — Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** `python -m pytest tests/bots -q` — Expected: PASS.
- [ ] **Step 5: Commit** `feat(bots): habit and search seats take a play style`.

---

### Task 4: Styled seat names in the registry, runner and arena

**Files:**
- Modify: `armada/seats/registry.py`, `armada/seats/seats.toml`, `armada/seats/runner.py`, `armada/bots/arena.py`, `armada/bots/seats.py` (remove `SEAT_FACTORIES`)
- Test: `tests/seats/` (registry tests — find the display branch's registry tests), `tests/bots/test_strength.py` (arena CLI), runner tests

**Interfaces:**
- `seats.toml` entries are a string `"module:factory"` or a table `{ factory = "module:factory", styles = "module:function" }`; the styles function returns `list[tuple[str, str]]` (name, label) in order — add `style_choices()` to `armada/bots/styles.py`.
- `STYLE_SEP = "@"`; `split_seat(name) -> tuple[str, str | None]`; `seat_styles(base: str) -> list[tuple[str, str]]` (empty for unstyled seats and `human`); `make_seat("beginner@aggressive", seed, player)` calls the factory with `style="aggressive"`; plain names call it without `style`. `validate_seat_name(name)` raises ValueError for unknown base, unknown style, style on an unstyled seat, or an empty style (Review Focus 1). `seat_names()` still returns bare names.
- Runner `--seats` and arena positional seats accept any registry name with optional `@style` (validated with `validate_seat_name`, not argparse `choices`); `human` is rejected with a message saying it needs the display; `terminal` stays runner-only.

- [ ] **Step 1: Failing tests:** registry parsing/validation cases (Review Focus 1); `make_seat("habit@passive")` is a HabitSeat with passive habits; runner `main(["--seats","terminal","beginner@aggressive", ...])` builds the styled seat (use a stub input or check `_seat`); arena CLI accepts `beginner@aggressive habit`; arena rejects `human`.
- [ ] **Step 2: Run** — Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** `python -m pytest -q` (fast suite) — Expected: PASS.
- [ ] **Step 5: Commit** `feat(seats): styled seat names in the registry, runner and arena`.

---

### Task 5: Style dropdown in the display

**Files:**
- Modify: `armada/display/server.py` (options and seat validation), `armada/display/static/app.js`, `armada/display/static/style.css` if needed
- Test: `tests/display/test_server.py`, `tests/display/test_page.py` (page tests run only where `ARMADA_CHROMIUM` and playwright are available; the container has Chromium at `/opt/pw-browsers/chromium` and Playwright preinstalled)

**Interfaces:**
- `/api/options` adds `"styles": {seat: [[name, label], ...]}` for seats that take styles.
- New game and load validate each seat with `validate_seat_name`.
- Page: each seat picker gets a style `<select>` beside it, disabled when the chosen seat has no styles, defaulting to neutral; `chosenSeats()` returns `base` for neutral, else `base@style`; `buildSeatPickers` splits saved names back into both selects; an unknown style warns and falls back to neutral (Review Focus 2), as unknown seats fall back to human.

- [ ] **Step 1: Failing tests:** server options include styles for habit and beginner only; server rejects `beginner@nope`; page test: choose beginner + aggressive for P1, start a game, the scene's seat names show `beginner@aggressive`; loading a record with `beginner@aggressive` sets both selects; loading `beginner@unknown` warns and uses neutral.
- [ ] **Step 2: Run** `python -m pytest tests/display -q` (with `ARMADA_CHROMIUM=/opt/pw-browsers/chromium` for page tests) — Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** — Expected: PASS.
- [ ] **Step 5: Commit** `feat(display): play style dropdown beside each seat`.

---

### Task 6: Arena style metrics, tuning and checks

**Files:**
- Modify: `armada/bots/arena.py`, `armada/data/bots/styles/*.toml` (tuned values with measurement comments), `tests/bots/data/strength.toml`, `tests/bots/test_strength.py`, `tests/bots/test_bot_benchmarks.py`, `README.md`

**Interfaces:**
- `ArenaResult` gains per-seat means: `destroyed: tuple[float, float]` (final score), `lost: tuple[float, float]`, `damage_dealt: tuple[float, float]` (damage cards on surviving enemy ships plus hull of destroyed enemy ships, read from the final game state via `replay(record)`); the CLI prints them.
- Tuning: for each style, 20 games against the neutral beginner (sides alternating) on core_learn; adjust habit overrides (and, within the time target, search overrides) until total score (destroyed + lost) and damage dealt are ordered hyperpassive < passive < neutral < aggressive < hyperaggressive. Record results in the style files' comments. If an adjacent pair can't be separated within the time target, keep the best values found and report it (spec section 8).
- Checks: a `slow` test over fixed seeds asserts the ordering of mean total score across the five styles, thresholds and game counts in `strength.toml`; the neutral beginner's existing strength checks unchanged; the benchmark asserts every style's mean decision time against `beginner_decision`'s target; a test plays a hyperpassive vs hyperpassive game to the end (Review Focus 3).
- README: how to pick a style (display dropdown, `--seats terminal beginner@aggressive`, arena).

- [ ] **Step 1: Failing tests:** arena metrics on 2 random-vs-random games (destroyed/lost consistent with scores; damage_dealt ≥ destroyed points' hull share); ordering slow test reading `strength.toml`; hyperpassive mirror game completes.
- [ ] **Step 2: Run** — Expected: FAIL.
- [ ] **Step 3: Implement metrics, then tune** (parallel processes allowed for experiments, single process for timing; scripts in the scratchpad, not the repo).
- [ ] **Step 4: Run** `python -m pytest -q`, `python -m pytest tests/bots -m slow -q`, `ARMADA_ENFORCE_BENCH=1 python -m pytest tests/bots/test_bot_benchmarks.py --benchmark-only` — Expected: PASS.
- [ ] **Step 5: Commit** `feat(bots): tuned play styles with arena metrics and ordering checks`.

## Final steps

- [ ] Whole-branch review, one fix wave, re-review.
- [ ] PR from `claude/project-thread-y5sd2h` to `main` with the tuning table.
