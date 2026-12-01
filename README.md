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
