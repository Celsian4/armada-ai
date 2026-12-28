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
          "circle": [[476.96545261454276, 408.84813185211806], 40.0]
        },
        {
          "name": "asteroid_field_1",
          "kind": "asteroid",
          "pieces": [
            [
              [295.98945696766026, 498.77589620021155],
              [386.0621988263766, 544.7313221481131],
              [370.34523072722374, 601.1048701451144],
              [287.8186355768692, 578.9833626718548],
              [268.65888846985087, 528.4076363716316]
            ]
          ],
          "circle": null
        },
        {
          "name": "debris_field_1",
          "kind": "debris",
          "pieces": [
            [
              [664.7537238631778, 625.2166955440132],
              [642.2305459967336, 670.9628042178285],
              [592.5189110632523, 645.3942033128067],
              [622.0530382279401, 598.727991417903]
            ],
            [
              [642.2305459967336, 670.9628042178285],
              [599.8797368319593, 701.4817976987556],
              [567.2354235335429, 670.1074640918912],
              [592.5189110632523, 645.3942033128067]
            ]
          ],
          "circle": null
        }
      ],
      "round": 5,
      "phase": "squadron",
      "first_player": 0,
      "turn_player": 0,
      "players": [{"index": 0, "score": 57, "pass_tokens": 0}, {"index": 1, "score": 0, "pass_tokens": 0}],
      "ships": [
        {
          "uid": 0,
          "owner": 0,
          "card_id": "victory-ii-class-star-destroyer",
          "art": "victory",
          "name": "Victory II-class Star Destroyer",
          "pose": [108.84116246313172, 255.26355753463037, 1.4273894545838544],
          "speed": 0,
          "shields": [["front", 3], ["left", 3], ["right", 3], ["rear", 1]],
          "tokens": [["brace", "ready"], ["redirect", "ready"], ["redirect", "ready"]],
          "dials": null,
          "dial_count": 2,
          "revealed_dial": null,
          "command_tokens": ["repair"],
          "faceup": [],
          "facedown_count": 0,
          "destroyed": false,
          "activated": true,
          "base": [
            [132.7291023591935, 200.28523155500326],
            [147.30651780015322, 301.2381857419],
            [84.95322256706996, 310.24188351425744],
            [70.37580712611023, 209.28892932736076]
          ],
          "zones": [
            [
              "front",
              [
                [109.35937529047408, 258.85233608249007],
                [141.83389920621468, 277.33291833646655],
                [145.04121643490114, 299.54454772727377],
                [86.64686058169616, 307.97658214900537],
                [83.43954335300973, 285.76495275819815]
              ]
            ],
            [
              "left",
              [
                [109.35937529047408, 258.85233608249007],
                [83.43954335300973, 285.76495275819815],
                [75.70836819914544, 232.22425658472397]
              ]
            ],
            [
              "right",
              [
                [109.35937529047408, 258.85233608249007],
                [134.08871830026007, 223.69522814818538],
                [141.83389920621468, 277.33291833646655]
              ]
            ],
            [
              "rear",
              [
                [109.35937529047408, 258.85233608249007],
                [75.70836819914544, 232.22425658472397],
                [72.6411084913623, 210.98256734198696],
                [131.0354643445673, 202.55053292025536],
                [134.08871830026007, 223.69522814818538]
              ]
            ]
          ],
          "arcs": [
            [
              "front",
              [
                [110192.49129305524, 62904.893874985915],
                [113373.9094250675, 84937.16428884544],
                [-84573.05956884766, 113520.33182013899],
                [-87754.47770085992, 91488.06140627948],
                [109.35937529047463, 258.8523360824938]
              ]
            ],
            [
              "left",
              [
                [109.35937529047463, 258.8523360824938],
                [-87754.47770085992, 91488.06140627948],
                [-113156.22710014123, -84426.63717377617],
                [-107874.9407044354, -85189.2449297648]
              ]
            ],
            [
              "right",
              [
                [84790.74189377393, -113009.80470506972],
                [110192.49129305524, 62904.89387498593],
                [109.35937529044583, 258.85233608249797],
                [79215.74954790746, -112204.78636597873]
              ]
            ],
            [
              "rear",
              [
                [109.35937529045815, 258.85233608248154],
                [-107874.9407044354, -85189.2449297648],
                [79215.74954790744, -112204.78636597871]
              ]
            ]
          ],
          "targeting": [
            ["front", [114.38744029090392, 293.6731873982097]],
            ["left", [89.03858411928053, 256.8357989078409]],
            ["right", [128.27959125263425, 251.1694717764373]],
            ["rear", [103.11280985818517, 215.59300547855983]]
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
          "pose": [917.7501077980381, 666.3835437400726, -1.0377180087976954],
          "speed": 3,
          "shields": [["front", 3], ["left", 1], ["right", 1], ["rear", 2]],
          "tokens": [],
          "dials": [],
          "dial_count": 0,
          "revealed_dial": null,
          "command_tokens": [],
          "faceup": [],
          "facedown_count": 0,
          "destroyed": true,
          "activated": false,
          "base": [
            [881.1926655179545, 686.0317857463783],
            [917.2739379965176, 624.8832634721018],
            [954.3075500781217, 646.7353017337668],
            [918.2262775995587, 707.8838240080433]
          ],
          "zones": [
            [
              "front",
              [
                [917.9516395475055, 666.5024594831709],
                [919.189248205877, 628.3356253885186],
                [950.7625556224259, 646.9657584739288]
              ]
            ],
            [
              "left",
              [
                [917.9516395475055, 666.5024594831709],
                [950.7625556224259, 646.9657584739288],
                [951.5686826202952, 647.4414214463221],
                [917.5201578870033, 705.1449565502168],
                [916.7476195140451, 704.6891128683397]
              ]
            ],
            [
              "right",
              [
                [917.9516395475055, 666.5024594831709],
                [885.1071348476738, 686.0193412018967],
                [883.931532975781, 685.325666033823],
                [917.980057709073, 627.6221309299284],
                [919.189248205877, 628.3356253885186]
              ]
            ],
            [
              "rear",
              [
                [917.9516395475055, 666.5024594831709],
                [916.7476195140451, 704.6891128683397],
                [885.1071348476738, 686.0193412018967]
              ]
            ]
          ],
          "arcs": [
            [
              "front",
              [
                [4612.305843641538, -113264.34558425545],
                [98860.98469901152, -57652.00801586681],
                [917.9516395475026, 666.5024594831693]
              ]
            ],
            [
              "left",
              [
                [98860.98469901152, -57652.00801586681],
                [137861.12299912138, -34639.602084025195],
                [36223.73573556331, 137609.7564350634],
                [-2676.138012572759, 114656.51256446473],
                [917.9516395475026, 666.5024594831693]
              ]
            ],
            [
              "right",
              [
                [-136025.6227835253, 35972.369171505336],
                [-34388.235519967224, -136276.98934758327],
                [4612.305843641538, -113264.34558425545],
                [917.9516395474941, 666.502459483198],
                [-97125.3459718903, 58925.850873590185]
              ]
            ],
            [
              "rear",
              [
                [917.9516395474941, 666.502459483198],
                [-2676.138012572759, 114656.51256446473],
                [-97125.3459718903, 58925.850873590185]
              ]
            ]
          ],
          "targeting": [
            ["front", [931.6759544139545, 642.7827978825796]],
            ["left", [927.557986272115, 672.1707765708596]],
            ["right", [907.9422293239612, 660.5963109092855]],
            ["rear", [903.5859215089887, 690.3882143432928]]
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
          "pose": [344.2537456460918, 531.9689242279608, -1.7335072265389235],
          "speed": 1,
          "shields": [["front", 3], ["left", 1], ["right", 1], ["rear", 2]],
          "tokens": [["evade", "ready"], ["brace", "ready"], ["brace", "ready"]],
          "dials": ["navigate"],
          "dial_count": 1,
          "revealed_dial": null,
          "command_tokens": ["repair"],
          "faceup": ["compartment_fire", "compartment_fire"],
          "facedown_count": 0,
          "destroyed": false,
          "activated": true,
          "base": [
            [328.7885059618052, 570.4829004120367],
            [317.2869396217485, 500.42068540476424],
            [359.71898533037836, 493.4549480438848],
            [371.22055167043504, 563.5171630511574]
          ],
          "zones": [
            [
              "front",
              [
                [344.4846549180876, 531.9310176572062],
                [320.96996655928194, 501.8428417173416],
                [357.1457525052905, 495.9041456324617]
              ]
            ],
            [
              "left",
              [
                [344.4846549180876, 531.9310176572062],
                [357.1457525052905, 495.9041456324617],
                [358.0693895932737, 495.75251934944345],
                [368.9229803648764, 561.8675673140526],
                [368.03782815555917, 562.0128758352785]
              ]
            ],
            [
              "right",
              [
                [344.4846549180876, 531.9310176572062],
                [331.7850724522187, 567.9642074437432],
                [330.43810169890986, 568.1853291064781],
                [319.5845109273071, 502.0702811418689],
                [320.96996655928194, 501.8428417173416]
              ]
            ],
            [
              "rear",
              [
                [344.4846549180876, 531.9310176572062],
                [368.03782815555917, 562.0128758352785],
                [331.7850724522187, 567.9642074437432]
              ]
            ]
          ],
          "arcs": [
            [
              "front",
              [
                [-69848.61492360626, -89283.51954910294],
                [38138.8058107477, -107010.97054874456],
                [344.48465491808435, 531.9310176572068]
              ]
            ],
            [
              "left",
              [
                [38138.8058107477, -107010.97054874456],
                [82824.04060087969, -114346.59635370036],
                [115222.81902357441, 83011.75577946156],
                [70652.46446826619, 90328.5225939922],
                [344.48465491808435, 531.9310176572068]
              ]
            ],
            [
              "right",
              [
                [-82135.5331095875, 115410.53420215627],
                [-114534.31153228223, -81947.81793100564],
                [-69848.61492360626, -89283.51954910294],
                [344.4846549180962, 531.9310176572343],
                [-37564.71673573532, 108093.69157448412]
              ]
            ],
            [
              "rear",
              [
                [344.4846549180962, 531.9310176572343],
                [70652.46446826619, 90328.5225939922],
                [-37564.71673573532, 108093.69157448412]
              ]
            ]
          ],
          "targeting": [
            ["front", [339.81462702050624, 504.9278696104356]],
            ["left", [355.491330216554, 530.1241377845726]],
            ["right", [333.01616107562955, 533.813710671349]],
            ["rear", [348.76883940707853, 559.4727841812382]]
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
        "kind": "spend_defense_token",
        "prompt": "spend a defense token",
        "context": [
          ["attacker", 4],
          ["attacking_zone", null],
          ["defender", 7],
          ["defending_zone", null],
          ["pool", "pool"],
          ["range", "close"]
        ],
        "options": [
          {"index": 0, "label": "brace", "payload": ["token", 0], "kind": "token", "token_index": 0},
          {"index": 1, "label": "brace", "payload": ["token", 1], "kind": "token", "token_index": 1},
          {"index": 2, "label": "done", "payload": ["done"], "kind": "done"}
        ],
        "hidden": false,
        "is_course": false,
        "ship": null,
        "open": false,
        "spot": null
      },
      "events": [
        {"kind": "dial_set", "data": [0]},
        {"kind": "dial_set", "data": [0]},
        {"kind": "dial_set", "data": [0]},
        {"kind": "dial_set", "data": [1, "concentrate_fire"]},
        {"kind": "dial_set", "data": [1, "squadron"]},
        {"kind": "dial_set", "data": [2, "navigate"]},
        {"kind": "dial_set", "data": [2, "squadron"]},
        {"kind": "dial_revealed", "data": [0, "squadron"]},
        {"kind": "squadron_placed", "data": [6, 0, [71.64586422182542, 208.39827585771073]]},
        {"kind": "dial_revealed", "data": [1, "concentrate_fire"]},
        {"kind": "ship_destroyed", "data": [1]},
        {"kind": "dial_revealed", "data": [2, "navigate"]},
        {"kind": "squadron_activated", "data": [6, false]},
        {
          "kind": "squadron_moved",
          "data": [6, [71.64586422182542, 208.39827585771073], [316.64586372182544, 208.39827585771073]]
        },
        {"kind": "squadron_activated", "data": [4, false]},
        {
          "kind": "squadron_moved",
          "data": [4, [195.58167957517065, 208.26264135589554], [34.47136202969756, 300.44686745332007]]
        },
        {"kind": "squadron_activated", "data": [8, false]},
        {
          "kind": "squadron_moved",
          "data": [8, [210.0494839506909, 783.6239687238008], [277.2154276932102, 720.3326154415007]]
        },
        {"kind": "squadron_activated", "data": [9, false]},
        {
          "kind": "squadron_moved",
          "data": [9, [379.07801211252274, 795.0343434372578], [247.90970455597153, 663.8660358807067]]
        },
        {"kind": "squadron_activated", "data": [3, false]},
        {
          "kind": "squadron_moved",
          "data": [3, [21.957263983950412, 268.1891957347749], [154.4399028253746, 129.85943104853567]]
        },
        {"kind": "squadron_activated", "data": [5, false]},
        {
          "kind": "squadron_moved",
          "data": [5, [148.4743885912941, 95.77757847971272], [311.4827260190274, 242.61087651393015]]
        },
        {"kind": "squadron_activated", "data": [7, false]},
        {
          "kind": "squadron_moved",
          "data": [7, [193.93800956515994, 711.5050793557002], [332.1903458480564, 747.3640699132163]]
        },
        {"kind": "dial_set", "data": [0]},
        {"kind": "dial_set", "data": [2, "concentrate_fire"]},
        {"kind": "dial_revealed", "data": [0, "concentrate_fire"]},
        {"kind": "dial_revealed", "data": [2, "squadron"]},
        {"kind": "squadron_placed", "data": [7, 2, [366.9362250907293, 758.4922371273567]]},
        {"kind": "squadron_activated", "data": [4, false]},
        {
          "kind": "squadron_moved",
          "data": [4, [34.47136202969756, 300.44686745332007], [34.47136202969752, 55.446867953320066]]
        },
        {"kind": "squadron_activated", "data": [3, false]},
        {
          "kind": "squadron_moved",
          "data": [3, [154.4399028253746, 129.85943104853567], [306.31958831622933, 276.82347717014954]]
        },
        {"kind": "squadron_activated", "data": [7, false]},
        {
          "kind": "squadron_moved",
          "data": [7, [366.9362250907293, 758.4922371273567], [540.17738612788, 585.251076090206]]
        },
        {"kind": "squadron_activated", "data": [8, false]},
        {
          "kind": "squadron_moved",
          "data": [8, [277.2154276932102, 720.3326154415007], [408.38373524976134, 851.5009229980519]]
        },
        {"kind": "squadron_activated", "data": [6, false]},
        {
          "kind": "squadron_moved",
          "data": [6, [316.64586372182544, 208.39827585771073], [327.2244517738984, 304.394235564075]]
        },
        {"kind": "squadron_activated", "data": [5, false]},
        {
          "kind": "squadron_moved",
          "data": [5, [311.4827260190274, 242.61087651393015], [95.95657946692108, 458.1370230660365]]
        },
        {"kind": "squadron_activated", "data": [9, false]},
        {
          "kind": "squadron_moved",
          "data": [9, [247.90970455597153, 663.8660358807067], [62.40970505597153, 663.8660358807067]]
        },
        {"kind": "dial_set", "data": [0]},
        {"kind": "dial_set", "data": [2, "repair"]},
        {"kind": "dial_revealed", "data": [0, "repair"]},
        {"kind": "dial_revealed", "data": [2, "concentrate_fire"]},
        {"kind": "squadron_activated", "data": [6, false]},
        {
          "kind": "squadron_moved",
          "data": [6, [327.2244517738984, 304.394235564075], [153.98329073674768, 477.6353966012258]]
        },
        {"kind": "squadron_activated", "data": [5, false]},
        {
          "kind": "squadron_moved",
          "data": [5, [95.95657946692108, 458.1370230660365], [311.4827260190274, 673.6631696181428]]
        },
        {"kind": "squadron_activated", "data": [7, false]},
        {
          "kind": "squadron_moved",
          "data": [7, [540.17738612788, 585.251076090206], [540.17738612788, 340.25107659020597]]
        },
        {"kind": "squadron_activated", "data": [9, false]},
        {
          "kind": "squadron_moved",
          "data": [9, [62.40970505597153, 663.8660358807067], [200.46857352665194, 669.2964963650118]]
        },
        {"kind": "squadron_activated", "data": [3, false]},
        {
          "kind": "squadron_moved",
          "data": [3, [306.31958831622933, 276.82347717014954], [133.07842727907854, 103.58231613299881]]
        },
        {"kind": "squadron_activated", "data": [4, false]},
        {
          "kind": "squadron_moved",
          "data": [4, [34.47136202969752, 55.446867953320066], [279.4713615296975, 55.446867953320066]]
        },
        {"kind": "squadron_activated", "data": [8, false]},
        {
          "kind": "squadron_moved",
          "data": [8, [408.38373524976134, 851.5009229980519], [338.15120778038215, 702.9603741492698]]
        },
        {"kind": "dial_set", "data": [0]},
        {"kind": "dial_set", "data": [2, "squadron"]},
        {"kind": "dial_revealed", "data": [0, "navigate"]},
        {"kind": "dial_revealed", "data": [2, "repair"]},
        {"kind": "damage_card_dealt", "data": [2, "faceup", "compartment_fire"]},
        {"kind": "squadron_activated", "data": [5, false]},
        {"kind": "squadron_damaged", "data": [8, 3, 2]},
        {"kind": "squadron_activated", "data": [4, false]},
        {
          "kind": "squadron_moved",
          "data": [4, [279.4713615296975, 55.446867953320066], [524.4713610296975, 55.446867953320066]]
        },
        {"kind": "squadron_activated", "data": [7, false]},
        {
          "kind": "squadron_moved",
          "data": [7, [540.17738612788, 340.25107659020597], [713.4185471650308, 167.00991555305518]]
        },
        {"kind": "squadron_activated", "data": [9, false]},
        {"kind": "squadron_damaged", "data": [5, 1, 2]},
        {"kind": "squadron_activated", "data": [3, false]},
        {
          "kind": "squadron_moved",
          "data": [3, [133.07842727907854, 103.58231613299881], [378.07842677907854, 103.58231613299881]]
        },
        {"kind": "squadron_activated", "data": [6, false]},
        {
          "kind": "squadron_moved",
          "data": [6, [153.98329073674768, 477.6353966012258], [153.9832907367477, 722.6353961012258]]
        },
        {"kind": "squadron_activated", "data": [8, false]},
        {"kind": "squadron_damaged", "data": [5, 1, 1]},
        {"kind": "dial_set", "data": [0]},
        {"kind": "dial_set", "data": [2, "navigate"]},
        {"kind": "dial_revealed", "data": [0, "repair"]},
        {"kind": "dial_revealed", "data": [2, "squadron"]},
        {"kind": "damage_card_dealt", "data": [2, "faceup", "compartment_fire"]},
        {"kind": "squadron_activated", "data": [5, false]},
        {"kind": "squadron_damaged", "data": [8, 1, 1]},
        {"kind": "squadron_activated", "data": [6, false]},
        {"kind": "squadron_activated", "data": [7, false]},
        {
          "kind": "squadron_moved",
          "data": [7, [713.4185471650308, 167.00991555305518], [540.17738612788, 340.2510765902059]]
        },
        {"kind": "squadron_activated", "data": [9, false]},
        {"kind": "squadron_activated", "data": [4, false]},
        {
          "kind": "squadron_moved",
          "data": [4, [524.4713610296975, 55.446867953320066], [524.4713610296975, 300.44686745332007]]
        }
      ],
      "trace": {
        "ship": 2,
        "start": [
          [338.50813948861366, 629.6904060519853],
          [327.006573148557, 559.6281910447128],
          [369.43861885718684, 552.6624536838335],
          [380.9401851972435, 622.724668691106]
        ],
        "tool": [
          [
            [369.4386188571868, 552.6624536838335],
            [359.71898533037836, 493.4549480438849],
            [384.3887793470236, 489.40510074104805],
            [394.10841287383204, 548.6126063809966]
          ]
        ],
        "planned": [
          [328.7885059618052, 570.4829004120367],
          [317.2869396217485, 500.42068540476424],
          [359.71898533037836, 493.4549480438848],
          [371.22055167043504, 563.5171630511574]
        ],
        "actual": [
          [328.7885059618052, 570.4829004120367],
          [317.2869396217485, 500.42068540476424],
          [359.71898533037836, 493.4549480438848],
          [371.22055167043504, 563.5171630511574]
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
      "attack": {
        "attacker": 4,
        "attacking_zone": null,
        "defender": 7,
        "defending_zone": null,
        "range": "close",
        "obstructed": false,
        "kind": "squadron",
        "pool": [
          {
            "color": "red",
            "face": "crit",
            "icons": {"hit": 0, "crit": 1, "accuracy": 0},
            "spent": false,
            "locked": false
          },
          {
            "color": "blue",
            "face": "hit",
            "icons": {"hit": 1, "crit": 0, "accuracy": 0},
            "spent": false,
            "locked": false
          },
          {
            "color": "blue",
            "face": "hit",
            "icons": {"hit": 1, "crit": 0, "accuracy": 0},
            "spent": false,
            "locked": false
          }
        ],
        "spent_dice": [],
        "locked": [],
        "locked_tokens": [],
        "spent_tokens": [],
        "spent_types": [],
        "critical": null,
        "prevented_criticals": [],
        "damage": null,
        "pool_damage": 2,
        "redirects": []
      },
      "squadrons": [
        {
          "uid": 3,
          "owner": 0,
          "card_id": "mandalorian-gauntlet-fighter",
          "type": "mandalorian-gauntlet",
          "name": "Mandalorian Gauntlet Fighter",
          "number": 1,
          "title": "Mandalorian Gauntlet Fighter 1",
          "centre": [378.07842677907854, 103.58231613299881],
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
          "centre": [524.4713610296975, 300.44686745332007],
          "radius": 17.3,
          "hull": 7,
          "max_hull": 7,
          "tokens": [],
          "activated": false,
          "destroyed": false,
          "engaged": [7]
        },
        {
          "uid": 5,
          "owner": 0,
          "card_id": "tie-interceptor-squadron",
          "type": "tie-interceptor",
          "name": "TIE Interceptor Squadron",
          "number": 3,
          "title": "TIE Interceptor Squadron",
          "centre": [311.4827260190274, 673.6631696181428],
          "radius": 17.3,
          "hull": 1,
          "max_hull": 3,
          "tokens": [],
          "activated": true,
          "destroyed": false,
          "engaged": [8, 9]
        },
        {
          "uid": 6,
          "owner": 0,
          "card_id": "tie-fighter-squadron",
          "type": "tie-fighter",
          "name": "TIE Fighter Squadron",
          "number": 4,
          "title": "TIE Fighter Squadron",
          "centre": [153.9832907367477, 722.6353961012258],
          "radius": 17.3,
          "hull": 3,
          "max_hull": 3,
          "tokens": [],
          "activated": true,
          "destroyed": false,
          "engaged": [9]
        },
        {
          "uid": 7,
          "owner": 1,
          "card_id": "corran-horn",
          "type": "e-wing",
          "name": "Corran Horn",
          "number": 1,
          "title": "Corran Horn",
          "centre": [540.17738612788, 340.2510765902059],
          "radius": 17.3,
          "hull": 5,
          "max_hull": 5,
          "tokens": [["brace", "ready"], ["brace", "ready"]],
          "activated": true,
          "destroyed": false,
          "engaged": [4]
        },
        {
          "uid": 8,
          "owner": 1,
          "card_id": "x-wing-squadron",
          "type": "x-wing",
          "name": "X-wing Squadron",
          "number": 2,
          "title": "X-wing Squadron",
          "centre": [338.15120778038215, 702.9603741492698],
          "radius": 17.3,
          "hull": 1,
          "max_hull": 5,
          "tokens": [],
          "activated": false,
          "destroyed": false,
          "engaged": [5]
        },
        {
          "uid": 9,
          "owner": 1,
          "card_id": "y-wing-squadron",
          "type": "y-wing",
          "name": "Y-wing Squadron",
          "number": 3,
          "title": "Y-wing Squadron",
          "centre": [200.46857352665194, 669.2964963650118],
          "radius": 17.3,
          "hull": 6,
          "max_hull": 6,
          "tokens": [],
          "activated": true,
          "destroyed": false,
          "engaged": [5, 6]
        }
      ]
    },
    "log": [
      {
        "kind": "attack_declared",
        "round": 5,
        "phase": "squadron",
        "attacker": 4,
        "attacking_zone": null,
        "defender": 7,
        "defending_zone": null,
        "range": "close",
        "obstructed": false,
        "attack_kind": "squadron"
      },
      {
        "kind": "dice_rolled",
        "round": 5,
        "phase": "squadron",
        "attacker": 4,
        "pool": [{"color": "red", "face": "crit"}, {"color": "blue", "face": "hit"}, {"color": "blue", "face": "hit"}]
      }
    ],
    "log_from": 169,
    "answered": 192,
    "seats": ["human", "human"],
    "you": 1
  },
  "clock": null
}

export default fixture
