# armada-ai

A computer opponent for the tabletop game Star Wars: Armada, with beginner, intermediate and advanced difficulty, and later self-play training.

Rules baseline: Atomic Mass Games Rules Reference 1.6.0 plus Errata 5.5.

Layout (planned): `armada/data` (cards and measurements), `armada/geometry` (arcs, range, line of sight, maneuver tool), `armada/engine` (rules), `armada/agents` (bots), `armada/runners` (UI, simulator). Designs live in `docs/superpowers/specs`, plans in `docs/superpowers/plans`.

All physical measurements are in `armada/data/*.toml`. Values marked `confirmed = false` are placeholders until measured from real components.

## Development

```bash
python3 -m venv .venv
.venv/bin/pip install -e ".[test]"
.venv/bin/pytest                                   # unit and property tests (Shapely is the test oracle)
.venv/bin/pytest tests/geometry/test_benchmarks.py --benchmark-only   # speed report
ARMADA_ENFORCE_BENCH=1 .venv/bin/pytest tests/geometry/test_benchmarks.py --benchmark-only   # fail if slow
```

## Faster geometry (optional)

The geometry can be compiled with mypyc for a speed-up; results are bit-identical to the pure Python code.

```bash
pip install -e '.[fast]'            # adds mypy (mypyc) and setuptools
python -m armada.build_fast         # compile armada/geometry in place (needs a C compiler)
python -m armada.build_fast --clean # remove the build
ARMADA_PURE_GEOMETRY=1 python -m armada.bots.arena beginner habit --games 2   # ignore the build: pure Python
pytest -m parity                    # compiled vs pure games must give identical records
```

On macOS install the compiler first with `xcode-select --install`. Not supported on Windows (pure Python is used).
Measured on 4 beginner-vs-habit games: 56 s pure Python without the overlap cache, 42 s with it, 27 s compiled (~2x).
The website compiles it only when its site file says so: see [deploy/README.md](deploy/README.md).
A build made before later edits to the geometry sources (or `armada/data/config.py`, or the module list) is ignored
with a warning; rerun `python -m armada.build_fast` to rebuild.

## Playing against the bots

The website offers three levels. All play from what their side can see (hidden dials and the damage deck stay hidden).

| Level | Seat name | How it is built | Settings (in `armada/data/bots/`) |
| --- | --- | --- | --- |
| Beginner | `beginner` | A small search that plays the habit bot forward to compare its options (about 0.12 s per decision in the core game and 0.6 s in 400 point games). The only level with play styles. | `beginner.toml`, `styles/` |
| Medium | `medium` | Hard, held back: it plans the maneuver in only a share (`plan_share`) of its ships' activations, and the habits move the ship in the others. | `medium.toml` |
| Hard | `hard` | A move planner: for the ship it activates it tries the maneuvers, plays the rest of the activation out with the habits, and keeps the one that leaves the best position, with a drive to get into the fight. | `hard.toml` |

Two more seats are not offered on the website but work on the command line and in tests: `habit`, a fixed set of rules
of thumb that also answers every decision Medium and Hard do not plan (`habits.toml`), and `random`. Which bots the
website offers, and what it calls them, is `bots_offered` and `bot_labels` in `armada/web/web.toml`. How the levels
measured against each other:
[docs/superpowers/notes/2026-12-26-ai-levels-measurements.md](docs/superpowers/notes/2026-12-26-ai-levels-measurements.md).

```bash
python -m armada.seats.runner --seats terminal beginner   # you are player 0; also: medium, hard, habit, random
python -m armada.bots.arena beginner habit --games 20 --seed 0   # many games, sides alternating: wins, margin,
                                                                 # mean points destroyed and lost, damage dealt,
                                                                 # ships off the table, games nobody scored in
python -m armada.bots.arena beginner habit --benchmark mixed --jobs 4   # a test set: every match-up from both sides,
                                                                        # in 4 processes (the result is the same)
.venv/bin/pytest -m slow tests/bots   # routine strength checks, about 9 min on 4 cores (tests/bots/data/strength.toml)
.venv/bin/pytest -m mixed    # the paired test set, about 85 min on 4 cores, compiled: run before merging bot changes
.venv/bin/pytest -m styles   # play-style ordering, about 20 min: run before merging and after retuning a style
ARMADA_ENFORCE_BENCH=1 .venv/bin/pytest tests/bots/test_bot_benchmarks.py --benchmark-only   # beginner and Hard speed
```

One scenario says little about a bot, and there the better fleet or side can decide a match. A test set is a list of
match-ups in `armada/data/bots/benchmarks.toml`; `--benchmark NAME` plays each one twice on the same seed with the seats
swapped (`--games` and `--scenario` are then ignored) and adds the paired margin: the average over the match-ups of the
first seat's margin from both sides, with its standard error, and in how many match-ups it came out ahead. There are two
sets, and `--benchmark` takes the name of either:

- `mixed`: nine match-ups with ships only, the core learning game and generated 400 point match-ups on the standard table,
  with ships of every size and faction.
- `squadrons`: eight match-ups of 400 points on the standard table in which each side spends 110 to 121 points on
  squadrons. Between them they use all 43 squadron cards, and every faction plays four times. How the levels measured on
  it: [docs/superpowers/notes/2026-12-26-squadrons-measurements.md](docs/superpowers/notes/2026-12-26-squadrons-measurements.md).

### Staying on the table

A bot never chooses an option that dooms one of its ships to leave the table while another of its options does not.
The check removes such options before the bot weighs the rest; if every option dooms a ship, all stay. It applies to
`habit`, `beginner`, `medium` and `hard`, not to you or to the `random` seat. It is set in `[table_safety]` of
`armada/data/bots/habits.toml`: `enabled = false` switches it off, `node_budget` bounds the work spent on one decision,
and `fragile_courses` is how few safe courses a fleet mate still to move must have left before a ship avoids ending its
move where it would take them all. The check cannot foresee everything (where ships will be in later rounds, damage
cards not yet dealt), so a ship can still be lost. Measurements:
[docs/superpowers/notes/2026-12-26-ai-foundations-measurements.md](docs/superpowers/notes/2026-12-26-ai-foundations-measurements.md).

### Play styles

The beginner bot comes in five play styles: `hyperpassive`, `passive`, `neutral` (the plain
bot: it closes in and fights, as it has since 2026-12-02, when its search learned to value the damage its ships
threaten), `aggressive` and `hyperaggressive`. Aggressive bots close in and trade fire; passive ones hang back
and protect their ships. To pick one:

- **Display:** the style dropdown beside each seat picker (neutral by default).
- **Command line:** add `@style` to the seat name; a plain name is neutral. For the runner:
  `python -m armada.seats.runner --seats terminal beginner@aggressive`. For the display (where you are `human`):
  `python -m armada.display --seats human beginner@aggressive`.
- **Arena:** `python -m armada.bots.arena beginner@hyperaggressive beginner --games 20` to see how a style plays
  against another seat.

Each style is a small file in `armada/data/bots/styles/` that overrides the search's `aggression` (−1 to 1: how much
the total score of both sides counts besides the margin) and some habit and search values; the measurements behind
the values are in each file's comments. Adding a style is adding a file. The styles are ordered by total score
(points destroyed plus lost), not by damage dealt: the aggressive ones mostly trade worse rather than hit harder.
Aggressive and hyperaggressive were measured almost equal (2026-12-26).
The habit bot has no styles (measured, they made no difference or the opposite one), so `habit@aggressive` is
rejected.

## Ships

There are 60 ship cards on 28 hulls, for the Galactic Empire, the Rebel Alliance, the Galactic Republic and the
Separatist Alliance; five of them are flotillas. A ship is data:

- **Card:** `armada/data/ship_cards/<faction>/<card id>.json`, in the format of the vendored cards
  (`vendor/star-wars-armada-data`, which is not edited), plus `"flotilla": true` on a flotilla. A file here replaces
  the vendored card of the same id. Points are the official card values: some card pictures in the Vassal module show
  the points of the fan-made Community Edition. See [armada/data/ship_cards/SOURCES.md](armada/data/ship_cards/SOURCES.md)
  and [docs/reference/ship-card-check.md](docs/reference/ship-card-check.md).
- **Hull:** `armada/data/ship_geometry/<hull>.toml` has the measured arcs and targeting points, and a `cards` line
  naming every card that is this model. A card with a file but on no hull is not playable.
- **Drawing:** our own top-down silhouette in `web/src/lib/art/` (not traced from the module's images), under the
  hull's name, or under the name in the hull file's `art` when two hulls share one.

To add a ship:

1. Write its card file and check the values against the card. A card without a file of ours and already in the
   vendored data needs none.
2. Add its id to the hull's `cards`: in `tools/ship_geometry_sources.toml` and then rerun the measuring tool, which
   writes the hull file. A new hull also needs its two images and its base size named in the sources file.
3. For a new hull, add the drawing. Then remake the website's examples and check them:
   `ARMADA_WRITE_FIXTURES=1 .venv/bin/pytest -q tests/web/test_fixtures.py`, then `npm --prefix web test` and
   `npm --prefix web run check`. A test fails while a catalog card has no drawing.

A new side also needs its name in `armada/web/fleet_rules.toml` and a colour on the website.

The measuring tool reads the images of the Armada Vassal module. The images are only measured from: they, and the
tool's previews, stay outside the repository and are never committed.

```bash
pip install -e ".[tools]"
python tools/measure_ship_geometry.py --images DIR --build-file DIR/buildFile.xml --write --preview DIR
```

[tools/README.md](tools/README.md) says where to get the module, what to unpack into `DIR` and how to check a preview;
`--hull NAME` measures one hull. A saved game keeps a hash of the data of its ships, so a change to a card, a hull or
the measurements makes records of games with those ships refuse to replay.

Four feature switches came with the larger catalog, all on by default (see *Feature switches* below):

| Switch | On | Off |
|---|---|---|
| `scatter_token` | A defender may spend scatter to cancel all attack dice. | The token cannot be spent. |
| `contain_token` | A defender may spend contain to prevent the standard critical effect. | The token cannot be spent. |
| `salvo_token` | A defender may spend salvo to shoot back with its rear battery after the attack. | The token cannot be spent. |
| `flotillas` | When a flotilla overlaps a ship or is overlapped, only flotillas are dealt damage. | Both ships are. |

Under `tournament-2025` a fleet may also hold at most two flotillas, and a player whose ships are all flotillas has
lost.

## Squadrons

There are 43 squadron cards, for the same four sides: the regular squadrons, and the unique ones without a text of
their own. A fleet may spend a third of its points on them. They are placed in setup two at a time near a ship,
activated in the Squadron phase (two in a turn, each moves or attacks) or by a ship's Squadron command (each may do
both), hold enemy squadrons near them engaged, and have 17 keywords. The keyword Assault brings raid tokens, which
block a ship's command. Every bot level plays them, by the same rules of thumb. Rulings:
[docs/reference/rules-notes/squadrons.md](docs/reference/rules-notes/squadrons.md).

The feature switch `squadrons` is on by default. To try them without the website, leave it on (this scenario has
squadrons, and does not start without the switch):

```bash
python -m armada.seats.runner --scenario core_squadrons --seats terminal beginner   # the learning game with squadrons
python -m armada.display --scenario core_squadrons
```

To play with ships only, clear the switch's checkbox for a new game on the website or the display, or start a scenario
that has no squadrons, such as the default one, with the switch off: `python -m armada.display --without squadrons`.

A squadron may go to any legal spot; what the game lists are suggestions.

- **Website:** drag the squadron's ghost, click or tap a spot on the table, or use the arrows, and confirm.
- **Terminal:** answer with a suggestion's number, or type the spot's x and y in mm (`300 450`). A spot that is not
  allowed is refused with the reason, and you are asked again.
- **Display:** click a suggested spot on the table or its button, or type x and y in the side panel and press the
  button beside them. A refusal says why there too.

A squadron is data, as a ship is:

- **Card:** `armada/data/squadron_cards/<faction>/<card id>.json`. Every field is needed. How each value was checked is
  in [docs/reference/squadron-card-check.md](docs/reference/squadron-card-check.md).
- **Drawing:** our own, in `web/src/lib/art/squadrons.ts`, one for each `type`; cards of one type share it.
- **Keywords:** named and explained in `armada/data/squadron_keywords.toml`; what they do is an entry
  `[keyword.<name>]` in `armada/rulesets/builtin/amg-1.6.0/squadrons.toml`.

To add a squadron:

1. Write its card file, with keywords that exist. A new keyword needs both of the entries just named.
2. For a new `type`, add the drawing. Then remake the website's examples and check them, as for a ship (above).
3. Add its id to a fleet of its side in the test set `squadrons` (a `squadrons` list under `[[sets.squadrons]]` in
   `armada/data/bots/benchmarks.toml`), beside the others or in place of a card that the set has more than once: the set
   must use every card, and each fleet must stay within the points under `[limits]` there.
   `tests/bots/test_arena_benchmarks.py` checks both.
   This changes the games the bots were measured on, so the figures in the notes no longer describe the set.
4. Bring `tests/data/test_squadrons.py` up to date: it holds the number of cards of each side, the types, and the
   unique cards. A test that plays random games with every card may then miss a rare event it waits for, and needs
   another seed.
5. An ace with a text of its own also needs a rules entry for that text, and entries for cards do not exist yet: they
   come with the second batch, the 63 aces. Until then a card file whose `text` is not empty is refused.

Changing the values of a card, of a ruleset file, or of the base size in `armada/data/measurements.toml` ends the saved
games that used them, from the server's next start. A game still being played is over, and cannot be taken up again; a
finished one keeps its summary but loses its replay. The base size counts only for games with squadrons in them. The
ruleset files `squadrons.toml`, `squadron_attacks.toml` and (when `damage_effects` is on too)
`squadron_damage_cards.toml` count for every game played with the switch `squadrons` on, also one in which nobody had a
squadron. A game played with the switch off does not use these three files, and a change to them leaves it as it was.

The settings:

| Setting | File | What it does |
|---|---|---|
| `squadron_share`, `points_per_ace`, `unique_squadrons` | `armada/web/fleet_rules.toml` | What a fleet may hold. |
| `squadrons_per_setup_turn` | the same | How many squadrons a turn of setup places. |
| `setup_scan_step_mm`, `setup_scan_heading_deg` | the same | How closely setup looks for room when a table is crowded. |
| `bot_squadron_share`, `bot_squadrons` | the same | The points a bot spends on squadrons, and on which. |
| `fleet_max_squadrons` | `armada/web/web.toml` | A longer list is refused outright. |
| `max_spots`, `ring_directions` and others | `armada/data/squadron_spots.toml` | Which spots are suggested. |
| `[squadrons]` | `armada/data/bots/habits.toml` | How the bots play their squadrons. |
| `squadron_damage`, `squadron_threat` | each bot level's file | What squadrons count for when a bot looks ahead. |

## Feature switches

Optional rules (for example `damage_effects`, the printed effects of face-up damage cards) are switches that the
ruleset declares with a default. The runner, the arena and the display take `--with NAME` and `--without NAME`
(repeatable) to turn one on or off for that run, e.g. `python -m armada.seats.runner --without damage_effects`.
A scenario may pin a switch, and a flag that contradicts a pin is refused. The display's New game bar has one
checkbox per switch. Records keep the switches they were played with.

Damage card effects (`damage_effects`) are on by default: a face-up damage card applies its printed effect. All 22 core
cards are covered in `armada/rulesets/builtin/amg-1.6.0/`: 21 in `damage_cards.toml`, and Point-Defense Failure (which only
affects attacks on squadrons) in `squadron_damage_cards.toml`, which counts when `squadrons` is on too. To play without
them, pass
`--without damage_effects` (for example `python -m armada.seats.runner --without damage_effects`); with it off a
face-up card only counts as damage, and the content hash matches the plain `amg-1.6.0` ruleset. The bot strength
and benchmark tests are pinned to this switch being off, so their thresholds do not move when the effects change;
the default suite and the bot habits for damage cards still run with it on. Design:
[docs/superpowers/specs/2026-12-08-feature-switches-and-damage-effects-design.md](docs/superpowers/specs/2026-12-08-feature-switches-and-damage-effects-design.md).

## Game display

A browser page for watching, playing and replaying games, to check that the engine behaves. Standard library only, works offline.

```bash
.venv/bin/python -m armada.display                         # you (P0, "human") vs the random seat
.venv/bin/python -m armada.display --seats random random   # watch two bots
.venv/bin/python -m armada.display --record game.json      # open a saved game
```

The game starts immediately; the banner at the top of the side panel says whose turn it is and what to press next, and the *?* button shows a short how-to.

Flags: `--scenario`, `--ruleset`, `--seed`, `--seats A B` (seat names), `--record PATH`, `--port` (default from `display.toml`; a free port if taken), `--no-browser`. The header's *New game* form starts another game without restarting.

- **Bar:** step back/forward one answer, jump to start/end or a round, play/pause at a chosen speed. Stepping forward inside the timeline replays the recorded answers and dice. Answering differently at an earlier step discards the later steps (asked inline first) and rolls fresh dice from there; *Re-decide here* asks a bot again.
- **View as** P0, P1 (what that player may know, from `observe()`) or *everything* (the true state, hidden information shown). With `follow_deciding_human` the view follows the human seat that must decide.
- **Overlays:** base outlines, hull zones, firing arcs, targeting points.
- **Decisions:** the engine's options as buttons; hovering one highlights the ships it names. For a course, ghosts show where every legal course ends (for any seat; hovering one draws its tool and the engine's actual end). A human sets the maneuver tool joint by joint (`+` turns left, within the speed chart) and picks the tool's side; *Confirm course* is enabled only when the engine offers that course, otherwise the reason is shown. Click a ghost to take its course.
- **Trace:** the last move stays drawn: start (dashed), the tool as set, the tool's end, and in red the engine's actual end when it differs (an overlap or obstacle stopped the ship).
- **Saves:** *Save record* downloads the whole timeline as a `GameRecord` JSON file (finished or not, including any steps after the cursor, with the seat names). *Load record* reads one back with the cursor at its end; change the seats before loading to continue against someone else.

Colours, widths, ghost opacity, playback speeds, port and snapshot spacing live in `armada/display/display.toml`.

To add a seat (a bot), add one line to `armada/seats/seats.toml`: `name = "module:factory"`, where `factory(seed=..., player=...)` returns the seat. It then appears in the seat pickers and `--seats`. `human` is reserved for a person answering in the browser.

## Player website

The website where people play each other or the bots online: a Python server (`armada/web`) and a Svelte front
end (`web/`, built into `armada/web/static`). Its settings live in `armada/web/web.toml`.

```bash
.venv/bin/pip install -e ".[web,test]"   # the server's Python packages
npm --prefix web ci                      # the front end's packages (Node.js 22.12 or newer)

.venv/bin/python -m armada.web           # the server, on the address in web.toml (flags: --config PATH, --port N)
npm --prefix web run dev                 # in a second terminal: the pages with live reload; open the address it prints
npm --prefix web run build               # or build the pages once; the Python server then serves them itself

.venv/bin/pytest tests/web               # server tests
npm --prefix web test                    # front end tests
.venv/bin/pytest -m e2e tests/web_e2e    # whole games in a real browser, about 12 min (needs Playwright and Chromium)
```

For players:

- **Ship names:** give a ship a name in the fleet list (optional, one of a kind in its fleet). It is called that from
  setup to the replay; your opponent sees it once setup starts. A rematch keeps the names.
- **Move timer:** chosen when a game is made, off by default. Each person's clock is full at the start of every turn (a
  ship's whole activation, or setting the dials) and runs only while the game waits for them. At zero the server answers
  for them for the rest of that turn, doing as little as the rules allow: no new attacks, no tokens, the straightest
  course that stays on the table. A turn of the Squadron phase (up to two squadrons) fills the clock as well; at zero its
  squadrons are activated, but neither move nor attack. Bots and placing ships have no clock, and all clocks stand still
  while nobody is connected.
- **Damage card text:** point at, tap or Tab to a face-up damage card in the ship panel or the replay to read what it
  does. The text is the vendored card's; corrections go in `armada/web/damage_text.toml`.

Their settings in `web.toml` (on a deployed site: the `[web]` part of your site file):

| Setting | What it does |
|---|---|
| `ship_name_max_chars` | The longest ship name. |
| `move_timer_presets_s` | The times offered as buttons, in seconds. |
| `move_timer_min_s`, `move_timer_max_s` | Bounds of a custom time. |
| `default_move_timer_s` | What a new game starts from: 0 is off. |
| `move_timer_grace_seconds` | How long past zero the server still takes an answer. |
| `move_timer_warn_seconds` | The page draws attention to a clock with less than this left. |
| `timeout_dial` | The command dial set for a person out of time. |

Putting it on a server (HTTPS, one command to deploy, backups, going back a version) is described step by step
in [deploy/README.md](deploy/README.md).
