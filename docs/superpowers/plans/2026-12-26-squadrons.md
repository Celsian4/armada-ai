# Squadrons Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Fleets can hold squadrons (43 cards, four factions), and the Squadron phase, the Squadron command, movement, engagement, attacks and keywords work for people, bots and the website.

**Architecture:** Squadrons are their own list in the game state, with uids after the ships', and use the one existing attack flow, whose armament, damage and critical rules depend on who attacks whom. A move is an "open decision": it lists suggested spots for bots and accepts any legal spot from a person. Keywords are rules entries behind a feature switch, so a ruleset without the switch is byte for byte what it was and old games still replay.

**Tech Stack:** Python 3.12 (standard library in engine, rules and bots), TOML rulesets, Starlette, Svelte 5 + TypeScript, pytest, vitest, Playwright.

**Spec:** `docs/superpowers/specs/2026-12-26-squadrons-design.md` (section numbers below are the spec's). It argues the decisions; this plan says where they go. Read both.

## Global Constraints

- **Start from `main` only when both other builds are merged:** AI levels (`2026-12-26-ai-levels.md`) and ship names, move timer and card text (`2026-12-26-names-timer-card-text.md`). Task 1 checks this.
- No numbers in code: values go in the data or config file named in the task. No `if <feature on>:` in engine code and no rule that names a card; the flow never names a keyword.
- The feature is called exactly `squadrons`, default on. No existing file of a ruleset is edited except `amg-1.6.0/ruleset.toml` (the new feature table) and comments that become untrue (the content hash is over parsed values, so a comment does not change it; a value would). Registered flow module names stay (`attack.ship_vs_ship` included). `vendor/` is not edited.
- **A game without squadrons does not change:** `tests/engine/test_ship_only_games.py` (Task 1) passes after every task. Its stored files are never regenerated.
- Official card art and rules text never enter the repository. Keyword help and log lines are in our own words. Cards stamped COMMUNITY are ignored as sources.
- The engine stays seat-agnostic and replays exactly. Bots see only their observation.
- Every refusal a player reads is a whole sentence. Never colour alone; everything the pointer can do has a keyboard and a touch way.
- Never change a seed, a game count or a threshold to make a check pass. A missed bound is handled as its task says, or reported.
- Paths: `amg-1.6.0/` is `armada/rulesets/builtin/amg-1.6.0/`; a bare `squadrons.toml`, `squadron_attacks.toml` or `squadron_damage_cards.toml` lies there.
- 120 columns, module docstrings kept true, loaders refuse unknown keys. Faction names are `Galactic Empire`, `Rebel Alliance`, `Galactic Republic`, `Separatist Alliance`.
- Checks: the task's own tests while working; `.venv/bin/pytest -q` once at the end of each task (about 2 minutes), and after a failure only what failed; `cd web && npm test && npm run check` for tasks that touch `web/`. When a message changes shape: `ARMADA_WRITE_FIXTURES=1 .venv/bin/pytest -q tests/web/test_fixtures.py`, then fix `types.ts`, never the fixture files. Heavy bot runs: `python -m armada.build_fast` first, in the background, one at a time. Playwright with `--trace off`.
- Rulings made while building go in `/mnt/project-files/squadrons/build-rulings.md`. One commit or more per task on one branch, one pull request, merged when all of it works.

## Review Focus

1. A squadron is destroyed in the middle of its own activation (by Counter or by a salvo) with a move still to come, or is the last one its player has: the activation ends, the turn goes on, nobody is asked about a squadron that is gone. (Tasks 7, 11)
2. A bomber destroys the last enemy ship in the Squadron phase, or during a Squadron command with activations left: the game ends at once with the right score and no further question. (Tasks 7, 8)
3. A base placed exactly touching a ship or squadron, sent by a browser, saved as JSON and loaded again, is still legal, so a replay or a restarted server never fails on a rounding error. (Tasks 4, 15)
4. One player has no squadrons, or fewer than the other: the Squadron phase never waits for them, and the other player's turns run on. (Task 5)
5. A spot arrives twice, or after the position changed (double tap, slow line, the timer moving first): exactly one is applied and the other is refused with a sentence. (Task 15)

## New files at a glance

| File | Holds |
|---|---|
| `armada/data/squadrons.py`, `squadron_cards/`, `squadron_keywords.toml`, `squadron_spots.toml` | cards, keyword names and help, suggestion settings |
| `armada/rules/spots.py` | whether a spot is legal and why not; suggested spots |
| `armada/rules/engagement.py` | who engages whom, who is held |
| `armada/rules/keywords.py` | gathering keywords, their values and grants, their blocks |
| `armada/rules/flow/attack_targets.py` | targets and dice of every pairing (moved out of `flow/attack.py`) |
| `armada/rules/flow/squadron_{activation,attack,command,overlap}.py` | one activation; a squadron's attack; the command; ships moving over squadrons |
| `amg-1.6.0/{squadrons,squadron_attacks,squadron_damage_cards}.toml` | the feature's rules and data |
| `armada/bots/squadron_habits.py` | the rules of thumb |
| `armada/view/spots.py` | what a spot would mean, for the page |
| `web/src/components/{SquadronToken,SquadronMove,SquadronPanel}.svelte` | drawing, moving, listing |

---

### Task 1: Ground to stand on

**Files:**
- Create: `tests/engine/ship_only_games.py`, `tests/engine/test_ship_only_games.py`, `tests/engine/data/ship_only_games/*.json.gz`
- Modify: `armada/rulesets/loader.py`
- Test: `tests/rulesets/test_loader.py`, `tests/rulesets/test_features.py`

**Interfaces:**
- Consumes from the merged builds; if a name differs, write the real one in the rulings file and use it: `PlannerSeat`, `PlannerConfig`, `hard_seat`, `medium_seat`; `Seat.names`, `game_scene(..., names=)`, `inaction(game, decision, timeout_dial)`, `GameRoom.turn`, `GameRoom.time_out`, `damage_cards(ruleset)`.
- Produces: `ship_only_games.py`: `CASES` (name, scenario, seat names, seed) and `play(case) -> list` (every answer in order). Cases: random, habit, beginner, medium and hard mirrors on `core_learn`; the same on two match-ups of the `mixed` set; every feature on; wall-clock caps off (profiles copied to a temporary file without `time_cap_s`). Beginner on `mixed` is marked `slow`.
- Produces: feature key `rules_with = { <feature> = [files] }`: rules files loaded only when the owning feature and the named feature are both on. An unknown feature name or a missing file is a `RulesetError` naming both.

- [ ] **Step 1:** Confirm both merges (`git log origin/main`), branch from main, run `.venv/bin/pytest -q` once: green. Stop and report if either merge is missing.
- [ ] **Step 2:** Write the cases, store each case's answers and its record from unchanged main, and the test: `play(case)` equals the stored answers, and `replay` of the stored record reaches the stored end (scores, round, each ship's pose, shields, damage and tokens). Run: PASS. Commit this alone, first.
- [ ] **Step 3:** Failing loader tests on a scratch ruleset: the extra file is loaded with both on, not with either off; the file order is fixed; the content hash of every existing ruleset under every combination of today's switches equals the one on main (store the hashes in the test; from Task 3 on it is asked for with `squadrons` off).
- [ ] **Step 4:** Implement, green, commit.

### Task 2: Cards, base size, record hash

**Files:**
- Create: `armada/data/squadrons.py`, `armada/data/squadron_cards/{galactic-empire,rebel-alliance,galactic-republic,separatist-alliance}/*.json` (43), `armada/data/squadron_keywords.toml`, `docs/reference/squadron-card-check.md`
- Modify: `armada/data/measurements.toml` (`[squadron_base] diameter_mm = 34.6`, `confirmed = false`, a comment on where it comes from), `armada/engine/records.py`, `pyproject.toml` (package data)
- Test: `tests/data/test_squadrons.py`, `tests/engine/test_records_data.py`

**Interfaces:**
- Produces: `SquadronCard` (frozen): `squadron_id, name, faction, type: str; unique, irregular: bool; speed, hull: int; anti_squadron, battery: tuple[int, int, int]; defense_tokens: tuple[str, ...]; keywords: tuple[tuple[str, int], ...]; points: int; text: str`, keywords sorted by name. `load_squadron_card(squadron_id)`, `squadron_ids() -> list[str]`.
- Produces: `Keyword(name, title, numbered: bool, help: str, works: bool)` and `squadron_keywords() -> Mapping[str, Keyword]` from the TOML. Names: `adept, ai_battery, ai_anti_squadron, assault, bomber, cloak, counter, dodge, escort, grit, heavy, intel, relay, rogue, screen, snipe, strategic, swarm`. Only `strategic` has `works = false`; its help says it does nothing until there are objectives.
- Card ids: the vendored file's name where `vendor/.../squadron-card` has the card; otherwise `arc-170-starfighter-squadron`, `btl-b-y-wing-squadron`, `delta-7-aethersprite-squadron`, `v-19-torrent-squadron`, `belbullab-22-starfighter-squadron`, `droid-tri-fighter-squadron`, `hyena-class-droid-bomber-squadron`, `vulture-class-droid-fighter-squadron`, `wat-tambor`.
- `type` (33, also the drawing's name): `tie-fighter, tie-interceptor, tie-bomber, tie-advanced, tie-defender, tie-phantom, aggressor, firespray-31, jumpmaster-5000, lambda-shuttle, mandalorian-gauntlet, vt-49-decimator, yv-666; a-wing, b-wing, e-wing, x-wing, y-wing, z-95, hwk-290, lancer, scurrg-h-6, vcx-100, yt-1300, yt-2400; arc-170, btl-b-y-wing, delta-7, v-19-torrent; belbullab-22, droid-tri-fighter, hyena-bomber, vulture`.
- Produces: `ship_data_hash(card_ids, squadron_ids=())`. With no squadron ids it hashes `[squadron_base]` as it was (38.0; a constant `SHIP_ONLY_SQUADRON_BASE` beside `UNHASHED_CARD_FIELDS`, with the reason); with some it adds `"squadrons": [...]` and hashes the file as it is.

- [ ] **Step 1: Failing tests.** 43 ids, 17/17/4/5 by faction; every type above is used and no other; an unknown keyword, a number on an unnumbered keyword, a token other than brace, evade or scatter, and non-empty `text` are each a `ValueError` naming the file. Pinned cards: `tie-fighter-squadron` = speed 4, hull 3, anti-squadron (0, 3, 0), battery (0, 1, 0), swarm, 8 points; `x-wing-squadron` = 3, 5, (0, 4, 0), (1, 0, 0), bomber and escort, 13; `corran-horn` has two brace tokens. Pinned points (section 5): Phantom 14, Lambda 15, VCX-100 15, Delta-7 17, Belbullab 15, Aggressor 15, Gauntlet 18, E-wing 14, Lancer 14, VT-49 22; `tie-phantom-squadron` has no dodge.
- [ ] **Step 2: Failing hash tests:** the hash for ships only equals the value computed on main (a literal in the test), also with 34.6 in the file; a squadron's changed points or a changed base size changes the hash of a game with squadrons.
- [ ] **Step 3:** Write the cards from Flagship's `squadronFactory.ts` (MIT) and check **every** card against its picture `images/squadcard_*.png` in the Vassal module (address in the more-ships design; unpack it outside the repository). Follow section 5's rule on stamped pictures. The check document has one row per card: sources read, what differed, what was taken. A card that cannot be read is left out and reported.
- [ ] **Step 4:** Green, `git ls-files | grep -iE 'squadcard|vmod'` is empty, commit.

### Task 3: Squadrons in the state, the observation, scenarios and records

**Files:**
- Create: `armada/rulesets/builtin/amg-1.6.0/squadron_attacks.toml` (for now `[squadrons] per_turn = 2`)
- Modify: `armada/engine/{state,observation,setup,game,records}.py`, `armada/scenarios/scenario.py`, `armada/rules/conditions.py`, `armada/rulesets/data.py`, `amg-1.6.0/ruleset.toml`, callers of `card_ids()` (`armada/web/{room,replay,stats}.py`, `armada/display/session.py`)
- Test: `tests/engine/test_state.py`, `test_observation.py`, `test_records_features.py`, `tests/scenarios/test_scenario.py`, `test_scenario_text.py`

**Interfaces:**
- Produces: `SquadronState` (slots dataclass): `uid, owner, card_id, centre: tuple[float, float], hull: int, tokens, activated=False, destroyed=False` (tokens as in `ShipState`); `clone()`, `placed(m) -> PlacedSquadron` (cached like a ship's). `GameState.squadrons: list[SquadronState]`; uids continue after the last ship's, player 0's first. `ShipState.raid_tokens: list[str]`.
- Produces: `SquadronView` with the same fields and `Observation.squadrons: tuple[SquadronView, ...]`; `ShipView.raid_tokens`. All public.
- Produces: `SquadronPlacement(card_id, x, y)`, `Scenario.squadrons: tuple[tuple[SquadronPlacement, ...], tuple[SquadronPlacement, ...]] = ((), ())`, `Scenario.squadron_ids()`; the TOML fleet key `squadrons = [{ card, x, y }]`, written only when there are some. `EngineContext.squadron_cards`; `build_context(compiled, card_ids, play_area, squadron_ids=())`.
- Produces: `_squadron(g, uid)`, `_unit(g, uid)`, `is_squadron(g, uid)` in `conditions.py`. `_ship` still refuses a squadron's uid.
- Produces: `GameRules.squadrons_per_turn: int`, 0 when no data file sets it (the ruleset has no squadrons). Feature table as in section 7.3, for now with only `title`, `description`, `default` and `data`.
- `new_game` with squadrons under `squadrons_per_turn == 0` raises `ValueError` ("this game's rules have no squadrons ..."). It also refuses squadrons that overlap a ship or squadron or are not wholly on the table, naming the card.

- [ ] **Step 1: Failing tests:** clone independence; `observe(determinize(obs)) == obs` with squadrons on both sides; both players see equal `squadrons`; a scenario with squadrons round-trips through text with exact floats, and one without has no `squadrons` key; the two refusals; a record of a game with squadrons replays; a record from main without them replays with the switch on and off.
- [ ] **Step 2:** Implement, green, commit.

### Task 4: Open decisions and spots

**Files:**
- Create: `armada/rules/spots.py`, `armada/data/squadron_spots.toml`, `tests/rules/test_spots.py`
- Modify: `armada/engine/{steps,game}.py`, `armada/rules/registry.py` (`SQUADRON_OPTION = "squadron"`, `SPOT_OPTION = "spot"`), `armada/web/room.py` (`_settle` never answers an open decision), `armada/seats/runner.py` if it checks payloads; geometry helpers that prove hot may go in `armada/geometry/overlap.py` (compiled; add them to the build-type tests)
- Test: `tests/engine/test_loop.py`, `tests/web/test_room.py`

**Interfaces:**
- Produces: `Decision.open: bool = False`. For an open decision `Game.apply` accepts an unlisted payload that the pending step's `validate(g, ctx, payload)` accepts; `validate` raises `ValueError(reason)` before anything changes. `Game.current()` never answers one by itself, one option or not. A closed decision behaves as before.
- Produces in `spots.py`: `Spot = tuple[float, float]`; `spot_payload(point) -> ("spot", x, y)`; `spot_of(payload) -> Spot` (`ValueError("not_a_spot")` unless exactly two finite floats; ints and bools refused); reasons `off_table, too_far, overlaps_ship, overlaps_squadron, not_touching, leaves_no_room`;
  - `why_not(g, ctx, uid, point, reach_mm) -> str | None`, `suggested_moves(g, ctx, uid, reach_mm) -> tuple[Spot, ...]`;
  - `why_not_placed(g, ctx, uid, ship_uid, point, waiting) -> str | None`, `suggested_placements(g, ctx, uid, ship_uid, waiting) -> tuple[Spot, ...]`; `waiting` are the overlapped squadrons still to place, which are off the table for every check.
- `squadron_spots.toml` (typed loader in `armada/data/squadrons.py`): `max_spots = 24`, `ring_directions = 8`, `contact_gap_mm`, `search_angles_deg` (angles tried around a target when the straight line to it is blocked, nearest first), `placement_step_mm`. First values are the builder's, each with a comment.
- The order of `suggested_moves` is section 7.2's, "stay" always first. Every comparison allows `epsilon_mm`; suggestions leave `contact_gap_mm` so they pass without it.
- Room left (`leaves_no_room`): the path of a base's centre around the ship is its outline grown by one radius; the stretches not blocked by other bases or the table edge are filled greedily. A spot touching the ship is refused when `1 + fits(after) < min(squadrons still to place including this one, fits(before))`. When nothing fits, `not_touching` accepts a spot touching a squadron that touches the ship.

- [ ] **Step 1: Failing engine tests** with a toy open step: listed, legal unlisted and illegal payloads; an open decision with one option is asked; after an illegal payload the state is unchanged; a record with a free spot replays from JSON to the same state.
- [ ] **Step 2: Failing spot tests:** one position per reason; reach at speeds 1, 3 and 5 equals the end of that distance band; a base exactly touching a ship side, a ship corner and a squadron is legal, and still legal after `json.loads(json.dumps(...))` (Review Focus 3); suggestions: "stay" first, no duplicates, at most `max_spots`, one that engages each reachable enemy, one at distance 1 of a reachable enemy hull zone, all passing `why_not`; five squadrons under a small ship near the table edge all get placed, and a greedy spot that would shut one out is refused; the same suggestions on a determinized copy. Property test, 300 random positions: `why_not` agrees with an independent check written in the test with plain distances.
- [ ] **Step 3:** Implement, green, commit.

### Task 5: Engagement, activation, movement, the Squadron phase

**Files:**
- Create: `armada/rules/engagement.py`, `armada/rules/flow/squadron_activation.py`, `tests/rules/test_engagement.py`, `tests/rules/flow/test_squadron_phase.py`, `docs/superpowers/notes/2026-12-26-squadrons-measurements.md`
- Modify: `armada/rules/flow/{squadron_phase,status_phase}.py`, `amg-1.6.0/ruleset.toml` (`flow_replace`), `armada/data/performance.toml` (`[cache] engagement_entries`)
- Test: also `tests/engine/test_random_games.py`

**Interfaces:**
- Produces: `engaged_with(g, ctx, uid) -> tuple[int, ...]` (enemy squadrons within distance 1 whose centre line is not obstructed, by uid; cached; `clear_engagement_cache()`), `held(g, ctx, uid) -> bool` (for now: engaged with anyone; Task 10 adds the exceptions).
- Produces: `ActivateSquadron(squadron, by_command: bool, done: tuple[str, ...] = ())`, `MoveSquadron(squadron, distance: int | None = None)` (None: its speed); decisions `activate_squadron`, `squadron_action` (payloads `("move",)`, `("attack",)`, `DONE`), open `squadron_move`. While a squadron activates, `g.bindings[ACTIVE_SQUADRON] = (uid, by_command)`.
- Produces: `squadron_phase.standard`: `SquadronTurn(player, asked)`; `activate_squadron`'s context is `(("activation", n), ("of", m))`, n from 1. Moment `squadron_phase.end` (binds nothing), opened after the last turn.
- A squadron is marked activated when its activation ends, whatever it did. If it is destroyed or the game is over, `ActivateSquadron` ends without asking.
- Events: `squadron_activated {squadron, by_command}`, `squadron_moved {squadron, from, to}` (also for staying).

- [ ] **Step 1: Failing tests.** Engagement: distance 1 exactly at the band's end counts; just beyond does not; an obstacle or a ship between the centres prevents it; ships and friends never engage. Phase: with 3 against 5 squadrons the order of activations is A2 B2 A1 B2 B1 (A the first player); a side with none is never asked, and with none on either side nobody is (Review Focus 4); in the phase an activation offers move *or* attack, not both; a held squadron is not offered move; one that stays counts as having moved; status phase clears `activated` and readies tokens. Random whole games with squadrons (moves only): bases never overlap, all on the table, each activated at most once a round, the record replays, `clone()` mid-move plays on the same.
- [ ] **Step 2:** Implement, green (Task 1's histories: the phase asks nothing without squadrons).
- [ ] **Step 3: First speed measurement**, compiled geometry, one core, 8 squadrons a side: `suggested_moves` and `engaged_with` per call; written in the notes. If a call of `suggested_moves` averages above 3 ms, profile and fix it now. Commit.

### Task 6: Ships attack squadrons

**Files:**
- Create: `armada/rules/flow/attack_targets.py` (moved from `flow/attack.py`: `Target`, `targets`, its cache, `salvo_dice`, dice helpers; the old names stay importable), `tests/rules/flow/test_attack_squadrons.py`
- Modify: `armada/rules/flow/{attack,damage}.py`, `armada/rules/{attack,blocks,checks,conditions,damage_cards}.py`, `armada/rules/flow/activation.py`, `armada/view/scene.py` (calls `pool_damage`), `armada/data/performance.toml` (`squadron_targets_entries`)

**Interfaces:**
- Produces: `SquadronTarget(defender, range, obstructed)` and `squadron_targets(g, ctx, ship, zone) -> tuple[SquadronTarget, ...]` with a cache of its own. The ship targets' cache key is unchanged.
- `attack_zone` offers a zone with a legal ship target (if `checks.may_attack_ship`) or squadron target. `attack_target` lists `("ship", uid)` first, then `("squadron", uid)`. After a squadron defended: step `MoreSquadronTargets(ship, zone, attacked)`, asking `attack_target` with the zone's other squadrons and `NO_MORE`; not after an attack that was cancelled for want of dice. Only attacks on ships count toward `SHIP_ATTACKS`; the zone counts once toward `attacks_per_activation`.
- `AttackState.attacking_zone` and `defending_zone` become `str | None`: None on a squadron's side.
- Produces: `counts_criticals(g, ctx, a) -> bool` (a ship attacking a ship; Bomber extends it in Task 10) and `pool_damage(g, ctx, a) -> int` (was `(ctx, a)`), the only place in the rules that turns dice into damage. The standard critical is offered only when `counts_criticals` holds.
- Produces in `flow/damage.py`: `damage_squadron(g, uid, amount) -> tuple[Step, ...]`; `CheckDestroyed`, `hold_destruction` and `ReleaseDestruction` take either kind. Events `squadron_damaged {squadron, amount, hull}`, `squadron_destroyed {squadron, owner, points}`. A destroyed squadron scores its points for the opponent; only ships keep a fleet alive.
- `_player`, `has_token`, `attacker_size` (false with a squadron on either side) and the steps that read an owner or tokens use `_unit`. The speed 0 rule on tokens is for ships only. The standing checks take a squadron, for which `standing_rules` yields nothing until Task 10.

- [ ] **Step 1: Failing tests:** a zone with only squadrons in arc is offered and rolls the anti-squadron dice usable at that range; hits count, crits do not, and no critical is offered; obstruction takes a die; two squadrons in one arc: both attacked one after the other in one of the ship's two attacks, `NO_MORE` ends it, the first cannot be chosen again; an attack cancelled for want of dice offers no further squadron; a dial's added die works against a squadron; brace, evade and scatter work for `corran-horn` and `wat-tambor`; hull to 0 destroys, scores and removes it from every later list; a ship that may make no more attacks on ships (Coolant Discharge) is still offered squadrons; a fleet whose ships are gone loses though squadrons remain.
- [ ] **Step 2:** Implement, green, commit.

### Task 7: Squadrons attack

**Files:**
- Create: `armada/rules/flow/squadron_attack.py`, `amg-1.6.0/squadron_damage_cards.toml`, `tests/rules/flow/test_squadron_attack.py`
- Modify: `armada/rules/flow/{attack,attack_targets,squadron_activation,activation}.py`, `armada/rules/{conditions,damage_cards}.py`, `armada/rulesets/data.py`, `squadron_attacks.toml`, `amg-1.6.0/ruleset.toml` (`rules_with = { damage_effects = ["squadron_damage_cards.toml"] }`), `docs/reference/rules-notes/`
- Test: `tests/rules/test_compile_validation.py`, `tests/rules/test_conditions.py`

**Interfaces:**
- Produces: `AttackKind(add_dice, distance: int | None = None, color: str | None = None, keyword: str | None = None)`: a kind with `keyword` rolls that keyword's value in dice of `color` instead of the armament. Data now: `[attack_kinds.squadron] add_dice = true, distance = 1`.
- Produces: `AttackChoice(kind, defender, zone: str | None, obstructed)`; `squadron_attack_choices(g, ctx, uid) -> tuple[AttackChoice, ...]`; the attack module's `begin(ship=None, squadron=None)`; `SquadronAttack(squadron)`: `attack_target` (squadrons and ships, a defender is offered once), then `defending_zone` for a ship. `squadron_action` offers attack when there is a choice.
- The state's `range` is `close`. An engaged squadron is offered squadrons only when it can attack one it is engaged with; it may also attack one at distance 1 that is not engaged because sight is obstructed.
- `SalvoAttack` against a squadron uses the ship's printed anti-squadron dice of all colors; `can_salvo` and the token's block follow.
- Conditions `attacker_is = "ship" | "squadron"`, `defender_is = ...`. `squadron_damage_cards.toml`: Damaged Munitions with `defender_is = "ship"` added; `[damage_card.point_defense_failure]`, its mirror for squadrons. Cards and commands on a ship are gathered only when the attacker is a ship.

- [ ] **Step 1: Failing tests:** all four rows of section 7.4's table with fixed dice; a squadron's crit against a ship does nothing yet; attack shields, then a damage card face down; Evade and Brace against a squadron as at close range; an engaged squadron is offered no ship; an obstructed enemy squadron at distance 1 may be attacked and does not stop an attack on a ship; a ship's salvo destroys the attacking squadron before its move and its activation ends (Review Focus 1); the last ship destroyed by a squadron ends the game at once (Review Focus 2); both damage cards on a ship attacking a ship and a squadron, with every combination of `squadrons` and `damage_effects`.
- [ ] **Step 2:** Implement. Random whole games with attacks: no exception, records replay, scores equal the points of what was destroyed. Green, commit.

### Task 8: The Squadron command

**Files:**
- Create: `amg-1.6.0/squadrons.toml`, `armada/rules/flow/squadron_command.py`, `tests/rules/flow/test_squadron_command.py`
- Modify: `amg-1.6.0/ruleset.toml` (`rules`), `armada/rules/blocks.py` (or a block registered from the new module)

**Interfaces:**
- `squadrons.toml` adds to the existing `[command.squadron]`, as Repair does: `dial = [{ gain_points = { pool = "squadron", amount = "squadron" } }]`, `token = [{ gain_points = { pool = "squadron", amount = 1 } }]`, `then = [{ activate_squadrons = {} }]`.
- Produces: block `activate_squadrons` (needs `ship`), pushing `SquadronCommand(ship)`: decision `command_squadron` (context `ship`, `left`) with `("squadron", uid)` options and `NO_MORE`, one point each, each chosen after the last is done; `ActivateSquadron(uid, by_command=True)` offers move and attack in either order.
- Produces: `in_command_range(g, ctx, ship_uid, uid) -> bool`: closest points of the two bases at close to medium range.
- Without squadrons the command is offered and resolved exactly as today, and asks nothing more.

- [ ] **Step 1: Failing tests:** dial, token, and both together (value + 1) in one resolution; out of range, activated and enemy squadrons are not offered; a squadron out of range after the previous one moved a blocker is judged when asked; move then attack, attack then move, only one, neither; an activated squadron is not offered in the Squadron phase; a command that destroys the last enemy ship ends the game with points left (Review Focus 2); `squadron` card stat changes by a damage card count.
- [ ] **Step 2:** Implement, green, commit.

### Task 9: Ships moving over squadrons; the station

**Files:**
- Create: `armada/rules/flow/squadron_overlap.py`, `tests/rules/flow/test_squadron_overlap.py`
- Modify: `armada/rules/flow/{maneuver,squadron_activation}.py`, `squadrons.toml`, `armada/view/moves.py`, the notes file
- Test: `tests/view/`, `tests/display/test_moves.py`

**Interfaces:**
- Produces: `PlaceOverlapped(ship, waiting: tuple[int, ...])`, after the final pose and any ship overlap damage, before `maneuver.executed` opens and before obstacles; not pushed when no squadron is overlapped. The player who is not moving the ship is asked `overlapped_squadron` (which next; not asked with one left), then open `place_squadron` (context `ship`, `squadron`). Nothing is placed when the ship was destroyed. Event `squadron_placed {squadron, ship, to}`.
- Produces: moment `squadron.overlaps_obstacle` (binds `owner`, `squadron`, `obstacle`), opened after `MoveSquadron`; entry kind `squadron_obstacle`, named by the obstacle's kind; `[squadron_obstacle.station]`, optional, block `recover_hull = { by = 1 }`, offered only below the card's hull. Event `squadron_recovered`.
- `view/moves.py`: `_actual` and the preview answer these two decisions on their copy with the first option, then go on.

- [ ] **Step 1: Failing tests:** one, three and more squadrons than fit under a large ship; both owners' squadrons are placed by the opponent of the mover; a speed 0 ship over nothing asks nothing; ship overlap damage first, then placement, then the obstacle's effect; the station gives 1 hull, once per move, also for staying, never above the card; asteroids and debris do nothing to a squadron; a preview of a course over two squadrons and an asteroid field shows the obstacle's damage, and one off the table shows the ship lost.
- [ ] **Step 2:** Implement, green.
- [ ] **Step 3: Second speed measurement:** seconds per random game on the mixed fleets with 134 points of squadrons a side against the same fleets without; a ship-only `mixed` game against main (not slower beyond the benchmarks' tolerance). Notes, commit.

### Task 10: Keywords that need no new attack

**Files:**
- Create: `armada/rules/keywords.py`, `tests/rules/test_keywords.py`
- Modify: `armada/rules/{registry,compiler,entries,blocks,checks,conditions,engagement}.py`, `armada/rules/flow/{squadron_activation,squadron_command,attack,attack_targets}.py`, `squadrons.toml`
- Test: `tests/rules/test_compiler.py`, `test_registry.py`

**Interfaces:**
- Produces: `registry.entry_kind(name, extra: tuple[str, ...] = ())` and `registry.entry_bindings(kind)` (a function from the gathered object to the extra names' values). The compiler adds a kind's extra names to every one of its entries' contexts; `entries_for` binds them. `keyword` has `own` (a uid) and `x` (an int). Every existing entry compiles to what it did (compare with a snapshot taken before the change).
- Produces: `keyword_value(g, ctx, uid, name) -> int` (printed plus granted; 0 when it has none; the only place that adds them up) and `keywords_of(g, ctx, uid)`. The gatherer names the attacking and defending squadrons' keywords at attack moments, and every squadron's in play at `squadron_phase.end`.
- `add_dice.count` becomes a VALUE. New block `reroll_dice = { count = VALUE, who = NAME }`: decision `reroll_dice`, unlocked dice one at a time or `DONE`, no die twice, then all chosen are rolled together. Entries that use it are `optional = false`, so there is one question, not two.
- Standing rules gain two heads. `may`: `count_criticals` (Bomber), `move_and_attack_in_phase` (Rogue), `move_while_engaged` with `max` (Grit, 1), `guard_squadrons` (Escort), `relay_commands` with `count` and `distance` (Relay, `x` and 3). `grant` with `keyword`, `value`, `to` (`own` or `friends_at_distance_1`) and optional `max`: Intel gives `grit` to friends at distance 1, itself included (a squadron is friendly to itself); Screen gives `dodge` to itself, value the quantity `screening_squadrons` (other friendly squadrons without Screen engaged with the attacking squadron), `max = 3`. Heavy is `cannot = "hold_engaged"`. `checks.standing_rules(g, ctx, unit)` reads a squadron's keywords with `x` filled in; `checks.may(g, ctx, unit, name)` returns the rule or None.
- `held`: not when every squadron engaged with it is Heavy; not when it may move while engaged by that many squadrons or fewer; otherwise yes. It may attack ships when all it is engaged with are Heavy.
- Produces: `friends_at_distance_1(g, ctx, uid) -> tuple[int, ...]` (itself included), which the grant uses and the second batch's aces will.
- Conditions: `own_is = "attacker" | "defender"`, `defender_engaged_elsewhere`, `own_activated_by_command`.
- `squadron_command`: `in_command_range`, or through a friendly squadron in command range that may relay and has relays left this command, at distance 1 to 3 of it (the one with the most left is used).
- Entries: `swarm`, `adept`, `dodge` (`attack.spend_defense_tokens`, against a squadron's attack), `ai_battery`, `ai_anti_squadron` (color chosen from the pool), `bomber`, `escort`, `grit`, `heavy`, `intel`, `relay`, `rogue`, `screen`, `strategic` (no steps).

- [ ] **Step 1: Failing tests.** The compiler snapshot. For each keyword one position where it applies and one where it does not. The rules' own cases: Grit with one Heavy and one other: held; Grit with two Heavy: free; Escort on the defender's side stops attacks on others at distance 1 but not on another Escort; an obstructed Escort does not guard; Swarm with the defender engaged only with the attacker: not offered; AI in the Squadron phase: not offered; Screen with 5 friends gives 3, and adds to a printed Dodge; two Intel give one Grit's effect; Relay 2 brings two, not three; Bomber: a crit counts and the standard critical turns the first card face up, and Contain prevents that. Every keyword of `squadron_keywords()` with `works` has an entry, and no entry is without a keyword.
- [ ] **Step 2:** Implement, green, commit.

### Task 11: Counter, Snipe, Cloak, Assault and raid tokens

**Files:**
- Modify: `armada/rules/keywords.py`, `armada/rules/attack.py`, `armada/rules/flow/{attack,attack_targets,squadron_attack,activation,squadron_phase}.py`, `squadrons.toml`, `squadron_attacks.toml`
- Test: `tests/rules/test_keywords.py`, `tests/rules/flow/test_raid_tokens.py`, `tests/engine/test_random_games.py`

**Interfaces:**
- Data: `[attack_kinds.snipe] add_dice = true, distance = 2, color = "blue", keyword = "snipe"`; `[attack_kinds.counter] add_dice = true, color = "blue", keyword = "counter"`.
- Snipe adds `AttackChoice`s of kind `snipe` for squadrons at distance 2, not when an engaged Escort guards them.
- `[keyword.counter]`: `when = "attack.end"`, optional, for the defender of a squadron's attack of kind `squadron`; block `counter_attack` sets `AttackState.counter`, and `EndAttack` pushes `CounterAttack(own, attacker, obstructed)`. The destruction of a squadron attacked by a squadron is held until after that. An attack cancelled before any die was rolled gives no Counter (ruling). No Counter against `snipe`, `counter` or a ship.
- `[keyword.cloak]`: `when = "squadron_phase.end"`, `optional = false`, block `move_squadron = { distance = 1 }`, which moves an engaged squadron too.
- `[keyword.assault]`: at `attack.resolve_attack_effects` against a ship, optional; block `spend_die_for_raid = {}`: choose an unspent die with a hit, then a command (decision `raid_command`, only types the ship has no token of). Event `raid_token_gained {ship, command}`.
- Raid tokens: a command with its raid token is not gathered. On revealing a dial with raid tokens, decision `clear_raid_tokens`: `("dial",)` discards the dial and all of them, `("token", command)` discards that command token and its raid token (asked again while one is possible), `DONE`. Event `raid_tokens_cleared {ship, commands}`.

- [ ] **Step 1: Failing tests:** Counter by a destroyed squadron still rolls, then the squadron is destroyed; Counter destroys the attacker, whose activation ends (Review Focus 1); two squadrons destroying each other both score; Counter may use Swarm; Counter declined; Snipe at distance 2 gets no Counter, and at distance 1 it is a normal attack; an engaged sniper may shoot at distance 2, but not past an engaged Escort; two Phantoms cloak, one engaged; Assault with no hit is not offered; the ship then cannot use that command by dial or token, clears it either way, and can use the command in the same activation after clearing it with a token (the Rules Reference's answer); a flotilla can get one. Random games over all 43 cards, both rulesets, every combination of `squadrons`, `damage_effects`, `salvo_token`: no exception, replays exact, section 11's properties hold.
- [ ] **Step 2:** Implement, green, commit.

### Task 12: Bots play squadrons

**Files:**
- Create: `armada/bots/squadron_habits.py`, `tests/bots/test_squadron_habits.py`
- Modify: `armada/bots/{habits,profiles,evaluate,ismcts,planner,seats}.py`, `armada/data/bots/{habits,beginner,hard,medium}.toml`, `styles/*.toml`
- Test: `tests/bots/{test_habits,test_evaluate,test_ismcts,test_planner,test_profiles}.py`

**Interfaces:**
- Produces: `[squadrons]` in `habits.toml` (exact keys, each with a comment): `dial_min_ready`, `return_fire_weight`, `hold_bomber_bonus`, `shield_friend_bonus`, `finish_bonus`, `playout_spots = 4`. `HabitConfig` holds them as `squadrons_*`, as `table_safety_*` does.
- Produces: `spot_score(game, uid, point, cfg) -> float`, `best_attack_value(game, uid, at=None) -> float` (expected damage times the target's points per hull), and rules for every new kind: `activate_squadron, command_squadron, squadron_action, squadron_move, overlapped_squadron, place_squadron, reroll_dice, clear_raid_tokens, raid_command`. The existing rules for `set_dial`, `use_command`, `attack_zone`, `attack_target`, `use_effect` and dice hand over to the new ones only when an option or a side of the attack is a squadron (section 10); otherwise not a line of them runs differently, random draws included.
- `EVALUATOR_WEIGHTS["material"]` gains `squadron_damage` and `squadron_threat`; every profile file gets both. `threat` counts a squadron's expected damage against its best target within its move and distance 1.
- `SearchConfig.habit_for_squadrons: bool` (in every search profile, `true`): a kind that is otherwise searched is answered by habit when the acting unit is a squadron or every option is one. The new kinds join `habit_only`.
- Search and planner playouts also stop at a pending `activate_squadron` and rate the position there. Inside a playout `squadron_move` scores only the first `playout_spots` suggestions that are not "stay", and "stay".

- [ ] **Step 1: Failing tests:** a bomber in reach of a damaged ship moves to it and attacks; a fighter engages an enemy bomber rather than fly past it; an engaged squadron with a target attacks before others move; a held squadron attacks; no squadron stops where the return fire is worth more than its attack, all else equal; the Squadron dial is set with `dial_min_ready` squadrons in range with work and not with none; rerolls take only dice below their color's average; raid tokens are cleared when the dial's command is the blocked one; every decision kind of the ruleset has a rule; the evaluator's value without squadrons is equal to the last bit; a search playout never answers an `activate_squadron`; same seed, same game.
- [ ] **Step 2:** Implement, green, commit.

### Task 13: The mixed set with squadrons, and the gates

**Files:**
- Modify: `armada/data/bots/benchmarks.toml` (`[[sets.squadrons]]`), `armada/bots/{benchmarks,arena}.py`, `armada/scenarios/random_scenario.py`, `armada/seats/seats.toml`, `armada/web/web.toml` (a label), `tests/bots/data/strength.toml`, `tests/bots/{test_strength,test_bot_benchmarks,test_arena_benchmarks}.py`, `armada/data/benchmark_targets.toml`, the notes file

**Interfaces:**
- Produces: recipe key `squadrons = [[...], [...]]` and `random_squadron_placements(card_ids, player, play_area, rng, m, ships, taken)` (distance 1 to 2 of a friendly ship). `[[sets.squadrons]]`: 8 match-ups of 380 to 400 points with 100 to 134 of them squadrons, every faction four times, all 43 cards used. The set `mixed` is untouched.
- Produces: seat `habit_random_squadrons` (the habit bot, squadron decisions at random), registered and labelled, not in `bots_offered`. The arena also reports squadrons lost and any base off the table or overlapping.

- [ ] **Step 1:** The set, the seat, tests that both are well formed. Commit.
- [ ] **Step 2: Gate 1:** `habit` against `habit_random_squadrons` on the set, both sides: ahead by more than twice the standard error. If not, at most three rounds of tuning `[squadrons]`; if still not, stop and report with the table.
- [ ] **Step 3: Tune** the two evaluator weights for the beginner and for hard (a small grid each, paired margins against `habit`), recorded in the TOML comments.
- [ ] **Step 4: Gate 2, speed** (section 10; compiled, one core, the set against ship-only `mixed` on the same machine): a habit answer about squadrons under 10 ms on average; a searched beginner decision at most twice as long; hard within `[hard_speed]` and trying at least 9 in 10 of the courses it tries with no cap; ship-only games within the benchmarks' tolerance. If missed, in this order: profile; lower `playout_spots`; let playouts decline Squadron commands; then stop and report.
- [ ] **Step 5:** Pin checks in `strength.toml` (marker `mixed`): gate 1's margin, 0 ships off the table for all levels, 0 squadrons off or overlapping, the ladder on this set (reported in the notes; not a gate). Run `-m slow tests/bots`, `-m mixed`, `-m styles` once each: ship-only numbers must not move. Notes in plain words, commit.

### Task 14: Website server: cards, fleets, setup

**Files:**
- Modify: `armada/web/{fleets,setup_stage,lobby,hub,config,app,store}.py`, `armada/web/{fleet_rules,web}.toml`, fixtures and `web/src/lib/types.ts`
- Test: `tests/web/test_{fleets,setup_stage,lobby,hub,config,app,store,fixtures}.py`

**Interfaces:**
- Produces: `SquadronInfo` beside `CardInfo` (`kind = "squadron"`): id, name, faction, type, unique, irregular, speed, hull, anti_squadron, battery, defense_tokens, keywords as `[{name, title, value | null, help, works}]`, points. `catalog()` holds both kinds; the client picks by kind and by the game's switch.
- `fleet_rules.toml` `[default]`: `squadron_share = [1, 3]`, `points_per_ace = 100`, `unique_squadrons = true`, `bot_squadron_share = 0.25`, `[default.bot_squadrons]` a list of card ids per faction. `FleetRules` gains them; `squadron_points(points_limit, rules) -> int` rounds up (400: 134; 180: 60).
- `Seat.squadrons: tuple[str, ...] = ()`, separate from `fleet`, so the ships' names and uids stay as they are; stored; absent reads as none. Client message `fleet` gains optional `squadrons`. `check_fleet(card_ids, faction, points_limit, rules, squadrons=()) -> list[str]`; limits `fleet_max_cards` (ships) and new `fleet_max_squadrons = 50` (the most that fit in the largest limit's share).
- Fleet problems, each a sentence with the numbers: over the total; over the squadrons' share; a unique name twice; two unique squadrons of one irregular type; more unique squadrons with defense tokens than one per `points_per_ace`; another faction's card; squadrons in a game whose switch is off.
- `auto_fleet(faction, points_limit, rules, squadrons=False)` leaves `bot_squadron_share`; `auto_squadrons(faction, points_limit, points_left, rules) -> tuple[str, ...]` cycles through the faction's list and always passes `check_fleet`.
- `SetupState` gains `squadrons`, `placed_squadrons`, `turn: int | None`, `turn_squadrons: int` (placed so far in this turn); a stored setup without them reads as today. `place_squadron(state, player, card_id, x, y)`; `auto_place` finishes a begun pair, else places the next ship, else two squadrons (or the last one), near ships with a squadron value first. Message `place_squadron {card, x, y}`. JSON gains `squadrons` (placed), `unplaced_squadrons`, `may_place` (which of `"ship"`, `"squadron"` the player to place may put down now), `squadron_reach_mm`, `squadron_radius_mm`.
- Refusals (constants beside the ships'): not your turn; that card is not waiting; outside the setup area; not within distance 1 to 2 of one of your ships; overlapping something (obstacles included); your last squadron waits until your ships are placed; finish this pair first.

- [ ] **Step 1: Failing tests:** each problem and refusal; exact shares at 180, 400 and 1000 points; every faction's bot fleet at 180, 400 and 1000 is legal, with squadrons when the switch is on and none when off; setup sequences written out turn by turn, such as A (first) with 1 ship and 4 squadrons against B with 3 ships and 1: A ship, B ship, A two squadrons, B ship, A two squadrons, B ship, B its one squadron; also no squadrons against 5, and 2 ships and 3 squadrons against 2 and 2; no squadron before a ship of one's own is on the table; a turn is one ship or two squadrons and cannot mix; a save in the middle of a pair reloads; a lobby and a setup stored before this build load; switching the feature off with squadrons in a fleet blocks ready with the sentence, and a rematch keeps the fleet; hostile values (NaN, strings, booleans, huge numbers, unknown cards) are refused without a change; a ship-only setup sends the same turns as before.
- [ ] **Step 2:** Implement, fixtures, green, commit.

### Task 15: Website server: playing with squadrons

**Files:**
- Create: `armada/view/spots.py`, `tests/view/test_spots.py`
- Modify: `armada/view/{scene,options,log}.py`, `armada/web/{room,hub,replay,stats,inaction,damage_text}.py`, `armada/web/web.toml` (comment on `timeout_dial`), fixtures and `types.ts`
- Test: `tests/view/`, `tests/web/test_{room,room_leaks,hub,replay_route,stats,inaction,damage_text}.py`

**Interfaces:**
- Produces: scene `squadrons: [{uid, owner, card_id, type, name, number, title, centre, radius, hull, max_hull, tokens, activated, destroyed, engaged: [uid]}]`; ships gain `raid_tokens`; the attack's zones may be null; `pending` gains `open` and, for a move or placement, `spot: {squadron, reach_mm | null, ship | null}`. Option tags `squadron` and `spot` in `options.py`. Numbers come from the helper ships use; squadrons have no given names.
- Produces: `preview_spot(game, x, y) -> {legal, reason: str | null, engages: [uid], attacks: [uid]}`; `GameRoom.answer_spot(player, x, y, expected_answers)`, `GameRoom.preview_spot(player, x, y)`; messages `spot {x, y, answered}` and `preview_spot {x, y}`, whose reply names the point asked about. `SPOT_REFUSALS`: one sentence per reason of Task 4.
- Log kinds and lines for every event of Tasks 5 to 11; attack lines name squadrons and call Counter, Snipe and salvo by name.
- Replay steps gain `spot: [x, y] | null`, set when the answer is not a listed option (then `answer` is null).
- `summary`: damage taken counts a squadron's hull; dice statistics use `pool_damage`'s rule; per side `squadrons_lost` and `points_from_squadrons`.
- Move timer (section 4's table): `inaction` answers each squadron kind as listed; `GameRoom.turn` also changes when `activate_squadron` is asked with `activation` 1. `timeout_dial` stays `squadron`; the comments in `web.toml` and `inaction.py` that say the command does nothing now say why it is still right (a dial does nothing until its owner uses the command, and a timeout answers that "not now").
- `damage_cards(...)`: `switch` becomes `switches: list[str]` (every feature whose being off removes the entry), so Point-Defense Failure works with squadrons on and says which switch is off otherwise.

- [ ] **Step 1: Failing tests:** both players' scenes with squadrons hold nothing hidden (`test_room_leaks`); a free spot is played, saved, reloaded by a new store and replayed for both seats with its line and `spot` (Review Focus 3); the same `spot` message twice, one for an old `answered`, and one after a timeout: one applied, the others refused with a sentence, the state unchanged (Review Focus 5); hostile coordinates; `preview_spot` for each reason and for a spot that engages one and could attack a ship, changing nothing; a preview for a player who is not asked is refused; the summary of a game with squadrons adds up to the score; an old replay's JSON is unchanged but for the new null field. **Timer:** each row of section 4's table on a real decision; `time_out` in the Squadron phase activates the player's squadrons of that turn without moving or attacking, then stops at the next turn; `time_out` in the other player's maneuver places the overlapped squadrons and stops; a player whose dials were set by a timeout and who times out again never activates a squadron by command; the clocks refill once per Squadron phase turn; 200 random games with squadrons: `inaction`'s answer is always offered.
- [ ] **Step 2:** Implement, fixtures, green, commit.

### Task 16: Fleet and setup screens

**Files:**
- Modify: `web/src/screens/{Fleets,Setup,Lobby}.svelte`, `web/src/components/PlayArea.svelte`, `web/src/lib/{types,table,art,format,connection}.ts`, `web/src/config.ts`
- Create: `web/src/components/SquadronToken.svelte`, `web/src/components/SquadronCard.svelte`
- Test: the files' `*.test.ts`

**Interfaces:**
- Consumes: Task 14's messages. Produces: `CardInfo = ShipCardInfo | SquadronCardInfo` by `kind`; `squadronArtFor(card: { type: string })` (was by id); `SquadronToken` props `{ type, centre, radius, tone, hull, maxHull, activated, ghost, outside }`, the round sibling of `ShipToken`, falling back to the base with the type's initials when there is no drawing; `PlayArea` prop `squadrons` and `onsquadron(uid)`, drawn above ships and obstacles and below overlays, with a touch area no smaller than `config.ts`'s minimum; `SquadronCard`: speed, hull, dice, tokens, points and each keyword with its help.

- [ ] **Step 1: Failing tests.** Fleets: a Squadrons tab beside Ships, a stepper per card, the counter "Squadrons 96 of 134 points", problems shown in words, unique cards stop at one, only the own side's cards, no tab with the switch off. Setup: with both kinds allowed the player picks a ship or a tray squadron; after one of a pair the ship controls are off and the text says one more; a squadron ghost follows pointer, tap and arrow keys and is shown as outside, in words too, when it is too far or overlaps; auto-place still works.
- [ ] **Step 2:** Implement; `npm test`, `npm run check`; look at both screens at 1280 and 390 wide with Playwright (from fleet to a finished setup) and fix what overlaps or cannot be reached. Commit.

### Task 17: The table

**Files:**
- Create: `web/src/components/{SquadronMove,SquadronPanel}.svelte`
- Modify: `web/src/lib/{decisions,wording,types,connection}.ts`, `web/src/components/{PlayArea,ShipPanel,ShipTabs,BattleLog,DecisionPanel,TargetOutline,DamageCard}.svelte`, `web/src/screens/{Table,Replay,Summary}.svelte`
- Test: the files' `*.test.ts`

**Interfaces:**
- Consumes: Task 15's scene and messages, Task 16's token. Produces in `CONTROLS`: `activate_squadron`, `command_squadron`, `squadron_action`, `overlapped_squadron` (buttons, plus a click on the table), `squadron_move` and `place_squadron` (`SquadronMove`). Every other new kind uses the option list with wording of its own.
- `SquadronMove`: the reach as a circle, suggested spots as faint dots; drag, click or tap, or arrow keys (the step from `config.ts`) move a ghost; the page asks `preview_spot` at most as often as the maneuver tool asks `preview` and ignores answers about an older point; the ghost shows whom it would engage and what it could attack; a refused spot turns red, dotted, and says the reason; Confirm sends `spot`; Escape puts the ghost back; "Stay" is one press.
- `SquadronPanel`: squadrons by type with hull and activated marks, and the card of the chosen one. A ship's raid tokens show in its panel.

- [ ] **Step 1: Failing tests:** each control's answers; a drag, a tap and arrow keys each end in the same `spot` message; a late preview for an old point is dropped; Confirm is off while the spot is refused or unanswered; a double press sends one message; the command ship's range is drawn; log lines for every event; the replay draws a free spot; the summary's new figures; the round tracker marks the Squadron phase; Point-Defense Failure's popup; with no squadrons in the game nothing new is on the page.
- [ ] **Step 2:** Implement; play a game against the beginner in a browser at 1280 and 390 wide: look at a crowded engagement, an overlap placement and the panel. Commit.

### Task 18: Drawings

**Files:**
- Modify: `web/src/lib/art/squadrons.ts` (split by faction and re-exported if it passes about 800 lines)
- Test: `web/src/lib/art.test.ts`

**Interfaces:** `SQUADRON_ART` keyed by `type`, 31 new entries (all of Task 2's list but `tie-fighter` and `x-wing`), within `ART_BOX.squadron`, in the layers the two existing ones use. Original drawings, front up, readable at a base 20 pixels wide.

- [ ] **Step 1: Failing test:** every type in the catalog fixture has a drawing; every path point lies within the circle; hulls are closed and drawn clockwise, as for ships.
- [ ] **Step 2:** Draw them. Render all 33 on one page in all four side colours, large and at table size, look, and redo any that does not read as its craft or that looks like another. Commit.

### Task 19: The other displays, the documents, the whole thing

**Files:**
- Modify: `armada/display/` (scene, session `_check_offered`, page), `armada/seats/terminal.py`, `README.md`, `docs/reference/rules-notes/squadrons.md` (new: rulings), the notes file, the spec's status line, `tests/web_e2e/{flows,test_vs_bot,test_two_players}.py`
- Test: `tests/display/`, `tests/seats/`

**Interfaces:** the terminal lists squadrons with hull and state and takes `x y` for an open decision, saying the reason when refused; the display draws them and offers suggested spots.

- [ ] **Step 1: Failing tests** for both, then implement.
- [ ] **Step 2: Browser games** (`-m e2e tests/web_e2e --trace off`): one against a bot from fleet to summary with a free drag, a Squadron command, a Squadron phase and the replay, at desktop and phone width; one of two people with a 30 second timer where a Squadron phase turn runs out.
- [ ] **Step 3: Everything once:** `.venv/bin/pytest -q`, `-m parity` (after `build_fast`), enforced benchmarks, `npm test`, `npm run check`, build. `-m mixed` again only if bot files changed since Task 13.
- [ ] **Step 4:** README: what squadrons do, the switch, how to add a squadron (card file, drawing, and a rules entry for an ace), the new settings. Rules note: every ruling, with its Rules Reference section. Owner's notes in plain words: what was built, the measurements, known limits (section 12), what the second batch needs.
- [ ] **Step 5:** `git ls-files | grep -iE '\.(png|jpg|vmod)$'` lists nothing new, `git diff main --stat -- vendor/` is empty, the ship-only histories were not regenerated (`git log` on their folder shows Task 1 only). Open the pull request.
