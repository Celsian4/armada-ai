// Made by tests/web/test_fixtures.py from the real server: do not edit. To make it again:
//   ARMADA_WRITE_FIXTURES=1 .venv/bin/pytest -q tests/web/test_fixtures.py
import type { ServerMessageOf } from '../types'

const fixture: ServerMessageOf<'preview_spot'> = {
  "type": "preview_spot",
  "x": 450.1215536562695,
  "y": 476.9516256512603,
  "result": {
    "legal": false,
    "reason": "The squadron's base would overlap another squadron there.",
    "engages": [],
    "attacks": []
  }
}

export default fixture
