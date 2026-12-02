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

## Playing against the bots

Two bots play from what their side can see (hidden dials and the damage deck stay hidden): `habit`, a fixed set of
rules of thumb, and `beginner`, a small search that plays the habit bot forward to compare its options (about half a
second per decision). Their numbers live in `armada/data/bots/*.toml`.

```bash
python -m armada.seats.runner --seats terminal beginner   # you are player 0; also: habit, random
python -m armada.bots.arena beginner habit --games 20 --seed 0   # many games, sides alternating: wins and mean margin
.venv/bin/pytest tests/bots -m slow                        # strength checks (thresholds: tests/bots/data/strength.toml)
ARMADA_ENFORCE_BENCH=1 .venv/bin/pytest tests/bots/test_bot_benchmarks.py --benchmark-only   # beginner speed
```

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
