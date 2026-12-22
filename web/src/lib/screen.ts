/** Which screen the page shows for what the server last said. */
import type { Lobby, Stage } from './types'

export type ScreenName = 'connecting' | 'lobby' | 'fleets' | 'setup' | 'table' | 'summary' | 'ended'

const SCREEN_OF_STAGE: Record<Stage, ScreenName> = {
  lobby: 'lobby',
  fleets: 'fleets',
  setup: 'setup',
  playing: 'table',
  finished: 'summary',
  ended_by_update: 'ended',
}

/**
 * The screen for a seat in a game. `ended` (the server's sentence that the game was ended, or that
 * the host removed this player) wins over the stage; before the first lobby message, and for a
 * stage this page does not know, it is `connecting`.
 */
export function screenFor(lobby: Lobby | null, ended: string | null): ScreenName {
  if (ended !== null) return 'ended'
  if (lobby === null) return 'connecting'
  return SCREEN_OF_STAGE[lobby.stage] ?? 'connecting'
}
