import { describe, expect, it } from 'vitest'

import { setupSquadrons } from './fixtures'
import { spotFault, startSpot } from './setupSquadrons'
import { distanceToPolygon } from './table'
import type { Point, SetupView } from './types'

const TABLE = setupSquadrons.setup // the real server's: the second player may place a squadron
const RADIUS = TABLE.squadron_radius_mm
const REACH = TABLE.squadron_reach_mm
const [THEIRS] = TABLE.ships.filter((ship) => ship.owner === 0)
const [MINE] = TABLE.ships.filter((ship) => ship.owner === 1)

/** A bare table with one ship of mine as a square in the middle of the first zone's width: every distance is plain. */
const PLAIN: SetupView = {
  ...TABLE, obstacles: [], squadrons: [],
  ships: [{ ...MINE, owner: 0, base: [[400, 60], [500, 60], [500, 160], [400, 160]] }],
}

describe('where a squadron may be put down', () => {
  it.each<[string, Point, string | null]>([
    ['beside the ship', [450, 160 + RADIUS + 5], null],
    ['with its edge just within reach', [450, 160 + REACH + RADIUS - 0.1], null],
    ['with its edge just beyond it', [450, 160 + REACH + RADIUS + 0.1], 'far'],
    ['on the ship', [450, 100], 'overlap'],
    ['partly on the ship', [450, 160 + RADIUS - 1], 'overlap'],
    ['over the edge of the table', [450, RADIUS - 1], 'area'],
  ])('%s', (_where, spot, fault) => {
    expect(spotFault(PLAIN, 0, spot)?.kind ?? null).toBe(fault)
  })

  it('measures from the player\'s own ships only, but overlaps anybody\'s', () => {
    expect(spotFault(PLAIN, 1, [450, 200])).toEqual({ kind: 'far' })
    const theirs = { ...PLAIN, ships: [...PLAIN.ships, { ...THEIRS, owner: 1, given_name: 'Relentless', base: PLAIN.ships[0].base.map(([x, y]): Point => [x + 110, y]) }] }
    expect(spotFault(theirs, 0, [520, 100])).toEqual({ kind: 'overlap', what: 'Relentless' })
  })

  it('may not overlap another squadron or an obstacle, and says which', () => {
    const [squadron] = TABLE.squadrons
    const beside: SetupView = { ...PLAIN, squadrons: [{ ...squadron, x: 450, y: 200 }] }
    expect(spotFault(beside, 0, [450 + 2 * RADIUS - 1, 200])).toEqual({ kind: 'overlap', what: squadron.name })
    expect(spotFault(beside, 0, [450 + 2 * RADIUS + 1, 200])).toBeNull()
    const round = { ...PLAIN, obstacles: [{ name: 'station', kind: 'station', pieces: [], circle: [[450, 240], 40] as [Point, number] }] }
    expect(spotFault(round, 0, [450, 190])).toEqual({ kind: 'overlap', what: 'the station' })
    const field = { ...PLAIN, obstacles: [{ name: 'debris_field_1', kind: 'debris', pieces: [[[430, 190], [470, 190], [450, 220]] as Point[]], circle: null }] }
    expect(spotFault(field, 0, [450, 200])).toEqual({ kind: 'overlap', what: 'the debris' })
  })

  it('agrees with the server on the squadrons it has placed', () => {
    for (const { owner, x, y } of TABLE.squadrons) {
      const without = { ...TABLE, squadrons: TABLE.squadrons.filter((other) => other.x !== x) }
      expect(spotFault(without, owner, [x, y])).toBeNull()
    }
  })
})

describe('where the ghost of a squadron starts', () => {
  it('beside one of the player\'s ships, on the side of the other player, in a free place', () => {
    const [x, y] = startSpot(PLAIN, 0)!
    expect(spotFault(PLAIN, 0, [x, y])).toBeNull()
    expect(y).toBeGreaterThan(160)
    expect(distanceToPolygon([x, y], PLAIN.ships[0].base)).toBeLessThan(2 * RADIUS)
    expect(spotFault(TABLE, 1, startSpot(TABLE, 1)!)).toBeNull()
  })

  it('beside the squadron placed there before, not on it', () => {
    let table = PLAIN
    for (let count = 0; count < 6; count++) {
      const [x, y] = startSpot(table, 0)!
      expect(spotFault(table, 0, [x, y])).toBeNull()
      table = { ...table, squadrons: [...table.squadrons, { ...TABLE.squadrons[0], x, y }] }
    }
  })

  it('beside the ship all the same when no such place is free, and nowhere without a ship', () => {
    const packed = { ...PLAIN, obstacles: [{ name: 'station', kind: 'station', pieces: [], circle: [[450, 110], 400] as [Point, number] }] }
    expect(startSpot(packed, 0)).not.toBeNull()
    expect(startSpot(PLAIN, 1)).toBeNull()
  })
})
