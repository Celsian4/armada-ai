/**
 * The hands on a zoomable table: the wheel, a drag, a pinch and the view's keys, turned into
 * changes of the view (lib/zoom.ts does the arithmetic). `PlayArea` attaches `tableGestures` to its
 * frame (`{@attach ...}`) and uses `viewKey` for the keys pressed on it; nothing here knows what is drawn.
 *
 * - The wheel zooms about the pointer by how far it was turned. It is the table's only when the
 *   table can use it: at the end of the zoom, and where zooming needs Ctrl or Cmd
 *   (`wheelNeedsModifier`: a page that scrolls) without the key, the event is left to the page.
 * - One pointer, moved `dragPx` from where it went down while zoomed in, drags the view. From then
 *   on the frame holds the pointer (pointer capture), so the drag goes on and ends properly when
 *   the pointer leaves the frame; the click that ends a drag is not a click on the table.
 * - Two pointers (fingers) pinch: the zoom follows the distance between them, about their middle.
 */
import { TABLE_KEYS, TABLE_WHEEL, TABLE_ZOOM } from '../config'
import type { Point } from './types'
import { type Zoom, WHOLE_TABLE, panBy, wheelZoom, zoomAt } from './zoom'

/** What the gestures read and change; `PlayArea` passes an object whose properties are live. */
export interface GestureState {
  /** Off: nothing is listened to (a table that cannot be zoomed). */
  readonly enabled: boolean
  /** The view; set to change it. */
  zoom: Zoom
  /** The wheel zooms only with Ctrl or Cmd held (where the page itself scrolls). */
  readonly wheelNeedsModifier: boolean
}

const MIDDLE = { fx: 0.5, fy: 0.5 }

/** A pointer's place in the element's box, as fractions of it; its middle when the box is not laid out. */
export function inBox(node: Element, clientX: number, clientY: number): { fx: number; fy: number } {
  const box = node.getBoundingClientRect()
  if (!box.width || !box.height) return MIDDLE
  return { fx: (clientX - box.left) / box.width, fy: (clientY - box.top) / box.height }
}

/**
 * The view after one of the table's own keys (`TABLE_KEYS`), or null when the key is not one of
 * them. The arrows move a zoomed view only when `arrowsPan` (they may be the screen's own).
 */
export function viewKey(zoom: Zoom, key: string, arrowsPan: boolean): Zoom | null {
  const keys = TABLE_KEYS
  const has = (list: readonly string[]) => list.includes(key)
  if (has(keys.zoomIn)) return zoomAt(zoom, TABLE_ZOOM.step, MIDDLE.fx, MIDDLE.fy, TABLE_ZOOM)
  if (has(keys.zoomOut)) return zoomAt(zoom, 1 / TABLE_ZOOM.step, MIDDLE.fx, MIDDLE.fy, TABLE_ZOOM)
  if (has(keys.reset)) return WHOLE_TABLE
  if (!arrowsPan || zoom.scale <= TABLE_ZOOM.min) return null
  if (key === keys.left) return panBy(zoom, -TABLE_ZOOM.pan, 0, TABLE_ZOOM)
  if (key === keys.right) return panBy(zoom, TABLE_ZOOM.pan, 0, TABLE_ZOOM)
  if (key === keys.up) return panBy(zoom, 0, -TABLE_ZOOM.pan, TABLE_ZOOM)
  if (key === keys.down) return panBy(zoom, 0, TABLE_ZOOM.pan, TABLE_ZOOM)
  return null
}

/**
 * The wheel, the drag and the pinch, as an attachment for the table's frame: `{@attach tableGestures(state)}`
 * (make it once). `state`'s properties are read when an event comes, as they are then.
 */
export function tableGestures(state: GestureState): (node: HTMLElement) => () => void {
  return (node) => listen(node, state)
}

function listen(node: HTMLElement, state: GestureState): () => void {
  /** Pointers that are down on the table: where each went down and where it was last. */
  const down = new Map<number, { from: Point; last: Point }>()
  let dragging = false
  let suppressClick = false

  function wheeled(event: WheelEvent): void {
    if (!state.enabled) return
    const turn = { deltaY: event.deltaY, deltaMode: event.deltaMode, modifier: event.ctrlKey || event.metaKey }
    const about = inBox(node, event.clientX, event.clientY)
    const { zoom, taken } = wheelZoom(state.zoom, turn, about, TABLE_ZOOM, TABLE_WHEEL, state.wheelNeedsModifier)
    if (!taken) return // the page's: it scrolls
    event.preventDefault()
    if (zoom !== state.zoom) state.zoom = zoom
  }

  function span(): { size: number; x: number; y: number } | null {
    const [a, b] = [...down.values()].map((pointer) => pointer.last)
    return a && b ? { size: Math.hypot(a[0] - b[0], a[1] - b[1]), x: (a[0] + b[0]) / 2, y: (a[1] + b[1]) / 2 } : null
  }

  function pressed(event: PointerEvent): void {
    if (!state.enabled) return
    const at: Point = [event.clientX, event.clientY]
    down.set(event.pointerId, { from: at, last: at })
    dragging = false
    suppressClick = false
  }

  function moved(event: PointerEvent): void {
    const pointer = down.get(event.pointerId)
    if (!state.enabled || !pointer) return
    const at: Point = [event.clientX, event.clientY]
    if (down.size === 1) {
      const box = node.getBoundingClientRect()
      if (state.zoom.scale <= TABLE_ZOOM.min || !box.width || !box.height) return
      if (!dragging && Math.hypot(at[0] - pointer.from[0], at[1] - pointer.from[1]) >= TABLE_ZOOM.dragPx) {
        dragging = true
        // The frame holds the pointer from here on: the drag goes on, and ends, outside it too.
        node.setPointerCapture?.(event.pointerId)
      }
      if (!dragging) return
      suppressClick = true
      state.zoom = panBy(state.zoom, -(at[0] - pointer.last[0]) / box.width, -(at[1] - pointer.last[1]) / box.height, TABLE_ZOOM)
      pointer.last = at
      return
    }
    const before = span()
    pointer.last = at
    const after = span()
    if (before && after && before.size > 0) {
      suppressClick = true
      const about = inBox(node, after.x, after.y)
      state.zoom = zoomAt(state.zoom, after.size / before.size, about.fx, about.fy, TABLE_ZOOM)
    }
  }

  function released(event: PointerEvent): void {
    if (!down.delete(event.pointerId)) return
    dragging = false
    if (node.hasPointerCapture?.(event.pointerId)) node.releasePointerCapture(event.pointerId)
    // The click that ends this gesture comes right after the release, if it comes at all (one that
    // ends outside the frame may bring none): whatever is clicked later is a click of its own.
    if (suppressClick) setTimeout(() => (suppressClick = false))
  }

  /** The click that ends a drag or a pinch is not a click on the table or on a ship. */
  function swallowClick(event: MouseEvent): void {
    if (!suppressClick) return
    suppressClick = false
    event.stopPropagation()
  }

  const listeners: [string, (event: never) => void, AddEventListenerOptions?][] = [
    ['wheel', wheeled, { passive: false }],
    ['pointerdown', pressed],
    ['pointermove', moved],
    ['pointerup', released],
    ['pointercancel', released],
    ['pointerleave', released],
    ['click', swallowClick, { capture: true }],
  ]
  for (const [type, listener, options] of listeners) node.addEventListener(type, listener as EventListener, options)
  return () => {
    for (const [type, listener, options] of listeners) node.removeEventListener(type, listener as EventListener, options)
  }
}
