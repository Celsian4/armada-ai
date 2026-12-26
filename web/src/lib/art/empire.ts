/** Hulls of the Galactic Empire. How a drawing is made: ../art.ts. */
import {
  each, ellipse, ellipsePair, flotilla, line, linePair, nozzle, pair, sym, type P, type ShipArt,
} from './draw'

/** One Gozanti cruiser, drawn around 0: see `gozanti`. */
const GOZANTI: ShipArt = {
  hull: [
    sym([[3, -21], [4.6, -18.4], [5, -11], [6.6, -7], [6.6, 13], [5.4, 17.4]]),
    pair([[6.6, -2], [9, 1.4], [9, 14], [8.2, 16], [6, 16], [6, -2]]), // the outboard engines
  ].join(' '),
  raised: [
    sym([[2, -19.4], [3.2, -17.4], [3.4, -11]]), // the bow
    sym([[3.8, -9], [5, -6.4], [5, 12], [3.8, 15.4]]), // the back
    sym([[1.7, -4], [2.3, -2.4], [2.3, 6]]), // the bridge on top of it
  ],
  recess: [
    sym([[2.2, -18.2], [2.6, -16.8]]), // the bow windows
    sym([[1.5, -3], [1.7, -2]]), // the bridge windows
    ellipse(0, 9.6, 1, 1.2), // the dorsal turret
  ].join(' '),
  lines: [
    line([-6.6, 3], [6.6, 3]),
    linePair([6.6, -1], [6.6, 14]),
    line([0, -11], [0, -4]),
  ].join(' '),
  glow: [
    each([-2.6, 2.6], (x) => nozzle(x, 17.4, 1.9, 2.6, -0.5)),
    each([-7.5, 7.5], (x) => nozzle(x, 16, 1.1, 1.8, -0.3)),
  ].join(' '),
}

/** The Interdictor's gravity well projectors: two abreast ahead of the tower, two beside it. */
const GRAVITY_WELLS: P[] = [[6.2, -3.4], [12.6, 17]]

export const EMPIRE_ART: Record<string, ShipArt> = {
  /**
   * Victory-class Star Destroyer: a broad dagger with a blunt tip, a swept fin on each flank,
   * terraces stepping up to a tower with a wide bridge across it, and a bank of engines astern.
   */
  victory: {
    hull: sym([
      [0, -40.5], [1.1, -39.6], [14.6, 14], [20.2, 19.4], [20.4, 25.2], [17.7, 26.6], [18.6, 30], [16, 35.4],
      [9, 35.4], [8.2, 37.6],
    ]),
    raised: [
      sym([[0, -18], [6.4, 4], [11, 20], [11, 31.6]]), // the lower terrace
      sym([[0, -4], [4.2, 10], [7.4, 21], [7.4, 30]]), // the upper terrace
      sym([[2.6, 16], [3.6, 28.4]]), // the tower
      sym([[10, 22], [11.6, 23.9], [10, 25.8]]), // the bridge, wider than the tower
      `${ellipse(-8.4, 23.9, 1.25, 1.55)} ${ellipse(8.4, 23.9, 1.25, 1.55)}`, // sensor domes
    ],
    recess: [
      sym([[6.4, 22.5], [6.4, 23.3]]), // the bridge windows
      sym([[6.6, 35.4], [6.2, 36.6]]), // the engine well
    ].join(' '),
    lines: [
      line([0, -37.5], [0, -18]), // the spine
      linePair([0.9, -34], [3.9, -22.4], [16.2, 28.6]), // the trench inside each edge
      linePair([15.4, 16.4], [19.2, 20], [19.3, 24.4]), // the fins
      line([-16.9, 33.2], [16.9, 33.2]),
      linePair([2.1, -12.6], [4.5, -2.4]),
      linePair([7.4, 26], [11, 26]),
      linePair([11, 28.6], [16.2, 28.6]),
    ].join(' '),
    glow: [
      nozzle(0, 37.6, 2.1, 3.4, -0.5),
      each([-4.9, 4.9], (x) => nozzle(x, 37.6, 1.9, 2.6, -0.5)),
      each([-12.4, 12.4], (x) => nozzle(x, 35.4, 1.7, 1.8, -0.4)),
    ].join(' '),
  },

  /**
   * Imperial-class Star Destroyer: a long sharp dagger, straight-edged from the tip to the broad
   * stern, with a small notch in each edge, terraces aft, a wide-topped tower and three great engines.
   */
  imperial: {
    hull: sym([
      [0, -41.6], [0.7, -40.4], [11.1, -2.6], [10.5, -1.4], [11.3, 1.4], [12.2, 1.4], [20.4, 31], [20.4, 32.6],
      [11.4, 35.6], [10.8, 37],
    ]),
    raised: [
      sym([[1.2, -8], [6.6, 8], [12.4, 25.6], [12.4, 31.4]]), // the lower terrace
      sym([[1, 1], [4.8, 11], [8.6, 23.4], [8.6, 30.4]]), // the middle terrace
      sym([[2.6, 12], [4.6, 20], [4.6, 29.6]]), // the upper terrace
      sym([[2, 21], [2.6, 23], [7.2, 24], [7.2, 27], [2.6, 28]]), // the tower and the bridge across it
      ellipsePair(4.9, 25.6, 1.1, 1.35), // the sensor domes
    ],
    recess: [
      sym([[3.4, 23.7], [3.4, 24.5]]), // the bridge windows
      sym([[9.4, 35.8], [9.4, 37]]), // the engine well
    ].join(' '),
    lines: [
      line([0, -39], [0, -8]), // the spine
      linePair([0.8, -35.4], [18, 29.6]), // the trench inside each edge
      line([-18, 31.4], [18, 31.4]),
      linePair([3.4, -20], [6.6, -9.6], [6.6, 8]),
      linePair([10.2, 18.8], [14.6, 18.8]),
    ].join(' '),
    glow: [
      each([-6.2, 0, 6.2], (x) => nozzle(x, 37, 2.3, 3.6, -0.6)),
      each([-13.4, 13.4], (x) => nozzle(x, 35, 1.2, 2, -0.3)),
    ].join(' '),
  },

  /**
   * Arquitens-class light cruiser: a slim dagger whose bow is split into two long prongs, a bridge
   * on a raised neck amidships, turrets down each flank, and stub wings beside the engines.
   */
  arquitens: {
    hull: [
      sym([[1.3, -17], [1.9, -39], [3.6, -37.6], [9.6, 6], [9.6, 12], [7, 15], [7, 33], [5.8, 35]]),
      pair([[6.6, 15], [14.8, 21], [16, 25], [16, 32], [13.6, 32], [12.4, 28], [6.6, 27.4]]), // the stub wings
      each([-3.6, 0, 3.6], (x) => nozzle(x, 34.6, 1.4, 3.4, 0.2)),
    ].join(' '),
    raised: [
      pair([[2.2, -34], [2.9, -32], [7.4, 4], [2.2, 4]]), // the prongs' decks
      sym([[2.6, -7], [4.6, -2], [4.6, 31.6]]), // the back
      sym([[1.8, 2], [2.6, 5], [2.6, 20]]), // the neck
      sym([[3.4, 7], [4, 8.4], [4, 11.4], [2.8, 13]]), // the bridge
    ],
    recess: [
      sym([[3, 7.6], [3.3, 8.6]]), // the bridge windows
      ellipsePair(4.7, -9, 0.9, 1.1), // the turrets
      ellipsePair(6.4, 1, 0.9, 1.1),
      ellipse(0, 25, 1.2, 1.4),
    ].join(' '),
    lines: [
      linePair([2.1, -20], [5.2, -20]),
      linePair([4.6, 8], [9.6, 8]),
      linePair([7, 21.4], [16, 26]),
      line([-7, 31.6], [7, 31.6]),
    ].join(' '),
    glow: each([-3.6, 0, 3.6], (x) => nozzle(x, 38, 1.5, 2.4, -0.4)),
  },

  /**
   * Gladiator-class Star Destroyer: a stubby dagger cut off square at the bow, a deep step in each
   * flank ahead of the torpedo bays, a low tower, and a heavy engine block standing out astern.
   */
  gladiator: {
    hull: sym([
      [3.6, -38], [4.8, -36.4], [13, -2], [13, 3], [11, 4.6], [11, 8.4], [18, 12], [18.6, 21], [15.4, 25], [10.6, 26],
      [10.6, 36.4],
    ]),
    raised: [
      sym([[2, -24], [4.4, -20], [8.6, 0], [8.6, 24]]), // the lower terrace
      pair([[12.2, 11.6], [16, 13.6], [16.4, 20], [12.2, 22]]), // the torpedo bays' roofs
      sym([[2, -6], [5.6, 6], [5.6, 33.4]]), // the upper terrace
      sym([[2, 11], [2.4, 13], [7, 14], [7, 17.6], [2.4, 18.8]]), // the tower and the bridge across it
    ],
    recess: [
      sym([[3.6, 13.6], [3.6, 14.6]]), // the bridge windows
      sym([[3, -36.4], [3.4, -35.2]]), // the bow launchers
      ellipse(0, -14, 1.2, 1.4), // the forward turret
      ellipse(0, 26.4, 1.4, 1.7), // the aft dome
    ].join(' '),
    lines: [
      line([0, -34], [0, -24]),
      linePair([3.8, -32], [11.2, -2]),
      linePair([8.6, 8.4], [11, 8.4]),
      line([-10.6, 30], [10.6, 30]),
    ].join(' '),
    glow: each([-7, 0, 7], (x) => nozzle(x, 36.4, 2.4, 3.6, -0.5)),
  },

  /**
   * Gozanti cruisers (a flotilla): two stubby armed freighters, each a boxy hull behind a narrow
   * bow, with an engine slung on each side.
   */
  gozanti: flotilla(GOZANTI, [[10.4, -7], [-10.4, 8]]),

  /**
   * Interdictor-class Star Destroyer: a dagger that carries four great round domes, the gravity
   * well projectors, two ahead of the tower and two near the stern
   * corners, each swelling out past the edge.
   */
  interdictor: {
    hull: [
      sym([[0.8, -40.6], [2, -39], [16.8, 22], [18.6, 25], [18.6, 31], [10, 34], [9.4, 36.6]]),
      GRAVITY_WELLS.map(([x, y]) => ellipsePair(x, y, 5.8, 7)).join(' '), // the domes' housings
    ].join(' '),
    raised: [
      sym([[1.2, -26], [4.4, -14], [6.6, 4], [6.6, 31]]), // the terrace
      ...[4.8, 3.4, 1.9].map((r) => GRAVITY_WELLS.map(([x, y]) => ellipsePair(x, y, r, 1.2 * r)).join(' ')), // the domes
      sym([[2, 15], [2.4, 21], [5.4, 22.4], [5.4, 26], [2.4, 27.4]]), // the tower and the bridge across it
    ],
    recess: sym([[3.6, 22.2], [3.6, 23.2]]), // the bridge windows
    lines: [
      line([0, -37], [0, -20]),
      linePair([1.6, -34], [5.8, -15]),
      line([-16.6, 29.4], [16.6, 29.4]),
    ].join(' '),
    glow: [
      each([-5, 0, 5], (x) => nozzle(x, 36.6, 1.9, 3.2, -0.5)),
      each([-12.6, 12.6], (x) => nozzle(x, 33, 1.3, 2, -0.3)),
    ].join(' '),
  },

  /**
   * Quasar Fire-class carrier: a flat, broad-shouldered hull, the hangar mouth open across
   * its wide blunt bow, a pinched waist, and a small tower between two engine blocks.
   */
  'quasar-fire': {
    hull: [
      sym([
        [7, -38.4], [9, -36.4], [18.4, 2], [18.4, 10], [12, 15.6], [10.6, 19], [10.6, 23], [5, 26], [5, 32],
      ]),
      pair([[4, 15], [13, 15], [15, 20], [15, 34], [13.8, 36], [6.4, 36], [5.4, 34], [4, 30]]), // the engine blocks
    ].join(' '),
    raised: [
      sym([[6, -28], [7.6, -26], [14.6, 3], [14.6, 8.6], [8, 13]]), // the flight deck
      pair([[8, 21], [12.4, 21], [12.4, 33], [8, 33]]), // the engine blocks' tops
      sym([[2.2, -6], [3.8, -2], [3.8, 26]]), // the spine
      sym([[1.8, 10], [5.4, 13], [5.4, 16.4], [1.8, 18]]), // the tower's bridge
    ],
    recess: [
      sym([[5.6, -36.6], [6.2, -34.8], [6.2, -31.6]]), // the hangar mouth
      sym([[2.2, -20], [2.2, -11]]), // the lift well
      sym([[3.4, 12.6], [3.8, 13.6]]), // the bridge windows
      ellipsePair(9.4, 1, 1, 1.2), // turrets
    ].join(' '),
    lines: [
      linePair([5, -26], [5, -6]),
      linePair([7.6, -14], [13.8, -14]),
      linePair([3.8, 4], [18.4, 4]),
      line([-5, 26], [5, 26]),
    ].join(' '),
    glow: each([-10.4, 10.4], (x) => nozzle(x, 36, 2.8, 3.6, -0.7)),
  },

  /**
   * Raider-class corvette: a narrow dagger of a hull slung between two tall angular panels, like
   * a TIE's, that rake forward on either side of the stern.
   */
  raider: {
    hull: [
      sym([[0.8, -41], [2, -39], [6.4, 0], [7.4, 14], [7.4, 29], [5.4, 33]]),
      pair([[6.4, 9], [13, 5], [13, 10], [6.4, 15]]), // the forward pylons
      pair([[6.4, 21], [13, 20], [13, 25], [6.4, 27]]), // the aft pylons
      pair([[13.4, -14], [14.8, -13], [16.6, 2], [16.6, 28], [14.8, 37], [13.4, 37], [12, 29], [12, 2]]), // the panels
      each([-3, 3], (x) => nozzle(x, 33, 1.9, 3.6, 0.3)),
    ].join(' '),
    raised: [
      sym([[0.7, -34], [3.6, -2], [4.8, 14], [4.8, 28]]), // the deck
      pair([[13.4, -7], [15, 3], [15, 27], [13.8, 33]]), // the panels' outer faces
      sym([[1.4, -2], [2.8, 4], [2.8, 22]]), // the superstructure
      sym([[2.6, 9], [3.8, 11], [3.8, 14.4], [2.6, 16]]), // the bridge
    ],
    recess: [
      sym([[2.5, 9.8], [2.9, 10.8]]), // the bridge windows
      ellipse(0, -14, 0.9, 1.1), // the turrets
      ellipse(0, -7, 1, 1.2),
      ellipse(0, 25, 1.1, 1.3),
    ].join(' '),
    lines: [
      line([0, -37], [0, -18]),
      each([-4, 3, 10, 17, 24], (y) => linePair([12.4, y], [16.4, y])), // the panels' ribs
      line([-7.4, 28.6], [7.4, 28.6]),
    ].join(' '),
    glow: each([-3, 3], (x) => nozzle(x, 36.6, 2, 2.8, -0.6)),
  },

  /**
   * Venator-class Star Destroyer: a slimmer dagger with a blunt tip, flaring to wide shoulders
   * and stepping in again astern, the long flight deck doors down its middle and two towers abreast.
   */
  venator: {
    hull: sym([
      [1.8, -41], [2.8, -39.4], [16, 11], [17.6, 13.4], [17.6, 21], [12.4, 27], [9.6, 28.4],
      [9.6, 36],
    ]),
    raised: [
      sym([[1.8, -33], [2.8, -31], [6, -14], [11, 8], [11, 22], [7.4, 27]]), // the terrace
      pair([[1, -28], [1.8, -28], [2.2, 6], [1, 6]]), // the flight deck doors
      sym([[4, 7], [6.4, 12], [6.4, 32]]), // the superstructure
      pair([[2.2, 14], [4.4, 14], [4.4, 24], [2.2, 24]]), // the two towers
      pair([[1.4, 16], [5.8, 16], [5.8, 19.4], [1.4, 19.4]]), // and the bridge on each
    ],
    recess: [
      sym([[0.45, -28.6], [0.45, 6]]), // the gap between the doors
      pair([[2, 16.4], [5.2, 16.4], [5.2, 17.3], [2, 17.3]]), // the bridge windows
      each([-6, 0, 6, 12], (y) => ellipsePair(8.2, y + 5, 0.9, 1.1)), // the heavy turrets
    ].join(' '),
    lines: [
      linePair([2.4, -36], [15, 12.4]),
      linePair([11, 17], [17.6, 17]),
      linePair([2.2, -12], [9.8, -12]),
      line([-9.6, 31.4], [9.6, 31.4]),
    ].join(' '),
    glow: [
      each([-3.4, 3.4], (x) => nozzle(x, 36, 2.6, 4.2, -0.6)),
      each([-8, 8], (x) => nozzle(x, 36, 1.3, 2.6, -0.3)),
    ].join(' '),
  },
}
