/** Hulls of the Separatist Alliance. How a drawing is made: ../art.ts. */
import { each, ellipse, ellipsePair, line, linePair, nozzle, pair, pairCurve, sym, symCurve, type ShipArt } from './draw'

export const SEPARATIST_ART: Record<string, ShipArt> = {
  /**
   * Munificent-class star frigate: a long flat prow split by a slot, with a heavy cannon along each
   * side, a waist of bare ribs, and a stern with fins swept out from it.
   */
  munificent: {
    hull: [
      sym([
        [1, -35], [1.6, -41], [4.4, -40], [7.6, -28], [9.4, -12], [9.4, -5], [5, 4], [3.6, 7], [3.6, 15],
        [6.4, 19], [7.2, 24], [7.2, 32], [5.6, 36],
      ]),
      pair([[9.8, -27], [11, -27], [11.4, -14], [12.4, -12], [12.4, -3], [10.6, -1], [7, -2], [7, -12], [9.6, -14]]), // the heavy cannons
      pair([[3, 6], [6.2, 7], [6.2, 8.4], [3, 9]]), // the ribs
      pair([[3, 11], [6.2, 12], [6.2, 13.4], [3, 14]]),
      pair([[6, 19], [16.4, 28], [17.4, 37], [15.6, 37], [12.6, 32], [6, 30]]), // the fins
    ].join(' '),
    raised: [
      pair([[2, -37], [3.4, -37], [6.2, -25], [7.4, -11], [7, -6], [3, 1], [2, 1]]), // the prow's two decks
      sym([[1.4, -24], [2.6, -18], [2.6, 32]]), // the spine
      sym([[3.4, 19], [5.4, 22], [5.4, 32]]), // the stern's top
      sym([[1.4, 21], [3.6, 23], [3.6, 26.4], [1.4, 28]]), // the bridge
    ],
    recess: [
      sym([[2.4, 23], [2.8, 24]]), // the bridge windows
      each([-17, -8, 1, 10], (y) => ellipse(0, y, 0.9, 1.1)), // the dorsal turrets
    ].join(' '),
    lines: [
      linePair([1.8, -28], [7.6, -28]),
      linePair([2.6, -11], [9.4, -11]),
      linePair([7.2, 23], [15.6, 31.4]),
      line([-7.2, 31], [7.2, 31]),
    ].join(' '),
    glow: each([-3.4, 0, 3.4], (x) => nozzle(x, 36, 1.5, 3.4, -0.4)),
  },

  /**
   * Hardcell-class transport: a smooth egg of a hull standing ahead of a ring of long rocket
   * engines, held out from its narrow tail on struts.
   */
  hardcell: {
    hull: [
      symCurve([[0, -40], [5.6, -34], [9.8, -22], [10.8, -9], [8.4, 3], [5.2, 12], [4.6, 22], [3.6, 30]]),
      pair([[4, 8], [13, 12], [13, 16], [4, 14]]), // the struts
      pair([[4, 23], [13, 23], [13, 26], [4, 27]]),
      pairCurve([[14.6, 4], [18, 9], [18.4, 20], [17.4, 33], [11.8, 33], [10.8, 20], [11.2, 9]]), // the outer engines
      pairCurve([[6, 10], [8.6, 14], [9, 24], [8, 35.4], [3.6, 35.4], [3, 24], [3.4, 14]]), // the inner engines
    ].join(' '),
    raised: [
      symCurve([[0, -36], [4, -31], [7.2, -21], [8, -9.6], [6, 1], [3, 8]]), // the egg's shoulder
      symCurve([[0, -29], [2.8, -24], [4.4, -16], [4.2, -8], [2, -2]]), // and its crown
      `${ellipsePair(14.6, 19, 2.2, 11)} ${ellipsePair(6, 24, 1.7, 8.6)}`, // the engines' round tops
    ],
    recess: [
      sym([[2.2, -33.4], [3, -31.6]]), // the bridge windows
      ellipse(0, -14, 1.2, 1.4), // the dorsal turret
    ].join(' '),
    lines: [
      line([-10.2, -20], [10.2, -20]),
      line([-10.2, -4], [10.2, -4]),
      linePair([11, 28], [18, 28]),
      linePair([3.4, 31], [8.4, 31]),
    ].join(' '),
    glow: [
      each([-14.6, 14.6], (x) => nozzle(x, 33.6, 2.5, 3.8, -0.6)),
      each([-5.8, 5.8], (x) => nozzle(x, 36, 1.9, 3.4, -0.5)),
    ].join(' '),
  },

  /**
   * Recusant-class light destroyer: all bones. A long beaked prow around a heavy cannon, a thin
   * spine with ribs standing out of it, and a stern of engines between swept vanes.
   */
  recusant: {
    hull: [
      sym([
        [1, -41.6], [1.6, -36], [2.8, -34], [5.8, -17], [5.8, -12.6], [2.4, -9], [2.2, 12], [5, 17], [6.4, 22],
        [6.4, 32], [5, 36],
      ]),
      pair([[2, -7], [6.8, -4], [6.8, -2.4], [2, -3.4]]), // the ribs
      pair([[2, 0], [6.8, 3], [6.8, 4.6], [2, 3.6]]),
      pair([[2, 7], [6.8, 10], [6.8, 11.6], [2, 10.6]]),
      pair([[6.2, -5], [7.6, -4], [7.6, 13], [6.2, 20], [5.2, 20], [6.2, 12]]), // the side rails the ribs hold
      pair([[5.4, 18], [12.4, 25], [14.4, 37.6], [12.8, 37.6], [9.6, 31], [5.4, 30]]), // the vanes
    ].join(' '),
    raised: [
      sym([[0.9, -34], [1.8, -32], [4.2, -17], [4.2, -13.4], [1.4, -10.4]]), // the prow's top
      sym([[1.1, -24], [1.1, 18]]), // the spine
      sym([[2.6, 17], [4.4, 21], [4.4, 32]]), // the stern's top
      sym([[1.2, 20], [2.8, 22], [2.8, 26], [1.2, 28]]), // the bridge
    ],
    recess: [
      sym([[1.8, 22], [2.2, 23]]), // the bridge windows
      sym([[0.4, -39], [0.5, -34]]), // the prow cannon's bore
      each([-12, 13], (y) => ellipse(0, y, 0.7, 0.8)), // the turrets
    ].join(' '),
    lines: [
      linePair([1.1, -22], [4.9, -22]),
      linePair([6.4, 23], [11.6, 28]),
      line([-6.4, 30.6], [6.4, 30.6]),
    ].join(' '),
    glow: each([-3.2, 0, 3.2], (x) => nozzle(x, 36, 1.4, 3.6, -0.4)),
  },
}
