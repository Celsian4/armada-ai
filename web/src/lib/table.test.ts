import { describe, expect, it } from 'vitest'

import { catalog, gameDecision, setup as setupMessage } from './fixtures'
import {
  HEADING_UP_DEG,
  baseAt,
  baseSize,
  besideBase,
  boundsOf,
  centreOf,
  clientToTable,
  distanceToPolygon,
  fromSvg,
  gridLines,
  mmPerPixel,
  outlineAround,
  poseAsSeen,
  poseOf,
  screenStepToTable,
  svgTransform,
  tableView,
  toPercent,
  toSvg,
  withinBounds,
  wrapDegrees,
} from './table'
import type { Point, Polygon } from './types'

const SETUP = setupMessage.setup
const SHIP_CARDS = catalog.cards.filter((card) => card.kind === 'ship')
const AREA = SETUP.play_area
const W = AREA.width_mm
const D = AREA.depth_mm
const close = (got: Point, want: Point) => {
  expect(got[0]).toBeCloseTo(want[0], 6)
  expect(got[1]).toBeCloseTo(want[1], 6)
}

describe('the table on the screen', () => {
  it('takes the size of the setup message and of the game scene', () => {
    expect(tableView(AREA)).toMatchObject({ width: W, depth: D })
    const scene = gameDecision.view.scene.play_area
    expect(tableView(scene)).toMatchObject({ width: scene.width, depth: scene.depth })
  })

  it("puts each player's own deployment zone at the bottom of the screen", () => {
    for (const player of [0, 1]) {
      const view = tableView(AREA, player)
      const own = SETUP.zones[player].map((p) => toSvg(view, p)[1])
      const other = SETUP.zones[1 - player].map((p) => toSvg(view, p)[1])
      expect(Math.max(...own)).toBeCloseTo(D) // the SVG's y grows downward: its largest is the bottom
      expect(Math.min(...other)).toBeCloseTo(0)
    }
  })

  it('shows the table from above to both players, never mirrored', () => {
    for (const player of [0, 1, null]) {
      const { matrix: m } = tableView(AREA, player)
      // The table's y is up and the screen's is down, so a true view from above turns the hand over once.
      expect(m.a * m.d - m.b * m.c).toBe(-1)
    }
    // Player 1's left is player 0's right.
    close(toSvg(tableView(AREA, 0), [10, 20]), [10, D - 20])
    close(toSvg(tableView(AREA, 1), [10, 20]), [W - 10, 20])
    expect(tableView(AREA, null).matrix).toEqual(tableView(AREA, 0).matrix)
  })

  it('writes the same map for the SVG group, for HTML over it, and back', () => {
    for (const player of [0, 1]) {
      const view = tableView({ width_mm: 1800, depth_mm: 900 }, player)
      const point: Point = [450, 90]
      const [sx, sy] = toSvg(view, point)
      const { a, b, c, d, e, f } = view.matrix
      expect(svgTransform(view)).toBe(`matrix(${a} ${b} ${c} ${d} ${e} ${f})`)
      expect(toPercent(view, point)).toEqual({ left: `${(sx / 1800) * 100}%`, top: `${(sy / 900) * 100}%` })
      close(fromSvg(view, [sx, sy]), point)
    }
    expect(toPercent(tableView({ width_mm: 1800, depth_mm: 900 }, 0), [450, 90])).toEqual({ left: '25%', top: '90%' })
    expect(toPercent(tableView({ width_mm: 1800, depth_mm: 900 }, 1), [450, 90])).toEqual({ left: '75%', top: '10%' })
  })

  it('finds the pointer on the table through the SVG\'s screen matrix', () => {
    // The SVG drawn at half size, its corner 40 px from the left and 100 px from the top of the window.
    const screen = { a: 0.5, b: 0, c: 0, d: 0.5, e: 40, f: 100 }
    const view = tableView({ width_mm: 1000, depth_mm: 800 }, 0)
    close(clientToTable(view, screen, 40, 100)!, [0, 800]) // the top left of the screen is the far left corner
    close(clientToTable(view, screen, 40 + 150, 100 + 350)!, [300, 100])
    close(clientToTable(tableView({ width_mm: 1000, depth_mm: 800 }, 1), screen, 40 + 150, 100 + 350)!, [700, 700])
  })

  it('has no pointer position without a usable matrix', () => {
    const view = tableView(AREA, 0)
    expect(clientToTable(view, null, 1, 1)).toBeNull()
    expect(clientToTable(view, undefined, 1, 1)).toBeNull()
    expect(clientToTable(view, { a: 0, b: 0, c: 0, d: 0, e: 0, f: 0 }, 1, 1)).toBeNull()
  })

  it('turns a step on the screen into a step on the table for each seat', () => {
    close(screenStepToTable(tableView(AREA, 0), 10, 0), [10, 0])
    close(screenStepToTable(tableView(AREA, 0), 0, 10), [0, 10])
    close(screenStepToTable(tableView(AREA, 1), 10, 0), [-10, 0])
    close(screenStepToTable(tableView(AREA, 1), 0, 10), [0, -10])
  })

  it('says a pose as the viewer sees it: from the left and the bottom of their screen, up the screen for both seats', () => {
    // Each seat's ship in the middle of its own zone, facing the other player (the start of a placement).
    const facing = [HEADING_UP_DEG, -HEADING_UP_DEG]
    for (const viewer of [0, 1]) {
      const view = tableView(AREA, viewer)
      const [x, y] = centreOf(SETUP.zones[viewer])
      const seen = poseAsSeen(view, { x, y, headingDeg: facing[viewer] })
      expect(seen.headingDeg).toBeCloseTo(HEADING_UP_DEG, 6)
      const [sx, sy] = toSvg(view, [x, y])
      expect(seen.right).toBeCloseTo(sx, 6)
      expect(seen.up).toBeCloseTo(D - sy, 6)
      expect(seen.up).toBeLessThan(D / 2) // their own zone is at the bottom of their screen
    }
    // The first seat's view is the table's own frame; the second's is it turned half round.
    const pose = { x: 300, y: 100, headingDeg: 30 }
    expect(poseAsSeen(tableView(AREA, 0), pose)).toEqual({ right: 300, up: 100, headingDeg: 30 })
    const turned = poseAsSeen(tableView(AREA, 1), pose)
    close([turned.right, turned.up], [W - 300, D - 100])
    expect(turned.headingDeg).toBeCloseTo(-150, 6)
  })
})

describe('shapes', () => {
  it('reads a pose from a setup ship and from a scene ship', () => {
    const placed = SETUP.ships[0]
    expect(poseOf(placed)).toEqual({ x: placed.x, y: placed.y, headingDeg: placed.heading_deg })
    const ship = gameDecision.view.scene.ships[0]
    const pose = poseOf(ship)
    expect([pose.x, pose.y]).toEqual([ship.pose[0], ship.pose[1]])
    expect(pose.headingDeg).toBeCloseTo((ship.pose[2] * 180) / Math.PI)
  })

  it("builds a base where the server's own outline of the ship is", () => {
    const placed = SETUP.ships[0]
    const [width, length] = SHIP_CARDS.find((card) => card.id === placed.card_id)!.base_mm
    const mine = baseAt(poseOf(placed), width, length)
    for (const corner of placed.base) {
      expect(mine.some(([x, y]) => Math.hypot(x - corner[0], y - corner[1]) < 1e-6)).toBe(true)
    }
    expect(mine).toHaveLength(placed.base.length)
  })

  it("measures a base along and across its ship's heading", () => {
    for (const ship of [...SETUP.ships, ...gameDecision.view.scene.ships]) {
      const [width, length] = SHIP_CARDS.find((card) => card.id === ship.card_id)!.base_mm
      const size = baseSize(ship.base, poseOf(ship).headingDeg)
      expect(size.width).toBeCloseTo(width, 6)
      expect(size.length).toBeCloseTo(length, 6)
    }
  })

  it('knows a shape inside a zone from one that sticks out', () => {
    const zone = SETUP.zones[0]
    const { width_mm: width, length_mm: length } = SETUP.next!.base_mm
    const [x, y] = centreOf(zone)
    const { maxY } = boundsOf(zone)
    expect(withinBounds(baseAt({ x, y, headingDeg: HEADING_UP_DEG }, width, length), zone)).toBe(true)
    // Moved up until its front is over the zone's line.
    expect(withinBounds(baseAt({ x, y: maxY - length / 4, headingDeg: HEADING_UP_DEG }, width, length), zone)).toBe(false)
  })

  it('spaces grid lines from the origin and leaves the edges out', () => {
    expect(gridLines(300, 100)).toEqual([{ at: 100, index: 1 }, { at: 200, index: 2 }])
    expect(gridLines(914.4, 76.2).map((line) => line.index)).toEqual([1, 2, 3, 4, 5, 6, 7, 8, 9, 10, 11])
    expect(gridLines(300, 0)).toEqual([])
  })

  it('keeps a heading between -180 and 180', () => {
    expect(wrapDegrees(190)).toBe(-170)
    expect(wrapDegrees(-190)).toBe(170)
    expect(wrapDegrees(180)).toBe(180)
    expect(wrapDegrees(-180)).toBe(180)
    expect(wrapDegrees(90)).toBe(90)
  })
})

it('tells how much of the table a pixel covers, at any turn of it', () => {
  expect(mmPerPixel({ a: 0, b: 0.5, c: -0.5, d: 0, e: 7, f: 9 })).toBe(2)
  expect(mmPerPixel(null)).toBeNull()
})

describe('distances from a base', () => {
  const BASE: Polygon = [[0, 0], [100, 0], [100, 40], [0, 40]]

  it('finds the nearest spot at a distance from it: across a side, around a corner, and out from inside', () => {
    expect(besideBase(BASE, 10, [50, 90])).toEqual([50, 50])
    expect(besideBase(BASE, 10, [50, 41])).toEqual([50, 50])
    const [x, y] = besideBase(BASE, 10, [130, 80])
    expect([x, y]).toEqual([expect.closeTo(106), expect.closeTo(48)])
    expect(besideBase(BASE, 10, [50, 35])).toEqual([50, 50])
    expect(besideBase([...BASE].reverse(), 10, [4, 20])).toEqual([-10, 20])
    expect(besideBase(BASE, 10, [50, 40])).toEqual([50, 50]) // on the edge itself
  })

  it('measures from a point to the nearest edge or corner, and nothing from inside', () => {
    expect(distanceToPolygon([50, 60], BASE)).toBeCloseTo(20)
    expect(distanceToPolygon([103, 44], BASE)).toBeCloseTo(5)
    expect(distanceToPolygon([50, 20], BASE)).toBe(0)
  })

  it('draws the line at a distance around it: straight along the edges, round at the corners, whichever way it runs', () => {
    const numbers = (path: string) => [...path.matchAll(/-?\d+(?:\.\d+)?/g)].map(Number)
    for (const base of [BASE, [...BASE].reverse()]) {
      const path = outlineAround(base, 10)
      expect(path.match(/A/g)).toHaveLength(4)
      expect(path.match(/L/g)).toHaveLength(4)
      const ends = path.split(/(?=[MLA])/).filter((part) => part.trim() && part.trim() !== 'Z').map((part) => numbers(part).slice(-2) as Point)
      for (const end of ends) expect(distanceToPolygon(end, BASE)).toBeCloseTo(10)
    }
  })
})
