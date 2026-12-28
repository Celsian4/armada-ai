// Made by tests/web/test_fixtures.py from the real server: do not edit. To make it again:
//   ARMADA_WRITE_FIXTURES=1 .venv/bin/pytest -q tests/web/test_fixtures.py
import type { ServerMessageOf } from '../types'

const fixture: ServerMessageOf<'preview_spot'> = {
  "type": "preview_spot",
  "x": 537.2460952928321,
  "y": 545.8901789688261,
  "result": {"legal": true, "reason": null, "engages": [4], "attacks": [4]}
}

export default fixture
