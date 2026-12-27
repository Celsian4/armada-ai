import { describe, expect, it } from 'vitest'

import { clockAt, clockText, stoppedClock, untilNextSecond } from './clock'
import type { GameClock } from './types'

const clock = (more: Partial<GameClock> = {}): GameClock => ({ seconds: 120, left: [90.5, 60], running: 0, ...more })

describe('clockText', () => {
  it.each([
    [120, '2:00'], [125, '2:05'], [1800, '30:00'], [59, '0:59'], [9, '0:09'],
    // Any part of a second still counts: a full clock starts with its full time, and 0:00 means none is left.
    [119.4, '2:00'], [59.1, '1:00'], [0.1, '0:01'], [0, '0:00'],
  ])('shows %d seconds as %s', (seconds, text) => {
    expect(clockText(seconds)).toBe(text)
  })
})

describe('clockAt', () => {
  it('takes the time since the message off the running clock only', () => {
    expect(clockAt(clock(), 5000, 7500)).toEqual([88, 60])
    expect(clockAt(clock({ running: 1 }), 5000, 7500)).toEqual([90.5, 57.5])
    expect(clockAt(clock({ running: null }), 5000, 7500)).toEqual([90.5, 60])
  })

  it('never goes below zero, nor over what the message said, and a bot has none', () => {
    expect(clockAt(clock({ left: [2, null] }), 5000, 60_000)).toEqual([0, null])
    expect(clockAt(clock(), 5000, 4000)).toEqual([90.5, 60])
  })
})

describe('untilNextSecond', () => {
  it('says in how many milliseconds the running clock shows another second', () => {
    expect(untilNextSecond(clock(), 5000, 5000)).toBe(500)
    expect(untilNextSecond(clock(), 5000, 5500)).toBe(1000)
    expect(untilNextSecond(clock({ running: 1 }), 5000, 5250)).toBe(750)
  })

  it('is null when nothing will change: no clock runs, or the running one is at zero', () => {
    expect(untilNextSecond(clock({ running: null }), 5000, 5000)).toBeNull()
    expect(untilNextSecond(clock({ left: [3, null] }), 5000, 8000)).toBeNull()
  })

  it.each([0.1, 0.7, 33.3, 47.7, 119.9])('the clock shows the next second when that time has passed (from %d)', (left) => {
    const from = clock({ left: [left, null] })
    const wait = untilNextSecond(from, 1234.5, 1234.5)!
    expect(clockAt(from, 1234.5, 1234.5 + wait)[0]).toBeLessThanOrEqual(Math.ceil(left) - 1)
  })
})

describe('stoppedClock', () => {
  it('stands where the clock was, and runs for nobody', () => {
    expect(stoppedClock(clock(), 5000, 7500)).toEqual({ seconds: 120, left: [88, 60], running: null })
  })
})
