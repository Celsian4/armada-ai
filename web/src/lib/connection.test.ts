import { get } from 'svelte/store'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { RECONNECT_DELAYS_MS, TEXT, WS_CLOSE, WS_PATH } from '../config'
import { connect } from './connection'
import { FakeSocket, installFakeSocket, removeFakeSocket } from './testing'
import type { GameView, Lobby, Summary } from './types'

const gameView = { answered: 3, you: 0, seats: ['human', 'beginner'], scene: { round: 2 } } as unknown as GameView
const lobbyAt = (stage: Lobby['stage']) => ({ passcode: 'ABC234', stage, seats: [] }) as unknown as Lobby
const someSummary = { finished: true, winner: 1 } as unknown as Summary

beforeEach(installFakeSocket)
afterEach(removeFakeSocket)

describe('connect', () => {
  it('opens the live connection with the passcode and token', () => {
    const connection = connect('ABC234', 'secret token')
    const url = new URL(FakeSocket.last.url)
    expect(url.pathname).toBe(WS_PATH)
    expect(url.protocol).toBe('ws:')
    expect(url.searchParams.get('passcode')).toBe('ABC234')
    expect(url.searchParams.get('token')).toBe('secret token')
    expect(get(connection.status)).toBe('connecting')
    FakeSocket.last.open()
    expect(get(connection.status)).toBe('open')
  })

  it('a game message updates the game store', () => {
    const connection = connect('ABC234', 't')
    FakeSocket.last.open()
    expect(get(connection.game)).toBeNull()
    FakeSocket.last.receive({ type: 'game', view: gameView })
    expect(get(connection.game)).toEqual(gameView)
  })

  it('each kind of state message updates its own store', () => {
    const connection = connect('ABC234', 't')
    const socket = FakeSocket.last
    socket.open()
    socket.receive({ type: 'lobby', lobby: lobbyAt('playing') })
    socket.receive({ type: 'game', view: gameView })
    socket.receive({ type: 'thinking', player: 1 })
    expect(get(connection.lobby)).toEqual(lobbyAt('playing'))
    expect(get(connection.thinking)).toBe(1)
    const waitingOn = (player: number) =>
      ({ ...gameView, scene: { pending: { type: 'decision', player } } }) as unknown as GameView
    socket.receive({ type: 'game', view: waitingOn(1) })
    expect(get(connection.thinking)).toBe(1) // the bot has more to answer: no flicker between its answers
    socket.receive({ type: 'game', view: waitingOn(0) })
    expect(get(connection.thinking)).toBeNull() // the view now waits on someone else
    socket.receive({ type: 'thinking', player: 1 })
    socket.receive({ type: 'game', view: gameView }) // nothing pending (the game is over)
    expect(get(connection.thinking)).toBeNull()
    const result = { legal: false, reason: 'no', option_index: null, planned: null, tool: [], actual: null, differs: false }
    socket.receive({ type: 'preview', result })
    expect(get(connection.preview)).toEqual(result)
  })

  it('an error message sets lastError, and clearError forgets it', () => {
    const connection = connect('ABC234', 't')
    FakeSocket.last.open()
    FakeSocket.last.receive({ type: 'error', message: 'It is not your turn.' })
    expect(get(connection.lastError)).toBe('It is not your turn.')
    connection.clearError()
    expect(get(connection.lastError)).toBeNull()
  })

  it('a finished game whose rules changed sends a summary and no game', () => {
    const connection = connect('ABC234', 't')
    const socket = FakeSocket.last
    socket.open()
    socket.receive({ type: 'lobby', lobby: lobbyAt('finished') })
    socket.receive({ type: 'summary', summary: someSummary })
    expect(get(connection.summary)).toEqual(someSummary)
    expect(get(connection.game)).toBeNull()
  })

  it('an ended message is kept for the page to show', () => {
    const connection = connect('ABC234', 't')
    FakeSocket.last.open()
    FakeSocket.last.receive({ type: 'ended', message: 'This game was ended by an update.' })
    expect(get(connection.ended)).toBe('This game was ended by an update.')
  })

  it('a lobby in a new stage drops what belonged to the old stage', () => {
    const connection = connect('ABC234', 't')
    const socket = FakeSocket.last
    socket.open()
    socket.receive({ type: 'lobby', lobby: lobbyAt('finished') })
    socket.receive({ type: 'game', view: gameView })
    socket.receive({ type: 'summary', summary: someSummary })
    socket.receive({ type: 'error', message: 'old' })
    socket.receive({ type: 'lobby', lobby: lobbyAt('finished') }) // same stage (a reconnect): nothing dropped
    expect(get(connection.game)).toEqual(gameView)
    socket.receive({ type: 'lobby', lobby: lobbyAt('fleets') }) // a rematch
    expect(get(connection.game)).toBeNull()
    expect(get(connection.summary)).toBeNull()
    expect(get(connection.lastError)).toBeNull()
  })

  it('ignores what is not a message, and messages of a kind it does not know', () => {
    const connection = connect('ABC234', 't')
    const socket = FakeSocket.last
    socket.open()
    socket.receive('not json')
    socket.receive('[1, 2]')
    socket.receive('null')
    socket.receive(JSON.stringify({ type: 'from_the_future', anything: 1 }))
    socket.receive({ type: 'game', view: gameView })
    expect(get(connection.game)).toEqual(gameView)
    expect(get(connection.status)).toBe('open')
  })

  it('send writes JSON when open and sends nothing otherwise', () => {
    const connection = connect('ABC234', 't')
    const socket = FakeSocket.last
    expect(connection.send({ type: 'ready', ready: true })).toBe(false)
    socket.open()
    expect(connection.send({ type: 'ready', ready: true })).toBe(true)
    expect(socket.sent.map((text) => JSON.parse(text))).toEqual([{ type: 'ready', ready: true }])
  })

  it('a close triggers a reconnect after the first configured delay', () => {
    const connection = connect('ABC234', 't')
    FakeSocket.last.open()
    FakeSocket.last.drop()
    expect(get(connection.status)).toBe('connecting')
    vi.advanceTimersByTime(RECONNECT_DELAYS_MS[0] - 1)
    expect(FakeSocket.instances).toHaveLength(1)
    vi.advanceTimersByTime(1)
    expect(FakeSocket.instances).toHaveLength(2)
    expect(FakeSocket.last.url).toBe(FakeSocket.instances[0].url)
    FakeSocket.last.open()
    expect(get(connection.status)).toBe('open')
    expect(FakeSocket.last.sent).toEqual([]) // nothing is sent again: the server sends the state
  })

  it('keeps what it knew while it connects again', () => {
    const connection = connect('ABC234', 't')
    FakeSocket.last.open()
    FakeSocket.last.receive({ type: 'game', view: gameView })
    FakeSocket.last.drop(WS_CLOSE.tooSlow)
    expect(get(connection.game)).toEqual(gameView)
    vi.advanceTimersByTime(RECONNECT_DELAYS_MS[0])
    expect(FakeSocket.instances).toHaveLength(2)
  })

  it('uses the configured delays in order, repeats the last, and starts over after an open', () => {
    connect('ABC234', 't')
    FakeSocket.last.open()
    const extra = 2
    const expected = [...RECONNECT_DELAYS_MS, ...Array(extra).fill(RECONNECT_DELAYS_MS.at(-1))]
    for (const [attempt, delay] of expected.entries()) {
      FakeSocket.last.drop() // each new socket fails without ever opening
      vi.advanceTimersByTime(delay - 1)
      expect(FakeSocket.instances, `before delay ${attempt}`).toHaveLength(attempt + 1)
      vi.advanceTimersByTime(1)
      expect(FakeSocket.instances, `after delay ${attempt}`).toHaveLength(attempt + 2)
    }
    const before = FakeSocket.instances.length
    FakeSocket.last.open()
    FakeSocket.last.drop()
    vi.advanceTimersByTime(RECONNECT_DELAYS_MS[0])
    expect(FakeSocket.instances).toHaveLength(before + 1)
  })

  it('a close with the no-seat code does not reconnect and tells the caller', () => {
    const onNoSeat = vi.fn()
    const connection = connect('ABC234', 'wrong', { onNoSeat })
    FakeSocket.last.open()
    FakeSocket.last.drop(WS_CLOSE.noSeat)
    expect(get(connection.status)).toBe('closed')
    expect(onNoSeat).toHaveBeenCalledOnce()
    vi.advanceTimersByTime(RECONNECT_DELAYS_MS.reduce((a, b) => a + b) * 2)
    expect(FakeSocket.instances).toHaveLength(1)
  })

  it('a message too big for the server is reported, and the connection comes back', () => {
    const connection = connect('ABC234', 't')
    FakeSocket.last.open()
    FakeSocket.last.drop(WS_CLOSE.messageTooBig)
    expect(get(connection.lastError)).toBe(TEXT.messageTooBig)
    vi.advanceTimersByTime(RECONNECT_DELAYS_MS[0])
    expect(FakeSocket.instances).toHaveLength(2)
  })

  it('close ends it for good: no reconnect, and late events from the old socket are ignored', () => {
    const connection = connect('ABC234', 't')
    const socket = FakeSocket.last
    socket.open()
    connection.close()
    expect(socket.closedByPage).toBe(true)
    expect(get(connection.status)).toBe('closed')
    socket.drop()
    socket.receive({ type: 'game', view: gameView })
    vi.advanceTimersByTime(RECONNECT_DELAYS_MS.reduce((a, b) => a + b))
    expect(FakeSocket.instances).toHaveLength(1)
    expect(get(connection.game)).toBeNull()
    expect(get(connection.status)).toBe('closed')
  })

  it('close while waiting to connect again cancels the attempt', () => {
    const connection = connect('ABC234', 't')
    FakeSocket.last.drop()
    connection.close()
    vi.advanceTimersByTime(RECONNECT_DELAYS_MS.reduce((a, b) => a + b))
    expect(FakeSocket.instances).toHaveLength(1)
  })
})
