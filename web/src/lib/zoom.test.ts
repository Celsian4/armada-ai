import { describe, expect, it } from 'vitest'

import { WHOLE_TABLE, centredOn, clampZoom, panBy, sheetBox, wheelFactor, wheelZoom, windowToSheet, zoomAt } from './zoom'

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

  // ---- the wheel ----
  const WHEEL = { perNotch: 1.2, notchPx: 100, linePx: 25, pagePx: 400, most: 1.5 }
  const MIDDLE = { fx: 0.5, fy: 0.5 }
  const turn = (deltaY: number, over: Partial<{ deltaMode: number; modifier: boolean }> = {}) => ({ deltaY, deltaMode: 0, modifier: false, ...over })

  it('zooms by how far the wheel was turned: a notch is one step, a trackpad\'s small deltas add up to the same', () => {
    expect(wheelFactor(-100, 0, WHEEL)).toBeCloseTo(1.2)
    expect(wheelFactor(100, 0, WHEEL)).toBeCloseTo(1 / 1.2)
    expect(wheelFactor(0, 0, WHEEL)).toBe(1)
    // Twenty-five events of 4 px are one notch.
    expect(wheelFactor(-4, 0, WHEEL) ** 25).toBeCloseTo(1.2)
    expect(wheelFactor(-4, 0, WHEEL)).toBeLessThan(1.01)
    // A wheel that counts in lines or pages.
    expect(wheelFactor(-4, 1, WHEEL)).toBeCloseTo(1.2)
    expect(wheelFactor(-1, 2, WHEEL)).toBeCloseTo(1.5) // four notches' worth, held to the most one event may do
    expect(wheelFactor(5000, 0, WHEEL)).toBeCloseTo(1 / 1.5)
  })

  it('takes the wheel when the zoom changes, and leaves it to the page when it cannot', () => {
    const closer = wheelZoom(WHOLE_TABLE, turn(-100), MIDDLE, LIMITS, WHEEL, false)
    expect(closer.taken).toBe(true)
    expect(closer.zoom.scale).toBeCloseTo(1.2)
    // The whole table is in sight: turning further out is the page's scroll.
    expect(wheelZoom(WHOLE_TABLE, turn(100), MIDDLE, LIMITS, WHEEL, false)).toEqual({ zoom: WHOLE_TABLE, taken: false })
    // As close as it goes: turning further in is the page's too.
    const closest = { scale: LIMITS.max, x: 0.4, y: 0.4 }
    expect(wheelZoom(closest, turn(-100), MIDDLE, LIMITS, WHEEL, false)).toEqual({ zoom: closest, taken: false })
    expect(wheelZoom(closest, turn(100), MIDDLE, LIMITS, WHEEL, false).taken).toBe(true)
    expect(wheelZoom(WHOLE_TABLE, turn(0), MIDDLE, LIMITS, WHEEL, false).taken).toBe(false)
  })

  it('where the page scrolls, zooms only with Ctrl or Cmd held, and then never lets the browser zoom the page', () => {
    expect(wheelZoom(WHOLE_TABLE, turn(-100), MIDDLE, LIMITS, WHEEL, true)).toEqual({ zoom: WHOLE_TABLE, taken: false })
    const held = wheelZoom(WHOLE_TABLE, turn(-100, { modifier: true }), MIDDLE, LIMITS, WHEEL, true)
    expect(held.taken).toBe(true)
    expect(held.zoom.scale).toBeCloseTo(1.2)
    // At the limit with the key held the event is still the table's: the browser's own zoom would be a surprise.
    expect(wheelZoom(WHOLE_TABLE, turn(100, { modifier: true }), MIDDLE, LIMITS, WHEEL, true)).toEqual({ zoom: WHOLE_TABLE, taken: true })
    expect(wheelZoom(WHOLE_TABLE, turn(100, { modifier: true }), MIDDLE, LIMITS, WHEEL, false).taken).toBe(true)
  })
})
