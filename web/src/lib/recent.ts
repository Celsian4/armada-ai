/**
 * The games played from this browser, for the home screen's list: newest first, at most
 * `RECENT_GAMES_MAX`, kept in localStorage.
 *
 * An entry holds the seat's token, since only the token gets the player back into their seat. The
 * token stays in storage: it is never shown and never put in an address. A game whose seat the
 * server no longer knows is forgotten (`forgetGame`, called by the session).
 */
import { type Readable, writable } from 'svelte/store'

import { RECENT_GAMES_MAX, RECENT_GAMES_STORAGE_KEY } from '../config'
import type { Seat } from './types'

export interface RecentGame extends Seat {
  /** The display name the player used in that game. */
  name: string
  /** When the player last created, joined or returned to it (milliseconds since 1970). */
  when: number
}

function isRecentGame(value: unknown): value is RecentGame {
  if (typeof value !== 'object' || value === null) return false
  const { passcode, token, name, when } = value as Record<string, unknown>
  return typeof passcode === 'string' && typeof token === 'string' && typeof name === 'string' && typeof when === 'number'
}

function read(): RecentGame[] {
  try {
    const data: unknown = JSON.parse(localStorage.getItem(RECENT_GAMES_STORAGE_KEY) ?? '[]')
    return Array.isArray(data) ? data.filter(isRecentGame).slice(0, RECENT_GAMES_MAX) : []
  } catch {
    return [] // not JSON, or the browser refuses storage: no list
  }
}

const games = writable<RecentGame[]>(read())

function keep(list: RecentGame[]): void {
  games.set(list)
  try {
    localStorage.setItem(RECENT_GAMES_STORAGE_KEY, JSON.stringify(list))
  } catch {
    // The browser refuses storage: the list lasts until the page is closed.
  }
}

export const recentGames: Readable<RecentGame[]> = games

/** Read the list from storage again (another tab may have changed it). */
export function loadRecentGames(): void {
  games.set(read())
}

/**
 * Put a game at the top of the list, in place of any entry for the same passcode.
 *
 * The list is keyed by passcode on purpose: one seat per game per browser. A browser that takes a
 * second seat in the same game (two tabs playing both sides) keeps only the seat taken last.
 */
export function rememberGame(seat: Seat, name: string, when: number = Date.now()): void {
  const others = read().filter((game) => game.passcode !== seat.passcode)
  keep([{ passcode: seat.passcode, token: seat.token, name, when }, ...others].slice(0, RECENT_GAMES_MAX))
}

/** Drop a game from the list, e.g. when the server no longer knows the seat. */
export function forgetGame(passcode: string): void {
  const list = read()
  const kept = list.filter((game) => game.passcode !== passcode)
  if (kept.length !== list.length) keep(kept)
  else games.set(list)
}
