import { describe, expect, it } from 'vitest'

import { OPTIONS as FAKES } from '../testing/fakes'
import { catalog as CATALOG, options as OPTIONS } from './fixtures'
import {
  botLabel, botName, durationText, moveTimerText, squadronPoints, squadronTypeName, switchedOff, tidyShipName,
  typeInitials,
} from './format'

describe('a bot seat in words', () => {
  it('uses the label of a bot the lobby does not offer', () => {
    expect(FAKES.bots.map((bot) => bot.name)).not.toContain('relic')
    expect(botLabel('relic', FAKES)).toBe('Old hand bot')
    expect(botName('relic', FAKES)).toBe('Old hand bot')
  })

  it('keeps the server\'s name for a bot it has no label for, or before the options arrive', () => {
    expect(botLabel('stranger', FAKES)).toBe('stranger bot')
    expect(botLabel('relic', null)).toBe('relic bot')
  })
})

describe('the switches a damage card needs that are off', () => {
  const titles = OPTIONS.features[OPTIONS.default_ruleset]
  const card = { switches: ['damage_effects', 'squadrons'] }

  it('are named by the titles the server gives them, and only those that are off', () => {
    expect(switchedOff(card, { damage_effects: true, squadrons: false }, titles)).toEqual(['Squadrons'])
    expect(switchedOff(card, { damage_effects: false, squadrons: false }, titles)).toHaveLength(2)
    expect(switchedOff(card, { damage_effects: true, squadrons: true }, titles)).toEqual([])
    expect(switchedOff(null, {}, titles)).toEqual([])
  })

  it('are named by their own words until the titles have come, and are on when the game says nothing of them', () => {
    expect(switchedOff(card, { damage_effects: false }, [])).toEqual(['Damage effects'])
  })
})

const MAX = OPTIONS.ship_name_max_chars
const FAMILY = '\u{1F468}\u200d\u{1F469}\u200d\u{1F467}' // one emoji: three joined by zero-width joiners
const HEART = '\u2764\ufe0f' // one emoji: a character and the mark that has it drawn in colour
/** What gives the text after it a direction: embeddings, overrides, isolates. */
const DIRECTIONS = Array.from('\u202a\u202b\u202c\u202d\u202e\u2066\u2067\u2068\u2069')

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
    ['\u202eenO\u202c emoH', 'enO emoH'], ['\u2067Home\u2069 One', 'Home One'],
    ...DIRECTIONS.map((mark) => [`Ho${mark}me`, 'Home']), [DIRECTIONS.join(''), ''],
    ['E\u202a\u0301toile', '\u00c9toile'], ['Home \u202d One', 'Home One'],
    [`${'\u202a'.repeat(30)}A`, 'A'],
    ['\u17b4', ''], ['\u17b5', ''], ['\u{e0100}', ''], ['\u{e01ef}', ''],
    ['\u17b3', '\u17b3'], ['A\u{e0100}', 'A\u{e0100}'],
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

describe('moveTimerText', () => {
  it('says what timer a game has, and that it has none', () => {
    expect(moveTimerText(120)).toBe('2 minutes')
    expect(moveTimerText(null)).toBe('Off')
  })
})

describe('squadrons', () => {
  // The server's own figures (`squadron_points` in armada/web/fleets.py).
  it.each([[180, 60], [400, 134], [1000, 334], [300, 100]])('of %i points may cost %i, a third rounded up', (limit, most) => {
    expect(squadronPoints(limit, { squadron_share: [1, 3] })).toBe(most)
  })

  it.each([['tie-fighter', 'TF'], ['x-wing', 'XW'], ['a-made-up-long-type', 'AMU'], ['nova', 'N']])(
    'the type %s has the initials %s', (type, initials) => expect(typeInitials(type)).toBe(initials),
  )
})

describe('the type of a squadron in words', () => {
  const cards = CATALOG.cards.filter((card) => card.kind === 'squadron')
  const wordsOf = (id: string) => squadronTypeName(cards.find((card) => card.id === id)!, CATALOG.cards)

  it('is what the ordinary card of the type is called, for every squadron with a name of its own', () => {
    expect(wordsOf('corran-horn')).toBe('E-wing')
    expect(wordsOf('black-squadron')).toBe('TIE Fighter')
    for (const card of cards.filter((one) => one.unique)) expect(wordsOf(card.id), card.name).toMatch(/\w/)
  })

  it('is not said again of one whose name says it: every ordinary squadron of the catalog', () => {
    for (const card of cards.filter((one) => !one.unique)) expect(wordsOf(card.id), card.name).toBeNull()
  })

  it('is the type as the server writes it while the catalog has not come', () => {
    expect(squadronTypeName({ type: 'e-wing', name: 'Corran Horn' }, null)).toBe('E-wing')
    expect(squadronTypeName({ type: 'e-wing', name: 'E-wing Squadron' }, null)).toBeNull()
  })
})
