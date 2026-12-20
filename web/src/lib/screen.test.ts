import { describe, expect, it } from 'vitest'

import { lobbyOpen } from './fixtures'
import { screenFor } from './screen'
import type { Lobby, Stage } from './types'

const lobbyAt = (stage: Stage): Lobby => ({ ...lobbyOpen.lobby, stage })

describe('screenFor', () => {
  it.each([
    ['lobby', 'lobby'],
    ['fleets', 'fleets'],
    ['setup', 'setup'],
    ['playing', 'table'],
    ['finished', 'summary'],
    ['ended_by_update', 'ended'],
  ] satisfies [Stage, string][])('stage %s shows the %s screen', (stage, screen) => {
    expect(screenFor(lobbyAt(stage), null)).toBe(screen)
  })

  it('waits for the first lobby message', () => {
    expect(screenFor(null, null)).toBe('connecting')
  })

  it('an ended message wins over the stage (a removed player is still in an open lobby)', () => {
    expect(screenFor(lobbyAt('fleets'), 'The host removed you from this game.')).toBe('ended')
  })

  it('a stage from a newer server does not break the page', () => {
    const stage: string = 'tournament' // not a stage types.ts knows, hence the cast
    expect(screenFor({ ...lobbyAt('lobby'), stage } as Lobby, null)).toBe('connecting')
  })
})
