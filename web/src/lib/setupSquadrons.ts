/**
 * Where a squadron may be put down in setup, as far as the page can see it from the `setup` message: for the ghost and
 * its words only. The server measures again and decides (`place_squadron` in armada/web/setup_stage.py, whose order of
 * checks this follows).
 */
import { SETUP_STEPS } from '../config'
import { boundsOf, distanceToPolygon, sidesAt } from './table'
import type { ObstacleShape, PlayerIndex, Point, SetupView } from './types'
import { plain } from './wording'

/** Why a squadron may not stand somewhere. */
export type SpotFault =
  /** Not wholly within the setup area. */
  | { kind: 'area' }
  /** Farther than `squadron_reach_mm` from every ship of its player's. */
  | { kind: 'far' }
  /** On something, by its name in a sentence. */
  | { kind: 'overlap'; what: string }

const touches = (obstacle: ObstacleShape, [x, y]: Point, radius: number) =>
  obstacle.pieces.some((piece) => distanceToPolygon([x, y], piece) < radius) ||
  (obstacle.circle !== null && Math.hypot(x - obstacle.circle[0][0], y - obstacle.circle[0][1]) < radius + obstacle.circle[1])

/** What is wrong with a squadron of `player`'s whose base has its centre at `spot`; null when it may stand there. */
export function spotFault(setup: SetupView, player: PlayerIndex, spot: Point): SpotFault | null {
  const [x, y] = spot
  const radius = setup.squadron_radius_mm
  // Both deployment zones reach to the ends of the setup area, one on each side of the table.
  const area = boundsOf(setup.zones.flat())
  if (x - radius < area.minX || x + radius > area.maxX || y - radius < area.minY || y + radius > area.maxY) return { kind: 'area' }

  const near = setup.ships.some(
    (ship) => ship.owner === player && distanceToPolygon(spot, ship.base) - radius <= setup.squadron_reach_mm,
  )
  if (!near) return { kind: 'far' }

  const obstacle = setup.obstacles.find((one) => touches(one, spot, radius))
  if (obstacle) return { kind: 'overlap', what: `the ${plain(obstacle.kind)}` }
  const ship = setup.ships.find((one) => distanceToPolygon(spot, one.base) < radius)
  if (ship) return { kind: 'overlap', what: ship.given_name ?? ship.name }
  const squadron = setup.squadrons.find((one) => Math.hypot(x - one.x, y - one.y) < 2 * radius)
  return squadron ? { kind: 'overlap', what: squadron.name } : null
}

/**
 * Where the ghost of a player's next squadron starts: beside one of their ships (the last one placed first), on the
 * side toward the other player where that is free. With no free place there, beside the ship all the same; the
 * player moves it from there. Null while they have no ship on the table.
 */
export function startSpot(setup: SetupView, player: PlayerIndex): Point | null {
  const { minY, maxY } = boundsOf(setup.zones.flat())
  const middle = (minY + maxY) / 2
  const gap = SETUP_STEPS.squadronGapMm
  const spots = setup.ships
    .filter((ship) => ship.owner === player)
    .reverse()
    .flatMap((ship) =>
      sidesAt(ship.base, setup.squadron_radius_mm + gap)
        .flatMap((side) => along(side, 2 * setup.squadron_radius_mm + gap))
        .sort((one, other) => Math.abs(one[1] - middle) - Math.abs(other[1] - middle)),
    )
  return spots.find((spot) => spotFault(setup, player, spot) === null) ?? spots[0] ?? null
}

/** Places along a line, every `step` from its middle toward both ends. */
function along([[ax, ay], [bx, by]]: [Point, Point], step: number): Point[] {
  const length = Math.hypot(bx - ax, by - ay)
  const each = Math.floor(length / 2 / step)
  return Array.from({ length: 2 * each + 1 }, (_, index) => {
    const part = 0.5 + ((index - each) * step) / length
    return [ax + part * (bx - ax), ay + part * (by - ay)]
  })
}
