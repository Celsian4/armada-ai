/**
 * The commands a dial can show, as the page words and draws them. The server names a command by
 * an identifier (`navigate`, `concentrate_fire`: a `set_dial` option's label, a ship's `dials`);
 * which commands exist is the server's business, so a command this page has no drawing for still
 * gets a name (its identifier in words) and a plain mark.
 *
 * The icons are this site's own drawings (no official art): stroked paths in a box of ±14 units,
 * drawn upright.
 */
export interface CommandFace {
  /** The server's identifier. */
  id: string
  /** What the page calls it. */
  label: string
  /** SVG path data of its icon. */
  icon: string
}

const KNOWN: Record<string, { label: string; icon: string }> = {
  // A course bending away: a curved arrow.
  navigate: { label: 'Navigate', icon: 'M-8 9 C-8 -3 -3 -8 6 -8 M1 -13 L6 -8 L1 -3' },
  // A flight of three fighters.
  squadron: { label: 'Squadron', icon: 'M-11 3 L-6 -4 L-1 3 M-5 -4 L0 -11 L5 -4 M1 10 L6 3 L11 10' },
  // A gunsight.
  concentrate_fire: {
    label: 'Concentrate fire',
    icon: 'M0 -8 A8 8 0 1 1 -0.01 -8 M0 -13 L0 -4 M0 4 L0 13 M-13 0 L-4 0 M4 0 L13 0',
  },
  // A spanner.
  repair: { label: 'Repair', icon: 'M-9 9 L1 -1 M1 -1 A5.5 5.5 0 1 1 7 -7 L4 -4 L2 -2' },
}

/** A command nobody has drawn yet: a plain diamond. */
const PLAIN_ICON = 'M0 -10 L10 0 L0 10 L-10 0 Z'

/** The drawing on the back of a dial (a dial lying face down): rings, no command. */
export const DIAL_BACK_ICON = 'M0 -9 A9 9 0 1 1 -0.01 -9 M0 -3 A3 3 0 1 1 -0.01 -3'

function words(id: string): string {
  const text = id.replace(/[_.]+/g, ' ').trim()
  return text.charAt(0).toUpperCase() + text.slice(1)
}

export function commandFace(id: string): CommandFace {
  const known = KNOWN[id]
  return known ? { id, ...known } : { id, label: words(id), icon: PLAIN_ICON }
}

/** Whether the server's text is the identifier of a command this page knows. */
export function isCommand(id: string): boolean {
  return id in KNOWN
}

/** A command by the name the page gives it. */
export function commandLabel(id: string): string {
  return commandFace(id).label
}

/**
 * The drawing of the command dial being set (`CommandDial`), in its own units: a box of ±100 with
 * the dial's centre in the middle and the window at the top. Radii from the outside in: the fixed
 * rim, the turning plate with its milled grip, the cover plate over it, and the hub. `icon` is
 * where a face's icon sits on the plate and how much larger than its ±14 box it is drawn (for
 * `iconFaces` faces: more faces get smaller icons, so no two show in the window). `window` is the
 * opening in the cover: from `inner` to `outer`, `halfAngleDeg` either side of straight up, and
 * never nearer than `marginDeg` to the middle between two faces.
 */
export const DIAL_ART = {
  box: 100,
  rim: 98,
  plate: 92,
  grip: 87,
  cover: 82,
  hub: 20,
  spoke: { from: 26, to: 82 },
  icon: { radius: 56, scale: 2.2 },
  iconFaces: 4,
  window: { inner: 30, outer: 80, halfAngleDeg: 34, marginDeg: 4 },
  /** The mark on the hub that points at the window. */
  pointer: 'M0 -12 L8 8 L0 3 L-8 8 Z',
} as const

/** The drawing of a small dial of a stack (`DialDisc`): a box of ±20, the disc and its milled edge. */
export const DISC_ART = { box: 20, body: 19, grip: 16.5 } as const

/** A turn of the dial clockwise: three quarters of a circle with an arrowhead (mirror it for the other way). */
export const TURN_ARROW = 'M-8 0 A8 8 0 1 1 0 8 M0 8 L4 4 M0 8 L4 11'

/** A piece of a ring, `halfDeg` either side of straight up, from radius `inner` to `outer`. */
function sectorPath(inner: number, outer: number, halfDeg: number): string {
  const half = (halfDeg * Math.PI) / 180
  const at = (radius: number, sign: number) => `${sign * radius * Math.sin(half)} ${-radius * Math.cos(half)}`
  return `M${at(outer, -1)} A${outer} ${outer} 0 0 1 ${at(outer, 1)} L${at(inner, 1)} A${inner} ${inner} 0 0 0 ${at(inner, -1)} Z`
}

/** How far either side of a face's middle the window opens, for faces `stepDeg` apart. */
function windowHalfDeg(stepDeg: number): number {
  const { halfAngleDeg, marginDeg } = DIAL_ART.window
  return stepDeg > 0 ? Math.min(halfAngleDeg, stepDeg / 2 - marginDeg) : halfAngleDeg
}

/** The outline of the window in the cover plate of a dial with faces `stepDeg` apart. */
export function dialWindowPath(stepDeg: number): string {
  return sectorPath(DIAL_ART.window.inner, DIAL_ART.window.outer, windowHalfDeg(stepDeg))
}

/** The printed face a command's icon sits on (drawn at the top; turn it to its place): a little larger than the window, so the window is filled. */
export function dialFacePath(stepDeg: number): string {
  const { inner, outer, marginDeg } = DIAL_ART.window
  return sectorPath(inner - marginDeg, outer + marginDeg, windowHalfDeg(stepDeg) + marginDeg / 2)
}

/** A full circle of that radius about the centre, as path data (for a shape with a hole in it). */
export function ringPath(radius: number): string {
  return `M${-radius} 0 A${radius} ${radius} 0 1 0 ${radius} 0 A${radius} ${radius} 0 1 0 ${-radius} 0 Z`
}
