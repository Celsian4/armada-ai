// Made by tests/web/test_fixtures.py from the real server: do not edit. To make it again:
//   ARMADA_WRITE_FIXTURES=1 .venv/bin/pytest -q tests/web/test_fixtures.py
import type { Catalog } from '../types'

const fixture: Catalog = {
  "cards": [
    {
      "id": "cr90-corvette-a",
      "name": "CR90 Corvette A",
      "kind": "ship",
      "faction": "Rebel Alliance",
      "points": 44,
      "size": "small",
      "hull": 4,
      "command": 1,
      "squadron": 1,
      "engineering": 2,
      "shields": {"front": 2, "left": 2, "right": 2, "rear": 1},
      "battery": {"front": [2, 1, 0], "left": [1, 1, 0], "right": [1, 1, 0], "rear": [1, 0, 0]},
      "anti_squadron": [0, 1, 0],
      "speed_chart": {"1": [2], "2": [1, 2], "3": [0, 1, 2], "4": [0, 1, 1, 2]},
      "defense_tokens": ["evade", "evade", "redirect"],
      "base_mm": [43.0, 71.0],
      "dice_colors": ["red", "blue", "black"]
    },
    {
      "id": "nebulon-b-escort-frigate",
      "name": "Nebulon-B Escort Frigate",
      "kind": "ship",
      "faction": "Rebel Alliance",
      "points": 57,
      "size": "small",
      "hull": 5,
      "command": 2,
      "squadron": 2,
      "engineering": 3,
      "shields": {"front": 3, "left": 1, "right": 1, "rear": 2},
      "battery": {"front": [3, 0, 0], "left": [1, 1, 0], "right": [1, 1, 0], "rear": [2, 0, 0]},
      "anti_squadron": [0, 2, 0],
      "speed_chart": {"1": [1], "2": [1, 1], "3": [0, 1, 2]},
      "defense_tokens": ["evade", "brace", "brace"],
      "base_mm": [43.0, 71.0],
      "dice_colors": ["red", "blue", "black"]
    },
    {
      "id": "victory-ii-class-star-destroyer",
      "name": "Victory II-class Star Destroyer",
      "kind": "ship",
      "faction": "Galactic Empire",
      "points": 85,
      "size": "medium",
      "hull": 8,
      "command": 3,
      "squadron": 3,
      "engineering": 4,
      "shields": {"front": 3, "left": 3, "right": 3, "rear": 1},
      "battery": {"front": [3, 3, 0], "left": [2, 1, 0], "right": [2, 1, 0], "rear": [2, 0, 0]},
      "anti_squadron": [0, 1, 0],
      "speed_chart": {"1": [1], "2": [0, 1]},
      "defense_tokens": ["brace", "redirect", "redirect"],
      "base_mm": [63.0, 102.0],
      "dice_colors": ["red", "blue", "black"]
    }
  ],
  "fleet_rules": {
    "amg-1.6.0": {"one_faction": true, "factions": ["Galactic Empire", "Rebel Alliance"]},
    "tournament-2025": {"one_faction": true, "factions": ["Galactic Empire", "Rebel Alliance"]}
  }
}

export default fixture
