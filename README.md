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
