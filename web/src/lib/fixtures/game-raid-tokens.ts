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
      "round": 2,
      "phase": "ship",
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
          "pose": [282.1842764520183, 243.50699244199896, 1.98295774867583],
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
            [331.4765003761737, 209.39648584049976],
            [290.61625097998933, 302.85471190584735],
            [232.89205252786292, 277.6174990434981],
            [273.7523019240473, 184.1592729781506]
          ],
          "zones": [
            [
              "front",
              [
                [280.731734645052, 246.82934075291024],
                [298.57497415264464, 279.6583740599494],
                [289.5849181041234, 300.2210163085624],
                [235.52574812514786, 276.5861661676322],
                [244.5158041736691, 256.02352391901917]
              ]
            ],
            [
              "left",
              [
                [280.731734645052, 246.82934075291024],
                [244.5158041736691, 256.02352391901917],
                [266.18615761813965, 206.4576788481266]
              ]
            ],
            [
              "right",
              [
                [280.731734645052, 246.82934075291024],
                [320.28458548378995, 230.0027357914646],
                [298.57497415264464, 279.6583740599494]
              ]
            ],
            [
              "rear",
              [
                [280.731734645052, 246.82934075291024],
                [266.18615761813965, 206.4576788481266],
                [274.7836347999132, 186.7929685754355],
                [328.84280477888876, 210.42781871636572],
                [320.28458548378995, 230.0027357914646]
              ]
            ]
          ],
          "arcs": [
            [
              "front",
              [
                [60766.28938750156, 111531.68800868213],
                [51848.82806974923, 131928.28685668902],
                [-131402.59558779502, 51810.150785739206],
                [-122485.13427004269, 31413.551937732314],
                [280.73173464505044, 246.82934075291377]
              ]
            ],
            [
              "left",
              [
                [280.73173464505044, 246.82934075291377],
                [-122485.13427004269, 31413.551937732314],
                [-51284.45951684519, -131441.27287180503],
                [-46395.25481886337, -129303.69620553225]
              ]
            ],
            [
              "right",
              [
                [131966.96414069907, -51323.136800855216],
                [60766.28938750156, 111531.68800868216],
                [280.7317346450238, 246.8293407529021],
                [126805.85816644518, -53579.5896156208]
              ]
            ],
            [
              "rear",
              [
                [280.73173464504293, 246.8293407528946],
                [-46395.25481886337, -129303.69620553225],
                [126805.85816644516, -53579.589615620804]
              ]
            ]
          ],
          "targeting": [
            ["front", [266.6381533288112, 279.06509868850884]],
            ["left", [264.5307478658545, 234.39837122594787]],
            ["right", [300.85851009172603, 250.28099052065295]],
            ["rear", [298.2407521019974, 206.78157462679053]]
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
          "revealed_dial": "squadron",
          "command_tokens": [],
          "faceup": [],
          "facedown_count": 0,
          "destroyed": false,
          "activated": false,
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
          "raid_tokens": ["navigate"],
          "max_shields": [["front", 3], ["left", 1], ["right", 1], ["rear", 2]]
        },
        {
          "uid": 2,
          "owner": 1,
          "card_id": "nebulon-b-escort-frigate",
          "art": "nebulon-b",
          "name": "Nebulon-B Escort Frigate",
          "pose": [673.3132864395394, 539.3080005041576, -1.2755103886718273],
          "speed": 2,
          "shields": [["front", 3], ["left", 1], ["right", 1], ["rear", 2]],
          "tokens": [["evade", "ready"], ["brace", "ready"], ["brace", "ready"]],
          "dials": ["repair"],
          "dial_count": 1,
          "revealed_dial": null,
          "command_tokens": [],
          "faceup": [],
          "facedown_count": 0,
          "destroyed": false,
          "activated": true,
          "base": [
            [642.4128520253934, 567.014735299457],
            [663.0748051608538, 499.08768845780463],
            [704.2137208536855, 511.6012657088582],
            [683.551767718225, 579.5283125505105]
          ],
          "zones": [
            [
              "front",
              [
                [673.537158678426, 539.3760976454772],
                [665.7494496844885, 501.99173609381046],
                [700.8227671100515, 512.6602882338947]
              ]
            ],
            [
              "left",
              [
                [673.537158678426, 539.3760976454772],
                [700.8227671100515, 512.6602882338947],
                [701.7182560655978, 512.9326767991735],
                [682.2203566279098, 577.0328477624229],
                [681.362179712178, 576.7718087206973]
              ]
            ],
            [
              "right",
              [
                [673.537158678426, 539.3760976454772],
                [646.2142382069861, 566.0805575335065],
                [644.9083168134811, 565.6833242091417],
                [664.406216251169, 501.58315324589233],
                [665.7494496844885, 501.99173609381046]
              ]
            ],
            [
              "rear",
              [
                [673.537158678426, 539.3760976454772],
                [681.362179712178, 576.7718087206973],
                [646.2142382069861, 566.0805575335065]
              ]
            ]
          ],
          "arcs": [
            [
              "front",
              [
                [-22573.355360538022, -111055.73301180774],
                [82123.11456651584, -79209.30871304884],
                [673.5371586784229, 539.3760976454763]
              ]
            ],
            [
              "left",
              [
                [82123.11456651584, -79209.30871304884],
                [125446.5526908238, -66031.24651525912],
                [67243.86780220282, 125312.5474048884],
                [24031.8089012215, 112168.36438188459],
                [673.5371586784229, 539.3760976454763]
              ]
            ],
            [
              "right",
              [
                [-124099.9261179447, 67109.86251626743],
                [-65897.24122932373, -124233.9314038801],
                [-22573.355360538022, -111055.73301180774],
                [673.5371586784214, 539.3760976455063],
                [-80887.41947248564, 80254.18173355388]
              ]
            ],
            [
              "rear",
              [
                [673.5371586784214, 539.3760976455063],
                [24031.8089012215, 112168.36438188459],
                [-80887.41947248564, 80254.18173355388]
              ]
            ]
          ],
          "targeting": [
            ["front", [681.2879273095538, 513.0910305801885]],
            ["left", [684.2084020653526, 542.6220613817156]],
            ["right", [662.4181708137262, 535.9939396265995]],
            ["rear", [665.2021602734612, 565.9736716248693]]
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
        "kind": "clear_raid_tokens",
        "prompt": "clear raid tokens",
        "context": [["ship", 1]],
        "options": [
          {
            "index": 0,
            "label": "discard the dial: clear all",
            "payload": ["dial"],
            "kind": "choice",
            "choice": "dial"
          },
          {"index": 1, "label": "done", "payload": ["done"], "kind": "done"}
        ],
        "hidden": false,
        "is_course": false,
        "ship": 1,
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
        {"kind": "dial_revealed", "data": [0, "repair"]},
        {"kind": "squadron_activated", "data": [8, false]},
        {
          "kind": "squadron_moved",
          "data": [8, [849.5552707284569, 862.2974350212295], [849.5552707284569, 676.7974355212295]]
        },
        {"kind": "squadron_activated", "data": [7, false]},
        {
          "kind": "squadron_moved",
          "data": [7, [470.87159614599625, 672.5230515708381], [637.4403183646185, 625.1703066986202]]
        },
        {"kind": "squadron_activated", "data": [3, false]},
        {
          "kind": "squadron_moved",
          "data": [3, [355.9457556799753, 93.2712970158908], [312.16012077553376, 224.159745326145]]
        },
        {"kind": "squadron_activated", "data": [4, false]},
        {
          "kind": "squadron_moved",
          "data": [4, [323.5704983079441, 292.39625989883825], [450.1215536562695, 476.9516256512603]]
        },
        {"kind": "raid_token_gained", "data": [1, "navigate"]},
        {"kind": "squadron_activated", "data": [9, false]},
        {
          "kind": "squadron_moved",
          "data": [9, [602.1467277278658, 761.633134252404], [694.6755531731164, 616.4651398583904]]
        },
        {"kind": "squadron_activated", "data": [6, false]},
        {
          "kind": "squadron_moved",
          "data": [6, [146.15642542426178, 120.54937775051944], [391.1564249242618, 120.54937775051944]]
        },
        {"kind": "squadron_activated", "data": [5, false]},
        {
          "kind": "squadron_moved",
          "data": [5, [276.206874215267, 243.90150491444405], [60.68072766316067, 28.37535836233775]]
        },
        {"kind": "dial_set", "data": [1, "squadron"]},
        {"kind": "dial_set", "data": [2, "repair"]},
        {"kind": "dial_set", "data": [0]},
        {"kind": "dial_revealed", "data": [2, "squadron"]},
        {"kind": "squadron_activated", "data": [7, true]},
        {
          "kind": "squadron_moved",
          "data": [7, [637.4403183646185, 625.1703066986202], [635.8495614788318, 626.8885221581203]]
        },
        {"kind": "squadron_activated", "data": [8, true]},
        {
          "kind": "squadron_moved",
          "data": [8, [849.5552707284569, 676.7974355212295], [716.2490745929565, 705.7122747715407]]
        },
        {"kind": "dial_revealed", "data": [0, "squadron"]},
        {"kind": "squadron_placed", "data": [3, 0, [327.84746837753386, 188.92869735290705]]},
        {"kind": "dial_revealed", "data": [1, "squadron"]}
      ],
      "trace": {
        "ship": 0,
        "start": [
          [300.0772400235963, 112.11010988933768],
          [298.09220664659455, 214.0907925821506],
          [235.10413792456308, 212.86474255517894],
          [237.08917130156482, 110.88405986236603]
        ],
        "tool": [
          [
            [235.10413792456308, 212.86474255517894],
            [233.9364712322091, 272.85337943330416],
            [208.94120586632357, 272.3668516448234],
            [210.10887255867755, 212.3782147666981]
          ]
        ],
        "planned": [
          [331.4765003761737, 209.39648584049976],
          [290.61625097998933, 302.85471190584735],
          [232.89205252786292, 277.6174990434981],
          [273.7523019240473, 184.1592729781506]
        ],
        "actual": [
          [331.4765003761737, 209.39648584049976],
          [290.61625097998933, 302.85471190584735],
          [232.89205252786292, 277.6174990434981],
          [273.7523019240473, 184.1592729781506]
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
          "centre": [327.84746837753386, 188.92869735290705],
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
          "centre": [450.1215536562695, 476.9516256512603],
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
          "centre": [60.68072766316067, 28.37535836233775],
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
          "centre": [391.1564249242618, 120.54937775051944],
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
          "centre": [635.8495614788318, 626.8885221581203],
          "radius": 17.3,
          "hull": 5,
          "max_hull": 5,
          "tokens": [["brace", "ready"], ["brace", "ready"]],
          "activated": true,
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
          "centre": [716.2490745929565, 705.7122747715407],
          "radius": 17.3,
          "hull": 5,
          "max_hull": 5,
          "tokens": [],
          "activated": true,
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
          "centre": [694.6755531731164, 616.4651398583904],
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
        "kind": "squadron_placed",
        "round": 2,
        "phase": "ship",
        "squadron": 3,
        "ship": 0,
        "to": [327.84746837753386, 188.92869735290705]
      },
      {"kind": "ship_activated", "round": 2, "phase": "ship", "ship": 1},
      {"kind": "dial_revealed", "round": 2, "phase": "ship", "ship": 1, "command": "squadron"}
    ],
    "log_from": 63,
    "answered": 80,
    "seats": ["human", "human"],
    "you": 1
  },
  "clock": null
}

export default fixture
