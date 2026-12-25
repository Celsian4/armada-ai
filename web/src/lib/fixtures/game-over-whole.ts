// Made by tests/web/test_fixtures.py from the real server: do not edit. To make it again:
//   ARMADA_WRITE_FIXTURES=1 .venv/bin/pytest -q tests/web/test_fixtures.py
import type { ServerMessageOf } from '../types'

const fixture: ServerMessageOf<'game'> = {
  "type": "game",
  "view": {
    "scene": {
      "game_over": true,
      "result": {"scores": [114, 0], "winner": 0, "margin": 114},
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
      "round": 6,
      "phase": "over",
      "first_player": 1,
      "turn_player": 1,
      "players": [{"index": 0, "score": 114, "pass_tokens": 0}, {"index": 1, "score": 0, "pass_tokens": 0}],
      "ships": [
        {
          "uid": 0,
          "owner": 0,
          "card_id": "victory-ii-class-star-destroyer",
          "art": "victory",
          "name": "Victory II-class Star Destroyer",
          "pose": [180.5209378081126, 185.34636070372537, 1.1284389706379896],
          "speed": 0,
          "shields": [["front", 3], ["left", 1], ["right", 3], ["rear", 1]],
          "tokens": [["brace", "ready"], ["redirect", "ready"], ["redirect", "ready"]],
          "dials": ["concentrate_fire", "squadron"],
          "dial_count": 2,
          "revealed_dial": null,
          "command_tokens": [],
          "faceup": [],
          "facedown_count": 0,
          "destroyed": false,
          "activated": false,
          "base": [
            [187.1572809973131, 125.77112298640566],
            [230.8205333497871, 217.95311902686996],
            [173.88459461891208, 244.92159842104508],
            [130.22134226643809, 152.73960238058078]
          ],
          "zones": [
            [
              "front",
              [
                [188.9111313974115, 203.05976386444203],
                [219.766707439058, 199.2883679507025],
                [228.15690102835694, 217.00177111141917],
                [174.83594253436289, 242.2579660996149],
                [166.44574894506394, 224.54456293889822]
              ]
            ],
            [
              "left",
              [
                [188.9111313974115, 203.05976386444203],
                [166.44574894506394, 224.54456293889822],
                [141.2751681771672, 171.40435345674823],
                [172.13074421881367, 167.6329575430087]
              ]
            ],
            [
              "right",
              [
                [172.13074421881367, 167.6329575430087],
                [194.59612667116124, 146.1481584685525],
                [219.766707439058, 199.2883679507025],
                [188.9111313974115, 203.05976386444203]
              ]
            ],
            [
              "rear",
              [
                [172.13074421881367, 167.6329575430087],
                [141.2751681771672, 171.40435345674823],
                [132.88497458786824, 153.69095029603156],
                [186.2059330818623, 128.43475530783584],
                [194.59612667116124, 146.1481584685525]
              ]
            ]
          ],
          "arcs": [
            [
              "front",
              [
                [104784.08415392789, -12581.333164066167],
                [133362.13700931624, 47752.742133243235],
                [-47386.874834731396, 133366.96243221185],
                [-75964.92769011973, 73032.88713490247],
                [188.9111313974403, 203.05976386443484]
              ]
            ],
            [
              "left",
              [
                [188.9111313974167, 203.059763864453],
                [-75964.92769011973, 73032.88713490247],
                [-104423.04227831165, 12952.025885473646],
                [172.1307442188143, 167.63295754301]
              ]
            ],
            [
              "right",
              [
                [76325.96956573598, -72662.19441349497],
                [104784.08415392789, -12581.333164066167],
                [188.911131397414, 203.0597638644473],
                [172.1307442188116, 167.63295754300432]
              ]
            ],
            [
              "rear",
              [
                [47747.91671034762, -132996.2697108044],
                [76325.96956573598, -72662.19441349497],
                [172.1307442188174, 167.63295754301657],
                [-104423.04227831165, 12952.025885473646],
                [-133001.0951337, -47382.04941183578]
              ]
            ]
          ],
          "targeting": [
            ["front", [196.46230562778055, 219.00182670908703]],
            ["left", [161.85860233521467, 194.1860289495939]],
            ["right", [199.1832732810105, 176.50669245785684]],
            ["rear", [164.57956998844463, 151.6908946983637]]
          ],
          "title": "Victory II-class Star Destroyer 1",
          "number": 1,
          "hull": 8,
          "command": 3,
          "max_shields": [["front", 3], ["left", 3], ["right", 3], ["rear", 1]]
        },
        {
          "uid": 1,
          "owner": 0,
          "card_id": "victory-ii-class-star-destroyer",
          "art": "victory",
          "name": "Victory II-class Star Destroyer",
          "pose": [622.7469965014985, 408.5717781022421, -0.10195386447553623],
          "speed": 1,
          "shields": [["front", 1], ["left", 1], ["right", 0], ["rear", 1]],
          "tokens": [["brace", "ready"], ["redirect", "ready"], ["redirect", "ready"]],
          "dials": ["concentrate_fire", "navigate"],
          "dial_count": 2,
          "revealed_dial": null,
          "command_tokens": ["concentrate_fire", "repair"],
          "faceup": [],
          "facedown_count": 0,
          "destroyed": false,
          "activated": false,
          "base": [
            [568.80584320094, 382.4259948742405],
            [670.276178129229, 372.04470740394754],
            [676.6881498020571, 434.7175613302437],
            [575.217814873768, 445.09884880053664]
          ],
          "zones": [
            [
              "front",
              [
                [642.2452177230128, 406.5769424706956],
                [648.9918971536364, 376.2327121021329],
                [668.4901183751507, 374.23787647058646],
                [674.4949807354182, 432.9315015761654],
                [654.9967595139038, 434.9263372077118]
              ]
            ],
            [
              "left",
              [
                [642.2452177230128, 406.5769424706956],
                [654.9967595139038, 434.9263372077118],
                [596.5020958493608, 440.9108441023513],
                [603.2487752799842, 410.5666137337886]
              ]
            ],
            [
              "right",
              [
                [603.2487752799842, 410.5666137337886],
                [590.4972334890933, 382.2172189967724],
                [648.9918971536364, 376.2327121021329],
                [642.2452177230128, 406.5769424706956]
              ]
            ],
            [
              "rear",
              [
                [603.2487752799842, 410.5666137337886],
                [596.5020958493608, 440.9108441023513],
                [577.0038746278464, 442.9056797338977],
                [570.9990122675789, 384.2120546283188],
                [590.4972334890933, 382.2172189967724]
              ]
            ]
          ],
          "arcs": [
            [
              "front",
              [
                [23512.344982548282, -102455.22091706387],
                [89925.73470041923, -109249.88155384075],
                [110281.2003284445, 89711.55948201996],
                [43867.81061057358, 96506.22011879685],
                [642.2452177230157, 406.5769424706661]
              ]
            ],
            [
              "left",
              [
                [642.245217723025, 406.5769424706944],
                [43867.81061057358, 96506.22011879685],
                [-22266.85098954526, 103272.36447326835],
                [603.2487752799856, 410.5666137337884]
              ]
            ],
            [
              "right",
              [
                [-42622.31661757053, -95689.07656259237],
                [23512.344982548282, -102455.22091706387],
                [642.2452177230186, 406.57694247069503],
                [603.2487752799793, 410.56661373378904]
              ]
            ],
            [
              "rear",
              [
                [-109035.70633544149, -88894.41592581548],
                [-42622.31661757053, -95689.07656259237],
                [603.2487752799929, 410.5666137337877],
                [-22266.85098954526, 103272.36447326835],
                [-88680.24070741622, 110067.02511004523]
              ]
            ]
          ],
          "targeting": [
            ["front", [659.7936168223758, 404.7815904023038]],
            ["left", [624.8486983275922, 429.1145468891947]],
            ["right", [620.6452946754049, 388.0290093152895]],
            ["rear", [585.7003761806212, 412.3619658021804]]
          ],
          "title": "Victory II-class Star Destroyer 2",
          "number": 2,
          "hull": 8,
          "command": 3,
          "max_shields": [["front", 3], ["left", 3], ["right", 3], ["rear", 1]]
        },
        {
          "uid": 2,
          "owner": 1,
          "card_id": "nebulon-b-escort-frigate",
          "art": "nebulon-b",
          "name": "Nebulon-B Escort Frigate",
          "pose": [-106.5975167239116, 373.4379873594633, -3.2950491847442116],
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
            [-68.22830874628512, 389.25898224504635],
            [-138.39396180895568, 400.1116837653568],
            [-144.96672470153806, 357.61699247388026],
            [-74.80107163886753, 346.7642909535698]
          ],
          "zones": [
            [
              "front",
              [
                [-119.8400484286973, 375.4862437027332],
                [-123.48064273677954, 395.7812202507354],
                [-136.72317444156528, 397.82947659400526],
                [-142.6845175301865, 359.2877798412707],
                [-129.4419858254008, 357.23952349800084]
              ]
            ],
            [
              "left",
              [
                [-119.8400484286973, 375.4862437027332],
                [-129.4419858254008, 357.23952349800084],
                [-89.71439071104366, 351.09475446819124],
                [-93.35498501912588, 371.3897310161934]
              ]
            ],
            [
              "right",
              [
                [-93.35498501912588, 371.3897310161934],
                [-83.75304762242241, 389.6364512209258],
                [-123.48064273677954, 395.7812202507354],
                [-119.8400484286973, 375.4862437027332]
              ]
            ],
            [
              "rear",
              [
                [-93.35498501912588, 371.3897310161934],
                [-89.71439071104366, 351.09475446819124],
                [-76.47185900625794, 349.04649812492136],
                [-70.5105159176367, 387.5881948776559],
                [-83.75304762242241, 389.6364512209258]
              ]
            ]
          ],
          "arcs": [
            [
              "front",
              [
                [-18789.554448850417, 104452.28905397042],
                [-83645.96588624516, 114483.79655493838],
                [-114216.95608430283, -83165.9303821618],
                [-49360.544646908085, -93197.43788312975],
                [-119.84004842869156, 375.4862437027323]
              ]
            ],
            [
              "left",
              [
                [-119.84004842869237, 375.4862437027324],
                [-49360.544646908085, -93197.43788312975],
                [18576.35941540257, -103705.41307925149],
                [-93.35498501913163, 371.38973101619433]
              ]
            ],
            [
              "right",
              [
                [49147.34961346024, 93944.31385784868],
                [-18789.554448850417, 104452.28905397042],
                [-119.84004842869156, 375.4862437027323],
                [-93.35498501911376, 371.38973101619155]
              ]
            ],
            [
              "rear",
              [
                [114003.76105085501, 83912.80635688073],
                [49147.349613460225, 93944.31385784868],
                [-93.35498501912, 371.38973101622196],
                [18576.3594154026, -103705.41307925149],
                [83432.77085279734, -113736.92058021945]
              ]
            ]
          ],
          "targeting": [
            ["front", [-131.75832696300444, 377.329674411676]],
            ["left", [-108.68398680492903, 359.94839349600625]],
            ["right", [-104.51104664289416, 386.92758122292037]],
            ["rear", [-81.43670648481874, 369.5463003072506]]
          ],
          "title": "Nebulon-B Escort Frigate 1",
          "number": 1,
          "hull": 5,
          "command": 2,
          "max_shields": [["front", 3], ["left", 1], ["right", 1], ["rear", 2]]
        },
        {
          "uid": 3,
          "owner": 1,
          "card_id": "nebulon-b-escort-frigate",
          "art": "nebulon-b",
          "name": "Nebulon-B Escort Frigate",
          "pose": [2.2005251685425122, 506.2129029972, -2.267710028877877],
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
            [8.499569466171451, 547.2351169907975],
            [-37.07207106410452, 492.7904149585583],
            [-4.0985191290864265, 465.1906890036025],
            [41.473121401189545, 519.6353910358416]
          ],
          "zones": [
            [
              "front",
              [
                [-6.400319663932105, 495.9374240221013],
                [-25.65386446930553, 503.3158393280785],
                [-34.25470930178015, 493.0403603529798],
                [-4.348464523507925, 468.00805076592684],
                [4.2523803089666945, 478.2835297410255]
              ]
            ],
            [
              "left",
              [
                [-6.400319663932105, 495.9374240221013],
                [4.2523803089666945, 478.2835297410255],
                [30.054914806390553, 509.10996666632155],
                [10.801370001017132, 516.4883819722986]
              ]
            ],
            [
              "right",
              [
                [10.801370001017132, 516.4883819722986],
                [0.1486700281183282, 534.1422762533746],
                [-25.65386446930553, 503.3158393280785],
                [-6.400319663932105, 495.9374240221013]
              ]
            ],
            [
              "rear",
              [
                [10.801370001017132, 516.4883819722986],
                [30.054914806390553, 509.10996666632155],
                [38.65575963886518, 519.3854456414201],
                [8.74951486059295, 544.4177552284732],
                [0.1486700281183282, 534.1422762533746]
              ]
            ]
          ],
          "arcs": [
            [
              "front",
              [
                [-98742.52752670713, 38333.96463416141],
                [-140865.88759104998, -11991.056818077755],
                [12499.470246243494, -140361.87521322133],
                [54622.83031058633, -90036.85376098217],
                [-6.4003196639283715, 495.9374240221058]
              ]
            ],
            [
              "left",
              [
                [-6.400319663928904, 495.9374240221052],
                [54622.83031058633, -90036.85376098217],
                [98746.9285770442, -37321.53882816703],
                [10.801370001013396, 516.4883819722942]
              ]
            ],
            [
              "right",
              [
                [-54618.429260249264, 91049.27956697653],
                [-98742.52752670713, 38333.96463416141],
                [-6.4003196639283715, 495.9374240221058],
                [10.801370001025, 516.488381972308]
              ]
            ],
            [
              "rear",
              [
                [-12495.069195906413, 141374.30101921572],
                [-54618.42926024927, 91049.27956697653],
                [10.801370000995748, 516.4883819723184],
                [98746.92857704422, -37321.53882816702],
                [140870.28864138707, 13003.482624072152]
              ]
            ]
          ],
          "targeting": [
            ["front", [-14.141080013159264, 486.68949294451255]],
            ["left", [12.66771084093779, 497.45159464173145]],
            ["right", [-8.266660503852766, 514.9742113526686]],
            ["rear", [18.54213035024429, 525.7363130498875]]
          ],
          "title": "Nebulon-B Escort Frigate 2",
          "number": 2,
          "hull": 5,
          "command": 2,
          "max_shields": [["front", 3], ["left", 1], ["right", 1], ["rear", 2]]
        },
        {
          "uid": 4,
          "owner": 1,
          "card_id": "nebulon-b-escort-frigate",
          "art": "nebulon-b",
          "name": "Nebulon-B Escort Frigate",
          "pose": [143.58225537643247, 100.40698474604415, -0.9415482717033732],
          "speed": 2,
          "shields": [["front", 1], ["left", 1], ["right", 1], ["rear", 2]],
          "tokens": [["evade", "ready"], ["brace", "ready"], ["brace", "ready"]],
          "dials": null,
          "dial_count": 1,
          "revealed_dial": null,
          "command_tokens": [],
          "faceup": [],
          "facedown_count": 0,
          "destroyed": false,
          "activated": false,
          "base": [
            [105.30708079127926, 116.45413435200352],
            [147.09320773954147, 59.05274417141892],
            [181.8574299615857, 84.35983514008477],
            [140.07130301332347, 141.76122532066935]
          ],
          "zones": [
            [
              "front",
              [
                [151.46865116666788, 89.5734829373141],
                [139.64667851923065, 72.68026054715874],
                [147.53307430946606, 61.84675873842869],
                [179.0634153945759, 84.79970171000934],
                [171.1770196043405, 95.63320351873939]
              ]
            ],
            [
              "left",
              [
                [151.46865116666788, 89.5734829373141],
                [171.1770196043405, 95.63320351873939],
                [147.5178322336343, 128.13370894492954],
                [135.69585958619706, 111.2404865547742]
              ]
            ],
            [
              "right",
              [
                [135.69585958619706, 111.2404865547742],
                [115.98749114852444, 105.1807659733489],
                [139.64667851923065, 72.68026054715874],
                [151.46865116666788, 89.5734829373141]
              ]
            ],
            [
              "rear",
              [
                [135.69585958619706, 111.2404865547742],
                [147.5178322336343, 128.13370894492954],
                [139.6314364433989, 138.9672107536596],
                [108.10109535828904, 116.01426778207895],
                [115.98749114852444, 105.1807659733489]
              ]
            ]
          ],
          "arcs": [
            [
              "front",
              [
                [-60474.03210492166, -86542.33621016705],
                [-21849.746240852306, -139600.32136574242],
                [139844.31060586488, -21892.921511482687],
                [101220.02474179554, 31165.063644092665],
                [151.46865116666444, 89.5734829373188]
              ]
            ],
            [
              "left",
              [
                [151.46865116666493, 89.57348293731812],
                [101220.02474179554, 31165.063644092665],
                [60761.19661567455, 86743.15017965912],
                [135.6958595862005, 111.24048655476949]
              ]
            ],
            [
              "right",
              [
                [-100932.86023104266, -30964.249674600596],
                [-60474.03210492166, -86542.33621016705],
                [151.46865116666444, 89.5734829373188],
                [135.69585958618984, 111.24048655478411]
              ]
            ],
            [
              "rear",
              [
                [-139557.14609511202, 22093.735480974785],
                [-100932.86023104265, -30964.24967460061],
                [135.69585958617267, 111.24048655475825],
                [60761.19661567453, 86743.15017965913],
                [22136.910751605166, 139801.13533523452]
              ]
            ]
          ],
          "targeting": [
            ["front", [158.56640737787973, 79.82333130945705]],
            ["left", [154.6178747562209, 108.44051478609737]],
            ["right", [132.54663599664403, 92.37345470599092]],
            ["rear", [128.59810337498521, 120.99063818263124]]
          ],
          "title": "Nebulon-B Escort Frigate 3",
          "number": 3,
          "hull": 5,
          "command": 2,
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
        {"kind": "dial_revealed", "data": [3, "repair"]},
        {"kind": "ship_destroyed", "data": [3]},
        {"kind": "dial_revealed", "data": [0, "navigate"]},
        {"kind": "dial_revealed", "data": [4, "squadron"]},
        {"kind": "dial_set", "data": [2]},
        {"kind": "dial_set", "data": [4]},
        {"kind": "dial_set", "data": [0, "squadron"]},
        {"kind": "dial_set", "data": [1, "concentrate_fire"]},
        {"kind": "dial_revealed", "data": [2, "squadron"]},
        {"kind": "dial_revealed", "data": [0, "squadron"]},
        {"kind": "dial_revealed", "data": [4, "navigate"]},
        {"kind": "dial_revealed", "data": [1, "squadron"]},
        {"kind": "dial_set", "data": [2]},
        {"kind": "dial_set", "data": [4]},
        {"kind": "dial_set", "data": [0, "navigate"]},
        {"kind": "dial_set", "data": [1, "repair"]},
        {"kind": "dial_revealed", "data": [2, "concentrate_fire"]},
        {"kind": "ship_destroyed", "data": [2]},
        {"kind": "dial_revealed", "data": [0, "concentrate_fire"]},
        {"kind": "dial_revealed", "data": [4, "repair"]},
        {"kind": "dial_revealed", "data": [1, "concentrate_fire"]},
        {"kind": "dial_set", "data": [4]},
        {"kind": "dial_set", "data": [0, "concentrate_fire"]},
        {"kind": "dial_set", "data": [1, "concentrate_fire"]},
        {"kind": "dial_revealed", "data": [4, "squadron"]},
        {"kind": "dial_revealed", "data": [0, "squadron"]},
        {"kind": "dial_revealed", "data": [1, "concentrate_fire"]},
        {"kind": "dial_set", "data": [4]},
        {"kind": "dial_set", "data": [0, "squadron"]},
        {"kind": "dial_set", "data": [1, "navigate"]},
        {"kind": "dial_revealed", "data": [4, "navigate"]},
        {"kind": "dial_revealed", "data": [1, "repair"]},
        {"kind": "dial_revealed", "data": [0, "navigate"]}
      ],
      "trace": {
        "ship": 0,
        "start": [
          [187.1572809973131, 125.77112298640566],
          [230.8205333497871, 217.95311902686996],
          [173.88459461891208, 244.92159842104508],
          [130.22134226643809, 152.73960238058078]
        ],
        "tool": [],
        "planned": [
          [187.1572809973131, 125.77112298640566],
          [230.8205333497871, 217.95311902686996],
          [173.88459461891208, 244.92159842104508],
          [130.22134226643809, 152.73960238058078]
        ],
        "actual": [
          [187.1572809973131, 125.77112298640566],
          [230.8205333497871, 217.95311902686996],
          [173.88459461891208, 244.92159842104508],
          [130.22134226643809, 152.73960238058078]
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
      "attack": null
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
        "kind": "ship_moved",
        "round": 2,
        "phase": "ship",
        "ship": 1,
        "speed": 1,
        "from": [322.2242056944424, 213.38504315077452, 1.0761433806206362],
        "to": [346.3146020635179, 292.10477199108504, 0.683444298921912]
      },
      {"kind": "ship_activated", "round": 2, "phase": "ship", "ship": 3},
      {"kind": "dial_revealed", "round": 2, "phase": "ship", "ship": 3, "command": "repair"},
      {"kind": "command_token_gained", "round": 2, "phase": "ship", "ship": 3, "command": "repair"},
      {"kind": "command_resolved", "round": 2, "phase": "ship", "ship": 3, "command": "repair"},
      {"kind": "command_token_spent", "round": 2, "phase": "ship", "ship": 3, "command": "repair"},
      {
        "kind": "ship_moved",
        "round": 2,
        "phase": "ship",
        "ship": 3,
        "speed": 3,
        "from": [117.73426172417173, 644.2417250507641, -2.267710028877877],
        "to": [2.2005251685425122, 506.2129029972, -2.267710028877877]
      },
      {"kind": "ship_destroyed", "round": 2, "phase": "ship", "ship": 3},
      {"kind": "score_changed", "round": 2, "phase": "ship", "player": 0, "score": 57, "was": 0},
      {"kind": "ship_activated", "round": 2, "phase": "ship", "ship": 0},
      {"kind": "dial_revealed", "round": 2, "phase": "ship", "ship": 0, "command": "navigate"},
      {"kind": "command_token_gained", "round": 2, "phase": "ship", "ship": 0, "command": "navigate"},
      {"kind": "command_resolved", "round": 2, "phase": "ship", "ship": 0, "command": "navigate"},
      {"kind": "command_token_spent", "round": 2, "phase": "ship", "ship": 0, "command": "navigate"},
      {"kind": "speed_changed", "round": 2, "phase": "ship", "ship": 0, "speed": 0, "was": 1},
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
        "to": [134.58066130161984, 569.70963403617, -1.7269464351008215]
      },
      {"kind": "round_started", "round": 3, "phase": "command"},
      {"kind": "phase_started", "round": 3, "phase": "command"},
      {"kind": "dial_set", "round": 3, "phase": "command", "ship": 2},
      {"kind": "dial_set", "round": 3, "phase": "command", "ship": 4},
      {"kind": "dial_set", "round": 3, "phase": "command", "ship": 0, "command": "squadron"},
      {"kind": "dial_set", "round": 3, "phase": "command", "ship": 1, "command": "concentrate_fire"},
      {"kind": "phase_started", "round": 3, "phase": "ship"},
      {"kind": "ship_activated", "round": 3, "phase": "ship", "ship": 2},
      {"kind": "dial_revealed", "round": 3, "phase": "ship", "ship": 2, "command": "squadron"},
      {
        "kind": "attack_declared",
        "round": 3,
        "phase": "ship",
        "attacker": 2,
        "attacking_zone": "rear",
        "defender": 1,
        "defending_zone": "left",
        "range": "close",
        "obstructed": false
      },
      {
        "kind": "dice_rolled",
        "round": 3,
        "phase": "ship",
        "attacker": 2,
        "pool": [{"color": "red", "face": "blank"}, {"color": "red", "face": "blank"}]
      },
      {
        "kind": "defense_token_spent",
        "round": 3,
        "phase": "ship",
        "ship": 1,
        "token_index": 0,
        "token_type": "brace",
        "state": "exhausted"
      },
      {
        "kind": "attack_ended",
        "round": 3,
        "phase": "ship",
        "attacker": 2,
        "attacking_zone": "rear",
        "defender": 1,
        "defending_zone": "left",
        "damage": 0,
        "destroyed": false
      },
      {
        "kind": "attack_declared",
        "round": 3,
        "phase": "ship",
        "attacker": 2,
        "attacking_zone": "front",
        "defender": 0,
        "defending_zone": "front",
        "range": "close",
        "obstructed": false
      },
      {
        "kind": "dice_rolled",
        "round": 3,
        "phase": "ship",
        "attacker": 2,
        "pool": [
          {"color": "red", "face": "accuracy"},
          {"color": "red", "face": "blank"},
          {"color": "red", "face": "blank"}
        ]
      },
      {
        "kind": "attack_ended",
        "round": 3,
        "phase": "ship",
        "attacker": 2,
        "attacking_zone": "front",
        "defender": 0,
        "defending_zone": "front",
        "damage": 0,
        "destroyed": false
      },
      {
        "kind": "ship_moved",
        "round": 3,
        "phase": "ship",
        "ship": 2,
        "speed": 3,
        "from": [250.79716465618702, 380.9925873445359, -2.9023501030454875],
        "to": [63.263977197500296, 323.9310368277585, -3.2950491847442116]
      },
      {"kind": "ship_activated", "round": 3, "phase": "ship", "ship": 0},
      {"kind": "dial_revealed", "round": 3, "phase": "ship", "ship": 0, "command": "squadron"},
      {"kind": "command_token_gained", "round": 3, "phase": "ship", "ship": 0, "command": "squadron"},
      {"kind": "command_resolved", "round": 3, "phase": "ship", "ship": 0, "command": "squadron"},
      {"kind": "command_token_spent", "round": 3, "phase": "ship", "ship": 0, "command": "squadron"},
      {
        "kind": "attack_declared",
        "round": 3,
        "phase": "ship",
        "attacker": 0,
        "attacking_zone": "front",
        "defender": 4,
        "defending_zone": "front",
        "range": "long",
        "obstructed": false
      },
      {
        "kind": "dice_rolled",
        "round": 3,
        "phase": "ship",
        "attacker": 0,
        "pool": [
          {"color": "red", "face": "hit_hit"},
          {"color": "red", "face": "blank"},
          {"color": "red", "face": "accuracy"}
        ]
      },
      {
        "kind": "accuracy_spent",
        "round": 3,
        "phase": "ship",
        "attacker": 0,
        "defender": 4,
        "token_index": 0,
        "token_type": "evade"
      },
      {
        "kind": "shields_lost",
        "round": 3,
        "phase": "ship",
        "ship": 4,
        "zone": "front",
        "amount": 2,
        "shields": 1,
        "attack": true,
        "redirected": false
      },
      {
        "kind": "attack_ended",
        "round": 3,
        "phase": "ship",
        "attacker": 0,
        "attacking_zone": "front",
        "defender": 4,
        "defending_zone": "front",
        "damage": 2,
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
        "obstructed": false
      },
      {
        "kind": "dice_rolled",
        "round": 3,
        "phase": "ship",
        "attacker": 0,
        "pool": [
          {"color": "red", "face": "blank"},
          {"color": "red", "face": "crit"},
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
          {"color": "red", "face": "blank"},
          {"color": "red", "face": "blank"},
          {"color": "blue", "face": "hit"}
        ]
      },
      {
        "kind": "defense_token_changed",
        "round": 3,
        "phase": "ship",
        "ship": 2,
        "token_index": 0,
        "token_type": "evade",
        "state": "discarded",
        "was": "exhausted"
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
      {"kind": "ship_activated", "round": 3, "phase": "ship", "ship": 4},
      {"kind": "dial_revealed", "round": 3, "phase": "ship", "ship": 4, "command": "navigate"},
      {"kind": "command_token_gained", "round": 3, "phase": "ship", "ship": 4, "command": "navigate"},
      {
        "kind": "ship_moved",
        "round": 3,
        "phase": "ship",
        "ship": 4,
        "speed": 2,
        "from": [134.58066130161984, 569.70963403617, -1.7269464351008215],
        "to": [102.61162852464261, 437.3575418972592, -1.3342473534020973]
      },
      {"kind": "ship_activated", "round": 3, "phase": "ship", "ship": 1},
      {"kind": "dial_revealed", "round": 3, "phase": "ship", "ship": 1, "command": "squadron"},
      {
        "kind": "attack_declared",
        "round": 3,
        "phase": "ship",
        "attacker": 1,
        "attacking_zone": "left",
        "defender": 4,
        "defending_zone": "front",
        "range": "long",
        "obstructed": false
      },
      {
        "kind": "dice_rolled",
        "round": 3,
        "phase": "ship",
        "attacker": 1,
        "pool": [{"color": "red", "face": "blank"}, {"color": "red", "face": "hit_hit"}]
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
        "kind": "shields_lost",
        "round": 3,
        "phase": "ship",
        "ship": 4,
        "zone": "front",
        "amount": 1,
        "shields": 0,
        "attack": true,
        "redirected": false
      },
      {
        "kind": "attack_ended",
        "round": 3,
        "phase": "ship",
        "attacker": 1,
        "attacking_zone": "left",
        "defender": 4,
        "defending_zone": "front",
        "damage": 1,
        "destroyed": false
      },
      {
        "kind": "ship_moved",
        "round": 3,
        "phase": "ship",
        "ship": 1,
        "speed": 1,
        "from": [346.3146020635179, 292.10477199108504, 0.683444298921912],
        "to": [398.69596222645015, 355.61332270193316, 0.2907452172231879]
      },
      {
        "kind": "defense_token_changed",
        "round": 3,
        "phase": "ship",
        "ship": 1,
        "token_index": 0,
        "token_type": "brace",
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
        "zone": "front",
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
      {"kind": "dial_set", "round": 4, "phase": "command", "ship": 1, "command": "repair"},
      {"kind": "phase_started", "round": 4, "phase": "ship"},
      {"kind": "ship_activated", "round": 4, "phase": "ship", "ship": 2},
      {"kind": "dial_revealed", "round": 4, "phase": "ship", "ship": 2, "command": "concentrate_fire"},
      {
        "kind": "ship_moved",
        "round": 4,
        "phase": "ship",
        "ship": 2,
        "speed": 3,
        "from": [63.263977197500296, 323.9310368277585, -3.2950491847442116],
        "to": [-106.5975167239116, 373.4379873594633, -3.2950491847442116]
      },
      {"kind": "ship_destroyed", "round": 4, "phase": "ship", "ship": 2},
      {"kind": "score_changed", "round": 4, "phase": "ship", "player": 0, "score": 114, "was": 57},
      {"kind": "ship_activated", "round": 4, "phase": "ship", "ship": 0},
      {"kind": "dial_revealed", "round": 4, "phase": "ship", "ship": 0, "command": "concentrate_fire"},
      {"kind": "ship_activated", "round": 4, "phase": "ship", "ship": 4},
      {"kind": "dial_revealed", "round": 4, "phase": "ship", "ship": 4, "command": "repair"},
      {"kind": "command_resolved", "round": 4, "phase": "ship", "ship": 4, "command": "repair"},
      {
        "kind": "shields_gained",
        "round": 4,
        "phase": "ship",
        "ship": 4,
        "zone": "front",
        "amount": 1,
        "shields": 1
      },
      {
        "kind": "ship_moved",
        "round": 4,
        "phase": "ship",
        "ship": 4,
        "speed": 2,
        "from": [102.61162852464261, 437.3575418972592, -1.3342473534020973],
        "to": [145.10689127749438, 308.0004856776302, -1.7269464351008215]
      },
      {"kind": "ship_activated", "round": 4, "phase": "ship", "ship": 1},
      {"kind": "dial_revealed", "round": 4, "phase": "ship", "ship": 1, "command": "concentrate_fire"},
      {"kind": "command_token_gained", "round": 4, "phase": "ship", "ship": 1, "command": "concentrate_fire"},
      {
        "kind": "ship_moved",
        "round": 4,
        "phase": "ship",
        "ship": 1,
        "speed": 1,
        "from": [398.69596222645015, 355.61332270193316, 0.2907452172231879],
        "to": [471.39369893664497, 394.2420941440379, -0.10195386447553623]
      },
      {
        "kind": "shields_lost",
        "round": 4,
        "phase": "ship",
        "ship": 1,
        "zone": "left",
        "amount": 2,
        "shields": 1,
        "attack": false,
        "redirected": false
      },
      {"kind": "round_started", "round": 5, "phase": "command"},
      {"kind": "phase_started", "round": 5, "phase": "command"},
      {"kind": "dial_set", "round": 5, "phase": "command", "ship": 4},
      {"kind": "dial_set", "round": 5, "phase": "command", "ship": 0, "command": "concentrate_fire"},
      {"kind": "dial_set", "round": 5, "phase": "command", "ship": 1, "command": "concentrate_fire"},
      {"kind": "phase_started", "round": 5, "phase": "ship"},
      {"kind": "ship_activated", "round": 5, "phase": "ship", "ship": 4},
      {"kind": "dial_revealed", "round": 5, "phase": "ship", "ship": 4, "command": "squadron"},
      {"kind": "command_token_gained", "round": 5, "phase": "ship", "ship": 4, "command": "squadron"},
      {"kind": "command_token_discarded", "round": 5, "phase": "ship", "ship": 4, "command": "squadron"},
      {
        "kind": "attack_declared",
        "round": 5,
        "phase": "ship",
        "attacker": 4,
        "attacking_zone": "left",
        "defender": 1,
        "defending_zone": "right",
        "range": "long",
        "obstructed": true
      },
      {
        "kind": "attack_ended",
        "round": 5,
        "phase": "ship",
        "attacker": 4,
        "attacking_zone": "left",
        "defender": 1,
        "defending_zone": "right",
        "damage": 0,
        "destroyed": false
      },
      {
        "kind": "attack_declared",
        "round": 5,
        "phase": "ship",
        "attacker": 4,
        "attacking_zone": "rear",
        "defender": 1,
        "defending_zone": "rear",
        "range": "long",
        "obstructed": true
      },
      {
        "kind": "dice_rolled",
        "round": 5,
        "phase": "ship",
        "attacker": 4,
        "pool": [{"color": "red", "face": "accuracy"}]
      },
      {"kind": "command_resolved", "round": 5, "phase": "ship", "ship": 4, "command": "concentrate_fire"},
      {"kind": "command_token_spent", "round": 5, "phase": "ship", "ship": 4, "command": "concentrate_fire"},
      {
        "kind": "dice_changed",
        "round": 5,
        "phase": "ship",
        "attacker": 4,
        "pool": [{"color": "red", "face": "crit"}]
      },
      {
        "kind": "defense_token_spent",
        "round": 5,
        "phase": "ship",
        "ship": 1,
        "token_index": 1,
        "token_type": "redirect",
        "state": "exhausted"
      },
      {"kind": "damage_totaled", "round": 5, "phase": "ship", "attacker": 4, "defender": 1, "damage": 1},
      {
        "kind": "shields_lost",
        "round": 5,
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
        "round": 5,
        "phase": "ship",
        "attacker": 4,
        "attacking_zone": "rear",
        "defender": 1,
        "defending_zone": "rear",
        "damage": 1,
        "destroyed": false
      },
      {"kind": "command_resolved", "round": 5, "phase": "ship", "ship": 4, "command": "navigate"},
      {"kind": "command_token_spent", "round": 5, "phase": "ship", "ship": 4, "command": "navigate"},
      {"kind": "speed_changed", "round": 5, "phase": "ship", "ship": 4, "speed": 1, "was": 2},
      {
        "kind": "ship_moved",
        "round": 5,
        "phase": "ship",
        "ship": 4,
        "speed": 1,
        "from": [145.10689127749438, 308.0004856776302, -1.7269464351008215],
        "to": [122.46883753284519, 234.9183929507175, -1.3342473534020973]
      },
      {"kind": "ship_activated", "round": 5, "phase": "ship", "ship": 0},
      {"kind": "dial_revealed", "round": 5, "phase": "ship", "ship": 0, "command": "squadron"},
      {"kind": "ship_activated", "round": 5, "phase": "ship", "ship": 1},
      {"kind": "dial_revealed", "round": 5, "phase": "ship", "ship": 1, "command": "concentrate_fire"},
      {
        "kind": "attack_declared",
        "round": 5,
        "phase": "ship",
        "attacker": 1,
        "attacking_zone": "rear",
        "defender": 4,
        "defending_zone": "rear",
        "range": "long",
        "obstructed": true
      },
      {
        "kind": "dice_rolled",
        "round": 5,
        "phase": "ship",
        "attacker": 1,
        "pool": [{"color": "red", "face": "blank"}]
      },
      {"kind": "command_resolved", "round": 5, "phase": "ship", "ship": 1, "command": "concentrate_fire"},
      {
        "kind": "dice_changed",
        "round": 5,
        "phase": "ship",
        "attacker": 1,
        "pool": [{"color": "red", "face": "blank"}, {"color": "red", "face": "crit"}]
      },
      {
        "kind": "defense_token_spent",
        "round": 5,
        "phase": "ship",
        "ship": 4,
        "token_index": 0,
        "token_type": "evade",
        "state": "exhausted"
      },
      {
        "kind": "dice_changed",
        "round": 5,
        "phase": "ship",
        "attacker": 1,
        "pool": [{"color": "red", "face": "blank"}]
      },
      {
        "kind": "defense_token_spent",
        "round": 5,
        "phase": "ship",
        "ship": 4,
        "token_index": 1,
        "token_type": "brace",
        "state": "exhausted"
      },
      {
        "kind": "attack_ended",
        "round": 5,
        "phase": "ship",
        "attacker": 1,
        "attacking_zone": "rear",
        "defender": 4,
        "defending_zone": "rear",
        "damage": 0,
        "destroyed": false
      },
      {
        "kind": "ship_moved",
        "round": 5,
        "phase": "ship",
        "ship": 1,
        "speed": 1,
        "from": [471.39369893664497, 394.2420941440379, -0.10195386447553623],
        "to": [550.0492597913037, 369.9430066601373, 0.2907452172231879]
      },
      {
        "kind": "defense_token_changed",
        "round": 5,
        "phase": "ship",
        "ship": 1,
        "token_index": 1,
        "token_type": "redirect",
        "state": "ready",
        "was": "exhausted"
      },
      {
        "kind": "defense_token_changed",
        "round": 5,
        "phase": "ship",
        "ship": 4,
        "token_index": 0,
        "token_type": "evade",
        "state": "ready",
        "was": "exhausted"
      },
      {
        "kind": "defense_token_changed",
        "round": 5,
        "phase": "ship",
        "ship": 4,
        "token_index": 1,
        "token_type": "brace",
        "state": "ready",
        "was": "exhausted"
      },
      {
        "kind": "shields_lost",
        "round": 5,
        "phase": "ship",
        "ship": 1,
        "zone": "right",
        "amount": 2,
        "shields": 0,
        "attack": false,
        "redirected": false
      },
      {"kind": "round_started", "round": 6, "phase": "command"},
      {"kind": "phase_started", "round": 6, "phase": "command"},
      {"kind": "dial_set", "round": 6, "phase": "command", "ship": 4},
      {"kind": "dial_set", "round": 6, "phase": "command", "ship": 0, "command": "squadron"},
      {"kind": "dial_set", "round": 6, "phase": "command", "ship": 1, "command": "navigate"},
      {"kind": "phase_started", "round": 6, "phase": "ship"},
      {"kind": "ship_activated", "round": 6, "phase": "ship", "ship": 4},
      {"kind": "dial_revealed", "round": 6, "phase": "ship", "ship": 4, "command": "navigate"},
      {
        "kind": "attack_declared",
        "round": 6,
        "phase": "ship",
        "attacker": 4,
        "attacking_zone": "left",
        "defender": 0,
        "defending_zone": "left",
        "range": "close",
        "obstructed": false
      },
      {
        "kind": "dice_rolled",
        "round": 6,
        "phase": "ship",
        "attacker": 4,
        "pool": [{"color": "red", "face": "hit_hit"}, {"color": "blue", "face": "accuracy"}]
      },
      {
        "kind": "shields_lost",
        "round": 6,
        "phase": "ship",
        "ship": 0,
        "zone": "left",
        "amount": 2,
        "shields": 1,
        "attack": true,
        "redirected": false
      },
      {
        "kind": "attack_ended",
        "round": 6,
        "phase": "ship",
        "attacker": 4,
        "attacking_zone": "left",
        "defender": 0,
        "defending_zone": "left",
        "damage": 2,
        "destroyed": false
      },
      {
        "kind": "attack_declared",
        "round": 6,
        "phase": "ship",
        "attacker": 4,
        "attacking_zone": "front",
        "defender": 0,
        "defending_zone": "left",
        "range": "close",
        "obstructed": false
      },
      {
        "kind": "dice_rolled",
        "round": 6,
        "phase": "ship",
        "attacker": 4,
        "pool": [
          {"color": "red", "face": "accuracy"},
          {"color": "red", "face": "blank"},
          {"color": "red", "face": "blank"}
        ]
      },
      {
        "kind": "attack_ended",
        "round": 6,
        "phase": "ship",
        "attacker": 4,
        "attacking_zone": "front",
        "defender": 0,
        "defending_zone": "left",
        "damage": 0,
        "destroyed": false
      },
      {"kind": "command_resolved", "round": 6, "phase": "ship", "ship": 4, "command": "navigate"},
      {"kind": "speed_changed", "round": 6, "phase": "ship", "ship": 4, "speed": 2, "was": 1},
      {
        "kind": "ship_moved",
        "round": 6,
        "phase": "ship",
        "ship": 4,
        "speed": 2,
        "from": [122.46883753284519, 234.9183929507175, -1.3342473534020973],
        "to": [143.58225537643247, 100.40698474604415, -0.9415482717033732]
      },
      {"kind": "ship_activated", "round": 6, "phase": "ship", "ship": 1},
      {"kind": "dial_revealed", "round": 6, "phase": "ship", "ship": 1, "command": "repair"},
      {"kind": "command_token_gained", "round": 6, "phase": "ship", "ship": 1, "command": "repair"},
      {
        "kind": "ship_moved",
        "round": 6,
        "phase": "ship",
        "ship": 1,
        "speed": 1,
        "from": [550.0492597913037, 369.9430066601373, 0.2907452172231879],
        "to": [622.7469965014985, 408.5717781022421, -0.10195386447553623]
      },
      {"kind": "ship_activated", "round": 6, "phase": "ship", "ship": 0},
      {"kind": "dial_revealed", "round": 6, "phase": "ship", "ship": 0, "command": "navigate"},
      {"kind": "command_resolved", "round": 6, "phase": "ship", "ship": 0, "command": "navigate"}
    ],
    "log_from": 0,
    "answered": 231,
    "seats": ["human", "human"],
    "you": 0
  }
}

export default fixture
