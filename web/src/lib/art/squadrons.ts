/** The squadrons, by the start of the squadron's id. How a drawing is made: ../art.ts. */
import { each, ellipse, linePair, pair, path, sym, type ShipArt } from './draw'

export const SQUADRON_ART: Record<string, ShipArt> = {
  /** TIE fighter: a ball cockpit between two flat panels seen edge on, joined by short pylons. */
  'tie-fighter': {
    hull: [
      pair([[12.6, -13.5], [15.6, -13.5], [15.6, 13.5], [12.6, 13.5]]), // the panels
      pair([[4.6, -2.1], [12.6, -3.8], [12.6, 3.8], [4.6, 2.1]]), // the pylons
      ellipse(0, 0, 5.8, 5.8),
    ].join(' '),
    raised: [ellipse(0, 0, 4.2, 4.2), pair([[15.6, -3.4], [16.6, -2.6], [16.6, 2.6], [15.6, 3.4]])],
    recess: [
      path([[-2.9, -4.3], [-1.9, -5.4], [1.9, -5.4], [2.9, -4.3], [2.3, -3.4], [-2.3, -3.4]]), // the viewport
      ellipse(0, 0.9, 1.5, 1.5), // the hatch
    ].join(' '),
    lines: each([-7, 0, 7], (y) => linePair([12.6, y], [15.6, y])), // the panels' ribs
    glow: pair([[0.6, 5.4], [1.9, 5.1], [1.9, 6.5], [0.6, 6.8]]),
  },

  /** X-wing: a long nose, a wing each side split in two, four engines at the roots, a cannon at each tip. */
  'x-wing': {
    hull: [
      sym([[0.7, -18.4], [2.2, -6], [2.9, 2], [2.9, 12], [1.9, 13.6]]), // the fuselage
      pair([[2.9, 3.4], [16.2, 6.2], [16.2, 10.6], [2.9, 11.6]]), // the wings
      pair([[3.6, 0.4], [6.9, 0.4], [6.9, 12.6], [3.6, 12.6]]), // the engines
      pair([[15.8, -11.6], [16.8, -11.6], [17, 4], [17.5, 5], [17.5, 11.4], [15.5, 11.4], [15.5, 5], [15.9, 4]]), // the cannons
    ].join(' '),
    raised: [
      sym([[0.4, -17.4], [1.3, -6]]), // the nose's top
      sym([[1.9, 2.6], [1.9, 12]]), // the rear deck
      pair([[4.1, 0.9], [6.4, 0.9], [6.4, 4.4], [4.1, 4.4]]), // the intakes
    ],
    recess: [
      sym([[1.4, -5.4], [1.8, 0.6]]), // the canopy
      ellipse(0, 3.6, 1, 1), // the astromech
    ].join(' '),
    lines: linePair([6.9, 7.2], [15.5, 8.6]), // where the wing splits in two
    glow: pair([[3.9, 12.6], [6.6, 12.6], [6.2, 14.6], [4.3, 14.6]]),
  },
}
