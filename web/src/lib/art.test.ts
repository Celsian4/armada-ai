import { describe, expect, it } from 'vitest'

import { ART_BOX, artFor, squadronArtFor, type ShipArt } from './art'
import catalog from './fixtures/catalog'

/** Every hull of the Empire and the Rebels, by the name of its drawing. */
const HULLS = [
  'cr90', 'nebulon-b', 'victory',
  'imperial', 'arquitens', 'gladiator', 'gozanti', 'interdictor', 'quasar-fire', 'raider', 'venator',
  'assault-frigate', 'gr-75', 'hammerhead', 'mc30c', 'mc75', 'mc80-home-one', 'mc80-liberty', 'pelta', 'starhawk',
  'providence',
]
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

  it('has a drawing for every Empire and Rebel ship in the catalog', () => {
    const ships = catalog.cards.filter(
      ({ kind, faction }) => kind === 'ship' && ['Galactic Empire', 'Rebel Alliance'].includes(faction),
    )
    expect(ships).not.toHaveLength(0)
    for (const card of ships) expect(artFor(card), card.id).not.toBeNull()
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
