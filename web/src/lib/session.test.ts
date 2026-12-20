import { get } from 'svelte/store'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { INVITE_PARAM, RECONNECT_DELAYS_MS, SEAT_STORAGE_KEY, TEXT, WS_CLOSE } from '../config'
import { connection, enter, leave, notice, resume, resumeSetAside, seat, setAside } from './session'
import { FakeSocket, installFakeSocket, removeFakeSocket } from '../testing/fakes'

const saved = { passcode: 'ABC234', token: 'my-token' }

beforeEach(installFakeSocket)
afterEach(() => {
  leave()
  history.replaceState(null, '', '/')
  removeFakeSocket()
})

describe('session', () => {
  it('with nothing saved, resume leaves the page at home', () => {
    resume()
    expect(get(seat)).toBeNull()
    expect(get(connection)).toBeNull()
    expect(FakeSocket.instances).toHaveLength(0)
  })

  it('a saved seat in localStorage is used on load', () => {
    localStorage.setItem(SEAT_STORAGE_KEY, JSON.stringify(saved))
    resume()
    expect(get(seat)).toEqual(saved)
    expect(get(connection)).not.toBeNull()
    const url = new URL(FakeSocket.last.url)
    expect(url.searchParams.get('passcode')).toBe(saved.passcode)
    expect(url.searchParams.get('token')).toBe(saved.token)
  })

  it.each(['not json', '{"passcode": "ABC234"}', '{"passcode": 1, "token": 2}', '[]', 'null'])(
    'a saved seat that is not one (%s) is thrown away',
    (text) => {
      localStorage.setItem(SEAT_STORAGE_KEY, text)
      resume()
      expect(get(seat)).toBeNull()
      expect(FakeSocket.instances).toHaveLength(0)
      expect(localStorage.getItem(SEAT_STORAGE_KEY)).toBeNull()
    },
  )

  it('enter saves the seat and connects; leave forgets it and closes', () => {
    enter(saved)
    expect(JSON.parse(localStorage.getItem(SEAT_STORAGE_KEY) ?? 'null')).toEqual(saved)
    const socket = FakeSocket.last
    expect(get(connection)).not.toBeNull()
    leave()
    expect(localStorage.getItem(SEAT_STORAGE_KEY)).toBeNull()
    expect(get(seat)).toBeNull()
    expect(get(connection)).toBeNull()
    expect(socket.closedByPage).toBe(true)
  })

  it('entering another game closes the connection to the first', () => {
    enter(saved)
    const first = FakeSocket.last
    enter({ passcode: 'XYZ789', token: 'other' })
    expect(first.closedByPage).toBe(true)
    expect(FakeSocket.instances).toHaveLength(2)
    expect(get(seat)?.passcode).toBe('XYZ789')
  })

  it('the no-seat close code clears the saved seat, goes home and does not reconnect', () => {
    localStorage.setItem(SEAT_STORAGE_KEY, JSON.stringify(saved))
    resume()
    FakeSocket.last.open()
    FakeSocket.last.drop(WS_CLOSE.noSeat)
    expect(localStorage.getItem(SEAT_STORAGE_KEY)).toBeNull()
    expect(get(seat)).toBeNull()
    expect(get(connection)).toBeNull()
    expect(get(notice)).toBe(TEXT.seatGone)
    vi.advanceTimersByTime(RECONNECT_DELAYS_MS.reduce((a, b) => a + b) * 2)
    expect(FakeSocket.instances).toHaveLength(1)
  })

  it('a removed player keeps the message that says so instead of the generic notice', () => {
    enter(saved)
    FakeSocket.last.open()
    FakeSocket.last.receive({ type: 'ended', message: 'The host removed you from this game.' })
    FakeSocket.last.drop(WS_CLOSE.noSeat)
    expect(get(seat)).toBeNull()
    expect(get(notice)).toBe('The host removed you from this game.')
  })

  it('another drop keeps the seat', () => {
    enter(saved)
    FakeSocket.last.open()
    FakeSocket.last.drop()
    expect(get(seat)).toEqual(saved)
    expect(localStorage.getItem(SEAT_STORAGE_KEY)).not.toBeNull()
  })

  it('works when the browser refuses storage', () => {
    vi.spyOn(Storage.prototype, 'setItem').mockImplementation(() => {
      throw new Error('storage is off')
    })
    vi.spyOn(Storage.prototype, 'getItem').mockImplementation(() => {
      throw new Error('storage is off')
    })
    resume()
    expect(get(seat)).toBeNull()
    enter(saved)
    expect(get(seat)).toEqual(saved)
    expect(FakeSocket.instances).toHaveLength(1)
  })
})

describe('session: an invite link and a saved seat', () => {
  const invite = (passcode: string) => history.replaceState(null, '', `/?${INVITE_PARAM}=${passcode}`)
  const savedText = () => JSON.parse(localStorage.getItem(SEAT_STORAGE_KEY) ?? 'null')

  it('an invite to another game wins: the saved seat is set aside, not entered and not thrown away', () => {
    localStorage.setItem(SEAT_STORAGE_KEY, JSON.stringify(saved))
    invite('XYZ789')
    resume()
    expect(get(seat)).toBeNull()
    expect(get(connection)).toBeNull()
    expect(FakeSocket.instances).toHaveLength(0)
    expect(get(setAside)).toEqual(saved)
    expect(savedText()).toEqual(saved)
    expect(location.search).toBe(`?${INVITE_PARAM}=XYZ789`) // the home screen still reads the invite
  })

  it.each(['ABC234', 'abc 234'])('an invite to the saved seat\'s own game (%s) resumes it', (typed) => {
    localStorage.setItem(SEAT_STORAGE_KEY, JSON.stringify(saved))
    invite(encodeURIComponent(typed))
    resume()
    expect(get(seat)).toEqual(saved)
    expect(get(setAside)).toBeNull()
    expect(new URL(FakeSocket.last.url).searchParams.get('token')).toBe(saved.token)
    expect(location.search).toBe('') // the invite has done its work
  })

  it('the player can go back to the seat that was set aside', () => {
    localStorage.setItem(SEAT_STORAGE_KEY, JSON.stringify(saved))
    invite('XYZ789')
    resume()
    resumeSetAside()
    expect(get(seat)).toEqual(saved)
    expect(get(setAside)).toBeNull()
    expect(location.search).toBe('')
    expect(new URL(FakeSocket.last.url).searchParams.get('passcode')).toBe(saved.passcode)
  })

  it('taking a seat in the new game replaces the one set aside', () => {
    localStorage.setItem(SEAT_STORAGE_KEY, JSON.stringify(saved))
    invite('XYZ789')
    resume()
    const other = { passcode: 'XYZ789', token: 'other' }
    enter(other)
    expect(get(setAside)).toBeNull()
    expect(savedText()).toEqual(other)
  })

  it('an invite with nothing saved leaves the page at home with nothing set aside', () => {
    invite('XYZ789')
    resume()
    expect(get(seat)).toBeNull()
    expect(get(setAside)).toBeNull()
  })
})
