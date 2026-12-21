import { fireEvent, render, screen } from '@testing-library/svelte'
import { get } from 'svelte/store'
import { afterEach, beforeEach, describe, expect, it } from 'vitest'

import { TEXT, WS_CLOSE } from '../config'
import { connection, enter, leave, seat } from '../lib/session'
import { FakeSocket, installFakeSocket, removeFakeSocket, settle } from '../testing/fakes'
import Connecting from './Connecting.svelte'

const SEAT = { passcode: 'ABC234', token: 'secret-token' }
const words = () => (document.body.textContent ?? '').replace(/\s+/g, ' ')

async function connecting() {
  enter(SEAT)
  render(Connecting, { connection: get(connection)! })
  await settle()
}

beforeEach(installFakeSocket)
afterEach(() => {
  leave()
  removeFakeSocket()
})

describe('connecting to the game', () => {
  it('says what is happening, for which game, and nothing about being built', async () => {
    await connecting()
    expect(screen.getByRole('heading', { level: 1 }).textContent).toBe('Connecting to the game')
    expect(words()).toContain(SEAT.passcode)
    expect(screen.getByRole('status').textContent).toContain(TEXT.status.connecting)
    expect(words()).not.toMatch(/still being built/i)
    expect(screen.queryByRole('alert')).toBeNull()
  })

  it('says why it waits when the server refused too many passcode attempts', async () => {
    await connecting()
    FakeSocket.last.drop(WS_CLOSE.tooManyAttempts)
    await settle()
    expect(screen.getByRole('alert').textContent).toBe(TEXT.tooManyAttempts)
  })

  it('"Leave game" goes home', async () => {
    await connecting()
    await fireEvent.click(screen.getByRole('button', { name: 'Leave game' }))
    expect(get(seat)).toBeNull()
  })
})
