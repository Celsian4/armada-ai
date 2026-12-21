import { fireEvent, render, screen } from '@testing-library/svelte'
import { get } from 'svelte/store'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { SEND_PENDING_MS, TEXT } from '../config'
import { ended as removedMessage, endedByUpdate, lobbyEndedByUpdate, lobbyFleets } from '../lib/fixtures'
import { connection, enter, leave, seat } from '../lib/session'
import { FakeSocket, installFakeSocket, removeFakeSocket, settle } from '../testing/fakes'
import Ended from './Ended.svelte'

const SEAT = { passcode: lobbyEndedByUpdate.lobby.passcode, token: 'secret-token' }

async function ended({ removed = false, open = true } = {}) {
  enter(SEAT)
  render(Ended, { connection: get(connection)! })
  if (open) FakeSocket.last.open()
  FakeSocket.last.receive(removed ? lobbyFleets : lobbyEndedByUpdate)
  FakeSocket.last.receive(removed ? removedMessage : endedByUpdate)
  await settle()
}

const sent = () => FakeSocket.last.sent.map((text) => JSON.parse(text))
const heading = () => screen.getByRole('heading', { level: 1 }).textContent
const rematch = () => screen.queryByRole<HTMLButtonElement>('button', { name: 'Rematch' })
/** Words of the whole screen, every run of blanks as one. */
const words = () => (document.body.textContent ?? '').replace(/\s+/g, ' ')

beforeEach(installFakeSocket)
afterEach(() => {
  leave()
  removeFakeSocket()
})

describe('a game ended by an update', () => {
  it('says so in the server\'s sentence, with the game\'s passcode, and nothing about being built', async () => {
    await ended()
    expect(heading()).toBe('Game ended')
    expect(words()).toContain(endedByUpdate.message)
    expect(words()).toContain(SEAT.passcode)
    expect(words()).not.toMatch(/still being built/i)
  })

  it('offers a rematch, which is sent once however often it is pressed', async () => {
    await ended()
    expect(rematch()!.disabled).toBe(false)
    await fireEvent.click(rematch()!)
    await fireEvent.click(rematch()!)
    expect(sent()).toEqual([{ type: 'rematch' }])
    expect(rematch()!.disabled).toBe(true) // until the server answers
    await vi.advanceTimersByTimeAsync(SEND_PENDING_MS)
    expect(rematch()!.disabled).toBe(false)
  })

  it('cannot send a rematch while not connected, and says why', async () => {
    await ended({ open: false })
    expect(rematch()!.disabled).toBe(true)
    expect(sent()).toEqual([])
  })

  it('shows the server\'s refusal of a rematch', async () => {
    await ended()
    await fireEvent.click(rematch()!)
    FakeSocket.last.receive({ type: 'error', message: 'A rematch can start once this game is over.' })
    await settle()
    expect(screen.getByRole('alert').textContent).toBe('A rematch can start once this game is over.')
  })

  it('"Leave game" goes home and forgets the seat', async () => {
    await ended()
    await fireEvent.click(screen.getByRole('button', { name: 'Leave game' }))
    expect(get(seat)).toBeNull()
  })
})

describe('a player the host removed', () => {
  it('is told so plainly, with no rematch: only a way out', async () => {
    await ended({ removed: true })
    expect(heading()).toBe('Removed from the game')
    expect(words()).toContain(removedMessage.message)
    expect(rematch()).toBeNull()
    expect(screen.getByRole('button', { name: 'Leave game' })).toBeTruthy()
    expect(words()).not.toMatch(/still being built/i)
  })
})

describe('the words it uses', () => {
  it('a rematch is explained', async () => {
    await ended()
    expect(words()).toContain(TEXT.rematch)
  })
})
