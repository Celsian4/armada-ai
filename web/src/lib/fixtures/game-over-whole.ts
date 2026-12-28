// Made by tests/web/test_fixtures.py from the real server: do not edit. To make it again:
//   ARMADA_WRITE_FIXTURES=1 .venv/bin/pytest -q tests/web/test_fixtures.py
import type { ServerMessageOf } from '../types'

const fixture: ServerMessageOf<'game'> = {
  "type": "game",
  "view": {
    "scene": {
      "game_over": true,
      "result": {"scores": [171, 0], "winner": 0, "margin": 171},
      "play_area": {"width": 914.4, "depth": 914.4},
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
      "round": 4,
      "phase": "over",
      "first_player": 1,
      "turn_player": 1,
      "players": [{"index": 0, "score": 171, "pass_tokens": 0}, {"index": 1, "score": 0, "pass_tokens": 0}],
      "ships": [
        {
          "uid": 0,
          "owner": 0,
          "card_id": "victory-ii-class-star-destroyer",
          "art": "victory",
          "name": "Victory II-class Star Destroyer",
          "pose": [281.0548087600606, 359.8254003192776, 1.5211380523367137],
          "speed": 2,
          "shields": [["front", 3], ["left", 3], ["right", 3], ["rear", 1]],
          "tokens": [["brace", "ready"], ["redirect", "ready"], ["redirect", "ready"]],
          "dials": ["concentrate_fire", "concentrate_fire", "navigate"],
          "dial_count": 3,
          "revealed_dial": null,
          "command_tokens": ["squadron"],
          "faceup": [],
          "facedown_count": 1,
          "destroyed": false,
          "activated": false,
          "base": [
            [309.9844468569137, 307.3246761377474],
            [315.0475093812097, 409.1989388240367],
            [252.1251706632075, 412.3261245008078],
            [247.0621081389115, 310.4518618145185]
          ],
          "zones": [
            [
              "front",
              [
                [281.23479566901256, 363.44693048104705],
                [311.83672605188207, 384.88634467178485],
                [312.95069908296296, 407.3006799973309],
                [254.02342948991327, 410.229314202561],
                [252.90945645883238, 387.81497887701494]
              ]
            ],
            [
              "left",
              [
                [281.23479566901256, 363.44693048104705],
                [252.90945645883238, 387.81497887701494],
                [250.2242463577116, 333.785664031157]
              ]
            ],
            [
              "right",
              [
                [281.23479566901256, 363.44693048104705],
                [309.14665143970853, 330.7591506323656],
                [311.83672605188207, 384.88634467178485]
              ]
            ],
            [
              "rear",
              [
                [281.23479566901256, 363.44693048104705],
                [250.2242463577116, 333.785664031157],
                [249.15891843715826, 312.3501206412243],
                [308.08618803020795, 309.4214864359942],
                [309.14665143970853, 330.7591506323656]
              ]
            ]
          ],
          "arcs": [
            [
              "front",
              [
                [104016.59202573514, 73039.42723806671],
                [105121.56972109858, 95272.76673560677],
                [-94631.88652652744, 105200.34031265779],
                [-95736.86422189088, 82967.00081511773],
                [281.2347956690127, 363.4469304810509]
              ]
            ],
            [
              "left",
              [
                [281.2347956690127, 363.4469304810509],
                [-95736.86422189088, 82967.00081511773],
                [-104559.46010357846, -94553.11593496823],
                [-99229.97606885078, -94817.98667050578]
              ]
            ],
            [
              "right",
              [
                [95193.99614404756, -104480.68951201925],
                [104016.59202573514, 73039.42723806672],
                [281.2347956689837, 363.44693048105233],
                [89568.12576421305, -104201.08863211496]
              ]
            ],
            [
              "rear",
              [
                [281.23479566899744, 363.4469304810371],
                [-99229.97606885078, -94817.98667050578],
                [89568.12576421304, -104201.08863211496]
              ]
            ]
          ],
          "targeting": [
            ["front", [282.9811551369516, 398.5855609695669]],
            ["left", [261.19200753311014, 359.5369918959375]],
            ["right", [300.7911326996395, 357.56894971002293]],
            ["rear", [279.0652237394838, 319.7928101526909]]
          ],
          "title": "Victory II-class Star Destroyer 1",
          "class_title": "Victory II-class Star Destroyer 1",
          "given_name": null,
          "number": 1,
          "hull": 8,
          "command": 3,
          "raid_tokens": [],
          "max_shields": [["front", 3], ["left", 3], ["right", 3], ["rear", 1]]
        },
        {
          "uid": 1,
          "owner": 0,
          "card_id": "victory-ii-class-star-destroyer",
          "art": "victory",
          "name": "Victory II-class Star Destroyer",
          "pose": [409.36402854010214, 389.2508911550876, 1.4688424623193603],
          "speed": 1,
          "shields": [["front", 1], ["left", 1], ["right", 2], ["rear", 1]],
          "tokens": [["brace", "ready"], ["redirect", "ready"], ["redirect", "ready"]],
          "dials": ["navigate", "concentrate_fire"],
          "dial_count": 2,
          "revealed_dial": null,
          "command_tokens": [],
          "faceup": [],
          "facedown_count": 0,
          "destroyed": false,
          "activated": true,
          "base": [
            [435.50981176810376, 335.30973785452915],
            [445.8910992383967, 436.7800727828181],
            [383.2182453121005, 443.192044455646],
            [372.8369578418076, 341.72170952735706]
          ],
          "zones": [
            [
              "front",
              [
                [409.7330731319382, 392.8580620810677],
                [441.41384337363706, 412.6685497301058],
                [443.6979301717578, 434.99401302873974],
                [385.00430506617886, 440.9988753890072],
                [382.72021826805815, 418.67341209037323]
              ]
            ],
            [
              "left",
              [
                [409.7330731319382, 392.8580620810677],
                [382.72021826805815, 418.67341209037323],
                [377.2144719249899, 364.85832151899365]
              ]
            ],
            [
              "right",
              [
                [409.7330731319382, 392.8580620810677],
                [435.89812285241106, 358.7559680526186],
                [441.41384337363706, 412.6685497301058]
              ]
            ],
            [
              "rear",
              [
                [409.7330731319382, 392.8580620810677],
                [377.2144719249899, 364.85832151899365],
                [375.0301269084465, 343.5077692814354],
                [433.7237520140254, 337.50290692116795],
                [435.89812285241106, 358.7559680526186]
              ]
            ]
          ],
          "arcs": [
            [
              "front",
              [
                [107802.17457041613, 67547.05348254906],
                [110067.8173604831, 89692.23859507279],
                [-88893.62367537762, 110047.70422309809],
                [-91159.26646544458, 87902.51911057436],
                [409.7330731319386, 392.8580620810715]
              ]
            ],
            [
              "left",
              [
                [409.7330731319386, 392.8580620810715],
                [-91159.26646544458, 87902.51911057436],
                [-109249.0893034029, -88913.73681276263],
                [-103940.73647964727, -89456.82693556644]
              ]
            ],
            [
              "right",
              [
                [89712.35173245781, -109269.20244078792],
                [107802.17457041613, 67547.05348254909],
                [409.7330731319097, 392.8580620810745],
                [84108.78772470792, -108695.90967631887]
              ]
            ],
            [
              "rear",
              [
                [409.73307313192265, 392.85806208105856],
                [-103940.73647964727, -89456.82693556644],
                [84108.7877247079, -108695.90967631887]
              ]
            ]
          ],
          "targeting": [
            ["front", [413.3138030905642, 427.857369173686]],
            ["left", [389.5133061885771, 390.00114052873903]],
            ["right", [428.95542225952613, 385.96587302263924]],
            ["rear", [405.2845896735896, 349.3770287570907]]
          ],
          "title": "Victory II-class Star Destroyer 2",
          "class_title": "Victory II-class Star Destroyer 2",
          "given_name": null,
          "number": 2,
          "hull": 8,
          "command": 3,
          "raid_tokens": [],
          "max_shields": [["front", 3], ["left", 3], ["right", 3], ["rear", 1]]
        },
        {
          "uid": 2,
          "owner": 1,
          "card_id": "nebulon-b-escort-frigate",
          "art": "nebulon-b",
          "name": "Nebulon-B Escort Frigate",
          "pose": [-114.0427755320962, 209.62152929086812, -1.724252857949315],
          "speed": 3,
          "shields": [["front", 3], ["left", 0], ["right", 1], ["rear", 2]],
          "tokens": [],
          "dials": null,
          "dial_count": 0,
          "revealed_dial": null,
          "command_tokens": [],
          "faceup": [],
          "facedown_count": 0,
          "destroyed": true,
          "activated": false,
          "base": [
            [-129.86377041767923, 247.9907372684946],
            [-140.7164719379897, 177.82508420582403],
            [-98.22178064651317, 171.25232131324165],
            [-87.3690791262027, 241.41797437591222]
          ],
          "zones": [
            [
              "front",
              [
                [-113.81152535157979, 209.5857612323364],
                [-137.04676368353967, 179.2812632220241],
                [-100.81756873596922, 173.67760071872013]
              ]
            ],
            [
              "left",
              [
                [-113.81152535157979, 209.5857612323364],
                [-100.81756873596922, 173.67760071872013],
                [-99.89256801390358, 173.53452848459324],
                [-89.65128629755428, 239.7471870085218],
                [-90.53774532286718, 239.88429789956007]
              ]
            ],
            [
              "right",
              [
                [-113.81152535157979, 209.5857612323364],
                [-126.8440236639431, 245.49988308904128],
                [-128.1929830502888, 245.708530097143],
                [-138.4342647666381, 179.49587157321446],
                [-137.04676368353967, 179.2812632220241]
              ]
            ],
            [
              "rear",
              [
                [-113.81152535157979, 209.5857612323364],
                [-90.53774532286718, 239.88429789956007],
                [-126.8440236639431, 245.49988308904128]
              ]
            ]
          ],
          "arcs": [
            [
              "front",
              [
                [-69472.73191926171, -90251.60232925211],
                [38674.11867050086, -106978.95308538337],
                [-113.81152535158301, 209.5857612323369]
              ]
            ],
            [
              "left",
              [
                [38674.11867050086, -106978.95308538337],
                [83425.32559398915, -113900.73703828805],
                [113996.31579204682, 83748.98989881213],
                [69360.15870961145, 90652.97879772092],
                [-113.81152535158301, 209.5857612323369]
              ]
            ],
            [
              "right",
              [
                [-83653.41114505335, 114319.9800968698],
                [-114224.40134311102, -83329.74684023038],
                [-69472.73191926171, -90251.60232925211],
                [-113.81152535157138, 209.58576123236455],
                [-39016.79156225697, 107415.91966184395]
              ]
            ],
            [
              "rear",
              [
                [-113.81152535157138, 209.58576123236455],
                [69360.15870961145, 90652.97879772092],
                [-39016.79156225697, 107415.91966184395]
              ]
            ]
          ],
          "targeting": [
            ["front", [-118.23145975408308, 182.54055195458133]],
            ["left", [-102.78860008029771, 207.88081710899073]],
            ["right", [-125.29695098389469, 211.36224147274552]],
            ["rear", [-109.78240233809488, 237.1659952368224]]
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
          "uid": 3,
          "owner": 1,
          "card_id": "nebulon-b-escort-frigate",
          "art": "nebulon-b",
          "name": "Nebulon-B Escort Frigate",
          "pose": [2.2005251685425122, 506.21290299720005, -2.267710028877877],
          "speed": 3,
          "shields": [["front", 3], ["left", 1], ["right", 1], ["rear", 2]],
          "tokens": [],
          "dials": null,
          "dial_count": 0,
          "revealed_dial": null,
          "command_tokens": [],
          "faceup": [],
          "facedown_count": 0,
          "destroyed": true,
          "activated": false,
          "base": [
            [8.499569466171451, 547.2351169907976],
            [-37.07207106410452, 492.79041495855836],
            [-4.0985191290864265, 465.19068900360253],
            [41.473121401189545, 519.6353910358417]
          ],
          "zones": [
            [
              "front",
              [
                [2.3799626372121456, 506.06270913967774],
                [-33.17808448976235, 492.139197207846],
                [-5.0662143981864585, 468.60882619601614]
              ]
            ],
            [
              "left",
              [
                [2.3799626372121456, 506.06270913967774],
                [-5.0662143981864585, 468.60882619601614],
                [-4.348464523507925, 468.0080507659269],
                [38.65575963886518, 519.3854456414201],
                [37.96791600896491, 519.9611887619224]
              ]
            ],
            [
              "right",
              [
                [2.3799626372121456, 506.06270913967774],
                [9.796233427832478, 543.5416243929263],
                [8.74951486059295, 544.4177552284732],
                [-34.25470930178015, 493.04036035297986],
                [-33.17808448976235, 492.139197207846]
              ]
            ],
            [
              "rear",
              [
                [2.3799626372121456, 506.06270913967774],
                [37.96791600896491, 519.9611887619224],
                [9.796233427832478, 543.5416243929263]
              ]
            ]
          ],
          "arcs": [
            [
              "front",
              [
                [-106141.04429698816, -41056.659475432694],
                [-22225.014172881012, -111296.57294358141],
                [2.379962637209646, 506.06270913967984]
              ]
            ],
            [
              "left",
              [
                [-22225.014172881012, -111296.57294358141],
                [12499.470246243494, -140361.87521322133],
                [140870.28864138707, 13003.482624072152],
                [106235.076594735, 41994.061581511916],
                [2.379962637209646, 506.06270913967984]
              ]
            ],
            [
              "right",
              [
                [-12495.069195906413, 141374.30101921572],
                [-140865.88759104998, -11991.056818077755],
                [-106141.04429698816, -41056.659475432694],
                [2.379962637233906, 506.0627091396975],
                [22140.501725682967, 112383.42167406093]
              ]
            ],
            [
              "rear",
              [
                [2.379962637233906, 506.0627091396975],
                [106235.076594735, 41994.061581511916],
                [22140.501725682967, 112383.42167406093]
              ]
            ]
          ],
          "targeting": [
            ["front", [-15.388202513868087, 485.1995484931233]],
            ["left", [10.933148643798003, 498.90346859778055]],
            ["right", [-6.532098306712978, 513.5223373966195]],
            ["rear", [20.09028242008972, 527.5858992654053]]
          ],
          "title": "Nebulon-B Escort Frigate 2",
          "class_title": "Nebulon-B Escort Frigate 2",
          "given_name": null,
          "number": 2,
          "hull": 5,
          "command": 2,
          "raid_tokens": [],
          "max_shields": [["front", 3], ["left", 1], ["right", 1], ["rear", 2]]
        },
        {
          "uid": 4,
          "owner": 1,
          "card_id": "nebulon-b-escort-frigate",
          "art": "nebulon-b",
          "name": "Nebulon-B Escort Frigate",
          "pose": [34.35678363926453, 495.6930949819562, -2.5123445984982697],
          "speed": 1,
          "shields": [["front", 3], ["left", 0], ["right", 1], ["rear", 2]],
          "tokens": [],
          "dials": null,
          "dial_count": 0,
          "revealed_dial": null,
          "command_tokens": [],
          "faceup": [],
          "facedown_count": 0,
          "destroyed": true,
          "activated": false,
          "base": [
            [50.40393324522391, 533.9682695671095],
            [-6.997456935360699, 492.1821426188472],
            [18.309634033305148, 457.417920396803],
            [75.71102421388976, 499.20404734506525]
          ],
          "zones": [
            [
              "front",
              [
                [34.49450129709401, 495.50391293544556],
                [-3.3771364213740256, 490.6071837698587],
                [18.198629971911785, 460.9686631498554]
              ]
            ],
            [
              "left",
              [
                [34.49450129709401, 495.50391293544556],
                [18.198629971911785, 460.9686631498554],
                [18.74950060322972, 460.2119349638128],
                [72.91700964687999, 499.6439139149898],
                [72.38909195853363, 500.3691117599473]
              ]
            ],
            [
              "right",
              [
                [34.49450129709401, 495.50391293544556],
                [50.76741967930466, 530.0706930621208],
                [49.964066675299335, 531.1742550000997],
                [-4.203442368350929, 491.74227604892263],
                [-3.3771364213740256, 490.6071837698587]
              ]
            ],
            [
              "rear",
              [
                [34.49450129709401, 495.50391293544556],
                [72.38909195853363, 500.3691117599473],
                [50.76741967930466, 530.0706930621208]
              ]
            ]
          ],
          "arcs": [
            [
              "front",
              [
                [-113015.1703299508, -14121.598073891037],
                [-48609.89751417225, -102594.7939544978],
                [34.49450129709209, 495.50391293544817]
              ]
            ],
            [
              "left",
              [
                [-48609.89751417225, -102594.7939544978],
                [-21958.97171258946, -139205.03525550652],
                [139735.08513412773, -21497.635401246764],
                [113152.67558022132, 15018.485478612383],
                [34.49450129709209, 495.50391293544817]
              ]
            ],
            [
              "right",
              [
                [22027.685279867983, 140196.42144547042],
                [-139666.3715668492, 22489.02159121068],
                [-113015.1703299508, -14121.598073891037],
                [34.4945012971199, 495.5039129354594],
                [48610.37026909005, 103679.92220151829]
              ]
            ],
            [
              "rear",
              [
                [34.4945012971199, 495.5039129354594],
                [113152.67558022132, 15018.485478612383],
                [48610.37026909005, 103679.92220151829]
              ]
            ]
          ],
          "targeting": [
            ["front", [12.20227244041157, 479.56541559092483]],
            ["left", [41.05904298696608, 486.4862353851041]],
            ["right", [27.654524291562975, 504.8999545788083]],
            ["rear", [56.89046740142304, 512.0967982256459]]
          ],
          "title": "Nebulon-B Escort Frigate 3",
          "class_title": "Nebulon-B Escort Frigate 3",
          "given_name": null,
          "number": 3,
          "hull": 5,
          "command": 2,
          "raid_tokens": [],
          "max_shields": [["front", 3], ["left", 1], ["right", 1], ["rear", 2]]
        }
      ],
      "pending": null,
      "events": [
        {"kind": "dial_set", "data": [2]},
        {"kind": "dial_set", "data": [2]},
        {"kind": "dial_set", "data": [3]},
        {"kind": "dial_set", "data": [3]},
        {"kind": "dial_set", "data": [4]},
        {"kind": "dial_set", "data": [4]},
        {"kind": "dial_set", "data": [0, "concentrate_fire"]},
        {"kind": "dial_set", "data": [0, "navigate"]},
        {"kind": "dial_set", "data": [0, "squadron"]},
        {"kind": "dial_set", "data": [1, "navigate"]},
        {"kind": "dial_set", "data": [1, "concentrate_fire"]},
        {"kind": "dial_set", "data": [1, "squadron"]},
        {"kind": "dial_revealed", "data": [2, "navigate"]},
        {"kind": "dial_revealed", "data": [1, "navigate"]},
        {"kind": "dial_revealed", "data": [3, "concentrate_fire"]},
        {"kind": "dial_revealed", "data": [4, "concentrate_fire"]},
        {"kind": "dial_revealed", "data": [0, "concentrate_fire"]},
        {"kind": "dial_set", "data": [2]},
        {"kind": "dial_set", "data": [3]},
        {"kind": "dial_set", "data": [4]},
        {"kind": "dial_set", "data": [0, "concentrate_fire"]},
        {"kind": "dial_set", "data": [1, "concentrate_fire"]},
        {"kind": "dial_revealed", "data": [2, "navigate"]},
        {"kind": "dial_revealed", "data": [1, "concentrate_fire"]},
        {"kind": "dial_revealed", "data": [4, "squadron"]},
        {"kind": "dial_revealed", "data": [0, "navigate"]},
        {"kind": "damage_card_dealt", "data": [0, "facedown"]},
        {"kind": "damage_card_dealt", "data": [2, "facedown"]},
        {"kind": "dial_revealed", "data": [3, "repair"]},
        {"kind": "ship_destroyed", "data": [3]},
        {"kind": "dial_set", "data": [2]},
        {"kind": "dial_set", "data": [4]},
        {"kind": "dial_set", "data": [0, "concentrate_fire"]},
        {"kind": "dial_set", "data": [1, "navigate"]},
        {"kind": "dial_revealed", "data": [2, "squadron"]},
        {"kind": "dial_revealed", "data": [0, "squadron"]},
        {"kind": "damage_card_dealt", "data": [4, "facedown"]},
        {"kind": "dial_revealed", "data": [4, "navigate"]},
        {"kind": "dial_revealed", "data": [1, "squadron"]},
        {"kind": "damage_card_dealt", "data": [2, "faceup", "crew_panic"]},
        {"kind": "dial_set", "data": [2]},
        {"kind": "dial_set", "data": [4]},
        {"kind": "dial_set", "data": [0, "navigate"]},
        {"kind": "dial_set", "data": [1, "concentrate_fire"]},
        {"kind": "dial_revealed", "data": [4, "navigate"]},
        {"kind": "ship_destroyed", "data": [4]},
        {"kind": "dial_revealed", "data": [1, "concentrate_fire"]},
        {"kind": "damage_card_dealt", "data": [2, "facedown"]},
        {"kind": "dial_revealed", "data": [2, "squadron"]},
        {"kind": "ship_destroyed", "data": [2]}
      ],
      "trace": {
        "ship": 2,
        "start": [
          [83.87418433951014, 362.39243727234174],
          [26.585556413308062, 320.45184702454986],
          [51.986195577463725, 285.7559174354415],
          [109.27482350366581, 327.6965076832334]
        ],
        "tool": [
          [
            [51.98619557746373, 285.7559174354415],
            [3.5732705694056284, 250.31316511336385],
            [18.341084036937993, 230.14111302667297],
            [66.7540090449961, 265.58386534875063]
          ],
          [
            [3.5732705694056284, 250.31316511336385],
            [-44.839654438652474, 214.87041279128618],
            [-30.07184097112011, 194.6983607045953],
            [18.341084036937993, 230.14111302667297]
          ],
          [
            [-44.839654438652474, 214.87041279128618],
            [-93.25257944671058, 179.42766046920852],
            [-78.48476597917822, 159.25560838251764],
            [-30.07184097112011, 194.6983607045953]
          ]
        ],
        "planned": [
          [-129.86377041767923, 247.9907372684946],
          [-140.7164719379897, 177.82508420582403],
          [-98.22178064651317, 171.25232131324165],
          [-87.3690791262027, 241.41797437591222]
        ],
        "actual": [
          [-129.86377041767923, 247.9907372684946],
          [-140.7164719379897, 177.82508420582403],
          [-98.22178064651317, 171.25232131324165],
          [-87.3690791262027, 241.41797437591222]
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
      "squadrons": []
    },
    "log": [
      {"kind": "round_started", "round": 1, "phase": "command"},
      {"kind": "phase_started", "round": 1, "phase": "command"},
      {"kind": "dial_set", "round": 1, "phase": "command", "ship": 2},
      {"kind": "dial_set", "round": 1, "phase": "command", "ship": 2},
      {"kind": "dial_set", "round": 1, "phase": "command", "ship": 3},
      {"kind": "dial_set", "round": 1, "phase": "command", "ship": 3},
      {"kind": "dial_set", "round": 1, "phase": "command", "ship": 4},
      {"kind": "dial_set", "round": 1, "phase": "command", "ship": 4},
      {"kind": "dial_set", "round": 1, "phase": "command", "ship": 0, "command": "concentrate_fire"},
      {"kind": "dial_set", "round": 1, "phase": "command", "ship": 0, "command": "navigate"},
      {"kind": "dial_set", "round": 1, "phase": "command", "ship": 0, "command": "squadron"},
      {"kind": "dial_set", "round": 1, "phase": "command", "ship": 1, "command": "navigate"},
      {"kind": "dial_set", "round": 1, "phase": "command", "ship": 1, "command": "concentrate_fire"},
      {"kind": "dial_set", "round": 1, "phase": "command", "ship": 1, "command": "squadron"},
      {"kind": "phase_started", "round": 1, "phase": "ship"},
      {"kind": "ship_activated", "round": 1, "phase": "ship", "ship": 2},
      {"kind": "dial_revealed", "round": 1, "phase": "ship", "ship": 2, "command": "navigate"},
      {"kind": "command_token_gained", "round": 1, "phase": "ship", "ship": 2, "command": "navigate"},
      {
        "kind": "ship_moved",
        "round": 1,
        "phase": "ship",
        "ship": 2,
        "speed": 3,
        "from": [324.29905895433535, 783.2438749296396, -1.724252857949315],
        "to": [296.7851677760834, 605.3591206862494, -1.724252857949315]
      },
      {"kind": "ship_activated", "round": 1, "phase": "ship", "ship": 1},
      {"kind": "dial_revealed", "round": 1, "phase": "ship", "ship": 1, "command": "navigate"},
      {"kind": "command_resolved", "round": 1, "phase": "ship", "ship": 1, "command": "navigate"},
      {"kind": "speed_changed", "round": 1, "phase": "ship", "ship": 1, "speed": 1, "was": 2},
      {
        "kind": "ship_moved",
        "round": 1,
        "phase": "ship",
        "ship": 1,
        "speed": 1,
        "from": [330.09231758642846, 131.4385013008199, 1.4688424623193603],
        "to": [322.2242056944424, 213.38504315077452, 1.0761433806206362]
      },
      {"kind": "ship_activated", "round": 1, "phase": "ship", "ship": 3},
      {"kind": "dial_revealed", "round": 1, "phase": "ship", "ship": 3, "command": "concentrate_fire"},
      {
        "kind": "ship_moved",
        "round": 1,
        "phase": "ship",
        "ship": 3,
        "speed": 3,
        "from": [106.97456701392025, 853.9835641880538, -1.4823118654804288],
        "to": [117.73426172417173, 644.2417250507641, -2.267710028877877]
      },
      {"kind": "pass_token_spent", "round": 1, "phase": "ship", "player": 0},
      {"kind": "ship_activated", "round": 1, "phase": "ship", "ship": 4},
      {"kind": "dial_revealed", "round": 1, "phase": "ship", "ship": 4, "command": "concentrate_fire"},
      {"kind": "command_token_gained", "round": 1, "phase": "ship", "ship": 4, "command": "concentrate_fire"},
      {
        "kind": "ship_moved",
        "round": 1,
        "phase": "ship",
        "ship": 4,
        "speed": 2,
        "from": [225.00744804759302, 815.5255734926166, -1.7269464351008215],
        "to": [192.79378093367842, 687.8354750025869, -2.1196455167995456]
      },
      {"kind": "ship_activated", "round": 1, "phase": "ship", "ship": 0},
      {"kind": "dial_revealed", "round": 1, "phase": "ship", "ship": 0, "command": "concentrate_fire"},
      {
        "kind": "ship_moved",
        "round": 1,
        "phase": "ship",
        "ship": 0,
        "speed": 1,
        "from": [192.66178288029903, 103.9231282277032, 1.5211380523367137],
        "to": [180.5209378081126, 185.34636070372537, 1.1284389706379896]
      },
      {"kind": "round_started", "round": 2, "phase": "command"},
      {"kind": "phase_started", "round": 2, "phase": "command"},
      {"kind": "dial_set", "round": 2, "phase": "command", "ship": 2},
      {"kind": "dial_set", "round": 2, "phase": "command", "ship": 3},
      {"kind": "dial_set", "round": 2, "phase": "command", "ship": 4},
      {"kind": "dial_set", "round": 2, "phase": "command", "ship": 0, "command": "concentrate_fire"},
      {"kind": "dial_set", "round": 2, "phase": "command", "ship": 1, "command": "concentrate_fire"},
      {"kind": "phase_started", "round": 2, "phase": "ship"},
      {"kind": "ship_activated", "round": 2, "phase": "ship", "ship": 2},
      {"kind": "dial_revealed", "round": 2, "phase": "ship", "ship": 2, "command": "navigate"},
      {"kind": "command_resolved", "round": 2, "phase": "ship", "ship": 2, "command": "navigate"},
      {"kind": "command_token_spent", "round": 2, "phase": "ship", "ship": 2, "command": "navigate"},
      {
        "kind": "ship_moved",
        "round": 2,
        "phase": "ship",
        "ship": 2,
        "speed": 3,
        "from": [296.7851677760834, 605.3591206862494, -1.724252857949315],
        "to": [250.79716465618702, 380.9925873445359, -2.9023501030454875]
      },
      {"kind": "ship_activated", "round": 2, "phase": "ship", "ship": 1},
      {"kind": "dial_revealed", "round": 2, "phase": "ship", "ship": 1, "command": "concentrate_fire"},
      {
        "kind": "attack_declared",
        "round": 2,
        "phase": "ship",
        "attacker": 1,
        "attacking_zone": "left",
        "defender": 2,
        "defending_zone": "left",
        "range": "close",
        "obstructed": false,
        "attack_kind": "ship"
      },
      {
        "kind": "dice_rolled",
        "round": 2,
        "phase": "ship",
        "attacker": 1,
        "pool": [
          {"color": "red", "face": "blank"},
          {"color": "red", "face": "blank"},
          {"color": "blue", "face": "accuracy"}
        ]
      },
      {"kind": "command_resolved", "round": 2, "phase": "ship", "ship": 1, "command": "concentrate_fire"},
      {
        "kind": "dice_changed",
        "round": 2,
        "phase": "ship",
        "attacker": 1,
        "pool": [
          {"color": "red", "face": "blank"},
          {"color": "red", "face": "blank"},
          {"color": "blue", "face": "accuracy"},
          {"color": "blue", "face": "accuracy"}
        ]
      },
      {
        "kind": "accuracy_spent",
        "round": 2,
        "phase": "ship",
        "attacker": 1,
        "defender": 2,
        "token_index": 2,
        "token_type": "brace"
      },
      {
        "kind": "accuracy_spent",
        "round": 2,
        "phase": "ship",
        "attacker": 1,
        "defender": 2,
        "token_index": 0,
        "token_type": "evade"
      },
      {
        "kind": "defense_token_spent",
        "round": 2,
        "phase": "ship",
        "ship": 2,
        "token_index": 1,
        "token_type": "brace",
        "state": "exhausted"
      },
      {
        "kind": "attack_ended",
        "round": 2,
        "phase": "ship",
        "attacker": 1,
        "attacking_zone": "left",
        "defender": 2,
        "defending_zone": "left",
        "damage": 0,
        "destroyed": false
      },
      {
        "kind": "ship_moved",
        "round": 2,
        "phase": "ship",
        "ship": 1,
        "speed": 1,
        "from": [322.2242056944424, 213.38504315077452, 1.0761433806206362],
        "to": [350.70777926415553, 266.1930542541927, 1.0761433806206362]
      },
      {"kind": "ship_activated", "round": 2, "phase": "ship", "ship": 4},
      {"kind": "dial_revealed", "round": 2, "phase": "ship", "ship": 4, "command": "squadron"},
      {"kind": "command_token_gained", "round": 2, "phase": "ship", "ship": 4, "command": "squadron"},
      {"kind": "command_resolved", "round": 2, "phase": "ship", "ship": 4, "command": "squadron"},
      {"kind": "command_token_spent", "round": 2, "phase": "ship", "ship": 4, "command": "squadron"},
      {
        "kind": "ship_moved",
        "round": 2,
        "phase": "ship",
        "ship": 4,
        "speed": 2,
        "from": [192.79378093367842, 687.8354750025869, -2.1196455167995456],
        "to": [131.37321774729486, 566.317534894512, -2.5123445984982697]
      },
      {"kind": "ship_activated", "round": 2, "phase": "ship", "ship": 0},
      {"kind": "dial_revealed", "round": 2, "phase": "ship", "ship": 0, "command": "navigate"},
      {"kind": "command_token_gained", "round": 2, "phase": "ship", "ship": 0, "command": "navigate"},
      {
        "kind": "attack_declared",
        "round": 2,
        "phase": "ship",
        "attacker": 0,
        "attacking_zone": "front",
        "defender": 4,
        "defending_zone": "left",
        "range": "long",
        "obstructed": false,
        "attack_kind": "ship"
      },
      {
        "kind": "dice_rolled",
        "round": 2,
        "phase": "ship",
        "attacker": 0,
        "pool": [
          {"color": "red", "face": "blank"},
          {"color": "red", "face": "hit_hit"},
          {"color": "red", "face": "blank"}
        ]
      },
      {
        "kind": "defense_token_spent",
        "round": 2,
        "phase": "ship",
        "ship": 4,
        "token_index": 1,
        "token_type": "brace",
        "state": "exhausted"
      },
      {
        "kind": "shields_lost",
        "round": 2,
        "phase": "ship",
        "ship": 4,
        "zone": "left",
        "amount": 1,
        "shields": 0,
        "attack": true,
        "redirected": false
      },
      {
        "kind": "attack_ended",
        "round": 2,
        "phase": "ship",
        "attacker": 0,
        "attacking_zone": "front",
        "defender": 4,
        "defending_zone": "left",
        "damage": 1,
        "destroyed": false
      },
      {"kind": "command_resolved", "round": 2, "phase": "ship", "ship": 0, "command": "navigate"},
      {"kind": "command_token_spent", "round": 2, "phase": "ship", "ship": 0, "command": "navigate"},
      {"kind": "speed_changed", "round": 2, "phase": "ship", "ship": 0, "speed": 2, "was": 1},
      {
        "kind": "ship_moved",
        "round": 2,
        "phase": "ship",
        "ship": 0,
        "speed": 2,
        "from": [180.5209378081126, 185.34636070372537, 1.1284389706379896],
        "to": [206.2052038978032, 239.57106425693962, 1.1284389706379896]
      },
      {"kind": "hull_damaged", "round": 2, "phase": "ship", "ship": 0, "amount": 1, "attack": false},
      {"kind": "hull_damaged", "round": 2, "phase": "ship", "ship": 2, "amount": 1, "attack": false},
      {"kind": "damage_card_dealt", "round": 2, "phase": "ship", "ship": 0, "face": "facedown"},
      {"kind": "damage_card_dealt", "round": 2, "phase": "ship", "ship": 2, "face": "facedown"},
      {"kind": "ship_activated", "round": 2, "phase": "ship", "ship": 3},
      {"kind": "dial_revealed", "round": 2, "phase": "ship", "ship": 3, "command": "repair"},
      {"kind": "command_token_gained", "round": 2, "phase": "ship", "ship": 3, "command": "repair"},
      {"kind": "command_resolved", "round": 2, "phase": "ship", "ship": 3, "command": "repair"},
      {"kind": "command_token_spent", "round": 2, "phase": "ship", "ship": 3, "command": "repair"},
      {
        "kind": "defense_token_changed",
        "round": 2,
        "phase": "ship",
        "ship": 2,
        "token_index": 1,
        "token_type": "brace",
        "state": "ready",
        "was": "exhausted"
      },
      {
        "kind": "defense_token_changed",
        "round": 2,
        "phase": "ship",
        "ship": 4,
        "token_index": 1,
        "token_type": "brace",
        "state": "ready",
        "was": "exhausted"
      },
      {
        "kind": "ship_moved",
        "round": 2,
        "phase": "ship",
        "ship": 3,
        "speed": 3,
        "from": [117.73426172417173, 644.2417250507641, -2.267710028877877],
        "to": [2.2005251685425122, 506.21290299720005, -2.267710028877877]
      },
      {"kind": "ship_destroyed", "round": 2, "phase": "ship", "ship": 3},
      {"kind": "score_changed", "round": 2, "phase": "ship", "player": 0, "score": 57, "was": 0},
      {"kind": "round_started", "round": 3, "phase": "command"},
      {"kind": "phase_started", "round": 3, "phase": "command"},
      {"kind": "dial_set", "round": 3, "phase": "command", "ship": 2},
      {"kind": "dial_set", "round": 3, "phase": "command", "ship": 4},
      {"kind": "dial_set", "round": 3, "phase": "command", "ship": 0, "command": "concentrate_fire"},
      {"kind": "dial_set", "round": 3, "phase": "command", "ship": 1, "command": "navigate"},
      {"kind": "phase_started", "round": 3, "phase": "ship"},
      {"kind": "ship_activated", "round": 3, "phase": "ship", "ship": 2},
      {"kind": "dial_revealed", "round": 3, "phase": "ship", "ship": 2, "command": "squadron"},
      {"kind": "command_token_gained", "round": 3, "phase": "ship", "ship": 2, "command": "squadron"},
      {"kind": "command_resolved", "round": 3, "phase": "ship", "ship": 2, "command": "squadron"},
      {"kind": "command_token_spent", "round": 3, "phase": "ship", "ship": 2, "command": "squadron"},
      {
        "kind": "attack_declared",
        "round": 3,
        "phase": "ship",
        "attacker": 2,
        "attacking_zone": "left",
        "defender": 1,
        "defending_zone": "front",
        "range": "close",
        "obstructed": false,
        "attack_kind": "ship"
      },
      {
        "kind": "dice_rolled",
        "round": 3,
        "phase": "ship",
        "attacker": 2,
        "pool": [{"color": "red", "face": "accuracy"}, {"color": "blue", "face": "crit"}]
      },
      {
        "kind": "accuracy_spent",
        "round": 3,
        "phase": "ship",
        "attacker": 2,
        "defender": 1,
        "token_index": 2,
        "token_type": "redirect"
      },
      {
        "kind": "defense_token_spent",
        "round": 3,
        "phase": "ship",
        "ship": 1,
        "token_index": 1,
        "token_type": "redirect",
        "state": "exhausted"
      },
      {"kind": "damage_totaled", "round": 3, "phase": "ship", "attacker": 2, "defender": 1, "damage": 1},
      {
        "kind": "shields_lost",
        "round": 3,
        "phase": "ship",
        "ship": 1,
        "zone": "right",
        "amount": 1,
        "shields": 2,
        "attack": true,
        "redirected": true
      },
      {
        "kind": "attack_ended",
        "round": 3,
        "phase": "ship",
        "attacker": 2,
        "attacking_zone": "left",
        "defender": 1,
        "defending_zone": "front",
        "damage": 1,
        "destroyed": false
      },
      {
        "kind": "ship_moved",
        "round": 3,
        "phase": "ship",
        "ship": 2,
        "speed": 3,
        "from": [250.79716465618702, 380.9925873445359, -2.9023501030454875],
        "to": [67.93018995848693, 324.0741773538916, -2.5096510213467633]
      },
      {"kind": "ship_activated", "round": 3, "phase": "ship", "ship": 0},
      {"kind": "dial_revealed", "round": 3, "phase": "ship", "ship": 0, "command": "squadron"},
      {"kind": "command_token_gained", "round": 3, "phase": "ship", "ship": 0, "command": "squadron"},
      {
        "kind": "attack_declared",
        "round": 3,
        "phase": "ship",
        "attacker": 0,
        "attacking_zone": "front",
        "defender": 4,
        "defending_zone": "left",
        "range": "long",
        "obstructed": false,
        "attack_kind": "ship"
      },
      {
        "kind": "dice_rolled",
        "round": 3,
        "phase": "ship",
        "attacker": 0,
        "pool": [{"color": "red", "face": "crit"}, {"color": "red", "face": "hit"}, {"color": "red", "face": "blank"}]
      },
      {
        "kind": "defense_token_spent",
        "round": 3,
        "phase": "ship",
        "ship": 4,
        "token_index": 2,
        "token_type": "brace",
        "state": "exhausted"
      },
      {
        "kind": "hull_damaged",
        "round": 3,
        "phase": "ship",
        "ship": 4,
        "amount": 1,
        "attack": true,
        "zone": "left"
      },
      {"kind": "damage_card_dealt", "round": 3, "phase": "ship", "ship": 4, "face": "facedown"},
      {
        "kind": "attack_ended",
        "round": 3,
        "phase": "ship",
        "attacker": 0,
        "attacking_zone": "front",
        "defender": 4,
        "defending_zone": "left",
        "damage": 1,
        "destroyed": false
      },
      {
        "kind": "attack_declared",
        "round": 3,
        "phase": "ship",
        "attacker": 0,
        "attacking_zone": "left",
        "defender": 2,
        "defending_zone": "left",
        "range": "close",
        "obstructed": false,
        "attack_kind": "ship"
      },
      {
        "kind": "dice_rolled",
        "round": 3,
        "phase": "ship",
        "attacker": 0,
        "pool": [
          {"color": "red", "face": "crit"},
          {"color": "red", "face": "blank"},
          {"color": "blue", "face": "hit"}
        ]
      },
      {
        "kind": "defense_token_spent",
        "round": 3,
        "phase": "ship",
        "ship": 2,
        "token_index": 0,
        "token_type": "evade",
        "state": "exhausted"
      },
      {
        "kind": "dice_changed",
        "round": 3,
        "phase": "ship",
        "attacker": 0,
        "pool": [
          {"color": "red", "face": "crit"},
          {"color": "red", "face": "accuracy"},
          {"color": "blue", "face": "hit"}
        ]
      },
      {
        "kind": "defense_token_spent",
        "round": 3,
        "phase": "ship",
        "ship": 2,
        "token_index": 1,
        "token_type": "brace",
        "state": "exhausted"
      },
      {
        "kind": "shields_lost",
        "round": 3,
        "phase": "ship",
        "ship": 2,
        "zone": "left",
        "amount": 1,
        "shields": 0,
        "attack": true,
        "redirected": false
      },
      {
        "kind": "attack_ended",
        "round": 3,
        "phase": "ship",
        "attacker": 0,
        "attacking_zone": "left",
        "defender": 2,
        "defending_zone": "left",
        "damage": 1,
        "destroyed": false
      },
      {
        "kind": "ship_moved",
        "round": 3,
        "phase": "ship",
        "ship": 0,
        "speed": 2,
        "from": [206.2052038978032, 239.57106425693962, 1.1284389706379896],
        "to": [281.0548087600606, 359.8254003192776, 1.5211380523367137]
      },
      {"kind": "ship_activated", "round": 3, "phase": "ship", "ship": 4},
      {"kind": "dial_revealed", "round": 3, "phase": "ship", "ship": 4, "command": "navigate"},
      {
        "kind": "attack_declared",
        "round": 3,
        "phase": "ship",
        "attacker": 4,
        "attacking_zone": "left",
        "defender": 1,
        "defending_zone": "front",
        "range": "long",
        "obstructed": true,
        "attack_kind": "ship"
      },
      {
        "kind": "attack_ended",
        "round": 3,
        "phase": "ship",
        "attacker": 4,
        "attacking_zone": "left",
        "defender": 1,
        "defending_zone": "front",
        "damage": 0,
        "destroyed": false
      },
      {"kind": "command_resolved", "round": 3, "phase": "ship", "ship": 4, "command": "navigate"},
      {"kind": "speed_changed", "round": 3, "phase": "ship", "ship": 4, "speed": 1, "was": 2},
      {
        "kind": "ship_moved",
        "round": 3,
        "phase": "ship",
        "ship": 4,
        "speed": 1,
        "from": [131.37321774729486, 566.317534894512, -2.5123445984982697],
        "to": [82.86500069327968, 531.0053149382342, -2.5123445984982697]
      },
      {"kind": "ship_activated", "round": 3, "phase": "ship", "ship": 1},
      {"kind": "dial_revealed", "round": 3, "phase": "ship", "ship": 1, "command": "squadron"},
      {"kind": "command_resolved", "round": 3, "phase": "ship", "ship": 1, "command": "squadron"},
      {
        "kind": "attack_declared",
        "round": 3,
        "phase": "ship",
        "attacker": 1,
        "attacking_zone": "left",
        "defender": 2,
        "defending_zone": "left",
        "range": "long",
        "obstructed": false,
        "attack_kind": "ship"
      },
      {
        "kind": "dice_rolled",
        "round": 3,
        "phase": "ship",
        "attacker": 1,
        "pool": [{"color": "red", "face": "crit"}, {"color": "red", "face": "blank"}]
      },
      {
        "kind": "defense_token_spent",
        "round": 3,
        "phase": "ship",
        "ship": 2,
        "token_index": 2,
        "token_type": "brace",
        "state": "exhausted"
      },
      {
        "kind": "hull_damaged",
        "round": 3,
        "phase": "ship",
        "ship": 2,
        "amount": 1,
        "attack": true,
        "zone": "left"
      },
      {
        "kind": "damage_card_dealt",
        "round": 3,
        "phase": "ship",
        "ship": 2,
        "face": "faceup",
        "card": "crew_panic"
      },
      {
        "kind": "attack_ended",
        "round": 3,
        "phase": "ship",
        "attacker": 1,
        "attacking_zone": "left",
        "defender": 2,
        "defending_zone": "left",
        "damage": 1,
        "destroyed": false
      },
      {
        "kind": "ship_moved",
        "round": 3,
        "phase": "ship",
        "ship": 1,
        "speed": 1,
        "from": [350.70777926415553, 266.1930542541927, 1.0761433806206362],
        "to": [403.2573888516945, 329.56245884432934, 1.4688424623193603]
      },
      {
        "kind": "defense_token_changed",
        "round": 3,
        "phase": "ship",
        "ship": 1,
        "token_index": 1,
        "token_type": "redirect",
        "state": "ready",
        "was": "exhausted"
      },
      {
        "kind": "defense_token_changed",
        "round": 3,
        "phase": "ship",
        "ship": 2,
        "token_index": 0,
        "token_type": "evade",
        "state": "ready",
        "was": "exhausted"
      },
      {
        "kind": "defense_token_changed",
        "round": 3,
        "phase": "ship",
        "ship": 2,
        "token_index": 1,
        "token_type": "brace",
        "state": "ready",
        "was": "exhausted"
      },
      {
        "kind": "defense_token_changed",
        "round": 3,
        "phase": "ship",
        "ship": 2,
        "token_index": 2,
        "token_type": "brace",
        "state": "ready",
        "was": "exhausted"
      },
      {
        "kind": "defense_token_changed",
        "round": 3,
        "phase": "ship",
        "ship": 4,
        "token_index": 2,
        "token_type": "brace",
        "state": "ready",
        "was": "exhausted"
      },
      {
        "kind": "shields_lost",
        "round": 3,
        "phase": "ship",
        "ship": 1,
        "zone": "left",
        "amount": 2,
        "shields": 1,
        "attack": false,
        "redirected": false
      },
      {"kind": "round_started", "round": 4, "phase": "command"},
      {"kind": "phase_started", "round": 4, "phase": "command"},
      {"kind": "dial_set", "round": 4, "phase": "command", "ship": 2},
      {"kind": "dial_set", "round": 4, "phase": "command", "ship": 4},
      {"kind": "dial_set", "round": 4, "phase": "command", "ship": 0, "command": "navigate"},
      {"kind": "dial_set", "round": 4, "phase": "command", "ship": 1, "command": "concentrate_fire"},
      {"kind": "phase_started", "round": 4, "phase": "ship"},
      {"kind": "ship_activated", "round": 4, "phase": "ship", "ship": 4},
      {"kind": "dial_revealed", "round": 4, "phase": "ship", "ship": 4, "command": "navigate"},
      {"kind": "command_token_gained", "round": 4, "phase": "ship", "ship": 4, "command": "navigate"},
      {
        "kind": "ship_moved",
        "round": 4,
        "phase": "ship",
        "ship": 4,
        "speed": 1,
        "from": [82.86500069327968, 531.0053149382342, -2.5123445984982697],
        "to": [34.35678363926453, 495.6930949819562, -2.5123445984982697]
      },
      {"kind": "ship_destroyed", "round": 4, "phase": "ship", "ship": 4},
      {"kind": "score_changed", "round": 4, "phase": "ship", "player": 0, "score": 114, "was": 57},
      {"kind": "ship_activated", "round": 4, "phase": "ship", "ship": 1},
      {"kind": "dial_revealed", "round": 4, "phase": "ship", "ship": 1, "command": "concentrate_fire"},
      {
        "kind": "attack_declared",
        "round": 4,
        "phase": "ship",
        "attacker": 1,
        "attacking_zone": "left",
        "defender": 2,
        "defending_zone": "rear",
        "range": "long",
        "obstructed": true,
        "attack_kind": "ship"
      },
      {
        "kind": "dice_rolled",
        "round": 4,
        "phase": "ship",
        "attacker": 1,
        "pool": [{"color": "red", "face": "crit"}]
      },
      {
        "kind": "defense_token_spent",
        "round": 4,
        "phase": "ship",
        "ship": 2,
        "token_index": 0,
        "token_type": "evade",
        "state": "exhausted"
      },
      {"kind": "dice_changed", "round": 4, "phase": "ship", "attacker": 1, "pool": []},
      {
        "kind": "attack_ended",
        "round": 4,
        "phase": "ship",
        "attacker": 1,
        "attacking_zone": "left",
        "defender": 2,
        "defending_zone": "rear",
        "damage": 0,
        "destroyed": false
      },
      {
        "kind": "ship_moved",
        "round": 4,
        "phase": "ship",
        "ship": 1,
        "speed": 1,
        "from": [403.2573888516945, 329.56245884432934, 1.4688424623193603],
        "to": [409.36402854010214, 389.2508911550876, 1.4688424623193603]
      },
      {
        "kind": "shields_lost",
        "round": 4,
        "phase": "ship",
        "ship": 1,
        "zone": "front",
        "amount": 2,
        "shields": 1,
        "attack": false,
        "redirected": false
      },
      {"kind": "ship_activated", "round": 4, "phase": "ship", "ship": 2},
      {"kind": "hull_damaged", "round": 4, "phase": "ship", "ship": 2, "amount": 1, "attack": false},
      {"kind": "damage_card_dealt", "round": 4, "phase": "ship", "ship": 2, "face": "facedown"},
      {"kind": "dial_revealed", "round": 4, "phase": "ship", "ship": 2, "command": "squadron"},
      {"kind": "command_resolved", "round": 4, "phase": "ship", "ship": 2, "command": "squadron"},
      {
        "kind": "ship_moved",
        "round": 4,
        "phase": "ship",
        "ship": 2,
        "speed": 3,
        "from": [67.93018995848693, 324.0741773538916, -2.5096510213467633],
        "to": [-114.0427755320962, 209.62152929086812, -1.724252857949315]
      },
      {"kind": "ship_destroyed", "round": 4, "phase": "ship", "ship": 2},
      {"kind": "score_changed", "round": 4, "phase": "ship", "player": 0, "score": 171, "was": 114}
    ],
    "log_from": 0,
    "answered": 181,
    "seats": ["human", "human"],
    "you": 0
  },
  "clock": null
}

export default fixture
