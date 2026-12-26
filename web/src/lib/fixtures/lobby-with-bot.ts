// Made by tests/web/test_fixtures.py from the real server: do not edit. To make it again:
//   ARMADA_WRITE_FIXTURES=1 .venv/bin/pytest -q tests/web/test_fixtures.py
import type { ServerMessageOf } from '../types'

const fixture: ServerMessageOf<'lobby'> = {
  "type": "lobby",
  "lobby": {
    "passcode": "UKHVNW",
    "stage": "fleets",
    "settings": {"ruleset": "amg-1.6.0", "points_limit": 180, "play_area": "core", "features": {"damage_effects": true, "scatter_token": true, "contain_token": true, "salvo_token": true, "flotillas": true}},
    "seats": [
      {
        "taken": true,
        "name": "Ada",
        "is_you": true,
        "host": true,
        "is_bot": false,
        "bot": null,
        "faction": "",
        "ready": false,
        "ships": 0,
        "points": 0,
        "fleet": []
      },
      {
        "taken": true,
        "name": "random",
        "is_you": false,
        "host": false,
        "is_bot": true,
        "bot": "random",
        "faction": "Rebel Alliance",
        "ready": true,
        "ships": 3,
        "points": 171
      }
    ],
    "is_host": true,
    "problems": [
      "'' is not a side in this game; choose one of: Galactic Empire, Rebel Alliance.",
      "A fleet needs at least one ship."
    ]
  }
}

export default fixture
