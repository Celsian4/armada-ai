// Made by tests/web/test_fixtures.py from the real server: do not edit. To make it again:
//   ARMADA_WRITE_FIXTURES=1 .venv/bin/pytest -q tests/web/test_fixtures.py
import type { ServerMessageOf } from '../types'

const fixture: ServerMessageOf<'preview'> = {
  "type": "preview",
  "clicks": [1, 2, 3],
  "side": "left",
  "result": {
    "legal": false,
    "reason": "That course turns further than the ship's speed chart allows.",
    "option_index": null,
    "planned": [
      [384.2874495782585, 507.49109505536126],
      [441.5760775044606, 549.4316853031532],
      [416.17543834030494, 584.1276148922616],
      [358.8868104141028, 542.1870246444696]
    ],
    "tool": [
      [
        [340.1200538399184, 744.8746669520131],
        [330.94875678050107, 685.579748870883],
        [355.6549726476386, 681.7583750961259],
        [364.8262697070559, 741.0532931772559]
      ],
      [
        [331.15789291510583, 680.7069767473968],
        [345.3759020484229, 622.4159121123696],
        [369.6638456463509, 628.3400825845849],
        [355.44583651303384, 686.6311472196121]
      ],
      [
        [351.0272995947056, 614.6964019819873],
        [402.2989573538574, 583.532045569117],
        [415.28410585922006, 604.895236302097],
        [364.01244810006824, 636.0595927149673]
      ]
    ],
    "actual": null,
    "differs": false
  }
}

export default fixture
