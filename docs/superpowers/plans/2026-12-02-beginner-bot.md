# Beginner Bot Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A habit bot (rules of thumb, no search) and a beginner bot (multiple-observer ISMCTS with a small budget, habit playouts and a final-pick temperature), both playing through the existing seat interface.

**Architecture:** New package `armada/bots/`. The search core is generic over a small `SearchGame` protocol so it can be tested on a toy game; an adapter wraps the engine's `Game`. Bots receive the public `EngineContext` through an optional `begin_game(ctx, player)` hook and only ever see `Observation`s at the root; inside the search they work on determinized games. All tunables live in `armada/data/bots/*.toml`.

**Tech Stack:** Python 3.12, standard library (`random`, `math`, `tomllib`, `dataclasses`), pytest, pytest-benchmark. No new dependencies.

**Spec:** `docs/superpowers/specs/2026-12-02-beginner-bot-design.md` (approved by Carter 2026-12-02). Read it before any task.

## Global Constraints

- No numbers in bot code: every budget, weight, threshold, temperature and preference comes from `armada/data/bots/*.toml` (Carter's rule). Tests read expected values from the loaded config, not literals. Loop indexes and `0`/`1` player indexes are fine.
- A bot's choice depends only on its `Observation`, the `EngineContext`, its seed and its profile. It never touches the true `Game`. Inside the search, playouts and the evaluator may read determinized games.
- No rules logic in bots: bots pick among `decision.options` and learn consequences only by running the engine.
- Reproducible: all randomness from `random.Random` instances seeded at seat construction; budgets count iterations; the wall-clock cap is off by default; never iterate over a `set` or rely on dict order from untrusted sources when it affects a choice.
- Beginner target: about 0.5 s per searched decision on one core (Carter, 2026-12-02); if strength and speed conflict, speed wins.
- Do not change `Seat` protocol's required method, `play()`'s signature, or the engine. The display thread owns `armada/seats/registry.py` and `armada/seats/seats.toml`; do not create them (Task 9 explains the hand-off).
- Rewards use `Game.result().scores` (raw fleet points per player), never `margin` (it is absolute and may be capped by a margin-of-victory table).
- Commits end with the session's attribution lines; work on branch `claude/project-thread-y5sd2h`.

## Review Focus

1. A decision kind the habit policy has no rule for (squadrons, upgrades later, `overlap_closest`, `obstacle_order`): the bot must still answer legally, via the seeded random default. Test in Task 4.
2. A ship whose every course option leaves the table or overlaps: the habit course rule must still return one of the options (the least bad), never raise. Test in Task 4.
3. The bot asked to decide when the opponent's fleet is already destroyed or the game is in its last round: search must cope with playouts that end immediately (zero-length playouts) without division by zero. Test in Task 7.
4. An option legal in some determinizations and not others (e.g. a target only in range under one guessed dial): availability-aware selection must never pick an option illegal in the current determinization. Test in Task 6.
5. A profile TOML with a typo'd key or a missing key: load must fail with a clear `ValueError` naming the file and key, not silently use a default. Test in Task 1.

---

## File Structure

| File | Responsibility |
|---|---|
| `armada/data/bots/habits.toml` | habit thresholds and preference orders |
| `armada/data/bots/beginner.toml` | the beginner search profile |
| `armada/bots/__init__.py` | package marker |
| `armada/bots/profiles.py` | `HabitConfig`, `SearchConfig`, `BotProfile`, `load_habits`, `load_profile` |
| `armada/bots/habits.py` | `habit_choice` and the per-kind rules |
| `armada/bots/evaluate.py` | position evaluators and their name registry |
| `armada/bots/search_game.py` | `SearchGame` protocol and `EngineSearchGame` adapter |
| `armada/bots/ismcts.py` | `search()`: MO-ISMCTS core |
| `armada/bots/seats.py` | `HabitSeat`, `SearchSeat`, factories `habit_seat`, `beginner_seat` |
| `armada/bots/arena.py` | many games between two seat kinds; CLI |
| `armada/seats/runner.py` | call `begin_game`; `--seats` gains `habit`, `beginner` |
| `pyproject.toml` | package-data for `armada/data/bots/*.toml` |
| `tests/bots/…` | tests per module; `tests/bots/data/strength.toml` thresholds |

---

### Task 1: Bot profiles and data

**Files:**
- Create: `armada/bots/__init__.py`, `armada/bots/profiles.py`, `armada/data/bots/habits.toml`, `armada/data/bots/beginner.toml`
- Modify: `pyproject.toml` (`"armada.data" = ["*.toml", "ship_geometry/*.toml", "bots/*.toml"]`)
- Test: `tests/bots/__init__.py`, `tests/bots/test_profiles.py`

**Interfaces:**
- Produces:
  - `@dataclass(frozen=True) class HabitConfig` with fields: `engage_distance_band: int` (distance band index at or below which an enemy counts as "in range" for dial choice), `repair_shield_fraction: float`, `edge_margin_mm: float`, `brace_damage_threshold: int`, `token_order: tuple[str, ...]`, `accuracy_order: tuple[str, ...]`, `pass_when_nothing_useful: bool`, `dial_far: str`, `dial_near: str`, `dial_repair: str`.
  - `@dataclass(frozen=True) class SearchConfig`: `iterations: int`, `exploration: float`, `temperature: float` (0 means most-visited), `playout_policy: str`, `evaluator: str`, `dial_guesser: str`, `cutoff: str` (`"round_end"` or `"game_end"`), `reward_scale: float`, `habit_only: tuple[str, ...]`, `time_cap_s: float | None`, `weights: Mapping[str, float]` (evaluator weights, e.g. `damage`, `shields`).
  - `@dataclass(frozen=True) class BotProfile`: `name: str`, `search: SearchConfig`, `habits: HabitConfig`.
  - `load_habits(path: Path | None = None) -> HabitConfig` (default `armada/data/bots/habits.toml`).
  - `load_profile(name_or_path: str | Path) -> BotProfile`: a name loads `armada/data/bots/<name>.toml`; the profile file names its habits file with `habits = "habits"` (resolved the same way).
- Unknown or missing keys raise `ValueError` naming the file and key. `time_cap_s` is optional (absent = None). `temperature >= 0`, `iterations >= 1`, `reward_scale > 0`, `cutoff` in the two allowed values.

- [ ] **Step 1: Write the failing tests**

```python
def test_beginner_profile_loads():
    p = load_profile("beginner")
    assert p.name == "beginner"
    assert p.search.iterations >= 1 and p.search.reward_scale > 0
    assert p.search.playout_policy == "habit" and p.search.dial_guesser == "uniform"
    assert p.search.cutoff in ("round_end", "game_end")
    assert p.search.time_cap_s is None
    assert p.habits == load_habits()

def test_unknown_key_rejected(tmp_path):  # Review Focus 5
    # copy beginner.toml, add `itterations = 3` under [search]
    with pytest.raises(ValueError, match="itterations"):
        load_profile(bad)

def test_missing_key_rejected(tmp_path):
    # copy beginner.toml without `exploration`
    with pytest.raises(ValueError, match="exploration"):
        load_profile(bad)

def test_token_order_names_ruleset_tokens():
    names = set(load_ruleset("amg-1.6.0").rules.defense_tokens)  # adapt to the compiled ruleset's token list
    assert set(load_habits().token_order) <= names
```

- [ ] **Step 2: Run** `pytest tests/bots/test_profiles.py -v` — Expected: FAIL (module missing).
- [ ] **Step 3: Write the two TOML files and `profiles.py`.** Starting values (placeholders, tuned in Task 9): `iterations = 60`, `exploration = 0.7`, `temperature = 0.5`, `playout_policy = "habit"`, `evaluator = "material"`, `dial_guesser = "uniform"`, `cutoff = "round_end"`, `reward_scale` = 100.0, `habit_only = []`, `[search.weights] damage = 1.0, shields = 0.25`. Habits: `token_order = ["brace", "redirect", "evade"]` filtered to tokens the ruleset defines, `dial_far = "navigate"`, `dial_near = "concentrate_fire"`, `dial_repair = "repair"` (use the ruleset's exact command names from `game.toml`), others sensible with a comment each. Put a header comment in each file saying values are first guesses tuned with the arena.
- [ ] **Step 4: Run** the tests — Expected: PASS.
- [ ] **Step 5: Commit** `feat(bots): bot profiles and habit config as data`.

---

### Task 2: Seats get the rules context

**Files:**
- Modify: `armada/seats/base.py` (document the optional hook), `armada/seats/runner.py` (`play`)
- Test: `tests/seats/test_runner.py`

**Interfaces:**
- Produces: optional seat method `begin_game(self, ctx: EngineContext, player: int) -> None`. `play()` calls it on every seat that has it (`hasattr`), once, after `new_game` and before the first `current()`. The display thread calls it the same way.

- [ ] **Step 1: Failing test** `test_begin_game_called_once_before_first_choice`: a recording seat wrapping `RandomSeat` stores `(ctx, player)` calls and asserts it was called exactly once per seat with `player == index` and `ctx is not None` before its first `choose`; a seat without the method still works (existing tests).
- [ ] **Step 2: Run** `pytest tests/seats/test_runner.py -v` — Expected: new test FAILS.
- [ ] **Step 3: Implement** in `play()`; add a docstring paragraph to `Seat` describing the hook (no Protocol member, so existing seats stay valid).
- [ ] **Step 4: Run** — Expected: PASS, all runner tests.
- [ ] **Step 5: Commit** `feat(seats): optional begin_game hook gives seats the rules context`.

---

### Task 3: Habit policy, non-movement decisions

**Files:**
- Create: `armada/bots/habits.py`
- Test: `tests/bots/test_habits.py`, `tests/bots/conftest.py` (fixtures: compiled ruleset, `core_learn` game advanced to a given decision kind by a seeded random driver)

**Interfaces:**
- Consumes: `HabitConfig` (Task 1).
- Produces:
  - `habit_choice(game: Game, decision: Decision, cfg: HabitConfig, rng: random.Random) -> Hashable` — returns the payload of one of `decision.options`. `game` is a (determinized) game whose pending decision is `decision`. Dispatches on `decision.kind` through a module dict `RULES: dict[str, Callable[[Game, Decision, HabitConfig, random.Random], Hashable]]`; kinds missing from `RULES` use `rng.choice(decision.options).payload`.
  - Helpers (public, used by Tasks 4 and 5): `nearest_enemy_distance(game: Game, uid: int) -> float` (mm, `component_distance` between `ShipState.placed(ctx.shapes)` components; `inf` if no enemy remains), `expected_damage(ctx: EngineContext, dice: tuple[int, int, int]) -> float` (sum over colors of count × mean hit+crit icons per face, from the ruleset's dice data; colors in `BATTERY_COLORS` order).
- Rules in this task: `set_dial`, `activate_ship`, `dial_or_token`, `use_command`, `spend_defense_token`, `spend_accuracy`, `critical_effect`, `remove_obstructed_die`, `redirect_amount`, `spend_points`, `block_choice`, `discard_command_token`, `use_effect`. Behaviour per spec section 5.4. Where the rule wants a preference among options, match on option payloads/labels; if no preferred option is present, fall back to the first option in canonical order (deterministic). Read the option payload shapes from `armada/rules/flow/*.py` and `armada/rules/blocks.py`.
- `set_dial`: `dial_repair` if any own hull zone's shields ≤ `repair_shield_fraction` × card maximum; else `dial_near` if `distance_band(...)` to the nearest enemy ≤ `engage_distance_band`; else `dial_far`. If the chosen command isn't an option, first option.
- `spend_defense_token`: spend the first token in `token_order` that is an option when the attack's current damage (read from the attack state in the game's bindings) ≥ `brace_damage_threshold`, else "done"; evade/redirect whenever available and damage > 0.

- [ ] **Step 1: Failing tests**, one per rule with a hand-reached position, expectations from `cfg`:

```python
def test_set_dial_far_navigates(game_at):
    g, d = game_at("set_dial", seed=0)              # opening: fleets far apart
    cfg = load_habits()
    assert habit_choice(g, d, cfg, random.Random(0)) == cfg.dial_far

def test_set_dial_repairs_when_shields_low(game_at): ...   # set a zone's shields to 0 on a clone, then ask
def test_defense_token_spent_over_threshold(game_at): ...
def test_unknown_kind_answers_legally():                  # Review Focus 1
    d = Decision(0, "made_up_kind", "?", (Option("a", "a"), Option("b", "b")))
    assert habit_choice(g, d, load_habits(), random.Random(1)) in ("a", "b")
def test_choice_is_deterministic_given_rng(game_at): ...  # same rng seed -> same payload over 50 decisions
```

- [ ] **Step 2: Run** `pytest tests/bots/test_habits.py -v` — Expected: FAIL.
- [ ] **Step 3: Implement** `habits.py` for the kinds above.
- [ ] **Step 4: Run** — Expected: PASS.
- [ ] **Step 5: Commit** `feat(bots): habit rules for commands, tokens and dice choices`.

---

### Task 4: Habit policy, movement and attacks

**Files:**
- Modify: `armada/bots/habits.py`
- Test: `tests/bots/test_habits.py`

**Interfaces:**
- Consumes: `nearest_enemy_distance`, `expected_damage`, `RULES` (Task 3).
- Produces: rules for `change_speed`, `add_yaw`, `course`, `attack_zone`, `attack_target`, `defending_zone`, `overlap_closest`, `obstacle_order`.
- Movement uses one-step lookahead: for each option, `c = game.clone(); c.apply(payload)`; for `course`, advance `c` until the moving ship's `Move` has resolved (the next pending decision belongs to a later step, or the ship's pose changed) and score the end pose: `-nearest_enemy_distance`, minus a large penalty from the config (`offboard_penalty`, add it to `HabitConfig` and `habits.toml`) when the ship is destroyed or its placed shape is within `edge_margin_mm` of the play area edge, minus the same penalty for overlap events emitted by the move. Ties: first in canonical order. Chance steps met while advancing a clone resolve with the clone's own rng. `change_speed`/`add_yaw`: pick the option whose best reachable course scores highest is too slow; instead `change_speed` raises speed while the nearest enemy is beyond `engage_distance_band` and lowers it when inside, `add_yaw` takes "none" unless the config enables it (`use_yaw: bool`, default false; add to config).
- Attacks: `attack_zone` → zone with the highest `expected_damage` of its battery; `attack_target` → target with the fewest remaining hull points, ties lowest uid; `defending_zone` → the option with the lowest current shields.
- `overlap_closest`, `obstacle_order`: first option (they are rule questions with no preference).

- [ ] **Step 1: Failing tests**:

```python
def test_course_moves_toward_enemy(game_at):
    g, d = game_at("course", seed=0)
    uid = dict(d.context)["ship"]
    before = nearest_enemy_distance(g, uid)
    p = habit_choice(g, d, load_habits(), random.Random(0))
    c = g.clone(); c.apply(p); advance_past_move(c, uid)   # test helper in conftest
    assert nearest_enemy_distance(c, uid) <= before

def test_course_all_bad_still_answers(game_at):            # Review Focus 2
    # place the ship at the table edge facing out on a clone, ask course; result is one of d.options

def test_attack_zone_picks_most_dice(game_at): ...
def test_defending_zone_lowest_shields(game_at): ...
```

- [ ] **Step 2: Run** — Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** — Expected: PASS.
- [ ] **Step 5: Commit** `feat(bots): habit rules for movement and attacks`.

---

### Task 5: Habit seat and whole games

**Files:**
- Create: `armada/bots/seats.py`
- Modify: `armada/seats/runner.py` (`--seats` choices add `habit`; `_seat` builds `HabitSeat`)
- Test: `tests/bots/test_habit_seat.py`

**Interfaces:**
- Consumes: `habit_choice`, `load_habits`, `determinize` (`armada/engine/observation.py`), `begin_game` hook (Task 2).
- Produces:
  - `class HabitSeat`: `__init__(self, seed: int, cfg: HabitConfig | None = None)`; `begin_game(ctx, player)`; `choose(obs, decision) -> Hashable` = `habit_choice(determinize(obs, ctx, rng), decision, cfg, rng)` using one `random.Random(seed)`. Raises `RuntimeError("begin_game was not called")` if `choose` runs first.
  - `habit_seat(*, seed: int, player: int) -> HabitSeat` (the display's registry factory signature).

- [ ] **Step 1: Failing tests**: `test_habit_vs_random_completes` (core_learn, seeds 0–4, both seat orders; `play()` returns a record with a winner); `test_habit_on_random_scenarios` (5 seeds of `random_scenario`); `test_habit_games_reproducible` (same seeds → identical `record.answers`); `test_choose_before_begin_game_raises`; `test_runner_cli_accepts_habit` (`main(["--seats", "habit", "random", "--seed", "0"]) == 0`).
- [ ] **Step 2: Run** `pytest tests/bots/test_habit_seat.py -v` — Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** — Expected: PASS. Also run `pytest tests/seats -v`.
- [ ] **Step 5: Commit** `feat(bots): habit seat plays whole games`.

---

### Task 6: Search core (MO-ISMCTS) on a toy game

**Files:**
- Create: `armada/bots/search_game.py`, `armada/bots/ismcts.py`
- Test: `tests/bots/toy_games.py`, `tests/bots/test_ismcts.py`

**Interfaces:**
- Produces in `search_game.py`:

```python
class SearchGame(Protocol):
    def clone(self) -> "SearchGame": ...
    def pending(self) -> Decision | Chance | None: ...   # None when over
    def apply(self, payload: Hashable) -> None: ...
    def resolve_chance(self) -> None: ...                # the game's own rng
    def scores(self) -> tuple[float, float]: ...         # final or evaluated, per player
    def round(self) -> int: ...
```

- Produces in `ismcts.py`:
  - `HIDDEN = "<hidden>"` sentinel.
  - `@dataclass class Node`: `edges: dict[Hashable, Edge]` where `Edge` holds `visits: int`, `total: float`, `available: int`, `child: Node | None`.
  - `search(root_games: Callable[[random.Random], SearchGame], player: int, cfg: SearchConfig, rng: random.Random, playout: Callable[[SearchGame, Decision, random.Random], Hashable], evaluate: Callable[[SearchGame, int], float]) -> dict[Hashable, int]` — runs `cfg.iterations` iterations (stopping early if `cfg.time_cap_s` is set and exceeded) and returns visit counts per root option payload, in the root decision's canonical option order (dict insertion order = option order).
  - `pick(visits: dict[Hashable, int], temperature: float, rng: random.Random) -> Hashable` — most-visited (first in order on ties) when `temperature == 0`, else sample ∝ `visits ** (1/temperature)`.
- Algorithm per iteration (spec 5.3):
  1. `g = root_games(rng)` (a fresh determinization). Each player p has a tree root `trees[p]`; a cursor per player starts at its root.
  2. **Selection and expansion.** All trees descend in lockstep while `g.pending()` is a Decision. Let `d` be it and `q = d.player`. In `trees[q]` at `q`'s cursor node, increment `available` on the edge of every option legal now. If some legal option has no edge visits yet, pick the first such option in canonical order (expansion) and mark this iteration as expanded; otherwise pick by availability-aware UCB1: maximise `total/visits + exploration * sqrt(ln(available)/visits)`. Apply the payload. Then move every player's cursor along the edge keyed by `payload` if `p == q` or `not d.hidden_from_opponent`, else by `HIDDEN`, creating that edge and child node if missing (so each tree gains at most one node per iteration). After the step that expanded, selection ends.
  3. **Chance** during selection or playout: `g.resolve_chance()`; cursors don't move (open loop).
  4. **Playout.** From there, answer each decision with `playout(g, d, rng)` until the game is over, or `cfg.cutoff == "round_end"` and `g.round()` is greater than the round at the root.
  5. **Reward** for player p: if over, `(s[p] - s[1-p]) / cfg.reward_scale` with `s = g.scores()`; else `evaluate(g, p) / cfg.reward_scale` (the evaluator returns p's score-difference estimate; the other player's reward is its negation).
  6. **Back-propagation.** In each tree, every edge traversed this iteration gets `visits += 1` and `total += ` the tree owner's reward. Edges where the owner did not decide (an opponent's visible move) are updated too; they are never selected from in that tree, only followed.
- The toy games in `tests/bots/toy_games.py` implement `SearchGame` directly:
  - `TrapGame`: player 0 picks `a` or `b`; then player 1 picks; `a` leads to +1 for p0 unless p1 replies `x` (−1); `b` gives +0.5 regardless. Correct root choice with a good budget: `b`.
  - `HiddenGuessGame`: player 1 secretly picks `h0`/`h1` (`hidden_from_opponent=True`), then player 0 guesses `g0`/`g1`; reward +1 for p0 if guess matches. Root is player 1's secret pick having already happened inside the determinizer (so root_games samples it); p0's tree must show both guesses near equal visits/value (no peeking).
  - `ShrinkingOptionsGame`: options at the root differ by determinization (option `c` legal only in half). Review Focus 4.
  - `ImmediateEndGame`: over after one decision. Review Focus 3.

- [ ] **Step 1: Failing tests**:

```python
def test_finds_safe_move_against_reply():
    v = search(lambda r: TrapGame(), 0, cfg(iterations=400, temperature=0), random.Random(0), first_option, zero_eval)
    assert pick(v, 0, random.Random(0)) == "b"

def test_hidden_opponent_choice_not_peeked():
    v = search(lambda r: HiddenGuessGame(secret=r.choice(["h0", "h1"])), 0, cfg(iterations=400), ...)
    assert abs(v["g0"] - v["g1"]) <= 400 * 0.2   # neither guess dominates

def test_option_illegal_in_this_determinization_never_applied(): ...  # ShrinkingOptionsGame raises on illegal apply
def test_immediate_end_game_no_error(): ...
def test_same_seed_same_visits(): ...
def test_pick_temperature_zero_is_argmax_first_on_ties(): ...
def test_pick_samples_proportionally(): ...   # 2000 draws, visits {a: 3, b: 1}, temperature 1 -> a ≈ 75% ± 5%
```

`cfg(...)` builds a `SearchConfig` by replacing fields on `load_profile("beginner").search` (no literals beyond the test's own budget).

- [ ] **Step 2: Run** `pytest tests/bots/test_ismcts.py -v` — Expected: FAIL.
- [ ] **Step 3: Implement** `search_game.py` (protocol only, adapter in Task 8) and `ismcts.py`.
- [ ] **Step 4: Run** — Expected: PASS.
- [ ] **Step 5: Commit** `feat(bots): MO-ISMCTS search core with toy-game tests`.

---

### Task 7: Evaluator

**Files:**
- Create: `armada/bots/evaluate.py`
- Test: `tests/bots/test_evaluate.py`

**Interfaces:**
- Produces: `EVALUATORS: dict[str, Callable[[Game, int, Mapping[str, float]], float]]` with `"material"`: `material(game: Game, player: int, weights) -> float` =
  `(s[p] - s[1-p])` from `game.result().scores` (works mid-game: destroyed ships count)
  `+ weights["damage"] * (Σ_enemy points × damage/hull − Σ_own same)` (damage = faceup + facedown count; destroyed ships excluded, since their points are already in the score)
  `+ weights["shields"] * (enemy shields lost − own shields lost)` (lost = card max − current, summed over zones).
- `get_evaluator(name: str)` raises `ValueError` listing known names.

- [ ] **Step 1: Failing tests**: symmetric start → 0.0; damaging an enemy ship on a clone increases player's value and decreases the opponent's by the same amount (`material(g, 0) == -material(g, 1)`); destroying an enemy ship changes the value by its points (from the card data) less the removed damage term; unknown name raises.
- [ ] **Step 2: Run** `pytest tests/bots/test_evaluate.py -v` — Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** — Expected: PASS.
- [ ] **Step 5: Commit** `feat(bots): material evaluator for cut-off playouts`.

---

### Task 8: Search seat (beginner) on the engine

**Files:**
- Create: `armada/bots/search_game.py` additions (`EngineSearchGame`), `SearchSeat` in `armada/bots/seats.py`
- Modify: `armada/seats/runner.py` (`--seats` adds `beginner`)
- Test: `tests/bots/test_search_seat.py`

**Interfaces:**
- Consumes: `search`, `pick` (Task 6), `EVALUATORS` (Task 7), `habit_choice` (Tasks 3–4), `load_profile` (Task 1), `determinize`.
- Produces:
  - `class EngineSearchGame(SearchGame)`: wraps `Game`; `pending()` = `game.current()`; `scores()` = `game.result().scores` (as floats); `round()` = `game.state.round`.
  - `PLAYOUT_POLICIES: dict[str, ...]` with `"habit"` (calls `habit_choice` on the wrapped game) and `"random"`; `DIAL_GUESSERS: dict[str, DialSampler | None]` with `"uniform": None` (determinize's default).
  - `class SearchSeat`: `__init__(self, seed: int, profile: BotProfile | str = "beginner")`; `begin_game(ctx, player)`; `choose(obs, decision)`: if `decision.kind in profile.search.habit_only`, answer like `HabitSeat`; else `visits = search(lambda r: EngineSearchGame(determinize(obs, ctx, r, guesser)), obs.player, ...)` and return `pick(visits, temperature, rng)`.
  - `beginner_seat(*, seed: int, player: int) -> SearchSeat`.
- The evaluate callback passed to `search` must return the score-difference estimate for the asked player using the profile's weights.

- [ ] **Step 1: Failing tests**:
  - `test_beginner_completes_games` (beginner vs random and beginner vs habit on core_learn, 2 seeds, both orders; mark `slow` for more than 2 games).
  - `test_beginner_reproducible` (same seeds → same record answers; 1 game, small `iterations` via a test profile written to `tmp_path`).
  - `test_no_peeking`: from a mid-game true game `g` at a bot decision, build `g2` = `g.clone()` with the opponent's dial stacks changed and each deck's draw pile reordered (only hidden data); check `observe(g, p) == observe(g2, p)` and that `SearchSeat(seed).choose` returns the same payload for both.
  - `test_habit_only_kinds_skip_search`: profile with `habit_only = ["set_dial"]`; patch `search` to raise; a `set_dial` decision still gets answered.
- [ ] **Step 2: Run** `pytest tests/bots/test_search_seat.py -v` — Expected: FAIL.
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** — Expected: PASS.
- [ ] **Step 5: Commit** `feat(bots): beginner search seat on the engine`.

---

### Task 9: Arena, tuning, strength and speed checks

**Files:**
- Create: `armada/bots/arena.py`, `tests/bots/data/strength.toml`, `tests/bots/test_strength.py`, `tests/bots/test_bot_benchmarks.py`
- Modify: `armada/data/benchmark_targets.toml` (add `beginner_decision` and its measured comment), `armada/data/bots/beginner.toml` and `habits.toml` (tuned values), `README.md` (how to play against the bots)

**Interfaces:**
- Produces: `arena(seat_a: str, seat_b: str, games: int, seed: int, scenario: str = "core_learn") -> ArenaResult` with `wins: tuple[int, int]`, `mean_margin_a: float` (mean of `scores[a] - scores[b]`), seats alternating sides each game; CLI `python -m armada.bots.arena habit random --games 20 --seed 0`. Seat kinds resolve through a dict `{"random": ..., "habit": habit_seat, "beginner": beginner_seat}` in `arena.py`; when the display's `armada/seats/registry.py` exists on main, switch to it and add `habit` and `beginner` to `seats.toml` (whichever branch merges second does this).
- Tuning procedure (record results in the PR description):
  1. Benchmark `SearchSeat.choose` over decisions from 3 seeded games; set `iterations` so the mean is at most 0.5 s on the cloud container (one core). Record target as mean × 1.5 in `benchmark_targets.toml`, as the existing entries do.
  2. Measure whether `set_dial` search beats `habit_only = ["set_dial"]` in a 20-game arena at equal time; keep the faster if strength is equal within noise.
  3. Tune `temperature` so beginner is visibly varied (two games from the same position diverge within the first round) while still meeting step 4.
- Strength thresholds in `strength.toml` (`[habit_vs_random] min_win_rate`, `[beginner_vs_random] min_win_rate`, `[beginner_vs_habit] min_mean_margin`, games and seed per matchup). Per Carter's choice, `beginner_vs_habit.min_mean_margin` may be 0 (match, not necessarily beat).

- [ ] **Step 1: Failing tests**: `test_arena_counts_games` (2 random-vs-random games; wins sum to 2); strength tests marked `slow` reading `strength.toml`; `test_beginner_decision_speed` benchmark (skipped by default like the others, enforced with `ARMADA_ENFORCE_BENCH=1`).
- [ ] **Step 2: Run** `pytest tests/bots/test_strength.py -m slow -v` — Expected: FAIL (arena missing).
- [ ] **Step 3: Implement `arena.py`, then tune per the procedure.** Write the measurements into the commit message and into comments in the TOML files.
- [ ] **Step 4: Run** `pytest -q` (full fast suite) and `pytest tests/bots -m slow -v` and `ARMADA_ENFORCE_BENCH=1 pytest tests/bots/test_bot_benchmarks.py --benchmark-enable` — Expected: all PASS.
- [ ] **Step 5: Commit** `feat(bots): arena, tuned beginner profile, strength and speed checks`.

---

## Final steps

- [ ] Whole-branch review (requesting-code-review), fix wave, re-review.
- [ ] Open the PR from `claude/project-thread-y5sd2h` to `main` with the tuning measurements.
