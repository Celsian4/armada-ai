// Made by tests/web/test_fixtures.py from the real server: do not edit. To make it again:
//   ARMADA_WRITE_FIXTURES=1 .venv/bin/pytest -q tests/web/test_fixtures.py
import type { ServerMessageOf } from '../types'

const fixture: ServerMessageOf<'lobby'> = {
  "type": "lobby",
  "lobby": {
    "passcode": "UKHVNW",
    "stage": "ended_by_update",
    "settings": {
      "ruleset": "amg-1.6.0",
      "points_limit": 180,
      "play_area": "core",
      "features": {
        "contain_token": true,
        "damage_effects": true,
        "flotillas": true,
        "salvo_token": true,
        "scatter_token": true,
        "squadrons": true
      },
      "move_seconds": null
    },
    "seats": [
      {
        "taken": true,
        "name": "Ada",
        "is_you": true,
        "host": true,
        "is_bot": false,
        "bot": null,
        "faction": "Galactic Empire",
        "ready": true,
        "ships": 2,
        "squadron_count": 0,
        "points": 170,
        "fleet": ["victory-ii-class-star-destroyer", "victory-ii-class-star-destroyer"],
        "squadrons": [],
        "names": ["", ""]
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
        "ships": 2,
        "squadron_count": 4,
        "points": 180,
        "fleet": ["mc80-assault-cruiser", "gr-75-medium-transports"],
        "squadrons": ["x-wing-squadron", "y-wing-squadron", "a-wing-squadron", "b-wing-squadron"],
        "names": ["", ""]
      }
    ],
    "is_host": true,
    "problems": []
  }
}

export default fixture
