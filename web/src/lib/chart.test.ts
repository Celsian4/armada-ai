import { describe, expect, it } from 'vitest'

import { CHART_COLOURS, STAT_DECIMALS } from '../config'
import { figure, niceTicks, pointKey, seriesLooks, spreadLabels } from './chart'

const colour = (token: string) => `var(${token})`

describe('seriesLooks', () => {
  it('gives each player their side\'s colour and their seat\'s mark', () => {
    const [first, second] = seriesLooks(['empire', 'rebels'])
    expect(first).toEqual({ colour: colour(CHART_COLOURS.empire), marker: 'square', dashed: false })
    expect(second).toEqual({ colour: colour(CHART_COLOURS.rebels), marker: 'disc', dashed: false })
  })

  it.each([['empire'], ['rebels'], ['republic'], ['separatists'], ['plain']] as const)(
    'two players on the same side (%s) never share a colour: the second takes another, a dashed line and its own mark',
    (tone) => {
      const [first, second] = seriesLooks([tone, tone])
      expect(first.colour).toBe(colour(CHART_COLOURS[tone]))
      expect(second.colour).not.toBe(first.colour)
      expect(second.dashed).toBe(true)
      expect(first.dashed).toBe(false)
      expect(second.marker).not.toBe(first.marker)
    },
  )

  it('the spare colour is no side\'s', () => {
    const sides = [CHART_COLOURS.empire, CHART_COLOURS.rebels, CHART_COLOURS.republic, CHART_COLOURS.separatists].map(colour)
    expect(new Set(sides).size).toBe(sides.length)
    for (const tone of ['empire', 'rebels', 'republic', 'separatists', 'plain'] as const) expect(sides).not.toContain(seriesLooks([tone, tone])[1].colour)
  })
})

describe('niceTicks', () => {
  it('starts at zero, ends at or above the largest value, in equal round steps', () => {
    for (const max of [0, 1, 3, 57, 114, 158, 400, 999]) {
      for (const count of [2, 4, 6]) {
        const ticks = niceTicks(max, count)
        const step = ticks[1] - ticks[0]
        expect(ticks[0]).toBe(0)
        expect(ticks.at(-1)).toBeGreaterThanOrEqual(max)
        expect(ticks.at(-2)).toBeLessThan(Math.max(max, 1))
        expect(ticks.every((tick, i) => i === 0 || tick - ticks[i - 1] === step)).toBe(true)
        expect(Number.isInteger(step) && step >= 1).toBe(true)
        expect(['1', '2', '5']).toContain(String(step).replace(/0+$/, ''))
        expect(ticks.length - 1).toBeLessThanOrEqual(count + 1)
      }
    }
  })
})

describe('spreadLabels', () => {
  it('leaves labels that are apart where they are', () => {
    expect(spreadLabels([10, 80], 18, 0, 100)).toEqual([10, 80])
  })

  it('moves two that would touch apart about their middle, in their order', () => {
    const [a, b] = spreadLabels([50, 54], 18, 0, 100)
    expect(b - a).toBeCloseTo(18)
    expect((a + b) / 2).toBeCloseTo(52)
    const [c, d] = spreadLabels([54, 50], 18, 0, 100)
    expect(c - d).toBeCloseTo(18)
  })

  it('keeps equal values apart and everything inside the bounds', () => {
    for (const wanted of [[100, 100], [0, 0], [98, 100], [2, 0]]) {
      const [a, b] = spreadLabels(wanted, 18, 0, 100)
      expect(Math.abs(a - b)).toBeGreaterThanOrEqual(18 - 1e-9)
      for (const at of [a, b]) {
        expect(at).toBeGreaterThanOrEqual(0)
        expect(at).toBeLessThanOrEqual(100)
      }
    }
  })
})

describe('figure', () => {
  it('writes whole numbers as they are and others with the configured decimals', () => {
    expect(figure(6)).toBe('6')
    expect(figure(6.75)).toBe((6.75).toFixed(STAT_DECIMALS))
    expect(figure(2.04)).toBe('2')
  })
})

describe('pointKey', () => {
  const key = (name: string) => new KeyboardEvent('keydown', { key: name, cancelable: true })

  it('goes to the next and the one before, the first and the last, and stops at the ends', () => {
    expect(pointKey(key('ArrowRight'), 2, 6)).toBe(3)
    expect(pointKey(key('ArrowDown'), 5, 6)).toBe(5)
    expect(pointKey(key('ArrowLeft'), 2, 6)).toBe(1)
    expect(pointKey(key('ArrowUp'), 0, 6)).toBe(0)
    expect(pointKey(key('Home'), 4, 6)).toBe(0)
    expect(pointKey(key('End'), 1, 6)).toBe(5)
  })

  it('leaves every other key alone', () => {
    const tab = key('Tab')
    expect(pointKey(tab, 2, 6)).toBeNull()
    expect(tab.defaultPrevented).toBe(false)
    const right = key('ArrowRight')
    pointKey(right, 2, 6)
    expect(right.defaultPrevented).toBe(true)
  })
})
