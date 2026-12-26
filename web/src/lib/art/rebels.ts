/** Hulls of the Rebel Alliance. How a drawing is made: ../art.ts. */
import {
  each, ellipse, ellipsePair, flotilla, line, linePair, nozzle, pair, pairCurve, sym, symCurve, type ShipArt,
} from './draw'

// The corvette's four nozzles and the frigate's three, as seen from above.
const CORVETTE_ENGINES = [-7.65, -2.55, 2.55, 7.65]
const FRIGATE_ENGINES = [-5.2, 0, 5.2]

/** One GR-75 transport, drawn around 0: see `gr-75`. */
const GR75: ShipArt = {
  hull: [
    symCurve([[0, -22], [4.4, -20.4], [7.4, -14], [8.6, -3], [8.2, 8], [6.4, 16], [3, 18.4]]),
    sym([[4.4, 15], [4.4, 20.4]]), // the engine block
  ].join(' '),
  raised: [
    symCurve([[0, -18.6], [3.6, -16.6], [5.8, -10], [6.6, -1], [5.8, 8], [3.6, 13.6]]), // the shell's crown
    sym([[1.4, -14], [1.4, 12]]), // its ridge
    sym([[1.6, 7], [2.8, 9], [2.8, 14], [1.8, 16.6]]), // the bridge pod, far aft
  ],
  recess: [
    sym([[1.5, 8], [2, 9.4]]), // the pod's windows
    pair([[2.6, -7], [3.2, -7], [3.2, 4], [2.6, 4]]), // the seams the cargo shows through
  ].join(' '),
  lines: [
    linePair([1.4, -11], [6, -11]),
    linePair([1.4, -1], [8.6, -1]),
    linePair([1.4, 6], [8.4, 6]),
  ].join(' '),
  glow: each([-2.4, 2.4], (x) => nozzle(x, 20.4, 1.5, 1.8, -0.4)),
}

export const REBEL_ART: Record<string, ShipArt> = {
  /**
   * CR90 corvette: a hammerhead bow with the cockpit across its front, a slim neck, a long body
   * with an escape pod on each flank and a sensor dish on top, and a broad block of engines.
   */
  cr90: {
    hull: [
      sym([
        [5.6, -40.5], [9, -38.4], [9, -34], [6.4, -31.6], [2.5, -30.4], [2.2, -21.6], [4.8, -18.4], [5.9, -12],
        [5.9, 3], [4.7, 7], [4, 12.4], [8.6, 14.8], [10.9, 18], [10.9, 31], [9.9, 32.8],
      ]),
      pair([[5.9, -9.4], [7.8, -8.2], [7.8, -1.6], [5.9, -0.4]]), // escape pods
      each(CORVETTE_ENGINES, (x) => nozzle(x, 32.8, 1.9, 6, 0.45)),
    ].join(' '),
    raised: [
      sym([[4.6, -39.1], [7, -37.4], [7, -34.8], [5, -33]]), // the head
      sym([[1.1, -33], [1.1, -20.4]]), // the neck's spine
      sym([[3, -17.6], [4, -11], [4, 2.4], [3, 6.4], [2.6, 12.6]]), // the upper deck
      sym([[8.8, 18.6], [8.8, 30.6]]), // the engine housing
      ellipse(0, -4.6, 2.5, 3), // the sensor dish
      each(CORVETTE_ENGINES, (x) => nozzle(x, 33.4, 1.1, 4.6, 0.3)),
    ],
    recess: [
      sym([[4.2, -39.9], [4.8, -39.1]]), // the cockpit windows
      ellipse(0, -4.6, 0.8, 1), // the dish's hub
      ellipse(0, -14, 1.1, 1.3), // the dorsal turret
      ellipse(0, 9, 1.1, 1.3), // the aft turret
    ].join(' '),
    lines: [
      line([-5.9, -12], [5.9, -12]),
      line([-5.9, 3], [5.9, 3]),
      line([-10.9, 24.6], [10.9, 24.6]),
      each([-5.1, 0, 5.1], (x) => line([x, 18.6], [x, 32.8])), // between the engines
      linePair([7, -36.1], [9, -36.1]),
    ].join(' '),
    glow: each(CORVETTE_ENGINES, (x) => nozzle(x, 38.8, 2.2, 2, -0.7)),
  },

  /**
   * Nebulon-B frigate: a long forward hull tapering to twin prongs at the bow, a thin spar, and
   * an engine block astern with a fin on each side.
   */
  'nebulon-b': {
    hull: [
      sym([
        [1.7, -39.4], [2.7, -36], [5.3, -31], [7.5, -24], [8.1, -14], [8.1, -6.6], [6.2, -3.2], [1.5, -1.4],
        [1.5, 16.2], [5.6, 17.8], [8.7, 21.4], [8.7, 32.6], [7.2, 35.2],
      ]),
      pair([[0.5, -42], [1.3, -42], [1.5, -39.4], [0.5, -39.4]]), // the bow prongs
      pair([[8.1, -13.4], [11.6, -11.6], [11.6, -8.4], [8.1, -7.2]]), // the forward hull's side blocks
      pair([[8.7, 23.6], [11.2, 25.8], [11.2, 30.6], [8.7, 31.8]]), // the engine block's fins
      each(FRIGATE_ENGINES, (x) => nozzle(x, 35.2, 1.9, 3.6, 0.4)),
    ].join(' '),
    raised: [
      sym([[1.1, -35], [3.7, -29], [5.5, -23], [5.9, -14], [5.9, -8], [4.7, -5.4]]), // the forward deck
      sym([[2.9, -21], [3.7, -11]]), // the bridge block
      sym([[6.5, 22], [6.5, 32.4]]), // the engine block's top
      sym([[2.5, 19.6], [2.5, 34]]), // its spine
      each(FRIGATE_ENGINES, (x) => nozzle(x, 35.6, 1.1, 2.6, 0.3)),
    ],
    recess: [
      sym([[2.4, -20.2], [2.5, -19.2]]), // the bridge windows
      ellipse(0, -28.6, 0.9, 1.1), // the forward turret
      ellipse(0, 27.2, 1, 1.2), // the engine block's turret
    ].join(' '),
    lines: [
      each([2, 5.5, 9, 12.5], (y) => line([-1.5, y], [1.5, y])), // the spar's ribs
      line([0, -35], [0, -21]),
      line([-8.1, -14], [8.1, -14]),
      line([-8.7, 27.2], [8.7, 27.2]),
      linePair([5.9, -8], [8.1, -6.6]),
    ].join(' '),
    glow: each(FRIGATE_ENGINES, (x) => nozzle(x, 38.8, 2.1, 2, -0.7)),
  },

  /**
   * Assault Frigate Mark II: a whale-backed hull, bulbous at the bow and slim aft, with a long
   * fin sweeping back from each flank and a round engine housing at the tail.
   */
  'assault-frigate': {
    hull: [
      symCurve([
        [0, -40], [5.6, -37.4], [9.2, -28], [9.4, -16], [7.4, -4], [5.4, 9], [5.8, 19], [7.4, 26], [5.8, 33.4], [0, 35.4],
      ]),
      pair([[5, -10], [9, -5], [18.6, 9], [19.4, 19], [17.8, 19], [13, 14], [4.4, 11]]), // the fins
      each([-3.4, 0, 3.4], (x) => nozzle(x, 33, 1.4, 4.4, 0.2)),
    ].join(' '),
    raised: [
      symCurve([[0, -36.4], [4, -34], [6.6, -27], [6.6, -16], [4.4, -3], [2.8, 9], [3.4, 20], [0, 24]]), // the back
      pair([[7.8, -4], [16.6, 10], [12.4, 9.6], [6, 5]]), // the fins' leading halves
      sym([[1, -25], [1.8, -18], [1.4, 10], [0.7, 18]]), // the dorsal fin, seen edge on
      symCurve([[0, 23], [3.6, 25], [4.4, 28], [3.2, 31.4], [0, 32.4]]), // the engine housing
    ],
    recess: [
      sym([[1.4, -33.6], [2.4, -31.6]]), // the bridge windows
      ellipsePair(7.6, -14, 0.8, 1), // the flank turrets
      ellipse(0, 27.6, 1.3, 1.6), // the aft turret
    ].join(' '),
    lines: [
      line([-9.2, -26], [9.2, -26]),
      line([-8.6, -11], [8.6, -11]),
      linePair([5.4, 0], [14, 14]),
      line([-5.2, 16], [5.2, 16]),
    ].join(' '),
    glow: each([-3.4, 0, 3.4], (x) => nozzle(x, 37.4, 1.6, 2.6, -0.5)),
  },

  /**
   * GR-75 transports (a flotilla): two plump clamshells, each a smooth rounded shell over its
   * cargo with a small bridge pod far aft.
   */
  'gr-75': flotilla(GR75, [[-10.4, -7], [10.4, 8]]),

  /**
   * Hammerhead corvette: a broad flat hammer of a bow on a short neck, a slender body widening
   * a little toward the stern, and three engines close together.
   */
  hammerhead: {
    hull: [
      sym([
        [9, -39.4], [12.6, -37], [13.4, -29], [11.6, -24.6], [4, -22.4], [3, -19], [3, -12], [5.4, -8], [6, 12],
        [7.6, 17], [7.6, 30], [6, 33],
      ]),
      pair([[7, 18], [10.4, 23], [10.4, 32], [7, 29]]), // the tail fins
      each([-4.2, 0, 4.2], (x) => nozzle(x, 32.6, 1.6, 4.6, 0.3)),
    ].join(' '),
    raised: [
      sym([[7.6, -36.6], [10.4, -34.6], [10.8, -29.4], [9, -26.8]]), // the hammer
      sym([[2, -31], [2, -8]]), // the neck's spine
      sym([[3.4, -5], [4, 12], [5.2, 18], [5.2, 29.6]]), // the upper deck
      sym([[1.6, 0], [2.4, 2], [2.4, 11], [1.6, 13]]), // the dorsal housing
    ],
    recess: [
      sym([[7.4, -38.4], [8.6, -37.2]]), // the bridge windows
      ellipse(0, -14, 0.9, 1.1), // the neck's turret
      ellipse(0, 21.6, 1.4, 1.7), // the aft turret
    ].join(' '),
    lines: [
      linePair([4.6, -36.6], [4.6, -26.8]),
      line([-5.4, -6], [5.4, -6]),
      line([-6, 14.6], [6, 14.6]),
      line([-7.6, 28], [7.6, 28]),
    ].join(' '),
    glow: each([-4.2, 0, 4.2], (x) => nozzle(x, 37.2, 1.8, 2.8, -0.5)),
  },

  /**
   * MC30c frigate: a slender Mon Calamari spindle, smooth from its rounded nose, with a long
   * engine pod held off each side of the stern on a curved fin.
   */
  mc30c: {
    hull: [
      symCurve([[0, -41], [2.6, -38.4], [4.4, -29], [5.4, -14], [6.4, 2], [6.6, 15], [5, 27], [2.6, 34], [0, 35]]),
      pairCurve([[4.6, 0], [9, 3], [13.6, 11], [13.6, 21], [9, 18], [4.6, 18]]), // the fins
      pairCurve([[14, 2], [16.2, 8], [16.6, 20], [15.6, 31], [13.4, 32], [12, 21], [12.2, 9]]), // the pods
      nozzle(0, 34, 1.8, 3, 0.3),
    ].join(' '),
    raised: [
      symCurve([[0, -37], [1.7, -34], [3, -24], [3.8, -8], [4.6, 5], [4.4, 16], [2.6, 27], [0, 30]]), // the back
      pairCurve([[14.1, 6], [15.2, 12], [15.2, 22], [14.2, 27], [13.2, 20], [13.2, 11]]), // the pods' tops
      symCurve([[0, -10], [1.8, -6], [2.5, 4], [1.9, 13], [0, 17]]), // the dorsal blister
    ],
    recess: [
      symCurve([[0, -8], [1, -6], [1, -3.4], [0, -2.4]]), // the bridge window
      ellipsePair(2.4, -16, 0.7, 0.9), // gun blisters
      ellipsePair(3.4, 10, 0.7, 0.9),
    ].join(' '),
    lines: [
      line([0, -36], [0, -10]),
      line([-4.8, -22], [4.8, -22]),
      line([-6.4, 20], [6.4, 20]),
      linePair([6.4, 6], [12.4, 14]),
    ].join(' '),
    glow: [nozzle(0, 37, 2, 2.8, -0.6), each([-14.4, 14.4], (x) => nozzle(x, 31.4, 1.3, 3, -0.4))].join(' '),
  },

  /**
   * MC75 cruiser: a long armoured Mon Calamari hull, its bow blunt and heavy, its flanks
   * stepping in plate by plate to a narrow stern with a tight cluster of engines.
   */
  mc75: {
    hull: [
      symCurve([[0, -41], [5, -39], [9, -32], [11.4, -21], [12.2, -10], [0, -6]]), // the bow
      sym([
        [9, -14], [13.6, -12], [14.2, 1], [12.2, 4], [12.2, 14], [9.8, 17], [9.8, 26], [7.6, 29], [7.6, 33], [6.6, 34.6],
      ]),
      each([-4.2, 0, 4.2], (x) => nozzle(x, 34, 1.7, 3.6, 0.3)),
    ].join(' '),
    raised: [
      symCurve([[0, -37], [3.4, -35.4], [6.6, -29], [8.4, -20], [8.6, -13], [0, -11]]), // the bow's crown
      sym([[8.6, -10], [11, -8], [11, 0], [8.6, 3]]), // the plates, front to rear
      sym([[7, 4.4], [9.2, 6.4], [9.2, 13], [7, 16]]),
      sym([[5.6, 17.4], [7, 19.4], [7, 25], [5.4, 32]]),
      symCurve([[0, -27], [2, -23], [2.6, -8], [2.6, 12], [1.6, 25], [0, 28]]), // the spine
    ],
    recess: [
      ellipsePair(9.4, -16, 0.9, 1.1), // gun blisters
      ellipsePair(11.6, -4, 0.9, 1.1),
      ellipsePair(10, 9.6, 0.9, 1.1),
      symCurve([[0, -20], [1.1, -18], [1.1, -14.6], [0, -13]]), // the bridge window
    ].join(' '),
    lines: [
      line([-10.2, -26], [10.2, -26]),
      linePair([8.6, -10], [13.6, -10]),
      linePair([8.6, 3], [12.2, 4]),
      linePair([7, 16], [9.8, 17]),
      line([-7.6, 29], [7.6, 29]),
    ].join(' '),
    glow: each([-4.2, 0, 4.2], (x) => nozzle(x, 37.6, 1.9, 3, -0.6)),
  },

  /**
   * MC80 cruiser of the Home One type: one long smooth whale of a hull, fullest amidships, its
   * sides lumpy with rounded blisters.
   */
  'mc80-home-one': {
    hull: [
      symCurve([
        [0, -41], [4.4, -39], [8.2, -31], [11, -17], [12.8, -1], [12.4, 14], [9.8, 27], [6.4, 34.6], [0, 36],
      ]),
      pairCurve([[9, -20], [12.4, -18], [13.6, -12], [12.6, -6], [9, -6]]), // the flank blisters
      pairCurve([[10, -1], [14.8, 1], [16.2, 8], [14.6, 15.4], [10, 17]]),
      pairCurve([[8, 19], [11.6, 20], [12.2, 25], [10, 30], [7, 30]]),
      each([-5.6, -1.9, 1.9, 5.6], (x) => nozzle(x, 34, 1.3, 3.4, 0.2)),
    ].join(' '),
    raised: [
      symCurve([[0, -36.6], [3, -34], [6, -26], [8.4, -12], [9.4, 2], [8.6, 15], [6, 26], [0, 31]]), // the back
      symCurve([[0, -26], [2.8, -22], [4.6, -10], [5, 4], [4, 16], [0, 22]]), // the upper back
      pairCurve([[11.4, 3], [13.8, 5], [14.2, 9], [12.6, 13.4], [11, 11]]), // the blisters' crowns
      symCurve([[0, -8], [1.8, -5], [2.4, 2], [1.6, 9], [0, 11]]), // the bridge blister
    ],
    recess: [
      symCurve([[0, -6], [1, -4.6], [1, -2], [0, -1]]), // the bridge window
      ellipsePair(7, -14, 0.8, 1), // gun blisters
      ellipsePair(7.2, 9, 1, 1.2),
      ellipsePair(11.6, -12, 0.8, 1), // the hangars in the flanks
      ellipsePair(10, 24.4, 0.8, 1),
    ].join(' '),
    lines: [
      line([0, -36], [0, -26]),
      line([-9.6, -21], [9.6, -21]),
      line([-12.8, 0], [12.8, 0]),
      line([-10.8, 22], [10.8, 22]),
    ].join(' '),
    glow: each([-5.6, -1.9, 1.9, 5.6], (x) => nozzle(x, 37.4, 1.4, 2.8, -0.4)),
  },

  /**
   * MC80 cruiser of the Liberty type: the winged one, a slim smooth body with a tapering nose and
   * a broad rounded wing sweeping back from each side, engines across the stern.
   */
  'mc80-liberty': {
    hull: [
      symCurve([[0, -41], [2.8, -38], [4.6, -28], [5.6, -14], [7, 0], [7.6, 16], [7, 28], [5, 34], [0, 35]]),
      pairCurve([[4, -8], [10, -3], [16.6, 8], [19.2, 20], [18, 28], [14.6, 25], [10, 20.6], [4, 20]]), // the wings
      each([-4.4, 0, 4.4], (x) => nozzle(x, 33, 1.7, 4.2, 0.3)),
    ].join(' '),
    raised: [
      symCurve([[0, -37], [1.8, -34], [3.2, -24], [4, -10], [5.2, 2], [5.4, 16], [4.6, 27], [0, 31]]), // the back
      pairCurve([[8, 0], [13.6, 8], [16.6, 18], [16.4, 23], [12, 18], [8, 15]]), // the wings' crowns
      symCurve([[0, -14], [1.9, -10], [2.8, 2], [2.8, 14], [1.8, 23], [0, 26]]), // the spine
    ],
    recess: [
      symCurve([[0, -11], [1, -9], [1, -6], [0, -4.6]]), // the bridge window
      ellipse(0, -26, 0.8, 1), // gun blisters
      ellipsePair(11, 9.6, 1, 1.2),
      ellipsePair(14.8, 17.6, 0.9, 1.1),
    ].join(' '),
    lines: [
      line([0, -36], [0, -14]),
      line([-5, -24], [5, -24]),
      linePair([7.2, 6], [15, 6]),
      linePair([7.6, 14], [18, 14]),
      line([-7, 28], [7, 28]),
    ].join(' '),
    glow: each([-4.4, 0, 4.4], (x) => nozzle(x, 37.2, 2, 3.2, -0.6)),
  },

  /**
   * Pelta-class frigate: a heavy blunt arrowhead of a bow, a narrow waist, and a square stern
   * between two long engine nacelles carried on struts.
   */
  pelta: {
    hull: [
      sym([[3.4, -39], [5, -37], [11.4, -17], [11.4, -9], [6, -4.6], [4.8, 0], [4.8, 8], [7, 11], [7, 31], [5.6, 33.4]]),
      pair([[6, 13], [12, 11], [12, 16], [6, 19]]), // the struts
      pair([[6, 24], [12, 23], [12, 27], [6, 28]]),
      pair([[12.4, 2], [15, 2], [16.4, 6], [16.4, 32], [15.4, 34.4], [12, 34.4], [11, 32], [11, 6]]), // the nacelles
      nozzle(0, 33, 2.8, 3.4, 0.4),
    ].join(' '),
    raised: [
      sym([[2.4, -34], [3.6, -32], [8, -17], [8, -11], [3.6, -7]]), // the bow's deck
      sym([[2.8, -12], [2.8, 30]]), // the spine
      pair([[12.8, 6], [14.8, 6], [14.8, 30], [12.8, 30]]), // the nacelles' tops
      sym([[4, 14], [5, 16], [5, 24], [4, 26]]), // the bridge block
    ],
    recess: [
      sym([[3, 15], [3.6, 16.4]]), // the bridge windows
      ellipse(0, -21, 1.3, 1.6), // the forward turret
      pair([[12.4, 3], [14.8, 3], [15.2, 4.4], [12, 4.4]]), // the intakes
    ].join(' '),
    lines: [
      line([0, -36], [0, -25]),
      linePair([8, -14], [11.4, -14]),
      line([-4.8, 4], [4.8, 4]),
      linePair([11, 18], [16.4, 18]),
      line([-7, 28.6], [7, 28.6]),
    ].join(' '),
    glow: [nozzle(0, 36.4, 3, 3, -0.7), each([-13.7, 13.7], (x) => nozzle(x, 34.4, 1.9, 3, -0.4))].join(' '),
  },

  /**
   * Starhawk-class battleship: a huge crescent of a bow, its horns swept back, on a long spine
   * that ends in a block of engines.
   */
  starhawk: {
    hull: [
      sym([
        [2.4, -39], [3.4, -40], [9, -37], [14.6, -30], [18.6, -19], [20.2, -6], [19.6, 6], [18, 13], [16.4, 6], [14, -4],
        [10.4, -11], [5.6, -15], [5.6, 14], [8.4, 18], [8.4, 33], [7, 35.6],
      ]),
      each([-5.2, 0, 5.2], (x) => nozzle(x, 35, 1.9, 3.2, 0.3)),
    ].join(' '),
    raised: [
      sym([[4, -35.4], [8, -33], [13, -26.6], [16.4, -17], [17.8, -4], [14.4, -9], [10.4, -15.4], [4, -19.4]]), // the crescent
      sym([[2.2, -30], [3.6, -26], [3.6, 32]]), // the spine
      sym([[6.2, 20], [6.2, 32]]), // the engine block's top
      sym([[1.8, -6], [4.6, -3], [4.6, 2], [1.8, 5]]), // the bridge
    ],
    recess: [
      sym([[1.6, -37.6], [1.6, -31.6]]), // the tractor beam's mouth
      sym([[3, -3.2], [3.2, -2.2]]), // the bridge windows
      ellipsePair(9.4, -24, 1.1, 1.3), // heavy turrets
      ellipsePair(14.4, -14.4, 1.1, 1.3),
      ellipse(0, 14, 1.4, 1.7),
    ].join(' '),
    lines: [
      linePair([5.6, -34.6], [5.6, -15]),
      linePair([11.6, -28.6], [9.4, -14]),
      linePair([16, -18], [13.6, -8]),
      line([-5.6, 9], [5.6, 9]),
      line([-8.4, 26], [8.4, 26]),
    ].join(' '),
    glow: each([-5.2, 0, 5.2], (x) => nozzle(x, 38.2, 2.1, 2.8, -0.6)),
  },

  /**
   * Providence-class ship, in Rebel and in Separatist hands: a very long lance of a hull,
   * tapering from the stern to a fine bow, tail fins, and a command pod standing far aft.
   */
  providence: {
    hull: [
      sym([
        [1, -41.4], [2, -39], [3.6, -26], [5.4, -22], [6.6, -4], [7.4, 10], [7.4, 31], [6.6, 35.4],
      ]),
      pair([[6.4, 17], [11.6, 28], [11.6, 35], [10, 35], [6.4, 30]]), // the tail fins
      each([-4.6, 0, 4.6], (x) => nozzle(x, 35, 1.8, 3.2, 0.3)),
    ].join(' '),
    raised: [
      sym([[0.7, -36], [2.2, -24], [3.8, -19], [4.8, -4], [5.4, 10], [5.4, 32]]), // the back
      sym([[0.8, -20], [2.2, -14], [2.8, 6], [2.8, 30]]), // the ridge
      sym([[1.2, 13], [1.2, 18], [3.8, 19.6], [3.8, 23], [1.2, 25]]), // the command pod on its mast
    ],
    recess: [
      sym([[2.6, 19.6], [2.8, 20.6]]), // the pod's windows
      pair([[5.2, -10], [5.8, -10], [6.4, 4], [5.8, 4]]), // the hangars along the flanks
      each([-13, -6, 1, 8], (y) => ellipse(0, y, 0.9, 1.1)), // the row of turrets
    ].join(' '),
    lines: [
      line([-4.8, -23], [4.8, -23]),
      line([-7, 6], [7, 6]),
      linePair([7.4, 22], [10.8, 31]),
      line([-7.4, 28], [7.4, 28]),
    ].join(' '),
    glow: each([-4.6, 0, 4.6], (x) => nozzle(x, 38.2, 2, 2.8, -0.6)),
  },
}
