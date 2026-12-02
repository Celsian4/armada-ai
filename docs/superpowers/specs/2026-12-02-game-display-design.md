# Game display design

Date: 2026-12-02 · Status: draft for Carter's review (rewind dice and mid-game saves answered by Carter 2026-12-02)

## Intent

Carter needs to see the engine at work, so he can check that game features behave correctly. This display is a developer's window into the game, not a polished client. When something looks wrong (a ship ending up in an odd spot, an overlap that should not happen, a range that seems off), Carter should be able to see it, step back to the moment it happened, and tell whether the engine or the data is at fault.

Carter's own words (2026-12-02): make sure features of the game work, including watching bot games, or simulating person-to-person or person-to-bot games to examine movement; stepping through replays as a development feature. He wants to *actually move* ships when playing; ghost previews are fine for now; looks can be made pretty later.

## Goals

One browser page, served by a small local Python server, with three uses:

1. **Watch.** Run a game between any two seats (the random seat today, the new bots once they exist) and watch it play out at a chosen speed, with pause.
2. **Play.** Carter takes one or both seats and answers each decision himself: person vs person (hot seat) or person vs bot.
3. **Replay.** Load a saved game record and step forward or back one decision at a time, or jump to a round or to the start/end.

On every screen:

- The play area drawn to scale in millimetres from the scenario: obstacles, and each ship's base where the engine says it is, with its heading.
- Side panels: round, phase, whose turn, scores; per ship its speed, shields per hull zone, defense tokens and their state, damage (face-up cards by name, face-down as a count), command dials and tokens; the pending decision; the event log.
- **View as** player 0, player 1, or *everything* (the true game state). Player views use the engine's `observe()`, so hidden information (opponent dials, face-down damage) shows as hidden. *Everything* is for debugging.
- Toggleable overlays per ship: base outline, hull zones, firing arcs (clipped to the play area), targeting points.
- **Movement inspection.** While a course decision is pending (whoever's seat it is), ghosts show where each legal course would leave the ship, with the maneuver tool drawn for the course under the cursor. After any maneuver, the last move stays visible as a trace (start ghost, the tool as set, end pose) until the next maneuver.
- **Moving ships yourself.** When a human seat picks a course, they set the maneuver tool: per-joint click left/right controls (within the speed chart's limits) and the side of the ship the tool goes on. The ship's ghost and the bent tool follow live. Confirm is enabled only when the course is one the engine offers as legal; otherwise the page says why (beyond the speed chart, or the tool would overlap the ship's final position on that side).
- Every other decision appears as the engine's labelled options, as buttons. Where the decision context names ships, hovering an option highlights the ship.
- Save the current game as a record (JSON, the engine's existing `GameRecord` format), and load one.

## Non-goals (this version)

- Visual polish: art, ship images, animation between poses. Plain shapes and text.
- Squadrons, upgrades, damage-card effects beyond what the engine already shows (the display grows with the engine).
- Range/line-of-sight measuring tool between arbitrary points. A follow-up once the basics are in.
- Networked play between two computers, accounts, or hosting.
- Editing the scenario on the page (setup comes from scenario files; the page picks among them).

## Anti-goals

- The display changing game rules or deciding legality. Legality comes from the engine's offered options; the display only checks membership.
- A player view that shows anything `observe()` hides. The *everything* view is the only one that reads the true state, and it is clearly labelled.
- Tying the display to a particular bot. Seats are looked up by name (below), so a new bot is added without touching the display.
- Hardcoded numbers (Carter's rule): colours, port, playback speeds, snapshot spacing, line widths, overlay defaults all live in a data file.
- Geometry re-implemented in JavaScript. The server computes every polygon and pose with the existing geometry module; the page only draws what it is sent.

## Constraints

- Python 3.12, standard library only for the server (`http.server`, `json`). No new runtime dependencies. Plain HTML, CSS and JavaScript with no build step and no external CDN (works offline).
- Runs on Carter's computer: `python -m armada.display` opens the page in the default browser.
- Engine is synchronous and seat-agnostic. The display drives it through the public API: `Game.current()`, `apply()`, `resolve_chance()`, `observe()`, `clone()`, `make_record()` / `replay()`.
- Measurements are placeholders (`confirmed = false`). The display reads all sizes through the engine's context, so it updates when the data does.

## Approaches considered

- **A. Browser page + local Python server (chosen by Carter 2026-12-02).** Python holds the real engine; the table is SVG in millimetres, so zoom is crisp and clicking shapes is easy. Two languages, but the JavaScript only draws and sends clicks.
- **B. Pygame desktop window.** One language, but panels, text, buttons and zoom are hand-built, and it is harder to test.
- **C. Self-contained replay HTML.** Good for sharing but cannot play live, so it misses "actually move". Could become an export from A later.

## Design

### Layout

```
+---------------------------------+---------------------+
|  play area to scale (SVG)       | Round 2 · Ship phase|
|   [asteroid]   ▲CR90  ▲Neb-B    | P0 VSD: shields ... |
|        (station)                | P1 CR90 / Neb-B ... |
|             ▼VSD                | --- decision ---    |
|                                 | options / tool      |
+---------------------------------+---------------------+
| |◀  ◀  ▶  ▶|  ▶ play  speed  step 143/612  round [2] |
| view as: P0 | P1 | everything     overlays: ☐arcs ...  |
+-------------------------------------------------------+
| event log                                              |
+-------------------------------------------------------+
```

A "New game" form (scenario, ruleset, seed, seat for each player) and "Load record" / "Save record" sit in a header bar.

### Parts (new package `armada/display/`)

- **Seat registry (`armada/seats/registry.py` + `armada/seats/seats.toml`).** A name → `"module:factory"` table; the factory is called as `factory(seed=int, player=int)` and returns a seat. Ships with `"random"`; the beginner bot thread adds its bots (`"habit"`, `"beginner"`) with one line each, so the display never imports a bot by name. `"human"` is reserved: the session waits for the browser to answer. The display does not change `runner.py`, `play()` or the `Seat` protocol (agreed with the bot thread 2026-12-02). Right after `new_game`, the session calls `seat.begin_game(ctx, player)` on each seat that has that method, as the bot thread's runner change does.
- **`session.py` — `Session`.** Owns one game: the compiled ruleset, scenario, seed, seat names, and the *timeline* (the list of answers so far, the same list a `GameRecord` holds). It knows the current position (a cursor into the timeline) and can:
  - `advance()` — if the pending decision belongs to a bot seat, ask that seat (through `observe()`) and apply; resolve chances with the game's rng; stop at a human decision or game end. One call advances one answer, so the page controls the pace.
  - `answer(payload)` — apply a human's answer (rejected unless it equals an offered option's payload).
  - `seek(n)` — move the cursor to answer *n*. Going back restores the nearest snapshot (a `Game.clone()` kept every *k* answers, *k* from config) and replays forward with `auto_single=False`, exactly as `replay()` does. Going forward within the timeline re-applies recorded answers.
  - *Dice on rewind (Carter, 2026-12-02):* a rewind keeps the same dice as long as play follows the recorded path: stepping forward re-applies the recorded chance outcomes, and the session stores the game's random state at each step so it matches the original exactly. Once a new answer differs from the recorded one, the path has diverged: the random state is reseeded at that point (from the game seed and a branch counter, so it is still reproducible) and later dice are fresh.
  - *Bots on rewind (my call):* bot seats are rebuilt from the registry whenever the cursor moves back, so their answers never depend on what happened before the rewind. A "re-decide here" control truncates the timeline at the cursor and asks the seat again.
  - *Ghosts vs actual end (my call):* ghosts show where the maneuver tool puts the ship (`final_pose`). For the course under the cursor, the session also runs that course on a cloned game and shows where the engine actually leaves the ship (shorter after a ship overlap, destroyed if it leaves the play area). The last-move trace shows both when they differ.
  - *Branching:* if the cursor is behind the end and a new answer is given (human, or a bot asked again), the later answers are discarded and the timeline continues from there. The page asks for confirmation before discarding. This lets Carter rewind and try a different move.
  - `record()` / `from_record(record)` — save and load via `GameRecord`, at any point in the game (Carter, 2026-12-02: saving and loading a game state matters to the project overall). A loaded record is a full timeline with the cursor at its end; the page offers the seats it was saved with, editable before continuing.
  - The session always runs the game with `auto_single=False` so every answer, including forced ones, is a step on the timeline and matches records exactly. Single-option decisions of bot *and* human seats are applied automatically by `advance()` (so humans are not asked trivial questions) but still appear as steps.
- **`scene.py` — `scene(game, view)`.** Turns a game position into plain JSON for drawing: play area rectangle; obstacles (name, polygon); ships (uid, owner, card name, base polygon, hull-zone polygons, arc polygons clipped to the play area, targeting points, and panel data); players; the pending decision as the viewer may see it; the last-move trace; the event log. Player views are built from `observe()` only; the *everything* view from the true state. All coordinates in millimetres, world frame (y up; the page flips y).
- **`moves.py` — course previews.** For a pending course decision: every legal course's final pose and base polygon (ghosts), and for one given `(clicks, side)` the tool footprint, final base, and whether it is legal (and if not, why). Uses `final_pose`, `tool_footprint`, `tool_overlaps_final` and the speed chart; legality is "is this payload among the decision's options". Add-yaw (navigate) decisions use the same panel with the joint choice first.
- **`server.py`.** `ThreadingHTTPServer` on `localhost` (port from config, falling back to a free one). Serves the static page and a small JSON API: new game, state (for a view), advance, answer, seek, course preview, save/load record, list scenarios/rulesets/seats. One session per server process (one person using it). Bot moves run on request, so a slow bot only delays its own step.
- **`static/`** — `index.html`, `app.js`, `style.css`. Draws the scene as SVG, the panels as HTML, and handles playback (a timer calling advance at the configured speed while "play" is on).
- **`display.toml`** — colours per player and overlay, line widths, ghost opacity, default overlays, playback speeds offered, snapshot spacing, port, whether "view as" follows the deciding human seat (default: yes, for hot seat; no hand-over screen, since this is a debugging tool).
- **`__main__.py`** — `python -m armada.display [--scenario] [--ruleset] [--seed] [--seats A B] [--record path] [--port] [--no-browser]`.

### Engine change: saving unfinished games

The one change outside the display, approved by Carter 2026-12-02. `armada/engine/records.py`:

- `GameRecord.result` becomes optional: `None` for an unfinished game. `make_record` sets it only when the game is over.
- `GameRecord` gains an optional `seats` field (seat names per player, e.g. `["human", "random"]`), written by the display and the runner when known; `None` in older records.
- `replay(record, ..., partial=False)`: with `partial=True`, a record that ends before the game does returns the game at that point instead of raising. A finished record behaves exactly as today. Leftover answers still raise.
- JSON reading stays backward compatible: records written before this change load unchanged.
- The session also stores the random state per step for its own rewinds (above); that stays in memory and is not part of the saved file, because a loaded game replays its recorded chance outcomes anyway and only needs fresh dice after it diverges.

### Data flow

Page action → API call → `Session` changes the game → API returns the new scene for the current view → page redraws. The page holds no game logic and no copy of game state beyond the last scene it was sent.

### Testing

- `Session`: advancing, human answers, illegal answers rejected, seek back/forward reproduces the same states as a straight replay, branching discards the tail, record round trip equals `replay()`.
- `scene`: player views never contain hidden data (opponent dials, face-down card names), checked over whole random games as `tests/engine/test_observation.py` does; the *everything* view does; polygons match the geometry module.
- `moves`: ghosts are exactly the offered options; previewed final poses equal what the engine produces when that course is applied.
- `server`: API round trips against a live server on a free port, standard library client only.
- A browser smoke test with Playwright (load page, start a random-vs-random game, step, set a course as a human), skipped when Playwright is not installed.

## Left to the builder

Exact API routes and JSON field names; SVG layering and styling within the config values; how the page lays out on small screens; how the speed chart limits are shown in the tool controls; snapshot spacing default; module boundaries inside `armada/display/` if a split reads better.
