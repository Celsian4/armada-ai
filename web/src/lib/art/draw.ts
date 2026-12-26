/**
 * What the drawings are made with: the shape of a drawing and helpers that write SVG path data.
 * The box, the layers and which way is front are explained in ../art.ts.
 *
 * List the points of every closed shape clockwise as seen on the screen (the front is up): the
 * helpers keep the order they are given and do not put it right, and art.test.ts fails a filled
 * shape that runs the other way. Shapes that overlap within one path then merge (under SVG's
 * non-zero fill rule, two that run opposite ways would cut a hole where they overlap).
 */

export interface ShipArt {
  hull: string
  raised: string[]
  recess: string
  lines: string
  glow: string
}

export type P = [number, number]

const rounded = (n: number): number => Math.round(n * 100) / 100

const mirrored = (points: P[]): P[] => [...points].reverse().map(([x, y]): P => [-x, y])

export const path = (points: P[], closed = true): string =>
  points.map(([x, y], i) => `${i ? 'L' : 'M'}${x} ${y}`).join(' ') + (closed ? ' Z' : '')

/** A closed outline from its right-hand side, front to rear: the left side is its mirror image. */
export const sym = (right: P[]): string => path([...right, ...mirrored(right)])

/** A shape on the right and its mirror image on the left. */
export const pair = (points: P[], closed = true): string => `${path(points, closed)} ${path(mirrored(points), closed)}`

export const line = (...points: P[]): string => path(points, false)
export const linePair = (...points: P[]): string => pair(points, false)

/** A closed curve that runs smoothly through every point. */
export const curve = (points: P[]): string => {
  const at = (i: number): P => points[(i + points.length) % points.length]
  // The handle beside point i points along the line between its two neighbours.
  const handle = (i: number, way: 1 | -1): string =>
    [0, 1].map((axis) => rounded(at(i)[axis] + (way * (at(i + 1)[axis] - at(i - 1)[axis])) / 6)).join(' ')
  const parts = points.map((_, i) => `C${handle(i, 1)} ${handle(i + 1, -1)} ${at(i + 1).join(' ')}`)
  return `M${at(0).join(' ')} ${parts.join(' ')} Z`
}

/** `sym` with a smooth outline. A point on the centre line is passed through once. */
export const symCurve = (right: P[]): string => curve([...right, ...mirrored(right.filter(([x]) => x !== 0))])

/** `pair` with smooth outlines. */
export const pairCurve = (points: P[]): string => `${curve(points)} ${curve(mirrored(points))}`

export const ellipse = (cx: number, cy: number, rx: number, ry: number): string =>
  `M${rounded(cx - rx)} ${cy} a${rx} ${ry} 0 1 1 ${2 * rx} 0 a${rx} ${ry} 0 1 1 ${-2 * rx} 0 Z`

/** An ellipse on the right and one on the left. */
export const ellipsePair = (cx: number, cy: number, rx: number, ry: number): string =>
  `${ellipse(cx, cy, rx, ry)} ${ellipse(-cx, cy, rx, ry)}`

/** An engine nozzle (widening rearward) from y to y + length, centred on cx. */
export const nozzle = (cx: number, y: number, half: number, length: number, flare: number): string =>
  path([[cx - half, y], [cx + half, y], [cx + half + flare, y + length], [cx - half - flare, y + length]])

export const each = (xs: number[], draw: (x: number) => string): string => xs.map(draw).join(' ')

/** Path data moved by dx, dy. Only the absolute commands the helpers above write are moved. */
const moved = (d: string, [dx, dy]: P): string =>
  d.replace(/([MLC])([^A-Za-z]*)/g, (_, command: string, numbers: string) => {
    const shifted = numbers.trim().split(/\s+/).map((n, i) => rounded(Number(n) + (i % 2 ? dy : dx)))
    return `${command}${shifted.join(' ')} `
  }).trimEnd()

/** A flotilla: the one small ship, drawn around 0, at each of the places. */
export const flotilla = (ship: ShipArt, places: P[]): ShipArt => {
  const all = (d: string): string => places.map((place) => moved(d, place)).join(' ')
  return {
    hull: all(ship.hull),
    raised: ship.raised.map(all),
    recess: all(ship.recess),
    lines: all(ship.lines),
    glow: all(ship.glow),
  }
}
