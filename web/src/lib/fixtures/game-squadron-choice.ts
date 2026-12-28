// Made by tests/web/test_fixtures.py from the real server: do not edit. To make it again:
//   ARMADA_WRITE_FIXTURES=1 .venv/bin/pytest -q tests/web/test_fixtures.py
import type { ServerMessageOf } from '../types'

const fixture: ServerMessageOf<'game'> = {
  "type": "game",
  "view": {
    "scene": {
      "game_over": false,
      "result": null,
      "play_area": {"width": 914.4, "depth": 914.4},
      "obstacles": [
        {
          "name": "station",
          "kind": "station",
          "pieces": [],
          "circle": [[515.9228077900028, 414.16898006592334], 40.0]
        },
        {
          "name": "asteroid_field_1",
          "kind": "asteroid",
          "pieces": [
            [
              [245.23980006414226, 656.226836082585],
              [327.32090737493, 597.1701529498952],
              [370.25235610449255, 636.9431426537249],
              [312.81633389057424, 700.1974180210253],
              [259.0792390131829, 694.0880290058908]
            ]
          ],
          "circle": null
        },
        {
          "name": "debris_field_1",
          "kind": "debris",
          "pieces": [
            [
              [723.3277988371983, 249.7404393506393],
              [701.9339934944273, 296.0254811347365],
              [651.6098862569125, 271.6844821670049],
              [679.9899506780619, 224.3075685544507]
            ],
            [
              [701.9339934944273, 296.0254811347365],
              [660.3448608845684, 327.5745547940306],
              [626.9404654287707, 297.0107467159674],
              [651.6098862569125, 271.6844821670049]
            ]
          ],
          "circle": null
        }
      ],
      "round": 1,
      "phase": "squadron",
      "first_player": 1,
      "turn_player": 1,
      "players": [{"index": 0, "score": 0, "pass_tokens": 0}, {"index": 1, "score": 0, "pass_tokens": 0}],
      "ships": [
        {
          "uid": 0,
          "owner": 0,
          "card_id": "victory-ii-class-star-destroyer",
          "art": "victory",
          "name": "Victory II-class Star Destroyer",
          "pose": [267.5906889740797, 162.4874262222583, 1.590258666977106],
          "speed": 1,
          "shields": [["front", 3], ["left", 3], ["right", 3], ["rear", 1]],
          "tokens": [["brace", "ready"], ["redirect", "ready"], ["redirect", "ready"]],
          "dials": null,
          "dial_count": 2,
          "revealed_dial": null,
          "command_tokens": [],
          "faceup": [],
          "facedown_count": 0,
          "destroyed": false,
          "activated": true,
          "base": [
            [300.0772400235963, 112.11010988933768],
            [298.09220664659455, 214.0907925821506],
            [235.10413792456308, 212.86474255517894],
            [237.08917130156482, 110.88405986236603]
          ],
          "zones": [
            [
              "front",
              [
                [267.52012298363843, 166.11273951092633],
                [296.56825390556565, 189.61449931615317],
                [296.1315076404022, 212.05224912980125],
                [237.14268137691238, 210.90404354898655],
                [237.5794276420758, 188.46629373533847]
              ]
            ],
            [
              "left",
              [
                [267.52012298363843, 166.11273951092633],
                [237.5794276420758, 188.46629373533847],
                [238.63219593190217, 134.38053872602075]
              ]
            ],
            [
              "right",
              [
                [267.52012298363843, 166.11273951092633],
                [297.62292938432284, 135.43076286660116],
                [296.56825390556565, 189.61449931615317]
              ]
            ],
            [
              "rear",
              [
                [267.52012298363843, 166.11273951092633],
                [238.63219593190217, 134.38053872602075],
                [239.04987030775715, 112.92260331471533],
                [298.038696571247, 114.07080889553006],
                [297.62292938432284, 135.43076286660116]
              ]
            ]
          ],
          "arcs": [
            [
              "front",
              [
                [98735.76053629626, 79833.09513011035],
                [98302.54099859287, 102089.66004368759],
                [-101659.58192849126, 98197.43773584106],
                [-101226.36239078786, 75940.87282226382],
                [267.5201229836384, 166.1127395109302]
              ]
            ],
            [
              "left",
              [
                [267.5201229836384, 166.1127395109302],
                [-101226.36239078786, 75940.87282226382],
                [-97767.35962064471, -101764.68519124307],
                [-92432.30829432848, -101660.83949545915]
              ]
            ],
            [
              "right",
              [
                [102194.76330643942, -97872.46288339654],
                [98735.76053629626, 79833.09513011036],
                [267.52012298360927, 166.11273951092963],
                [96563.01602358017, -97982.08370600849]
              ]
            ],
            [
              "rear",
              [
                [267.5201229836241, 166.11273951091536],
                [-92432.30829432848, -101660.83949545915],
                [96563.01602358016, -97982.08370600849]
              ]
            ]
          ],
          "targeting": [
            ["front", [266.83544215746514, 201.2880765550297]],
            ["left", [247.7952368056481, 160.82787042405903]],
            ["right", [287.43572805471325, 161.59946457436655]],
            ["rear", [268.37072924679524, 122.41301716644138]]
          ],
          "title": "Victory II-class Star Destroyer",
          "class_title": "Victory II-class Star Destroyer",
          "given_name": null,
          "number": 1,
          "hull": 8,
          "command": 3,
          "raid_tokens": [],
          "max_shields": [["front", 3], ["left", 3], ["right", 3], ["rear", 1]]
        },
        {
          "uid": 1,
          "owner": 1,
          "card_id": "nebulon-b-escort-frigate",
          "art": "nebulon-b",
          "name": "Nebulon-B Escort Frigate",
          "pose": [508.59435206892266, 592.2248045293827, -2.2189849842775313],
          "speed": 3,
          "shields": [["front", 3], ["left", 1], ["right", 1], ["rear", 2]],
          "tokens": [["evade", "ready"], ["brace", "ready"], ["brace", "ready"]],
          "dials": ["squadron"],
          "dial_count": 1,
          "revealed_dial": null,
          "command_tokens": [],
          "faceup": [],
          "facedown_count": 0,
          "destroyed": false,
          "activated": true,
          "base": [
            [512.8879020760115, 633.5051319061929],
            [470.0221183119661, 576.9054447843182],
            [504.3008020618339, 550.9444771525725],
            [547.1665858258792, 607.5441642744472]
          ],
          "zones": [
            [
              "front",
              [
                [508.7808918828173, 592.0835285659914],
                [473.9432014456415, 576.444659521092],
                [503.16777228913344, 554.3114252564454]
              ]
            ],
            [
              "left",
              [
                [508.7808918828173, 592.0835285659914],
                [503.16777228913344, 554.3114252564454],
                [503.91393154471194, 553.7463214028801],
                [544.3647415755717, 607.1572937573253],
                [543.6496722889756, 607.6988516169921]
              ]
            ],
            [
              "right",
              [
                [508.7808918828173, 592.0835285659914],
                [514.3629215075188, 629.8791778694358],
                [513.2747725931334, 630.7032876558853],
                [472.8239625622737, 577.2923153014401],
                [473.9432014456415, 576.444659521092]
              ]
            ],
            [
              "rear",
              [
                [508.7808918828173, 592.0835285659914],
                [543.6496722889756, 607.6988516169921],
                [514.3629215075188, 629.8791778694358]
              ]
            ]
          ],
          "arcs": [
            [
              "front",
              [
                [-103484.32489073151, -46091.10765023791],
                [-16246.799984785503, -112160.46366410807],
                [508.7808918828147, 592.0835285659933]
              ]
            ],
            [
              "left",
              [
                [-16246.799984785503, -112160.46366410807],
                [19852.120208166598, -139499.98771085092],
                [140600.80686744925, 19935.750660627054],
                [104594.69255205666, 47204.988158418986],
                [508.7808918828147, 592.0835285659933]
              ]
            ],
            [
              "right",
              [
                [-18834.931504028747, 140684.4373199097],
                [-139583.6181633114, -18751.30105156829],
                [-103484.32489073151, -46091.10765023791],
                [508.78089188283803, 592.0835285660121],
                [17171.555890991614, 113414.917270191]
              ]
            ],
            [
              "rear",
              [
                [508.78089188283803, 592.0835285660121],
                [104594.69255205666, 47204.988158418986],
                [17171.555890991614, 113414.917270191]
              ]
            ]
          ],
          "targeting": [
            ["front", [492.04997076630104, 570.3797168364147]],
            ["left", [517.6726230117946, 585.3493743110032]],
            ["right", [499.5160811260507, 599.1002347477622]],
            ["rear", [525.4218890417603, 614.4437690288319]]
          ],
          "title": "Nebulon-B Escort Frigate 1",
          "class_title": "Nebulon-B Escort Frigate 1",
          "given_name": null,
          "number": 1,
          "hull": 5,
          "command": 2,
          "raid_tokens": [],
          "max_shields": [["front", 3], ["left", 1], ["right", 1], ["rear", 2]]
        },
        {
          "uid": 2,
          "owner": 1,
          "card_id": "nebulon-b-escort-frigate",
          "art": "nebulon-b",
          "name": "Nebulon-B Escort Frigate",
          "pose": [674.1613424998916, 670.9961260213738, -1.6682094703705515],
          "speed": 2,
          "shields": [["front", 3], ["left", 1], ["right", 1], ["rear", 2]],
          "tokens": [["evade", "ready"], ["brace", "ready"], ["brace", "ready"]],
          "dials": ["squadron"],
          "dial_count": 1,
          "revealed_dial": null,
          "command_tokens": [],
          "faceup": [],
          "facedown_count": 0,
          "destroyed": false,
          "activated": true,
          "base": [
            [656.215971970049, 708.418895514647],
            [649.3105721378207, 637.7555000884644],
            [692.1067130297341, 633.5733565281006],
            [699.0121128619625, 704.2367519542832]
          ],
          "zones": [
            [
              "front",
              [
                [674.3942331270708, 670.9733673796733],
                [652.8929523870485, 639.4149481141468],
                [689.3791506451311, 635.8494275810554]
              ]
            ],
            [
              "left",
              [
                [674.3942331270708, 670.9733673796733],
                [689.3791506451311, 635.8494275810554],
                [690.310713153848, 635.758393014253],
                [696.8270763758102, 702.4407520783973],
                [695.934328971623, 702.5279935382496]
              ]
            ],
            [
              "right",
              [
                [674.3942331270708, 670.9733673796733],
                [659.3705005044808, 706.1011002852412],
                [658.0119718459351, 706.2338590284946],
                [651.495608623973, 639.5514999643503],
                [652.8929523870485, 639.4149481141468]
              ]
            ],
            [
              "rear",
              [
                [674.3942331270708, 670.9733673796733],
                [695.934328971623, 702.5279935382496],
                [659.3705005044808, 706.1011002852412]
              ]
            ]
          ],
          "arcs": [
            [
              "front",
              [
                [-63508.53334902901, -93533.26324613192],
                [45405.49130196356, -104176.60812103185],
                [674.3942331270677, 670.9733673796735]
              ]
            ],
            [
              "left",
              [
                [45405.49130196356, -104176.60812103185],
                [90474.15513680168, -108580.82818159997],
                [109925.98565012123, 90470.98992032316],
                [64973.18779895439, 94863.88727357755],
                [674.3942331270677, 670.9733673796735]
              ]
            ],
            [
              "right",
              [
                [-89125.83245180189, 109922.82043364272],
                [-108577.66296512145, -89128.99766828041],
                [-63508.53334902901, -93533.26324613192],
                [674.3942331270777, 670.9733673797018],
                [-44172.5688193807, 105529.87756310492]
              ]
            ],
            [
              "rear",
              [
                [674.3942331270777, 670.9733673797018],
                [64973.18779895439, 94863.88727357755],
                [-44172.5688193807, 105529.87756310492]
              ]
            ]
          ],
          "targeting": [
            ["front", [671.4961499421091, 643.7230411641389]],
            ["left", [685.4953530226151, 669.8885387919454]],
            ["right", [662.8273319771681, 672.1037132508022]],
            ["rear", [676.8721496002278, 698.7359873920578]]
          ],
          "title": "Nebulon-B Escort Frigate 2",
          "class_title": "Nebulon-B Escort Frigate 2",
          "given_name": null,
          "number": 2,
          "hull": 5,
          "command": 2,
          "raid_tokens": [],
          "max_shields": [["front", 3], ["left", 1], ["right", 1], ["rear", 2]]
        }
      ],
      "pending": {
        "type": "decision",
        "player": 1,
        "kind": "activate_squadron",
        "prompt": "activate a squadron",
        "context": [["activation", 1], ["of", 2]],
        "options": [
          {
            "index": 0,
            "label": "activate squadron 7",
            "payload": ["squadron", 7],
            "kind": "squadron",
            "squadron": 7
          },
          {
            "index": 1,
            "label": "activate squadron 8",
            "payload": ["squadron", 8],
            "kind": "squadron",
            "squadron": 8
          },
          {
            "index": 2,
            "label": "activate squadron 9",
            "payload": ["squadron", 9],
            "kind": "squadron",
            "squadron": 9
          }
        ],
        "hidden": false,
        "is_course": false,
        "ship": null,
        "open": false,
        "spot": null
      },
      "events": [
        {"kind": "dial_set", "data": [1, "repair"]},
        {"kind": "dial_set", "data": [1, "squadron"]},
        {"kind": "dial_set", "data": [2, "navigate"]},
        {"kind": "dial_set", "data": [2, "squadron"]},
        {"kind": "dial_set", "data": [0]},
        {"kind": "dial_set", "data": [0]},
        {"kind": "dial_set", "data": [0]},
        {"kind": "dial_revealed", "data": [1, "repair"]},
        {"kind": "dial_revealed", "data": [2, "navigate"]},
        {"kind": "dial_revealed", "data": [0, "repair"]}
      ],
      "trace": {
        "ship": 0,
        "start": [
          [301.24490671595026, 52.12147301121248],
          [299.2598733389485, 154.1021557040254],
          [236.27180461691705, 152.87610567705372],
          [238.2568379939188, 50.89542298424082]
        ],
        "tool": [
          [
            [324.25513870483405, 154.5886834925062],
            [323.0874720124801, 214.57732037063144],
            [298.09220664659455, 214.0907925821506],
            [299.2598733389485, 154.10215570402536]
          ]
        ],
        "planned": [
          [300.0772400235963, 112.11010988933768],
          [298.09220664659455, 214.0907925821506],
          [235.10413792456308, 212.86474255517894],
          [237.08917130156482, 110.88405986236603]
        ],
        "actual": [
          [300.0772400235963, 112.11010988933768],
          [298.09220664659455, 214.0907925821506],
          [235.10413792456308, 212.86474255517894],
          [237.08917130156482, 110.88405986236603]
        ],
        "differs": false
      },
      "rules": {
        "rounds": 6,
        "phases": ["command", "ship", "squadron", "status"],
        "hull_zones": ["front", "right", "rear", "left"]
      },
      "measures": {
        "range_ruler": {"close_mm": 123.5, "medium_mm": 186.5, "long_mm": 304.8},
        "distance_band_end_mm": [76.5, 124.5, 185.5, 245.0, 304.8],
        "maneuver_tool": {
          "start_length_mm": 60.0,
          "segment_lengths_mm": [60.0, 60.0, 60.0],
          "segment_width_mm": 25.0,
          "click_deg": 22.5,
          "notch_from_front_mm": 0.0,
          "final_heading": "after_joint"
        }
      },
      "attack": null,
      "squadrons": [
        {
          "uid": 3,
          "owner": 0,
          "card_id": "mandalorian-gauntlet-fighter",
          "type": "mandalorian-gauntlet",
          "name": "Mandalorian Gauntlet Fighter",
          "number": 1,
          "title": "Mandalorian Gauntlet Fighter 1",
          "centre": [355.9457556799753, 93.2712970158908],
          "radius": 17.3,
          "hull": 7,
          "max_hull": 7,
          "tokens": [],
          "activated": false,
          "destroyed": false,
          "engaged": []
        },
        {
          "uid": 4,
          "owner": 0,
          "card_id": "mandalorian-gauntlet-fighter",
          "type": "mandalorian-gauntlet",
          "name": "Mandalorian Gauntlet Fighter",
          "number": 2,
          "title": "Mandalorian Gauntlet Fighter 2",
          "centre": [323.5704983079441, 292.39625989883825],
          "radius": 17.3,
          "hull": 7,
          "max_hull": 7,
          "tokens": [],
          "activated": false,
          "destroyed": false,
          "engaged": []
        },
        {
          "uid": 5,
          "owner": 0,
          "card_id": "tie-interceptor-squadron",
          "type": "tie-interceptor",
          "name": "TIE Interceptor Squadron",
          "number": 3,
          "title": "TIE Interceptor Squadron",
          "centre": [276.206874215267, 243.90150491444405],
          "radius": 17.3,
          "hull": 3,
          "max_hull": 3,
          "tokens": [],
          "activated": false,
          "destroyed": false,
          "engaged": []
        },
        {
          "uid": 6,
          "owner": 0,
          "card_id": "tie-fighter-squadron",
          "type": "tie-fighter",
          "name": "TIE Fighter Squadron",
          "number": 4,
          "title": "TIE Fighter Squadron",
          "centre": [146.15642542426178, 120.54937775051944],
          "radius": 17.3,
          "hull": 3,
          "max_hull": 3,
          "tokens": [],
          "activated": false,
          "destroyed": false,
          "engaged": []
        },
        {
          "uid": 7,
          "owner": 1,
          "card_id": "corran-horn",
          "type": "e-wing",
          "name": "Corran Horn",
          "number": 1,
          "title": "Corran Horn",
          "centre": [470.87159614599625, 672.5230515708381],
          "radius": 17.3,
          "hull": 5,
          "max_hull": 5,
          "tokens": [["brace", "ready"], ["brace", "ready"]],
          "activated": false,
          "destroyed": false,
          "engaged": []
        },
        {
          "uid": 8,
          "owner": 1,
          "card_id": "x-wing-squadron",
          "type": "x-wing",
          "name": "X-wing Squadron",
          "number": 2,
          "title": "X-wing Squadron",
          "centre": [849.5552707284569, 862.2974350212295],
          "radius": 17.3,
          "hull": 5,
          "max_hull": 5,
          "tokens": [],
          "activated": false,
          "destroyed": false,
          "engaged": []
        },
        {
          "uid": 9,
          "owner": 1,
          "card_id": "y-wing-squadron",
          "type": "y-wing",
          "name": "Y-wing Squadron",
          "number": 3,
          "title": "Y-wing Squadron",
          "centre": [602.1467277278658, 761.633134252404],
          "radius": 17.3,
          "hull": 6,
          "max_hull": 6,
          "tokens": [],
          "activated": false,
          "destroyed": false,
          "engaged": []
        }
      ]
    },
    "log": [
      {
        "kind": "ship_moved",
        "round": 1,
        "phase": "ship",
        "ship": 0,
        "speed": 1,
        "from": [268.75835566643366, 102.4987893441331, 1.590258666977106],
        "to": [267.5906889740797, 162.4874262222583, 1.590258666977106]
      },
      {"kind": "phase_started", "round": 1, "phase": "squadron"}
    ],
    "log_from": 22,
    "answered": 28,
    "seats": ["human", "human"],
    "you": 1
  },
  "clock": null
}

export default fixture
