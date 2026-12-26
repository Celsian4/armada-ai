import { render, screen } from '@testing-library/svelte'
import { tick } from 'svelte'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import App from './App.svelte'
import { TEXT, WS_CLOSE } from './config'
import { enter, leave } from './lib/session'
import { FakeSocket, installFakeSocket, removeFakeSocket, settle } from './testing/fakes'
import type { Lobby, Stage } from './lib/types'

const lobbyAt = (stage: Stage): Lobby => ({
  passcode: 'ABC234',
  stage,
  settings: { ruleset: 'rules', points_limit: 0, play_area: 'table', features: {}, move_seconds: null },
  seats: [],
  is_host: false,
  problems: [],
})
const heading = () => screen.getByRole('heading', { level: 1 }).textContent

beforeEach(() => {
  installFakeSocket()
  vi.stubGlobal('fetch', vi.fn(() => new Promise(() => {}))) // the home screen asks the server; never answered here
})
afterEach(() => {
  leave()
  removeFakeSocket()
})

describe('App', () => {
  it('shows the home screen when this browser is in no game', () => {
    render(App)
    expect(heading()).toBe('Armada')
  })

  it('shows the screen of each stage as the server announces it', async () => {
    enter({ passcode: 'ABC234', token: 't' })
    render(App)
    expect(heading()).toBe('Connecting to the game')
    expect(screen.getByRole('status').textContent).toContain(TEXT.status.connecting)
    FakeSocket.last.open()
    await tick()
    expect(screen.getByRole('status').textContent).toContain(TEXT.status.open)
    const expected: [Stage, string][] = [
      ['lobby', 'Game lobby'],
      ['fleets', 'Build your fleet'],
      ['setup', 'Deploy your fleet'],
      ['playing', 'Game table'],
      ['finished', 'After the battle'],
      ['ended_by_update', 'Game ended'],
    ]
    for (const [stage, name] of expected) {
      FakeSocket.last.receive({ type: 'lobby', lobby: lobbyAt(stage) })
      await tick()
      expect(heading(), stage).toBe(name)
    }
  })

  it('shows the server\'s sentence when the game was ended', async () => {
    enter({ passcode: 'ABC234', token: 't' })
    render(App)
    FakeSocket.last.open()
    FakeSocket.last.receive({ type: 'lobby', lobby: lobbyAt('fleets') })
    await settle()
    FakeSocket.last.receive({ type: 'ended', message: 'The host removed you from this game.' })
    await settle()
    expect(heading()).toBe('Removed from the game')
    expect(screen.getByText('The host removed you from this game.')).toBeTruthy()
    expect(document.activeElement).toBe(screen.getByRole('heading', { level: 1 }))
  })

  it('a game ended by an update offers a rematch, which takes both players back to fleet building', async () => {
    enter({ passcode: 'ABC234', token: 't' })
    render(App)
    FakeSocket.last.open()
    FakeSocket.last.receive({ type: 'lobby', lobby: lobbyAt('ended_by_update') })
    FakeSocket.last.receive({ type: 'ended', message: 'This game was ended by an update to the game. You can start a new one with a rematch.' })
    await settle()
    expect(heading()).toBe('Game ended')
    screen.getByRole('button', { name: 'Rematch' }).click()
    expect(FakeSocket.last.sent.map((text) => JSON.parse(text))).toEqual([{ type: 'rematch' }])
    FakeSocket.last.receive({ type: 'lobby', lobby: lobbyAt('fleets') }) // the server's answer
    await settle()
    expect(heading()).toBe('Build your fleet')
  })

  it('shows a refusal from the server', async () => {
    enter({ passcode: 'ABC234', token: 't' })
    render(App)
    FakeSocket.last.open()
    FakeSocket.last.receive({ type: 'error', message: 'It is not your turn.' })
    await tick()
    expect(screen.getByRole('alert').textContent).toBe('It is not your turn.')
  })

  it('goes home and says why when the seat is gone', async () => {
    enter({ passcode: 'ABC234', token: 't' })
    render(App)
    FakeSocket.last.drop(WS_CLOSE.noSeat)
    await tick()
    expect(heading()).toBe('Armada')
    expect(screen.getByRole('alert').textContent).toBe(TEXT.seatGone)
  })

  it('says so when the server refuses for too many passcode attempts, and stays in the game to try again later', async () => {
    enter({ passcode: 'ABC234', token: 't' })
    render(App)
    FakeSocket.last.drop(WS_CLOSE.tooManyAttempts)
    await tick()
    expect(heading()).toBe('Connecting to the game')
    expect(screen.getByRole('alert').textContent).toBe(TEXT.tooManyAttempts)
    expect(FakeSocket.instances).toHaveLength(1)
  })

  it('the leave button goes back to the home screen', async () => {
    enter({ passcode: 'ABC234', token: 't' })
    render(App)
    screen.getByRole('button', { name: 'Leave game' }).click()
    await tick()
    expect(heading()).toBe('Armada')
  })
})

const STAGES: Stage[] = ['lobby', 'fleets', 'setup', 'playing', 'finished', 'ended_by_update']

describe('App: landmarks', () => {
  const count = (selector: string) => document.querySelectorAll(selector).length

  it('the home screen has exactly one main landmark and one main heading', () => {
    render(App)
    expect(count('main')).toBe(1)
    expect(count('h1')).toBe(1)
    expect(document.querySelector('main')?.contains(document.querySelector('h1'))).toBe(true)
  })

  it('so has every screen of a game', async () => {
    enter({ passcode: 'ABC234', token: 't' })
    render(App)
    expect([count('main'), count('h1')], 'connecting').toEqual([1, 1])
    FakeSocket.last.open()
    for (const stage of STAGES) {
      FakeSocket.last.receive({ type: 'lobby', lobby: lobbyAt(stage) })
      await settle()
      expect([count('main'), count('h1')], stage).toEqual([1, 1])
      expect(document.querySelector('main')?.contains(document.querySelector('h1')), stage).toBe(true)
    }
  })
})

describe('App: keyboard focus follows the screen', () => {
  const mainHeading = () => screen.getByRole('heading', { level: 1 })

  it('does not take focus when the page first shows', async () => {
    render(App)
    await settle()
    expect(document.activeElement).toBe(document.body)
  })

  it('does not take focus when a reload comes back into a game', async () => {
    enter({ passcode: 'ABC234', token: 't' })
    render(App)
    await settle()
    expect(document.activeElement).toBe(document.body)
    FakeSocket.last.open()
    FakeSocket.last.receive({ type: 'lobby', lobby: lobbyAt('fleets') }) // the game as it stands: still the page's first screen
    await settle()
    expect(document.activeElement).toBe(document.body)
    FakeSocket.last.receive({ type: 'lobby', lobby: lobbyAt('setup') }) // from here on a new screen takes focus
    await settle()
    expect(document.activeElement).toBe(mainHeading())
  })

  it('moves focus to the main heading of each new screen', async () => {
    render(App)
    enter({ passcode: 'ABC234', token: 't' }) // as after "Create game" or "Join game"
    await settle()
    FakeSocket.last.open()
    for (const stage of STAGES) {
      FakeSocket.last.receive({ type: 'lobby', lobby: lobbyAt(stage) })
      await settle()
      expect(document.activeElement, stage).toBe(mainHeading())
      expect(mainHeading().getAttribute('tabindex'), stage).toBe('-1') // focusable from script, not a tab stop
    }
    leave()
    await settle()
    expect(mainHeading().textContent).toBe('Armada')
    expect(document.activeElement).toBe(mainHeading())
  })

  it('leaves focus alone when the server only sends news of the same stage', async () => {
    render(App)
    enter({ passcode: 'ABC234', token: 't' })
    FakeSocket.last.open()
    FakeSocket.last.receive({ type: 'lobby', lobby: lobbyAt('lobby') })
    await settle()
    const button = screen.getByRole('button', { name: 'Leave game' })
    button.focus()
    FakeSocket.last.receive({ type: 'lobby', lobby: { ...lobbyAt('lobby'), problems: ['Something new.'] } })
    FakeSocket.last.receive({ type: 'error', message: 'It is not your turn.' })
    await settle()
    expect(document.activeElement).toBe(button)
  })
})
