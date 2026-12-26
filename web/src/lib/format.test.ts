import { describe, expect, it } from 'vitest'

import { options as OPTIONS } from './fixtures'
import { durationText, moveTimerLabel, tidyShipName } from './format'

const MAX = OPTIONS.ship_name_max_chars
const FAMILY = '\u{1F468}\u200d\u{1F469}\u200d\u{1F467}' // one emoji: three joined by zero-width joiners
const HEART = '\u2764\ufe0f' // one emoji: a character and the mark that has it drawn in colour

describe('tidyShipName', () => {
  // The server's own examples (tests/web/test_lobby.py): the fleet screen knows the answer to its message by its names.
  it.each([
    ['  Home \t  One ', 'Home One'],
    ['x'.repeat(40), 'x'.repeat(MAX)],
    [`${'x'.repeat(MAX - 1)} yz`, 'x'.repeat(MAX - 1)],
    ['   ', ''], ['\n', ''],
    ['E\u0301toile', '\u00c9toile'],
    ['\u200b', ''], ['\u200d \u2060\ufeff', ''], ['\x00\x07', ''], ['\u3164', ''], ['\ufe0f', ''],
    ['\x1cHome\x85One', 'Home One'],
    [FAMILY, FAMILY], [HEART, HEART], [`  ${FAMILY}  One `, `${FAMILY} One`],
    [`${'\u200b'.repeat(30)}A`, ''],
    ['"><b>x</b> 🚀', '"><b>x</b> 🚀'],
    ['🚀'.repeat(30), '🚀'.repeat(MAX)], // counted in characters, as the server does, never cut within one
  ])('makes %j into %j, and leaves that as it is', (typed, tidied) => {
    expect(tidyShipName(typed, MAX)).toBe(tidied)
    expect(tidyShipName(tidied, MAX)).toBe(tidied)
  })
})

describe('durationText', () => {
  it.each([
    [60, '1 minute', '1 min'], [120, '2 minutes', '2 min'], [90, '1 minute 30 seconds', '1 min 30 s'],
    [30, '30 seconds', '30 s'], [61, '1 minute 1 second', '1 min 1 s'], [1800, '30 minutes', '30 min'],
  ])('says %d seconds in words, and shortly', (seconds, words, short) => {
    expect(durationText(seconds)).toBe(words)
    expect(durationText(seconds, true)).toBe(short)
  })
})

describe('moveTimerLabel', () => {
  it('says what timer a game has, and that it has none', () => {
    expect(moveTimerLabel(120)).toBe('Move timer: 2 minutes')
    expect(moveTimerLabel(null)).toBe('No move timer')
  })
})
