import { describe, expect, it } from 'vitest'

import { ART, ART_BOX, artFor, squadronArtFor, type ShipArt } from './art'
import { ellipse } from './art/draw'
import { SQUADRON_ART } from './art/squadrons'
import CATALOG from './fixtures/catalog'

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
const SHIP_CARDS = CATALOG.cards.filter((card) => card.kind === 'ship')
/** The hulls whose card is two small ships on one base. */
const FLOTILLAS = [...new Set(SHIP_CARDS.filter(({ flotilla }) => flotilla).map(({ art }) => art))]
/** Every type of squadron there is a card for (`type` in armada/data/squadron_cards/). */
const SQUADRONS = [
  'tie-fighter', 'tie-interceptor', 'tie-bomber', 'tie-advanced', 'tie-defender', 'tie-phantom', 'aggressor',
  'firespray-31', 'jumpmaster-5000', 'lambda-shuttle', 'mandalorian-gauntlet', 'vt-49-decimator', 'yv-666',
  'a-wing', 'b-wing', 'e-wing', 'x-wing', 'y-wing', 'z-95', 'hwk-290', 'lancer', 'scurrg-h-6', 'vcx-100',
  'yt-1300', 'yt-2400',
  'arc-170', 'btl-b-y-wing', 'delta-7', 'v-19-torrent',
  'belbullab-22', 'droid-tri-fighter', 'hyena-bomber', 'vulture',
]

type Point = [number, number]
interface Shape {
  points: Point[]
  closed: boolean
}

/** How many steps an arc is checked in: two degrees each, and even, so the middle one is its top or bottom. */
const ARC_STEPS = 90

/**
 * The shapes of a path string, with every point named in it (the handles of a curve too, which
 * the curve never passes). An arc is half an ellipse, so points all along it are added, its top or
 * bottom among them: the one farthest from 0,0 can be anywhere on it. A command the drawings do
 * not use is an error, not a point that goes unchecked.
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
      for (let step = 1; step < ARC_STEPS; step++) {
        const angle = (Math.PI * step) / ARC_STEPS
        shape.points.push([x + (dx / 2) * (1 - Math.cos(angle)), y + over * Math.sin(angle)])
      }
      shape.points.push([x + dx, y])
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

describe('shapesOf, which the checks below measure with', () => {
  it('sees the point of an off-centre circle farthest from 0,0, which lies on a diagonal', () => {
    const points = shapesOf(ellipse(10.5, 10.5, 4.5, 4.5)).flatMap((shape) => shape.points)
    expect(Math.max(...points.map(([x, y]) => Math.hypot(x, y)))).toBeCloseTo(Math.hypot(10.5, 10.5) + 4.5, 2)
  })

  // Sweep 1 runs clockwise on the screen: over the top from left to right, and underneath from right to left.
  it.each([
    { across: 10, sweep: 1, side: -1 },
    { across: 10, sweep: 0, side: 1 },
    { across: -10, sweep: 1, side: 1 },
    { across: -10, sweep: 0, side: -1 },
  ])('follows an arc $across across with sweep $sweep on the side it runs', ({ across, sweep, side }) => {
    const [{ points }] = shapesOf(`M0 0 a5 5 0 1 ${sweep} ${across} 0`)
    expect(Math.max(...points.map(([, y]) => side * y))).toBe(5) // its top or bottom
    expect(points[points.length - 1]).toEqual([across, 0])
    const between = points.slice(1, -1)
    expect(between.filter(([, y]) => Math.sign(y) !== side)).toEqual([])
    for (const quarter of [across / 4, (3 * across) / 4]) {
      expect(between.some(([x]) => Math.abs(x - quarter) < 0.1), `a point near x = ${quarter}`).toBe(true)
    }
  })
})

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

  it('finds a squadron drawing by its type alone, whatever its card is called', () => {
    expect(squadronArtFor({ type: 'x-wing' })).toBe(SQUADRON_ART['x-wing'])
    expect(squadronArtFor({ type: 'x-wing-squadron' })).toBeNull() // a type is not the start of a name
    expect(squadronArtFor({ type: 'constructor' })).toBeNull()
  })

  it('has a drawing for the type of every squadron in the catalog', () => {
    const cards = CATALOG.cards.filter((card) => card.kind === 'squadron')
    expect(cards).not.toHaveLength(0)
    expect(cards.filter((card) => squadronArtFor(card) === null).map((card) => card.id)).toEqual([])
  })

  it('has a drawing for every art name the catalog uses, and the catalog uses every drawing', () => {
    for (const card of SHIP_CARDS) expect(artFor(card), `${card.id} (${card.art})`).not.toBeNull()
    expect([...new Set(SHIP_CARDS.map(({ art }) => art))].sort()).toEqual([...HULLS].sort())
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

it('has exactly the squadron drawings of the types there are cards for', () => {
  expect(Object.keys(SQUADRON_ART).sort()).toEqual([...SQUADRONS].sort())
})

describe.each(SQUADRONS)('the drawing of the squadron %s', (type) => {
  it('exists, stays in its circle and has a closed outline', () => {
    const art = SQUADRON_ART[type]
    if (art === undefined) throw new Error(`${type} has no drawing`)
    for (const layer of layersOf(art)) {
      const points = shapesOf(layer).flatMap((shape) => shape.points)
      expect(points).not.toHaveLength(0)
      expect(points.filter(([x, y]) => Math.hypot(x, y) > ART_BOX.squadron.radius), layer).toEqual([])
    }
    expect(shapesOf(art.hull).filter((shape) => !shape.closed)).toEqual([])
  })
})

describe('every drawing', () => {
  it('has filled shapes that all run clockwise, so overlapping ones merge instead of cutting a hole', () => {
    for (const [name, art] of [...Object.entries(ART), ...Object.entries(SQUADRON_ART)]) {
      const filled = [art.hull, ...art.raised, art.recess, art.glow].flatMap(shapesOf)
      expect(filled.filter((shape) => turn(shape.points) <= 0), name).toEqual([])
    }
  })

  it('is a different one for each hull and each squadron', () => {
    const drawings = [...Object.values(ART), ...Object.values(SQUADRON_ART)]
    expect(new Set(drawings.map((art) => art.hull)).size).toBe(drawings.length)
  })
})
