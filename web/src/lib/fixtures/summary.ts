// Made by tests/web/test_fixtures.py from the real server: do not edit. To make it again:
//   ARMADA_WRITE_FIXTURES=1 .venv/bin/pytest -q tests/web/test_fixtures.py
import type { ServerMessageOf } from '../types'

const fixture: ServerMessageOf<'summary'> = {
  "type": "summary",
  "summary": {
    "finished": true,
    "scores": [114, 0],
    "winner": 0,
    "margin": 114,
    "rounds": 6,
    "points_by_round": [[0, 57, 57, 114, 114, 114], [0, 0, 0, 0, 0, 0]],
    "damage_by_unit": [
      {"player": 0, "uid": 0, "name": "Victory II-class Star Destroyer", "damage": 3},
      {"player": 0, "uid": 1, "name": "Victory II-class Star Destroyer (2)", "damage": 1},
      {"player": 1, "uid": 2, "name": "Nebulon-B Escort Frigate", "damage": 0},
      {"player": 1, "uid": 3, "name": "Nebulon-B Escort Frigate (2)", "damage": 0},
      {"player": 1, "uid": 4, "name": "Nebulon-B Escort Frigate (3)", "damage": 3}
    ],
    "other_damage": [6, 0],
    "ships_lost": [
      {"player": 1, "uid": 3, "name": "Nebulon-B Escort Frigate (2)", "round": 2},
      {"player": 1, "uid": 2, "name": "Nebulon-B Escort Frigate", "round": 4}
    ],
    "damage_stopped": [0, 3],
    "dice": [{"player": 0, "actual": 6, "expected": 6.75}, {"player": 1, "actual": 2, "expected": 8.25}]
  }
}

export default fixture
