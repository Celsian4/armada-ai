// Made by tests/web/test_fixtures.py from the real server: do not edit. To make it again:
//   ARMADA_WRITE_FIXTURES=1 .venv/bin/pytest -q tests/web/test_fixtures.py
import type { ServerMessageOf } from '../types'

const fixture: ServerMessageOf<'preview'> = {
  "type": "preview",
  "clicks": [],
  "side": null,
  "result": {
    "legal": false,
    "reason": "A course needs one setting for each joint the ship's speed uses.",
    "option_index": null,
    "planned": null,
    "tool": [],
    "actual": null,
    "differs": false
  }
}

export default fixture
