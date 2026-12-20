/**
 * Front-end-only values: addresses, timings, storage keys and the page's own sentences.
 *
 * Anything the server decides (point presets, passcode length, name length, bots) comes from
 * `api.options()` and is not repeated here. Everything that is drawn (colours, fonts, sizes,
 * spacing, durations) lives in theme.css.
 */

/** Where the server answers, relative to the page's own address. */
export const API_PATH = '/api'
export const WS_PATH = '/ws'

/** localStorage key of the saved seat (`{passcode, token}`), so a reload rejoins the game. */
export const SEAT_STORAGE_KEY = 'armada.seat'

/**
 * Waits before each attempt to connect again after the live connection drops, in order;
 * the last one repeats. A connection that opens starts the list from the top again.
 */
export const RECONNECT_DELAYS_MS: readonly number[] = [500, 1000, 2000, 5000, 10000]

/** WebSocket close codes the server uses (constants in armada/web/app.py). */
export const WS_CLOSE = {
  /** Unknown passcode or token, or the host removed the player: connecting again cannot work. */
  noSeat: 4401,
  /** The browser fell too far behind; connecting again gets the current state. */
  tooSlow: 1013,
  /** A message larger than the server takes. */
  messageTooBig: 1009,
} as const

/** HTTP statuses of the API's refusals, by the kind of `ApiError` they become. */
export const HTTP_ERROR_KINDS = {
  400: 'refused',
  404: 'not_found',
  413: 'too_large',
  429: 'rate_limited',
} as const

/** Names of the theme's motion tokens, for code that animates from script instead of CSS. */
export const MOTION_TOKENS = {
  duration: '--motion-duration',
  durationSlow: '--motion-duration-slow',
  easeOut: '--ease-out',
  easeInOut: '--ease-in-out',
} as const

/** Sentences the page itself says (the server's own sentences arrive in its messages). */
export const TEXT = {
  noAnswer: 'The game server did not answer. Check your connection and try again.',
  badAnswer: 'The game server gave an answer this page does not understand. Try again.',
  seatGone: 'Your seat in that game is no longer there. Join again with the passcode.',
  messageTooBig: 'That message was too large for the server.',
  status: {
    connecting: 'Connecting',
    open: 'Connected',
    closed: 'Not connected',
  },
} as const
