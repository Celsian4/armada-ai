# Ship Names, Move Timer and Damage Card Text Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Players can name their ships, give a game a move timer that forces inaction at zero, and read a damage card's text by hovering over it.

**Architecture:** All of it sits in the website layer. Names live on the lobby's seat and are handed to the room, scene, summary and replay. A pure `MoveClock` is driven by the hub, which asks the room to answer for a person whose time is up through a pure `inaction` function. Card text is served with the catalog.

**Tech Stack:** Python 3.12, Starlette, Svelte 5 + TypeScript, pytest, vitest, Playwright.

**Spec:** `docs/superpowers/specs/2026-12-26-names-timer-card-text-design.md`

## Global Constraints

- Do not edit anything under `armada/engine`, `armada/rules`, `armada/rulesets`, `armada/bots` or `vendor`.
- Lobbies and games saved before this branch must load: a missing `names`, `move_seconds` or `timeouts.json` means none.
- No hardcoded numbers: limits and defaults go in `armada/web/web.toml` (checked in `armada/web/config.py`), page constants in `web/src/config.ts`.
- Every refusal or notice shown to a player is a whole sentence. Never colour alone; every hover has a keyboard and touch way.
- 120 columns, module docstrings kept true (update the ones whose facts change), comments in the repository's style.
- Messages change shape: remake the examples with `ARMADA_WRITE_FIXTURES=1 .venv/bin/pytest -q tests/web/test_fixtures.py`, fix `web/src/lib/types.ts`, never the files by hand.
- Checks per task: `.venv/bin/pytest -q -n 4 tests/web tests/view`, `npm --prefix web test`, `npm --prefix web run check`. Whole suite only in Task 7.

## Review Focus

1. A game saved by the previous version (no names, no timer) is loaded, played on and replayed. (Tasks 1, 4, 5)
2. An answer from the browser arrives in the same moment as the timeout: exactly one of the two applies and the game goes on. (Task 5)
3. Everyone disconnects with a clock running, or the server stops: nothing is played; on return the clock goes on. (Task 5)
4. Names holding quotes, markup, emoji or only blanks, or equal to a class name with a number. (Tasks 1, 2)
5. Several name edits, adds and removes sent quickly, before the server answers the first: the last state wins and a name stays with its ship. (Task 2)

---

### Task 1: Ship names on the server

**Files:** Modify `armada/web/{web.toml,config.py,lobby.py,hub.py,setup_stage.py,room.py,store.py,replay.py,stats.py,app.py}`, `armada/view/scene.py`; tests in `tests/web/test_{lobby,hub,setup_stage,room,room_leaks,store,stats,config,app}.py`, `tests/view`; fixtures.

**Interfaces (produces):**
- `web.toml`: `ship_name_max_chars = 24`; `options()["ship_name_max_chars"]`.
- `Seat.names: tuple[str, ...] = ()`, always as long as `fleet`, `""` for an unnamed ship; stored as `"names"`; an absent key reads as all unnamed.
- `set_fleet(lobby, token, faction, card_ids, cfg, names=None)`; `None` means all unnamed; a list of another length, or not text, is a `LobbyError`. Client message `fleet {faction, cards, names}` with `names` optional (extend `_SHAPES` for an optional field).
- Lobby JSON seat: `"names"` beside `"fleet"`, under the same visibility rule. Duplicate names (casefold) are a sentence in `problems`.
- `ship_names(lobby) -> dict[int, str]`: uid -> name, named ships only; uids run through seat 0's fleet, then seat 1's (as `new_game` numbers them).
- `game_scene(..., names: Mapping[int, str] | None = None)`; with `table=True` each ship has `given_name: str | null`, `class_title: str` (today's title) and `title` (given name, else class title).
- `GameRoom(..., names=...)`, `GameRoom.from_record(record, scenario_text, names=None)`, `room.names`; `replays(record, text, names=None)`; `summary(record, scenario, names=None)`: units and `ships_lost` use the given name.
- Setup JSON: each ship and `next` get `given_name: str | null`; `unplaced_names` beside `unplaced`. The setup state itself stays free of names: `SetupState.to_json(names=...)`.

- [ ] Write failing tests: a fleet with names round-trips through storage and lobby JSON for its owner; the opponent's JSON has no `names` key while fleets are open and has it in setup; `["Tantive IV", " tantive iv "]` gives a problem and refuses ready; a 40-character name is cut to `cfg.ship_name_max_chars`; `"   "` is unnamed; `'"><b>x</b> 🚀'` survives unchanged; a lobby stored without `"names"` loads as unnamed; `fleet` without `names` works; changing only a name clears ready; rematch keeps names; both players' scenes, the log-independent `title`, the summary and the replay carry the name; a reloaded store gives the room its names; the dev display's scene (no `table`) is unchanged.
- [ ] Run them: they fail. Implement. Run the task's checks: they pass (types.ts updated, page still showing `title`).
- [ ] Commit.

### Task 2: Ship names on the page

**Files:** Modify `web/src/screens/{Fleets,Setup,Summary,Replay,Table}.svelte`, `web/src/components/{PlayArea,ShipTabs,ShipPanel,ActivateShip}.svelte`, `web/src/lib/{wording,types}.ts`, `web/src/config.ts` and their tests.

**Interfaces:** consumes Task 1's fields. Produces in `wording.ts`: `shipLabel(ship): { name: string; number: string }` (given name and `''`, else class name and its number), the one source for tabs and table labels; `shipTitle` keeps returning `title`.

- [ ] Write failing tests. Fleets: one line per ship with a text field labelled "Name for <class> <n>" (`maxlength` from options), sent on change (blur or Enter) as one `fleet` message with `names`; removing a line removes that ship's name only; "Remove" in the catalog drops the last ship of the card with its name; the page's copy survives add, rename, add before the first answer; switching side drops names; a refused fleet shows the server's again. Elsewhere: tab, table label, decision button, log line, setup list, summary and replay say "Tantive IV"; the ship panel shows "Tantive IV" with "CR90 Corvette A 2" under it; an unnamed ship's markup text is as before; markup in a name is shown as text; a ship named "Nebulon-B Escort Frigate 1" shows no stray number.
- [ ] Implement; run the page checks; commit.

### Task 3: Damage card text

**Files:** Create `armada/web/damage_text.py`, `armada/web/damage_text.toml`, `web/src/components/DamageCard.svelte` + test; modify `armada/web/app.py`, `web/src/components/ShipPanel.svelte`, `web/src/screens/{Table,Replay}.svelte`, `web/src/lib/types.ts`; tests `tests/web/test_damage_text.py`, `tests/web/test_app.py`; package data already covers `*.toml` in `armada.web`.

**Interfaces (produces):**
- `damage_cards(ruleset: str) -> dict[str, dict]`, by the slug the scene's `faceup` uses: `{title, text, switch: str | None, works: bool}`. `works`: the ruleset compiled with every switch on has an entry for the card. `switch`: the feature whose being off removes that entry, else `None`. Read from the ruleset's own deck source, cached.
- `damage_text.toml`: `[<slug>] text = "..."` overrides; an override for a slug not in the deck is a `ValueError`. Holds `blinded_gunners`: "While attacking, you cannot spend accuracy icons."
- `GET /api/catalog` gains `damage_cards: {ruleset: ...}`.
- `DamageCard.svelte` props: `{ name: string; card: DamageCardInfo | null; on: boolean }`; without `card` it is today's plain chip.

- [ ] Write failing tests: every slug of the deck has title and text; no text holds `[` or `]`; Blinded Gunners says "accuracy" and not "scatter"; `point_defense_failure` has `works` false and every other card true with `switch == "damage_effects"`; both rulesets are present. Page: hover, focus and click each show the text with `aria-describedby` tied to it; Escape closes and keeps focus; leaving closes; with the switch off it adds "Damage card effects are switched off in this game."; for `works` false "This card is about squadrons, which are not in the game yet."; two copies of one card open separately; the face-down count is no button; catalog not loaded shows the plain chip.
- [ ] Implement; the popup must not be cut off by the side column or a phone's screen edge. Run checks; commit.

### Task 4: Answering for a player whose time is up

**Files:** Create `armada/web/inaction.py`, `tests/web/test_inaction.py`; modify `armada/web/{room,store,replay}.py`, `armada/view/log.py`, `web/src/lib/wording.ts`, types and tests.

**Interfaces (produces):**
- `inaction(game: Game, decision: Decision, timeout_dial: str) -> Hashable`: an offered payload, by the table in spec 5.2. Unknown kinds: a declining payload when offered, else the first option.
- `GameRoom.turn: int`: changes exactly when a turn starts (spec 5.1), also when the turn's choice of ship is made by `_settle` because there is one option.
- `GameRoom.time_out(player: int, timeout_dial: str) -> None`: answers every decision the game has for `player` in a row while the turn is the same; tells the log once per player and turn. `RoomError` when the game does not wait for that person.
- `GameRoom.timeouts: tuple[int, ...]`; constructor and `from_record` take `timeouts=()`; `replays(..., timeouts=())`.
- `PublicLog.note(line)`; log kind `"time_ran_out": (("player",), ())`.
- `Store.save_game(passcode, record, scenario_text, timeouts=())` writes `timeouts.json` (one of `_GAME_FILES`); missing, damaged or out-of-range content reads as none.

- [ ] Write failing tests: each row of the 5.2 table against a real decision; the payload is always offered, over 200 random-seat games with every decision asked; a ship facing the near edge takes a bend rather than leave the table, and goes straight when nothing saves it; `time_out` while choosing a ship runs to the end of that activation and stops at the next turn; `time_out` during the opponent's activation stops when the opponent is asked; the record of a game with timeouts reloads to the same state and log, and replays with the line at the right step; a save without `timeouts.json` loads; `turn` over a whole game changes once per command phase and once per ship turn.
- [ ] Implement; log wording "Your time ran out." / "Grace's time ran out."; run checks; commit.

### Task 5: The clock on the server

**Files:** Create `armada/web/clock.py`, `tests/web/test_clock.py`; modify `armada/web/{web.toml,config.py,lobby.py,hub.py,app.py}`; tests.

**Interfaces (produces):**
- `web.toml`: `move_timer_presets_s = [60, 120, 180, 300]`, `move_timer_min_s = 30`, `move_timer_max_s = 1800`, `default_move_timer_s = 0` (0: off), `move_timer_grace_seconds = 1`, `move_timer_warn_seconds = 15`, `timeout_dial = "squadron"` (checked against the commands of every built-in ruleset). `options()["move_timer"] = {presets, min, max, default, warn}`.
- `Settings.move_seconds: int | None = None` (None or 0: off); in settings JSON and `create`'s settings, optional.
- `MoveClock(seconds: int, people: Sequence[bool])`; `update(turn: int, waiting_on: int | None, running: bool, now: float)`; `left(player, now) -> float | None` (None for a bot; may be negative); `to_json(now) -> {seconds, left: [float | None, ...], running: int | None}` (never below 0). Pure: no asyncio.
- `game` message gains `clock` (the above, or null when off or the game is over).
- `Hub.check_clock(passcode) -> None` (async): under the lobby's lock, forces the move of a person past zero plus grace, saves, publishes, wakes the bot. One scheduled task per lobby calls it when the running clock will be due.

- [ ] Write failing tests with an injected time source. Clock: refills on a new turn for both; only the waiting person's runs; stops while not running and goes on from there; a bot has none. Hub: nothing is forced before the limit plus grace; at it, the move is forced, saved and sent to both with the log line; a later decision of that person in the same turn is forced at once; an answer handled first wins and the pending check does nothing; an answer after the force is refused with a sentence; with no connection nothing is forced however late, and on `connect` the clock goes on; one of two people leaving does not stop it; no timer: `clock` is null and no task exists; timing out into a bot's turn wakes the bot; the game ending by a timeout is finished and has a summary; `shutdown()` ends clock tasks; a restarted hub starts full; a lobby stored without `move_seconds` has none; settings of 29, 1801, `true` and `"60"` are refused.
- [ ] Implement; update the hub's docstring (messages, order and threads); run checks; commit.

### Task 6: The clock on the page

**Files:** Create `web/src/components/MoveClock.svelte`, `web/src/lib/clock.ts` + tests; modify `web/src/screens/{Home,Lobby,Fleets,Table}.svelte`, `web/src/components/TableTopBar.svelte`, `web/src/lib/{types,format,connection}.ts`, `web/src/config.ts` and tests.

**Interfaces:** consumes Task 5's messages. Produces `clockAt(clock, receivedAt, now)` and `clockText(seconds) -> "2:05"` in `clock.ts`.

- [ ] Write failing tests. Home: pills Off, 1 min, 2 min, 3 min, 5 min, Custom (minutes, from the server's bounds), sent as whole seconds; Off sends null; the server's refusal marks the field. Lobby and fleets say "Move timer: 2 minutes" or "No move timer". Table: both clocks with names in words, the running one counts down with fake timers and never below 0:00; the warning under `warn` seconds is colour, weight and one polite announcement; a new message resets it; a bot's seat has none; without a clock the bar is as before.
- [ ] Implement; run checks; commit.

### Task 7: End to end

**Files:** Modify `tests/web_e2e/*`, `README.md`, `deploy/README.md` if a setting is explained there.

- [ ] Add a browser test: host names a ship and picks a short timer, the guest joins, the named ship shows for both after setup, and a clock left to run out moves the game on with the log line. Use a test config with a short timer, not a long wait.
- [ ] README: the three features and their settings.
- [ ] Run everything: `.venv/bin/pytest -q -n 4`, `-m e2e tests/web_e2e`, page tests, check and build. Look at the fleet screen, table, popup and clock at desktop and phone width. Commit.
