# Rules Engine (Slice 1) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A seat-agnostic Armada rules engine that plays complete ships-only core-set games (Victory II vs CR90 A + Nebulon-B Escort) under Rules Reference 1.6.0, with card-like rules loaded from TOML rulesets, ready for search and self-play.

**Architecture:** A stack of immutable steps drives the game; each step changes state, raises a chance event or asks one player a decision with legal options. Flow (rounds, phases, activation, attack, maneuver) is Python modules named by a ruleset manifest; card-like rules (commands, defense tokens, obstacles) are TOML entries compiled from a registry of Python blocks. Seats see only `Observation`s; search uses `clone()` and `determinize()`.

**Tech Stack:** Python ≥3.12, NumPy, `tomllib`, pytest, Hypothesis, pytest-benchmark. Existing `armada.geometry` and `armada.data`.

**Spec:** `docs/superpowers/specs/2026-12-01-rules-engine-design.md` (read it first; section numbers below refer to it). Rules notes: `docs/reference/rules-notes/`. Check the Rules Reference PDF (URL in `rrg-part2.md`) for exact wording before writing any rule entry.

## Global Constraints

- No hardcoded game numbers in Python: rounds, attacks per activation, dice faces, damage amounts, costs, scoring tables, benchmark targets all come from TOML. Tests read expected values from the loaded ruleset, not literals, except in fixtures that build their own data.
- Data whose real value is unknown carries `confirmed = false` and loads with `UnconfirmedMeasurementWarning` (reuse `armada.data.config`), e.g. `dice.toml`.
- The engine packages (`armada/engine`, `armada/rules`, `armada/rulesets`, `armada/scenarios`) never import `armada/seats` or any AI package.
- Steps are frozen dataclasses; no generators or closures over mutable state anywhere on the stack.
- All randomness comes from the game's own `random.Random`; iterate dicts/sets only in sorted or insertion order fixed by data.
- Option lists are in canonical order; records store option payloads, not indexes.
- Rule entries may use only registered blocks, conditions and named quantities; no free-form expressions (spec 12.3).
- Spelling and terms follow the Rules Reference ("defense", "hull zone", "maneuver").

## Review Focus

1. A seat's observation leaking hidden information through the event log (a face-down card's name, the opponent's unrevealed dial) — expect only "a face-down card" and dial counts. Test in Task 14.
2. A decision with zero legal options (e.g. every course illegal, no legal target) — expect the engine to offer only the "none" or "done" option, never to raise. Test in Tasks 12 and 13.
3. A ship destroyed mid-activation (by obstacle or overlap) — expect its remaining steps to be dropped and the game to end at once if its fleet is gone. Test in Task 13.
4. The damage deck running out — expect the discard pile reshuffled as a chance event. Test in Task 9.
5. A ruleset overlay with a typo (unknown block, misspelled key, unknown moment) — expect a `RulesetError` naming file, entry and field, never a crash mid-game. Test in Task 7.

---

## File map

| File | Responsibility |
|---|---|
| `armada/rulesets/loader.py` | manifest reading, `extends` chains, merge, `remove`, flow swaps, `allow_python` |
| `armada/rulesets/builtin/amg-1.6.0/*.toml` | base ruleset (manifest, game, dice, scoring, damage deck, commands, defense tokens, obstacles) |
| `armada/rulesets/builtin/tournament-2025/*.toml` | tournament overlay |
| `armada/rulesets/data.py` | typed views of ruleset data: `GameRules`, `DiceSpec`, `DamageDeckSpec`, `ScoringSpec` |
| `armada/engine/state.py` | `ShipState`, `PlayerState`, `DeckState`, `GameState`, `clone()` |
| `armada/engine/steps.py` | `Step`, `Option`, `Decision`, `Chance`, `RunResult` |
| `armada/engine/game.py` | `Game`: the loop, `current`, `apply`, `resolve_chance`, `clone`, `result` |
| `armada/engine/events.py` | public event types and per-player filtering |
| `armada/engine/observation.py` | `Observation`, `observe`, `determinize` |
| `armada/engine/records.py` | `GameRecord`, `replay` |
| `armada/rules/registry.py` | registries for flow modules, blocks, conditions, quantities, moments, decision kinds |
| `armada/rules/conditions.py` | slice-1 conditions and named quantities |
| `armada/rules/compiler.py` | entry validation and compilation to `EntryTemplate` |
| `armada/rules/blocks.py` | slice-1 blocks and the `RunBlocks` step |
| `armada/rules/windows.py` | `OpenMoment` step: gather, order and offer entries |
| `armada/rules/checks.py` | standing checks (`may_spend_accuracy`, `stat`) with no entries yet |
| `armada/rules/flow/*.py` | `round`, `command_phase`, `ship_phase`, `status_phase`, `activation`, `attack`, `damage`, `maneuver`, `end` |
| `armada/scenarios/scenario.py`, `random_scenario.py`, `core_learn.toml` | scenario files and the randomizer |
| `armada/seats/` | `Seat` protocol, `RandomSeat`, `TerminalSeat`, `play` |
| `vendor/star-wars-armada-data/data/damage-card-core.json` | vendored core damage deck |

---

### Task 1: Ruleset loader

**Files:**
- Create: `armada/rulesets/__init__.py`, `armada/rulesets/loader.py`
- Modify: `pyproject.toml` (package data: `"armada.rulesets" = ["builtin/*/*.toml"]`)
- Test: `tests/rulesets/test_loader.py`

**Interfaces:**
- Produces:
  - `class RulesetError(Exception)` with attributes `file: str | None`, `entry: str | None`, `field: str | None`; `str()` includes all three.
  - `@dataclass(frozen=True) class RawRuleset: id: str; chain: tuple[str, ...]; data: dict; rules: dict; flow: tuple[str, ...]; python_dirs: tuple[Path, ...]; content_hash: str`
  - `def load_raw_ruleset(ref: str | Path, *, allow_python: bool = False, search: Sequence[Path] = ()) -> RawRuleset` — `ref` is a builtin id or a folder path.
  - `def merge(base: dict, overlay: dict) -> dict` — tables merge recursively; scalars and arrays replace.

- [ ] **Step 1: Write failing tests** using `tmp_path` folders:
  - `test_builtin_by_id`: a fixture base folder loads; `raw.id == "base"`, `raw.chain == ("base",)`.
  - `test_overlay_changes_one_field`: overlay `[ship.x] points = 90` over base `[ship.x] points = 85, hull = 8` → points 90, hull 8.
  - `test_arrays_replace`: overlay `faces = [1]` over `[1, 2]` → `[1]`.
  - `test_remove`: overlay `remove = ["defense_token.scatter"]` drops that entry from `raw.rules`.
  - `test_flow_replace_and_add`: `flow_replace = {"attack.a" = "attack.b"}` and `flow_add = ["x.y"]` give the expected tuple, order kept, added at end.
  - `test_chain_of_two_overlays`: `c extends b extends a` → `chain == ("a", "b", "c")`.
  - `test_cycle_rejected`: a extends b extends a → `RulesetError`.
  - `test_python_dir_needs_permission`: an outside folder with `python/` → `RulesetError` unless `allow_python=True`.
  - `test_bad_toml_names_file`: malformed TOML → `RulesetError` whose `file` ends with the file name.
  - `test_hash_changes_with_content`: editing one value changes `content_hash`.
- [ ] **Step 2:** `pytest tests/rulesets/test_loader.py -v` → FAIL (module missing).
- [ ] **Step 3: Implement** `loader.py`. Manifest keys: `id`, `title`, `extends`, `data`, `rules`, `flow`, `remove`, `flow_replace`, `flow_add`. `data` files merge into `raw.data`, `rules` files into `raw.rules` (top-level table keys are entry kinds, e.g. `defense_token`). Unknown manifest keys → `RulesetError(field=key)`. `content_hash` = sha256 over the merged data and rules serialized with sorted keys. Builtins live in `armada/rulesets/builtin/<id>/`.
- [ ] **Step 4:** run the tests → PASS.
- [ ] **Step 5:** `git commit -m "feat(rulesets): manifest loader with overlays"`

### Task 2: Base ruleset data and typed views

**Files:**
- Create: `armada/rulesets/builtin/amg-1.6.0/{ruleset,game,dice,scoring,damage_deck}.toml`, `armada/rulesets/data.py`, `vendor/star-wars-armada-data/data/damage-card-core.json`
- Modify: `vendor/star-wars-armada-data/VENDORED.md` (add the damage deck file, same commit 450ec48)
- Test: `tests/rulesets/test_data.py`

**Interfaces:**
- Produces:
  - `@dataclass(frozen=True) class GameRules: rounds: int; attacks_per_activation: int; max_command_tokens: str` (named quantity, `"command"`)
  - `@dataclass(frozen=True) class DieSpec: color: str; faces: tuple[str, ...]; max_range: str` — faces expanded to one entry per face, sorted by face name then count order from the file.
  - `@dataclass(frozen=True) class DiceSpec: dice: dict[str, DieSpec]; icons: dict[str, dict[str, int]]` — `icons[face]` gives counts of `hit`, `crit`, `accuracy`.
  - `@dataclass(frozen=True) class DamageDeckSpec: cards: tuple[str, ...]` — one id per physical card (slugified titles), 52 total.
  - `@dataclass(frozen=True) class ScoringSpec: tie_winner: str` (`"second_player"`); `mov_table: tuple[tuple[int, int, int, int], ...]` (`low, high, winner_tp, loser_tp`, empty in base).
  - `def game_rules(raw) -> GameRules`, `dice_spec(raw) -> DiceSpec`, `damage_deck_spec(raw) -> DamageDeckSpec`, `scoring_spec(raw) -> ScoringSpec`.

Values (spec section 13): `rounds = 6`, `attacks_per_activation = 2`; dice red `blank 2, hit 2, crit 2, hit_hit 1, accuracy 1`, blue `hit 4, crit 2, accuracy 2`, black `blank 2, hit 4, hit_crit 2`; max range black `close`, blue `medium`, red `long`; `dice.toml` has `confirmed = false`. `damage_deck.toml` names the vendored JSON and lists nothing else; the loader reads `amount` per title.

- [ ] **Step 1: Write failing tests:** `test_base_loads` (rounds and attacks read from the file equal 6 and 2), `test_dice_have_eight_faces_each`, `test_dice_warn_unconfirmed` (`pytest.warns(UnconfirmedMeasurementWarning)`), `test_icon_counts` (`icons["hit_crit"] == {"hit": 1, "crit": 1, "accuracy": 0}`, `icons["hit_hit"]["hit"] == 2`), `test_damage_deck_52_cards_22_types`.
- [ ] **Step 2:** run → FAIL.
- [ ] **Step 3:** write the TOML files and `data.py`. `ruleset.toml` lists `rules = ["commands.toml", "defense_tokens.toml", "obstacles.toml"]` and the flow modules in spec 11; create those three rules files empty here (Tasks 11–13 fill them).
- [ ] **Step 4:** run → PASS.
- [ ] **Step 5:** commit `feat(rulesets): base ruleset data and vendored core damage deck`.

### Task 3: Game state and cloning

**Files:**
- Create: `armada/engine/__init__.py`, `armada/engine/state.py`
- Test: `tests/engine/test_state.py`

**Interfaces:**
- Produces (all `@dataclass(slots=True)` with `clone(self)`):
  - `TokenState = Literal["ready", "exhausted", "discarded"]`
  - `ShipState: uid: int; owner: int; card_id: str; pose: Pose; speed: int; shields: dict[str, int]; tokens: list[tuple[str, TokenState]]; dials: list[str]; revealed_dial: str | None; command_tokens: list[str]; faceup: list[str]; facedown: list[str]; resolved_commands: list[str]; activated: bool; destroyed: bool`
  - `PlayerState: index: int; score: int; pass_tokens: int; passed_with_token_last_turn: bool`
  - `DeckState: draw: list[str]; discard_faceup: list[str]; discard_facedown: list[str]` (draw[0] is the top)
  - `GameState: ruleset_id: str; round: int; phase: str; first_player: int; turn_player: int; players: list[PlayerState]; ships: list[ShipState]; obstacles: tuple[Obstacle, ...]; decks: list[DeckState]; deck_of_player: tuple[int, int]; stack: list[Step]; rng: random.Random; history: list[Hashable]; events: list[Event]; bindings: dict`
  - `GameState.clone()` copies every list and nested state; `rng` copied with `getstate/setstate`; `stack` shallow-copied (steps are immutable); `obstacles` shared.
  - `ShipState.placed(shapes: Mapping[str, ShipShape]) -> PlacedShip` cached per pose in a module-level `functools.lru_cache` keyed by `(card_id, pose)`.

- [ ] **Step 1: Write failing tests:** `test_clone_equal`, `test_clone_independent` (mutate shields, tokens, dials, deck, stack, rng draw on the clone; original unchanged; next `rng.random()` equal before mutation), `test_placed_cached_per_pose`.
- [ ] **Step 2:** run → FAIL. **Step 3:** implement. **Step 4:** run → PASS.
- [ ] **Step 5:** commit `feat(engine): game state with explicit clone`.

### Task 4: Steps, decisions, chance and the game loop

**Files:**
- Create: `armada/engine/steps.py`, `armada/engine/game.py`, `armada/engine/events.py`
- Test: `tests/engine/test_loop.py` (uses toy steps defined in the test)

**Interfaces:**
- Produces:
  - `@dataclass(frozen=True) class Option: payload: Hashable; label: str`
  - `@dataclass(frozen=True) class Decision: player: int; kind: str; prompt: str; options: tuple[Option, ...]; context: tuple[tuple[str, Hashable], ...] = (); hidden_from_opponent: bool = False`
  - `@dataclass(frozen=True) class Chance: kind: str; outcomes: tuple[Hashable, ...] | None; sampler: str` — `sampler` names a registered function `(GameState, rng) -> outcome`; `outcomes` listed when finite and small.
  - `class Step` (frozen dataclass base) with `def run(self, g: GameState, ctx: EngineContext) -> Decision | Chance | None` and, for asking steps, `def answer(self, g, ctx, payload) -> None`.
  - `@dataclass(frozen=True) class Event: kind: str; visible_to: tuple[int, ...]; data: tuple; redacted: tuple | None = None` — `redacted` is what players outside `visible_to` see (None = they see nothing).
  - `class Game` with: `Game.from_state(state, ctx)`, `current() -> Decision | Chance | None` (None = over), `apply(payload: Hashable) -> None` (raises `ValueError` if not a legal payload), `resolve_chance(outcome: Hashable | None = None)`, `clone() -> Game`, `is_over() -> bool`, `auto_single: bool = True` (single-option decisions applied without asking).
  - `EngineContext`: frozen holder for the compiled ruleset, measurements, ship shapes, registries (Task 5 fills the registry parts).
- Loop: `current()` pops and runs steps until one returns a `Decision`/`Chance` (that step stays on top as the pending step) or the stack is empty. `apply` calls the pending step's `answer`, pops it, appends the payload to `history`.

- [ ] **Step 1: Write failing tests** with toy steps: `test_runs_until_decision`, `test_apply_illegal_raises`, `test_single_option_auto_applied` (and asked when `auto_single=False`), `test_chance_resolved_by_rng_is_reproducible` (two games, same seed, same outcomes), `test_chance_outcome_supplied`, `test_clone_mid_decision_then_diverge` (answer differently in clone and original; both finish correctly).
- [ ] **Step 2–4:** fail, implement, pass.
- [ ] **Step 5:** commit `feat(engine): step stack, decisions and chance`.

### Task 5: Registries, moments and entry windows

**Files:**
- Create: `armada/rules/__init__.py`, `armada/rules/registry.py`, `armada/rules/windows.py`, `armada/rules/checks.py`
- Test: `tests/rules/test_registry.py`, `tests/rules/test_windows.py`

**Interfaces:**
- Produces:
  - `MOMENTS: dict[str, MomentSpec]`; `MomentSpec(name: str, context: frozenset[str])`; `def moment(name, *context_names)` registers. Slice-1 moments and their context (spec 12.7): `activation.*` → `ship, owner`; `attack.*` → `attacker, defender, attacking_zone, defending_zone, pool, range`; `maneuver.*` → `ship, owner`; `ship.overlaps_obstacle` → `ship, owner, obstacle`; phase moments → `round`.
  - `def flow_module(name)` decorator registering a callable `(ctx) -> FlowModule`; `def block(name, params: dict[str, ParamType], needs: frozenset[str])`; `def condition(name, ...)`; `def quantity(name, fn)`; `def decision_kind(name)`. Duplicate names raise.
  - `@dataclass(frozen=True) class OpenMoment(Step): moment: str; bindings: tuple[tuple[str, Hashable], ...]` — gathers compiled entries whose `when == moment` from objects in context (spec 12.1), resolves mandatory ones first-player-first, then offers optional ones as a `Decision(kind="use_effect")` with a `done` option until done or none left; `limit` entries tracked in bindings.
  - `checks.may_spend_accuracy(g, ship) -> bool`, `checks.may_recover_shields(g, ship) -> bool`, `checks.stat(g, ship, name) -> int` (card value; standing entries modify it in slice 2).
- [ ] **Steps:** tests `test_duplicate_registration_rejected`, `test_moment_context_declared`, `test_mandatory_first_player_first` (two toy entries for each player; event order shows first player's first), `test_optional_offered_until_done`, `test_once_per_attack_limit`. Fail → implement → pass → commit `feat(rules): registries and moment windows`.

### Task 6: Conditions and named quantities

**Files:** Create `armada/rules/conditions.py`; Test `tests/rules/test_conditions.py`

**Interfaces:**
- Produces registered conditions: `range` (str or list of `close|medium|long|extreme`), `speed` (int), `attacker_size` (`larger|smaller|same`, comparing size classes small < medium < large), `has_token` (token type), combinators `all`, `any`, `not`. Quantities: `engineering`, `command`, `squadron`, `speed`, and the value form `{ half = <value>, round = "up"|"down" }`.
- `def eval_condition(spec, g, bindings) -> bool`, `def eval_value(spec, g, bindings) -> int`.
- [ ] **Steps:** tests per condition (true and false case), nested `all/any/not`, `half` rounding both ways (5 → 3 up, 2 down), unknown condition name → `RulesetError(field="if")`. Fail → implement → pass → commit.

### Task 7: Entry compiler and validation

**Files:** Create `armada/rules/compiler.py`; Test `tests/rules/test_compiler.py`

**Interfaces:**
- Consumes: `RawRuleset` (Task 1), registries (Task 5).
- Produces:
  - `@dataclass(frozen=True) class EntryTemplate: id: str; kind: str; when: str | None; condition: object | None; optional: bool; cost: tuple; steps: tuple; dial: tuple; token: tuple; then: tuple; limit: str | None; python: str | None; summary: str | None; standing: object | None`
  - `@dataclass(frozen=True) class CompiledRuleset: raw: RawRuleset; entries: dict[str, EntryTemplate]; flow: tuple[str, ...]; rules: GameRules; dice: DiceSpec; deck: DamageDeckSpec; scoring: ScoringSpec`
  - `def compile_ruleset(raw: RawRuleset) -> CompiledRuleset`; `def load_ruleset(ref, **kw) -> CompiledRuleset` (load + compile; cached by `content_hash`).
- Validation (spec 12.6): known keys; `python` and `steps` exclusive; `summary` required with `python`; every block/condition/quantity registered; param types; `when` a registered moment; names used are in the moment's context or bound earlier by `save_as`; `flow` names registered. Default `optional`: `defense_token` and `command` true, `obstacle` false unless set.
- [ ] **Steps:** tests: one per error kind asserting `err.file`, `err.entry`, `err.field` (unknown key → field is the key; unknown block → field `steps[1]`; unbound name → field `steps[0].zone`); a valid entry compiles to the expected template; `test_base_ruleset_compiles` (`load_ruleset("amg-1.6.0")`). Fail → implement → pass → commit `feat(rules): entry compiler with file/entry/field errors`.

### Task 8: Slice-1 blocks

**Files:** Create `armada/rules/blocks.py`; Test `tests/rules/test_blocks.py`

**Interfaces:**
- Produces: `@dataclass(frozen=True) class RunBlocks(Step): entry_id: str; seq: str; pc: int; bindings: tuple[tuple[str, Hashable], ...]` — runs one block per step; a block that asks pushes the continuation with `pc+1`.
- Blocks (spec 12.2), each with its param schema: `choose` (`attack_die`, `color_in_pool`, `hull_zone`, `adjacent_hull_zone`, `damage_card`, `joint`; `who`; `save_as`), `if`, `at` (registers deferred steps on the current attack/activation scope in `bindings`), `change_speed {by}`, `add_yaw {by}`, `add_dice {count, color}`, `reroll_die`, `cancel_die`, `halve_damage {round}`, `redirect_damage {to}` (up to that zone's shields), `suffer_damage {zone, amount}`, `deal_damage_card {faceup, count}`, `discard_damage_card`, `gain_points {pool, amount}`, `spend_points {pool, menu}`, `move_shield`, `recover_shield`.
- Attack state that blocks touch (pool, locked tokens, damage total, redirect assignments) lives in `GameState.bindings["attack"]` as an immutable `AttackState` dataclass replaced on change; define it here: `AttackState(attacker: int, defender: int, attacking_zone: str, defending_zone: str, range: str, obstructed: bool, pool: tuple[tuple[str, str], ...], locked: tuple[int, ...], spent_types: tuple[str, ...], damage: int | None, redirects: tuple[tuple[str, int], ...], deferred: tuple[tuple[str, str], ...])` — `pool` items are `(color, face)`.
- [ ] **Steps:** one test per block on a small hand-built state (e.g. `halve_damage` round up: 5 → 3; `redirect_damage` caps at the adjacent zone's shields; `suffer_damage` takes shields first then face-down cards; `deal_damage_card faceup` draws the top card; `spend_points` offers only affordable actions and `done`; `choose adjacent_hull_zone` from `front` offers `left` and `right`). Fail → implement → pass → commit.

### Task 9: Scenarios and game creation

**Files:** Create `armada/scenarios/__init__.py`, `scenario.py`, `core_learn.toml`; Create `armada/engine/setup.py`; Test `tests/scenarios/test_scenario.py`

**Interfaces:**
- Produces:
  - `@dataclass(frozen=True) class Scenario: ruleset: str; play_area: PlayArea; fleets: tuple[tuple[ShipPlacement, ...], tuple[ShipPlacement, ...]]; obstacles: tuple[tuple[str, Pose], ...]; first_player: int`; `ShipPlacement(card_id: str, pose: Pose, speed: int)`.
  - `def load_scenario(path_or_name) -> Scenario` (play area as preset name or `width_mm`/`depth_mm`).
  - `def new_game(ruleset: CompiledRuleset | str, scenario: Scenario, seed: int, *, auto_single: bool = True) -> Game` — builds ships from cards (shields max, tokens ready), pass tokens per rule (fewer ships gets the difference; one fewer if that player is first), shuffles each deck with the game rng, pushes the flow's start step.
  - Deck refill: `def draw_card(g, deck_index) -> str` — when `draw` is empty, raise a `Chance(kind="reshuffle")` via a step; the flow calls it through `deal_damage_card`.
- [ ] **Steps:** tests `test_core_learn_loads`, `test_pass_tokens` (1 ship vs 2, second player has fewer → 1 token; first player has fewer → 0), `test_ships_start_at_max_shields_ready_tokens`, `test_same_seed_same_deck_order`, `test_reshuffle_when_deck_empty` (Review Focus 4). Fail → implement → pass → commit.

### Task 10: Rounds, Command, Ship and Status phases, end of game

**Files:** Create `armada/rules/flow/{__init__,round,command_phase,ship_phase,status_phase,end}.py`; Test `tests/rules/flow/test_phases.py`

**Interfaces:**
- Produces flow modules registered as in spec 11. Decisions: `set_dial` (hidden from opponent), `activate_ship` (payload `("ship", uid)` or `("pass",)`). `def may_spend_pass_token(g, player) -> bool` (spec 8.1). `def result(g) -> GameResult`; `GameResult(scores: tuple[int, int], winner: int, margin: int)`.
- [ ] **Steps:** tests: `test_dials_topped_up_to_command_value` (round 1 a command-3 ship gets 3 `set_dial` decisions; round 2 one); `test_new_dials_go_under`; `test_pass_example_anna_max` (RRG example: first player 3 ships, second 2; after first activation second player may pass; may not pass again on next turn even with equal counts); `test_forced_pass_no_token`; `test_status_readies_exhausted_tokens_not_discarded`; `test_game_ends_after_last_round` (round count from ruleset); `test_game_ends_when_fleet_destroyed`; `test_tie_goes_to_second_player`. Use a stub activation module in tests. Fail → implement → pass → commit.

### Task 11: Ship activation and commands

**Files:** Create `armada/rules/flow/activation.py`; Fill `armada/rulesets/builtin/amg-1.6.0/commands.toml`; Test `tests/rules/flow/test_activation.py`

**Interfaces:**
- Decisions `dial_or_token`, `use_command` (payloads `"dial"`, `"token"`, `"both"`, `"not_now"`, only those available). Command tokens capped at the ship's command value, no duplicates (when over, the player discards one: `Decision(kind="discard_command_token")`). Same command once per round per ship.
- Entries: `command.navigate` (`when = "maneuver.determine_course"`, dial `change_speed {by=1}` + `add_yaw {by=1}`, token `change_speed {by=1}`), `command.repair` (spec 12.4, costs 1/2/3 in data), `command.concentrate_fire` (`when = "attack.resolve_attack_effects"`, dial `choose color_in_pool` + `add_dice {count=1}`, token `choose attack_die` + `reroll_die`), `command.squadron` (no steps).
- [ ] **Steps:** tests: `test_keep_or_convert`, `test_token_cap_and_no_duplicates`, `test_repair_dial_points_equal_engineering`, `test_repair_token_half_rounded_up` (expected from `ceil(engineering/2)` of the loaded card), `test_repair_menu_costs_from_data`, `test_dial_and_token_together_count_once`, `test_unspent_dial_discarded_and_ship_activated`. Fail → implement → pass → commit.

### Task 12: Attack, defense tokens and damage

**Files:** Create `armada/rules/flow/attack.py`, `armada/rules/flow/damage.py`; Fill `defense_tokens.toml`; Test `tests/rules/flow/test_attack.py`

**Interfaces:**
- Decisions in order (spec 7): `attack_zone` (`("zone", z)` or `("none",)`), `attack_target` (`("ship", uid)`), `defending_zone`, `remove_obstructed_die`, `spend_accuracy`, `spend_defense_token` (`("token", index)` or `("done",)`), `critical_effect` (`"standard"` or `"none"`). Legal targets use `in_arc`, `attack_range` (band must not exceed the zone's dice range), `line_of_sight` (`blocked` excluded). Dice gathered from `ShipCard.battery[zone]` filtered by `DieSpec.max_range`; roll is one `Chance(kind="roll")`.
- `damage.apply_damage(g, defender_uid, zone, amount, *, first_faceup: bool) -> None` used by attack and blocks; destroys the ship when face-up + face-down ≥ hull and scores it for the opponent.
- Entries: `defense_token.brace`, `defense_token.redirect` (spec 12.4), `defense_token.evade` written from the verbatim RRG text (check the PDF; notes in `rrg-part1.md`).
- [ ] **Steps:** tests: `test_no_legal_target_offers_only_none` (Review Focus 2); `test_two_attacks_different_zones` (count from ruleset); `test_obstructed_removes_one_die`; `test_dice_limited_by_range`; `test_accuracy_locks_token`; `test_speed_zero_cannot_spend_tokens`; `test_one_of_each_type`; `test_ready_exhausts_exhausted_discards`; `test_brace_halves_round_up`; `test_redirect_capped_by_shields`; `test_evade_long_cancels`, `test_evade_medium_rerolls`, and the size-class case; `test_standard_crit_first_card_faceup`; `test_destroyed_scores_points`. Fail → implement → pass → commit.

### Task 13: Maneuver, overlaps, obstacles, play area

**Files:** Create `armada/rules/flow/maneuver.py`; Fill `obstacles.toml`; Test `tests/rules/flow/test_maneuver.py`

**Interfaces:**
- Decisions `change_speed` (via navigate), `add_yaw`, `course` (payload `("course", clicks: tuple[int, ...], side)`), `obstacle_order`. Course options: `legal_clicks(chart_with_navigate_yaw, speed)` × sides, dropping sides where `tool_overlaps_final` is true; drop the course if both sides overlap (spec 8.4). Speed bounded by 0 and the chart's highest speed.
- Overlap: retry at speed−1 keeping the first clicks until no ship overlap; then one face-down card to the mover and to the closest overlapped ship (distance from the mover's final pose via `component_distance`; ties → mover's owner decides). Then obstacles via `OpenMoment("ship.overlaps_obstacle")`; then `inside_play_area` false → destroyed.
- Entries `obstacle.asteroid`, `obstacle.debris`, `obstacle.station` (spec 12.4 and rules notes).
- [ ] **Steps:** tests: `test_course_options_match_yaw_chart`; `test_side_overlapping_tool_removed`; `test_navigate_dial_adds_one_yaw`; `test_navigate_both_changes_speed_by_two`; `test_overlap_reduces_speed_and_deals_two_cards`; `test_speed_zero_still_resolves_obstacles`; `test_asteroid_faceup_card`; `test_debris_two_damage_chosen_zone`; `test_station_discards_optional`; `test_leaving_table_destroys`; `test_destroyed_mid_activation_ends_game_if_last_ship` (Review Focus 3). Fail → implement → pass → commit.

### Task 14: Observations and determinization

**Files:** Create `armada/engine/observation.py`; Modify `armada/engine/events.py`; Test `tests/engine/test_observation.py`

**Interfaces:**
- Produces: `@dataclass(frozen=True) class Observation: player: int; round: int; phase: str; ships: tuple[ShipView, ...]; players: tuple[PlayerState-like views, ...]; deck_counts: tuple[int, ...]; discard_faceup: tuple[tuple[str, ...], ...]; events: tuple[Event, ...]; pending: Decision | None` (hashable). `ShipView` shows own dials, opponent dial count, face-up cards, face-down count.
- `def observe(g: Game, player: int) -> Observation`; `def determinize(obs: Observation, base: Game, rng: random.Random, dial_sampler=None) -> Game` (spec 9).
- [ ] **Steps:** tests: `test_opponent_dials_hidden`; `test_facedown_hidden_from_owner`; `test_event_log_redacted` (Review Focus 1); Hypothesis `test_hidden_changes_do_not_change_observation` (perturb opponent dials, deck order, face-down identities); `test_determinize_round_trip` (`observe(determinize(obs)) == obs`); `test_determinize_preserves_card_multiset`. Fail → implement → pass → commit.

### Task 15: Seats, runner, records and replay

**Files:** Create `armada/seats/{__init__,base,random_seat,terminal}.py`, `armada/seats/runner.py`, `armada/engine/records.py`; Test `tests/seats/test_runner.py`

**Interfaces:**
- `class Seat(Protocol): def choose(self, obs: Observation, decision: Decision) -> Hashable`.
- `RandomSeat(seed: int)`; `TerminalSeat(input_fn=input, print_fn=print)` prints the view summary and numbered options.
- `def play(ruleset, scenario, seats, seed) -> GameRecord`; `@dataclass(frozen=True) class GameRecord: ruleset_id: str; ruleset_hash: str; scenario: str; seed: int; engine_version: str; answers: tuple[Hashable, ...]; result: GameResult`; `def replay(record) -> Game`.
- `python -m armada.seats.runner --scenario core_learn --seats terminal random --seed 1` entry point.
- [ ] **Steps:** tests: `test_random_vs_random_completes`; `test_replay_reproduces_final_state`; `test_terminal_seat_reads_choice` (fake input). Fail → implement → pass → commit.

### Task 16: Tournament overlay

**Files:** Create `armada/rulesets/builtin/tournament-2025/{ruleset,tournament}.toml`; Modify `armada/rulesets/data.py`, `armada/engine/setup.py` (deck per player), `armada/rules/flow/end.py` (MoV, 400 floor); Test `tests/rulesets/test_tournament.py`

- Values from spec 11: MoV table rows and the "all ships destroyed counts as at least 400" rule (value 400 in data). Each player's ships draw from their own deck (reading in spec 18).
- [ ] **Steps:** tests `test_overlay_loads_and_hash_differs`, `test_per_player_decks`, `test_tournament_points_table` (margins 0, 59, 60, 300 map to the table rows), `test_fleet_wipe_counts_as_floor`. Fail → implement → pass → commit.

### Task 17: Scenario randomizer

**Files:** Create `armada/scenarios/random_scenario.py`; Test `tests/scenarios/test_random_scenario.py`

- `def random_scenario(ruleset: str, fleets: tuple[tuple[str, ...], tuple[str, ...]], play_area: PlayArea, rng: random.Random, obstacle_kinds: Sequence[str]) -> Scenario` — obstacles in the setup area, beyond distance 3 of the edges and beyond distance 1 of each other (`distance_band`); ships in their deployment zones (`in_deployment_zone`), not overlapping, at a speed on their chart; random first player. Distances come from measurements, not literals.
- [ ] **Steps:** Hypothesis test over seeds: every generated scenario satisfies the placement rules; same seed → same scenario. Fail → implement → pass → commit.

### Task 18: Whole-game invariants and benchmarks

**Files:** Create `tests/engine/test_random_games.py`, `tests/engine/test_engine_benchmarks.py`; Modify `armada/data/benchmark_targets.toml`

- [ ] **Step 1:** Hypothesis over seeds and random scenarios, random seats, full games, asserting after every applied answer: shields within 0..max; tokens in valid states; dial counts ≤ command; no ship activated twice per round; round ≤ ruleset rounds; clone equals original; `observe` for both players succeeds. At the end `result()` matches recomputed scores.
- [ ] **Step 2:** benchmarks: `clone`, decisions per second, one full random game. Run them, then add the measured values (×1.5 headroom) under `[targets_us]` as `game_clone`, `decision`, `random_game` with a comment saying when they were measured.
- [ ] **Step 3:** `pytest -q` → all pass; `pytest --benchmark-only tests/engine/test_engine_benchmarks.py` runs.
- [ ] **Step 4:** commit `test: random-game invariants and engine benchmarks`.
