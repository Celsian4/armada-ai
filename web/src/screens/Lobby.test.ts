import { fireEvent, render, screen, within } from '@testing-library/svelte'
import { get } from 'svelte/store'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { COPY_NOTE_MS, INVITE_PARAM, SEND_PENDING_MS, TEXT } from '../config'
import { lobbyOpen, lobbyWithBot, options as realOptions } from '../lib/fixtures'
import { presetLabel } from '../lib/format'
import { connection, enter, leave, seat } from '../lib/session'
import { FakeSocket, OPTIONS, installFakeApi, installFakeSocket, removeFakeSocket, settle } from '../testing/fakes'
import type { Lobby as LobbyState, LobbySeat } from '../lib/types'
import Lobby from './Lobby.svelte'

const SEAT = { passcode: 'ABC234', token: 'secret-token' }
const FACTIONS = OPTIONS.factions[OPTIONS.default_ruleset]
const [DRIFTER, CADET] = OPTIONS.bots

const person = (name: string, isYou: boolean, host = false): LobbySeat => ({
  taken: true, name, is_you: isYou, host, is_bot: false, bot: null, faction: '', ready: false, ships: 0, squadron_count: 0, points: 0,
})
const empty: LobbySeat = { ...person('', false), taken: false }
const bot = (name: string): LobbySeat => ({ ...person(name, false), is_bot: true, bot: name, faction: FACTIONS[0].id, ready: true })

function lobbyOf(seats: LobbySeat[], isHost: boolean): LobbyState {
  return {
    passcode: SEAT.passcode,
    stage: 'lobby',
    settings: {
      ruleset: OPTIONS.default_ruleset,
      points_limit: OPTIONS.points.presets[1],
      play_area: 'wide',
      features: Object.fromEntries(OPTIONS.features[OPTIONS.default_ruleset].map((f, i) => [f.name, i === 0])),
      move_seconds: null,
    },
    seats,
    is_host: isHost,
    problems: [],
  }
}
const asHost = (other: LobbySeat = empty) => lobbyOf([person('Ada', true, true), other], true)
const asGuest = () => lobbyOf([person('Ada', false, true), person('Grace', true)], false)

async function lobby(state: LobbyState, { open = true, offered = OPTIONS } = {}) {
  const requests = installFakeApi({ '/options': { status: 200, body: offered } })
  enter(SEAT)
  render(Lobby, { connection: get(connection)! })
  if (open) FakeSocket.last.open()
  FakeSocket.last.receive({ type: 'lobby', lobby: state })
  await settle()
  return requests
}

const sent = () => FakeSocket.last.sent.map((text) => JSON.parse(text))
const press = (name: string | RegExp) => fireEvent.click(screen.getByRole('button', { name }))
const seatItem = (index: number) => within(within(screen.getByRole('list', { name: 'Seats' })).getAllByRole('listitem')[index])
const radios = (groupName: string) => within(screen.getByRole('group', { name: groupName })).getAllByRole('radio') as HTMLInputElement[]
const choose = (groupName: string, choice: string) =>
  fireEvent.click(within(screen.getByRole('group', { name: groupName })).getByRole('radio', { name: choice }))
/** The labels of a group's choices, and the label of the one chosen. */
const offeredIn = (groupName: string) => radios(groupName).map((radio) => radio.closest('label')!.textContent!.trim())
const chosenIn = (groupName: string) => radios(groupName).find((radio) => radio.checked)!.closest('label')!.textContent!.trim()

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
    expect(screen.getByText(presetLabel(OPTIONS.play_areas.presets[1]))).toBeTruthy()
    expect(within(screen.getByRole('list', { name: 'Seats' })).getAllByRole('listitem')).toHaveLength(2)
    // Who is who is said in words.
    expect(seatItem(0).getByText('Ada')).toBeTruthy()
    expect(seatItem(0).getByText(/host/i)).toBeTruthy()
    expect(seatItem(0).getByText(/you/i)).toBeTruthy()
    expect(seatItem(1).getByText(/waiting for/i)).toBeTruthy()
  })

  it('says what move timer the game has', async () => {
    const timed = asHost()
    await lobby({ ...timed, settings: { ...timed.settings, move_seconds: 90 } })
    const said = () => screen.getByText('Move timer').closest('div')!.querySelector('dd')!.textContent
    expect(said()).toBe('1 minute 30 seconds')
    FakeSocket.last.receive({ type: 'lobby', lobby: timed })
    await settle()
    expect(said()).toBe('Off')
  })

  it('shows which of the rules\' switches the game runs with, by their titles', async () => {
    await lobby(asHost())
    const [first, second] = OPTIONS.features[OPTIONS.default_ruleset]
    const settings = within(screen.getByRole('region', { name: 'Rules options' }))
    expect(settings.getByText(first.title).closest('div')!.textContent).toMatch(/On$/)
    expect(settings.getByText(second.title).closest('div')!.textContent).toMatch(/Off$/)
  })

  it('shows the real server\'s switches of a real lobby', async () => {
    const real = lobbyOpen.lobby
    const [feature] = realOptions.features[real.settings.ruleset]
    const switchedOff = { ...real, settings: { ...real.settings, features: { [feature.name]: false } } }
    await lobby(switchedOff, { offered: realOptions })
    const settings = within(screen.getByRole('region', { name: 'Rules options' }))
    expect(settings.getByText(feature.title).closest('div')!.textContent).toMatch(/Off$/)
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
    await choose('Difficulty', CADET.label)
    await choose('Play style', 'Reckless')
    await choose('Side', FACTIONS[1].name)
    await press('Add bot')
    expect(sent()).toEqual([{ type: 'set_bot', seat: 1, bot: 'cadet@reckless', faction: FACTIONS[1].id }])
  })

  it('the bot form starts from the server\'s defaults and offers only real play styles', async () => {
    const requests = await lobby(asHost())
    await press('Fill with a bot')
    expect(offeredIn('Difficulty')).toEqual(OPTIONS.bots.map((b) => b.label))
    expect(chosenIn('Difficulty')).toBe(CADET.label) // the default bot, which is not the first
    expect(offeredIn('Play style')).toEqual(CADET.styles.map((s) => s.label)) // nothing invented beside them
    expect(chosenIn('Play style')).toBe('Bold') // the default style, by the server's own name for it
    expect(offeredIn('Side')).toEqual(FACTIONS.map((side) => side.name))
    await press('Add bot')
    expect(sent()).toEqual([{ type: 'set_bot', seat: 1, bot: 'cadet@bold', faction: FACTIONS[0].id }])
    expect(requests.map((request) => request.path)).toEqual(['/options']) // the sides come with the options
  })

  it('a bot that lacks the default play style starts from its own first', async () => {
    const offered = { ...OPTIONS, defaults: { ...OPTIONS.defaults, bot: DRIFTER.name, bot_style: null } }
    await lobby(asHost(), { offered })
    await press('Fill with a bot')
    expect(chosenIn('Difficulty')).toBe(DRIFTER.label)
    await choose('Difficulty', CADET.label)
    expect(chosenIn('Play style')).toBe(CADET.styles[0].label)
  })

  it('the sides offered are those of the game\'s own rules', async () => {
    const other = OPTIONS.rulesets.find((r) => r.id !== OPTIONS.default_ruleset)!.id
    const state = asHost()
    await lobby({ ...state, settings: { ...state.settings, ruleset: other } })
    await press('Fill with a bot')
    expect(offeredIn('Side')).toEqual(OPTIONS.factions[other].map((side) => side.name))
  })

  it('shows a real lobby with what the real server offers (the messages in fixtures/)', async () => {
    await lobby(lobbyOpen.lobby, { offered: realOptions })
    expect(screen.getByText(lobbyOpen.lobby.passcode)).toBeTruthy()
    await press('Fill with a bot')
    const usual = realOptions.bots.find((b) => b.name === realOptions.defaults.bot)!
    expect(chosenIn('Difficulty')).toBe(usual.label)
    expect(offeredIn('Play style')).toEqual(usual.styles.map((s) => s.label))
    expect(chosenIn('Play style')).toBe(usual.styles.find((s) => s.style === realOptions.defaults.bot_style)!.label)
    await press('Add bot')
    expect(sent()).toEqual([
      { type: 'set_bot', seat: 1, bot: `${usual.name}@${realOptions.defaults.bot_style}`, faction: realOptions.factions[lobbyOpen.lobby.settings.ruleset][0].id },
    ])
    FakeSocket.last.receive(lobbyWithBot)
    await settle()
    // the example's bot is one the lobby does not offer
    const seated = lobbyWithBot.lobby.seats[1].bot!
    expect(realOptions.bots.map((b) => b.name)).not.toContain(seated)
    expect(seatItem(1).getByText(`${realOptions.bot_labels[seated]} bot`)).toBeTruthy()
  })

  it('offers the three levels under "Difficulty", and a play style only for the one that has styles', async () => {
    await lobby(lobbyOpen.lobby, { offered: realOptions })
    await press('Fill with a bot')
    expect(offeredIn('Difficulty')).toEqual(['Beginner', 'Medium', 'Hard'])
    expect(screen.queryByRole('group', { name: 'Play style' })).toBeTruthy()
    for (const level of ['Medium', 'Hard']) {
      await choose('Difficulty', level)
      expect(screen.queryByRole('group', { name: 'Play style' })).toBeNull()
    }
  })

  it('names a seated bot that is no longer offered by its label', async () => {
    await lobby(asHost(bot('habit')), { offered: realOptions })
    expect(seatItem(1).getByText('Habit bot')).toBeTruthy()
  })

  it('a bot with no play styles is asked for by its name', async () => {
    await lobby(asHost())
    await press('Fill with a bot')
    await choose('Difficulty', DRIFTER.label)
    expect(screen.queryByRole('group', { name: 'Play style' })).toBeNull()
    await press('Add bot')
    expect(sent()).toEqual([{ type: 'set_bot', seat: 1, bot: DRIFTER.name, faction: FACTIONS[0].id }])
  })

  it('a guest gets no bot or remove controls', async () => {
    await lobby(lobbyOf([person('Ada', false, true), empty], false))
    expect(screen.queryByRole('button', { name: 'Fill with a bot' })).toBeNull()
    expect(screen.queryByRole('button', { name: /remove/i })).toBeNull()
  })

  it('only the host can remove the other player', async () => {
    await lobby(asHost(bot('cadet@bold')))
    expect(seatItem(1).getByText('Trainee bot, bold')).toBeTruthy()
    expect(seatItem(1).getByText(FACTIONS[0].name)).toBeTruthy()
    expect(seatItem(0).queryByRole('button', { name: /remove/i })).toBeNull() // never yourself
    await press('Remove Trainee bot, bold')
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

describe('Lobby: keyboard focus in the bot form', () => {
  it('opening the form moves focus to its first control, cancelling moves it back to the button', async () => {
    await lobby(asHost())
    await press('Fill with a bot')
    await settle()
    expect(document.activeElement).toBe(radios('Difficulty').find((radio) => radio.checked))
    await press('Cancel')
    await settle()
    expect(document.activeElement).toBe(screen.getByRole('button', { name: 'Fill with a bot' }))
  })
})

describe('Lobby: one message at a time', () => {
  const button = (name: string | RegExp) => screen.getByRole('button', { name }) as HTMLButtonElement

  it('a double click on "Add bot" sends once, and the button waits for the answer', async () => {
    await lobby(asHost())
    await press('Fill with a bot')
    const form = screen.getByRole('form', { name: 'Fill this seat with a bot' })
    fireEvent.submit(form) // twice before the page has drawn anything
    fireEvent.submit(form)
    await settle()
    expect(sent()).toHaveLength(1)
    expect(button('Add bot').disabled).toBe(true)
    await press('Add bot')
    expect(sent()).toHaveLength(1)
  })

  it('the next lobby message ends the wait', async () => {
    await lobby(asHost())
    await press('Fill with a bot')
    await press('Add bot')
    expect(button('Add bot').disabled).toBe(true)
    FakeSocket.last.receive({ type: 'lobby', lobby: asHost() })
    await settle()
    expect(button('Add bot').disabled).toBe(false)
    await press('Add bot')
    expect(sent()).toHaveLength(2)
  })

  it('a refusal ends the wait', async () => {
    await lobby(asHost())
    await press('Fill with a bot')
    await press('Add bot')
    FakeSocket.last.receive({ type: 'error', message: 'No Eastern Fleet ship fits within 90 points.' })
    await settle()
    expect(button('Add bot').disabled).toBe(false)
  })

  it('with no answer at all the wait ends by itself', async () => {
    await lobby(asHost())
    await press('Fill with a bot')
    await press('Add bot')
    await vi.advanceTimersByTimeAsync(SEND_PENDING_MS - 1)
    expect(button('Add bot').disabled).toBe(true)
    await vi.advanceTimersByTimeAsync(1)
    expect(button('Add bot').disabled).toBe(false)
  })

  it('a double click on "Remove" sends once', async () => {
    await lobby(asHost(bot('cadet@bold')))
    const remove = button(/^Remove /)
    remove.click() // twice before the page has drawn anything
    remove.click()
    await settle()
    expect(sent()).toEqual([{ type: 'remove_player', seat: 1 }])
    expect(remove.disabled).toBe(true)
    FakeSocket.last.receive({ type: 'lobby', lobby: asHost(bot('cadet@bold')) })
    await settle()
    expect(button(/^Remove /).disabled).toBe(false)
  })
})

describe('Lobby: what the page says', () => {
  it('a failure to ask what the server offers is an alert', async () => {
    const sentence = 'The server is being updated.'
    installFakeApi({ '/options': { status: 503, body: { error: sentence } } })
    enter(SEAT)
    render(Lobby, { connection: get(connection)! })
    FakeSocket.last.open()
    FakeSocket.last.receive({ type: 'lobby', lobby: asHost() })
    await settle()
    await press('Fill with a bot')
    await settle()
    expect(screen.getByRole('alert').textContent).toBe(sentence)
  })

  it('says so when the server has no bots, instead of waiting for them', async () => {
    await lobby(asHost(), { offered: { ...OPTIONS, bots: [] } })
    expect(seatItem(1).getByText(/no bots/i)).toBeTruthy()
    expect(screen.queryByRole('button', { name: 'Fill with a bot' })).toBeNull()
    expect(screen.queryByText(/asking the game server/i)).toBeNull()
  })

  it('the copy confirmation goes away after a while, and a second copy is announced again', async () => {
    vi.stubGlobal('navigator', { clipboard: { writeText: vi.fn(async () => {}) } })
    await lobby(asHost())
    const note = screen.getByRole('status', { name: 'Copying the link' })
    await press('Copy invite link')
    await settle()
    expect(note.textContent).toMatch(/copied/i)
    await vi.advanceTimersByTimeAsync(COPY_NOTE_MS - 1)
    expect(note.textContent).toMatch(/copied/i)
    // A second copy while the sentence still shows: the sentence is put in anew, so it is read out again.
    let changes = 0
    const watcher = new MutationObserver((records) => (changes += records.length))
    watcher.observe(note, { childList: true, characterData: true, subtree: true })
    await press('Copy invite link')
    await settle()
    watcher.disconnect()
    expect(changes).toBeGreaterThan(0)
    expect(note.textContent).toMatch(/copied/i)
    // The delay counts from the last copy.
    await vi.advanceTimersByTimeAsync(COPY_NOTE_MS - 1)
    expect(note.textContent).toMatch(/copied/i)
    await vi.advanceTimersByTimeAsync(1)
    await settle()
    expect(note.textContent).toBe('')
  })

  it('says that a message was not sent, until the connection is open again', async () => {
    await lobby(asHost(), { open: false })
    await press('Fill with a bot')
    fireEvent.submit(screen.getByRole('form', { name: 'Fill this seat with a bot' })) // Enter does not need the button
    await settle()
    expect(sent()).toEqual([])
    expect(screen.getByRole('alert').textContent).toBe(TEXT.notSent)
    FakeSocket.last.open()
    await settle()
    expect(screen.queryByRole('alert')).toBeNull()
    expect((screen.getByRole('button', { name: 'Add bot' }) as HTMLButtonElement).disabled).toBe(false)
  })

  it('the host tag is on the host\'s seat for the host and for a guest', async () => {
    await lobby(asGuest())
    expect(seatItem(0).queryByText('Host')).toBeTruthy()
    expect(seatItem(1).queryByText('Host')).toBeNull()
    expect(seatItem(1).queryByText('You')).toBeTruthy()
  })

  it('the host tag goes by the server\'s `host` flag, not by which seat comes first', async () => {
    // No server seats the host second; a made-up lobby that does shows the page has no rule of its own.
    await lobby(lobbyOf([person('Grace', true), person('Ada', false, true)], false))
    expect(seatItem(0).queryByText('Host')).toBeNull()
    expect(seatItem(1).queryByText('Host')).toBeTruthy()
  })

  it('the real server\'s lobbies carry the flag: the first seat is tagged for the host and for a bot\'s opponent', async () => {
    await lobby(lobbyWithBot.lobby)
    expect(lobbyWithBot.lobby.seats.map((seat) => seat.host)).toEqual([true, false])
    expect(seatItem(0).queryByText('Host')).toBeTruthy()
    expect(seatItem(1).queryByText('Host')).toBeNull()
  })
})
