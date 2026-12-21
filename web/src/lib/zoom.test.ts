import { describe, expect, it } from 'vitest'

import { WHOLE_TABLE, centredOn, clampZoom, panBy, sheetBox, windowToSheet, zoomAt } from './zoom'

const LIMITS = { min: 1, max: 5 }

describe('zoom', () => {
  it('keeps the scale within the limits and the window on the sheet', () => {
    expect(clampZoom({ scale: 0.2, x: 3, y: -1 }, LIMITS)).toEqual({ scale: 1, x: 0, y: 0 })
    expect(clampZoom({ scale: 99, x: 0.95, y: 0.5 }, LIMITS)).toEqual({ scale: 5, x: 0.8, y: 0.5 })
    expect(clampZoom({ scale: NaN, x: 0, y: 0 }, LIMITS).scale).toBe(LIMITS.min)
  })

  it('zooms about a spot of the window: what was under it stays under it', () => {
    const before = { scale: 2, x: 0.1, y: 0.3 }
    const spot = windowToSheet(before, 0.25, 0.75)
    const after = zoomAt(before, 1.5, 0.25, 0.75, LIMITS)
    expect(after.scale).toBeCloseTo(3)
    const still = windowToSheet(after, 0.25, 0.75)
    expect(still.x).toBeCloseTo(spot.x)
    expect(still.y).toBeCloseTo(spot.y)
  })

  it('stops at the limits, and zooming all the way out shows the whole table', () => {
    expect(zoomAt({ scale: 4, x: 0.2, y: 0.2 }, 10, 0.5, 0.5, LIMITS).scale).toBe(LIMITS.max)
    expect(zoomAt({ scale: 2, x: 0.5, y: 0.5 }, 0.01, 0.9, 0.9, LIMITS)).toEqual(WHOLE_TABLE)
  })

  it('pans by parts of the window and stops at the table\'s edges', () => {
    const start = { scale: 4, x: 0.25, y: 0.25 }
    expect(panBy(start, 0.5, 0, LIMITS).x).toBeCloseTo(0.375)
    expect(panBy(start, -10, 10, LIMITS)).toEqual({ scale: 4, x: 0, y: 0.75 })
    expect(panBy(WHOLE_TABLE, 1, 1, LIMITS)).toEqual(WHOLE_TABLE)
  })

  it('centres on a spot of the table as far as the edges allow', () => {
    const middle = centredOn(4, 0.5, 0.5, LIMITS)
    expect(windowToSheet(middle, 0.5, 0.5)).toEqual({ x: 0.5, y: 0.5 })
    expect(centredOn(4, 0.01, 0.99, LIMITS)).toEqual({ scale: 4, x: 0, y: 0.75 })
    expect(centredOn(50, 0.5, 0.5, LIMITS).scale).toBe(LIMITS.max)
  })

  it('lays the sheet out as many times the window as the scale, shifted by the pan', () => {
    expect(sheetBox(WHOLE_TABLE)).toEqual({ width: '100%', height: '100%', left: '0%', top: '0%' })
    expect(sheetBox({ scale: 4, x: 0.25, y: 0.5 })).toEqual({ width: '400%', height: '400%', left: '-100%', top: '-200%' })
  })
})
