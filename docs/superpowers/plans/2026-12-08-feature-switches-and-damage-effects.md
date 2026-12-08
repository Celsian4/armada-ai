# Feature Switches and Damage Card Effects Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Let a ruleset name optional features that each run can switch off, and add the 22 core damage card effects as the first such feature (`damage_effects`).

**Architecture:** Features are bundles in the ruleset manifest (`[features.<name>]` with `rules`, `data`, `flow_replace`, `flow_add`, `requires`, `default`), merged by the loader only when on; the resolved on/off map travels with the compiled ruleset and the game record. Damage cards are rules entries of a new kind `damage_card`, gathered from face-up cards: one-shot entries at a new moment `damage_card.dealt_faceup`, triggered entries at existing or new moments, and `standing` entries that the named checks in `armada/rules/checks.py` consult.

**Tech Stack:** Python 3.11+ (tomllib), pytest, the existing engine (registry, compiler, blocks, flow modules).

**Spec:** `docs/superpowers/specs/2026-12-08-feature-switches-and-damage-effects-design.md` (approved by Carter 2026-12-08). Read it with this plan.

## Global Constraints

- No hardcoded game numbers: every number printed on a card (1 die, up to 2 zones, speed above 1, half rounded down, 1 damage) lives in `damage_cards.toml` or another data file; tests assert relative to data.
- No `if feature_on:` checks in engine code: a feature is data that is loaded or not.
- With `damage_effects` off, the loaded content hash equals today's `amg-1.6.0` hash, and every existing test passes unchanged except where this plan pins features explicitly.
- A record without a `features` field replays with every feature off.
- Unknown feature names, and turning on a feature whose `requires` is off, raise `RulesetError` naming the feature(s).
- Seat-agnostic: every new choice is an ordinary `Decision` for a player (`owner` or the new `opponent` role).
- Hidden information: a card flipped face down is hidden again in `ShipView` and determinize; the leak tests in `tests/engine/test_observation.py` must also run with `damage_effects` on.
- Engine changes stay display-independent; the dev display only gets flags and a checkbox.
- Each task's rulings (anything decided that this plan leaves open) are appended to `/mnt/project-files/damage-effects/build-rulings.md` (create the folder; trailing slash on the mount path).

## Review Focus

1. **A "then flip face down" after a choice with nothing to choose or a declined choice** (Injured Crew with every token discarded, Shield Failure declined): the card must still flip. Today `choose` with no options stops the rest of its list. Test in Task 6.
2. **Structural Damage dealing the card that destroys the ship**, or chaining into another Structural Damage: no crash, no effects on a destroyed ship, the ship is destroyed once and scored once. Test in Task 4.
3. **A deck reshuffle in the middle of a face-up deal** (the `ReshuffleDeck` chance step returns before the deal finishes): the `dealt_faceup` moment still fires once per face-up card, after the card is placed. Test in Task 4.
4. **Repair discarding a face-up standing card mid-activation** (Power Failure gone before `stat("engineering")` is read again): effects stop at once. Test in Task 5.
5. **Records and caches across switches:** two compiles of the same ruleset with different switches must not share a cache entry, and replaying a record made with the feature on must load it on. Test in Task 1 and Task 2.

---

### Task 1: Features in the ruleset loader

**Files:**
- Modify: `armada/rulesets/loader.py` (MANIFEST_KEYS, `_MANIFEST_TYPES`, `load_raw_ruleset`, `RawRuleset`)
- Modify: `armada/rules/compiler.py:331-350` (cache key, `load_ruleset` signature)
- Modify: `armada/rulesets/builtin/amg-1.6.0/ruleset.toml` (add `[features.damage_effects]`)
- Create: `armada/rulesets/builtin/amg-1.6.0/damage_cards.toml` (header comment only for now)
- Test: `tests/rulesets/test_features.py`

**Interfaces:**
- Produces:
  - `RawRuleset.features: tuple[tuple[str, bool], ...]` (sorted by name; every feature declared anywhere in the chain)
  - `load_raw_ruleset(ref, *, allow_python=False, search=(), features: Mapping[str, bool] | None = None) -> RawRuleset`
  - `load_ruleset(ref, *, features: Mapping[str, bool] | None = None, **kw) -> CompiledRuleset`; cache key includes `raw.features`
  - `@dataclass(frozen=True) FeatureInfo(name: str, title: str, description: str, default: bool, requires: tuple[str, ...])`
  - `list_features(ref, *, search=()) -> tuple[FeatureInfo, ...]` in `armada/rulesets/loader.py` (reads manifests only, sorted by name)
  - `FEATURE_KEYS = frozenset({"title", "description", "default", "rules", "data", "flow_replace", "flow_add", "requires"})`

- [ ] **Step 1: Write the failing tests** in `tests/rulesets/test_features.py`, using small ruleset folders under `tmp_path` (follow the existing fixtures in `tests/rulesets/`):
  - `test_feature_on_by_default_merges_its_rules` — base declares `[features.extra] default = true, rules = ["extra.toml"]`; loaded entry `defense_token.extra_thing` exists; `raw.features == (("extra", True),)`.
  - `test_feature_off_skips_its_files_and_flow` — `features={"extra": False}`: entry absent, `flow_add` module absent, `raw.features == (("extra", False),)`.
  - `test_all_features_off_hash_equals_plain_ruleset` — the same folder without the `[features]` table has the same `content_hash` as the folder with it and every feature off.
  - `test_builtin_hash_unchanged_with_damage_effects_off` — `load_raw_ruleset("amg-1.6.0", features={"damage_effects": False}).content_hash` equals a constant you record from `main` before changing anything (write it into the test with a comment saying where it came from).
  - `test_unknown_feature_name_raises` — `features={"nope": False}` raises `RulesetError` with `"nope"` in the message.
  - `test_requires_off_raises` — `b` requires `a`; `features={"a": False}` with `b` on by default raises `RulesetError` naming both.
  - `test_overlay_inherits_and_overrides_default` — overlay sets `[features.extra] default = false`; loading the overlay leaves the entry out; its files still resolve relative to the base folder.
  - `test_overlay_feature_files_relative_to_overlay` — overlay adds `[features.extra] rules = ["more.toml"]` (list replaces) where `more.toml` sits in the overlay folder.
  - `test_overlay_remove_of_entry_in_off_feature_is_skipped` — overlay `remove = ["defense_token.extra_thing"]`, feature off: loads fine.
  - `test_unknown_feature_key_raises` — `[features.extra] colour = 1` raises `RulesetError` with `field="colour"`.
  - `test_compile_cache_separates_switches` — `load_ruleset("amg-1.6.0", features={"damage_effects": False}) is not load_ruleset("amg-1.6.0")`, and each is reused on a second identical call.
  - `test_list_features_builtin` — `list_features("amg-1.6.0")` contains `FeatureInfo("damage_effects", "Damage card effects", <description from the manifest>, True, ())`.

- [ ] **Step 2: Run them to see them fail**
  Run: `.venv/bin/pytest tests/rulesets/test_features.py -v`
  Expected: FAIL (unknown manifest key `features` / missing functions).

- [ ] **Step 3: Implement.** Features are collected across the chain first (merging the `features` tables base first, remembering for each `rules`/`data` list which layer folder named it), switches resolved (defaults, then the passed mapping; unknown names and broken `requires` raise), then in the existing base-first loop each layer merges its own files, then the files of each *on* feature whose file list that layer named, in the order features are listed in that layer's manifest, then applies that feature's `flow_replace`/`flow_add` after the layer's own flow. `remove` skips an id that is absent when the id's kind.name appears in any off feature's files (load those files' keys only to know this); otherwise it still raises. Keep `content_hash` over data, rules and flow only.
  Manifest for amg-1.6.0:
  ```toml
  [features.damage_effects]
  title = "Damage card effects"
  description = "Face-up damage cards apply their printed effects. Off: they only count as damage."
  default = true
  rules = ["damage_cards.toml"]
  ```

- [ ] **Step 4: Run the new tests and the whole rulesets and rules suites**
  Run: `.venv/bin/pytest tests/rulesets tests/rules -q`
  Expected: PASS. Note: with `damage_effects` on and an empty `damage_cards.toml`, the hash also equals the old one; that is fine until Task 4.

- [ ] **Step 5: Commit**
  `git commit -m "feat(rulesets): named features switchable per load"`

---

### Task 2: Switches in records, scenarios and new_game

**Files:**
- Modify: `armada/engine/records.py` (GameRecord, to/from dict, `replay`)
- Modify: `armada/scenarios/scenario.py` (TOP_KEYS, `Scenario.features`)
- Modify: `armada/engine/setup.py:75` (`new_game` pin check)
- Modify: `armada/seats/runner.py:21` (`play` records the switches)
- Create: `armada/rulesets/switches.py`
- Test: `tests/engine/test_records_features.py`, `tests/scenarios/test_scenario_features.py`

**Interfaces:**
- Consumes: Task 1 `load_ruleset(..., features=)`, `RawRuleset.features`.
- Produces:
  - `GameRecord.features: tuple[tuple[str, bool], ...] | None = None` (JSON: `"features": {"name": bool}`; absent in old records)
  - `Scenario.features: Mapping[str, bool]` (empty when the file has no `[features]` table)
  - `resolve_switches(ref, scenario: Scenario | None, with_: Iterable[str] = (), without: Iterable[str] = ()) -> dict[str, bool]` in `armada/rulesets/switches.py`: defaults, then scenario pins, then flags; a flag contradicting a pin raises `ValueError` naming the feature and the scenario title; a name both in `with_` and `without` raises `ValueError`.
  - `new_game` raises `ValueError` when `dict(compiled.raw.features)` disagrees with any `scenario.features` pin.

- [ ] **Step 1: Write the failing tests**
  - `test_record_keeps_switches_and_replays_with_them` — play a short random-seat game with `features={"damage_effects": False}`; `record.features == (("damage_effects", False),)`; JSON round-trip keeps it; `replay(record)` loads with it off (assert `game.ctx.ruleset.raw.features`).
  - `test_old_record_replays_all_off` — a record dict without `"features"` (take any record's dict and delete the key) replays, and the loaded ruleset has every feature off.
  - `test_scenario_features_table_parsed` — scenario TOML with `[features] damage_effects = false` gives `Scenario.features == {"damage_effects": False}`; an unknown name is only caught by `resolve_switches` (raises).
  - `test_resolve_switches_order` — defaults ← pins ← flags; a flag contradicting a pin raises.
  - `test_new_game_rejects_ruleset_against_pin` — pin off, ruleset compiled with it on: `ValueError`.
- [ ] **Step 2: Run to see them fail** — `.venv/bin/pytest tests/engine/test_records_features.py tests/scenarios/test_scenario_features.py -v`; expected FAIL.
- [ ] **Step 3: Implement** as in Interfaces. `replay` uses `load_ruleset(ref, features=dict(record.features or all_off))`, where all-off comes from `list_features`.
- [ ] **Step 4: Run** `.venv/bin/pytest tests/engine tests/scenarios tests/seats -q`; expected PASS.
- [ ] **Step 5: Commit** — `feat(engine): records and scenarios carry feature switches`

---

### Task 3: Switches on the command line and in the dev display

**Files:**
- Modify: `armada/seats/runner.py` (argparse), `armada/bots/arena.py` (argparse, game setup), `armada/display/__main__.py`, `armada/display/session.py`, `armada/display/server.py`, `armada/display/static/app.js`, `armada/display/static/index.html`
- Modify: `README.md` (one short "Feature switches" section)
- Test: `tests/seats/test_runner_features.py`, `tests/display/test_session.py`, `tests/display/test_server.py`

**Interfaces:**
- Consumes: Task 2 `resolve_switches`, `GameRecord.features`; Task 1 `list_features`.
- Produces: `--with NAME` / `--without NAME` (repeatable, `action="append"`) on runner, arena and display; `Session.new(..., features: Mapping[str, bool] | None = None)`; the server's new-game request accepts `"features": {"name": bool}`; a server endpoint or page data listing `list_features` of the current ruleset.

- [ ] **Step 1: Write the failing tests**
  - `test_runner_without_flag_records_switch` — `runner.main(["--seats", "random", "random", "--without", "damage_effects", "--record", str(path)])`; the JSON has `"features": {"damage_effects": false}`.
  - `test_arena_passes_switches` — arena's game builder (whatever function the arena uses to build each game; extract one if needed, named `arena_games`) with `without=["damage_effects"]` builds games whose `ctx.ruleset.raw.features` has it off.
  - `test_session_new_with_features` and a server test posting a new game with `"features": {"damage_effects": false}`.
  - `test_page_lists_feature_checkboxes` — the page data / endpoint lists `damage_effects` with its title.
- [ ] **Step 2: Run to see them fail.**
- [ ] **Step 3: Implement.** One checkbox per feature next to the seat pickers, checked by default per `default`; unchecked sends `false`.
- [ ] **Step 4: Run** `.venv/bin/pytest tests/seats tests/display tests/bots/test_habit_seat.py -q`; expected PASS.
- [ ] **Step 5: Commit** — `feat(cli,display): choose feature switches per run`

---

### Task 4: Damage card entries and one-shot effects (Structural Damage)

**Files:**
- Create: `armada/rules/damage_cards.py` (entry kind, gatherer, moment, `flip_facedown` block)
- Modify: `armada/rules/attack.py:70-100` (`deal_cards` / `DealCards`: fire the moment per face-up card)
- Modify: `armada/rules/registry.py` (moment `damage_card.dealt_faceup` with context `("ship", "owner", "card")`)
- Modify: `armada/engine/setup.py` or the context builder so `armada.rules.damage_cards` is imported (same way other entry modules are)
- Modify: `armada/rulesets/builtin/amg-1.6.0/damage_cards.toml` (Structural Damage)
- Modify: `armada/engine/observation.py` only if needed so a flipped card is hidden
- Test: `tests/rules/flow/test_damage_cards.py`, `tests/engine/test_observation.py` (parametrize the leak test over `damage_effects` on/off)

**Interfaces:**
- Produces:
  - entry kind `damage_card`; gatherer `gather_damage_cards(g, ctx, moment, bindings) -> tuple[(owner, (slug, ship_uid, index)), ...]`: at `damage_card.dealt_faceup` only the bound `card` (an index into `ship.faceup`); at attack moments the `attacker`'s face-up cards; at other moments the bound `ship`'s face-up cards. Destroyed ships contribute nothing.
  - block `flip_facedown` (no params, needs `{"ship", "card"}`): moves `ship.faceup[card]` to the end of `ship.facedown`.
  - Steps named in `deal_cards`: after each face-up card is placed, push `OpenMoment("damage_card.dealt_faceup", (("card", i), ("owner", ship.owner), ("ship", ship.uid)))`.
  - Helper in `armada/rules/damage_cards.py`: `faceup_entries(g, ctx, ship) -> tuple[EntryTemplate, ...]` (the face-up cards' compiled entries, in card order; used by Task 5).
- Entry:
  ```toml
  [damage_card.structural_damage]
  when  = "damage_card.dealt_faceup"
  steps = [ { deal_damage_card = { faceup = false, count = 1 } }, { flip_facedown = {} } ]
  ```

- [ ] **Step 1: Write the failing tests** (build a game from `core_learn` and force the deck top with the existing test helpers in `tests/rules/helpers.py`):
  - `test_structural_damage_deals_one_more_and_flips` — deal Structural Damage face up to the VSD: afterwards `faceup == []`, `len(facedown) == 2`.
  - `test_feature_off_structural_damage_stays_faceup` — same with `damage_effects` off: `faceup == ["structural_damage"]`, `len(facedown) == 0`.
  - `test_structural_damage_that_destroys_scores_once` (Review Focus 2) — ship one card from its hull; Structural Damage face up: destroyed once, opponent's score rises by the ship's points once, no exception.
  - `test_chained_structural_damage` (Review Focus 2) — deck top is two Structural Damage then a filler; card count after is 3 face down.
  - `test_reshuffle_mid_deal_fires_once` (Review Focus 3) — empty draw pile with one discard: the moment fires once, after the card is on the ship.
  - `test_flipped_card_hidden_in_observation` — after the flip, the opponent's and owner's `ShipView` show 2 face-down cards and no identity; determinize puts some card from the unknown pool there.
- [ ] **Step 2: Run to see them fail.**
- [ ] **Step 3: Implement** as in Interfaces.
- [ ] **Step 4: Run** `.venv/bin/pytest tests/rules tests/engine -q`; expected PASS (the leak test now runs both ways).
- [ ] **Step 5: Commit** — `feat(rules): damage card entries; Structural Damage`

---

### Task 5: Standing rules and the standing cards

**Files:**
- Modify: `armada/rules/checks.py` (consult standing entries)
- Modify: `armada/rules/registry.py` (new registry `STANDING` of allowed `cannot` names with their parameter names; `standing(name, *params)`)
- Modify: `armada/rules/compiler.py:295-300` (validate `standing`: exactly one of `cannot` / `modify`; `cannot` name registered; extra keys are its params; `modify` is `{ stat = <card stat>, half = "up"|"down" }` or `{ stat = <card stat>, add = <int> }` or `{ yaw = "last_adjustable", add = <int> }`)
- Modify: `armada/rules/flow/attack.py` (`targets`, `SpendAccuracy`, `SpendDefenseToken._spendable`, `CriticalEffect`, redirect entry condition), `armada/rules/flow/status_phase.py:31`, `armada/rules/flow/activation.py` (`DialOrToken`, `CapTokens`), `armada/rules/flow/maneuver.py:79` (`yaw_chart`), `armada/rules/blocks.py` (`MoveShield`/`MoveShieldTo`, `RecoverShield`)
- Modify: `damage_cards.toml` (cards below)
- Test: `tests/rules/flow/test_damage_standing.py`

**Interfaces:**
- Consumes: Task 4 `faceup_entries`.
- Produces in `armada/rules/checks.py`:
  - `cannot(g, ctx, ship, name: str, **params) -> bool` — true if a face-up standing entry on `ship` has `cannot == name` and each of its params equals the given one.
  - existing `may_spend_accuracy`, `may_recover_shields` gain the standing lookup; `may_recover_shields(g, ctx, ship, zone: str | None = None)`.
  - new: `may_spend_token(g, ctx, ship, token_type: str, state: str, zone: str) -> bool`, `may_ready_tokens(g, ctx, ship) -> bool`, `may_move_shield_to(g, ctx, ship, zone) -> bool`, `may_attack_at(g, ctx, ship, band: str) -> bool`, `may_target(g, ctx, ship, obstructed: bool) -> bool`, `may_resolve_critical(g, ctx, ship) -> bool`, `may_gain_command_token(g, ctx, ship) -> bool`, `yaw_limits(g, ctx, ship, chart: Mapping[int, tuple[int, ...]]) -> dict[int, tuple[int, ...]]`.
  - `stat(...)` applies `modify` entries (`half` rounds as given).
  - Standing names registered: `spend_icon(icon)`, `ready_defense_tokens`, `spend_exhausted_tokens`, `attack_at_range(range)`, `target_obstructed`, `resolve_critical`, `shield_into_empty_zone`, `redirect_from_empty_zone`, `more_ship_attacks_per_round(max)`, `have_command_tokens`.
  - Coolant Discharge count: `g.bindings[("ship_attacks", uid)]`, incremented when an attack on a ship is declared, cleared for every ship in the Status Phase.
- Entries (numbers in data):
  ```toml
  [damage_card.blinded_gunners]          # printed card: "accuracy icons"; vendored JSON says [Scatter] (typo)
  standing = { cannot = "spend_icon", icon = "accuracy" }
  [damage_card.capacitor_failure]        # two standing rules: give the entry a list
  standing = [ { cannot = "shield_into_empty_zone" }, { cannot = "redirect_from_empty_zone" } ]
  [damage_card.compartment_fire]
  standing = { cannot = "ready_defense_tokens" }
  [damage_card.coolant_discharge]
  standing = { cannot = "more_ship_attacks_per_round", max = 1 }
  [damage_card.depowered_armament]
  standing = { cannot = "attack_at_range", range = "long" }
  [damage_card.disengaged_fire_control]
  standing = { cannot = "target_obstructed" }
  [damage_card.faulty_countermeasures]
  standing = { cannot = "spend_exhausted_tokens" }
  [damage_card.power_failure]
  standing = { modify = { stat = "engineering", half = "down" } }
  [damage_card.targeter_disruption]
  standing = { cannot = "resolve_critical" }
  [damage_card.thrust_control_malfunction]
  standing = { modify = { yaw = "last_adjustable", add = -1 } }
  ```
  `standing` may be one table or a list of tables (compiler accepts both; stores a tuple). "Last adjustable joint" is the last joint at the current speed whose yaw is above 0; never below 0.

- [ ] **Step 1: Write the failing tests**, one per card plus:
  - `test_power_failure_halves_engineering_down` — VSD engineering from card data `e`: `stat == e // 2`.
  - `test_repair_discarding_power_failure_restores_engineering` (Review Focus 4).
  - `test_depowered_armament_drops_long_range_targets` — a set-up pose with one target at long range: `targets()` is empty with the card, non-empty without.
  - `test_disengaged_fire_control_drops_obstructed_targets`.
  - `test_coolant_discharge_second_ship_attack_not_offered`, and allowed again next round.
  - `test_blinded_gunners_no_accuracy_decision`, `test_targeter_disruption_no_critical`, `test_faulty_countermeasures_exhausted_not_spendable`, `test_compartment_fire_tokens_stay_exhausted`.
  - `test_capacitor_failure_no_recover_or_move_into_empty_zone`, `test_capacitor_failure_no_redirect_when_defending_zone_empty`.
  - `test_thrust_control_lowers_last_adjustable_joint` — compare `course_options` / `yaw_chart` with and without.
  - `test_standing_validation_errors` — unknown `cannot` name, unknown param, bad `modify` raise `RulesetError` with the entry id.
- [ ] **Step 2: Run to see them fail.**
- [ ] **Step 3: Implement.** Life Support Failure's standing half (`have_command_tokens`) is wired here (`may_gain_command_token` false: `DialOrToken` offers no token, and nothing else adds one); its entry is written in Task 6.
- [ ] **Step 4: Run** `.venv/bin/pytest tests/rules tests/engine -q`; expected PASS.
- [ ] **Step 5: Commit** — `feat(rules): standing rules; ten standing damage cards`

---

### Task 6: The other one-shot cards

**Files:**
- Modify: `armada/rules/blocks.py` (role `opponent` in `_player`; new blocks and choices below)
- Modify: `armada/rules/conditions.py` (condition `saved`)
- Modify: `damage_cards.toml`
- Test: `tests/rules/flow/test_damage_oneshot.py`

**Interfaces:**
- Consumes: Task 4 moment and `flip_facedown`; Task 5 `may_gain_command_token`.
- Produces:
  - role `opponent`: the other player from the `owner` binding.
  - condition `saved = { name = "<save_as name>", is = <payload> }`.
  - choices: `comm_noise` (needs ship: offers `"speed"` if speed > the ruleset's `min_speed`, `"dial"` if the ship has an unrevealed dial), `command` (every command in `ctx.ruleset.rules.commands`), `own_defense_token` (indices of the ship's non-discarded tokens), `shielded_hull_zone` (zones with shields > 0).
  - blocks: `reduce_speed {by}` (not below min speed; opens `ship.speed_changed` from Task 7 if it exists, so write it to call a helper `speed_changed(g, ship_uid) -> tuple[Step, ...]` that Task 7 fills and that returns `()` until then), `set_top_dial {command}`, `discard_defense_token {token}`, `discard_command_tokens`, `lose_shields {zone, amount}`, `lose_most_shielded_zone` (owner picks among ties via a `BLOCK_CHOICE`).
  - control block `group = [...]`: runs its list as a nested list (like `if`'s `then`, which already works this way: `If.do` pushes a fresh `RunBlocks` for the branch and the parent list carries on), so a declined or empty `choose` inside it ends only the group and the steps after the group still run (Review Focus 1). Names saved inside the group stay inside it.
- Entries:
  ```toml
  [damage_card.comm_noise]
  when  = "damage_card.dealt_faceup"
  steps = [ { group = [
              { choose = "comm_noise", who = "opponent", save_as = "pick", optional = true },
              { if = { saved = { name = "pick", is = "speed" } }, then = [ { reduce_speed = { by = 1 } } ] },
              { if = { saved = { name = "pick", is = "dial" } }, then = [
                  { choose = "command", who = "opponent", save_as = "cmd" }, { set_top_dial = { command = "cmd" } } ] } ] },
            { flip_facedown = {} } ]
  ```
  Injured Crew, Life Support Failure (`discard_command_tokens`; no flip: it stays face up), Projector Misaligned, Shield Failure (`choose shielded_hull_zone` twice, second with `exclude`, both `optional`, `lose_shields amount = 1` each) follow the same pattern; amounts in data.

- [ ] **Step 1: Write the failing tests:**
  - `test_comm_noise_opponent_decides_and_card_flips` — the decision's `player` is the opponent of the damaged ship; `"speed"` lowers speed by 1; `"dial"` then a command sets the ship's next unrevealed dial (the one it would reveal next); declining changes nothing; card ends face down every time.
  - `test_comm_noise_choice_lists_all_commands` — the `command` options equal the ruleset's commands, whatever the current dial (no leak).
  - `test_comm_noise_no_dial_only_speed`.
  - `test_injured_crew_discards_chosen_token_then_flips`; `test_injured_crew_no_tokens_still_flips` (Review Focus 1).
  - `test_shield_failure_up_to_two_distinct_zones`; `test_shield_failure_declined_still_flips` (Review Focus 1).
  - `test_projector_misaligned_most_shields_loses_all_tie_asks_owner`.
  - `test_life_support_failure_discards_tokens_and_blocks_new_ones`.
- [ ] **Step 2: Run to see them fail.**
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** `.venv/bin/pytest tests/rules tests/engine -q`; expected PASS.
- [ ] **Step 5: Commit** — `feat(rules): one-shot damage cards`

---

### Task 7: Triggered cards and their moments

**Files:**
- Modify: `armada/rules/registry.py` (moments `activation.before_reveal` (context `_ACTIVATION`), `attack.before_roll` (`_ATTACK`), `ship.speed_changed` (`("ship", "owner")`))
- Modify: `armada/rules/flow/activation.py:190-205` (open `before_reveal` before `RevealDial` when the ship has a dial; `RevealDial` skips when `g.bindings[("no_reveal", uid)]` is set, cleared at `EndActivation`)
- Modify: `armada/rules/flow/attack.py:186-247` (`AttackState.to_roll: tuple[str, ...]`; open `attack.before_roll` after `attack.declared`; obstruction removal and `RollPool` read `to_roll`; empty `to_roll` cancels the attack)
- Modify: `armada/rules/blocks.py` (`ChangeSpeed.answer` and `reduce_speed` call `speed_changed`; blocks `discard_top_dial`, `remove_die_to_roll` with a `BLOCK_CHOICE` of color for the attacker; choice `crew_panic` → `"damage"`, `"discard_dial"`; condition `speed_above`)
- Modify: `damage_cards.toml`
- Test: `tests/rules/flow/test_damage_triggered.py`

**Interfaces:**
- Consumes: Task 6 `speed_changed` stub, `saved` condition.
- Produces: `speed_changed(g, ship_uid) -> tuple[Step, ...]` returns `(OpenMoment("ship.speed_changed", ...),)`; fired only when the speed dial's value actually changes (not the temporary overlap retry).
- Entries: Crew Panic (`activation.before_reveal`: choose `crew_panic`; damage path = choose `hull_zone` + `suffer_damage amount = 1`; dial path = `discard_top_dial`), Damaged Controls (two entries' worth: write it as `[damage_card.damaged_controls]` at `ship.overlaps_obstacle` and a sibling mechanism for `ship.overlaps_ship`; if one entry cannot have two `when`s, allow `when` to be a list in the compiler and record the ruling), Damaged Munitions (`attack.before_roll`: `remove_die_to_roll`), Ruptured Engine (`maneuver.executed`, `if = { speed_above = 1 }`, choose `hull_zone` who owner, `suffer_damage amount = 1`), Thruster Fissure (`ship.speed_changed`: choose `hull_zone`, `suffer_damage amount = 1`). Point-Defense Failure: a TOML comment only, saying it waits for squadrons.

- [ ] **Step 1: Write the failing tests:**
  - `test_crew_panic_damage_path`, `test_crew_panic_discard_path_reveals_nothing_this_round` (no `DIAL_REVEALED` event for that ship; the discarded dial is not in the opponent's observation).
  - `test_damaged_controls_obstacle_and_ship_overlap_each_deal_one`.
  - `test_damaged_munitions_removes_one_die_before_roll`; `test_damaged_munitions_last_die_cancels_attack`.
  - `test_ruptured_engine_only_above_speed_1`.
  - `test_thruster_fissure_on_navigate_change_not_on_overlap_retry`; `test_thruster_fissure_on_comm_noise_speed`.
- [ ] **Step 2: Run to see them fail.**
- [ ] **Step 3: Implement.**
- [ ] **Step 4: Run** `.venv/bin/pytest tests/rules tests/engine -q`; expected PASS.
- [ ] **Step 5: Commit** — `feat(rules): triggered damage cards`

---

### Task 8: Bots: habits for the new choices, tests pinned, smoke test

**Files:**
- Modify: `armada/bots/habits.py` (`block_choice` helpers by `decision.label`), `armada/data/bots/habits.toml`
- Modify: `tests/bots/test_strength.py`, `tests/bots/test_styles.py`, `tests/bots/test_bot_benchmarks.py`, `tests/engine/test_engine_benchmarks.py`, any test fixture that builds the core game for tuned numbers: load with `features={"damage_effects": False}`
- Test: `tests/bots/test_habits.py`, `tests/bots/test_damage_effects_smoke.py`

**Interfaces:**
- Consumes: decision labels `comm_noise`, `command`, `shielded_hull_zone`, `crew_panic`, `own_defense_token`, the tie choice of `lose_most_shielded_zone`.
- Produces in `habits.toml` (`[damage_cards]` table): `injured_crew_token_order` (token types, least valued first, e.g. `["contain", "salvo", "scatter", "evade", "redirect", "brace"]` — pick an order and justify it in a comment), `projector_tie_zone_order` (`["rear", "left", "right", "front"]`), `crew_panic_discard_when_shields_below` (int).
- Habits: Comm Noise as opponent → `"speed"` when the ship is at its top speed, else `"dial"`; `command` → the command least useful to that ship per the existing `_useful_commands` ordering; Shield Failure → zones with most shields; Crew Panic → `"damage"` while any zone has shields ≥ the threshold, else `"discard_dial"`; Injured Crew → first token in the order list the ship holds.

- [ ] **Step 1: Write the failing tests** — one habit test per new choice in `tests/bots/test_habits.py`; `test_beginner_vs_habit_with_damage_effects_finishes_and_replays` (2 games, `slow` marker not needed if under ~60 s; replay each record and compare results).
- [ ] **Step 2: Run to see them fail.**
- [ ] **Step 3: Implement**, then pin the tuned tests to features off.
- [ ] **Step 4: Run** `.venv/bin/pytest -q` (the default suite) and `.venv/bin/pytest -m slow -q`; expected PASS. Do not run `-m styles` here (about 40 minutes); say in the hand-off that it is pinned and unchanged.
- [ ] **Step 5: Commit** — `feat(bots): habits for damage card choices; tuned tests pinned to features off`

---

### Task 9: Docs and finish

**Files:**
- Modify: `README.md` (damage card effects in one paragraph; link the design), `docs/superpowers/specs/2026-12-08-feature-switches-and-damage-effects-design.md` (Status: built)
- Copy the rulings file into `docs/superpowers/notes/2026-12-08-damage-effects-rulings.md`

- [ ] **Step 1:** Update the docs.
- [ ] **Step 2:** Run `.venv/bin/pytest -q`; expected PASS.
- [ ] **Step 3: Commit** — `docs: feature switches and damage card effects`
