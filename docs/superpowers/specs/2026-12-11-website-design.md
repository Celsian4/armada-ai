# Player website: design

Status: draft for Carter's review (2026-12-11; open questions answered 2026-12-20).
Mockups (approved as the look, 2026-12-11): https://claude.ai/artifact/FFpsJZzhG7wNeZbeafHgQY

## 1. Intent

Carter and a few friends play Star Wars: Armada against each other online, each from their own home and
browser, on a website hosted on Carter's VPS. Empty seats can be filled by the project's bots. The site should
feel like Armada on the table (ships, dials, maneuver tool, ranges look and behave like the physical game),
carry an original Star Wars-flavoured "fleet command console" look, and stay clean and easy to use.

The existing dev display (`python -m armada.display`) stays as it is: a local verification tool. The website is
a separate program that reuses the engine, bots, records and geometry.

### Goals

- Lobby: the host creates a game, chooses the rules, fleet points and play area (preset or custom size), and gets
  a passcode. Friends join with the passcode. Empty seats can be given to a bot (any registered bot and style).
- Fleets: each player picks a side and builds a fleet against the points limit, with full ship and squadron
  details (stats, shields and battery dice per hull zone, defense tokens, navigation chart).
- Setup: ships are deployed before round 1 (see 6.1).
- Play: the whole game through the browser, with each player seeing only what their side may know.
  Ship-by-ship panels, a round command dial and dial stack, a speed dial, a jointed maneuver tool whose preview
  bends on the table, firing arcs and range bands, attacks with dice and defense tokens, a battle log.
- After the battle: result, score by round, damage dealt by each ship, ships lost, damage stopped by defense
  tokens, dice luck (damage dealt against the average for the dice rolled); replay, rematch, back to lobby.
- Games survive a server restart and a closed browser tab: a player rejoins with the passcode and their name.
- Deploys happen only when Carter runs one command on the VPS. HTTPS on his domain.
- Grows with the engine: damage card effects, squadrons, upgrades, objectives and more ships appear in the site
  as the engine gains them, without redesigning screens.

### Non-goals (this version)

- Public sign-up, accounts, passwords, matchmaking, rankings. The passcode is the only door.
- Spectators, chat, voice. (Friends already talk elsewhere.)
- Takebacks / rewind in online games (the dev display keeps that).
- Mobile phone layout for the game table (it must not break on a tablet or small laptop; phones are best effort).
- Official card art, logos or trademark fonts. Ship pictures are our own top-down silhouettes.
- Automatic deploys from GitHub.

### Anti-goals (would be a failure even if it works)

- Any way for a player to see hidden information: the opponent's unrevealed dials, the damage deck order,
  face-down damage cards. The browser must never receive them, not even hidden in the page.
- A bot thinking (about half a second per decision for the beginner bot) freezing the site for other players.
- Numbers baked into code (Carter's rule): every size, colour, timing, limit and measurement lives in config or
  data files.
- A UI that drifts from the rules engine: legal options always come from the engine, never re-derived in the browser.

## 2. Constraints and what exists

- Engine (Python 3.12): `Game`, steps and decisions (`armada/engine`), rulesets as data (`armada/rulesets`),
  feature switches (damage card effects on/off; branch from the "remaining game features" work), observations
  per player (`armada/engine/observation.py`, which already strips hidden data), records and replay
  (`armada/engine/records.py`), seats and the bot registry (`armada/seats/registry.py`, `seats.toml`).
- Scenarios (`armada/scenarios/scenario.py`) describe play area (preset or `width_mm`/`depth_mm`), fleets with
  poses and speeds, obstacles, first player. Random legal placement exists (`random_scenario.py`).
- The dev display already turns a game into a per-player JSON scene (`armada/display/scene.py`) and computes
  course limits, ghosts and previews (`armada/display/moves.py`), tied to its `Session`.
- Card data: `vendor/star-wars-armada-data` has every ship and squadron card. Only ships with a geometry file
  (`armada/data/ship_geometry/`) are playable: today the core set (Victory II, CR90 A, Nebulon-B Escort).
  Squadrons are not in the engine yet (the squadron phase is a no-op).
- Server: a Linux VPS with Carter's domain pointed at it (OS version to confirm at install time). Nothing uses
  ports 80/443 on it (Carter, 2026-12-20), so the install script installs Caddy, which owns those ports and gets
  certificates by itself. The site lives on a subdomain (for example `armada.<domain>`; the name is config).

## 3. Approaches considered

All three share a Python game server that reuses the engine. They differ in where the browser code comes from.

1. **Python server + Svelte/TypeScript front end (chosen by Carter, 2026-12-11).** One component per piece of
   the screen (command dial, maneuver tool, ship card, dial stack), so the UI stays tidy as squadrons, damage
   cards and upgrades arrive. Cost: Node build tools, used only when building and deploying.
2. Python server + plain JavaScript, no build step (like the dev display). Simpler to start; one large script
   becomes hard to grow, and the game table is most of the site.
3. Engine running in each browser (Pyodide) with a thin relay server. Dropped: bots slow in the browser, and
   every player would hold the full game state, hidden dials included.

## 4. Architecture

```
browser (Svelte app)  <-- HTTPS + WebSocket -->  Caddy (TLS, domain)  -->  armada.web (Python ASGI app)
                                                                              |-- lobbies & games (in memory)
                                                                              |-- bot worker pool
                                                                              '-- data dir (JSON on disk)
```

- `armada/web/` (new Python package): an ASGI app (Starlette + uvicorn; builder may pick equivalents) serving
  the built front end, a small JSON HTTP API for lobby actions, and one WebSocket per connected player for the
  live game.
- `web/` (new, repo root): the Svelte + TypeScript app built with Vite. Its build output is served by
  `armada.web`; build output is not committed.
- Base branch (builder's call): start from `main`; when the damage-effects work (feature switches, record
  changes) merges, merge it in before the shared scene code is split out of the display. `deploy.sh` deploys
  `main` by default.
- The dev display is untouched. Shared logic it already has (per-player scene, course limits, previews) moves
  into a module both can import, without changing the display's behaviour or tests.

### 4.1 Lobbies, seats and identity

- A lobby has: passcode, host, settings (ruleset id, feature switches, fleet points, play area), two seats, stage
  (`lobby` → `fleets` → `setup` → `playing` → `finished`).
- Passcode: random, from an alphabet without look-alike characters, length from config. Join attempts are rate
  limited per address (limits in config).
- Identity is a display name plus a random seat token the server issues on join, kept in the browser's local
  storage. The token (not the name) reconnects a player to their seat. No accounts.
- A seat is a person or a bot (registry name and play style). The host can put a bot in an empty seat, and can
  remove a player who left before the game starts.
- Both players mark "ready" to move from fleets to setup.
- Fleet legality (builder's call until the engine has fleet-building rules): within the points limit, and every
  ship and squadron of the chosen side's faction. The check lives in the rules data (a `fleet` section of the
  ruleset, read by the server), not in the browser, so community rulesets can change it. Commanders, flagship,
  duplicate and squadron-share limits come with commanders and squadrons in the engine.
- Only cards the engine can play are offered (ships with geometry data; squadrons once the engine has them).

### 4.2 Live game protocol

- Server → player, after every change: that player's **view**: the scene as their side sees it (built from the
  engine's observation, never from the true state), the pending decision if it is theirs (with legal options
  from the engine), course limits and per-click previews when they are setting a maneuver, round/phase,
  scores, and new battle log lines (already redacted per player).
- Player → server: an answer to the pending decision (by option index or course clicks), or a preview request
  (maneuver clicks → planned pose and legality). The server checks the answer against the engine's current
  decision and the sender's seat; anything else is refused with a message the page shows.
- Chance (dice, deck draws) is resolved by the server only.
- Bots answer on a worker (thread or process pool, size in config) so a thinking bot never blocks other games
  or messages. The page shows "Sam's bot is thinking".
- A test plays whole games over the protocol and checks that no message to a player contains anything that
  player's observation hides (the engine's own leak test is the model).

### 4.3 Persistence

- After every answer the game's `GameRecord` (with seats and feature switches) and the lobby's settings are
  written to the data dir (atomically: write then rename). On start the server reloads every unfinished game by
  replaying its record. Finished games are kept for the summary and replay; how many and for how long is config.
- Data dir path is config. No database.

### 4.4 Summary stats

Computed on the server from the record and the event log (replayed), sent once when the game ends:
final score and winner; points destroyed per round per player; damage dealt per ship and squadron; ships lost
and the round each was destroyed; damage stopped by defense tokens; dice luck (actual damage against the
expected damage of the dice rolled, from the ruleset's dice faces). New stats are easy to add as functions over
the event log.

### 4.5 Replay

"Watch the replay" opens the game table read-only with a timeline (previous / next / play, round markers),
viewed from that player's side; after the game both sides' hidden information may be shown (toggle). Built on
`replay()`.

## 5. Front end

### 5.1 Screens (as in the approved mockups)

1. **Lobby**: create (rules, points: 180 core set / 400 / 500 / custom number; play area: 3×3 ft, 3×6 ft,
   custom width × length in inches), join with passcode, recent games.
2. **Fleets**: side choice, catalog of playable ships and squadrons with points, add/remove, points bar, fleet
   list, detail card (silhouette on its base at true size, shields and battery dice per hull zone, hull,
   command, squadron, engineering, anti-squadron dice, defense tokens, navigation chart; for squadrons speed,
   hull, dice, keywords), the opponent's progress, ready button.
3. **Setup** (new, not in the mockups; same table component): place ships in your deployment zone (see 6.1).
4. **Game table**: phase tracker, play area drawn to scale (ships, obstacles, deployment lines, hull zones,
   arcs and range bands toggles, maneuver preview), ship tabs, ship panel, command phase dial setter (round
   four-faced dial that turns to the chosen command, dial stack), ship phase (revealed dial, spend or bank,
   speed dial, jointed maneuver tool limited by the navigation chart, move), attacks (choose target zone,
   dice tray, rerolls, defense tokens, damage), battle log.
5. **After the battle**: as in the mockup.

### 5.2 Components

Each control is its own Svelte component fed by the server's view: `CommandDial`, `DialStack`, `SpeedDial`,
`ManeuverTool`, `ShipCard`, `ShipTabs`, `PlayArea` (SVG), `ShipToken`, `DiceTray`, `DefenseTokens`,
`BattleLog`, `PhaseTracker`, `PointsBar`, `SummaryChart`. A generic `DecisionPanel` renders any decision the
UI has no dedicated control for yet, as a list of the engine's options, so new engine features are playable on
day one and get a nicer control later.

### 5.3 Look

- Tokens from the mockups in one theme file (CSS custom properties): navy ground `#0E1626`, panels `#16213A`,
  lines `#2C3B5C`, text `#DCE6F5` / muted `#93A3BF`, UI cyan `#6FC3DF`, Empire `#E2675E`, Rebels `#F0B14A`,
  maneuver gold `#F4E19A`; Chakra Petch (headings, numbers) and Barlow (text), self-hosted; chamfered corners on
  panels and primary buttons. Colours, sizes and timings are not repeated in components.
- Ship silhouettes are data: one SVG path set per ship/squadron id in a data file, scaled onto the true base
  size from the geometry data. A ship without a silhouette shows its base outline and name.
- Motion only answers actions (dial turns, tool bends); `prefers-reduced-motion` turns it off.
- Accessible: real buttons and inputs, keyboard reachable, text contrast at least 4.5:1, never colour alone
  (sides also differ by label).

## 6. Decisions made with Carter

6.1 **Deployment (approved by Carter, 2026-12-20).** The engine starts from a scenario with fixed poses; it has no setup phase. Proposal: the
website runs setup itself before round 1: obstacles placed by the server legally at random (existing
generator), then players alternate placing one ship at a time inside their deployment zone (validated with the
engine's geometry), speed chosen per ship; the result becomes a scenario and the engine game starts from it. A
"quick start: place everything automatically" button skips it. If the engine later gains a proper setup phase,
the website switches to it.

## 7. Deploy

- `deploy/` holds: a systemd unit for `armada.web`, a Caddyfile (domain from config, automatic HTTPS), an
  install script for a fresh VPS (Python venv, Node for the build, Caddy, service user, data dir), and
  `deploy.sh`, the one command Carter runs: fetch the chosen branch, install Python deps, build the front end,
  run a quick smoke check, restart the service. It keeps the previous build to roll back to.
- Unfinished games survive a deploy (4.3).
- The repository is private: the install script sets up a read-only deploy key on the VPS (Carter adds it in
  GitHub once). No keys in the repo.
- Engine changes and unfinished games (builder's call): games are rebuilt by replaying their record, which
  refuses a record whose ruleset hash changed and can drift silently after an engine change. So `deploy.sh`
  lists unfinished games and asks before deploying a version that changes the engine or rulesets; games that no
  longer replay are marked "ended by an update" and their players see that message, rather than continuing on
  a wrong position.

## 8. Tests

- Python: lobby lifecycle, passcode and token checks, rate limits, protocol answers and refusals, persistence
  round trip, restart recovery, stats against hand-made records, the hidden-information leak test over whole
  games, bots on the worker pool.
- Front end: component tests (Vitest) for dial, maneuver tool limits, points bar, ship card.
- End to end (Playwright, Chromium already in the dev container): two browser contexts create, join, build
  fleets, deploy, and play into round 2 against each other; one against a bot to the end.

## 9. Left to the builder

Exact libraries within the chosen approach (ASGI framework, WebSocket library, Svelte routing, test runners),
module layout inside `armada/web` and `web/`, message field names, how the shared scene code is split out of
the display, worker pool type, file layout of the data dir, wording of UI copy (following the mockups' tone).
