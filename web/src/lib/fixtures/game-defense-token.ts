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
          "circle": [[451.22634189754933, 424.0277181512868], 40.0]
        },
        {
          "name": "asteroid_field_1",
          "kind": "asteroid",
          "pieces": [
            [
              [656.7531052067462, 559.688550285544],
              [558.3374583173066, 536.4644152675695],
              [560.2016732815277, 477.9706147194159],
              [645.6212976578719, 479.8381723234153],
              [676.2554955758352, 524.4088568360303]
            ]
          ],
          "circle": null
        },
        {
          "name": "debris_field_1",
          "kind": "debris",
          "pieces": [
            [
              [326.4150667836032, 629.0343037600344],
              [276.9145535444651, 641.2694657557711],
              [264.4548666114296, 586.7739962052594],
              [319.1748610992402, 579.3092655835975]
            ],
            [
              [276.9145535444651, 641.2694657557711],
              [226.29141561883233, 628.5298461946396],
              [229.2656474945155, 583.3507144549784],
              [264.4548666114296, 586.7739962052594]
            ]
          ],
          "circle": null
        }
      ],
      "round": 3,
      "phase": "ship",
      "first_player": 1,
      "turn_player": 0,
      "players": [{"index": 0, "score": 0, "pass_tokens": 0}, {"index": 1, "score": 0, "pass_tokens": 0}],
      "ships": [
        {
          "uid": 0,
          "owner": 0,
          "card_id": "victory-ii-class-star-destroyer",
          "name": "Victory II-class Star Destroyer",
          "pose": [330.79427757002406, 244.56051711034286, 0.6289435503139991],
          "speed": 1,
          "shields": [["front", 3], ["left", 3], ["right", 1], ["rear", 1]],
          "tokens": [["brace", "exhausted"], ["redirect", "ready"], ["redirect", "exhausted"]],
          "dials": null,
          "dial_count": 2,
          "revealed_dial": null,
          "command_tokens": ["concentrate_fire"],
          "faceup": [],
          "facedown_count": 0,
          "destroyed": false,
          "activated": false,
          "base": [
            [308.08431500825816, 189.08522891421728],
            [390.5665598341004, 249.0908893846247],
            [353.50424013178997, 300.03580530646843],
            [271.0219953059477, 240.03014483606103]
          ],
          "zones": [
            [
              "front",
              [
                [346.643806967931, 256.09101657328387],
                [371.92314994018864, 238.00110726198628],
                [387.7726793380955, 249.5316067249273],
                [353.06352279148734, 297.2419248104635],
                [337.2139933935804, 285.7114253475225]
              ]
            ],
            [
              "left",
              [
                [346.643806967931, 256.09101657328387],
                [337.2139933935804, 285.7114253475225],
                [289.6654051998595, 251.11992695869944],
                [314.9447481721171, 233.03001764740182]
              ]
            ],
            [
              "right",
              [
                [314.9447481721171, 233.03001764740182],
                [324.37456174646775, 203.4096088731632],
                [371.92314994018864, 238.00110726198628],
                [346.643806967931, 256.09101657328387]
              ]
            ],
            [
              "rear",
              [
                [314.9447481721171, 233.03001764740182],
                [289.6654051998595, 251.11992695869944],
                [273.81587580195264, 239.5894274957584],
                [308.5250323485608, 191.87910941022216],
                [324.37456174646775, 203.4096088731632]
              ]
            ]
          ],
          "arcs": [
            [
              "front",
              [
                [86039.33184851905, -61065.6354624016],
                [140024.8190778148, -21791.30649802189],
                [22366.661292702258, 139938.58531735511],
                [-31618.82593659347, 100664.25635297544],
                [346.64380696795286, 256.0910165732638]
              ]
            ],
            [
              "left",
              [
                [346.6438069679408, 256.09101657329103],
                [-31618.82593659347, 100664.25635297544],
                [-85377.74329337898, 61554.7564966223],
                [314.9447481721183, 233.03001764740267]
              ]
            ],
            [
              "right",
              [
                [32280.414491733565, -100175.13531875472],
                [86039.33184851905, -61065.6354624016],
                [346.64380696793575, 256.09101657328733],
                [314.94474817211324, 233.03001764739898]
              ]
            ],
            [
              "rear",
              [
                [-21705.072737562215, -139449.46428313444],
                [32280.414491733565, -100175.13531875472],
                [314.94474817212415, 233.03001764740696],
                [-85377.74329337898, 61554.7564966223],
                [-139363.23052267477, 22280.427532242582]
              ]
            ]
          ],
          "targeting": [
            ["front", [360.9083834260473, 266.4684660899308]],
            ["left", [318.6460727787112, 261.2591284402805]],
            ["right", [342.94248236133694, 227.86190578040518]],
            ["rear", [300.68017171400083, 222.6525681307549]]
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
          "name": "Victory II-class Star Destroyer",
          "pose": [709.4866379304434, 110.20449742618324, 1.449095704411952],
          "speed": 0,
          "shields": [["front", 3], ["left", 3], ["right", 3], ["rear", 1]],
          "tokens": [["brace", "ready"], ["redirect", "ready"], ["redirect", "ready"]],
          "dials": null,
          "dial_count": 2,
          "revealed_dial": null,
          "command_tokens": ["concentrate_fire"],
          "faceup": [],
          "facedown_count": 0,
          "destroyed": false,
          "activated": true,
          "base": [
            [734.5622300804415, 55.75759964194805],
            [746.9450735275876, 157.00316837541644],
            [684.4110457804453, 164.65139521041843],
            [672.0282023332992, 63.405826476950054]
          ],
          "zones": [
            [
              "front",
              [
                [711.8660862791107, 129.6595282808497],
                [742.3376170969475, 135.80573114258678],
                [744.7170654456148, 155.26076199725324],
                [686.1534521586085, 162.42338712844557],
                [683.7740038099412, 142.9683562737791]
              ]
            ],
            [
              "left",
              [
                [711.8660862791107, 129.6595282808497],
                [683.7740038099412, 142.9683562737791],
                [676.6356587639393, 84.60326370977971],
                [707.1071895817761, 90.74946657151676]
              ]
            ],
            [
              "right",
              [
                [707.1071895817761, 90.74946657151676],
                [735.1992720509456, 77.44063857858735],
                [742.3376170969475, 135.80573114258678],
                [711.8660862791107, 129.6595282808497]
              ]
            ],
            [
              "rear",
              [
                [707.1071895817761, 90.74946657151676],
                [676.6356587639393, 84.60326370977971],
                [674.256210415272, 65.14823285511324],
                [732.8198237022783, 57.98560772392088],
                [735.1992720509456, 77.44063857858735]
              ]
            ]
          ],
          "arcs": [
            [
              "front",
              [
                [104005.1908925054, 20964.24550027091],
                [112109.8907365721, 87230.52340558528],
                [-86410.83227022865, 111510.60859606783],
                [-94515.53211429535, 45244.330690753486],
                [711.8660862791403, 129.65952828085196]
              ]
            ],
            [
              "left",
              [
                [711.8660862791122, 129.65952828086176],
                [-94515.53211429535, 45244.330690753486],
                [-102586.21761664451, -20743.83650541852],
                [707.1071895817763, 90.74946657151821]
              ]
            ],
            [
              "right",
              [
                [95934.50539015624, -45023.921695901074],
                [104005.1908925054, 20964.24550027091],
                [711.8660862791114, 129.65952828085548],
                [707.1071895817755, 90.74946657151197]
              ]
            ],
            [
              "rear",
              [
                [87829.80554608954, -111290.19960121547],
                [95934.50539015624, -45023.921695901074],
                [707.1071895817772, 90.74946657152543],
                [-102586.21761664451, -20743.83650541852],
                [-110690.9174607112, -87010.11441073292]
              ]
            ]
          ],
          "targeting": [
            ["front", [714.0075897929113, 147.16905605004953]],
            ["left", [688.9893732799912, 112.71141622210057]],
            ["right", [729.9839025808956, 107.69757863026591]],
            ["rear", [704.9656860679755, 73.23993880231694]]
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
          "name": "Nebulon-B Escort Frigate",
          "pose": [501.3056075027927, 562.6931899579462, -2.449676166532813],
          "speed": 1,
          "shields": [["front", 3], ["left", 1], ["right", 1], ["rear", 2]],
          "tokens": [["evade", "ready"], ["brace", "ready"], ["brace", "ready"]],
          "dials": ["concentrate_fire"],
          "dial_count": 1,
          "revealed_dial": null,
          "command_tokens": ["repair"],
          "faceup": [],
          "facedown_count": 0,
          "destroyed": false,
          "activated": true,
          "base": [
            [514.9241807387291, 601.8982210511291],
            [460.2524281669315, 556.5992202814858],
            [487.68703426685624, 523.4881588647632],
            [542.3587868386539, 568.7871596344065]
          ],
          "zones": [
            [
              "front",
              [
                [490.9872767357211, 554.1438010802952],
                [473.386836492917, 564.8845879816113],
                [463.06850572584534, 556.3351991039603],
                [487.9510554443818, 526.3042364236771],
                [498.2693862114534, 534.8536253013281]
              ]
            ],
            [
              "left",
              [
                [490.9872767357211, 554.1438010802952],
                [498.2693862114534, 534.8536253013281],
                [529.2243785126684, 560.5017919342811],
                [511.62393826986437, 571.2425788355971]
              ]
            ],
            [
              "right",
              [
                [511.62393826986437, 571.2425788355971],
                [504.34182879413197, 590.5327546145643],
                [473.386836492917, 564.8845879816113],
                [490.9872767357211, 554.1438010802952]
              ]
            ],
            [
              "rear",
              [
                [511.62393826986437, 571.2425788355971],
                [529.2243785126684, 560.5017919342811],
                [539.5427092797402, 569.051180811932],
                [514.6601595612037, 599.0821434922152],
                [504.34182879413197, 590.5327546145643]
              ]
            ]
          ],
          "arcs": [
            [
              "front",
              [
                [-89767.68063507989, 55635.10226936809],
                [-140302.57233818856, 13763.752066231798],
                [-12699.753268771055, -140241.1847557334],
                [37835.13843433761, -98369.83455259712],
                [490.9872767357255, 554.1438010802989]
              ]
            ],
            [
              "left",
              [
                [490.9872767357249, 554.1438010802984],
                [37835.13843433761, -98369.83455259712],
                [90770.29185008544, -54509.715889452214],
                [511.62393826985993, 571.2425788355935]
              ]
            ],
            [
              "right",
              [
                [-36832.52721933204, 99495.22093251301],
                [-89767.68063507989, 55635.10226936809],
                [490.9872767357255, 554.1438010802989],
                [511.62393826987386, 571.242578835605]
              ]
            ],
            [
              "rear",
              [
                [13702.364483776655, 141366.57113564928],
                [-36832.527219332056, 99495.220932513],
                [511.6239382698469, 571.2425788356205],
                [90770.29185008546, -54509.7158894522],
                [141305.18355319416, -12638.365686315912]
              ]
            ]
          ],
          "targeting": [
            ["front", [481.70077904535657, 546.4493510904093]],
            ["left", [510.01449990428046, 552.182353019847]],
            ["right", [492.596715101305, 573.2040268960453]],
            ["rear", [520.9104359602289, 578.937028825483]]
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
          "name": "Nebulon-B Escort Frigate",
          "pose": [159.9665986071865, 301.4597007146555, -2.583934305253727],
          "speed": 3,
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
            [178.71041283652738, 338.4890057059183],
            [118.46715139431183, 300.91575124473457],
            [141.22278437784564, 264.43039572339273],
            [201.4660458200612, 302.0036501845765]
          ],
          "zones": [
            [
              "front",
              [
                [148.59674363076837, 294.3684104360659],
                [132.59240118491022, 307.3684497773796],
                [121.22254620849208, 300.27715949879],
                [141.8613761237902, 267.18579053757304],
                [153.23123110020833, 274.27708081616265]
              ]
            ],
            [
              "left",
              [
                [148.59674363076837, 294.3684104360659],
                [153.23123110020833, 274.27708081616265],
                [187.34079602946278, 295.5509516519314],
                [171.33645358360465, 308.55099099324514]
              ]
            ],
            [
              "right",
              [
                [171.33645358360465, 308.55099099324514],
                [166.70196611416466, 328.6423206131484],
                [132.59240118491022, 307.3684497773796],
                [148.59674363076837, 294.3684104360659]
              ]
            ],
            [
              "rear",
              [
                [171.33645358360465, 308.55099099324514],
                [187.34079602946278, 295.5509516519314],
                [198.71065100588095, 302.64224193052104],
                [178.07182109058283, 335.733610891738],
                [166.70196611416466, 328.6423206131484]
              ]
            ]
          ],
          "arcs": [
            [
              "front",
              [
                [-81924.9542607699, 66961.23682742938],
                [-137609.7741104059, 32231.04699794259],
                [-31769.62069862074, -137468.28100829845],
                [23915.199151015255, -102738.09117881166],
                [148.5967436307733, 294.368410436069]
              ]
            ],
            [
              "left",
              [
                [148.5967436307726, 294.3684104360686],
                [23915.199151015255, -102738.09117881166],
                [82244.88745798424, -66358.31742600008],
                [171.33645358359973, 308.55099099324207]
              ]
            ],
            [
              "right",
              [
                [-23595.26595380091, 103341.01058024095],
                [-81924.9542607699, 66961.23682742938],
                [148.5967436307733, 294.368410436069],
                [171.33645358361508, 308.5509909932516]
              ]
            ],
            [
              "rear",
              [
                [32089.553895835124, 138071.20040972775],
                [-23595.265953800925, 103341.01058024095],
                [171.3364535835905, 308.55099099327055],
                [82244.88745798427, -66358.31742600008],
                [137929.7073076203, -31628.127596513274]
              ]
            ]
          ],
          "targeting": [
            ["front", [138.36387415199204, 287.9862491853353]],
            ["left", [167.19018907754085, 289.87772157822957]],
            ["right", [152.74300813683217, 313.0416798510815]],
            ["rear", [181.569323062381, 314.93315224397577]]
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
          "name": "Nebulon-B Escort Frigate",
          "pose": [795.3311008250712, 615.9264448907618, -1.8092829959836867],
          "speed": 1,
          "shields": [["front", 3], ["left", 1], ["right", 1], ["rear", 2]],
          "tokens": [["evade", "ready"], ["brace", "ready"], ["brace", "ready"]],
          "dials": ["navigate"],
          "dial_count": 1,
          "revealed_dial": null,
          "command_tokens": [],
          "faceup": [],
          "facedown_count": 0,
          "destroyed": false,
          "activated": true,
          "base": [
            [782.8258744126717, 655.5006702448306],
            [766.0533740756423, 586.5102126985557],
            [807.8363272374706, 576.3522195366929],
            [824.6088275745001, 645.3426770829678]
          ],
          "zones": [
            [
              "front",
              [
                [792.1655866769557, 602.9057106496339],
                [771.6347461923015, 601.0018753117752],
                [768.469232044186, 587.9811410706473],
                [806.3653988653792, 578.7680775052368],
                [809.5309130134947, 591.7888117463647]
              ]
            ],
            [
              "left",
              [
                [792.1655866769557, 602.9057106496339],
                [809.5309130134947, 591.7888117463647],
                [819.0274554578409, 630.8510144697484],
                [798.4966149731866, 628.9471791318897]
              ]
            ],
            [
              "right",
              [
                [798.4966149731866, 628.9471791318897],
                [781.1312886366477, 640.0640780351589],
                [771.6347461923015, 601.0018753117752],
                [792.1655866769557, 602.9057106496339]
              ]
            ],
            [
              "rear",
              [
                [798.4966149731866, 628.9471791318897],
                [819.0274554578409, 630.8510144697484],
                [822.1929696059564, 643.8717487108763],
                [784.2968027847631, 653.0848122762868],
                [781.1312886366477, 640.0640780351589]
              ]
            ]
          ],
          "arcs": [
            [
              "front",
              [
                [-104494.19587308874, -9160.352432215506],
                [-119997.56732636399, -72930.49215968023],
                [74341.74970539607, -120176.9719822983],
                [89845.12115867132, -56406.83225483358],
                [792.1655866769571, 602.9057106496396]
              ]
            ],
            [
              "left",
              [
                [792.165586676957, 602.9057106496388],
                [89845.12115867132, -56406.83225483358],
                [106084.85807473888, 10392.205321997011],
                [798.4966149731853, 628.947179131884]
              ]
            ],
            [
              "right",
              [
                [-88254.45895702118, 57638.685144615076],
                [-104494.19587308874, -9160.352432215506],
                [792.1655866769571, 602.9057106496396],
                [798.4966149731895, 628.9471791319016]
              ]
            ],
            [
              "rear",
              [
                [-72751.08750374593, 121408.82487207983],
                [-88254.45895702118, 57638.68514461507],
                [798.4966149731587, 628.947179131898],
                [106084.85807473888, 10392.205321997033],
                [121588.22952801413, 74162.34504946176]
              ]
            ]
          ],
          "targeting": [
            ["front", [789.316623943652, 591.1870498326188]],
            ["left", [808.5947592124888, 612.7018726428681]],
            ["right", [782.0674424376535, 619.1510171386554]],
            ["rear", [801.3455777064904, 640.6658399489048]]
          ],
          "title": "Nebulon-B Escort Frigate 3",
          "number": 3,
          "hull": 5,
          "command": 2,
          "max_shields": [["front", 3], ["left", 1], ["right", 1], ["rear", 2]]
        }
      ],
      "pending": {
        "type": "decision",
        "player": 1,
        "kind": "spend_defense_token",
        "prompt": "spend a defense token",
        "context": [
          ["attacker", 0],
          ["attacking_zone", "left"],
          ["defender", 3],
          ["defending_zone", "rear"],
          ["pool", "pool"],
          ["range", "medium"]
        ],
        "options": [
          {"index": 0, "label": "brace", "payload": ["token", 1], "kind": "token", "token_index": 1},
          {"index": 1, "label": "brace", "payload": ["token", 2], "kind": "token", "token_index": 2},
          {"index": 2, "label": "done", "payload": ["done"], "kind": "done"}
        ],
        "hidden": false,
        "is_course": false,
        "ship": null
      },
      "events": [
        {"kind": "dial_set", "data": [2, "navigate"]},
        {"kind": "dial_set", "data": [2, "navigate"]},
        {"kind": "dial_set", "data": [3, "concentrate_fire"]},
        {"kind": "dial_set", "data": [3, "repair"]},
        {"kind": "dial_set", "data": [4, "concentrate_fire"]},
        {"kind": "dial_set", "data": [4, "squadron"]},
        {"kind": "dial_set", "data": [0]},
        {"kind": "dial_set", "data": [0]},
        {"kind": "dial_set", "data": [0]},
        {"kind": "dial_set", "data": [1]},
        {"kind": "dial_set", "data": [1]},
        {"kind": "dial_set", "data": [1]},
        {"kind": "dial_revealed", "data": [2, "navigate"]},
        {"kind": "dial_revealed", "data": [0, "concentrate_fire"]},
        {"kind": "dial_revealed", "data": [3, "concentrate_fire"]},
        {"kind": "dial_revealed", "data": [1, "navigate"]},
        {"kind": "dial_revealed", "data": [4, "concentrate_fire"]},
        {"kind": "dial_set", "data": [2, "repair"]},
        {"kind": "dial_set", "data": [3, "navigate"]},
        {"kind": "dial_set", "data": [4, "squadron"]},
        {"kind": "dial_set", "data": [0]},
        {"kind": "dial_set", "data": [1]},
        {"kind": "dial_revealed", "data": [3, "repair"]},
        {"kind": "dial_revealed", "data": [0, "navigate"]},
        {"kind": "dial_revealed", "data": [4, "squadron"]},
        {"kind": "dial_revealed", "data": [1, "concentrate_fire"]},
        {"kind": "dial_revealed", "data": [2, "navigate"]},
        {"kind": "dial_set", "data": [2, "concentrate_fire"]},
        {"kind": "dial_set", "data": [3, "repair"]},
        {"kind": "dial_set", "data": [4, "navigate"]},
        {"kind": "dial_set", "data": [0]},
        {"kind": "dial_set", "data": [1]},
        {"kind": "dial_revealed", "data": [2, "repair"]},
        {"kind": "dial_revealed", "data": [3, "navigate"]},
        {"kind": "dial_revealed", "data": [1, "squadron"]},
        {"kind": "dial_revealed", "data": [4, "squadron"]},
        {"kind": "dial_revealed", "data": [0, "squadron"]}
      ],
      "trace": {
        "ship": 4,
        "start": [
          [796.9998183594572, 713.8024653543587],
          [780.2273180224278, 644.8120078080838],
          [822.0102711842561, 634.654014646221],
          [838.7827715212856, 703.6444721924959]
        ],
        "tool": [
          [
            [822.0102711842562, 634.6540146462208],
            [807.8363272374708, 576.3522195366928],
            [832.1287418664407, 570.4464095588656],
            [846.3026858132262, 628.7482046683937]
          ]
        ],
        "planned": [
          [782.8258744126717, 655.5006702448306],
          [766.0533740756423, 586.5102126985557],
          [807.8363272374706, 576.3522195366929],
          [824.6088275745001, 645.3426770829678]
        ],
        "actual": [
          [782.8258744126717, 655.5006702448306],
          [766.0533740756423, 586.5102126985557],
          [807.8363272374706, 576.3522195366929],
          [824.6088275745001, 645.3426770829678]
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
        "attacker": 0,
        "attacking_zone": "left",
        "defender": 3,
        "defending_zone": "rear",
        "range": "medium",
        "obstructed": false,
        "pool": [
          {
            "color": "red",
            "face": "hit_hit",
            "icons": {"hit": 2, "crit": 0, "accuracy": 0},
            "spent": false,
            "locked": false
          },
          {
            "color": "red",
            "face": "accuracy",
            "icons": {"hit": 0, "crit": 0, "accuracy": 1},
            "spent": true,
            "locked": false
          },
          {
            "color": "blue",
            "face": "crit",
            "icons": {"hit": 0, "crit": 1, "accuracy": 0},
            "spent": false,
            "locked": false
          }
        ],
        "spent_dice": [1],
        "locked": [],
        "locked_tokens": [0],
        "spent_tokens": [],
        "spent_types": [],
        "critical": null,
        "damage": null,
        "pool_damage": 3,
        "redirects": []
      }
    },
    "log": [
      {"kind": "round_started", "round": 1, "phase": "command"},
      {"kind": "phase_started", "round": 1, "phase": "command"},
      {"kind": "dial_set", "round": 1, "phase": "command", "ship": 2, "command": "navigate"},
      {"kind": "dial_set", "round": 1, "phase": "command", "ship": 2, "command": "navigate"},
      {"kind": "dial_set", "round": 1, "phase": "command", "ship": 3, "command": "concentrate_fire"},
      {"kind": "dial_set", "round": 1, "phase": "command", "ship": 3, "command": "repair"},
      {"kind": "dial_set", "round": 1, "phase": "command", "ship": 4, "command": "concentrate_fire"},
      {"kind": "dial_set", "round": 1, "phase": "command", "ship": 4, "command": "squadron"},
      {"kind": "dial_set", "round": 1, "phase": "command", "ship": 0},
      {"kind": "dial_set", "round": 1, "phase": "command", "ship": 0},
      {"kind": "dial_set", "round": 1, "phase": "command", "ship": 0},
      {"kind": "dial_set", "round": 1, "phase": "command", "ship": 1},
      {"kind": "dial_set", "round": 1, "phase": "command", "ship": 1},
      {"kind": "dial_set", "round": 1, "phase": "command", "ship": 1},
      {"kind": "phase_started", "round": 1, "phase": "ship"},
      {"kind": "ship_activated", "round": 1, "phase": "ship", "ship": 2},
      {"kind": "dial_revealed", "round": 1, "phase": "ship", "ship": 2, "command": "navigate"},
      {"kind": "command_token_gained", "round": 1, "phase": "ship", "ship": 2, "command": "navigate"},
      {
        "kind": "ship_moved",
        "round": 1,
        "phase": "ship",
        "ship": 2,
        "speed": 2,
        "from": [556.7143527573169, 823.9666925190201, -1.6642780031353648],
        "to": [554.9952455940539, 687.8191988924262, -2.056977084834089]
      },
      {"kind": "ship_activated", "round": 1, "phase": "ship", "ship": 0},
      {"kind": "dial_revealed", "round": 1, "phase": "ship", "ship": 0, "command": "concentrate_fire"},
      {"kind": "command_token_gained", "round": 1, "phase": "ship", "ship": 0, "command": "concentrate_fire"},
      {
        "kind": "ship_moved",
        "round": 1,
        "phase": "ship",
        "ship": 0,
        "speed": 1,
        "from": [305.84398215735814, 85.01649243378569, 1.4143417137114473],
        "to": [302.4514900388448, 167.26996593574185, 1.0216426320127232]
      },
      {"kind": "ship_activated", "round": 1, "phase": "ship", "ship": 3},
      {"kind": "dial_revealed", "round": 1, "phase": "ship", "ship": 3, "command": "concentrate_fire"},
      {
        "kind": "ship_moved",
        "round": 1,
        "phase": "ship",
        "ship": 3,
        "speed": 2,
        "from": [131.65151864181922, 777.7771547655518, -1.7985361418562786],
        "to": [113.696722435028, 647.3160230270444, -1.4058370601575545]
      },
      {"kind": "ship_activated", "round": 1, "phase": "ship", "ship": 1},
      {"kind": "dial_revealed", "round": 1, "phase": "ship", "ship": 1, "command": "navigate"},
      {"kind": "command_resolved", "round": 1, "phase": "ship", "ship": 1, "command": "navigate"},
      {"kind": "speed_changed", "round": 1, "phase": "ship", "ship": 1, "speed": 0, "was": 1},
      {"kind": "ship_activated", "round": 1, "phase": "ship", "ship": 4},
      {"kind": "dial_revealed", "round": 1, "phase": "ship", "ship": 4, "command": "concentrate_fire"},
      {
        "kind": "ship_moved",
        "round": 1,
        "phase": "ship",
        "ship": 4,
        "speed": 1,
        "from": [777.7925299434074, 806.6420298920438, -1.4165839142849626],
        "to": [787.0086443015705, 747.3540611619779, -1.4165839142849626]
      },
      {"kind": "round_started", "round": 2, "phase": "command"},
      {"kind": "phase_started", "round": 2, "phase": "command"},
      {"kind": "dial_set", "round": 2, "phase": "command", "ship": 2, "command": "repair"},
      {"kind": "dial_set", "round": 2, "phase": "command", "ship": 3, "command": "navigate"},
      {"kind": "dial_set", "round": 2, "phase": "command", "ship": 4, "command": "squadron"},
      {"kind": "dial_set", "round": 2, "phase": "command", "ship": 0},
      {"kind": "dial_set", "round": 2, "phase": "command", "ship": 1},
      {"kind": "phase_started", "round": 2, "phase": "ship"},
      {"kind": "ship_activated", "round": 2, "phase": "ship", "ship": 3},
      {"kind": "dial_revealed", "round": 2, "phase": "ship", "ship": 3, "command": "repair"},
      {
        "kind": "ship_moved",
        "round": 2,
        "phase": "ship",
        "ship": 3,
        "speed": 2,
        "from": [113.696722435028, 647.3160230270444, -1.4058370601575545],
        "to": [133.40218052114326, 528.9450176177113, -1.4058370601575545]
      },
      {"kind": "ship_activated", "round": 2, "phase": "ship", "ship": 0},
      {"kind": "dial_revealed", "round": 2, "phase": "ship", "ship": 0, "command": "navigate"},
      {"kind": "command_token_gained", "round": 2, "phase": "ship", "ship": 0, "command": "navigate"},
      {"kind": "command_resolved", "round": 2, "phase": "ship", "ship": 0, "command": "navigate"},
      {"kind": "command_token_spent", "round": 2, "phase": "ship", "ship": 0, "command": "navigate"},
      {
        "kind": "ship_moved",
        "round": 2,
        "phase": "ship",
        "ship": 0,
        "speed": 1,
        "from": [302.4514900388448, 167.26996593574185, 1.0216426320127232],
        "to": [330.79427757002406, 244.56051711034286, 0.6289435503139991]
      },
      {"kind": "ship_activated", "round": 2, "phase": "ship", "ship": 4},
      {"kind": "dial_revealed", "round": 2, "phase": "ship", "ship": 4, "command": "squadron"},
      {
        "kind": "ship_moved",
        "round": 2,
        "phase": "ship",
        "ship": 4,
        "speed": 1,
        "from": [787.0086443015705, 747.3540611619779, -1.4165839142849626],
        "to": [809.5050447718567, 674.2282400002898, -1.8092829959836867]
      },
      {"kind": "ship_activated", "round": 2, "phase": "ship", "ship": 1},
      {"kind": "dial_revealed", "round": 2, "phase": "ship", "ship": 1, "command": "concentrate_fire"},
      {"kind": "command_token_gained", "round": 2, "phase": "ship", "ship": 1, "command": "concentrate_fire"},
      {"kind": "ship_activated", "round": 2, "phase": "ship", "ship": 2},
      {"kind": "dial_revealed", "round": 2, "phase": "ship", "ship": 2, "command": "navigate"},
      {"kind": "command_resolved", "round": 2, "phase": "ship", "ship": 2, "command": "navigate"},
      {"kind": "speed_changed", "round": 2, "phase": "ship", "ship": 2, "speed": 1, "was": 2},
      {
        "kind": "ship_moved",
        "round": 2,
        "phase": "ship",
        "ship": 2,
        "speed": 1,
        "from": [554.9952455940539, 687.8191988924262, -2.056977084834089],
        "to": [526.9600883176855, 634.771767696474, -2.056977084834089]
      },
      {"kind": "round_started", "round": 3, "phase": "command"},
      {"kind": "phase_started", "round": 3, "phase": "command"},
      {"kind": "dial_set", "round": 3, "phase": "command", "ship": 2, "command": "concentrate_fire"},
      {"kind": "dial_set", "round": 3, "phase": "command", "ship": 3, "command": "repair"},
      {"kind": "dial_set", "round": 3, "phase": "command", "ship": 4, "command": "navigate"},
      {"kind": "dial_set", "round": 3, "phase": "command", "ship": 0},
      {"kind": "dial_set", "round": 3, "phase": "command", "ship": 1},
      {"kind": "phase_started", "round": 3, "phase": "ship"},
      {"kind": "ship_activated", "round": 3, "phase": "ship", "ship": 2},
      {"kind": "dial_revealed", "round": 3, "phase": "ship", "ship": 2, "command": "repair"},
      {"kind": "command_token_gained", "round": 3, "phase": "ship", "ship": 2, "command": "repair"},
      {"kind": "command_resolved", "round": 3, "phase": "ship", "ship": 2, "command": "navigate"},
      {"kind": "command_token_spent", "round": 3, "phase": "ship", "ship": 2, "command": "navigate"},
      {
        "kind": "ship_moved",
        "round": 3,
        "phase": "ship",
        "ship": 2,
        "speed": 1,
        "from": [526.9600883176855, 634.771767696474, -2.056977084834089],
        "to": [501.3056075027927, 562.6931899579462, -2.449676166532813]
      },
      {"kind": "pass_token_spent", "round": 3, "phase": "ship", "player": 0},
      {"kind": "ship_activated", "round": 3, "phase": "ship", "ship": 3},
      {"kind": "dial_revealed", "round": 3, "phase": "ship", "ship": 3, "command": "navigate"},
      {"kind": "command_token_gained", "round": 3, "phase": "ship", "ship": 3, "command": "navigate"},
      {
        "kind": "attack_declared",
        "round": 3,
        "phase": "ship",
        "attacker": 3,
        "attacking_zone": "front",
        "defender": 0,
        "defending_zone": "front",
        "range": "long",
        "obstructed": false
      },
      {
        "kind": "dice_rolled",
        "round": 3,
        "phase": "ship",
        "attacker": 3,
        "pool": [
          {"color": "red", "face": "hit_hit"},
          {"color": "red", "face": "blank"},
          {"color": "red", "face": "crit"}
        ]
      },
      {
        "kind": "defense_token_spent",
        "round": 3,
        "phase": "ship",
        "ship": 0,
        "token_index": 2,
        "token_type": "redirect",
        "state": "exhausted"
      },
      {
        "kind": "defense_token_spent",
        "round": 3,
        "phase": "ship",
        "ship": 0,
        "token_index": 0,
        "token_type": "brace",
        "state": "exhausted"
      },
      {"kind": "damage_totaled", "round": 3, "phase": "ship", "attacker": 3, "defender": 0, "damage": 2},
      {
        "kind": "shields_lost",
        "round": 3,
        "phase": "ship",
        "ship": 0,
        "zone": "right",
        "amount": 2,
        "shields": 1,
        "attack": true,
        "redirected": true
      },
      {"kind": "command_resolved", "round": 3, "phase": "ship", "ship": 3, "command": "navigate"},
      {"kind": "command_token_spent", "round": 3, "phase": "ship", "ship": 3, "command": "navigate"},
      {"kind": "speed_changed", "round": 3, "phase": "ship", "ship": 3, "speed": 3, "was": 2},
      {
        "kind": "ship_moved",
        "round": 3,
        "phase": "ship",
        "ship": 3,
        "speed": 3,
        "from": [133.40218052114326, 528.9450176177113, -1.4058370601575545],
        "to": [159.9665986071865, 301.4597007146555, -2.583934305253727]
      },
      {"kind": "ship_activated", "round": 3, "phase": "ship", "ship": 1},
      {"kind": "dial_revealed", "round": 3, "phase": "ship", "ship": 1, "command": "squadron"},
      {"kind": "command_resolved", "round": 3, "phase": "ship", "ship": 1, "command": "squadron"},
      {"kind": "ship_activated", "round": 3, "phase": "ship", "ship": 4},
      {"kind": "dial_revealed", "round": 3, "phase": "ship", "ship": 4, "command": "squadron"},
      {"kind": "command_token_gained", "round": 3, "phase": "ship", "ship": 4, "command": "squadron"},
      {"kind": "command_resolved", "round": 3, "phase": "ship", "ship": 4, "command": "squadron"},
      {"kind": "command_token_spent", "round": 3, "phase": "ship", "ship": 4, "command": "squadron"},
      {
        "kind": "ship_moved",
        "round": 3,
        "phase": "ship",
        "ship": 4,
        "speed": 1,
        "from": [809.5050447718567, 674.2282400002898, -1.8092829959836867],
        "to": [795.3311008250712, 615.9264448907618, -1.8092829959836867]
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
        "attacking_zone": "left",
        "defender": 3,
        "defending_zone": "rear",
        "range": "medium",
        "obstructed": false
      },
      {
        "kind": "dice_rolled",
        "round": 3,
        "phase": "ship",
        "attacker": 0,
        "pool": [
          {"color": "red", "face": "hit_hit"},
          {"color": "red", "face": "accuracy"},
          {"color": "blue", "face": "crit"}
        ]
      },
      {
        "kind": "accuracy_spent",
        "round": 3,
        "phase": "ship",
        "attacker": 0,
        "defender": 3,
        "token_index": 0,
        "token_type": "evade"
      }
    ],
    "answered": 114,
    "seats": ["human", "human"],
    "you": 1
  }
}

export default fixture
