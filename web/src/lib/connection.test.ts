import { get } from 'svelte/store'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { RATE_LIMITED_RETRY_MS, RECONNECT_DELAYS_MS, TEXT, WS_CLOSE, WS_PATH, waitWords } from '../config'
import { connect } from './connection'
import { FakeSocket, installFakeSocket, removeFakeSocket } from '../testing/fakes'
import {
  gameDecision, gameOver, gameOverWhole, gameTimed, lobbyOpen, previewIllegal, previewLegal, previewSpotIllegal,
  previewSpotLegal, setup as fixtureSetup, summary,
} from './fixtures'
import type { GameView, Lobby, PendingDecision } from './types'

// What the real server sent (see fixtures/): a view that waits on a decision, and one of a game that is over.
const gameView: GameView = gameDecision.view
const overView: GameView = gameOver.view
const lobbyAt = (stage: Lobby['stage']): Lobby => ({ ...lobbyOpen.lobby, stage })
const someSummary = summary.summary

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
    FakeSocket.last.receive({ type: 'game', view: gameView, clock: null })
    expect(get(connection.game)).toEqual(gameView)
  })

  it('keeps the move timer of the last game message with the moment it came, by a clock that nobody can set', () => {
    const connection = connect('ABC234', 't')
    const socket = FakeSocket.last
    socket.open()
    expect(get(connection.clock)).toBeNull()
    vi.advanceTimersByTime(2500)
    const receivedAt = performance.now()
    socket.receive(gameTimed)
    vi.advanceTimersByTime(1000)
    vi.setSystemTime(0) // the player sets their own clock
    expect(get(connection.clock)).toEqual({ clock: gameTimed.clock, receivedAt })
    socket.receive({ type: 'game', view: gameView, clock: null })
    expect(get(connection.clock)).toBeNull()
  })

  it('the move timer stands still from the moment the connection is lost until the server speaks again', () => {
    const connection = connect('ABC234', 't')
    FakeSocket.last.open()
    FakeSocket.last.receive(gameTimed)
    vi.advanceTimersByTime(2000)
    FakeSocket.last.drop()
    const left = [gameTimed.clock!.left[0]! - 2, null]
    expect(get(connection.clock)?.clock).toEqual({ ...gameTimed.clock, left, running: null })
    vi.advanceTimersByTime(RECONNECT_DELAYS_MS[0])
    FakeSocket.last.open()
    expect(get(connection.clock)?.clock).toEqual({ ...gameTimed.clock, left, running: null })
    FakeSocket.last.receive(gameTimed)
    expect(get(connection.clock)?.clock).toEqual(gameTimed.clock)
  })

  it('the page closing the connection, or another stage, leaves no clock running', () => {
    const connection = connect('ABC234', 't')
    FakeSocket.last.open()
    FakeSocket.last.receive({ type: 'lobby', lobby: lobbyAt('playing') })
    FakeSocket.last.receive(gameTimed)
    FakeSocket.last.receive({ type: 'lobby', lobby: lobbyAt('finished') })
    expect(get(connection.clock)).toBeNull()
    FakeSocket.last.receive(gameTimed)
    connection.close()
    expect(get(connection.clock)?.clock.running).toBeNull()
  })

  it('each kind of state message updates its own store', () => {
    const connection = connect('ABC234', 't')
    const socket = FakeSocket.last
    socket.open()
    socket.receive({ type: 'lobby', lobby: lobbyAt('playing') })
    socket.receive({ type: 'game', view: gameView, clock: null })
    socket.receive({ type: 'thinking', player: 1 })
    expect(get(connection.lobby)).toEqual(lobbyAt('playing'))
    expect(get(connection.thinking)).toBe(1)
    const decision = gameView.scene.pending as PendingDecision
    const waitingOn = (player: number): GameView => ({
      ...gameView,
      scene: { ...gameView.scene, pending: { ...decision, player } },
    })
    socket.receive({ type: 'game', view: waitingOn(1), clock: null })
    expect(get(connection.thinking)).toBe(1) // the bot has more to answer: no flicker between its answers
    socket.receive({ type: 'game', view: waitingOn(0), clock: null })
    expect(get(connection.thinking)).toBeNull() // the view now waits on someone else
    socket.receive({ type: 'thinking', player: 1 })
    socket.receive({ type: 'game', view: overView, clock: null }) // nothing pending (the game is over)
    expect(get(connection.thinking)).toBeNull()
    socket.receive(previewIllegal)
    expect(get(connection.preview)).toEqual({ clicks: previewIllegal.clicks, side: previewIllegal.side, result: previewIllegal.result, refused: false })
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
    socket.receive({ type: 'game', view: gameView, clock: null })
    socket.receive({ type: 'summary', summary: someSummary })
    socket.receive({ type: 'error', message: 'old' })
    socket.receive({ type: 'lobby', lobby: lobbyAt('finished') }) // same stage (a reconnect): nothing dropped
    expect(get(connection.game)).toEqual(gameView)
    socket.receive({ type: 'lobby', lobby: lobbyAt('fleets') }) // a rematch
    expect(get(connection.game)).toBeNull()
    expect(get(connection.summary)).toBeNull()
    expect(get(connection.lastError)).toBeNull()
  })

  it('keeps the sentence that says why setup went back to the fleets, and no older refusal', () => {
    const connection = connect('ABC234', 't')
    const socket = FakeSocket.last
    socket.open()
    socket.receive({ type: 'lobby', lobby: lobbyAt('setup') })
    socket.receive({ type: 'error', message: 'There is no room left, so it starts again from the fleets.' })
    socket.receive({ type: 'lobby', lobby: lobbyAt('fleets') })
    expect(get(connection.lastError)).toBe('There is no room left, so it starts again from the fleets.')
    socket.receive({ type: 'lobby', lobby: lobbyAt('fleets') }) // news of the other player
    expect(get(connection.lastError)).not.toBeNull()

    socket.receive({ type: 'lobby', lobby: lobbyAt('setup') }) // both ready again
    expect(get(connection.lastError)).toBeNull()
    socket.receive({ type: 'error', message: 'That overlaps the station.' })
    socket.receive({ type: 'setup', setup: fixtureSetup.setup }) // the setup went on: the refusal is no reason
    socket.receive({ type: 'lobby', lobby: lobbyAt('fleets') })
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
    socket.receive({ type: 'game', view: gameView, clock: null })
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
    FakeSocket.last.receive({ type: 'game', view: gameView, clock: null })
    FakeSocket.last.drop(WS_CLOSE.tooSlow)
    expect(get(connection.game)).toEqual(gameView)
    vi.advanceTimersByTime(RECONNECT_DELAYS_MS[0])
    expect(FakeSocket.instances).toHaveLength(2)
  })

  /** Drop the newest socket again and again and check that each new attempt waits the next delay of `expected`. */
  function expectDelays(expected: number[], beforeEachDrop: () => void = () => {}): void {
    for (const [attempt, delay] of expected.entries()) {
      const sockets = FakeSocket.instances.length
      beforeEachDrop()
      FakeSocket.last.drop()
      vi.advanceTimersByTime(delay - 1)
      expect(FakeSocket.instances, `before delay ${attempt}`).toHaveLength(sockets)
      vi.advanceTimersByTime(1)
      expect(FakeSocket.instances, `after delay ${attempt}`).toHaveLength(sockets + 1)
    }
  }
  const allDelays = [...RECONNECT_DELAYS_MS, ...Array(2).fill(RECONNECT_DELAYS_MS.at(-1))]

  it('uses the configured delays in order, repeats the last, and starts over once the server has spoken', () => {
    connect('ABC234', 't')
    FakeSocket.last.open()
    expectDelays(allDelays) // each new socket fails without ever opening
    FakeSocket.last.open()
    FakeSocket.last.receive(lobbyOpen)
    expectDelays([RECONNECT_DELAYS_MS[0]])
  })

  it('a server that accepts the socket and closes it without a word is not asked any faster', () => {
    // The server accepts before it knows it can build the seat's state: an open alone is no success.
    const connection = connect('ABC234', 't')
    expectDelays(allDelays, () => {
      FakeSocket.last.open()
      expect(get(connection.status)).toBe('open')
    })
  })

  it('anything the server sends counts as it speaking, even what the page cannot read', () => {
    connect('ABC234', 't')
    FakeSocket.last.open()
    expectDelays(RECONNECT_DELAYS_MS.slice(0, 2))
    FakeSocket.last.open()
    FakeSocket.last.receive(JSON.stringify({ type: 'from_the_future' }))
    expectDelays([RECONNECT_DELAYS_MS[0]])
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
    socket.receive({ type: 'game', view: gameView, clock: null })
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

describe('the maneuver tool\'s previews', () => {
  const asked = { clicks: previewLegal.clicks, side: previewLegal.side }
  const other = { clicks: previewIllegal.clicks, side: previewIllegal.side }
  const ask = (connection: ReturnType<typeof connect>, setting: { clicks: number[]; side: string | null }) =>
    connection.send({ type: 'preview', ...setting })
  const opened = () => {
    const connection = connect('ABC234', 't')
    FakeSocket.last.open()
    FakeSocket.last.receive({ type: 'game', view: gameView, clock: null })
    return connection
  }

  it('keeps the setting asked about until its answer comes, then the answer with it', () => {
    const connection = opened()
    expect(ask(connection, asked)).toBe(true)
    expect(get(connection.preview)).toEqual({ ...asked, result: null, refused: false })
    FakeSocket.last.receive(previewLegal)
    expect(get(connection.preview)).toEqual({ ...asked, result: previewLegal.result, refused: false })
  })

  it('does not take the answer to an earlier setting for the one now waiting', () => {
    const connection = opened()
    ask(connection, other)
    ask(connection, asked)
    FakeSocket.last.receive(previewIllegal) // the first question's answer: the second still waits
    expect(get(connection.preview)).toEqual({ ...asked, result: null, refused: false })
    FakeSocket.last.receive(previewLegal)
    expect(get(connection.preview)?.result).toEqual(previewLegal.result)
  })

  it('a preview that was not sent is not waited for', () => {
    const connection = connect('ABC234', 't') // never opened
    expect(ask(connection, asked)).toBe(false)
    expect(get(connection.preview)).toBeNull()
  })

  it('a refusal while a preview waits marks it refused; one with no preview waiting leaves the answer alone', () => {
    const connection = opened()
    ask(connection, asked)
    FakeSocket.last.receive({ type: 'error', message: 'No course is being asked for.' })
    expect(get(connection.preview)).toEqual({ ...asked, result: null, refused: true })
    expect(get(connection.lastError)).toBe('No course is being asked for.')
    ask(connection, asked)
    FakeSocket.last.receive(previewLegal)
    FakeSocket.last.receive({ type: 'error', message: 'Something else.' })
    expect(get(connection.preview)).toEqual({ ...asked, result: previewLegal.result, refused: false })
  })

  it('a new view, and a closed socket, forget the preview: what was asked will not be answered for this view', () => {
    const connection = opened()
    ask(connection, asked)
    FakeSocket.last.receive(previewLegal)
    FakeSocket.last.receive({ type: 'game', view: gameView, clock: null }) // the same view, sent again
    expect(get(connection.preview)).toBeNull()
    ask(connection, asked)
    FakeSocket.last.drop()
    expect(get(connection.preview)).toBeNull()
  })
})

describe('the previews of a squadron\'s spot', () => {
  const asked = { x: previewSpotLegal.x, y: previewSpotLegal.y }
  const other = { x: previewSpotIllegal.x, y: previewSpotIllegal.y }
  const opened = () => {
    const connection = connect('ABC234', 't')
    FakeSocket.last.open()
    return connection
  }
  const waiting = { ...asked, result: null, refused: false }

  it('waits for the answer about the last spot asked: a late one about an older spot is dropped', () => {
    const connection = opened()
    connection.send({ type: 'preview_spot', ...other })
    connection.send({ type: 'preview_spot', ...asked })
    expect(get(connection.spotPreview)).toEqual(waiting)
    FakeSocket.last.receive(previewSpotIllegal)
    expect(get(connection.spotPreview)).toEqual(waiting)
    FakeSocket.last.receive(previewSpotLegal)
    expect(get(connection.spotPreview)).toEqual({ ...asked, result: previewSpotLegal.result, refused: false })
  })

  it('is marked when an error comes in its place, and leaves the maneuver tool\'s alone', () => {
    const connection = opened()
    connection.send({ type: 'preview_spot', ...asked })
    FakeSocket.last.receive({ type: 'error', message: 'No spot is being asked for.' })
    expect(get(connection.spotPreview)).toEqual({ ...waiting, refused: true })
    expect(get(connection.preview)).toBeNull()
  })

  it('is forgotten with a new view and with a closed socket', () => {
    const connection = opened()
    connection.send({ type: 'preview_spot', ...asked })
    FakeSocket.last.receive({ type: 'game', view: gameView, clock: null })
    expect(get(connection.spotPreview)).toBeNull()
    connection.send({ type: 'preview_spot', ...asked })
    FakeSocket.last.drop()
    expect(get(connection.spotPreview)).toBeNull()
  })
})

describe('the battle log', () => {
  // The whole log of a real game (a connection's first view), cut into the pieces a connection is sent.
  const whole = gameOverWhole.view.log
  const piece = (from: number, to: number = whole.length): GameView => ({ ...gameOverWhole.view, log: whole.slice(from, to), log_from: from })
  const logOf = (connection: ReturnType<typeof connect>) => get(connection.game)?.log

  it('joins the lines of each view onto the log so far: the game store holds the whole log', () => {
    expect(whole.length).toBeGreaterThan(30)
    const connection = connect('ABC234', 't')
    FakeSocket.last.open()
    FakeSocket.last.receive({ type: 'game', view: piece(0, 10), clock: null })
    expect(logOf(connection)).toEqual(whole.slice(0, 10))
    FakeSocket.last.receive({ type: 'game', view: piece(10, 25), clock: null })
    expect(logOf(connection)).toEqual(whole.slice(0, 25))
    FakeSocket.last.receive({ type: 'game', view: piece(25, 25), clock: null }) // a view that adds no line
    FakeSocket.last.receive({ type: 'game', view: piece(25), clock: null })
    expect(logOf(connection)).toEqual(whole)
    expect(get(connection.game)?.log_from).toBe(0) // the store's log is all of it
  })

  it('lines from before the end of the log so far replace what follows them', () => {
    const connection = connect('ABC234', 't')
    FakeSocket.last.open()
    FakeSocket.last.receive({ type: 'game', view: piece(0, 20), clock: null })
    FakeSocket.last.receive({ type: 'game', view: piece(15, 30), clock: null })
    expect(logOf(connection)).toEqual(whole.slice(0, 30))
  })

  it('a view whose log starts at 0 replaces the log: a new connection, a new game', () => {
    const connection = connect('ABC234', 't')
    FakeSocket.last.open()
    FakeSocket.last.receive({ type: 'game', view: piece(0, 20), clock: null })
    FakeSocket.last.receive({ type: 'game', view: piece(0, 5), clock: null })
    expect(logOf(connection)).toEqual(whole.slice(0, 5))

    FakeSocket.last.drop() // connecting again: the server sends the whole log again
    vi.advanceTimersByTime(RECONNECT_DELAYS_MS[0])
    FakeSocket.last.open()
    FakeSocket.last.receive({ type: 'game', view: piece(0, 12), clock: null })
    expect(logOf(connection)).toEqual(whole.slice(0, 12))

    FakeSocket.last.receive({ type: 'lobby', lobby: lobbyAt('playing') })
    FakeSocket.last.receive({ type: 'lobby', lobby: lobbyAt('fleets') }) // a rematch
    FakeSocket.last.receive({ type: 'lobby', lobby: lobbyAt('playing') })
    FakeSocket.last.receive({ type: 'game', view: piece(0, 3), clock: null })
    expect(logOf(connection)).toEqual(whole.slice(0, 3))
  })

  it('keeps the log when the game finishes: the server goes on from the lines this socket has had', () => {
    const warn = vi.spyOn(console, 'warn').mockImplementation(() => undefined)
    const connection = connect('ABC234', 't')
    FakeSocket.last.open()
    FakeSocket.last.receive({ type: 'lobby', lobby: lobbyAt('playing') })
    FakeSocket.last.receive({ type: 'game', view: piece(0, 20), clock: null })
    FakeSocket.last.receive({ type: 'lobby', lobby: lobbyAt('finished') }) // the same game, over
    FakeSocket.last.receive({ type: 'game', view: piece(20), clock: null })
    expect(logOf(connection)).toEqual(whole)
    expect(warn).not.toHaveBeenCalled()
    warn.mockRestore()
  })

  it('never joins lines of a connection onto those of the one before it', () => {
    const warn = vi.spyOn(console, 'warn').mockImplementation(() => undefined)
    const connection = connect('ABC234', 't')
    FakeSocket.last.open()
    FakeSocket.last.receive({ type: 'game', view: piece(0, 20), clock: null })
    FakeSocket.last.drop()
    vi.advanceTimersByTime(RECONNECT_DELAYS_MS[0])
    FakeSocket.last.open()
    FakeSocket.last.receive({ type: 'game', view: piece(20, 30), clock: null }) // not what the server does; the old lines are not kept
    expect(logOf(connection)).toEqual(whole.slice(20, 30))
    expect(warn).toHaveBeenCalledOnce()
    warn.mockRestore()
  })

  it('a view that starts past the lines kept is a gap: what was kept stays, the new lines follow, and it is logged', () => {
    const warn = vi.spyOn(console, 'warn').mockImplementation(() => undefined)
    const connection = connect('ABC234', 't')
    FakeSocket.last.open()
    FakeSocket.last.receive({ type: 'game', view: piece(0, 10), clock: null })
    expect(warn).not.toHaveBeenCalled()
    FakeSocket.last.receive({ type: 'game', view: piece(15, 20), clock: null }) // lines 10 to 14 never came
    expect(logOf(connection)).toEqual([...whole.slice(0, 10), ...whole.slice(15, 20)])
    expect(warn).toHaveBeenCalledOnce()
    expect(String(warn.mock.calls[0][0])).toContain('10 to 14')
    warn.mockRestore()
  })
})

describe('too many passcode attempts (close code 4429)', () => {
  it('words a wait as a person would', () => {
    expect([60000, 120000, 30000, 1000, 90000].map(waitWords)).toEqual(['a minute', '2 minutes', '30 seconds', 'a second', '90 seconds'])
  })

  it('says so in a sentence and waits a long time before it connects again', () => {
    const connection = connect('ABC234', 't')
    FakeSocket.last.open()
    FakeSocket.last.drop(WS_CLOSE.tooManyAttempts)
    expect(get(connection.lastError)).toBe(TEXT.tooManyAttempts)
    expect(TEXT.tooManyAttempts).toContain(`try again in ${waitWords(RATE_LIMITED_RETRY_MS)}.`) // the wait it really waits
    expect(get(connection.status)).toBe('connecting')
    expect(RATE_LIMITED_RETRY_MS).toBeGreaterThan(Math.max(...RECONNECT_DELAYS_MS))
    vi.advanceTimersByTime(RATE_LIMITED_RETRY_MS - 1)
    expect(FakeSocket.instances).toHaveLength(1) // not one attempt in between
    vi.advanceTimersByTime(1)
    expect(FakeSocket.instances).toHaveLength(2)
  })

  it('keeps waiting that long while the server keeps refusing, and forgets the sentence once it answers', () => {
    const connection = connect('ABC234', 't')
    for (let attempt = 1; attempt <= 3; attempt += 1) {
      FakeSocket.last.drop(WS_CLOSE.tooManyAttempts)
      vi.advanceTimersByTime(RATE_LIMITED_RETRY_MS - 1)
      expect(FakeSocket.instances).toHaveLength(attempt)
      vi.advanceTimersByTime(1)
    }
    FakeSocket.last.open()
    expect(get(connection.lastError)).toBe(TEXT.tooManyAttempts)
    FakeSocket.last.receive(lobbyOpen)
    expect(get(connection.lastError)).toBeNull()
  })

  it('a refusal of the server that came after it stays', () => {
    const connection = connect('ABC234', 't')
    FakeSocket.last.drop(WS_CLOSE.tooManyAttempts)
    vi.advanceTimersByTime(RATE_LIMITED_RETRY_MS)
    FakeSocket.last.open()
    FakeSocket.last.receive({ type: 'error', message: 'It is not your turn.' })
    expect(get(connection.lastError)).toBe('It is not your turn.')
  })
})

