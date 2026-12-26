/** The squadrons, by the start of the squadron's id. How a drawing is made: ../art.ts. */
import {
  each, ellipse, ellipsePair, line, linePair, nozzle, pair, pairCurve, path, sym, symCurve, type ShipArt,
} from './draw'

export const SQUADRON_ART: Record<string, ShipArt> = {
  // ---- Galactic Empire ----

  /** TIE fighter: a ball cockpit between two flat panels seen edge on, joined by short pylons. */
  'tie-fighter': {
    hull: [
      pair([[10.6, -11], [13.2, -11], [13.2, 11], [10.6, 11]]), // the panels
      pair([[4, -1.8], [10.6, -3.2], [10.6, 3.2], [4, 1.8]]), // the pylons
      ellipse(0, 0, 5.2, 5.2),
    ].join(' '),
    raised: [
      ellipse(0, 0, 3.8, 3.8),
      pair([[10.6, -3.2], [13.2, -2.4], [13.2, 2.4], [10.6, 3.2]]), // the pylons' caps, on the panels
    ],
    recess: [
      path([[-2.6, -3.9], [-1.7, -4.8], [1.7, -4.8], [2.6, -3.9], [2.1, -3], [-2.1, -3]]), // the viewport
      ellipse(0, 0.8, 1.4, 1.4), // the hatch
    ].join(' '),
    lines: each([-5.8, 0, 5.8], (y) => linePair([10.6, y], [13.2, y])), // the panels' ribs
    glow: pair([[0.5, 4.8], [1.7, 4.5], [1.7, 5.9], [0.5, 6.2]]),
  },

  /** TIE interceptor: four panels cut to dagger points that reach far ahead of the ball, bent in over it. */
  'tie-interceptor': {
    hull: [
      pair([[7.6, -17.2], [8.6, -16.8], [14.4, -3.6], [14.4, 5.4], [11.4, 12], [7.6, 12]]), // the panels
      pair([[4.6, -0.9], [8, -2.2], [8, 4.2], [4.6, 2.9]]), // the pylons
      ellipse(0, 1, 5.4, 5.4),
    ].join(' '),
    raised: [
      ellipse(0, 1, 3.9, 3.9),
      pair([[12.6, -3.6], [14.4, -3.6], [14.4, 5.4], [12.6, 5.4]]), // the fold, where the lower panels begin
    ],
    recess: [
      pair([[8.5, -13], [12.2, -3.6], [12.2, -0.2], [8.5, -0.2]]), // the solar cells
      pair([[8.5, 2.2], [12.2, 2.2], [12.2, 6], [10.6, 10.8], [8.5, 10.8]]),
      path([[-2.7, -3.1], [-1.8, -4.1], [1.8, -4.1], [2.7, -3.1], [2.2, -2.2], [-2.2, -2.2]]), // the viewport
      ellipse(0, 1.9, 1.4, 1.4), // the hatch
    ].join(' '),
    lines: linePair([7.6, 1], [14.4, 1]),
    glow: pair([[0.6, 6], [1.8, 5.7], [1.8, 7.1], [0.6, 7.4]]),
  },

  /** TIE bomber: two long pods side by side, one for the pilot and one for the bombs, between bent panels. */
  'tie-bomber': {
    hull: [
      pair([[11, -9.4], [14.6, -11.6], [16, -10], [16, 10], [14.6, 11.6], [11, 9.4]]), // the panels
      pair([[6, -2.6], [11.4, -3.4], [11.4, 3.4], [6, 2.6]]), // the pylons
      pair([
        [2.4, -11.6], [5.4, -11.6], [7.2, -9], [7.2, 9], [5.8, 11.8], [2.2, 11.8], [0.8, 9], [0.8, -9],
      ]), // the pods
      sym([[1.4, -3.6], [1.4, 3.6]]), // what joins the pods
    ].join(' '),
    raised: [
      pair([[2.6, -8], [5.4, -8], [5.4, 9.4], [2.6, 9.4]]), // the pods' backs
      pair([[14.4, -10], [16, -10], [16, 10], [14.4, 10]]), // the fold
    ],
    recess: [
      pair([[11.8, -8.4], [14, -9.8], [14, -0.8], [11.8, -0.8]]), // the solar cells
      pair([[11.8, 0.8], [14, 0.8], [14, 9.8], [11.8, 8.4]]),
      path([[2.4, -10.8], [5.6, -10.8], [6.3, -9.2], [1.7, -9.2]]), // the viewport
      ellipse(4, -4.6, 1.4, 1.4), // the hatch
      each([-1, 2.4, 5.8], (y) => path([[-5, y], [-3, y], [-3, y + 1.6], [-5, y + 1.6]])), // the bomb racks
    ].join(' '),
    lines: line([-7.2, -8], [-0.8, -8]),
    glow: each([-4, 4], (x) => nozzle(x, 11.8, 1.5, 1.6, -0.4)),
  },

  /** TIE Advanced: a ball with a long flat deck behind it, between panels bent in above and below. */
  'tie-advanced': {
    hull: [
      pair([[8.4, -7], [14, -11.8], [15.4, -11], [15.4, 11], [14, 11.8], [8.4, 7]]), // the panels
      pair([[4.6, -3.4], [8.8, -4], [8.8, 5], [4.6, 5.6]]), // the pylons
      ellipse(0, -3, 5.6, 5.6),
      sym([[5.2, -1], [5.6, 8], [4, 12.6]]), // the rear deck
    ].join(' '),
    raised: [
      ellipse(0, -3, 4.1, 4.1),
      sym([[3.4, 2.4], [3.8, 7.6], [2.8, 10.8]]),
      pair([[13.6, -11], [15.4, -11], [15.4, 11], [13.6, 11]]), // the fold
    ],
    recess: [
      pair([[9.4, -6.4], [13.2, -9.8], [13.2, -0.6], [9.4, -0.6]]), // the solar cells
      pair([[9.4, 0.6], [13.2, 0.6], [13.2, 9.8], [9.4, 6.4]]),
      path([[-2.8, -7.2], [-1.9, -8.2], [1.9, -8.2], [2.8, -7.2], [2.2, -6.3], [-2.2, -6.3]]), // the viewport
      ellipse(0, -2.2, 1.4, 1.4), // the hatch
    ].join(' '),
    lines: line([-3.6, 5], [3.6, 5]),
    glow: each([-2, 2], (x) => nozzle(x, 12.6, 1.1, 1.6, -0.3)),
  },

  /** TIE Defender: three panels round the ball, one over its back and one on each side, each a pair of daggers. */
  'tie-defender': {
    hull: [
      pair([
        [9.6, -12.6], [10.3, -12.6], [12.4, -4], [14.8, -11.4], [15.4, -11], [16.2, 3.6], [14.4, 9], [11, 9],
        [9.4, 3.6],
      ]), // the side panels
      pair([[4.6, -2.6], [10, -2.6], [10, 2.8], [4.6, 2.8]]), // the pylons
      ellipse(0, -4, 5.6, 5.6),
      sym([[0, 2.4], [5.6, -15], [6.6, -15], [7.4, 4], [5, 12.4], [2, 12.4], [0, 10]]), // the back panel
    ].join(' '),
    raised: [
      sym([[0, 2.4], [5.6, -15], [6.6, -15], [7.4, 4], [5, 12.4], [2, 12.4], [0, 10]]),
      pair([[12, -2], [13, -2], [13, 9], [12, 9]]), // the side panels' folds
    ],
    recess: [
      pair([[5.8, -11], [6.4, 3], [1.4, 3]]), // the solar cells
      pair([[1.4, 4.8], [6.1, 4.8], [4.2, 11], [2.6, 11]]),
      path([[-2.7, -8.2], [-1.8, -9.2], [1.8, -9.2], [2.7, -8.2], [2.1, -7.2], [-2.1, -7.2]]), // the viewport
    ].join(' '),
    lines: [line([0, 2.4], [0, 10]), linePair([9.5, 3.8], [16.1, 3.8])].join(' '),
    glow: each([-8.4, 8.4], (x) => nozzle(x, 2.8, 0.8, 1.8, -0.2)),
  },

  /** TIE Phantom: three wings swept forward from an engine block behind the ball, the side ones ending in cannons. */
  'tie-phantom': {
    hull: [
      ellipse(0, 0.6, 5, 5),
      sym([[3.4, 4], [5, 6.6], [5, 13], [3.4, 15]]), // the engine block
      pair([[9, -11.4], [10.8, -11.4], [16.4, 6], [15.4, 10], [12, 13.6], [4.6, 13], [4.6, 8], [8.4, 5]]), // the wings
      pair([[9.4, -15.6], [10.2, -15.6], [10.4, -11], [9.2, -11]]), // their cannons
    ].join(' '),
    raised: [
      ellipse(0, 0.6, 3.6, 3.6),
      sym([[0.6, 4], [1.5, 7], [1.2, 15]]), // the wing over the block, edge on
    ],
    recess: [
      path([[-2.6, -3.2], [-1.8, -4], [1.8, -4], [2.6, -3.2], [2.1, -2.2], [-2.1, -2.2]]), // the viewport
      ellipse(0, 1.4, 1.4, 1.4), // the hatch
      pair([[10, -7.4], [12.5, 0.2], [9.4, 0.2]]), // the wings' panels
      pair([[9.3, 1.8], [13, 1.8], [14.6, 6.4], [13.8, 9.4], [11.4, 11.8], [8.6, 11.6], [9.6, 6]]),
    ].join(' '),
    lines: line([-5, 9], [5, 9]),
    glow: each([-2.8, 2.8], (x) => nozzle(x, 14.6, 1.1, 1.8, -0.2)),
  },

  /** Aggressor: a round engine block with two long prongs running forward past a short needle of a body. */
  aggressor: {
    hull: [
      ellipse(0, 8.6, 7, 6.4), // the engine block
      pair([
        [6.4, -17.4], [7.2, -17], [10.2, -5], [10.8, 4], [9, 11], [5, 13], [4.6, 6], [6, 1], [6.2, -6],
      ]), // the prongs
      sym([[0.5, -11.4], [2, -7], [3, 0], [3.4, 8]]), // the body
      pair([[9.6, 5], [14, 11], [13.6, 13], [8.4, 11.6]]), // the fins
    ].join(' '),
    raised: [
      ellipse(0, 9, 5, 4.4),
      pair([[6.9, -13.6], [8.8, -5], [9.2, 3], [8, 7], [7.4, 2], [7.4, -5]]),
      sym([[1, -7], [1.7, 0], [1.7, 6]]),
    ],
    recess: [
      sym([[1.2, -5.6], [1.6, -1.6]]), // the droid's sight
      ellipse(0, 9.4, 1.8, 1.6),
    ].join(' '),
    lines: linePair([6.2, -3], [10.4, -3]),
    glow: each([-2.8, 2.8], (x) => nozzle(x, 14, 1.8, 2.2, -0.4)),
  },

  /** Firespray-31: a broad round stern plate that narrows to a slim stem in front, with a fin on each side. */
  'firespray-31': {
    hull: [
      symCurve([[2.4, -17], [3.6, -12], [4.4, -6], [8.6, -0.6], [11.4, 6], [10, 12.6], [5.6, 16.6], [0, 17.8]]),
      pair([[9, 1], [15.6, -0.6], [17, 1.4], [17, 6.4], [15.6, 8.4], [9, 7]]), // the fins
      pair([[0.7, -18.6], [1.7, -18.6], [1.9, -14], [0.6, -14]]), // the guns
    ].join(' '),
    raised: [
      symCurve([[1.4, -14.6], [2.6, -8], [5.4, -1], [7.6, 5], [6.4, 11], [0, 14]]),
      sym([[1.4, 1.6], [2.4, 4], [2.4, 10], [1.4, 11.6]]),
    ],
    recess: [
      sym([[1.2, -8.6], [2.4, -5.4], [2.6, -2.2], [1.6, -0.8]]), // the canopy
      ellipsePair(5, 6.4, 0.9, 1.6),
    ].join(' '),
    lines: [linePair([12.4, 0.6], [12.4, 7.4]), line([-2.4, -10.4], [2.4, -10.4])].join(' '),
    glow: each([-4.4, 0, 4.4], (x) => nozzle(x, 15, 1.4, 1.6, -0.3)),
  },

  /** JumpMaster 5000: a lopsided C, one arm long and thick with the cockpit at its end, the other short and thin. */
  'jumpmaster-5000': {
    hull: path([
      [4.4, -16], [9.3, -15.2], [13.5, -11], [16.1, -3.8], [16.3, 2.8], [13.7, 9.5], [8.4, 14.6], [0.9, 16.5],
      [-7, 15.2], [-12.7, 10.4], [-16, 3.8], [-15.8, -2.8], [-13.7, -7], [-11.4, -7], [-10.8, -1.9], [-10.3, 2.3],
      [-7.2, 6.6], [-1.9, 8.5], [2.7, 7], [5.1, 3.2], [5.5, -2.8], [3, -5.3], [3, -14.1],
    ]),
    raised: [
      path([
        [9.5, -8.5], [12.2, -8], [14.1, -2.8], [14.1, 2.5], [12, 8.2], [7.4, 12.5], [0.9, 14.2], [-6.1, 13.1],
        [-11, 9.1], [-13.9, 3.2], [-13.5, -2.8], [-12, 2.8], [-8.4, 8.4], [-2.1, 10.6], [4.2, 8.9], [7.4, 4.4],
        [7.8, -3.8],
      ]),
      path([[4.8, -14.2], [8.5, -13.7], [10.8, -11], [8.5, -8], [8, -5.1], [4.8, -6.5]]), // the cockpit's roof
    ],
    recess: [
      path([[4.9, -14.8], [8.5, -14.2], [9.9, -12.7], [8.9, -11.6], [4.9, -12.2]]), // the cockpit windows
      ellipse(10.8, 0, 1.6, 1.6), // the turret
      path([[-8, 10.4], [-6.6, 9.5], [-2.8, 11.2], [-3.2, 12.5]]), // the torpedo bay
    ].join(' '),
    lines: [line([5.5, -2.8], [16.1, -3.8]), line([-16, 2.8], [-10.3, 2.3]), line([2.7, 7], [8.4, 14.6])].join(' '),
    glow: each([-3.8, 0, 3.8], (x) => nozzle(x, 15.4, 1.3, 1.8, -0.3)),
  },

  /** Lambda shuttle: a small head on a neck, two big wings folded down from the body, a tall fin along its back. */
  'lambda-shuttle': {
    hull: [
      sym([
        [1.4, -18.4], [3.4, -16.2], [3.6, -11.6], [2.2, -10], [2.4, -7.6], [4.6, -5.4], [5, 9.6], [3.8, 12],
        [0.9, 12], [0.8, 17],
      ]),
      pair([[5.4, -3.6], [7.2, -3.6], [16.8, 4], [17, 8], [5.4, 11]]), // the wings
      sym([[5.6, -3], [5.6, 10]]), // their hinges
    ].join(' '),
    raised: [
      sym([[1, -17], [2.4, -15.4], [2.6, -12.4], [1.2, -11]]),
      sym([[3.4, -4.4], [3.8, 9], [2.8, 11]]),
      sym([[0.7, -6], [1.1, 4], [0.8, 17]]), // the fin, edge on
    ],
    recess: [
      sym([[1, -17.4], [2.7, -15.8], [2.8, -14.2], [1, -15.2]]), // the bridge windows
      pair([[5, -3], [5.6, -3], [5.6, 10], [5, 10]]), // the fold of the wings
    ].join(' '),
    lines: [linePair([9, -1.6], [9, 9.8]), linePair([13, 1.4], [13, 8.8])].join(' '),
    glow: pair([[1.4, 12], [3.6, 12], [3.4, 13.6], [1.4, 13.6]]),
  },

  /** Mandalorian Gauntlet: thin wing blades, long ones swept back and short ones forward, and a tail of feathers. */
  'mandalorian-gauntlet': {
    hull: [
      sym([
        [1.6, -10], [3.2, -8], [4, -3], [4.8, 3], [5, 9.4], [3.6, 7.6], [2.8, 12], [1.2, 9.6], [0, 14.4],
      ]), // the body and its feathers
      pair([
        [3.6, -4.4], [6.4, -5.8], [9.2, -5.8], [14.8, -10.6], [12.2, -2.6], [12.6, 2], [14.2, 12.4], [9.6, 3.4],
        [7.4, 0.6], [3.6, 0.8],
      ]), // the shoulders and their blades
    ].join(' '),
    raised: [
      ellipse(0, -6.4, 2.5, 2.9), // the bubble cockpit
      sym([[1.4, -2.4], [2.6, 1], [2.6, 6], [0, 12]]), // the feathers, one over the other
      sym([[0.8, 0], [1.3, 4], [0, 9.4]]),
      pair([[7.4, -4.4], [9.8, -4.2], [11, -1.6], [11.4, 3], [12.8, 9], [9.6, 1.6], [7.4, -1]]),
    ],
    recess: [
      sym([[1, -8.6], [1.8, -7.2], [1.8, -5.6], [1, -4.6]]), // its window
      pair([[4.4, -3.8], [5.1, -4.1], [5.1, 0], [4.4, 0]]), // where the wings turn
    ].join(' '),
    lines: linePair([9.2, -5.8], [12.2, -2.6]),
    glow: each([-6, 6], (x) => nozzle(x, 0.7, 0.9, 1.8, -0.2)),
  },

  /** VT-49 Decimator: a broad heavy wedge, its bow split in two by a long slot, with a wide tower at the back. */
  'vt-49-decimator': {
    hull: sym([
      [0, -5.4], [1.7, -6.4], [1.7, -16.4], [3, -17.8], [6.6, -16.8], [9.6, -11], [12.4, -3], [17.8, 3], [17.6, 6.6],
      [12.2, 8.4], [11, 13.4], [6, 15.4],
    ]),
    raised: [
      pair([[2.8, -15.4], [5.8, -15.2], [8.4, -10], [11, -2], [10.4, 0], [2.8, -3.6]]), // the decks beside the slot
      sym([[3, -2.4], [9.6, 2], [9.4, 10], [7.4, 13]]), // the back
      sym([[2.2, 2.4], [2.6, 5.6], [7.2, 6.8], [7.2, 9.4], [2.8, 10.4], [2.4, 12.6]]), // the tower and its wide bridge
    ],
    recess: [
      sym([[6.2, 7.4], [6.2, 8.2]]), // the bridge windows
      ellipse(0, 0.8, 1.2, 1.2), // the turret
    ].join(' '),
    lines: [
      linePair([12.4, -3], [12.2, 8.4]),
      linePair([12.4, 4], [17.8, 4.4]),
      linePair([2.8, -9.4], [8.6, -9.4]),
    ].join(' '),
    glow: [nozzle(0, 15.4, 2.4, 2, -0.4), each([-7.4, 7.4], (x) => nozzle(x, 14.4, 1.7, 1.8, -0.4))].join(' '),
  },

  /** YV-666: a plain slab with a flat blunt bow, its bridge windows right across the front, and stub wings aft. */
  'yv-666': {
    hull: [
      sym([[7.4, -17.2], [9, -15.6], [9, 13.4], [7.4, 15.4]]),
      pair([[9, 1.6], [14.2, 7], [14.2, 12], [9, 12]]), // the wings
      pair([[9, -10], [10.6, -8.6], [10.6, -1.4], [9, 0]]), // the side guns
    ].join(' '),
    raised: [
      sym([[7.2, -16], [7.6, -14.8], [7.6, -8.4], [5.6, -6.4]]), // the bridge deck
      sym([[5.6, -5.4], [7.6, -3.4], [7.6, 13.4]]), // the hold
      sym([[1.6, -1.4], [3.4, 3], [4.4, 9], [2.6, 11.4]]), // the small ship docked on its back
    ],
    recess: [
      sym([[6.4, -15.2], [6.8, -13.2]]), // the bridge windows
      sym([[0.9, 1.6], [1.5, 4.4]]), // the small ship's canopy
      pair([[9.4, -7.8], [10.2, -7.8], [10.2, -2.2], [9.4, -2.2]]),
    ].join(' '),
    lines: [
      linePair([0, -15.2], [0, -13.2]),
      linePair([7.6, 6.4], [9, 6.4]),
      linePair([11.6, 4.4], [11.6, 12]),
    ].join(' '),
    glow: each([-4.8, 0, 4.8], (x) => nozzle(x, 15.4, 1.8, 2, -0.4)),
  },

  // ---- Rebel Alliance ----

  /** A-wing: a blunt wedge with the canopy in the middle, two engines with a fin each, a cannon on each flank. */
  'a-wing': {
    hull: [
      sym([[2.4, -16.6], [4.4, -15], [11, 3], [11, 8], [8.6, 10], [2.8, 10], [2.2, 8.6]]),
      pair([[3.2, 4], [8.4, 4], [8.2, 14.4], [3.4, 14.4]]), // the engines
      pair([[11.4, -5], [12.4, -5], [12.6, 1], [13, 2], [13, 7.6], [10.6, 7.6], [10.6, 1]]), // the cannons
    ].join(' '),
    raised: [
      sym([[1.6, -14.6], [3, -13], [5.4, -1], [4.6, 5]]),
      pair([[3.8, 5.4], [7.8, 5.4], [7.6, 13.4], [4, 13.4]]),
      pair([[5.4, 2.6], [6.3, 4], [6.3, 14.4], [5.4, 14.4]]), // the fins, edge on
    ],
    recess: sym([[1, -3.8], [2.3, -1.4], [2.4, 2.6], [1.3, 5]]), // the canopy
    lines: [linePair([5.6, -3], [9.6, 1.4]), line([0, -16.6], [0, -3.8])].join(' '),
    glow: each([-5.8, 5.8], (x) => nozzle(x, 14.4, 2, 2, -0.4)),
  },

  /**
   * B-wing, rolled so that its long main wing lies flat (from above an upright one would be a thin line):
   * the cockpit at one end, the engines beside it, a gun at the far tip and the cross-foils half open.
   */
  'b-wing': {
    hull: [
      path([[-12.4, -3], [0, -3.4], [16.4, -2], [16.4, 2.6], [0, 5.4], [-12.4, 4.4]]), // the main wing
      path([
        [-14.8, -10.4], [-12.4, -10.4], [-10.4, -6], [-9.8, 1], [-11.2, 5.6], [-15.4, 5.6], [-17.6, 1], [-17, -6],
      ]), // the cockpit
      path([[-7.4, -6.4], [-0.6, -6.4], [0.6, -4], [0.6, 7.4], [-8.4, 7.4], [-8.4, -4]]), // the engine block
      path([
        [15.4, -9.6], [16.3, -9.6], [16.8, -3], [17.8, -2], [17.8, 4], [14.4, 4], [14.4, -2], [15, -3],
      ]), // the end gun
      path([
        [7.8, -14], [8.8, -14], [9.2, -4], [10, -3], [10, 5.6], [6.4, 5.6], [6.4, -3], [7.4, -4],
      ]), // the foils' gun
    ].join(' '),
    raised: [
      path([[0.6, -3], [9.6, -2.4], [9.6, 3.4], [0.6, 4.4]]), // the foils
      path([[-7.2, -4.6], [-1, -4.6], [-1, 6.2], [-7.2, 6.2]]),
      path([[-14.6, -9], [-12.8, -9], [-11.2, 0.8], [-12.2, 4.2], [-14.8, 4.2], [-16, 0.8]]),
    ],
    recess: [
      path([[-14.3, -8.4], [-13.1, -8.4], [-12, -3], [-12.7, -1.2], [-14.7, -1.2], [-15.4, -3]]), // the canopy
      ellipse(-4.1, 0.8, 1.7, 1.7),
      path([[-9.6, -3], [-8.9, -3], [-8.9, 4.4], [-9.6, 4.4]]), // where the cockpit turns
    ].join(' '),
    lines: [line([10, 0.4], [14.4, 0.4]), line([0.6, 0.6], [6.4, 0.6])].join(' '),
    glow: each([-6.6, -3.9, -1.2], (x) => nozzle(x, 7.4, 1.1, 2.4, -0.2)),
  },

  /** E-wing: a round-nosed body with a cannon along its back, long engines at its sides, straight wings aft. */
  'e-wing': {
    hull: [
      sym([[0.8, -18], [2.4, -16], [3.3, -10], [3.4, 6], [2.2, 12.6]]),
      pair([[3.6, 2], [15.2, 4], [15.2, 9], [3.6, 10]]), // the wings
      pair([[3.8, -3], [5.8, -3], [6.8, -1], [6.8, 14], [3.6, 14], [3.4, -1]]), // the engines
      pair([
        [14.9, -4], [15.8, -4], [16.2, 3], [16.6, 4], [16.6, 8.8], [14, 8.8], [14, 4], [14.6, 3],
      ]), // the wing cannons
    ].join(' '),
    raised: [
      sym([[1.3, -15.6], [2, -10], [2, 10]]),
      pair([[4.3, -1.4], [6, -1.4], [6, 12.6], [4.3, 12.6]]),
      sym([[0.5, -13.4], [0.7, 4]]), // the back cannon
    ],
    recess: [
      sym([[1.1, -8.4], [1.8, -6], [1.8, -1.4], [1.1, 0]]), // the canopy
      ellipse(0, 3.6, 1.2, 1.2), // the astromech
    ].join(' '),
    lines: linePair([6.8, 6.4], [14, 6.8]),
    glow: each([-5.2, 5.2], (x) => nozzle(x, 14, 1.5, 2.2, -0.3)),
  },

  /** X-wing: a long nose, a wing each side split in two, four engines at the roots, a cannon at each tip. */
  'x-wing': {
    hull: [
      sym([[0.7, -18.4], [2.2, -6], [2.9, 2], [2.9, 12], [1.9, 13.6]]), // the fuselage
      pair([[2.9, 3], [15, 5.4], [15, 9], [2.9, 10.8]]), // the wings
      pair([[3.6, 0.4], [6.7, 0.4], [6.7, 12.2], [3.6, 12.2]]), // the engines
      pair([
        [14.3, -10.4], [15.2, -10.4], [15.4, 3], [15.9, 4], [15.9, 9.6], [14, 9.6], [14, 4], [14.4, 3],
      ]), // the cannons
    ].join(' '),
    raised: [
      sym([[0.4, -17.4], [1.3, -6]]), // the nose's top
      sym([[1.9, 2.6], [1.9, 12]]), // the rear deck
      pair([[4.1, 0.9], [6.2, 0.9], [6.2, 4.4], [4.1, 4.4]]), // the intakes
    ],
    recess: [
      sym([[1.4, -5.4], [1.8, 0.6]]), // the canopy
      ellipse(0, 3.6, 1, 1), // the astromech
    ].join(' '),
    lines: linePair([6.7, 6.6], [14, 7.6]), // where the wing splits in two
    glow: pair([[3.9, 12.2], [6.4, 12.2], [6, 14.2], [4.3, 14.2]]),
  },

  /** Y-wing: a cockpit pod on a long bare neck, and two thin nacelles that end in open rings held by struts. */
  'y-wing': {
    hull: [
      sym([[1.6, -18.2], [3.2, -15.6], [3.5, -9.6], [2, -6.8]]), // the cockpit
      sym([[1.5, -7], [1.7, 1], [2.8, 2], [2.8, 9]]), // the neck
      sym([[8, 1.8], [8, 5.6]]), // the cross beam
      pair([
        [7.2, -8.6], [8.6, -8.6], [10.2, -6], [10.2, -3], [9.3, -2.2], [9.3, 8.6], [6.5, 8.6], [6.5, -2.2], [5.6, -3],
        [5.6, -6],
      ]), // the nacelles
      pair([[5.9, 8], [6.7, 8], [6.7, 14.6], [5.9, 14.6]]), // the struts
      pair([[9.1, 8], [9.9, 8], [9.9, 14.6], [9.1, 14.6]]),
      pair([[5.5, 13.8], [10.3, 13.8], [10.3, 15.8], [5.5, 15.8]]), // the rings
    ].join(' '),
    raised: [
      sym([[1, -16.6], [2, -14.8], [2.2, -10]]),
      pair([[7.2, -7.6], [8.6, -7.6], [9.3, -5.8], [9.3, -3.6], [6.5, -3.6], [6.5, -5.8]]), // the domes
      sym([[1.6, 2.8], [1.6, 8]]),
    ],
    recess: [
      sym([[1.1, -13], [1.7, -11.4], [1.6, -8.6]]), // the canopy
      ellipse(0, -4.4, 1, 1), // the astromech
      each([-7.9, 7.9], (x) => each([-0.4, 5.8], (y) => path([
        [x - 0.8, y], [x + 0.8, y], [x + 0.8, y + 1.6], [x - 0.8, y + 1.6],
      ]))),
    ].join(' '),
    lines: [linePair([5.6, -3], [10.2, -3]), line([-2.8, 5.6], [2.8, 5.6])].join(' '),
    glow: each([-7.9, 7.9], (x) => nozzle(x, 8.6, 1.1, 2.6, -0.3)),
  },

  /** Z-95 Headhunter: a long flat needle nose and one broad swept wing each side, with short guns at the tips. */
  'z-95': {
    hull: [
      sym([[0.6, -18.8], [1.9, -14], [2.8, -4], [3, 9], [2.2, 12.4]]),
      pair([[2.8, -3], [5, -2.4], [15.8, 6], [15.8, 9.4], [12, 10.6], [2.8, 10.6]]), // the wings
      pair([[3.2, 3], [6.6, 3], [6.6, 13], [3.2, 13]]), // the engines
      pair([[15.4, 1.4], [16.2, 1.4], [16.5, 9.2], [15.1, 9.2]]), // the guns
    ].join(' '),
    raised: [
      sym([[0.5, -16.6], [1.5, -7], [1.7, 10.6]]),
      pair([[3.8, 4], [6, 4], [6, 12], [3.8, 12]]),
    ],
    recess: sym([[0.8, -5.6], [1.6, -3], [1.6, 2], [0.8, 3.6]]), // the canopy
    lines: linePair([6.6, 1], [13.6, 6.6], [13.6, 10]),
    glow: each([-4.9, 4.9], (x) => nozzle(x, 13, 1.4, 2, -0.3)),
  },

  /** HWK-290: a slim bird of a hull, its beaked cockpit out on a neck, with small wings and a deeply split tail. */
  'hwk-290': {
    hull: [
      sym([
        [0.6, -18.8], [2.4, -16], [3.4, -11.6], [3, -8.4], [2.2, -6.6], [4.4, -2], [5.8, 5], [5.6, 17], [2.8, 17.6],
        [2, 6.4], [0.8, 4.4],
      ]),
      pair([[3.6, -2.8], [11, 3.4], [11, 7], [5, 7.6]]), // the wings
    ].join(' '),
    raised: [
      sym([[0.6, -17], [1.8, -14.6], [2.4, -11.4], [1.4, -8]]),
      sym([[1.2, -5.4], [2.8, -1.6], [2.8, 2.6], [0.8, 3.6]]),
      pair([[3.2, 5], [4.6, 5], [4.6, 15.8], [3.6, 16]]), // the tails
    ],
    recess: [
      sym([[0.7, -15.4], [1.7, -13], [2, -10.4], [0.9, -11]]), // the cockpit
      ellipse(0, -1.2, 1.3, 1.3), // the turret
    ].join(' '),
    lines: linePair([8, 0.8], [8, 7.2]),
    glow: each([-4.2, 4.2], (x) => nozzle(x, 16.8, 1, 1.4, -0.2)),
  },

  /** Lancer: a solid disc with a slim cockpit ahead, curved armour plates round its front and a pod out each side. */
  lancer: {
    hull: [
      ellipse(0, 2, 9.6, 9.6), // the disc
      sym([[1, -17.6], [2.3, -15.4], [2.6, -6]]), // the cockpit
      pair([
        [3.9, -11.6], [7.9, -9.8], [11.2, -6.7], [13.3, -2.9], [14.2, 1.5], [10.8, 1.6], [10.1, -1.7], [8.5, -4.6],
        [6, -7], [3.4, -8.4],
      ]), // the plates
      pair([[8, 1], [13.4, 1], [13.4, 7], [8, 7]]), // the arms
      pair([
        [13.2, -2.6], [15.8, -2.6], [16.8, -1], [16.8, 7], [15.8, 8.8], [13.2, 8.8], [12.4, 7], [12.4, -1],
      ]), // the pods
    ].join(' '),
    raised: [
      ellipse(0, 2, 6.6, 6.6),
      sym([[0.8, -14], [1.5, -8], [1.7, 2], [1.3, 7]]), // the spine
      pair([[13.6, -0.6], [15.6, -0.6], [15.6, 6.6], [13.6, 6.6]]),
    ],
    recess: [
      sym([[0.8, -16.4], [1.6, -15], [1.8, -12.6], [0.9, -13.2]]), // the cockpit windows
      ellipse(0, 3.4, 1.4, 1.4), // the turret
      pair([[13.5, -2.2], [15.5, -2.2], [16, -1.2], [13, -1.2]]), // the pods' muzzles
    ].join(' '),
    lines: [
      linePair([7.9, -9.8], [6, -7]),
      linePair([13.3, -2.9], [10.1, -1.7]),
      linePair([4.7, 6.7], [6.8, 8.8]),
    ].join(' '),
    glow: [
      path([[-5.4, 10], [0, 11.6], [5.4, 10], [4.4, 11.8], [0, 13.2], [-4.4, 11.8]]), // along the disc's rear edge
      each([-14.6, 14.6], (x) => nozzle(x, 8.8, 1.3, 1.4, -0.4)),
    ].join(' '),
  },

  /** Scurrg H-6: a stout round-nosed bomber hunched between two heavy arms that curve forward round it. */
  'scurrg-h-6': {
    hull: [
      sym([[2.4, -12], [4.6, -9.6], [5.4, -4], [5.6, 8], [4, 13]]),
      pair([
        [5, -1.6], [8.4, -3], [9.4, -8], [9.6, -14.4], [12.2, -14.2], [15.6, -8.4], [17, 0], [15, 7], [10.6, 11.4],
        [5, 11],
      ]), // the arms
    ].join(' '),
    raised: [
      ellipse(0, -7, 3.6, 3.8), // the cockpit
      pair([[10.8, -12], [13.8, -7.4], [15, 0], [13.2, 5.8], [9.6, 9.4], [7, 9.4], [7, 0], [10, -1.6]]),
      ellipse(0, 4.4, 3.4, 3.4), // the turret
    ],
    recess: [
      path([[-2.6, -8], [-1.6, -9.8], [1.6, -9.8], [2.6, -8], [1.8, -6], [-1.8, -6]]), // the canopy
      sym([[0.6, -1], [0.6, 4.4]]), // the turret's guns
    ].join(' '),
    lines: [linePair([9.8, -8], [15.2, -8]), linePair([7, 4], [15.4, 4])].join(' '),
    glow: each([-8, 8], (x) => nozzle(x, 11.2, 2.2, 2.4, -0.4)),
  },

  /** VCX-100: a long diamond with the cockpit at its point, wide shoulders and two big engines spread astern. */
  'vcx-100': {
    hull: sym([
      [1.6, -18.2], [3, -16.4], [3.4, -13], [6.4, -9], [14.6, 0], [14.8, 4], [11.8, 8.4], [11.4, 14.4], [4.8, 14.8],
      [4, 12.4], [2.6, 12.4], [2.4, 16.4],
    ]),
    raised: [
      sym([[1.8, -11.6], [4, -8], [10, 0.6], [9, 6], [5, 9.4]]),
      sym([[1.4, 6], [2.4, 8.4], [2.4, 16.4]]), // the shuttle docked at the stern
      pair([[6.4, 9], [10.4, 9], [10.2, 13], [6.4, 13.4]]), // the engines
    ],
    recess: [
      sym([[1, -17.2], [2, -16], [2.2, -13.6], [1.2, -14]]), // the cockpit
      ellipse(0, -1.4, 1.8, 1.8), // the turret
      ellipsePair(12.2, 2.2, 1.3, 1.3), // the docking ports
    ].join(' '),
    lines: [
      linePair([3.4, -13], [1.8, -11.6]),
      linePair([10, 0.6], [14.6, 0]),
      linePair([5, 9.4], [11.8, 8.4]),
    ].join(' '),
    glow: [each([-8, 8], (x) => nozzle(x, 14.4, 2.6, 1.8, -0.7)), nozzle(0, 16.4, 1.3, 1.2, -0.2)].join(' '),
  },

  /** YT-1300: a round disc with two mandibles in front, and the cockpit out on the starboard side. */
  'yt-1300': {
    hull: [
      ellipse(0, 4.8, 13.2, 13.2),
      pair([[1.8, -17], [4.2, -17.6], [6.4, -15.6], [10.6, -4], [1.8, -4]]), // the mandibles
      path([[7.6, -3.4], [12.6, -6.4], [16.6, -5], [16.6, -1.6], [11, 4]]), // the cockpit's tube
      path([[13.4, -10.8], [15.2, -10.8], [16.6, -7.8], [16.6, -3], [12.4, -3], [12.4, -7.8]]), // the cockpit
      pair([[12.6, 2.6], [14.4, 2.6], [14.4, 7], [12.6, 7]]), // the docking rings
    ].join(' '),
    raised: [
      ellipse(0, 4.8, 8.6, 8.6),
      pair([[2.8, -15.4], [4.4, -15.8], [5.2, -14.6], [8, -6.4], [2.8, -7]]),
      ellipse(0, 4.8, 3, 3), // the quad turret
      ellipse(-6.6, -3, 2.5, 2.5), // the dish
    ],
    recess: [
      path([[13.8, -10], [14.9, -10], [15.8, -7.6], [13.2, -7.6]]), // the cockpit windows
      ellipse(0, 4.8, 1.2, 1.2),
      ellipse(-6.6, -3, 0.8, 0.8),
      each([-5, 0, 5], (x) => ellipse(x, x ? 12.6 : 13.6, 1.2, 1.2)), // the vents
    ].join(' '),
    lines: [
      linePair([6.2, -1.2], [8.6, -4]),
      linePair([8.6, 4.8], [12.6, 4.8]),
      linePair([6.2, 10.8], [8.8, 14]),
    ].join(' '),
    glow: path([
      [-8.4, 15], [-4.4, 16.6], [0, 17.1], [4.4, 16.6], [8.4, 15], [7.4, 16.6], [3.6, 18.2], [0, 18.6],
      [-3.6, 18.2], [-7.4, 16.6],
    ]),
  },

  /** YT-2400: a disc with one notch in its bow and a long pod with the cockpit out on an arm to starboard. */
  'yt-2400': {
    hull: [
      ellipse(-3.4, 2.4, 13.4, 13.4),
      path([[-9.6, -14], [-8.4, -15.4], [-4.8, -15.4], [-4.8, -6], [-12, -6]]), // the bow
      path([[-2, -6], [-2, -15.4], [1.6, -15.4], [2.8, -14], [5.2, -6]]),
      path([[8, -1.6], [14, -2.6], [14, 2.6], [8, 4]]), // the arm
      path([
        [13.6, -10.6], [15.4, -10.6], [17, -7.4], [17.2, 5], [16, 9], [13.4, 9], [12.4, 5], [12.4, -7.4],
      ]), // the pod
    ].join(' '),
    raised: [
      ellipse(-3.4, 2.4, 9.8, 9.8),
      ellipse(-3.4, 2.4, 5, 5),
      path([[13.8, -6.4], [15.8, -6.4], [16, 4.6], [15.4, 7.6], [14, 7.6], [13.6, 4.6]]),
    ],
    recess: [
      path([[14, -9.8], [15.1, -9.8], [16.2, -7.2], [13.2, -7.2]]), // the cockpit windows
      ellipse(-3.4, 2.4, 1.8, 1.8), // the turret
    ].join(' '),
    lines: [
      line([-13.2, 2.4], [-16.8, 2.4]),
      line([-3.4, -4.6], [-3.4, -7.4]),
      line([-10.4, 9.4], [-13, 12]),
    ].join(' '),
    glow: path([
      [-11.4, 13], [-7.4, 14.8], [-3.4, 15.2], [0.6, 14.8], [4.6, 13], [3.4, 15], [0, 16.6], [-3.4, 17],
      [-6.8, 16.6], [-10.2, 15],
    ]),
  },

  // ---- Galactic Republic ----

  /** ARC-170: very wide thin wings with a long gun at each tip, and two big round engines beside the body. */
  'arc-170': {
    hull: [
      sym([[0.7, -16.4], [2, -13], [2.6, -3], [2.4, 7], [1.2, 13.8]]),
      sym([[17.6, 0.6], [17.6, 4.6], [6, 6], [0, 6], [0, -2], [6, -2]]), // the wings
      pair([
        [4.6, -8.6], [7.8, -8.6], [8.8, -6.8], [8.8, 6.4], [7.8, 9.4], [4.8, 9.4], [3.8, 6.4], [3.8, -6.8],
      ]), // the engines
      pair([
        [16.1, -8.6], [16.8, -8.6], [17.3, 0], [17.8, 0.6], [17.8, 5.6], [15.6, 5.6], [15.6, 0.6], [16, 0],
      ]), // the guns
    ].join(' '),
    raised: [
      sym([[0.7, -14.4], [1.6, -8], [1.6, 9]]),
      pair([[5, -5.6], [7.6, -5.6], [7.6, 6.4], [5, 6.4]]),
    ],
    recess: [
      pair([[4.9, -8], [7.5, -8], [8, -6.8], [4.5, -6.8]]), // the intakes
      sym([[1, -5.6], [1.5, -4], [1.5, 1.4]]), // the canopy
      ellipse(0, 4, 1, 1), // the astromech
      sym([[0.7, 8.4], [0.9, 10.4]]), // the tail gunner
    ].join(' '),
    lines: [linePair([8.8, 2.4], [15.6, 2.6]), line([-1.5, -2], [1.5, -2])].join(' '),
    glow: each([-6.3, 6.3], (x) => nozzle(x, 9.4, 1.6, 2.2, -0.3)),
  },

  /** BTL-B Y-wing: the Y-wing in its covers, a broad smooth body with a ball turret and thick closed nacelles. */
  'btl-b-y-wing': {
    hull: [
      sym([[1.4, -17.6], [3.4, -15], [4.2, -10], [3.6, -6], [4.4, -1], [4.8, 7], [3.4, 11.4]]),
      sym([[7, -1], [7, 7.4]]), // the wing
      pair([
        [7.4, -11], [8.8, -11], [10.8, -7.6], [11.4, 0], [11, 9], [10, 15.6], [6.8, 15.6], [6, 9], [5.6, 0],
        [5.8, -7.6],
      ]), // the nacelles
    ].join(' '),
    raised: [
      sym([[1, -16], [2.4, -14], [2.8, -10]]),
      sym([[2.2, -1.6], [3, 3], [2.8, 9]]),
      pair([
        [7.6, -9.6], [8.6, -9.6], [9.9, -6.8], [10.2, 0], [9.8, 8.6], [9.2, 13.6], [7.6, 13.6], [7, 8.6], [6.8, 0],
        [6.8, -6.8],
      ]),
      ellipse(0, -5.6, 2.2, 2.2), // the turret
    ],
    recess: [
      sym([[1.2, -13], [2.1, -11.4], [2, -8.8]]), // the canopy
      ellipse(0, -5.6, 1, 1),
      ellipse(0, 1.4, 0.9, 0.9), // the astromech
    ].join(' '),
    lines: [linePair([5.7, -4], [11.2, -4]), linePair([6, 9], [11, 9])].join(' '),
    glow: each([-8.4, 8.4], (x) => nozzle(x, 15.2, 1.2, 1.4, -0.4)),
  },

  /** Delta-7: a slim arrowhead with the cockpit far back and the droid's head set into the left wing. */
  'delta-7': {
    hull: sym([[0.4, -18.8], [1, -17.4], [10.6, 10.6], [10, 13.4], [5.6, 12], [4.4, 14], [1.8, 14], [1.4, 12.4]]),
    raised: [
      sym([[0.3, -14.6], [2.4, -3], [3, 6], [2, 12]]),
      sym([[1, 6.6], [1.2, 12.4]]),
      ellipse(-5.8, 6.4, 2, 2), // the droid's socket
    ],
    recess: [
      sym([[0.8, -1], [1.7, 1.6], [1.7, 4.6], [0.9, 6]]), // the canopy
      ellipse(-5.8, 6.4, 1.2, 1.2), // the droid
      pair([[5, -4], [6, -1.4], [5.4, -1.4], [4.6, -4]]), // the guns
    ].join(' '),
    lines: [linePair([1.8, -12.6], [8, 10.6]), linePair([3, 6], [4.4, 13])].join(' '),
    glow: each([-3.2, 3.2], (x) => nozzle(x, 14, 1.2, 1.8, -0.2)),
  },

  /** V-19 Torrent: a stubby fork-nosed body with a big bubble cockpit, and a fat engine pod partway out each wing. */
  'v-19-torrent': {
    hull: [
      sym([[0, -9], [1.2, -9.4], [1.6, -13.6], [3, -13.6], [4.4, -8.4], [5.2, -2], [4.6, 5], [2.6, 8.4]]), // the body
      pair([[4.3, -12], [5, -12], [5.4, -4], [4.2, -4]]), // the nose guns
      pair([[4.8, -1.6], [9, -1], [13.2, 0.4], [17, 5], [17, 6.4], [13.2, 5], [9, 3.6], [4.6, 3.6]]), // the wings
      pair([[8.2, -7.6], [13.2, -7.6], [13.4, 3], [12.6, 7.4], [8.8, 7.4], [8, 3]]), // the pods
      pair([[16.4, -2.4], [17, -2.4], [17.4, 4], [17.4, 7], [16.2, 7], [16.2, 4]]), // the tip guns
    ].join(' '),
    raised: [
      ellipse(0, -2.8, 3.9, 4.7), // the bubble
      pair([[9.2, -5], [12.2, -5], [12.2, 5.6], [9.2, 5.6]]),
      sym([[1.6, 3], [2, 5], [1.4, 7.6]]),
    ],
    recess: [
      ellipse(0, -3.2, 2.7, 3.4), // its glass
      pair([[8.7, -7.2], [12.7, -7.2], [12.7, -5.8], [8.7, -5.8]]), // the pods' open muzzles
    ].join(' '),
    lines: [linePair([13.4, 3], [16.2, 5.4]), linePair([5, 1], [8, 1.2])].join(' '),
    glow: each([-10.7, 10.7], (x) => nozzle(x, 7.4, 2.1, 2.6, -0.5)),
  },

  // ---- Separatist Alliance ----

  /** Belbullab-22: a pointed prow running back into two fat engine pods, with a fin between them. */
  'belbullab-22': {
    hull: [
      sym([[0.5, -18.6], [3, -11], [8, -2], [8, 8], [3.6, 9.6], [2.6, 12], [0.8, 12], [0.7, 15.6]]),
      pair([[8.8, -6.4], [11.4, -6.4], [13.4, -3], [13.8, 6], [12.4, 12.6], [8.4, 12.6], [7, 6], [7, -3]]), // the pods
    ].join(' '),
    raised: [
      sym([[0.4, -15], [2.2, -8], [3.6, 0], [3, 8]]),
      pair([[9.2, -5], [11, -5], [12.2, -2.6], [12.4, 5.6], [11.4, 10.8], [9.2, 10.8], [8.4, 5.6], [8.4, -2.6]]),
      sym([[0.6, 3], [0.7, 15.6]]), // the fin, edge on
    ],
    recess: [
      sym([[0.8, -5.6], [1.8, -3], [1.8, 0.6], [0.9, 2]]), // the canopy
      pair([[9.2, -5.6], [11, -5.6], [11.8, -4], [8.4, -4]]), // the intakes
    ].join(' '),
    lines: [linePair([2.6, -9], [7, -1]), linePair([7, 4], [13.6, 4])].join(' '),
    glow: each([-10.4, 10.4], (x) => nozzle(x, 12.6, 1.8, 2.2, -0.4)),
  },

  /** Droid tri-fighter: three claws set round a ball, one over its back and one curving forward on each side. */
  'droid-tri-fighter': {
    hull: [
      ellipse(0, 0, 5.6, 5.6),
      pairCurve([
        [8, -16.4], [13, -9.6], [15.6, -1], [13.6, 7], [7.4, 12.4], [2, 13], [2, 8.6], [7, 6.6], [10.4, 1.6],
        [10.8, -6],
      ]),
      sym([[0, -17], [1.2, -10], [1.7, 0], [2.6, 8], [2.4, 14]]), // the back claw
    ].join(' '),
    raised: [
      ellipse(0, 0, 4, 4),
      sym([[0, -15.4], [1.2, -8], [1.6, 2], [1.4, 12]]),
      pairCurve([[10.6, -11], [13, -6], [13.8, -0.6], [12, 5.6], [7, 10], [11, 4], [12, -2]]),
    ],
    recess: ellipsePair(2.8, -2.8, 0.9, 1.1), // the eyes
    lines: linePair([10.4, 1.6], [15.2, 1.6]),
    glow: each([-1.7, 1.7], (x) => nozzle(x, 14, 1, 2, -0.2)),
  },

  /** Hyena bomber: a Vulture grown heavy, a wide body with a bomb bay between broad blades spread apart. */
  'hyena-bomber': {
    hull: [
      sym([[1.4, -11.6], [3.2, -10], [3.4, -6], [4.8, -3], [5.4, 4], [4.4, 9.4]]),
      pair([[4.6, -2], [10, -2.6], [10, 4.6], [4.6, 4]]), // the shoulders
      pair([
        [7.8, -14], [9, -14.4], [10.8, -4], [10.8, 6], [9.4, 14.4], [7.6, 13.6], [7.2, 5], [7.2, -4],
      ]), // the inner blades
      pair([
        [14, -11.4], [15, -10.6], [16.6, -2], [16, 6], [13.4, 12.6], [11.6, 11.6], [12.2, 5], [12.2, -3],
      ]), // the outer blades
      pair([[9, -2.4], [13.4, -2.4], [13.4, 4], [9, 4]]),
    ].join(' '),
    raised: [
      sym([[2, -3], [3.2, 0], [3.4, 6]]),
      pair([[8.4, -10], [9.6, -3], [9.6, 5], [8.6, 11.4], [8.2, 4], [8.2, -3]]),
      pair([[14.2, -8.4], [15.4, -2], [14.8, 5], [13, 10], [13.4, 4], [13.4, -3]]),
    ],
    recess: [
      ellipsePair(1.5, -8.6, 0.8, 1.2), // the eyes
      sym([[1.6, 1], [1.6, 4.6]]), // the bomb bay
    ].join(' '),
    lines: linePair([5.2, 1], [16.4, 1]),
    glow: each([-2.4, 2.4], (x) => nozzle(x, 9.4, 1.3, 2, -0.3)),
  },

  /** Vulture droid: a small head and body slung between two pairs of thin pointed blades. */
  vulture: {
    hull: [
      sym([[0.8, -10.6], [2, -9.4], [2.2, -6], [1.4, -4.4], [3, -1.6], [3.2, 4], [1.8, 7.6]]),
      pair([[2.8, -0.8], [11.6, -1], [11.6, 3.4], [2.8, 3]]), // the shoulders
      pair([
        [7, -16.8], [7.8, -16.8], [9, -3], [9, 4], [7.8, 15.8], [7, 15.8], [6.6, 4], [6.6, -3],
      ]), // the inner blades
      pair([
        [12.2, -13.8], [13, -13.6], [13.6, -3], [13.4, 4], [12, 13.6], [11.4, 13.6], [11, 4], [11.2, -3],
      ]), // the outer blades
    ].join(' '),
    raised: [
      sym([[1, -9], [1.2, -6]]),
      sym([[1.4, -1.4], [2, 0.6], [1.8, 4]]),
      pair([[6.6, -3], [9, -3], [9, 4], [6.6, 4]]),
      pair([[11.2, -3], [13.6, -3], [13.4, 4], [11, 4]]),
    ],
    recess: ellipsePair(1, -7.8, 0.6, 1), // the eyes
    lines: linePair([3.2, 1.2], [12.6, 1.2]),
    glow: each([-1, 1], (x) => nozzle(x, 7.6, 0.7, 1.6, -0.1)),
  },
}
