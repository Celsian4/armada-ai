# More Ships (Batch 1) Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make 57 more ship cards playable (52 regular ships, 5 flotillas, four factions) with measured firing arcs, the Contain, Salvo and Scatter defense tokens and the flotilla rules, in the engine, the bots and the website.

**Architecture:** A ship is data: a card JSON file (our folder overrides the vendored one), a per-hull geometry TOML that lists its cards (written by a committed measuring script from the Vassal module's images), and a drawing on the site. New rules are ruleset entries behind feature switches, using three new blocks and two new conditions; a salvo is a second attack built from the first one's range. Game records carry a hash of the ship data so old records are refused, not replayed differently.

**Tech Stack:** Python 3.12+ (tomllib, dataclasses), pytest; Pillow and NumPy for the measuring tool only; Svelte 5 + TypeScript + vitest for `web/`.

**Spec:** `docs/superpowers/specs/2026-12-25-more-ships-design.md`. Read it with this plan; section numbers below (S4.1 etc.) refer to it.

## Global Constraints

- No numbers in code: card stats, arc points, thresholds of the measuring tool, token rules, bot preferences and colours live in data files (`*.json`, `*.toml`, `theme.css`). Tests assert relative to data.
- No `if feature_on:` in engine code. A feature is data or entries that are loaded or not.
- `vendor/` is not edited.
- No Vassal image, card picture or logo is committed. Scratch copies live under `/tmp/vassal/` (never inside the repository).
- Ship drawings are original (`web/src/lib/art.ts` style), not traced from the module's images.
- Faction names exactly: `Galactic Empire`, `Rebel Alliance`, `Galactic Republic`, `Separatist Alliance`.
- Feature names exactly: `contain_token`, `salvo_token`, `scatter_token`, `flotillas`; all `default = true` in `amg-1.6.0`.
- Every new choice is an ordinary `Decision`; nothing adds hidden state.
- Commands: `.venv/bin/pytest -q` (about 2 minutes, must stay green after every task), `cd web && npm test && npm run check`.
- Each task appends anything it decided that this plan leaves open to `/mnt/project-files/more-ships/build-rulings.md` (create the folder; trailing slash on the mount path; re-read the file before appending).
- Commit after each task with a conventional message (`feat(data): ...`), ending with the two attribution lines used in this repository's recent commits by this session.

## Review Focus

1. **A defender destroyed by the attack it answered with salvo, when it is its fleet's last ship:** the salvo still fires, then the ship is destroyed and the game ends; if the salvo destroys the first attacker too, both are scored. Test in Task 7.
2. **A salvo that destroys the activating ship:** its remaining attacks and its maneuver are skipped without a crash, and the activation ends. Test in Task 7.
3. **A saved record from before this change, or with other ship data:** refused with a clear message everywhere a record is replayed (runner, display, website store); the website ends an unfinished game and keeps a finished game's summary. Test in Task 3.
4. **A card listed by two hulls, by none, or a hull listing a card that has no card file:** a load error naming the card and the files; a card with a card file and no hull is simply not playable. Test in Task 2.
5. **Scatter spent together with evade, or when dice were spent on accuracy:** an effect with no die left to choose is skipped, the damage is 0, no critical effect is offered, and the attack ends normally. Test in Task 6.

---

### Task 1: Our own card folder and the flotilla flag

**Files:**
- Modify: `armada/data/cards.py`, `pyproject.toml` (package-data: `"ship_cards/*/*.json"`)
- Create: `armada/data/ship_cards/galactic-empire/imperial-i-class-star-destroyer.json` (the vendored card with `points` 110)
- Test: `tests/data/test_cards.py`

**Interfaces:**
- Produces: `OWN_CARD_DIR: Path` (`armada/data/ship_cards`); `ShipCard.flotilla: bool` (default `False`, from the optional JSON key `"flotilla"`); `ship_ids()` and `load_ship_card(ship_id)` read `OWN_CARD_DIR/**.json` and the vendored `ship-card` folder, our file winning for an id present in both; `card_sources() -> dict[str, Path]` (the file each id is read from).

- [ ] **Step 1: Failing tests** in `tests/data/test_cards.py`: `test_own_card_replaces_vendored` (`load_ship_card("imperial-i-class-star-destroyer").points` equals the `points` in our JSON file and differs from the vendored file's, both read in the test); `test_flotilla_defaults_false` (`load_ship_card("cr90-corvette-a").flotilla is False`); `test_flotilla_flag_read` (with `monkeypatch` pointing `OWN_CARD_DIR` at a `tmp_path` holding a copy of a vendored card plus `"flotilla": true`, after clearing the caches, `.flotilla is True`); `test_ship_ids_is_the_union_sorted`.
- [ ] **Step 2:** Run `.venv/bin/pytest tests/data/test_cards.py -q`; expect the new tests to fail.
- [ ] **Step 3:** Implement. Keep `_ship_index` the one index; an id found twice inside one folder is a `ValueError` naming both files.
- [ ] **Step 4:** Run the whole suite; a test that pinned Imperial I's points to the vendored value is updated to read the card file.
- [ ] **Step 5:** Commit.

### Task 2: Geometry per hull

**Files:**
- Modify: `armada/data/config.py`, `armada/web/fleets.py`, `pyproject.toml` (unchanged glob still fits), `web/src/lib/types.ts`, `web/src/lib/art.ts`, `web/src/lib/fixtures/catalog.ts`
- Rename: `armada/data/ship_geometry/{cr90-corvette-a,nebulon-b-escort-frigate,victory-ii-class-star-destroyer}.toml` to `cr90.toml`, `nebulon-b.toml`, `victory.toml` (numbers unchanged in this task)
- Test: `tests/data/test_config.py`, `tests/web/test_fleets.py`, `web/src/lib/art.test.ts` (create if absent)

**Interfaces:**
- Produces: geometry file keys `hull` (replaces `ship_id`), `cards = [...]`, optional `art`, optional `source`, `base_size`, `confirmed`, and the three point tables. `ShipGeometry` fields: `ship_id` (the card id asked for), `hull: str`, `art: str` (the file's `art`, else `hull`), `base_size`, `inner_points`, `arc_points`, `targeting_points`. `load_ship_geometry(card_id) -> ShipGeometry`. `hull_index() -> dict[str, str]` (card id to hull, cached). `playable_ship_ids() -> list[str]` in `armada/data/config.py`: sorted card ids that a hull lists.
- Produces: `CardInfo.hull: str`, `CardInfo.art: str`, `CardInfo.flotilla: bool` (in `to_json` too); TypeScript `CardInfo` gets the same three; `artFor(card: { art: string })` looks the drawing up by `card.art` and `HULL_OF_CARD` is removed (squadron art keeps its own lookup by id).
- Consumes: Task 1's `ship_ids`, `ShipCard.flotilla`.

- [ ] **Step 1: Failing tests.** `test_geometry_found_by_card` (`load_ship_geometry("cr90-corvette-a").hull == "cr90"` and `.ship_id == "cr90-corvette-a"`); `test_two_cards_share_a_hull` (after adding `"cr90-corvette-b"` to `cr90.toml`'s `cards`, both ids give equal point tables); `test_card_in_two_hulls_is_an_error`, `test_hull_card_without_card_file_is_an_error`, `test_unlisted_card_raises_keyerror_naming_it` (each with a `tmp_path` geometry folder via `monkeypatch` of `SHIP_GEOMETRY_DIR` and cleared caches; the errors name the card and the file or files); `test_art_defaults_to_hull_and_can_be_named`; in `tests/web/test_fleets.py`, the catalog's ids equal `playable_ship_ids()` and each `CardInfo` carries `hull`, `art`, `flotilla`; in `art.test.ts`, `artFor({ art: 'cr90' })` is the CR90 drawing and `artFor({ art: 'nope' })` is `null`.
- [ ] **Step 2:** Run them; expect failures.
- [ ] **Step 3:** Implement. `_catalog()` uses `playable_ship_ids()`. Every caller of `artFor` passes the card (search `artFor(` in `web/src`); where only a card id is at hand (ship tokens on the table), take `art` from the scene's ship: add `art` to what `armada/view/scene.py` sends for a ship (`ship_geometry` or the ship entry beside `card_id`) and to the matching TypeScript type and fixtures.
- [ ] **Step 4:** Add `cr90-corvette-b`, `nebulon-b-support-refit`, `victory-i-class-star-destroyer` to their hulls' `cards`: three more playable ships with today's placeholder arcs, which proves "a new ship is one line".
- [ ] **Step 5:** Run both suites green (fixtures regenerated the way `tests/web/test_fixtures.py` says). Commit.

### Task 3: Ship data hash in game records

**Files:**
- Modify: `armada/engine/records.py`, every caller that replays a record (search `record_ruleset(` and `apply_answers(` in `armada/`), `armada/__init__.py` (`__version__ = "0.2.0"`)
- Test: `tests/engine/test_records_features.py` or a new `tests/engine/test_records_data.py`, `tests/web/test_store.py`

**Interfaces:**
- Produces: `ship_data_hash(card_ids: Iterable[str]) -> str` (sha256 hex over, for each distinct id in sorted order, the `ShipCard` and `ShipGeometry` as plain data, plus the measurements file's parsed content); `GameRecord.data_hash: str | None = None` (JSON key `data_hash`, read with `.get`); `make_record` fills it from the game's ships; `check_record_data(record: GameRecord, card_ids: Iterable[str]) -> None` raises `ValueError("the ship data has changed since the record was made ...")` when the record's hash is missing or differs.
- Consumes: Tasks 1 and 2 loaders.

- [ ] **Step 1: Failing tests:** a fresh record replays; the same record with `data_hash` set to `None`, and with another hash, raises `ValueError` whose text contains "ship data"; `ship_data_hash` changes when a point of a hull's geometry changes (tmp geometry folder) and when a card's points change (tmp card folder), and does not depend on the order or repetition of `card_ids`; in `tests/web/test_store.py`, loading a saved PLAYING game whose record has no `data_hash` gives stage `ENDED_BY_UPDATE`, and a FINISHED one keeps its summary (the existing tests for a changed ruleset show the setup).
- [ ] **Step 2:** Run; expect failures.
- [ ] **Step 3:** Implement; call `check_record_data` wherever a record is replayed, right after the ruleset check, with the scenario's card ids.
- [ ] **Step 4:** Whole suite green (stored fixtures that embed records are regenerated by their own test's instructions). Commit.

### Task 4: Measure the hulls

**Files:**
- Create: `tools/measure_ship_geometry.py`, `tools/ship_geometry_sources.toml`, `tools/README.md`, `tests/tools/__init__.py`, `tests/tools/test_measure_ship_geometry.py`
- Create or rewrite: the 28 files `armada/data/ship_geometry/<hull>.toml` named in spec S4.2
- Modify: `pyproject.toml` (optional dependency group `tools = ["pillow>=10", "numpy>=1.26"]`), tests that pinned the old placeholder arc numbers

**Interfaces:**
- Produces: `measure_hull(overlay: Image, base: Image, settings: MeasureSettings) -> HullMeasurement` (`inner_points`, `arc_points`, `targeting_points` as fractions in the geometry files' convention: fx 0 rear to 1 front, fy 0 right to 1 left); `check_measurement(m: HullMeasurement, settings) -> list[str]` (problems; empty when sound); CLI `python tools/measure_ship_geometry.py --images DIR --build-file FILE [--hull NAME] [--write] [--preview DIR]`.
- `tools/ship_geometry_sources.toml`: `[settings]` (`px_per_mm`, `saturation_min`, `alpha_min`, `dot_colour` range, `mirror_tolerance`, `round_decimals`, the base and token sizes are read from `measurements.toml`, not repeated) and one `[hull.<name>]` each with `overlay`, `base_image`, `base_size`, `cards`, optional `art`. Cards per hull follow spec S5; `pelta-republic` has `art = "pelta"`, `gozanti-separatist` has `art = "gozanti"`, the `victory` hull lists all three Victory cards, `venator` lists the three Venator cards, `providence` the three Providence cards.

- [ ] **Step 1: Get the images** (scratch only): `mkdir -p /tmp/vassal && cd /tmp/vassal && curl -sSfLO "https://obj.vassalengine.org/gls/d/c/ArmadaModule_-_4.16.1_3.7.27.vmod" && unzip -qo -j ArmadaModule_-_4.16.1_3.7.27.vmod 'images/arcs_*' 'images/ship_*noFade*' 'images/shipcard_*' buildFile.xml -d /tmp/vassal/images`. Read spec S4.3 for what the files look like. Look at three overlays and base images (one per base size) before writing code.
- [ ] **Step 2: Failing tests on synthetic images** (drawn in the test with Pillow, so no module file is needed): an overlay with four lines from one inner point to known edge points gives those `arc_points` and equal front and rear `inner_points` within `10 ** -round_decimals`; an overlay with two inner points joined by a centre line gives both; an extra short horizontal line of another colour is ignored; a base image with four yellow dots plus a red and a yellow square outline gives the four `targeting_points` by position; `check_measurement` reports a left/right mismatch beyond `mirror_tolerance`, a targeting point outside its hull zone (build a `ShipShape` from the measurement to test membership), and a wrong count of dots or lines.
- [ ] **Step 3:** Run; expect failures. Implement the tool. The token rectangle in an overlay is centred, its size is the base size less twice `token_inset_mm`, times `px_per_mm`; confirm `px_per_mm` from the three overlay sizes and write the derivation in `tools/README.md`.
- [ ] **Step 4: Run on the module:** `.venv/bin/python tools/measure_ship_geometry.py --images /tmp/vassal/images --build-file /tmp/vassal/images/buildFile.xml --write --preview /tmp/vassal/preview`. The build-file check must confirm each hull's overlay and base image belong to one piece. Look at every preview picture (measured lines and points over the base image): lines must lie on the image's lines, points on its dots.
- [ ] **Step 5:** A hull that fails `check_measurement` or looks wrong in its preview is fixed in the tool or the sources file; if it cannot be, its `cards` list is left empty and it is named in the rulings file (spec S4.3 last bullet).
- [ ] **Step 6: Data tests** in `tests/data/test_config.py`: every geometry file loads, builds a `ShipShape` with four non-empty zones, has each targeting point inside its zone, has mirrored left/right arc points within the sources file's tolerance, and names a `base_size` equal to the `size` of each of its cards that has a card file.
- [ ] **Step 7:** Whole suite green. Tests that relied on the placeholder arcs' exact numbers are rewritten relative to the loaded geometry; note each in the rulings file. Commit the tool, the sources file and the 28 geometry files (no images).

### Task 5: The 57 cards

**Files:**
- Create: card files under `armada/data/ship_cards/{galactic-empire,rebel-alliance,galactic-republic,separatist-alliance}/` for every card that is new, a flotilla, or differs from the vendored card; `docs/reference/ship-card-check.md`
- Modify: `tools/ship_geometry_sources.toml` and the geometry files' `cards` (rerun the tool with `--write`) if an id changes
- Test: `tests/data/test_cards.py`

**Interfaces:**
- Consumes: Task 1 (card folder, `flotilla`), Task 4 (hull `cards`), card pictures in `/tmp/vassal/images/shipcard_*.png`.
- Produces: 60 playable card ids. New ids (spec S4.1): Clone Wars cards named as on the card in the vendored id style (for example `acclamator-i-class-assault-ship`, `consular-class-charger-c70`, `munificent-class-star-frigate`, `recusant-class-light-destroyer`), and the dual-faction ids `venator-ii-class-star-destroyer-imperial`, `providence-class-carrier-rebel`, `victory-i-class-star-destroyer-republic`, `gozanti-class-cruisers-separatist`.

- [ ] **Step 1: Failing tests:** `playable_ship_ids()` has 60 ids; each loads with a faction among the four names, `size` in the ruleset's `size_classes`, four shield and battery zones, a speed chart whose speed `n` has `n` joints, and defense tokens that each have a `defense_token.<name>` entry in `amg-1.6.0` with every feature on (this last assertion is marked `xfail(strict=True)` until Tasks 6 and 7 remove the mark); exactly five cards have `flotilla` true and they are the five of spec S5; the four dual-faction ids exist with the faction in their name.
- [ ] **Step 2:** Write the card files. Starting text: Flagship's `shipFactory.ts` (`curl -sSfL https://raw.githubusercontent.com/videege/flagship/master/flagship/src/app/domain/factories/shipFactory.ts`; MIT; its `NavigationChart(speed1, [speed2...], ...)` lists clicks per joint per speed; its `Armament(red, blue, black)`) and the vendored JSON. Create `armada/data/ship_cards/SOURCES.md` crediting Flagship (MIT) and stating the cards were checked against the printed cards.
- [ ] **Step 3: Check every one of the 60 cards against its picture.** Enlarge the picture (3x or more) and crop the regions (hull and anti-squadron, command/squadron/engineering, defense tokens, the four batteries, the four shields, the speed chart, points); read each value; the picture wins. Record in `docs/reference/ship-card-check.md` one row per card: picture file name, "matches" or each corrected field with old and new value, and "unchecked: <fields>" where a value could not be read with confidence. An unchecked card is removed from its hull's `cards` and listed in the rulings file.
- [ ] **Step 4:** Tests green (apart from the strict xfail). Commit.

### Task 6: Scatter and Contain

**Files:**
- Create: `armada/rulesets/builtin/amg-1.6.0/scatter_token.toml`, `contain_token.toml`
- Modify: `armada/rulesets/builtin/amg-1.6.0/ruleset.toml` (two features), `armada/rules/blocks.py`, `armada/rules/attack.py`, `armada/rules/flow/attack.py`, `armada/view/scene.py` and `armada/view/log.py` if they list attack fields
- Test: `tests/rules/flow/test_attack.py`, `tests/rules/test_blocks.py`, `tests/rulesets/test_features.py`

**Interfaces:**
- Produces: block `cancel_all_dice` (no parameters; needs `pool`): empties the attack pool, like `cancel_die` for every die. Block `prevent_critical = { effect = "<name>" }` (needs `defender`): appends to `AttackState.prevented_criticals: tuple[str, ...] = ()`. `CriticalEffect` offers the standard effect only when `"standard"` is not prevented (no decision when nothing is left to offer). Entries `[defense_token.scatter]` and `[defense_token.contain]`, both `when = "attack.spend_defense_tokens"`. Features `scatter_token` and `contain_token`, each `rules = ["<file>"]`, `default = true`, with a title and a one-sentence description in the style of `damage_effects`.

- [ ] **Step 1: Failing tests:** with a defender holding scatter, spending it leaves an empty pool, total damage 0, no `critical_effect` decision, and the token exhausted; Review Focus 5 (scatter after an accuracy was spent; scatter then evade, and evade then scatter, in one attack: no crash, an evade step with no die is skipped); with contain spent and a critical icon in the pool, no `critical_effect` decision is asked and no card is dealt face up, while the damage total is unchanged; without contain the decision is asked as today; with `scatter_token` off a ship's scatter token is never offered and the loaded entries lack `defense_token.scatter` (same for contain); the compiler rejects `prevent_critical` without `effect`.
- [ ] **Step 2:** Run; expect failures. Implement.
- [ ] **Step 3:** Whole suite green. Tests that pin the `amg-1.6.0` content hash, or compare it with a feature-off load, are updated the way the `damage_effects` tests do it. Commit.

### Task 7: Salvo

**Files:**
- Create: `armada/rulesets/builtin/amg-1.6.0/salvo_token.toml` (the entry) and `salvo_attack.toml` (data)
- Modify: `ruleset.toml` (feature `salvo_token` with `rules` and `data`), `armada/rulesets/builtin/amg-1.6.0/game.toml`, `armada/rulesets/data.py`, `armada/rules/attack.py`, `armada/rules/blocks.py`, `armada/rules/conditions.py`, `armada/rules/flow/attack.py`, `armada/rules/flow/damage.py`, `armada/view/scene.py`, `armada/view/log.py`
- Test: `tests/rules/flow/test_attack.py` (or a new `tests/rules/flow/test_salvo.py`), `tests/rules/test_conditions.py`, `tests/view/test_view_log.py`

**Interfaces:**
- Produces: `AttackState.kind: str = "ship"` and `AttackState.salvo: bool = False`. Ruleset data `[attack_kinds.<kind>] add_dice = true|false`: `game.toml` has `[attack_kinds.ship] add_dice = true`; `salvo_attack.toml` has `[attack_kinds.salvo] add_dice = false`; typed view `GameRules.attack_kinds: dict[str, AttackKind]` with `AttackKind(add_dice: bool)`. The `add_dice` block does nothing when the current attack's kind has `add_dice` false.
- Produces: conditions `attack_kind = "<kind>"` (true when the current attack is of that kind) and `can_salvo = "<zone>"` (true when the defender's printed battery in that zone has at least one die usable at the attack's range and its standing rules allow an attack at that range and, if the attack is obstructed, an obstructed target). Block `salvo = { battery = "<zone>" }`: sets `salvo` on the attack and holds the defender's destruction.
- Entry: `[defense_token.salvo] when = "attack.spend_defense_tokens"`, `if = { all = [ { not = { attack_kind = "salvo" } }, { can_salvo = "rear" } ] }`, `steps = [ { salvo = { battery = "rear" } } ]`.
- Produces in `armada/rules/flow/damage.py`: `hold_destruction(g, uid)`, `ReleaseDestruction(ship: int)` step (removes the hold, then runs the destruction check and the end check as `CheckDestroyed` does); `CheckDestroyed` does nothing while the ship is held. The hold is a `g.bindings` key, so clones carry it.
- Produces in `armada/rules/flow/attack.py`: `attack_steps(obstructed: bool) -> list[Step]` (the step list `ChooseDefendingZone.answer` builds today, shared); `SalvoAttack(attacker: int, defender: int, battery: str, defending_zone: str, range: str, obstructed: bool)`. `EndAttack` on an attack with `salvo` true pushes `SalvoAttack` and under it `ReleaseDestruction(first defender)`. `SalvoAttack.run` builds an `AttackState` of kind `"salvo"` (attacker: the first defender; `attacking_zone`: `battery`; defender and defending zone: the first attacker and its attacking zone; `range` and `obstructed` copied; `to_roll`: the battery's dice usable at that range), then pushes `EndAttack` and `attack_steps(obstructed)`. It does not count toward `checks.SHIP_ATTACKS`. If the first attacker is already destroyed or no die can be rolled it does nothing.
- The scene's attack (and `attack_declared` log line) carry `kind`.

- [ ] **Step 1: Failing tests** (fixtures: a scenario with a salvo ship from Task 5 and an attacker, poses set so the range is known; dice fixed through the chance answers as existing attack tests do): after the first attack's damage, a second roll happens with exactly the salvo ship's rear dice usable at that range (one fewer when the first attack was obstructed, by the usual `remove_obstructed_die` decision); arcs are not checked (place the first attacker outside the salvo ship's rear arc); the first attacker is asked to spend its own tokens; salvo is not offered during the salvo attack; salvo is not offered when no rear die reaches the range; `add_dice` adds nothing in a salvo (give the salvo ship a concentrate fire token: the token's reroll is offered, and a dial `add_dice` run directly does nothing); the salvo does not use up one of the salvo ship's or the activating ship's attacks; Review Focus 1 and 2; with `salvo_token` off the token is never offered; `clone()` of a game mid-salvo plays on identically to the original given the same answers.
- [ ] **Step 2:** Run; expect failures. Implement.
- [ ] **Step 3:** Remove the strict xfail from Task 5's token test; whole suite green; hidden-information tests in `tests/engine/test_observation.py` still pass with every feature on. Commit.

### Task 8: Flotillas

**Files:**
- Create: `armada/rulesets/builtin/amg-1.6.0/flotillas.toml`
- Modify: `amg-1.6.0/game.toml`, `amg-1.6.0/ruleset.toml`, `amg-1.6.0/scoring.toml`, `tournament-2025/tournament.toml`, `armada/rulesets/data.py`, `armada/rules/flow/maneuver.py`, `armada/rules/flow/end.py` and its callers, `armada/web/fleet_rules.toml`, `armada/web/fleets.py`
- Test: `tests/rules/flow/test_maneuver.py`, `tests/rulesets/test_tournament.py`, `tests/web/test_fleets.py`

**Interfaces:**
- Produces: `GameRules.overlap_spares_non_flotillas: bool` (`game.toml`: false; `flotillas.toml` data: true; feature `flotillas` with `data = ["flotillas.toml"]`). `ShipOverlap` deals the overlap card to both ships as today, except that when the value is true and at least one of the two is a flotilla, only the flotillas among them are dealt it.
- Produces: `ScoringSpec.flotillas_hold_fleet: bool = True` (`scoring.toml`: true; `tournament.toml`: false). `check_fleets(g, ctx)` and `result(g, ctx)` count, as a player's remaining ships, only non-flotillas when it is false (so the game ends, the other player wins and the wipe floor applies).
- Produces: `FleetRules.max_flotillas: int` (0: no limit; `[default]` 0, `[tournament-2025]` 2); `check_fleet` adds "A fleet may hold at most N flotillas; this one has M." when exceeded; `auto_fleet` respects it because it builds through `check_fleet`.

- [ ] **Step 1: Failing tests:** the four overlap pairs (flotilla into ship, ship into flotilla, flotilla into flotilla, ship into ship) with the feature on and off, counting cards dealt to each; under `tournament-2025`, a player left with only a flotilla loses at once and the winner's score is at least the wipe floor, while under `amg-1.6.0` the game goes on; fleet check messages for 3 flotillas under each ruleset.
- [ ] **Step 2:** Run; expect failures. Implement. Whole suite green. Commit.

### Task 9: Bot habits for the new tokens

**Files:**
- Modify: `armada/data/bots/habits.toml`, `armada/bots/habits.py`, `armada/bots/profiles.py` (if a new habit key is added), style files only if a test requires
- Test: `tests/bots/test_habits.py`, `tests/bots/test_profiles.py`

**Interfaces:**
- `habits.toml`: `token_order = ["scatter", "brace", "salvo", "redirect", "contain", "evade"]`, `accuracy_order = ["scatter", "brace", "redirect", "evade", "salvo", "contain"]`, `eager_tokens` gains `"salvo"`, `injured_crew_token_order = ["contain", "evade", "salvo", "redirect", "brace", "scatter"]`, each with a comment giving the reason (spec S7). New key `contain_only_against_critical = true`: the habit skips contain unless the pool shows an unspent critical icon.
- Scatter is spent under the same damage threshold as brace; once scatter is spent in an attack the habit spends nothing more in it.

- [ ] **Step 1: Failing tests:** against an attack at or above `brace_damage_threshold`, a defender with scatter and brace spends scatter and then answers done; salvo is spent whenever offered and damage is above 0; contain is spent only with a critical icon in the pool; the existing "every token of the ruleset has a habit" tests pass with all features on.
- [ ] **Step 2:** Implement; suite green. Run 20 habit-vs-random games on a scenario with flotillas and salvo ships (`armada.bots.arena` with a random scenario built from Task 5's cards, seed 0) and note wins and crashes in the rulings file: no exception is the requirement. Commit.

### Task 10: Website: four sides, long catalog, salvo

**Files:**
- Modify: `armada/web/fleet_rules.toml` (four factions), `web/src/config.ts` (`SIDE_TONES`, `TONE_COLOURS`), `web/src/theme.css` (`--color-republic`, `--color-separatists`), `web/src/lib/table.ts` (`Tone`), `web/src/components/SideMark.svelte`, `web/src/lib/ui/Panel.svelte`, `web/src/components/DefenseTokens.svelte` (salvo icon), `web/src/lib/wording.ts`, `web/src/screens/Fleets.svelte`, fixtures as needed
- Test: the matching `*.test.ts` files, `web/src/theme.test.ts`, `tests/web/test_fleets.py`, `tests/web/sentences.py` users

**Interfaces:**
- Consumes: `CardInfo.hull_id` (the hull name; `hull` is the hull points), `.art`, `.flotilla` (Task 2); the attack's `kind` (Task 7); features listed by the lobby as it does for `damage_effects`.
- Produces: tones `republic` and `separatists`; `sideColour` covers the four names; the fleet list groups a side's cards under their hull (heading: the hull's cards' common name stem is not computed; show the first card's drawing once per group and the cards under it), marks flotillas with the word "Flotilla", and scrolls inside its panel; a salvo attack's decision title and log lines say it is a salvo (for example "Nebulon-B 2 fires back at Victory 1 (salvo)").

- [ ] **Step 1: Failing tests:** `theme.test.ts` contrast checks include the two new side colours (same thresholds as the existing two); `Fleets.test.ts`: with a catalog of four cards on two hulls of one side, two groups render, each card is addable, a flotilla card shows "Flotilla"; a Republic player sees only Republic cards; `wording.test.ts`: a salvo `attack_declared` line and decision title; `DefenseTokens` shows an icon (not an initial) for salvo; Python: `fleet_rules("amg-1.6.0").factions` has the four names, and a bot seat gets a legal automatic fleet for each of the four.
- [ ] **Step 2:** Implement; `npm test`, `npm run check` and pytest green. Open the fleet screen in the built site with Playwright (see `tests/web_e2e/flows.py` for starting it), screenshot each of the four sides' lists at 1280 and at 390 wide, and look at them: every card reachable, nothing overlapping. Commit.

### Task 11: Hull drawings, Empire and Rebels

**Files:**
- Modify: `web/src/lib/art.ts` (or split per faction into `web/src/lib/art/*.ts` re-exported by `art.ts` if the file passes about 800 lines)
- Test: `web/src/lib/art.test.ts`

**Interfaces:**
- Produces `ART` entries keyed by hull name: `imperial`, `arquitens`, `gladiator`, `gozanti`, `interdictor`, `quasar-fire`, `raider`, `venator`, `assault-frigate`, `gr-75`, `hammerhead`, `mc30c`, `mc75`, `mc80-home-one`, `mc80-liberty`, `pelta`, `starhawk`, `providence`. Same `ShipArt` layers and `ART_BOX` as the existing three; a flotilla hull draws its two ships side by side.

- [ ] **Step 1: Failing test:** for every playable card of these hulls in the catalog fixture, `artFor(card)` is not null; every path coordinate of every layer lies inside `ART_BOX.ship` (parse the numbers of the path strings); `hull` paths are closed.
- [ ] **Step 2:** Draw them, each with a comment describing the ship's recognisable shape as the existing three have. Render all of them on one page with Playwright in both side colours, look at the screenshot, and fix any that does not read as its ship.
- [ ] **Step 3:** `npm test && npm run check` green. Commit.

### Task 12: Hull drawings, Republic and Separatists

Same files, test and steps as Task 11, for `acclamator`, `consular`, `munificent`, `hardcell`, `recusant`. After it, a test asserts that every `art` name the catalog fixture uses has a drawing.

### Task 13: Whole-game checks, pinned numbers, documentation

**Files:**
- Modify: `tests/engine/test_random_games.py`, `tests/bots/data/strength.toml`, `armada/data/benchmark_targets.toml` (only if a measured number moved), `README.md`, `docs/reference/rules-notes/` (a short `more-ships.md` with the rulings), `tests/web_e2e/` (one flow picks a Republic fleet with a flotilla and a salvo ship against a bot)
- Test: as listed

- [ ] **Step 1:** Random whole games: a parametrised test plays seeded random-seat games on random scenarios drawn from all 60 cards with every feature on, and again with the four new features off: no exception, every game ends, and a record of each replays to the same result.
- [ ] **Step 2:** Run `.venv/bin/pytest -m slow` once. Re-pin a threshold in `strength.toml` only if its measured value moved below it, writing old and new measured values in the file's comment and the rulings file; a bot that no longer beats the random seat is a bug to find first (spec S7). Run the benchmark files with `ARMADA_ENFORCE_BENCH=1` and treat targets the same way.
- [ ] **Step 3:** Run `.venv/bin/pytest -m styles` once (about 40 minutes, in the background while doing Step 4) and record the result in the rulings file; a changed ordering is reported, not tuned.
- [ ] **Step 4:** README: a "Ships" section (how to add a ship: card file, hull `cards` line, drawing; how to rerun the measuring tool; the four new switches). Run `.venv/bin/pytest -m e2e tests/web_e2e --trace off` green.
- [ ] **Step 5:** Final check of the constraints: `git ls-files | grep -iE '\.(png|jpg|vmod)$'` lists no module image; `git diff main --stat -- vendor/` is empty. Commit.
