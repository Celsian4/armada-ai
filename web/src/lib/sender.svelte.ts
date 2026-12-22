/**
 * Sending a message of the player's to the game server, one at a time.
 *
 * `sender(() => connection)`, called while a screen is set up, gives `send(message)` and two things
 * to show: `pending` (a message was sent and the server has not answered yet: disable the control,
 * so a second click does not send again) and `notSent` (the last message could not be sent because
 * the page is not connected: say so with `TEXT.notSent`).
 *
 * The wait ends when the server answers, which it does to every message with the game's new state
 * (a `lobby` message, or the stage's own: `setup`, `game`, `summary`) or with a refusal (an
 * `error`), or after `SEND_PENDING_MS` if no answer comes; `unanswered` then says that it ended that
 * way, until the next message goes out or the server is heard from (so a page that asks by itself
 * can stop asking instead of sending the same question twice).
 * While waiting, `send` sends nothing and returns false. `notSent` clears when the connection is
 * open again. A send clears the last refusal first (`connection.clearError()`).
 */
import { SEND_PENDING_MS } from '../config'
import type { Connection } from './connection'
import type { ClientMessage } from './types'

export interface Sender {
  /** True when the message went out. False when it did not: still waiting for an answer, or not connected. */
  send(message: ClientMessage): boolean
  readonly pending: boolean
  readonly notSent: boolean
  /** The last wait ended because no answer came in time, and nothing has been heard or sent since. */
  readonly unanswered: boolean
}

export function sender(connection: () => Connection): Sender {
  let pending = $state(false)
  let notSent = $state(false)
  let unanswered = $state(false)
  let timer: ReturnType<typeof setTimeout> | null = null

  function answered(): void {
    pending = false
    unanswered = false
    if (timer !== null) clearTimeout(timer)
    timer = null
  }

  $effect(() => {
    const { lobby, setup, game, summary, lastError, status } = connection()
    const stops = [
      // Any news of the game's state is the answer: which message it is depends on the stage.
      ...[lobby, setup, game, summary].map((state) => state.subscribe(answered)),
      lastError.subscribe((sentence) => {
        if (sentence !== null) answered()
      }),
      status.subscribe((now) => {
        if (now === 'open') notSent = false
      }),
    ]
    return () => {
      for (const stop of stops) stop()
      answered()
    }
  })

  return {
    send(message) {
      if (pending) return false
      const live = connection()
      live.clearError()
      const sent = live.send(message)
      notSent = !sent
      unanswered = false
      if (sent) {
        pending = true
        timer = setTimeout(() => {
          answered()
          unanswered = true
        }, SEND_PENDING_MS)
      }
      return sent
    },
    get pending() {
      return pending
    },
    get notSent() {
      return notSent
    },
    get unanswered() {
      return unanswered
    },
  }
}
