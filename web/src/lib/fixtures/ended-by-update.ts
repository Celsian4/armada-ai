// Made by tests/web/test_fixtures.py from the real server: do not edit. To make it again:
//   ARMADA_WRITE_FIXTURES=1 .venv/bin/pytest -q tests/web/test_fixtures.py
import type { ServerMessageOf } from '../types'

const fixture: ServerMessageOf<'ended'> = {
  "type": "ended",
  "message": "This game was ended by an update to the game. You can start a new one with a rematch."
}

export default fixture
