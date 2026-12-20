// Made by tests/web/test_fixtures.py from the real server: do not edit. To make it again:
//   ARMADA_WRITE_FIXTURES=1 .venv/bin/pytest -q tests/web/test_fixtures.py
import type { ServerMessageOf } from '../types'

const fixture: ServerMessageOf<'setup'> = {
  "type": "setup",
  "setup": {
    "play_area": {"width_mm": 914.4, "depth_mm": 914.4},
    "zones": [
      [[0.0, 0.0], [914.4, 0.0], [914.4, 185.5], [0.0, 185.5]],
      [[0.0, 728.9], [914.4, 728.9], [914.4, 914.4], [0.0, 914.4]]
    ],
    "obstacles": [
      {
        "name": "station",
        "kind": "station",
        "pieces": [],
        "circle": [[281.00299408657185, 650.4080990851515], 40.0]
      },
      {
        "name": "asteroid_field_1",
        "kind": "asteroid",
        "pieces": [
          [
            [548.9184559181504, 686.5843770773419],
            [617.6053499864485, 612.3744681483425],
            [667.5930832205264, 642.8084380852184],
            [623.8936779584315, 716.2275226595932],
            [570.0156010595874, 720.9342019223268]
          ]
        ],
        "circle": null
      },
      {
        "name": "debris_field_1",
        "kind": "debris",
        "pieces": [
          [
            [514.7873625185852, 345.46244970458065],
            [482.2438557167554, 384.71700568269944],
            [439.840659871545, 348.2894202272684],
            [479.4168851940677, 309.7703030356593]
          ],
          [
            [482.2438557167554, 384.71700568269944],
            [433.9571495794675, 404.5511683928117],
            [409.50346942924426, 366.4458206433084],
            [439.840659871545, 348.2894202272684]
          ]
        ],
        "circle": null
      }
    ],
    "ships": [
      {
        "card_id": "nebulon-b-escort-frigate",
        "name": "Nebulon-B Escort Frigate",
        "owner": 1,
        "x": 324.29905895433535,
        "y": 783.2438749296396,
        "heading_deg": -98.792411573866,
        "speed": 3,
        "base": [
          [308.4780640687523, 821.6130829072661],
          [297.62536254844184, 751.4474298445955],
          [340.1200538399184, 744.8746669520131],
          [350.97275536022886, 815.0403200146836]
        ]
      }
    ],
    "first_player": 1,
    "to_place": 0,
    "next": {
      "player": 0,
      "index": 0,
      "card_id": "victory-ii-class-star-destroyer",
      "name": "Victory II-class Star Destroyer",
      "base_size": "medium",
      "base_mm": {"width_mm": 63.0, "length_mm": 102.0},
      "speeds": [1, 2]
    },
    "unplaced": [
      ["victory-ii-class-star-destroyer", "victory-ii-class-star-destroyer"],
      ["nebulon-b-escort-frigate", "nebulon-b-escort-frigate"]
    ],
    "done": false
  }
}

export default fixture
