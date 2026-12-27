import { describe, expect, it } from 'vitest'

import { OPTIONS } from '../testing/fakes'
import { botLabel, botName } from './format'

describe('a bot seat in words', () => {
  it('uses the label of a bot the lobby does not offer', () => {
    expect(OPTIONS.bots.map((bot) => bot.name)).not.toContain('relic')
    expect(botLabel('relic', OPTIONS)).toBe('Old hand bot')
    expect(botName('relic', OPTIONS)).toBe('Old hand bot')
  })

  it('keeps the server\'s name for a bot it has no label for, or before the options arrive', () => {
    expect(botLabel('stranger', OPTIONS)).toBe('stranger bot')
    expect(botLabel('relic', null)).toBe('relic bot')
  })
})
