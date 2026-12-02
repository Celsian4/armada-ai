# Game Display Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A local browser page, served by a small Python server, for watching, playing and stepping through Armada games, with hands-on ship movement and save/load at any point.

**Architecture:** `armada/display/` wraps the existing engine. A `Session` owns one game and its timeline of answers (rewind, branch, same dice until divergence). `scene` and `moves` turn positions into plain JSON (polygons in mm, computed with the geometry module). A standard-library HTTP server exposes a JSON API; a static HTML/JS page draws SVG and sends clicks. Seats come from a name → factory registry so bots plug in without display changes.

**Tech Stack:** Python 3.12 standard library (`http.server`, `json`, `tomllib`, `random`), existing `armada` packages, plain HTML/CSS/JS (no build step, no CDN). Tests: pytest; one optional Playwright smoke test.

**Spec:** `docs/superpowers/specs/2026-12-02-game-display-design.md` (approved by Carter 2026-12-02).

## Global Constraints

- No new runtime dependencies; server is standard library only. No external URLs in the page (works offline).
- No hardcoded numbers (Carter's rule): colours, line widths, ghost opacity, overlay defaults, playback speeds, snapshot spacing, port, preview limits, "view follows deciding human" live in `armada/display/display.toml`. Tests assert relative to config/engine values, not literals.
- Legality comes only from the engine's offered options; the display checks membership, never re-derives rules.
- Player views (0, 1) are built from `observe()` only; only the `"all"` view reads the true state.
- Geometry is computed in Python with `armada.geometry`; the page only draws received coordinates (SVG `clipPath` to the play area is allowed).
- Do not change `armada/seats/runner.py`, `play()` or the `Seat` protocol (agreed with the beginner-bot thread). Call `seat.begin_game(ctx, player)` after `new_game` when the seat has it.
- Coordinates: mm, world frame, y up, heading radians anticlockwise from +x (`Pose`). The page flips y.
- The session always runs games with `auto_single=False`.
- Run tests with `.venv/bin/pytest` (create the venv per README if missing). Each task's tests must pass along with the whole existing suite before commit.

## Review Focus

1. **Rewinding into the middle of a pending human decision, then answering differently** — timeline truncates, rng reseeds, no stale snapshot past the cursor survives. Test in Task 3 (`test_branch_drops_snapshots_after_cursor`).
2. **A record saved mid-game with a bot to move, loaded and continued** — loads with cursor at end, continuing asks the seat and new dice are reproducible. Test in Task 3 (`test_load_partial_then_continue_is_reproducible`).
3. **Player view while the opponent sets dials** — the pending `set_dial` decision's options and the opponent's dials never reach the JSON. Test in Task 4 (`test_hidden_decision_options_not_sent`).
4. **Course with the maximum clicks the chart allows at the highest speed, and one click beyond** — preview marks beyond-chart illegal with a reason, never raises. Test in Task 5 (`test_preview_beyond_chart_is_illegal_not_error`).
5. **Malformed API requests** (unknown route, bad option index, non-JSON body, view out of range) — HTTP 400/404 with `{"error": ...}`, server keeps running. Test in Task 6 (`test_bad_requests_return_errors`).

---

### Task 1: Records that can be unfinished and name their seats

**Files:**
- Modify: `armada/engine/records.py`
- Modify: `tests/engine/` — add `tests/engine/test_records_partial.py`

**Interfaces:**
- Produces: `GameRecord.result: GameResult | None` (None when unfinished); new field `GameRecord.seats: tuple[str, ...] | None = None` (after `ruleset_ref`); `make_record(game, compiled, scenario_name, seed, seats: Sequence[str] | None = None) -> GameRecord` (result None when `not game.is_over()`); `replay(record, scenario=None, ruleset=None, *, partial: bool = False) -> Game`.

- [ ] **Step 1: Write failing tests** in `tests/engine/test_records_partial.py`:
  - `test_unfinished_record_round_trips`: play `core_learn` with `RandomSeat`s for N answers (N = half of a full game's history length), `make_record(..., seats=("random","random"))` → `result is None`, `seats == ("random","random")`, `GameRecord.from_json(r.to_json()) == r`.
  - `test_replay_partial_returns_game_at_record_end`: `replay(r, partial=True).state.history == list(r.answers)` and the game is not over.
  - `test_replay_unfinished_without_partial_raises`: `pytest.raises(ValueError, match="ends before")`.
  - `test_old_json_without_seats_loads`: JSON produced by deleting the `"seats"` key from a finished record's JSON loads with `seats is None` and replays as before.
  - `test_finished_record_unchanged`: finished game → `result == game.result()`, `replay(r)` works with and without `partial=True`.
- [ ] **Step 2: Run** `.venv/bin/pytest tests/engine/test_records_partial.py -v` → FAIL.
- [ ] **Step 3: Implement.** JSON writes `"result": null` when unfinished and `"seats"` as a list or null; reading tolerates both keys missing. In `replay`, when answers run out: return the game if `partial` else raise as today.
- [ ] **Step 4: Run** the new tests and `.venv/bin/pytest` → all PASS.
- [ ] **Step 5: Commit** `feat(engine): records may be unfinished and name their seats`.

### Task 2: Seat registry

**Files:**
- Create: `armada/seats/registry.py`, `armada/seats/seats.toml`
- Modify: `armada/seats/random_seat.py` (add factory), `pyproject.toml` (package-data `"armada.seats" = ["*.toml"]`)
- Test: `tests/seats/test_registry.py`

**Interfaces:**
- Produces: `HUMAN = "human"`; `seat_names() -> list[str]` (table names plus `HUMAN`, table order, HUMAN first); `make_seat(name: str, seed: int, player: int) -> Seat | None` (None for HUMAN; `KeyError` naming known seats for unknown names); `load_seat_table(path: Path | None = None) -> dict[str, str]`. `seats.toml` format: `[seats]` table, `random = "armada.seats.random_seat:factory"`. Factories are called `factory(seed=seed, player=player)`.
- `armada.seats.random_seat.factory(seed: int, player: int) -> RandomSeat` returns `RandomSeat(seed * 2 + player)` (same seeding as `runner._seat`).

- [ ] **Step 1: Failing tests:** `test_names_include_human_and_random`; `test_make_random_matches_runner_seeding` (same first 20 choices as `RandomSeat(seed*2+player)` on a fixed decision); `test_human_is_none`; `test_unknown_name_raises_keyerror_listing_names`; `test_table_entry_must_be_module_colon_name` (a temp TOML with `"bad"` → `ValueError` naming the entry); `test_human_name_reserved_in_table` (table defining `human` → `ValueError`).
- [ ] **Step 2: Run** → FAIL.
- [ ] **Step 3: Implement** with `importlib.import_module` + `getattr`, imported lazily in `make_seat`.
- [ ] **Step 4: Run** → PASS (+ full suite).
- [ ] **Step 5: Commit** `feat(seats): seat registry by name`.

### Task 3: Display config and Session

**Files:**
- Create: `armada/display/__init__.py`, `armada/display/display.toml`, `armada/display/config.py`, `armada/display/session.py`
- Modify: `pyproject.toml` (package-data `"armada.display" = ["*.toml", "static/*"]`)
- Test: `tests/display/__init__.py`, `tests/display/test_session.py`

**Interfaces:**
- Consumes: Task 1 `make_record(..., seats=)`, `replay(..., partial=True)`; Task 2 `make_seat`, `HUMAN`.
- Produces:
  - `DisplayConfig` (frozen dataclass) from `load_display_config(path: Path | None = None) -> DisplayConfig`, fields: `port: int`, `snapshot_every: int`, `playback_speeds: tuple[float, ...]` (answers per second), `follow_deciding_human: bool`, `page: dict` (colours, widths, opacity, overlay defaults — passed through to the page untouched). Initial `display.toml` values: `port = 8765`, `snapshot_every = 25`, `playback_speeds = [1, 2, 5, 10, 30]`, `follow_deciding_human = true`, and a `[page]` table with player colours, obstacle/ghost/tool/trace colours, stroke widths, `ghost_opacity`, `overlays = { bases = true, zones = false, arcs = false, targeting = false }`.
  - `Session.new(ruleset: str, scenario: str, seed: int, seats: Sequence[str], config: DisplayConfig) -> Session`
  - `Session.from_record(record: GameRecord, config, seats: Sequence[str] | None = None, scenario: Scenario | None = None) -> Session` — cursor at the record's end; seats default to `record.seats` else `("human","human")`.
  - Properties: `game: Game` (the position at the cursor), `ctx`, `cursor: int`, `length: int` (timeline length), `seats: tuple[str, str]`, `seed`, `rounds: dict[int, int]` (round → first cursor index at that round), `course_log: dict[int, CourseEntry]`.
  - `CourseEntry(index: int, ship: int, start: Pose, clicks: tuple[int, ...], side: str | None)` frozen dataclass: the course answered at timeline index `index`.
  - `waiting_for_human() -> bool` — pending is a Decision with >1 option for a HUMAN seat and the cursor is at the timeline end.
  - `advance() -> bool` — one answer: if `cursor < length`, re-apply the recorded answer; else resolve a Chance (game rng), auto-apply a single-option Decision, or ask the bot seat via `seat.choose(game.observe(p), decision)`. Returns False (no change) when game over or waiting for a human.
  - `answer(payload: Hashable) -> None` — the pending decision must offer `payload` (else `ValueError`). If `cursor < length` and payload equals the recorded answer, behaves as `advance()`; otherwise truncates the timeline at the cursor, drops snapshots/rng states/course entries beyond it, increments `branch` and reseeds `game.state.rng` with `random.Random(f"{seed}:{branch}")`'s state, then applies.
  - `redecide() -> None` — at a Decision for a bot seat with `cursor < length`: asks the seat; applies via `answer()` (so an identical choice keeps the path).
  - `seek(n: int) -> None` — clamps to `[0, length]`; restores the latest snapshot ≤ n (`Game.clone()`; snapshot at 0 always exists), re-applies recorded answers to n, then sets the rng to the stored state at n when one exists; rebuilds all bot seats (`make_seat` + `begin_game`) whenever n < previous cursor.
  - `record() -> GameRecord` — the timeline up to `length` (not the cursor), with seats.
- Rules: snapshot after every `snapshot_every` applied answers on the live path; store `rng.getstate()` after each applied answer on the live path (`rng_states[i]` = state after answer i; index 0 = after setup). A loaded record has no stored rng states: the first new answer beyond its end counts as a divergence (reseed), so continued play is reproducible.

- [ ] **Step 1: Failing tests** (`core_learn`, `amg-1.6.0`, a `tiny` config with `snapshot_every=3`):
  - `test_random_vs_random_runs_to_end_and_matches_play`: advance until False; `record().answers == runner.play(...)`'s record answers for the same seed when seats are `random` (seeding matches Task 2).
  - `test_human_seat_waits`: seats `("human","random")` → `advance()` returns False at the first multi-option decision for player 0; `waiting_for_human()`.
  - `test_answer_rejects_unoffered_payload` → `ValueError`, state unchanged.
  - `test_seek_back_and_forward_matches_straight_replay`: for several n (0, 1, snapshot_every, length//2, length), `seek(n)` then compare `observe(game, 0)` and `game.state.rng.getstate()` to a fresh live run stopped at n.
  - `test_same_answers_after_rewind_keep_same_dice`: play to end, seek to k before a chance, `answer` the recorded payloads/advance → identical timeline.
  - `test_divergent_answer_reseeds_reproducibly`: two sessions doing the same rewind + same different answer + advance produce identical new timelines; differs from the original after the branch index.
  - `test_branch_drops_snapshots_after_cursor` (Review Focus 1).
  - `test_bots_rebuilt_on_rewind`: a counting fake seat registered via a temp seats table shows a fresh instance after `seek` backwards and `begin_game` called once per build with `(ctx, player)`.
  - `test_record_mid_game_round_trip`: `record()` at mid-game → `Session.from_record` → same `game` observation and cursor == length.
  - `test_load_partial_then_continue_is_reproducible` (Review Focus 2).
  - `test_rounds_index` : `rounds[1] == ` first index where `game.state.round == 1`.
  - `test_course_log_records_course_answers`: every timeline answer whose decision kind is `maneuver.COURSE` has a `CourseEntry` with the ship's pose before the move.
  - `test_config_loads_and_rejects_unknown_keys`.
- [ ] **Step 2: Run** `.venv/bin/pytest tests/display/test_session.py -v` → FAIL.
- [ ] **Step 3: Implement** `config.py` then `session.py`. The session needs the decision kind of each answered step: read it from the pending decision before applying.
- [ ] **Step 4: Run** → PASS (+ full suite).
- [ ] **Step 5: Commit** `feat(display): session with timeline, rewind and saves`.

### Task 4: Scene JSON

**Files:**
- Create: `armada/display/scene.py`
- Test: `tests/display/test_scene.py`

**Interfaces:**
- Consumes: `Session` (Task 3), `observe`, `PlacedShip` (`base`, `zones`, `arc_regions`, `targeting`), `Obstacle` (`pieces`, `circle`), `ctx.play_area`, `ctx.cards[card_id].name`.
- Produces: `scene(session: Session, view: int | Literal["all"]) -> dict` (JSON-ready: lists, numbers, strings, bools, None only). Keys:
  - `view`, `cursor`, `length`, `rounds` (`{round: index}` as `[[r, i], ...]`), `seats`, `game_over: bool`, `result` (`{scores, winner, margin}` or None), `waiting_for_human: bool`
  - `play_area: {width, depth}`; `obstacles: [{name, kind, pieces: [[[x,y],...]], circle: [[x,y], r] | None}]`
  - `round, phase, first_player, turn_player, players: [{index, score, pass_tokens}]`
  - `ships: [{uid, owner, card_id, name, pose: [x,y,heading], speed, shields: [[zone, n]], tokens: [[kind, state]], dials: [..] | None, dial_count, revealed_dial, command_tokens, faceup, facedown_count, destroyed, activated, base, zones: [[zone, poly]], arcs: [[zone, poly]], targeting: [[zone, [x,y]]]}]` (destroyed ships keep their last pose)
  - `pending`: None, `{"type":"chance","kind"}`, or `{"type":"decision", player, kind, prompt, context: [[k, v]], options: [{index, label}] | None, hidden: bool, is_course: bool, ship: uid | None}` — `options` None when the viewer is the other player and `hidden_from_opponent`.
  - `events: [{kind, data}]` as the view sees them (`data` JSON-encoded via records' tuple→list encoding).
  - `trace`: the latest `CourseEntry` with index < cursor, as `{ship, start: base poly, tool: [poly], planned: base poly, actual: base poly, differs: bool}` or None. `planned` uses `final_pose` at the course's full speed; `actual` is the ship's base in the current position.
- In player views every ship/players field comes from `observe(game, view)`; in `"all"`, from `game.state` (with face-down card names under an extra `facedown` key).

- [ ] **Step 1: Failing tests:** `test_scene_is_json_serialisable` (`json.dumps` over every index of a random game, all three views); `test_player_view_hides_opponent_dials_and_facedown` (over whole random games: opponent `dials is None`, no `facedown` key, and no opponent dial string from true state appears in `json.dumps` of decision/event data); `test_all_view_shows_true_dials`; `test_hidden_decision_options_not_sent` (Review Focus 3); `test_polygons_match_geometry` (ship `base` equals `PlacedShip.base` coordinates); `test_trace_planned_and_actual` (a scenario where a course ends overlapping a ship → `differs` True; a clean move → False); `test_pending_course_flags_ship`.
- [ ] **Step 2: Run** → FAIL.  **Step 3: Implement.**  **Step 4: Run** → PASS (+ full suite).
- [ ] **Step 5: Commit** `feat(display): scene JSON per view`.

### Task 5: Course previews

**Files:**
- Create: `armada/display/moves.py`
- Test: `tests/display/test_moves.py`

**Interfaces:**
- Consumes: Session; `maneuver.COURSE`, `ADD_YAW`, `SIDES`, `yaw_chart`, `added_yaw`; geometry `final_pose`, `tool_footprint`, `tool_overlaps_final`, `PlacedShip`.
- Produces:
  - `ghosts(session) -> list[dict]` — for a pending COURSE decision: one `{option_index, clicks, side, base}` per offered option, in option order; `[]` otherwise.
  - `course_limits(session) -> dict | None` — `{ship, speed, max_clicks: [int per joint], sides: [..]}` from the yaw chart the decision used (joint taking added yaw included).
  - `preview(session, clicks: Sequence[int], side: str | None) -> dict` — `{legal: bool, reason: str | None, option_index: int | None, planned: base poly | None, tool: [poly], actual: {base, destroyed} | None}`. Reasons (exact strings, also used by the page): `"wrong number of joints"`, `"beyond the speed chart"`, `"the tool overlaps the ship's final position on this side"`, `"not offered"`. `actual` comes from a cloned game: `apply` the course payload, call `current()` once, read the ship's pose and `destroyed`. Never raises for any clicks/side input (Review Focus 4); returns `{legal: False, reason: ...}`.
  - `course_payload(clicks, side) -> tuple` = `("course", tuple(clicks), side)`.

- [ ] **Step 1: Failing tests:** `test_ghosts_are_exactly_offered_options`; `test_preview_legal_matches_options` (every offered option previews legal with its index); `test_preview_actual_equals_engine` (for each offered course: preview `actual.base` == base after the session applies it and `current()` runs); `test_preview_beyond_chart_is_illegal_not_error` (Review Focus 4); `test_preview_wrong_joint_count`; `test_limits_follow_added_yaw` (a navigate yaw changes `max_clicks` at the chosen joint).
- [ ] **Step 2: Run** → FAIL. **Step 3: Implement.** **Step 4: Run** → PASS (+ full suite).
- [ ] **Step 5: Commit** `feat(display): course ghosts and previews`.

### Task 6: HTTP server and command line

**Files:**
- Create: `armada/display/server.py`, `armada/display/__main__.py`
- Test: `tests/display/test_server.py`

**Interfaces:**
- Consumes: Tasks 2–5.
- Produces: `make_server(config: DisplayConfig, port: int | None = None) -> ThreadingHTTPServer` (bound to `127.0.0.1`; port 0 → free port; a lock serialises session access); `main(argv) -> int` for `python -m armada.display [--scenario core_learn] [--ruleset amg-1.6.0] [--seed 0] [--seats NAME NAME] [--record PATH] [--port N] [--no-browser]` (starts a session, prints the URL, opens the browser unless `--no-browser`; if the configured port is taken, falls back to a free one).
- API (JSON bodies and replies; errors are `{"error": str}` with 400, unknown routes 404). Every scene-returning route takes `view` (`0`, `1` or `"all"`) and returns `{"scene": ..., "ghosts": ..., "limits": ...}`:
  - `GET /` and `GET /static/<file>`
  - `GET /api/options` → `{scenarios, rulesets, seats, config: config.page plus playback_speeds and follow_deciding_human}`
  - `POST /api/new {scenario, ruleset, seed, seats}`; `GET /api/state?view=`
  - `POST /api/advance {view}`; `POST /api/answer {view, option}` (option index); `POST /api/course {view, clicks, side}`; `POST /api/seek {view, to}`; `POST /api/redecide {view}`
  - `POST /api/preview {clicks, side}` → preview dict
  - `GET /api/record` → record JSON (download); `POST /api/load {record, seats?}` (record as the JSON object)

- [ ] **Step 1: Failing tests** against a live server on port 0 with `urllib.request`: `test_new_advance_state_round_trip`; `test_answer_by_index_and_course_by_clicks` (human seat); `test_seek_and_record_load` ; `test_static_index_served`; `test_bad_requests_return_errors` (Review Focus 5: unknown route 404, bad option 400, non-JSON 400, view `2` 400, then a good request still succeeds); `test_main_no_browser_starts_and_stops` (run `main` in a thread with `--no-browser --port 0`, then shutdown).
- [ ] **Step 2: Run** → FAIL. **Step 3: Implement.** **Step 4: Run** → PASS (+ full suite).
- [ ] **Step 5: Commit** `feat(display): local HTTP server and CLI`.

### Task 7: The page: table, panels, playback, saves

**Files:**
- Create: `armada/display/static/index.html`, `armada/display/static/app.js`, `armada/display/static/style.css`
- Test: `tests/display/test_page.py` (Playwright, `pytest.importorskip("playwright")`, marked `slow`)

**Interfaces:**
- Consumes: Task 6 API and `options.config`.
- Produces (page behaviour):
  - Header: New game form (scenario, ruleset, seed, seat per player from `seats`), Load record (file input → `/api/load`, seats prefilled from the record), Save record (download `/api/record`).
  - Table: SVG with viewBox in mm, y flipped, `clipPath` to the play area; obstacles; ship bases coloured by owner from config; per-ship overlays (zones, arcs, targeting) toggled globally by checkboxes defaulting from `config.overlays`; ship label (name, uid); destroyed ships drawn faded.
  - Side panel: round/phase/turn/scores; per ship: speed, shields per zone, tokens, damage (face-up names, face-down count), dials (or count), command tokens; pending decision with option buttons (hover highlights a ship named in the decision context); "re-decide here" button when a bot decision sits behind the end; event log (latest first).
  - Bottom bar: start / back / forward / end, play-pause (timer calling advance at the selected speed from `playback_speeds`, stops when waiting for a human or game over), cursor `i / length`, round jump select from `rounds`, "view as" P0 / P1 / everything; when `follow_deciding_human` the view switches to the human seat being asked.
  - Answering while `cursor < length` with a different choice asks `confirm()`-free inline confirmation ("This discards N later steps") before sending.
- [ ] **Step 1: Failing test** `test_page_watch_random_game`: start server (port 0), open page, start random-vs-random `core_learn`, press forward 5 times → cursor shows 5; press back → 4; switch view to P1; SVG has as many ship groups as ships.
- [ ] **Step 2: Run** → FAIL (or SKIP without Playwright; the implementer runs it where Playwright is installed).
- [ ] **Step 3: Implement.** No numbers in JS beyond 0/1/index arithmetic; every style value comes from `config`.
- [ ] **Step 4: Run** → PASS.
- [ ] **Step 5: Commit** `feat(display): browser page for watching and replaying`.

### Task 8: The page: moving ships by hand, ghosts and traces; docs

**Files:**
- Modify: `armada/display/static/app.js`, `index.html`, `style.css`; `README.md` (how to run the display, how to add a seat to `seats.toml`)
- Test: `tests/display/test_page.py` (add)

**Interfaces:**
- Consumes: `ghosts`, `limits`, `/api/preview`, `/api/course`, `scene.trace`.
- Produces:
  - Ghosts drawn for every pending course (any seat), with `ghost_opacity`; hovering a ghost previews that course (tool + actual end).
  - For a human course decision: maneuver panel with one row per joint (− / value / + within `limits.max_clicks[j]`, signed as the engine's clicks are: positive turns left, range `-max..+max`), side toggle from `limits.sides`; each change calls `/api/preview`; draws the tool, planned base and actual base; Confirm enabled only when `legal`, otherwise the `reason` text is shown; Confirm posts `/api/course`.
  - Add-yaw (navigate) decisions use the generic option buttons (joint choice) before the panel appears.
  - Trace of the last move (start ghost, tool, planned and actual end; actual highlighted when `differs`).
- [ ] **Step 1: Failing test** `test_page_human_moves_ship`: seats human vs random; advance to player 0's course decision; set clicks via the panel to an offered option; Confirm → cursor advanced and the VSD's pose in `/api/state` equals the previewed actual pose; set a beyond-limit value is impossible (button disabled) and an illegal side shows the reason text.
- [ ] **Step 2: Run** → FAIL. **Step 3: Implement.** **Step 4: Run** → PASS (+ full suite).
- [ ] **Step 5: Commit** `feat(display): move ships by hand with live tool preview`.
