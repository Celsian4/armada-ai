/**
 * Which game this browser is in: the saved seat and its live connection.
 *
 * The seat (`{passcode, token}`) is kept in localStorage so a reload, or coming back later, rejoins
 * the game. `resume()` runs once when the page loads; `enter(seat)` after creating or joining a
 * game; `leave()` to go back to the home screen. When the server says the seat no longer exists
 * the seat is forgotten (also in the list of recent games) and the page goes home, with `notice`
 * saying why.
 */
import { type Readable, get, writable } from 'svelte/store'

import { SEAT_STORAGE_KEY, TEXT } from '../config'
import { type Connection, connect } from './connection'
import { forgetGame } from './recent'
import type { Seat } from './types'

const seatStore = writable<Seat | null>(null)
const connectionStore = writable<Connection | null>(null)

/**
 * The seat this browser holds, or null when it is in no game (the home screen).
 *
 * Its `token` is the seat's secret: whoever has it sits in this seat. Never show it or put it in an
 * address. An invite link is made from the `passcode` only (`/?join=PASSCODE`): the friend who opens
 * it joins and is given a token of their own.
 */
export const seat: Readable<Seat | null> = seatStore
/** The live connection of that seat; null exactly when `seat` is. */
export const connection: Readable<Connection | null> = connectionStore
/** A sentence for the home screen about why the player is back there; the home screen may clear it. */
export const notice = writable<string | null>(null)

function readSaved(): Seat | null {
  try {
    const data: unknown = JSON.parse(localStorage.getItem(SEAT_STORAGE_KEY) ?? 'null')
    if (typeof data === 'object' && data !== null) {
      const { passcode, token } = data as Record<string, unknown>
      if (typeof passcode === 'string' && typeof token === 'string') return { passcode, token }
    }
  } catch {
    // Not JSON, or the browser refuses storage: there is no saved seat.
  }
  return null
}

function save(value: Seat | null): void {
  try {
    if (value === null) localStorage.removeItem(SEAT_STORAGE_KEY)
    else localStorage.setItem(SEAT_STORAGE_KEY, JSON.stringify(value))
  } catch {
    // The browser refuses storage (private mode): the game works, only a reload will not rejoin.
  }
}

function disconnect(): void {
  get(connectionStore)?.close()
  connectionStore.set(null)
  seatStore.set(null)
}

/** Take a seat (from `api.createLobby` or `api.join`): remember it and connect. */
export function enter(value: Seat): void {
  disconnect()
  notice.set(null)
  const held: Seat = { passcode: value.passcode, token: value.token }
  save(held)
  seatStore.set(held)
  const live = connect(held.passcode, held.token, {
    onNoSeat: () => {
      if (get(connectionStore) !== live) return
      const why = get(live.ended) ?? TEXT.seatGone
      forgetGame(held.passcode) // the home screen's list must not offer a seat that is gone
      leave()
      notice.set(why)
    },
  })
  connectionStore.set(live)
}

/** Forget the seat and go back to the home screen. */
export function leave(): void {
  disconnect()
  save(null)
}

/** On page load: rejoin the saved game, if there is one. */
export function resume(): void {
  const saved = readSaved()
  if (saved === null) save(null) // throws away anything saved that is not a seat
  else enter(saved)
}
