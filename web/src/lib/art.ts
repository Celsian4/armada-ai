/**
 * Ship and squadron silhouettes: original top-down drawings, one per hull, as SVG path data.
 * Drawing only: no number of the game is in here (stats come from the catalog).
 *
 * Coordinates. A ship is drawn in a box of ±21 × ±42 units with its front toward −y; the box is
 * laid over the card's base (so one unit across is a little longer than one unit along: round
 * things are drawn as ellipses to come out round). A squadron is drawn in a circle of radius 19,
 * front toward −y, laid over its round base.
 *
 * Layers, from the bottom: `hull` (the outline, in the side's colour), `raised` (decks and
 * superstructure, each one lighter than what it lies on), `recess` (windows and wells, dark),
 * `lines` (thin panel lines) and `glow` (engine exhausts).
 *
 * Several cards share a hull (a CR90 A and a CR90 B are the same ship), so art is keyed by hull
 * and `HULL_OF_CARD` finds a card's hull from the start of its id. A card with no art is drawn
 * as its base outline and name.
 */

export interface ShipArt {
  hull: string
  raised: string[]
  recess: string
  lines: string
  glow: string
}

/** The box a drawing is made in, to be laid over the base. */
export const ART_BOX = {
  ship: { halfWidth: 21, halfLength: 42 },
  squadron: { radius: 19 },
} as const

type P = [number, number]

const path = (points: P[], closed = true): string =>
  points.map(([x, y], i) => `${i ? 'L' : 'M'}${x} ${y}`).join(' ') + (closed ? ' Z' : '')

/** A closed outline from its right-hand side, front to rear: the left side is its mirror image. */
const sym = (right: P[]): string => path([...right, ...[...right].reverse().map(([x, y]): P => [-x, y])])

/** A shape on the right and its mirror image on the left. */
const pair = (points: P[], closed = true): string =>
  `${path(points, closed)} ${path(points.map(([x, y]): P => [-x, y]), closed)}`

const line = (...points: P[]): string => path(points, false)
const linePair = (...points: P[]): string => pair(points, false)

const ellipse = (cx: number, cy: number, rx: number, ry: number): string =>
  `M${cx - rx} ${cy} a${rx} ${ry} 0 1 0 ${2 * rx} 0 a${rx} ${ry} 0 1 0 ${-2 * rx} 0 Z`

/** An engine nozzle (widening rearward) from y to y + length, centred on cx. */
const nozzle = (cx: number, y: number, half: number, length: number, flare: number): string =>
  path([[cx - half, y], [cx + half, y], [cx + half + flare, y + length], [cx - half - flare, y + length]])

const each = (xs: number[], draw: (x: number) => string): string => xs.map(draw).join(' ')

// The corvette's four nozzles and the frigate's three, as seen from above.
const CORVETTE_ENGINES = [-7.65, -2.55, 2.55, 7.65]
const FRIGATE_ENGINES = [-5.2, 0, 5.2]

const ART: Record<string, ShipArt> = {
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

/**
 * For a ship nobody has drawn yet, on the table: an arrowhead in the ship's box that shows which
 * end of the bare base is the front.
 */
export const BOW_MARK: string = line([-12, -14], [0, -34], [12, -14])

/** Which hull a card is: the start of its id (as the rules data names cards) to a key of the art. */
const HULL_OF_CARD: [prefix: string, hull: string][] = [
  ['victory-', 'victory'],
  ['cr90-', 'cr90'],
  ['nebulon-b-', 'nebulon-b'],
  ['tie-fighter', 'tie-fighter'],
  ['x-wing', 'x-wing'],
]

/** Every hull that has art, for a sheet of all of them. */
export const HULLS: readonly string[] = Object.keys(ART)

export function artOfHull(hull: string): ShipArt | null {
  return ART[hull] ?? null
}

/** The drawing for a card, or null when nobody has drawn its hull yet. */
export function artFor(card: { id: string }): ShipArt | null {
  const hull = HULL_OF_CARD.find(([prefix]) => card.id.startsWith(prefix))?.[1]
  return hull ? artOfHull(hull) : null
}
