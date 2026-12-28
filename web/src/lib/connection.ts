/**
 * The live connection to one seat of one game.
 *
 * `connect(passcode, token)` opens a WebSocket and keeps Svelte stores of the last state the server
 * sent. The server sends a seat its whole current state whenever it connects, so after a drop the
 * page only connects again (waiting the delays of `RECONNECT_DELAYS_MS`) and sends nothing again.
 * The delays start over only once the server has sent something: it accepts a socket before it
 * knows that it can build the seat's state, so a socket that opens and is closed without a word
 * is one more failure, not a success.
 *
 * What the stores hold. `lobby` always, once connected. Then by stage: `setup` during setup; `game`
 * while playing; when finished `game` and `summary`, or `summary` alone when the rules changed
 * since the game was played (`game` stays null). `ended` is the server's sentence when the game was
 * ended by an update or the host removed this player. When the lobby's stage changes, everything
 * of the old stage is dropped; the server sends the new stage's state right after. One sentence outlasts it: a
 * setup that cannot be finished goes back to the fleets, and the server says why only in the `error` just before
 * that `lobby` message, so `lastError` then stays for the fleet screen to show.
 *
 * The battle log. The server sends each connection only the log lines it has not had yet (`view.log`, from
 * line `view.log_from` on); a new connection, and the first view of a new game, start from line 0. The
 * connection joins them here, the one place the log is kept, and the `game` store's view holds the whole log
 * (with `log_from` 0). The lines kept belong to the current socket only, so a reconnect starts afresh; they
 * outlast a change of stage (the game that finishes is the same game).
 *
 * The move timer. `clock` is that of the last `game` message with the moment it came (lib/clock.ts counts on from
 * there); null in a game without one. Without a connection nobody here knows how the clocks go on, so they stand
 * still where they were until the server's next `game` message.
 *
 * Too many passcode attempts from this address (close code `WS_CLOSE.tooManyAttempts`): `lastError` says so,
 * and the page connects again only after `RATE_LIMITED_RETRY_MS`. The sentence goes once the server speaks.
 *
 * The maneuver tool's previews. `preview` is the last `preview` sent on the current socket and what came of
 * it: waiting, the server's answer, or refused (an `error` came while it waited). The server answers in
 * order and its answer names the setting it is about, so an answer to an earlier setting that comes while a
 * later one waits is not taken for it. A preview belongs to the view it was asked about and to its socket: a
 * `game` message or a closed socket forgets it, and the tool asks again. `spotPreview` is the same for the spots of a
 * squadron being moved or placed (`preview_spot`).
 *
 * `status`: `connecting` (also while waiting to try again), `open`, or `closed` (for good: `close()`
 * was called or the server said this seat does not exist).
 */
import { type Readable, get, writable } from 'svelte/store'

import { RATE_LIMITED_RETRY_MS, RECONNECT_DELAYS_MS, TEXT, WS_CLOSE, WS_PATH } from '../config'
import { type ReceivedClock, stoppedClock } from './clock'
import { sameSetting } from './maneuver'
import type {
  ClientMessage,
  ConnectionStatus,
  CoursePreview,
  GameView,
  Lobby,
  PlayerIndex,
  ServerMessage,
  SetupView,
  SpotPreview,
  Summary,
} from './types'

export interface Connection {
  readonly lobby: Readable<Lobby | null>
  readonly setup: Readable<SetupView | null>
  readonly game: Readable<GameView | null>
  /** The move timer of the last `game` message and when it came; null in a game without one. */
  readonly clock: Readable<ReceivedClock | null>
  readonly summary: Readable<Summary | null>
  /** The server's sentence when the game was ended by an update, or the host removed this player. */
  readonly ended: Readable<string | null>
  /** The player whose bot is thinking, or null. */
  readonly thinking: Readable<PlayerIndex | null>
  /** The last `preview` message sent on this socket for this view, and its answer once it has come. */
  readonly preview: Readable<CoursePreview | null>
  /** As `preview`, of the last `preview_spot`. */
  readonly spotPreview: Readable<SpotPreview | null>
  /**
   * The last refusal, as a sentence for the player; stays until `clearError()` or a new stage (but for the one that
   * says why setup went back to the fleets).
   */
  readonly lastError: Readable<string | null>
  readonly status: Readable<ConnectionStatus>
  /** Send a message if the connection is open. False (and nothing sent, now or later) when it is not. */
  send(message: ClientMessage): boolean
  clearError(): void
  /** Stop for good. */
  close(): void
}

export interface ConnectOptions {
  /** Called once when the server says the seat does not exist (it will not connect again). */
  onNoSeat?: () => void
}

function socketAddress(passcode: string, token: string): string {
  const scheme = location.protocol === 'https:' ? 'wss:' : 'ws:'
  const query = new URLSearchParams({ passcode, token })
  return `${scheme}//${location.host}${WS_PATH}?${query}`
}

function parse(text: unknown): ServerMessage | null {
  if (typeof text !== 'string') return null
  try {
    const data: unknown = JSON.parse(text)
    const isMessage = typeof data === 'object' && data !== null && typeof (data as { type?: unknown }).type === 'string'
    return isMessage ? (data as ServerMessage) : null
  } catch {
    return null
  }
}

/** The player the view is waiting on for a decision, or null. */
function waitingOn(view: GameView): PlayerIndex | null {
  const pending = view.scene?.pending
  return pending?.type === 'decision' ? pending.player : null
}

export function connect(passcode: string, token: string, options: ConnectOptions = {}): Connection {
  const lobby = writable<Lobby | null>(null)
  const setup = writable<SetupView | null>(null)
  const game = writable<GameView | null>(null)
  const clock = writable<ReceivedClock | null>(null)
  const summary = writable<Summary | null>(null)
  const ended = writable<string | null>(null)
  const thinking = writable<PlayerIndex | null>(null)
  const preview = writable<CoursePreview | null>(null)
  const spotPreview = writable<SpotPreview | null>(null)
  const lastError = writable<string | null>(null)
  const status = writable<ConnectionStatus>('connecting')

  const address = socketAddress(passcode, token)
  let socket: WebSocket | null = null
  let retry: ReturnType<typeof setTimeout> | null = null
  let failures = 0 // closes since the server last sent anything
  let log: GameView['log'] = [] // the battle log this socket has been sent so far
  let done = false
  let justRefused = false // the message before this one was an `error`

  // The log lines are kept over a change of stage: the server goes on from the lines this socket has had while
  // the game is the same one (playing, then finished), and a new game's first view starts from line 0.
  function dropStageState(): void {
    const stores = [setup, game, clock, summary, ended, thinking, preview, spotPreview, lastError]
    for (const store of stores) store.set(null)
  }

  /**
   * The view with the whole log: its lines joined onto the ones before `log_from` (all of them when it is 0).
   * Lines this socket was never sent (a `log_from` past the lines kept: a server fault) are a gap: the lines
   * kept and the new ones are shown, with a warning in the console.
   */
  function withWholeLog(view: GameView): GameView {
    const from = typeof view.log_from === 'number' ? view.log_from : 0
    if (from > log.length) console.warn(`The battle log skips lines ${log.length} to ${from - 1}: they were never sent.`)
    log = from === 0 ? view.log : [...log.slice(0, from), ...view.log]
    return { ...view, log, log_from: 0 }
  }

  function stopClock(): void {
    const now = performance.now()
    clock.update((last) => last && { clock: stoppedClock(last.clock, last.receivedAt, now), receivedAt: now })
  }

  function receive(message: ServerMessage): void {
    switch (message.type) {
      case 'lobby':
        if (get(lobby) !== null && get(lobby)?.stage !== message.lobby.stage) {
          const back = get(lobby)?.stage === 'setup' && message.lobby.stage === 'fleets'
          const reason = back && justRefused ? get(lastError) : null
          dropStageState()
          lastError.set(reason)
        }
        lobby.set(message.lobby)
        break
      case 'setup':
        setup.set(message.setup)
        break
      case 'game':
        game.set(withWholeLog(message.view))
        clock.set(message.clock && { clock: message.clock, receivedAt: performance.now() })
        // A bot that is still to move stays "thinking" (the server says so again after each view,
        // and clearing in between would make the notice flicker); anything else ends it.
        if (get(thinking) !== waitingOn(message.view)) thinking.set(null)
        preview.set(null) // a preview belongs to the view it was asked for
        spotPreview.set(null)
        break
      case 'summary':
        summary.set(message.summary)
        break
      case 'ended':
        ended.set(message.message)
        break
      case 'thinking':
        thinking.set(message.player)
        break
      case 'preview': {
        // An answer to an earlier setting, while a later one waits, is not the later one's.
        const asked = get(preview)
        if (asked && asked.result === null && !asked.refused && !sameSetting(asked, message)) break
        preview.set({ clicks: message.clicks, side: message.side, result: message.result, refused: false })
        break
      }
      case 'preview_spot': {
        // As above: an answer about an older spot is dropped while a newer one waits.
        const { x, y, result } = message
        const asked = get(spotPreview)
        if (asked && asked.result === null && !asked.refused && !(asked.x === x && asked.y === y)) break
        spotPreview.set({ x, y, result, refused: false })
        break
      }
      case 'error': {
        lastError.set(message.message)
        // The server answers in order: a refusal while a preview waits may be the preview's (it then gets no answer).
        const asked = get(preview)
        if (asked && asked.result === null) preview.set({ ...asked, refused: true })
        const spot = get(spotPreview)
        if (spot && spot.result === null) spotPreview.set({ ...spot, refused: true })
        break
      }
      // Any other type is from a newer server than this page: ignored.
    }
    justRefused = message.type === 'error'
  }

  function open(): void {
    const mine = new WebSocket(address)
    socket = mine
    log = [] // a new socket is sent the whole log again
    justRefused = false
    // Events of a socket that is no longer the current one (closed by the page) are ignored.
    const current = () => socket === mine && !done
    mine.onopen = () => {
      if (!current()) return
      status.set('open')
    }
    mine.onmessage = (event: MessageEvent) => {
      if (!current()) return
      failures = 0 // the server spoke: this connection worked
      if (get(lastError) === TEXT.tooManyAttempts) lastError.set(null)
      const message = parse(event.data)
      if (message) receive(message)
    }
    mine.onclose = (event: CloseEvent) => {
      if (!current()) return
      socket = null
      preview.set(null) // what it waited for will not come on another socket
      spotPreview.set(null)
      stopClock()
      if (event.code === WS_CLOSE.noSeat) {
        done = true
        status.set('closed')
        options.onNoSeat?.()
        return
      }
      if (event.code === WS_CLOSE.messageTooBig) lastError.set(TEXT.messageTooBig)
      const limited = event.code === WS_CLOSE.tooManyAttempts
      if (limited) lastError.set(TEXT.tooManyAttempts)
      status.set('connecting')
      const delay = limited ? RATE_LIMITED_RETRY_MS : RECONNECT_DELAYS_MS[Math.min(failures, RECONNECT_DELAYS_MS.length - 1)]
      failures += 1
      retry = setTimeout(() => {
        retry = null
        open()
      }, delay)
    }
  }

  open()

  return {
    lobby,
    setup,
    game,
    clock,
    summary,
    ended,
    thinking,
    preview,
    spotPreview,
    lastError,
    status,
    send(message) {
      if (done || socket === null || get(status) !== 'open') return false
      socket.send(JSON.stringify(message))
      if (message.type === 'preview') preview.set({ clicks: message.clicks, side: message.side, result: null, refused: false })
      if (message.type === 'preview_spot') spotPreview.set({ x: message.x, y: message.y, result: null, refused: false })
      return true
    },
    clearError: () => lastError.set(null),
    close() {
      if (done) return
      done = true
      if (retry !== null) clearTimeout(retry)
      retry = null
      socket?.close()
      socket = null
      stopClock()
      status.set('closed')
    },
  }
}
