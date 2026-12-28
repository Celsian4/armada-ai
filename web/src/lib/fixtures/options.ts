// Made by tests/web/test_fixtures.py from the real server: do not edit. To make it again:
//   ARMADA_WRITE_FIXTURES=1 .venv/bin/pytest -q tests/web/test_fixtures.py
import type { Options } from '../types'

const fixture: Options = {
  "rulesets": [
    {"id": "amg-1.6.0", "title": "Rules Reference 1.6.0 with Errata 5.5"},
    {"id": "tournament-2025", "title": "Tournament Regulations v4.0 over Rules Reference 1.6.0"}
  ],
  "default_ruleset": "amg-1.6.0",
  "factions": {
    "amg-1.6.0": [
      {"id": "Galactic Empire", "name": "Galactic Empire"},
      {"id": "Rebel Alliance", "name": "Rebel Alliance"},
      {"id": "Galactic Republic", "name": "Galactic Republic"},
      {"id": "Separatist Alliance", "name": "Separatist Alliance"}
    ],
    "tournament-2025": [
      {"id": "Galactic Empire", "name": "Galactic Empire"},
      {"id": "Rebel Alliance", "name": "Rebel Alliance"},
      {"id": "Galactic Republic", "name": "Galactic Republic"},
      {"id": "Separatist Alliance", "name": "Separatist Alliance"}
    ]
  },
  "features": {
    "amg-1.6.0": [
      {
        "name": "contain_token",
        "title": "Contain defense token",
        "description": "A defender may spend contain to prevent the standard critical effect. Off: the token cannot be spent.",
        "default": true
      },
      {
        "name": "damage_effects",
        "title": "Damage card effects",
        "description": "Face-up damage cards apply their printed effects. Off: they only count as damage.",
        "default": true
      },
      {
        "name": "flotillas",
        "title": "Flotilla overlaps",
        "description": "When a flotilla overlaps a ship or is overlapped, only flotillas are dealt damage. Off: both ships are.",
        "default": true
      },
      {
        "name": "salvo_token",
        "title": "Salvo defense token",
        "description": "A defender may spend salvo to shoot back with its rear battery after the attack. Off: the token cannot be spent.",
        "default": true
      },
      {
        "name": "scatter_token",
        "title": "Scatter defense token",
        "description": "A defender may spend scatter to cancel all attack dice. Off: the token cannot be spent.",
        "default": true
      },
      {
        "name": "squadrons",
        "title": "Squadrons",
        "description": "Fleets may hold squadrons, with the Squadron phase and command. Off: ships only.",
        "default": true
      }
    ],
    "tournament-2025": [
      {
        "name": "contain_token",
        "title": "Contain defense token",
        "description": "A defender may spend contain to prevent the standard critical effect. Off: the token cannot be spent.",
        "default": true
      },
      {
        "name": "damage_effects",
        "title": "Damage card effects",
        "description": "Face-up damage cards apply their printed effects. Off: they only count as damage.",
        "default": true
      },
      {
        "name": "flotillas",
        "title": "Flotilla overlaps",
        "description": "When a flotilla overlaps a ship or is overlapped, only flotillas are dealt damage. Off: both ships are.",
        "default": true
      },
      {
        "name": "salvo_token",
        "title": "Salvo defense token",
        "description": "A defender may spend salvo to shoot back with its rear battery after the attack. Off: the token cannot be spent.",
        "default": true
      },
      {
        "name": "scatter_token",
        "title": "Scatter defense token",
        "description": "A defender may spend scatter to cancel all attack dice. Off: the token cannot be spent.",
        "default": true
      },
      {
        "name": "squadrons",
        "title": "Squadrons",
        "description": "Fleets may hold squadrons, with the Squadron phase and command. Off: ships only.",
        "default": true
      }
    ]
  },
  "defaults": {"points": 400, "play_area": "standard", "bot": "beginner", "bot_style": "neutral"},
  "points": {"presets": [180, 400, 500], "min": 100, "max": 1000},
  "play_areas": {
    "presets": [
      {"name": "core", "label": "Core set", "width_in": 36.0, "length_in": 36.0},
      {"name": "standard", "label": "Standard", "width_in": 72.0, "length_in": 36.0}
    ],
    "custom": {"min_in": 36, "max_in": 72}
  },
  "bots": [
    {
      "name": "beginner",
      "label": "Beginner",
      "styles": [
        {"name": "beginner@hyperpassive", "style": "hyperpassive", "label": "Hyperpassive"},
        {"name": "beginner@passive", "style": "passive", "label": "Passive"},
        {"name": "beginner@neutral", "style": "neutral", "label": "Neutral"},
        {"name": "beginner@aggressive", "style": "aggressive", "label": "Aggressive"},
        {"name": "beginner@hyperaggressive", "style": "hyperaggressive", "label": "Hyperaggressive"}
      ]
    },
    {"name": "medium", "label": "Medium", "styles": []},
    {"name": "hard", "label": "Hard", "styles": []}
  ],
  "bot_labels": {
    "random": "Random",
    "habit": "Habit",
    "beginner": "Beginner",
    "medium": "Medium",
    "hard": "Hard",
    "habit_random_squadrons": "Habit (random squadrons)"
  },
  "move_timer": {"presets": [60, 120, 180, 300], "min": 30, "max": 1800, "default": 0, "warn": 15},
  "name_max_chars": 24,
  "ship_name_max_chars": 24,
  "passcode_length": 6,
  "passcode_alphabet": "ABCDEFGHJKMNPQRSTUVWXYZ23456789"
}

export default fixture
