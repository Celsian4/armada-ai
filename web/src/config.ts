/**
 * Front-end-only values: addresses, timings, storage keys and the page's own sentences.
 *
 * Anything the server decides (point presets, passcode length, name length, bots) comes from
 * `api.options()` and is not repeated here. Everything that is drawn (colours, fonts, sizes,
 * spacing, durations) lives in theme.css.
 */
import type { Tone } from './lib/table'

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
  timer: /\bmove timer\b/i,
} as const

/**
 * A damage card's text, in CSS pixels: how close to the window's edge it may come, and how far an arrow key
 * scrolls it where the window is too low for all of it.
 */
export const CARD_POPUP = { edgePx: 8, scrollPx: 40 } as const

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
export const SIDE_TONES: Readonly<Record<string, Exclude<Tone, 'plain'>>> = {
  'Galactic Empire': 'empire',
  'Rebel Alliance': 'rebels',
  'Galactic Republic': 'republic',
  'Separatist Alliance': 'separatists',
}

/** The theme colour of each tone a side can have; `plain` (a side this page does not know) is the interface's own. */
const TONE_COLOURS = {
  empire: '--color-empire',
  rebels: '--color-rebels',
  republic: '--color-republic',
  separatists: '--color-separatists',
  plain: '--color-accent',
} as const

/** A side's colour as a CSS value, for drawing in it (a ship's hull, the chosen side's button). */
export function sideColour(faction: string): string {
  return `var(${TONE_COLOURS[SIDE_TONES[faction] ?? 'plain']})`
}

/** How many initials stand for a type of squadron that has no drawing: more would not fit on its base. */
export const TYPE_INITIALS_MAX = 3

/**
 * A squadron on the table (components/SquadronToken.svelte), as parts of its base's radius: the size of its two badges
 * (hull left, activated) and how far down and to the side of the middle they sit; then the height of the initials of
 * a type with no drawing, and of the number in a badge as a part of that badge's radius.
 */
export const SQUADRON_TOKEN = { badgeRadius: 0.4, badgeAside: 0.74, initials: 0.8, badgeText: 1.5 } as const

/**
 * The least a finger needs to hit, in CSS pixels: what is drawn smaller on the table (a squadron) takes a tap from
 * this wide around its middle. The theme's `--control-height` is the same length for buttons.
 */
export const TOUCH_TARGET_PX = 44

/** The rules' switch for squadrons (a game's `settings.features`): without it a fleet holds ships alone. */
export const SQUADRONS_FEATURE = 'squadrons'

/** The dice colours the theme has a look for (`DiePip`); any other is drawn striped, beside its name. */
export const DIE_COLOURS: readonly string[] = ['red', 'blue', 'black']

/** Unit conversion, for naming a play area as players do ("3 × 3 ft"). */
export const INCHES_PER_FOOT = 12

/** Unit conversion: the server gives the move timer in seconds, and players choose it in minutes. */
export const SECONDS_PER_MINUTE = 60

/** Unit conversion: the server's table is in millimetres, and players measure it in feet. */
export const MM_PER_INCH = 25.4

/**
 * The table's grid, in the game's own terms: tables are measured in whole feet (3 × 3, 6 × 3) and the
 * range ruler is one foot long, so a grid line every quarter foot divides every table evenly, and
 * every fourth line (drawn heavier) is one ruler's length from the last.
 */
export const TABLE_GRID = { linesPerFoot: 4 } as const

/**
 * Placing a ship or a squadron during setup: how far one press moves or turns its ghost. The fine steps go with
 * Shift held. `squadronGapMm` is how far beside a ship (or the squadron there before it) a squadron's ghost
 * starts. (Millimetres of the table and degrees; the server takes any pose and decides.)
 */
export const SETUP_STEPS = { nudgeMm: 10, nudgeFineMm: 1, rotateDeg: 15, rotateFineDeg: 1, squadronGapMm: 5 } as const

/**
 * Setting a squadron's spot at the game table (lib/spotTool.svelte.ts): how far an arrow key or button moves the
 * ghost, in millimetres (`fine` with Shift), and how near a mouse's click must be to a suggested spot to choose it,
 * in pixels of the screen (a finger's: half of `TOUCH_TARGET_PX`).
 */
export const SPOT_STEPS = { nudgeMm: 10, nudgeFineMm: 1, snapPx: 8 } as const

/** How often one spot is asked about (every `PREVIEW_DEBOUNCE_MS`) when the server answers with an error instead. */
export const SPOT_CHECK_TRIES = 3

/** The keys of the table and of the control while a squadron's spot is set; `confirm` on the table only. */
export const SPOT_KEYS = {
  left: 'ArrowLeft',
  right: 'ArrowRight',
  up: 'ArrowUp',
  down: 'ArrowDown',
  back: 'Escape',
  confirm: 'Enter',
} as const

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
 * Looking closer at the game table. `min` is the whole table and `max` how many times closer the
 * view may go; one press of a zoom button (or key) multiplies the zoom by `step`; an arrow key
 * moves the view by `pan` of what is in sight. A pointer must move `dragPx` before it drags the
 * view, so a click on a ship stays a click. "Find on table" goes at least `find` times closer.
 */
export const TABLE_ZOOM = { min: 1, max: 8, step: 1.5, pan: 0.2, dragPx: 5, find: 3 } as const
/**
 * The wheel over the game table zooms by how far it was turned: `perNotch` times closer for every
 * `notchPx` pixels of `deltaY` (one notch of a mouse wheel; a trackpad sends many small deltas and
 * so zooms smoothly). A wheel that counts in lines sends `linePx` pixels a line, one that counts in
 * pages `pagePx` a page. One event never zooms by more than `most` (a button's step).
 */
export const TABLE_WHEEL = { perNotch: 1.15, notchPx: 100, linePx: 100 / 3, pagePx: 300, most: TABLE_ZOOM.step } as const
/**
 * The one-column layout of the game table and of setup: below this width the side column goes
 * under the table and the page itself scrolls. A media query in a style cannot read a script's
 * constant or a custom property, so this is the one place the width is written: the screens ask
 * `matchMedia` (lib/media.svelte.ts) and set a `stacked` class their styles key on. Where the page
 * scrolls, the wheel over the table belongs to the page: zooming takes Ctrl or Cmd with the wheel
 * (or a pinch).
 */
export const TABLE_ONE_COLUMN_QUERY = '(max-width: 60rem)'
/**
 * How long a decision's control that has just come up takes no answer, in milliseconds. The
 * second click of a double click (or a key held down) lands where the answered control was a
 * moment ago: without this it would answer the next decision too, unseen and for good. A guard,
 * not an animation: it applies with reduced motion as well.
 */
export const DECISION_LOCKOUT_MS = 400
/**
 * How long the maneuver tool waits after the last click before it asks the server where that
 * course goes (a `preview`), in milliseconds: clicking through a joint's settings asks once, for
 * the setting the player stops at.
 */
export const PREVIEW_DEBOUNCE_MS = 150
/**
 * How near the left or right edge of the table (as a part of its width) a ship must be for its name
 * to be written from the ship's middle away from that edge, instead of centred on the ship: the
 * edge would cut a centred name off. (Up and down a name is always on the ship's side that is
 * farther from the table's edge.)
 */
export const TABLE_LABEL_ROOM = 0.3

/**
 * How many more seconds a message may give a clock of the move timer than the page has counted it down to, and the
 * same turn still go on (messages do not all take equally long). More than that is a new turn's full clock.
 */
export const CLOCK_JITTER_S = 1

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
 * The charts of the "After the battle" screen, in CSS pixels (a chart is drawn at the width it is
 * given, so its text is never scaled). `height` is the whole score chart, axis labels included;
 * `margin` is the room around its plot (left: the axis numbers; right: the labels at the line ends;
 * bottom: the round labels); `narrow` is the same for a chart narrower than `narrowBelow`, where
 * the end labels are the numbers alone. `yTicks` is about how many grid lines the value axis gets.
 * `marker` is the size of a point's mark (and of a legend's), `markerRing` the gap around it in the
 * panel's colour. Two end labels closer than `endLabelGap` are moved apart. A player's name is
 * written at a line's end when it has at most `endNameChars` letters (the legend names both), set
 * `endNameGap` (an SVG length) after the number.
 */
export const CHART = {
  height: 260,
  fallbackWidth: 640,
  margin: { top: 16, right: 112, bottom: 30, left: 40 },
  narrowBelow: 480,
  narrow: { right: 44, left: 34 },
  yTicks: 4,
  marker: 9,
  markerRing: 2,
  endLabelGap: 18,
  endLabelOffset: 12,
  endNameChars: 9,
  endNameGap: '0.4em',
  tickGap: 8,
} as const

/**
 * The speed dial's round gauge (components/SpeedDial.svelte), in its drawing's units: where speed 0
 * and the fastest speed sit (`sweep`, degrees clockwise from straight up), the radius of its face,
 * of the ring of numbers and of the hub, the needle's length and half its width at the hub, and
 * half the drawing's size.
 */
export const SPEED_GAUGE = {
  sweep: { from: -135, to: 135 },
  face: 56,
  numbers: 40,
  needle: 28,
  needleHalfWidth: 3,
  hub: 7,
  box: 60,
} as const

/**
 * The colour (a theme token) of each player's marks in a chart, by the tone of their side. Two
 * players may fly the same side: the second then takes `other` (or `last`, when the first already
 * has it), a dashed line and, as always, the other mark (lib/chart.ts `seriesLooks`).
 */
export const CHART_COLOURS = {
  empire: '--color-empire',
  rebels: '--color-rebels',
  republic: '--color-republic',
  separatists: '--color-separatists',
  plain: '--color-chart-other',
  other: '--color-chart-other',
  last: '--color-text-muted',
} as const

/** How many decimals a figure that is not a whole number gets (the average damage of the dice rolled). */
export const STAT_DECIMALS = 1

/**
 * Watching the replay. `speeds`: how long each step stays up while it plays, by the name the
 * speed is offered under; `defaultSpeed` is the one it starts with. The keys work while focus is
 * anywhere in the replay (`KeyboardEvent.key`); the slider and the buttons keep their own.
 */
export const REPLAY = {
  speeds: [
    { name: 'Slow', stepMs: 1400 },
    { name: 'Normal', stepMs: 700 },
    { name: 'Fast', stepMs: 250 },
  ],
  defaultSpeed: 'Normal',
  keys: { previous: ['ArrowLeft', ','], next: ['ArrowRight', '.'], toggle: [' ', 'k'], first: ['Home'], last: ['End'] },
} as const

/** The media query that says the player points with a finger, so that a keyboard is unlikely. */
export const COARSE_POINTER_QUERY = '(pointer: coarse)'

/** The media query that says the player asked their device for less motion. */
export const REDUCED_MOTION_QUERY = '(prefers-reduced-motion: reduce)'

/**
 * Waits before each attempt to connect again after the live connection drops, in order;
 * the last one repeats. The list starts from the top again once the server has sent something
 * (an open alone is not enough: the server accepts a socket before it knows it can serve the seat).
 */
export const RECONNECT_DELAYS_MS: readonly number[] = [500, 1000, 2000, 5000, 10000]
/**
 * The wait before connecting again after the server refused the connection for too many passcode attempts
 * from this address (`WS_CLOSE.tooManyAttempts`). The server counts those attempts per minute, so trying
 * sooner cannot work.
 */
export const RATE_LIMITED_RETRY_MS = 60000

/** A wait in words, for a sentence: "a minute", "2 minutes", "30 seconds". */
export function waitWords(ms: number): string {
  const seconds = Math.round(ms / 1000)
  const [count, unit] = seconds % 60 === 0 ? [seconds / 60, 'minute'] : [seconds, 'second']
  return count === 1 ? `a ${unit}` : `${count} ${unit}s`
}

/** WebSocket close codes the server uses (constants in armada/web/app.py). */
export const WS_CLOSE = {
  /** Unknown passcode or token, or the host removed the player: connecting again cannot work. */
  noSeat: 4401,
  /** Too many passcode attempts from this address: connecting again works only after a while. */
  tooManyAttempts: 4429,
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
  tooManyAttempts: `The game server has had too many passcode attempts from this address. This page will try again in ${waitWords(RATE_LIMITED_RETRY_MS)}.`,
  notSent: 'That was not sent: this page is not connected to the game server right now.',
  wheelNeedsModifier: 'Hold Ctrl (⌘ on a Mac) and scroll to zoom the table, or pinch it.',
  chooseCommand: 'Choose a command: turn the dial or pick one from the list.',
  checkingCourse: 'Checking where that course goes…',
  courseNotChecked: 'The course has not been checked yet; the server will say if it is not allowed.',
  /** Said while the reader's own clock is at zero and the game waits for them: the server then answers for them. */
  outOfTime: 'Your time ran out.',
  pickOnTable: 'You can also choose by clicking that ship or hull zone on the table.',
  pickPieceOnTable: 'You can also choose by clicking that ship, hull zone or squadron on the table.',
  pickSquadronOnTable: 'You can also choose by clicking that squadron on the table.',
  pickToMove: 'Clicking the squadron on the table chooses Move.',
  checkingSpot: 'Checking that spot…',
  spotNotChecked: 'This spot has not been checked yet.',
  /** The server did not check the spot, however often it was asked. What it suggested itself needs no check. */
  spotUncheckedMove:
    'This spot could not be checked, so the squadron cannot be sent there. Choose one of the suggested spots, or Stay.',
  spotUncheckedPlacement:
    'This spot could not be checked, so the squadron cannot be put there. Choose one of the suggested spots.',
  spotSuggested: 'The server suggested this spot, so it needs no check.',
  spotRefused: 'The squadron cannot be put there.',
  setMove:
    'Drag the squadron\'s ghost, click a spot on the table, or use the arrow keys (with Shift for a small step).',
  setPlacement:
    'The ship moved onto it. Drag its ghost around the ship, click a spot, or use the arrow keys (with Shift for a ' +
    'small step).',
  /** The same for a finger, where no keyboard is likely. */
  setMoveTouch:
    'Drag the squadron\'s ghost with a finger, tap a spot on the table, or press the arrow buttons. Then press ' +
    '“Confirm move”, or “Stay” to leave it where it is.',
  setPlacementTouch:
    'The ship moved onto it. Drag its ghost around the ship with a finger, tap a spot, or press the arrow buttons. ' +
    'Then press “Confirm placement”.',
  spotTable:
    'Play area. The arrow keys move the ghost, with Shift by a small step; Enter confirms, Escape puts it back.',
  spotTableTouch: 'Play area. Drag the ghost or tap a spot; the buttons of your decision do the same.',
  actsInPhase: 'In the Squadron phase it moves or attacks, not both, unless a keyword lets it.',
  actsByCommand: 'By a Squadron command it may move once and attack once, in either order.',
  setSpotKeys: 'On the table, Enter confirms and Escape puts the ghost back.',
  squadronsOff: 'This game is played without squadrons, so you cannot be ready while your fleet has some.',
  diceLuck:
    'Dice luck compares the damage showing on the first roll of each attack with what those same dice show on average.',
  noReplay: "This game can no longer be replayed: the game's rules have changed since it was played.",
  rematch: 'A rematch takes both players back to fleet building, with the same fleets to start from.',
  replayShowHidden: "Show both sides' hidden information",
  /** How the lobby says whether one of the rules' switches is on. */
  switchOn: 'On',
  switchOff: 'Off',
  /** What a game without a move timer has, beside the words "Move timer". */
  moveTimerOff: 'Off',
  /** Setup: why the tray's squadrons cannot be taken now, whatever the reason (no ship yet, no room, only one left). */
  squadronsWait: 'Your squadrons wait for now: place this ship first.',
  /**
   * Setup, in a game with squadrons, which take up a ship's room: a ship is only ever refused by hand; it is the
   * server's own search that finds the last place, or that there is none.
   */
  noPlaceForShip:
    'If you find no place for a ship, let the server search your whole zone. ' +
    'When there is none, both players go back to their fleets.',
  /** Why a face-up damage card does nothing, said with its text: the rules give it no effect... */
  cardNotYet: 'This card has no effect in the game yet.',
  /** ...or switches it needs are off in this game, by the names the rules' switches have. */
  cardSwitchedOff: (switches: string[]) =>
    `This card does nothing in this game: ${switches.map((name) => `“${name}”`).join(' and ')} ` +
    `${switches.length === 1 ? 'is' : 'are'} switched off.`,
  /** Said with the help of a squadron's keyword that the rules do not play yet. */
  keywordNotYet: 'It has no effect in the game yet.',
  replayFaceup: 'Face-up damage cards',
  replayNothingHidden: 'No dials set and no face-down damage cards at this step.',
  status: {
    connecting: 'Connecting',
    open: 'Connected',
    closed: 'Not connected',
  },
} as const
