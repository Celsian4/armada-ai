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
      "turn_player": 1,
      "players": [{"index": 0, "score": 0, "pass_tokens": 0}, {"index": 1, "score": 0, "pass_tokens": 0}],
      "ships": [
        {
          "uid": 0,
          "owner": 0,
          "card_id": "victory-ii-class-star-destroyer",
          "name": "Victory II-class Star Destroyer",
          "pose": [330.79427757002406, 244.56051711034286, 0.6289435503139991],
          "speed": 1,
          "shields": [["front", 3], ["left", 3], ["right", 3], ["rear", 1]],
          "tokens": [["brace", "exhausted"], ["redirect", "ready"], ["redirect", "exhausted"]],
          "dials": ["squadron", "navigate", "squadron"],
          "dial_count": 3,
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
          "dials": ["squadron", "squadron", "repair"],
          "dial_count": 3,
          "revealed_dial": null,
          "command_tokens": ["concentrate_fire"],
          "faceup": [],
          "facedown_count": 0,
          "destroyed": false,
          "activated": false,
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
          "dials": null,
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
          "pose": [133.40218052114326, 528.9450176177113, -1.4058370601575545],
          "speed": 2,
          "shields": [["front", 3], ["left", 1], ["right", 1], ["rear", 2]],
          "tokens": [["evade", "ready"], ["brace", "ready"], ["brace", "ready"]],
          "dials": null,
          "dial_count": 1,
          "revealed_dial": null,
          "command_tokens": ["navigate"],
          "faceup": [],
          "facedown_count": 0,
          "destroyed": false,
          "activated": false,
          "base": [
            [106.36451070149533, 560.4325454775434],
            [118.02357340244684, 490.3963672770213],
            [160.43985034079117, 497.4574897578793],
            [148.78078763983967, 567.4936679584013]
          ],
          "zones": [
            [
              "front",
              [
                [135.60262334075946, 515.7269220136691],
                [117.46755637155096, 505.9157372726543],
                [119.66799919116716, 492.6976416686121],
                [158.1385759492004, 499.1019155465995],
                [155.9381331295842, 512.3200111506418]
              ]
            ],
            [
              "left",
              [
                [135.60262334075946, 515.7269220136691],
                [155.9381331295842, 512.3200111506418],
                [149.33680467073557, 551.9742979627683],
                [131.20173770152707, 542.1631132217535]
              ]
            ],
            [
              "right",
              [
                [131.20173770152707, 542.1631132217535],
                [110.86622791270233, 545.5700240847809],
                [117.46755637155096, 505.9157372726543],
                [135.60262334075946, 515.7269220136691]
              ]
            ],
            [
              "rear",
              [
                [131.20173770152707, 542.1631132217535],
                [149.33680467073557, 551.9742979627683],
                [147.13636185111937, 565.1923935668104],
                [108.66578509308613, 558.788119688823],
                [110.86622791270233, 545.5700240847809]
              ]
            ]
          ],
          "arcs": [
            [
              "front",
              [
                [-92864.7408084978, -49798.04098062646],
                [-82087.8872554937, -114534.77456192255],
                [115197.12176006139, -81692.34441839713],
                [104420.26820705729, -16955.610837101056],
                [135.6026233407585, 515.7269220136749]
              ]
            ],
            [
              "left",
              [
                [135.60262334075864, 515.7269220136741],
                [104420.26820705729, -16955.610837101056],
                [93131.5451695401, 50855.931015861854],
                [131.20173770152803, 542.1631132217477]
              ]
            ],
            [
              "right",
              [
                [-104153.463846015, 18013.50087233645],
                [-92864.7408084978, -49798.04098062646],
                [135.6026233407585, 515.7269220136749],
                [131.20173770152505, 542.1631132217656]
              ]
            ],
            [
              "rear",
              [
                [-114930.31739901911, 82750.23445363254],
                [-104153.46384601499, 18013.500872336437],
                [131.2017377014981, 542.1631132217501],
                [93131.54516954008, 50855.93101586188],
                [82354.69161653597, 115592.66459715796]
              ]
            ]
          ],
          "targeting": [
            ["front", [137.58302187841406, 503.83063597003115]],
            ["left", [146.8668823864549, 531.1865134750069]],
            ["right", [119.93747865583163, 526.7035217604157]],
            ["rear", [129.22133916387247, 554.0593992653914]]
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
          "pose": [809.5050447718567, 674.2282400002898, -1.8092829959836867],
          "speed": 1,
          "shields": [["front", 3], ["left", 1], ["right", 1], ["rear", 2]],
          "tokens": [["evade", "ready"], ["brace", "ready"], ["brace", "ready"]],
          "dials": null,
          "dial_count": 2,
          "revealed_dial": null,
          "command_tokens": [],
          "faceup": [],
          "facedown_count": 0,
          "destroyed": false,
          "activated": false,
          "base": [
            [796.9998183594572, 713.8024653543587],
            [780.2273180224278, 644.8120078080838],
            [822.0102711842561, 634.654014646221],
            [838.7827715212856, 703.6444721924959]
          ],
          "zones": [
            [
              "front",
              [
                [806.3395306237412, 661.2075057591619],
                [785.8086901390869, 659.3036704213032],
                [782.6431759909715, 646.2829361801753],
                [820.5393428121647, 637.0698726147648],
                [823.7048569602802, 650.0906068558927]
              ]
            ],
            [
              "left",
              [
                [806.3395306237412, 661.2075057591619],
                [823.7048569602802, 650.0906068558927],
                [833.2013994046264, 689.1528095792764],
                [812.6705589199721, 687.2489742414177]
              ]
            ],
            [
              "right",
              [
                [812.6705589199721, 687.2489742414177],
                [795.3052325834332, 698.3658731446869],
                [785.8086901390869, 659.3036704213032],
                [806.3395306237412, 661.2075057591619]
              ]
            ],
            [
              "rear",
              [
                [812.6705589199721, 687.2489742414177],
                [833.2013994046264, 689.1528095792764],
                [836.3669135527418, 702.1735438204043],
                [798.4707467315486, 711.3866073858148],
                [795.3052325834332, 698.3658731446869]
              ]
            ]
          ],
          "arcs": [
            [
              "front",
              [
                [-104480.02192914196, -9102.050637105978],
                [-119983.3933824172, -72872.1903645707],
                [74355.92364934286, -120118.67018718878],
                [89859.2951026181, -56348.53045972405],
                [806.3395306237426, 661.2075057591676]
              ]
            ],
            [
              "left",
              [
                [806.3395306237425, 661.2075057591668],
                [89859.2951026181, -56348.53045972405],
                [106099.03201868567, 10450.507117106536],
                [812.6705589199707, 687.248974241412]
              ]
            ],
            [
              "right",
              [
                [-88240.28501307439, 57696.9869397246],
                [-104480.02192914196, -9102.050637105978],
                [806.3395306237426, 661.2075057591676],
                [812.670558919975, 687.2489742414297]
              ]
            ],
            [
              "rear",
              [
                [-72736.91355979914, 121467.12666718935],
                [-88240.28501307439, 57696.98693972459],
                [812.6705589199441, 687.248974241426],
                [106099.03201868567, 10450.507117106557],
                [121602.40347196092, 74220.64684457128]
              ]
            ]
          ],
          "targeting": [
            ["front", [803.4905678904374, 649.4888449421468]],
            ["left", [822.7687031592743, 671.0036677523962]],
            ["right", [796.241386384439, 677.4528122481835]],
            ["rear", [815.5195216532759, 698.9676350584328]]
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
        "player": 0,
        "kind": "redirect_amount",
        "prompt": "redirect to right",
        "context": [
          ["attacker", 3],
          ["attacking_zone", "front"],
          ["defender", 0],
          ["defending_zone", "front"],
          ["pool", "pool"],
          ["range", "long"],
          ["zone", "right"]
        ],
        "options": [
          {"index": 0, "label": "0", "payload": 0, "kind": "amount", "amount": 0},
          {"index": 1, "label": "1", "payload": 1, "kind": "amount", "amount": 1},
          {"index": 2, "label": "2", "payload": 2, "kind": "amount", "amount": 2}
        ],
        "hidden": false,
        "is_course": false,
        "ship": null
      },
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
        {"kind": "dial_revealed", "data": [0, "concentrate_fire"]},
        {"kind": "dial_revealed", "data": [3, "concentrate_fire"]},
        {"kind": "dial_revealed", "data": [1, "navigate"]},
        {"kind": "dial_revealed", "data": [4, "concentrate_fire"]},
        {"kind": "dial_set", "data": [2]},
        {"kind": "dial_set", "data": [3]},
        {"kind": "dial_set", "data": [4]},
        {"kind": "dial_set", "data": [0, "navigate"]},
        {"kind": "dial_set", "data": [1, "squadron"]},
        {"kind": "dial_revealed", "data": [3, "repair"]},
        {"kind": "dial_revealed", "data": [0, "navigate"]},
        {"kind": "dial_revealed", "data": [4, "squadron"]},
        {"kind": "dial_revealed", "data": [1, "concentrate_fire"]},
        {"kind": "dial_revealed", "data": [2, "navigate"]},
        {"kind": "dial_set", "data": [2]},
        {"kind": "dial_set", "data": [3]},
        {"kind": "dial_set", "data": [4]},
        {"kind": "dial_set", "data": [0, "squadron"]},
        {"kind": "dial_set", "data": [1, "repair"]},
        {"kind": "dial_revealed", "data": [2, "repair"]},
        {"kind": "dial_revealed", "data": [3, "navigate"]}
      ],
      "trace": {
        "ship": 2,
        "start": [
          [524.538893527654, 676.2040958447777],
          [491.36395741728467, 613.4313022629009],
          [529.3812831077171, 593.3394395481702],
          [562.5562192180864, 656.112233130047]
        ],
        "tool": [
          [
            [469.26086108563794, 625.112617794721],
            [441.22570380926953, 572.0651865987687],
            [463.32880014091626, 560.3838710669485],
            [491.36395741728467, 613.4313022629008]
          ]
        ],
        "planned": [
          [514.9241807387291, 601.8982210511291],
          [460.2524281669315, 556.5992202814858],
          [487.68703426685624, 523.4881588647632],
          [542.3587868386539, 568.7871596344065]
        ],
        "actual": [
          [514.9241807387291, 601.8982210511291],
          [460.2524281669315, 556.5992202814858],
          [487.68703426685624, 523.4881588647632],
          [542.3587868386539, 568.7871596344065]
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
        "attacker": 3,
        "attacking_zone": "front",
        "defender": 0,
        "defending_zone": "front",
        "range": "long",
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
            "face": "blank",
            "icons": {"hit": 0, "crit": 0, "accuracy": 0},
            "spent": false,
            "locked": false
          },
          {
            "color": "red",
            "face": "crit",
            "icons": {"hit": 0, "crit": 1, "accuracy": 0},
            "spent": false,
            "locked": false
          }
        ],
        "spent_dice": [],
        "locked": [],
        "locked_tokens": [],
        "spent_tokens": [2, 0],
        "spent_types": ["redirect", "brace"],
        "critical": "standard",
        "damage": 2,
        "pool_damage": 3,
        "redirects": []
      }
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
      {"kind": "dial_set", "round": 2, "phase": "command", "ship": 2},
      {"kind": "dial_set", "round": 2, "phase": "command", "ship": 3},
      {"kind": "dial_set", "round": 2, "phase": "command", "ship": 4},
      {"kind": "dial_set", "round": 2, "phase": "command", "ship": 0, "command": "navigate"},
      {"kind": "dial_set", "round": 2, "phase": "command", "ship": 1, "command": "squadron"},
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
      {"kind": "dial_set", "round": 3, "phase": "command", "ship": 2},
      {"kind": "dial_set", "round": 3, "phase": "command", "ship": 3},
      {"kind": "dial_set", "round": 3, "phase": "command", "ship": 4},
      {"kind": "dial_set", "round": 3, "phase": "command", "ship": 0, "command": "squadron"},
      {"kind": "dial_set", "round": 3, "phase": "command", "ship": 1, "command": "repair"},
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
      {"kind": "damage_totaled", "round": 3, "phase": "ship", "attacker": 3, "defender": 0, "damage": 2}
    ],
    "answered": 90,
    "seats": ["human", "human"],
    "you": 0
  }
}

export default fixture
