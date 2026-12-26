/**
 * The move timer as the page shows it, between two messages of the server (`GameClock` in types.ts).
 *
 * The server keeps the time and decides when it is up. The page only counts the running clock down from the
 * moment a message came, by `performance.now()` (milliseconds; setting the device's clock does not move it).
 * These functions read no clock themselves: they are told what time it is.
 */
import { SECONDS_PER_MINUTE } from '../config'
import type { GameClock } from './types'

const SECOND_MS = 1000

/** The clocks of a message, and when it came (`performance.now()`). */
export interface ReceivedClock {
  clock: GameClock
  receivedAt: number
}

/** The seconds each player has left at `now`, never below zero; null for a bot, which has no clock. */
export function clockAt(clock: GameClock, receivedAt: number, now: number): (number | null)[] {
  const passed = Math.max(0, now - receivedAt) / SECOND_MS
  return clock.left.map((left, player) =>
    left !== null && player === clock.running ? Math.max(0, left - passed) : left,
  )
}

/** How many whole seconds a clock shows: a part of one counts as one, so it shows none only when none is left. */
export function shownSeconds(left: number): number {
  return Math.ceil(left)
}

/** A clock's face: "2:05". */
export function clockText(left: number): string {
  const seconds = shownSeconds(left)
  return `${Math.floor(seconds / SECONDS_PER_MINUTE)}:${String(seconds % SECONDS_PER_MINUTE).padStart(2, '0')}`
}

/** In how many milliseconds the running clock shows another second; null when none runs, or it is at zero. */
export function untilNextSecond(clock: GameClock, receivedAt: number, now: number): number | null {
  const left = clock.running === null ? null : clockAt(clock, receivedAt, now)[clock.running]
  if (!left) return null
  // Rounded up, and never 0: a timer that fires a moment early would only have to be set again.
  return Math.max(1, Math.ceil((left - (shownSeconds(left) - 1)) * SECOND_MS))
}

/** The clocks as they stand at `now`, none of them running. */
export function stoppedClock(clock: GameClock, receivedAt: number, now: number): GameClock {
  return { ...clock, left: clockAt(clock, receivedAt, now), running: null }
}
