/**
 * The maneuver tool's arithmetic, for the page's controls and drawings: nothing here decides
 * whether a course is legal (the server's `preview` says so, and the server takes or refuses the
 * `course` answer).
 *
 * Clicks are per joint of the tool; a positive click turns left (armada/geometry/maneuver.py). The
 * most a joint may take, either way, is the view's `course.max_clicks`.
 */
import { type TablePose, centreOf } from './table'
import type { Polygon, SceneShip } from './types'

const DEGREES_PER_RADIAN = 180 / Math.PI

/** A joint's clicks kept within what the speed chart allows that joint, either way. */
export function clampClick(click: number, most: number): number {
  return Math.max(-most, Math.min(most, click))
}

/** Every joint's clicks kept within the chart (a joint the chart does not have is dropped, one it has and the setting lacks is 0). */
export function clampClicks(clicks: number[], most: number[]): number[] {
  return most.map((limit, joint) => clampClick(clicks[joint] ?? 0, limit))
}

/** Whether two settings of the tool are the same: every joint's clicks and the side. */
export function sameSetting(a: { clicks: readonly number[]; side: string | null }, b: { clicks: readonly number[]; side: string | null }): boolean {
  return a.side === b.side && a.clicks.length === b.clicks.length && a.clicks.every((click, joint) => click === b.clicks[joint])
}

/** A joint's setting in words: "straight", "1 left", "2 right". */
export function clickWords(click: number): string {
  if (click === 0) return 'straight'
  return `${Math.abs(click)} ${click > 0 ? 'left' : 'right'}`
}

/**
 * Where a base outline of `ship` puts the ship: the centre of the outline and the heading it
 * faces. The outline must have the ship's own corners in the ship's own order (as the server's
 * `planned` and `actual` bases have): the corners that are in front of the ship's middle now are
 * its front there too. Null when the outline does not have the base's corners.
 */
export function poseOnBase(ship: Pick<SceneShip, 'pose' | 'base'>, outline: Polygon): TablePose | null {
  if (outline.length !== ship.base.length || outline.length === 0) return null
  const [x, y, heading] = ship.pose
  const front = ship.base.map(([px, py]) => (px - x) * Math.cos(heading) + (py - y) * Math.sin(heading) > 0)
  const mean = (points: Polygon) => points.reduce(([sx, sy], [px, py]) => [sx + px / points.length, sy + py / points.length], [0, 0])
  const fore = outline.filter((_, corner) => front[corner])
  const aft = outline.filter((_, corner) => !front[corner])
  if (fore.length === 0 || aft.length === 0) return null
  const [fx, fy] = mean(fore)
  const [ax, ay] = mean(aft)
  const [cx, cy] = centreOf(outline)
  return { x: cx, y: cy, headingDeg: Math.atan2(fy - ay, fx - ax) * DEGREES_PER_RADIAN }
}
