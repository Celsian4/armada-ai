/**
 * The geometry of the table on the screen: the one place where the server's table coordinates
 * become SVG and CSS coordinates, and back. `PlayArea` and everything laid over it use only this.
 *
 * The server's frame (armada/view/scene.py, armada/geometry): millimetres, origin at one corner of
 * the play area, +x along the players' edges, **+y up**, from player 0's edge (y = 0) toward
 * player 1's edge (y = depth). A heading is anticlockwise from +x; a ship's pose is the centre of
 * its base and the base's length lies along its heading (+x forward, +y to its left).
 *
 * The screen's frame: the SVG's viewBox is the play area in the same millimetres, `0 0 width depth`,
 * with y down as every SVG has it. `viewMatrix` maps the first onto the second, and puts the
 * viewer's own edge at the bottom of the screen:
 *
 *   - player 0 (and anyone who is not a player):  (x, y) -> (x, depth - y)       y turned over
 *   - player 1:                                   (x, y) -> (width - x, y)       the same, turned half round
 *
 * Both are the table seen from above (never mirrored): anticlockwise on the table is anticlockwise
 * on the screen for both players. Only the view differs by seat: everything sent to the server and
 * everything drawn inside the table's `<g transform>` is in the server's coordinates, unchanged.
 */
import type { PlayerIndex, Point, Polygon, SceneShip, SceneSquadron, SetupShip, SetupView } from './types'

/** The colour that goes with a player's side (a `Panel` tone); `plain` for a side this page does not know. */
export type Tone = 'plain' | 'empire' | 'rebels' | 'republic' | 'separatists'

/** What the table says about a player, by player index. */
export interface TablePlayer {
  /** As a ship's label names its owner for a screen reader ("You", "Grace"). */
  name: string
  /** The colour of the player's side; the mark's shape and the name carry the meaning. */
  tone: Tone
  /** What to write at the player's edge of the table ("Your edge"); nothing when absent. */
  edge?: string
}

/** An affine map as SVG writes it: x' = a·x + c·y + e, y' = b·x + d·y + f. */
export interface Matrix {
  a: number
  b: number
  c: number
  d: number
  e: number
  f: number
}

/** A play area's size as the setup message gives it, or as the game scene does. */
export type AreaSize = { width_mm: number; depth_mm: number } | { width: number; depth: number }

/** A table as one player looks at it. */
export interface TableView {
  /** The play area in millimetres: the SVG's viewBox is `0 0 width depth`. */
  width: number
  depth: number
  /** The player whose edge is at the bottom of the screen. */
  viewer: PlayerIndex
  /** Table coordinates to SVG user units. */
  matrix: Matrix
}

/** The player whose edge is at the bottom when the viewer is not a player (and before a seat is known). */
const DEFAULT_VIEWER: PlayerIndex = 0

export function tableView(area: AreaSize, viewer: PlayerIndex | null = null): TableView {
  const [width, depth] = 'width_mm' in area ? [area.width_mm, area.depth_mm] : [area.width, area.depth]
  const seat = viewer ?? DEFAULT_VIEWER
  return { width, depth, viewer: seat, matrix: viewMatrix(width, depth, seat) }
}

/**
 * THE mapping of table coordinates onto the SVG (see the top of this file). Player 0 sits at y = 0
 * and player 1 at y = depth; each sees their own edge at the bottom of the screen.
 */
function viewMatrix(width: number, depth: number, viewer: PlayerIndex): Matrix {
  return viewer === 1
    ? { a: -1, b: 0, c: 0, d: 1, e: width, f: 0 }
    : { a: 1, b: 0, c: 0, d: -1, e: 0, f: depth }
}

function apply(m: Matrix, [x, y]: Point): Point {
  return [m.a * x + m.c * y + m.e, m.b * x + m.d * y + m.f]
}

function inverse(m: Matrix): Matrix | null {
  const det = m.a * m.d - m.b * m.c
  if (!det || !Number.isFinite(det)) return null
  return {
    a: m.d / det,
    b: -m.b / det,
    c: -m.c / det,
    d: m.a / det,
    e: (m.c * m.f - m.d * m.e) / det,
    f: (m.b * m.e - m.a * m.f) / det,
  }
}

/** The `transform` of the `<g>` that holds everything drawn in table coordinates. */
export function svgTransform(view: TableView): string {
  const { a, b, c, d, e, f } = view.matrix
  return `matrix(${a} ${b} ${c} ${d} ${e} ${f})`
}

/**
 * The CSS `transform` that stands upright, for this viewer, what is drawn inside the table's `<g>` about a middle of
 * its own: the turning part of the view undone, so that y runs down again and text reads from left to right.
 */
export function uprightTransform(view: TableView): string {
  const { a, b, c, d } = inverse(view.matrix) ?? view.matrix
  return `matrix(${a}, ${b}, ${c}, ${d}, 0, 0)`
}

/** A point of the table in the SVG's user units. */
export function toSvg(view: TableView, point: Point): Point {
  return apply(view.matrix, point)
}

/** A point in the SVG's user units on the table. */
export function fromSvg(view: TableView, point: Point): Point {
  // Both views are their own inverse only by accident of being flips: invert properly.
  const back = inverse(view.matrix)
  return back ? apply(back, point) : point
}

/**
 * Where a point of the table is in the box of the play area, as CSS `left` and `top`: for HTML
 * laid over the SVG (labels, numbers). The box must be exactly the SVG's box.
 */
export function toPercent(view: TableView, point: Point): { left: string; top: string } {
  const [x, y] = toSvg(view, point)
  return { left: `${(x / view.width) * 100}%`, top: `${(y / view.depth) * 100}%` }
}

/**
 * A pointer's position (`clientX`, `clientY`) on the table. `screenMatrix` is the SVG element's
 * `getScreenCTM()`: user units to the screen. Null when the SVG is not laid out (no matrix, or one
 * that cannot be inverted).
 */
export function clientToTable(
  view: TableView,
  screenMatrix: Matrix | null | undefined,
  clientX: number,
  clientY: number,
): Point | null {
  const back = screenMatrix ? inverse(screenMatrix) : null
  return back ? fromSvg(view, apply(back, [clientX, clientY])) : null
}

/** How many millimetres of the table one pixel of the screen covers; null when the SVG is not laid out. */
export function mmPerPixel(screenMatrix: Matrix | null | undefined): number | null {
  const pixels = screenMatrix ? Math.hypot(screenMatrix.a, screenMatrix.b) : 0
  return pixels > 0 ? 1 / pixels : null
}

/** A step on the screen (`right`, `up`, in millimetres) as a step on the table, for this viewer. */
export function screenStepToTable(view: TableView, right: number, up: number): Point {
  const back = inverse(view.matrix)
  if (!back) return [right, up]
  // A direction, not a place: only the turning part of the map. The screen's y grows downward.
  return [back.a * right + back.c * -up, back.b * right + back.d * -up]
}

// ---- shapes ----

/** Where a ship is: the centre of its base and its heading in degrees, anticlockwise from +x. */
export interface TablePose {
  x: number
  y: number
  headingDeg: number
}

const DEGREES_PER_RADIAN = 180 / Math.PI

/** The pose of a ship of the setup message (`x`, `y`, `heading_deg`) or of the game scene (`pose`, in radians). */
export function poseOf(ship: SetupShip | SceneShip): TablePose {
  if ('pose' in ship) {
    const [x, y, heading] = ship.pose
    return { x, y, headingDeg: heading * DEGREES_PER_RADIAN }
  }
  return { x: ship.x, y: ship.y, headingDeg: ship.heading_deg }
}

/** What the table draws of a squadron: a squadron of the game scene is one as it was sent. */
export type TableSquadron = Pick<SceneSquadron, 'uid' | 'owner' | 'type' | 'name' | 'title' | 'centre' | 'radius'> &
  Partial<Pick<SceneSquadron, 'hull' | 'max_hull' | 'activated'>>

/**
 * The squadrons of the setup message for the table. They have no `uid` yet: each gets a key below zero, unlike any
 * ship's (its place in the list), by its place among its owner's squadrons, so that it keeps it as others are placed.
 */
export function placedSquadrons(
  setup: Pick<SetupView, 'squadrons' | 'squadron_radius_mm' | 'unplaced_squadrons'>,
): (TableSquadron & Pick<SetupView['squadrons'][number], 'card_id' | 'nearest_free'>)[] {
  const counts = setup.unplaced_squadrons.map(() => 0) // one for each player
  return setup.squadrons.map(({ card_id, name, type, owner, x, y, nearest_free }) => ({
    uid: -1 - owner - counts.length * counts[owner]++,
    owner, card_id, type, name, title: name, centre: [x, y], radius: setup.squadron_radius_mm, nearest_free,
  }))
}

/**
 * The outline of a base `width` × `length` millimetres at a pose, as the server builds it
 * (`ShipShape.build` then `transform_polygon`): centred on the pose, its length along the heading.
 */
export function baseAt(pose: TablePose, width: number, length: number): Polygon {
  const turn = pose.headingDeg / DEGREES_PER_RADIAN
  const [cos, sin] = [Math.cos(turn), Math.sin(turn)]
  const corners: Point[] = [
    [length / 2, -width / 2],
    [length / 2, width / 2],
    [-length / 2, width / 2],
    [-length / 2, -width / 2],
  ]
  return corners.map(([x, y]): Point => [pose.x + cos * x - sin * y, pose.y + sin * x + cos * y])
}

/** How long and how wide a base outline is, measured along and across its ship's heading. */
export function baseSize(base: Polygon, headingDeg: number): { width: number; length: number } {
  const turn = headingDeg / DEGREES_PER_RADIAN
  const [cos, sin] = [Math.cos(turn), Math.sin(turn)]
  const along = base.map(([x, y]) => cos * x + sin * y)
  const across = base.map(([x, y]) => -sin * x + cos * y)
  return { length: Math.max(...along) - Math.min(...along), width: Math.max(...across) - Math.min(...across) }
}

export interface Bounds {
  minX: number
  minY: number
  maxX: number
  maxY: number
}

export function boundsOf(points: Polygon): Bounds {
  const xs = points.map(([x]) => x)
  const ys = points.map(([, y]) => y)
  return { minX: Math.min(...xs), minY: Math.min(...ys), maxX: Math.max(...xs), maxY: Math.max(...ys) }
}

/** The middle of a shape's bounds. */
export function centreOf(points: Polygon): Point {
  const { minX, minY, maxX, maxY } = boundsOf(points)
  return [(minX + maxX) / 2, (minY + maxY) / 2]
}

/** Whether every point of `shape` is within the bounds of `box` (a deployment zone is a rectangle along the axes). */
export function withinBounds(shape: Polygon, box: Polygon): boolean {
  const { minX, minY, maxX, maxY } = boundsOf(box)
  return shape.every(([x, y]) => x >= minX && x <= maxX && y >= minY && y <= maxY)
}

/** Whether a point is inside a polygon (even-odd rule: a point on the edge may fall either way). */
export function inside([x, y]: Point, polygon: Polygon): boolean {
  let within = false
  for (let i = 0, j = polygon.length - 1; i < polygon.length; j = i++) {
    const [xi, yi] = polygon[i]
    const [xj, yj] = polygon[j]
    if (yi > y !== yj > y && x < ((xj - xi) * (y - yi)) / (yj - yi) + xi) within = !within
  }
  return within
}

/** How far a point is from a polygon's outline; 0 inside it. */
export function distanceToPolygon(point: Point, polygon: Polygon): number {
  if (inside(point, polygon)) return 0
  return apart(point, nearestEdge(polygon, point))
}

/** The point of a line from `from` to `to` that is nearest to a point. */
function nearestOn([ax, ay]: Point, [bx, by]: Point, [x, y]: Point): Point {
  const [dx, dy] = [bx - ax, by - ay]
  const along = Math.min(1, Math.max(0, ((x - ax) * dx + (y - ay) * dy) / (dx * dx + dy * dy || 1)))
  return [ax + along * dx, ay + along * dy]
}

const nearestTo = (point: Point, spots: Point[]): Point =>
  spots.reduce((one, other) => (apart(other, point) < apart(one, point) ? other : one))

/** The point of a polygon's outline that is nearest to a point. */
const nearestEdge = (polygon: Polygon, point: Point): Point =>
  nearestTo(point, polygon.map((corner, index) => nearestOn(corner, polygon[(index + 1) % polygon.length], point)))

/** How far apart two points are. */
export function apart(one: Point, other: Point): number {
  return Math.hypot(one[0] - other[0], one[1] - other[1])
}

/** The spot `distance` from a convex polygon's outline that is nearest to a point, which may lie inside it. */
export function besideBase(polygon: Polygon, distance: number, point: Point): Point {
  if (!inside(point, polygon)) {
    const edge = nearestEdge(polygon, point)
    const away = apart(point, edge)
    const out = (axis: 0 | 1) => edge[axis] + ((point[axis] - edge[axis]) / away) * distance
    if (away > 0) return [out(0), out(1)]
  }
  // Inside (or on the line): straight out through the nearest side.
  return nearestTo(point, sidesAt(polygon, distance).map(([start, end]) => nearestOn(start, end, point)))
}

/** The sides of a convex polygon, each moved `distance` straight out from it. */
export function sidesAt(polygon: Polygon, distance: number): [Point, Point][] {
  const [middleX, middleY] = centreOf(polygon)
  return polygon.map((start, index) => {
    const end = polygon[(index + 1) % polygon.length]
    const [dx, dy] = [end[0] - start[0], end[1] - start[1]]
    const length = Math.hypot(dx, dy) || 1
    // Of the two directions across a side, the one that leads away from the middle.
    const out = dy * (start[0] - middleX) - dx * (start[1] - middleY) < 0 ? -distance : distance
    const [ox, oy] = [(dy / length) * out, (-dx / length) * out]
    return [[start[0] + ox, start[1] + oy], [end[0] + ox, end[1] + oy]]
  })
}

/** The line `distance` from a convex polygon, all around it, as an SVG path: sides moved out, arcs at the corners. */
export function outlineAround(polygon: Polygon, distance: number): string {
  const sides = sidesAt(polygon, distance)
  const area = polygon.reduce((sum, [x, y], index) => {
    const [nextX, nextY] = polygon[(index + 1) % polygon.length]
    return sum + x * nextY - nextX * y
  }, 0)
  const sweep = area > 0 ? 1 : 0
  const at = ([x, y]: Point) => `${x} ${y}`
  const parts = sides.map(([, end], index) => {
    const [next] = sides[(index + 1) % sides.length]
    return `L${at(end)} A${distance} ${distance} 0 0 ${sweep} ${at(next)}`
  })
  return `M${at(sides[0][0])} ${parts.join(' ')} Z`
}

/** A polygon as the `points` of an SVG `<polygon>`. */
export function pointsOf(polygon: Polygon): string {
  return polygon.map(([x, y]) => `${x},${y}`).join(' ')
}

/**
 * The lines of a grid over the table, every `step` millimetres from the table's origin: where each
 * one is, and how many steps from the origin (so every so-many-th can be drawn heavier).
 */
export function gridLines(length: number, step: number): { at: number; index: number }[] {
  if (!(step > 0)) return []
  const lines = []
  // The table's far edge is its border, not a grid line; rounding keeps 3 ft from missing its own last line.
  for (let index = 1; index * step < length - step / 2; index++) lines.push({ at: index * step, index })
  return lines
}

/**
 * The heading of a ship that faces straight up the table's y axis: from player 0's edge toward
 * player 1's. As a viewer sees the table (`poseAsSeen`) it is the heading of a ship that faces up
 * their screen.
 */
export const HEADING_UP_DEG = 90

/** A heading kept within (-180, 180]. */
export function wrapDegrees(degrees: number): number {
  const turned = ((((degrees + 180) % 360) + 360) % 360) - 180
  return turned === -180 ? 180 : turned
}

/**
 * A pose as the viewer sees it on their screen, for telling them where a ship is: millimetres from
 * the left and from the bottom of the table as it lies before them, and the heading anticlockwise
 * from their right (`HEADING_UP_DEG` faces up the screen, away from their own edge). For words
 * only: what is drawn and what is sent stay in the server's coordinates.
 */
export function poseAsSeen(view: TableView, pose: TablePose): { right: number; up: number; headingDeg: number } {
  const [right, down] = toSvg(view, [pose.x, pose.y])
  const turn = pose.headingDeg / DEGREES_PER_RADIAN
  const { a, b, c, d } = view.matrix
  // The direction the ship faces, through the turning part of the view; the screen's y grows downward.
  const [across, downward] = [a * Math.cos(turn) + c * Math.sin(turn), b * Math.cos(turn) + d * Math.sin(turn)]
  return { right, up: view.depth - down, headingDeg: wrapDegrees(Math.atan2(-downward, across) * DEGREES_PER_RADIAN) }
}
