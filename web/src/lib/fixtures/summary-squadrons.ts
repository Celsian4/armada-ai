// Made by tests/web/test_fixtures.py from the real server: do not edit. To make it again:
//   ARMADA_WRITE_FIXTURES=1 .venv/bin/pytest -q tests/web/test_fixtures.py
import type { ServerMessageOf } from '../types'

const fixture: ServerMessageOf<'summary'> = {
  "type": "summary",
  "summary": {
    "finished": true,
    "scores": [57, 18],
    "winner": 0,
    "margin": 39,
    "rounds": 6,
    "points_by_round": [[0, 0, 0, 57, 57, 57], [0, 0, 0, 0, 0, 18]],
    "damage_by_unit": [
      {"player": 0, "uid": 0, "name": "Victory II-class Star Destroyer", "damage": 6},
      {"player": 1, "uid": 1, "name": "Nebulon-B Escort Frigate", "damage": 5},
      {"player": 1, "uid": 2, "name": "Nebulon-B Escort Frigate (2)", "damage": 0},
      {"player": 0, "uid": 3, "name": "Mandalorian Gauntlet Fighter", "damage": 0},
      {"player": 0, "uid": 4, "name": "Mandalorian Gauntlet Fighter (2)", "damage": 3},
      {"player": 0, "uid": 5, "name": "TIE Interceptor Squadron", "damage": 0},
      {"player": 0, "uid": 6, "name": "TIE Fighter Squadron", "damage": 0},
      {"player": 1, "uid": 7, "name": "Corran Horn", "damage": 4},
      {"player": 1, "uid": 8, "name": "X-wing Squadron", "damage": 1},
      {"player": 1, "uid": 9, "name": "Y-wing Squadron", "damage": 0}
    ],
    "other_damage": [0, 4],
    "ships_lost": [{"player": 1, "uid": 1, "name": "Nebulon-B Escort Frigate", "round": 4}],
    "squadrons_lost": [1, 0],
    "points_from_squadrons": [0, 18],
    "damage_stopped": [0, 0],
    "dice": [{"player": 0, "actual": 11, "expected": 11.5}, {"player": 1, "actual": 10, "expected": 13.0}]
  }
}

export default fixture
