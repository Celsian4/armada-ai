/**
 * Looking closer at the table: the arithmetic of zoom and pan, apart from any drawing.
 *
 * The table is a sheet; the play area on the screen is a window onto it. At `scale` 1 the window
 * shows the whole sheet. `x` and `y` say where the window's top left corner is on the sheet, as a
 * fraction of the sheet's width and height (so they run from 0 to `1 - 1 / scale`). `PlayArea`
 * lays the sheet out `scale` times the window's size and shifts it by `sheetBox`; the SVG and the
 * HTML over it are both the sheet's size, so everything on the table stays in step and the
 * browser's own `getScreenCTM()` still converts a pointer to table coordinates (lib/table.ts).
 */
export interface Zoom {
  scale: number
  x: number
  y: number
}

export interface ZoomLimits {
  min: number
  max: number
}

/** The whole table in sight. */
export const WHOLE_TABLE: Zoom = { scale: 1, x: 0, y: 0 }

const within = (value: number, low: number, high: number) => Math.min(Math.max(value, low), high)

/** The nearest view the limits allow: the scale within them, the window wholly on the sheet. */
export function clampZoom(zoom: Zoom, limits: ZoomLimits): Zoom {
  const scale = within(Number.isFinite(zoom.scale) ? zoom.scale : limits.min, limits.min, limits.max)
  const room = Math.max(0, 1 - 1 / scale)
  return { scale, x: within(zoom.x, 0, room), y: within(zoom.y, 0, room) }
}

/**
 * `factor` times closer (or, below 1, further), keeping in place the spot of the table at
 * (`fx`, `fy`) of the window (fractions of its width and height: the pointer, or 0.5 for its middle).
 */
export function zoomAt(zoom: Zoom, factor: number, fx: number, fy: number, limits: ZoomLimits): Zoom {
  const scale = within(zoom.scale * factor, limits.min, limits.max)
  const spotX = zoom.x + fx / zoom.scale
  const spotY = zoom.y + fy / zoom.scale
  return clampZoom({ scale, x: spotX - fx / scale, y: spotY - fy / scale }, limits)
}

/** Moved by (`dx`, `dy`) of the window's own width and height: positive shows what is right of and below. */
export function panBy(zoom: Zoom, dx: number, dy: number, limits: ZoomLimits): Zoom {
  return clampZoom({ scale: zoom.scale, x: zoom.x + dx / zoom.scale, y: zoom.y + dy / zoom.scale }, limits)
}

/** With the spot (`px`, `py`) of the sheet (fractions of the sheet) in the middle of the window, at `scale`. */
export function centredOn(scale: number, px: number, py: number, limits: ZoomLimits): Zoom {
  const { scale: allowed } = clampZoom({ scale, x: 0, y: 0 }, limits)
  return clampZoom({ scale: allowed, x: px - 0.5 / allowed, y: py - 0.5 / allowed }, limits)
}

/** A fraction as a percentage; never "-0". */
const percent = (fraction: number) => fraction * 100 || 0

/** Where the sheet lies in the window, as CSS lengths (percentages of the window). */
export function sheetBox(zoom: Zoom): { width: string; height: string; left: string; top: string } {
  const size = `${zoom.scale * 100}%`
  return { width: size, height: size, left: `${percent(-zoom.x * zoom.scale)}%`, top: `${percent(-zoom.y * zoom.scale)}%` }
}

/** Where a spot of the window (fractions of it) is on the sheet (fractions of the sheet). */
export function windowToSheet(zoom: Zoom, fx: number, fy: number): { x: number; y: number } {
  return { x: zoom.x + fx / zoom.scale, y: zoom.y + fy / zoom.scale }
}

// ---- the wheel ----

/** How the wheel zooms (config.ts `TABLE_WHEEL`). */
export interface WheelRule {
  /** How many times closer `notchPx` pixels of turning go. */
  perNotch: number
  notchPx: number
  /** What a line and a page of a wheel that counts in those are, in pixels. */
  linePx: number
  pagePx: number
  /** The most one event may zoom by. */
  most: number
}

/** One wheel event, as far as zooming goes: `modifier` is Ctrl or Cmd held (a trackpad's pinch arrives so too). */
export interface WheelTurn {
  deltaY: number
  /** `WheelEvent.deltaMode`: 0 pixels, 1 lines, 2 pages. */
  deltaMode: number
  modifier: boolean
}

const DELTA_LINES = 1
const DELTA_PAGES = 2

/**
 * How many times closer a wheel event of `deltaY` goes (below 1: further). In proportion to the
 * turn, so a mouse's notch is one step and a trackpad's stream of small deltas zooms smoothly to
 * the same place; never more than `rule.most` at once.
 */
export function wheelFactor(deltaY: number, deltaMode: number, rule: WheelRule): number {
  const px = deltaY * (deltaMode === DELTA_LINES ? rule.linePx : deltaMode === DELTA_PAGES ? rule.pagePx : 1)
  const factor = Math.pow(rule.perNotch, -px / rule.notchPx)
  return within(factor, 1 / rule.most, rule.most)
}

/**
 * What a wheel event over the table does: the view after it, and whether the event is the table's
 * (`taken`: the page must not scroll or zoom with it too).
 *
 * The page keeps the wheel when the table cannot use it: at the end of the zoom in that direction,
 * and, where the page itself scrolls (`needsModifier`), whenever Ctrl or Cmd is not held. With the
 * key held the event is always the table's, also at a limit: the browser would zoom the whole page.
 */
export function wheelZoom(
  zoom: Zoom,
  turn: WheelTurn,
  about: { fx: number; fy: number },
  limits: ZoomLimits,
  rule: WheelRule,
  needsModifier: boolean,
): { zoom: Zoom; taken: boolean } {
  if (turn.deltaY === 0 || (needsModifier && !turn.modifier)) return { zoom, taken: false }
  const next = zoomAt(zoom, wheelFactor(turn.deltaY, turn.deltaMode, rule), about.fx, about.fy, limits)
  if (next.scale === zoom.scale) return { zoom, taken: turn.modifier }
  return { zoom: next, taken: true }
}
