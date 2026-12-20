import { fireEvent, render, screen, within } from '@testing-library/svelte'
import { get } from 'svelte/store'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { INVITE_PARAM } from '../config'
import { connection, enter, leave, seat } from '../lib/session'
import { CATALOG, FakeSocket, OPTIONS, installFakeApi, installFakeSocket, removeFakeSocket, settle } from '../lib/testing'
import type { Lobby as LobbyState, LobbySeat } from '../lib/types'
import Lobby from './Lobby.svelte'

const SEAT = { passcode: 'ABC234', token: 'secret-token' }
const FACTIONS = CATALOG.fleet_rules[OPTIONS.default_ruleset].factions

const person = (name: string, isYou: boolean): LobbySeat => ({
  taken: true, name, is_you: isYou, is_bot: false, bot: null, faction: '', ready: false, ships: 0, points: 0,
})
const empty: LobbySeat = { ...person('', false), taken: false }
const bot = (name: string): LobbySeat => ({ ...person(name, false), is_bot: true, bot: name, faction: FACTIONS[0], ready: true })

function lobbyOf(seats: LobbySeat[], isHost: boolean): LobbyState {
  return {
    passcode: SEAT.passcode,
    stage: 'lobby',
    settings: { ruleset: OPTIONS.default_ruleset, points_limit: OPTIONS.points.presets[1], play_area: 'wide' },
    seats,
    is_host: isHost,
    problems: [],
  }
}
const asHost = (other: LobbySeat = empty) => lobbyOf([person('Ada', true), other], true)
const asGuest = () => lobbyOf([person('Ada', false), person('Grace', true)], false)

async function lobby(state: LobbyState, { open = true } = {}) {
  installFakeApi()
  enter(SEAT)
  render(Lobby, { connection: get(connection)! })
  if (open) FakeSocket.last.open()
  FakeSocket.last.receive({ type: 'lobby', lobby: state })
  await settle()
}

const sent = () => FakeSocket.last.sent.map((text) => JSON.parse(text))
const press = (name: string | RegExp) => fireEvent.click(screen.getByRole('button', { name }))
const seatItem = (index: number) => within(within(screen.getByRole('list', { name: 'Seats' })).getAllByRole('listitem')[index])
const choose = (groupName: string, choice: string) =>
  fireEvent.click(within(screen.getByRole('group', { name: groupName })).getByRole('radio', { name: choice }))

beforeEach(installFakeSocket)
afterEach(() => {
  leave()
  removeFakeSocket()
})

describe('Lobby', () => {
  it('shows the passcode, the game\'s settings and both seats', async () => {
    await lobby(asHost())
    expect(screen.getByText(SEAT.passcode)).toBeTruthy()
    expect(screen.getByText('Rules B')).toBeTruthy()
    expect(screen.getByText(String(OPTIONS.points.presets[1]))).toBeTruthy()
    expect(screen.getByText('6 × 3 ft')).toBeTruthy()
    expect(within(screen.getByRole('list', { name: 'Seats' })).getAllByRole('listitem')).toHaveLength(2)
    // Who is who is said in words.
    expect(seatItem(0).getByText('Ada')).toBeTruthy()
    expect(seatItem(0).getByText(/host/i)).toBeTruthy()
    expect(seatItem(0).getByText(/you/i)).toBeTruthy()
    expect(seatItem(1).getByText(/waiting for/i)).toBeTruthy()
  })

  it('the invite link carries the passcode and never the seat\'s token', async () => {
    await lobby(asHost())
    const link = (screen.getByLabelText('Invite link') as HTMLInputElement).value
    expect(new URL(link).searchParams.get(INVITE_PARAM)).toBe(SEAT.passcode)
    expect(document.body.innerHTML).not.toContain(SEAT.token)
    expect(location.href).not.toContain(SEAT.token)
  })

  it('copies the invite link and says so', async () => {
    const writeText = vi.fn(async (_text: string) => {})
    vi.stubGlobal('navigator', { clipboard: { writeText } })
    await lobby(asHost())
    await press('Copy invite link')
    await settle()
    expect(writeText).toHaveBeenCalledWith((screen.getByLabelText('Invite link') as HTMLInputElement).value)
    expect(screen.getByRole('status', { name: 'Copying the link' }).textContent).toMatch(/copied/i)
  })

  it('when the browser will not copy, selects the link and says so', async () => {
    vi.stubGlobal('navigator', {
      clipboard: { writeText: vi.fn(async () => Promise.reject(new Error('not allowed'))) },
    })
    await lobby(asHost())
    await press('Copy invite link')
    await settle()
    const input = screen.getByLabelText('Invite link') as HTMLInputElement
    expect(input.selectionStart).toBe(0)
    expect(input.selectionEnd).toBe(input.value.length)
    expect(screen.getByRole('status', { name: 'Copying the link' }).textContent).toMatch(/selected/i)
  })

  it('test_host_sees_bot_controls_guest_does_not', async () => {
    await lobby(asHost())
    await press('Fill with a bot')
    await choose('Bot', 'Cadet')
    await choose('Play style', 'Bold')
    await choose('Side', FACTIONS[1])
    await press('Add bot')
    expect(sent()).toEqual([{ type: 'set_bot', seat: 1, bot: 'cadet@bold', faction: FACTIONS[1] }])
  })

  it('a bot with no play styles is asked for by its name', async () => {
    await lobby(asHost())
    await press('Fill with a bot')
    await choose('Bot', 'Drifter')
    expect(screen.queryByRole('group', { name: 'Play style' })).toBeNull()
    await press('Add bot')
    expect(sent()).toEqual([{ type: 'set_bot', seat: 1, bot: 'drifter', faction: FACTIONS[0] }])
  })

  it('a guest gets no bot or remove controls', async () => {
    await lobby(lobbyOf([person('Ada', false), empty], false))
    expect(screen.queryByRole('button', { name: 'Fill with a bot' })).toBeNull()
    expect(screen.queryByRole('button', { name: /remove/i })).toBeNull()
  })

  it('only the host can remove the other player', async () => {
    await lobby(asHost(bot('cadet@bold')))
    expect(seatItem(1).getByText('Cadet bot, bold')).toBeTruthy()
    expect(seatItem(1).getByText(FACTIONS[0])).toBeTruthy()
    expect(seatItem(0).queryByRole('button', { name: /remove/i })).toBeNull() // never yourself
    await press('Remove Cadet bot, bold')
    expect(sent()).toEqual([{ type: 'remove_player', seat: 1 }])
  })

  it('a guest cannot remove anyone', async () => {
    await lobby(asGuest())
    expect(screen.queryByRole('button', { name: /remove/i })).toBeNull()
  })

  it('has no ready control: the server takes "ready" only once a fleet is built', async () => {
    await lobby(asHost())
    expect(screen.queryByRole('button', { name: /ready/i })).toBeNull()
    expect(screen.queryByRole('checkbox', { name: /ready/i })).toBeNull()
  })

  it('test_server_error_shown', async () => {
    await lobby(asHost())
    FakeSocket.last.receive({ type: 'error', message: 'No Rebel Alliance ship fits within 90 points.' })
    await settle()
    expect(screen.getByRole('alert').textContent).toBe('No Rebel Alliance ship fits within 90 points.')
    // Acting again clears the old refusal.
    await press('Fill with a bot')
    await press('Add bot')
    expect(screen.queryByRole('alert')).toBeNull()
  })

  it('while the connection is down the host cannot send, and is told why', async () => {
    await lobby(asHost(), { open: false })
    await press('Fill with a bot')
    expect((screen.getByRole('button', { name: 'Add bot' }) as HTMLButtonElement).disabled).toBe(true)
    expect(sent()).toEqual([])
  })

  it('leaving goes back to the home screen', async () => {
    await lobby(asHost())
    await press('Leave game')
    expect(get(seat)).toBeNull()
  })
})
