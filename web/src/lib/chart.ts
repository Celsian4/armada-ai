/**
 * Small tools the charts of the "After the battle" screen share: how each player's marks look,
 * a value axis with round numbers, labels that keep out of each other's way, and moving along a
 * chart's points with the arrow keys.
 */
import { CHART_COLOURS, STAT_DECIMALS } from '../config'
import type { Tone } from './table'

/** The mark of a player's points: the same shapes as `SideMark` (a square for the first seat, a disc for the second). */
export type Marker = 'square' | 'disc'

/** How one player's marks look in a chart. Text never wears `colour`: it goes on marks only. */
export interface SeriesLook {
  /** A CSS colour: `var(--token)`. */
  colour: string
  marker: Marker
  /** The line is dashed: set for the second player when both fly the same side. */
  dashed: boolean
}

const MARKERS: Marker[] = ['square', 'disc']

/**
 * The looks of the players' marks, by seat. A player's colour is their side's; the shape of the
 * mark is their seat's, so the two are told apart without colour. When both would get the same
 * colour (the same side, or two sides the page has no colour for) the second takes another one
 * and a dashed line.
 */
export function seriesLooks(tones: readonly Tone[]): SeriesLook[] {
  const taken: string[] = []
  return tones.map((tone, seat) => {
    let token: string = CHART_COLOURS[tone]
    const clash = taken.includes(token)
    if (clash) token = [CHART_COLOURS.other, CHART_COLOURS.last].find((spare) => !taken.includes(spare)) ?? token
    taken.push(token)
    return { colour: `var(${token})`, marker: MARKERS[seat % MARKERS.length], dashed: clash }
  })
}

/**
 * Round numbers for a value axis from 0 to at least `max`: about `count` steps of 1, 2 or 5 times a
 * power of ten (never less than 1: the values are whole points). The last tick is the axis's top.
 */
export function niceTicks(max: number, count: number): number[] {
  const rough = Math.max(max, 1) / Math.max(count, 1)
  const power = 10 ** Math.floor(Math.log10(rough))
  const step = Math.max(1, [1, 2, 5, 10].map((times) => times * power).find((size) => size >= rough) ?? 10 * power)
  const ticks = []
  for (let value = 0; value < Math.max(max, 1) + step; value += step) ticks.push(value)
  return ticks
}

/**
 * Where labels wanted at `wanted` (positions along one line) go so that neighbours are at least
 * `gap` apart and all stay between `low` and `high`: each label keeps its place when it can, and
 * labels that would collide are moved apart about their middle. The order of the list is kept:
 * the result is in the same order as `wanted`.
 */
export function spreadLabels(wanted: readonly number[], gap: number, low: number, high: number): number[] {
  const order = wanted.map((at, index) => ({ at, index })).sort((a, b) => a.at - b.at || a.index - b.index)
  const placed = order.map((label) => label.at)
  // Push apart from the middle of each colliding pair, then keep inside the bounds, a few passes.
  for (let pass = 0; pass < placed.length + 1; pass++) {
    for (let i = 1; i < placed.length; i++) {
      const short = gap - (placed[i] - placed[i - 1])
      if (short > 0) {
        placed[i - 1] -= short / 2
        placed[i] += short / 2
      }
    }
    for (let i = 0; i < placed.length; i++) placed[i] = Math.max(placed[i], low + i * gap)
    for (let i = placed.length - 1; i >= 0; i--) placed[i] = Math.min(placed[i], high - (placed.length - 1 - i) * gap)
  }
  const out: number[] = []
  order.forEach((label, i) => (out[label.index] = placed[i]))
  return out
}

/** A figure as the screen writes it: whole numbers as they are, others with `STAT_DECIMALS` decimals. */
export function figure(value: number): string {
  return new Intl.NumberFormat('en', { maximumFractionDigits: STAT_DECIMALS }).format(value)
}

/** The keys that move along a chart's points: the next and the one before, the first and the last. */
const STEP_KEYS: Record<string, (index: number, count: number) => number> = {
  ArrowRight: (index, count) => Math.min(index + 1, count - 1),
  ArrowDown: (index, count) => Math.min(index + 1, count - 1),
  ArrowLeft: (index) => Math.max(index - 1, 0),
  ArrowUp: (index) => Math.max(index - 1, 0),
  Home: () => 0,
  End: (_, count) => count - 1,
}

/**
 * A chart's points are one tab stop: the arrow keys (and Home and End) go from point to point.
 * Call it from a point's `keydown` with the point's place and how many there are; it answers the
 * place to go to, or null when the key is not one of these (the event is then left alone).
 */
export function pointKey(event: KeyboardEvent, index: number, count: number): number | null {
  const step = STEP_KEYS[event.key]
  if (!step) return null
  event.preventDefault()
  return step(index, count)
}
