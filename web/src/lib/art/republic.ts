/** Hulls of the Galactic Republic. How a drawing is made: ../art.ts. */
import { each, ellipse, ellipsePair, line, linePair, nozzle, path, sym, type ShipArt } from './draw'

/** The three engines of the Consular, across the stern. */
const CONSULAR_ENGINES = [-12.2, 0, 12.2]

export const REPUBLIC_ART: Record<string, ShipArt> = {
  /**
   * Acclamator-class assault ship: a short, very broad arrowhead with a blunt tip, its rear corners
   * swept back like wings past a cut-in stern, one ridge up the middle to a tower far aft.
   */
  acclamator: {
    hull: sym([
      [2.4, -39], [4, -37], [18.6, 14], [20.4, 22], [20.4, 33], [18.4, 34], [13.4, 27], [9.6, 27], [9.6, 35.6],
    ]),
    raised: [
      sym([[1.8, -30], [3.2, -27], [14, 13], [14.6, 20], [11, 24], [7.4, 24], [7.4, 33]]), // the upper hull
      sym([[1.4, -20], [2.6, -16], [5.4, 6], [5.4, 32]]), // the ridge
      sym([[2, 8], [2.8, 11], [2.8, 28]]), // the tower
      sym([[3.6, 17], [5.2, 18.6], [5.2, 22.4], [3.6, 24]]), // the bridge on top of it
    ],
    recess: [
      sym([[3.4, 17.8], [4.2, 18.8]]), // the bridge windows
      ellipsePair(6.6, -3, 1, 1.2), // the turrets, two rows of them
      ellipsePair(8.6, 5, 1, 1.2),
      ellipsePair(10.6, 13, 1, 1.2),
    ].join(' '),
    lines: [
      line([0, -36], [0, -20]),
      linePair([3.4, -34], [17, 15], [18.6, 23], [18.6, 31]), // the trench inside each edge
      linePair([4.2, -4], [9.2, -4]),
      linePair([14.6, 20], [18.4, 20]),
      line([-9.6, 30.6], [9.6, 30.6]),
    ].join(' '),
    glow: [
      each([-6.4, -2.2, 2.2, 6.4], (x) => nozzle(x, 35.6, 1.7, 3.2, -0.4)),
      each([-11.6, 11.6], (x) => nozzle(x, 27, 1.1, 2.2, -0.3)),
    ].join(' '),
  },

  /**
   * Consular-class cruiser: a rounded head on a slim tube of a hull, a collar with a sensor dish
   * halfway along, and a wide crosspiece astern that holds three fat round engines abreast.
   */
  consular: {
    hull: [
      sym([[4, -40], [7.4, -38], [9, -34.4], [9, -30], [7.4, -27], [5, -24.4], [5, 14], [4, 16]]), // the head and the tube
      sym([[5, -9], [7.4, -6], [7.4, 3], [5, 6]]), // the collar
      sym([[4, 9], [15.6, 13], [15.6, 21], [4, 24]]), // the crosspiece
      each(CONSULAR_ENGINES, (x) => path([ // the engines
        [x - 3.4, 10], [x + 3.4, 10], [x + 4.8, 13], [x + 4.8, 31], [x + 3.6, 36], [x - 3.6, 36], [x - 4.8, 31], [x - 4.8, 13],
      ])),
    ].join(' '),
    raised: [
      sym([[3.2, -38], [5.8, -36.4], [7, -34], [7, -30.6], [5, -28]]), // the head's top
      sym([[2.8, -26], [2.8, 10]]), // the back
      each(CONSULAR_ENGINES, (x) => ellipse(x, 21, 3, 9.6)), // the engines' round tops
      ellipse(0, -1.6, 3.2, 3.8), // the dish
    ],
    recess: [
      sym([[4.4, -36.6], [5.6, -35.2], [5.2, -34.6]]), // the cockpit windows
      ellipse(0, -1.6, 1.1, 1.3), // the dish's middle
      ellipse(0, -18, 0.9, 1.1), // the dorsal turret
    ].join(' '),
    lines: [
      line([-5, -23], [5, -23]),
      line([-5, -12], [5, -12]),
      line([-5, 8], [5, 8]),
      each(CONSULAR_ENGINES, (x) => line([x - 4.8, 31], [x + 4.8, 31])),
      linePair([5, 14], [7.2, 14]),
    ].join(' '),
    glow: each(CONSULAR_ENGINES, (x) => nozzle(x, 36, 3.2, 3.6, -0.7)),
  },
}
