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
 * localStorage key of the games played from this browser (`RecentGame[]`, newest first), for the
 * home screen's list, and how many of them are kept.
 */
export const RECENT_GAMES_STORAGE_KEY = 'armada.recent'
export const RECENT_GAMES_MAX = 8

/** localStorage key of the display name last used, so it need not be typed again. */
export const PLAYER_NAME_STORAGE_KEY = 'armada.name'

/** The invite link's query parameter: `/?join=PASSCODE` opens the home screen with the passcode filled in. */
export const INVITE_PARAM = 'join'

/**
 * Which field of the home screen a refusal of the server is about, by a word of its sentence (the
 * server sends a sentence only, no field). A sentence that matches none is about the whole form.
 */
export const FIELD_OF_ERROR = {
  name: /\bname\b/i,
  passcode: /\bpasscode\b/i,
  points: /\bpoints\b/i,
  size: /\b(width|length)\b/i,
} as const

/** How long "Invite link copied." stays after a copy. */
export const COPY_NOTE_MS = 4000

/**
 * How long a control waits for the server's answer to a message it sent before it can be used
 * again. The answer (the game's new state, or a refusal) normally ends the wait long before this.
 */
export const SEND_PENDING_MS = 5000

/**
 * The edge colour (a `Panel` tone) that goes with each side's name, as the cards spell the sides.
 * A side this page does not know gets the plain tone; the side's name is always written out.
 */
export const SIDE_TONES: Readonly<Record<string, 'empire' | 'rebels'>> = {
  'Galactic Empire': 'empire',
  'Rebel Alliance': 'rebels',
}

/** The theme colour of each tone a side can have; `plain` (a side this page does not know) is the interface's own. */
const TONE_COLOURS = { empire: '--color-empire', rebels: '--color-rebels', plain: '--color-accent' } as const

/** A side's colour as a CSS value, for drawing in it (a ship's hull, the chosen side's button). */
export function sideColour(faction: string): string {
  return `var(${TONE_COLOURS[SIDE_TONES[faction] ?? 'plain']})`
}

/** The dice colours the theme has a look for (`DiePip`); any other is drawn striped, beside its name. */
export const DIE_COLOURS: readonly string[] = ['red', 'blue', 'black']

/** Unit conversion, for naming a play area as players do ("3 × 3 ft"). */
export const INCHES_PER_FOOT = 12

/** Unit conversion: the server's table is in millimetres, and players measure it in feet. */
export const MM_PER_INCH = 25.4

/**
 * The table's grid, in the game's own terms: tables are measured in whole feet (3 × 3, 6 × 3) and the
 * range ruler is one foot long, so a grid line every quarter foot divides every table evenly, and
 * every fourth line (drawn heavier) is one ruler's length from the last.
 */
export const TABLE_GRID = { linesPerFoot: 4 } as const

/**
 * Placing a ship during setup: how far one press moves or turns its ghost. The fine steps go with
 * Shift held. (Millimetres of the table and degrees; the server takes any pose and decides.)
 */
export const SETUP_STEPS = { nudgeMm: 10, nudgeFineMm: 1, rotateDeg: 15, rotateFineDeg: 1 } as const

/**
 * The keys that steer the ghost while the table has focus (`KeyboardEvent.key`, letters in lower
 * case). The arrows move it as the player sees the table.
 */
export const SETUP_KEYS = {
  rotateLeft: 'q',
  rotateRight: 'e',
  left: 'ArrowLeft',
  right: 'ArrowRight',
  up: 'ArrowUp',
  down: 'ArrowDown',
  place: 'Enter',
} as const

/**
 * The phases of a round in the order they are played, as the server names them (`scene.phase`:
 * `PHASE` in armada/rules/flow/*_phase.py) and as the phase tracker words them. A phase the page
 * does not know is shown by the server's own name.
 */
export const GAME_PHASES: readonly { id: string; label: string }[] = [
  { id: 'command', label: 'Command' },
  { id: 'ship', label: 'Ship' },
  { id: 'squadron', label: 'Squadron' },
  { id: 'status', label: 'Status' },
]

/**
 * Looking closer at the game table. `min` is the whole table and `max` how many times closer the
 * view may go; one press of a zoom button (or key) multiplies the zoom by `step`, one notch of the
 * wheel by `wheel`; an arrow key moves the view by `pan` of what is in sight. A pointer must move
 * `dragPx` before it drags the view, so a click on a ship stays a click. "Find on table" goes at
 * least `find` times closer.
 */
export const TABLE_ZOOM = { min: 1, max: 8, step: 1.5, wheel: 1.15, pan: 0.2, dragPx: 5, find: 3 } as const

/**
 * How near the left or right edge of the table (as a part of its width) a ship must be for its name
 * to be written from the ship's middle away from that edge, instead of centred on the ship: the
 * edge would cut a centred name off. (Up and down a name is always on the ship's side that is
 * farther from the table's edge.)
 */
export const TABLE_LABEL_ROOM = 0.3

/** The keys of the game table's view while the table has focus (`KeyboardEvent.key`). */
export const TABLE_KEYS = {
  zoomIn: ['+', '='],
  zoomOut: ['-', '_'],
  reset: ['0'],
  left: 'ArrowLeft',
  right: 'ArrowRight',
  up: 'ArrowUp',
  down: 'ArrowDown',
} as const

/**
 * Waits before each attempt to connect again after the live connection drops, in order;
 * the last one repeats. The list starts from the top again once the server has sent something
 * (an open alone is not enough: the server accepts a socket before it knows it can serve the seat).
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
  notSent: 'That was not sent: this page is not connected to the game server right now.',
  catalogMissing: 'Ship details could not be loaded: hull and shield limits are not shown.',
  status: {
    connecting: 'Connecting',
    open: 'Connected',
    closed: 'Not connected',
  },
} as const
