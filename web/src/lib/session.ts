/**
 * Which game this browser is in: the saved seat and its live connection.
 *
 * The seat (`{passcode, token}`) is kept in localStorage so a reload, or coming back later, rejoins
 * the game. `resume()` runs once when the page loads; `enter(seat)` after creating or joining a
 * game; `leave()` to go back to the home screen. An invite link to another game (`/?join=PASSCODE`)
 * wins over the saved seat: the seat is set aside (`setAside`), still saved, until the player
 * either goes back to it (`resumeSetAside()`) or takes a seat in another game. When the server says the seat no longer exists
 * the seat is forgotten (also in the list of recent games) and the page goes home, with `notice`
 * saying why.
 */
import { type Readable, get, writable } from 'svelte/store'

import { INVITE_PARAM, SEAT_STORAGE_KEY, TEXT } from '../config'
import { type Connection, connect } from './connection'
import { tidyPasscode } from './format'
import { forgetGame } from './recent'
import type { Seat } from './types'

const seatStore = writable<Seat | null>(null)
const connectionStore = writable<Connection | null>(null)
const setAsideStore = writable<Seat | null>(null)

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
/**
 * The saved seat that was not entered on load, because the page was opened from an invite link to
 * another game. It is still saved. The home screen offers to go back to it (`resumeSetAside`).
 */
export const setAside: Readable<Seat | null> = setAsideStore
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

/** The passcode of the invite link the page was opened from (`/?join=PASSCODE`), tidied; `''` when there is none. */
export function invitedTo(): string {
  return tidyPasscode(new URLSearchParams(location.search).get(INVITE_PARAM) ?? '')
}

/** Take the invite off the address once it has done its work, so a reload does not offer to join again. */
export function forgetInvite(): void {
  const address = new URL(location.href)
  if (!address.searchParams.has(INVITE_PARAM)) return
  address.searchParams.delete(INVITE_PARAM)
  history.replaceState(history.state, '', address.pathname + address.search + address.hash)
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
  setAsideStore.set(null) // the seat taken now is the saved one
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
  setAsideStore.set(null)
  save(null)
}

/**
 * On page load: rejoin the saved game, if there is one. Opened from an invite link to another game,
 * the invite wins: the saved seat is set aside and the home screen shows the join form. An invite to
 * the saved seat's own game just rejoins it.
 */
export function resume(): void {
  const saved = readSaved()
  const invited = invitedTo()
  if (saved === null) save(null) // throws away anything saved that is not a seat
  else if (invited !== '' && invited !== saved.passcode) setAsideStore.set(saved)
  else {
    forgetInvite()
    enter(saved)
  }
}

/** Go back into the saved game that an invite link had set aside. */
export function resumeSetAside(): void {
  const saved = get(setAsideStore)
  if (saved === null) return
  forgetInvite()
  enter(saved)
}
