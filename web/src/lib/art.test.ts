import { describe, expect, it } from 'vitest'

import { ART, ART_BOX, artFor, squadronArtFor, type ShipArt } from './art'
import catalog from './fixtures/catalog'

/** Every hull there is a ship card for, by the name of its drawing. */
const EXPECTED = [
  'cr90', 'nebulon-b', 'victory',
  'imperial', 'arquitens', 'gladiator', 'gozanti', 'interdictor', 'quasar-fire', 'raider', 'venator',
  'assault-frigate', 'gr-75', 'hammerhead', 'mc30c', 'mc75', 'mc80-home-one', 'mc80-liberty', 'pelta', 'starhawk',
  'providence',
  'acclamator', 'consular',
  'munificent', 'hardcell', 'recusant',
]
const HULLS = Object.keys(ART)
/** The hulls whose card is two small ships on one base. */
const FLOTILLAS = [...new Set(catalog.cards.filter(({ flotilla }) => flotilla).map(({ art }) => art))]
const SQUADRONS = ['tie-fighter', 'x-wing']

type Point = [number, number]
interface Shape {
  points: Point[]
  closed: boolean
}

/**
 * The shapes of a path string, with every point named in it (the handles of a curve too, which
 * the curve never passes). An arc is half an ellipse, so its top and bottom are added. A command
 * the drawings do not use is an error, not a point that goes unchecked.
 */
function shapesOf(d: string): Shape[] {
  const shapes: Shape[] = []
  for (const [, command, rest] of d.matchAll(/([A-Za-z])([^A-Za-z]*)/g)) {
    const numbers = rest.trim() === '' ? [] : rest.trim().split(/[\s,]+/).map(Number)
    if (numbers.some(Number.isNaN)) throw new Error(`not a number in "${command}${rest}"`)
    if (command === 'M') shapes.push({ points: [], closed: false })
    const shape = shapes[shapes.length - 1]
    if (command === 'M' || command === 'L' || command === 'C') {
      for (let i = 0; i < numbers.length; i += 2) shape.points.push([numbers[i], numbers[i + 1]])
    } else if (command === 'a') {
      const [rx, ry, , , sweep, dx, dy] = numbers
      const [x, y] = shape.points[shape.points.length - 1]
      if (Math.abs(dx) !== 2 * rx || dy !== 0) throw new Error(`not half an ellipse: "${command}${rest}"`)
      const over = sweep === 1 ? -Math.sign(dx) * ry : Math.sign(dx) * ry
      shape.points.push([x + dx / 2, y + over], [x + dx, y])
    } else if (command === 'Z') {
      shape.closed = true
    } else {
      throw new Error(`unknown path command ${command}`)
    }
  }
  return shapes
}

const layersOf = (art: ShipArt): string[] => [art.hull, ...art.raised, art.recess, art.lines, art.glow]

/** Twice the area inside the points, positive when they run clockwise on the screen. */
const turn = (points: Point[]): number =>
  points.reduce((sum, [x, y], i) => {
    const [nextX, nextY] = points[(i + 1) % points.length]
    return sum + x * nextY - nextX * y
  }, 0)

describe('artFor', () => {
  it('finds a ship drawing by the art the card names', () => {
    const corvette = artFor({ art: 'cr90' })
    expect(corvette).not.toBeNull()
    expect(corvette).not.toBe(artFor({ art: 'victory' }))
    expect(artFor({ art: 'nope' })).toBeNull()
  })

  it('has no drawing for a name every object has', () => {
    expect(artFor({ art: 'constructor' })).toBeNull()
  })

  it('finds a squadron drawing by its id', () => {
    expect(squadronArtFor({ id: 'x-wing-squadron' })).not.toBeNull()
    expect(squadronArtFor({ id: 'tie-fighter-squadron' })).not.toBeNull()
    expect(squadronArtFor({ id: 'nope' })).toBeNull()
  })

  it('has a drawing for every art name the catalog uses, and the catalog uses every drawing', () => {
    const ships = catalog.cards.filter(({ kind }) => kind === 'ship')
    for (const card of ships) expect(artFor(card), `${card.id} (${card.art})`).not.toBeNull()
    expect([...new Set(ships.map(({ art }) => art))].sort()).toEqual([...HULLS].sort())
  })

  it('has exactly the drawings of the expected hulls', () => {
    expect([...HULLS].sort()).toEqual([...EXPECTED].sort())
  })
})

describe.each(HULLS)('the drawing of %s', (hull) => {
  it('exists, stays in its box and has a closed outline', () => {
    const art = artFor({ art: hull })
    if (art === null) throw new Error(`${hull} has no drawing`)
    const { halfWidth, halfLength } = ART_BOX.ship
    for (const layer of layersOf(art)) {
      const points = shapesOf(layer).flatMap((shape) => shape.points)
      expect(points).not.toHaveLength(0)
      const outside = points.filter(([x, y]) => Math.abs(x) > halfWidth || Math.abs(y) > halfLength)
      expect(outside, layer).toEqual([])
    }
    expect(shapesOf(art.hull).filter((shape) => !shape.closed)).toEqual([])
  })
})

it('the catalog has flotillas', () => expect(FLOTILLAS).not.toHaveLength(0))

describe.each(FLOTILLAS)('the flotilla %s', (hull) => {
  it('is drawn as two ships of one kind, one on each side of the centre line', () => {
    const shapes = shapesOf(artFor({ art: hull })!.hull).map((shape) => shape.points)
    const left = shapes.filter((points) => points.every(([x]) => x < 0))
    const right = shapes.filter((points) => points.every(([x]) => x > 0))
    expect(left).not.toHaveLength(0)
    expect(left.length + right.length).toBe(shapes.length)
    // The same ship at another place: its points measured from its first one are the same.
    const fromItsStart = (ship: Point[][]): Point[] => {
      const [x0, y0] = ship[0][0]
      return ship.flat().map(([x, y]) => [Number((x - x0).toFixed(1)) + 0, Number((y - y0).toFixed(1)) + 0])
    }
    expect(fromItsStart(left)).toEqual(fromItsStart(right))
  })
})

describe('every drawing', () => {
  it('has filled shapes that all run clockwise, so overlapping ones merge instead of cutting a hole', () => {
    const drawings = [...HULLS.map((art) => artFor({ art })), ...SQUADRONS.map((id) => squadronArtFor({ id }))]
    for (const art of drawings) {
      const filled = [art!.hull, ...art!.raised, art!.recess, art!.glow].flatMap(shapesOf)
      expect(filled.filter((shape) => turn(shape.points) <= 0)).toEqual([])
    }
  })

  it('is a different one for each hull', () => {
    expect(new Set(HULLS.map((art) => artFor({ art })?.hull)).size).toBe(HULLS.length)
  })
})
