/**
 * The server's HTTP API: what a new game can be set to, the card catalog, creating and joining a game.
 *
 * Every call either resolves with the server's answer or rejects with an `ApiError` whose `message`
 * is a sentence for the player: the server's own (`{error: sentence}`) when it gave one.
 */
import { API_PATH, HTTP_ERROR_KINDS, TEXT } from '../config'
import type { Catalog, NewSettings, Options, Replay, Seat } from './types'

/**
 * Why a call failed: the server refused it (`refused`: the input is wrong; `not_found`: no such game;
 * `rate_limited`: too many attempts, wait; `too_large`), the server failed (`server`), or there was
 * no answer at all (`network`).
 */
export type ApiErrorKind = (typeof HTTP_ERROR_KINDS)[keyof typeof HTTP_ERROR_KINDS] | 'server' | 'network'

export class ApiError extends Error {
  readonly kind: ApiErrorKind
  /** The HTTP status, or null when there was no answer. */
  readonly status: number | null

  constructor(kind: ApiErrorKind, status: number | null, sentence: string) {
    super(sentence)
    this.name = 'ApiError'
    this.kind = kind
    this.status = status
  }
}

function kindOf(status: number): ApiErrorKind {
  return (HTTP_ERROR_KINDS as Record<number, ApiErrorKind>)[status] ?? 'server'
}

function sentenceIn(body: unknown): string | null {
  if (typeof body !== 'object' || body === null) return null
  const sentence = (body as { error?: unknown }).error
  return typeof sentence === 'string' && sentence ? sentence : null
}

async function call<T>(path: string, body?: unknown): Promise<T> {
  let response: Response
  try {
    response = await fetch(
      `${API_PATH}${path}`,
      body === undefined
        ? undefined
        : { method: 'POST', headers: { 'Content-Type': 'application/json' }, body: JSON.stringify(body) },
    )
  } catch {
    throw new ApiError('network', null, TEXT.noAnswer)
  }
  let data: unknown
  let readable = true
  try {
    data = await response.json()
  } catch {
    readable = false
  }
  if (!response.ok) throw new ApiError(kindOf(response.status), response.status, sentenceIn(data) ?? TEXT.badAnswer)
  if (!readable) throw new ApiError('server', response.status, TEXT.badAnswer)
  return data as T
}

export const api = {
  options: (): Promise<Options> => call('/options'),
  catalog: (): Promise<Catalog> => call('/catalog'),
  /** Start a game as its host. The answer is the host's seat: give it to `enter`. */
  createLobby: (settings: NewSettings, name: string): Promise<Seat> => call('/lobbies', { name, settings }),
  /** Take the open seat of the game with that passcode (typed any way: the server tidies it). */
  join: (passcode: string, name: string): Promise<Seat> => call('/join', { passcode, name }),
  /**
   * A finished game step by step, for a player seated in it. Refused (`refused`, with the server's
   * sentence) while the game is not over or when it can no longer be replayed. The seat's token goes
   * in the body, never in the address.
   */
  replay: (passcode: string, token: string): Promise<Replay> => call('/replay', { passcode, token }),
}
