/**
 * Ship and squadron silhouettes: original top-down drawings, one per hull, as SVG path data.
 * Drawing only: no number of the game is in here (stats come from the catalog).
 *
 * Coordinates. A ship is drawn in a box of ±21 × ±42 units with its front toward −y; the box is
 * laid over the card's base (so one unit across is a little longer than one unit along: round
 * things are drawn as ellipses to come out round). A squadron is drawn in a circle of radius 19,
 * front toward −y, laid over its round base.
 *
 * Layers, from the bottom: `hull` (the outline, in the side's colour), `raised` (decks and
 * superstructure, each one lighter than what it lies on), `recess` (windows and wells, dark),
 * `lines` (thin panel lines) and `glow` (engine exhausts).
 *
 * Several cards share a hull (a CR90 A and a CR90 B are the same ship), so art is keyed by hull
 * and the server says which drawing a ship card uses (`art`). Squadrons share a drawing by their `type`:
 * a squadron with a name of its own looks like the others of its type. A card with no art is drawn as its
 * base outline, a ship with its name and a squadron with its type's initials.
 *
 * The drawings are in art/, one file per faction (a hull that several factions fly is in the file
 * of one of them), and art/draw.ts has the helpers they are made with.
 */

import { line, type ShipArt } from './art/draw'
import { EMPIRE_ART } from './art/empire'
import { REBEL_ART } from './art/rebels'
import { REPUBLIC_ART } from './art/republic'
import { SEPARATIST_ART } from './art/separatists'
import { SQUADRON_ART } from './art/squadrons'

export type { ShipArt } from './art/draw'

/** The box a drawing is made in, to be laid over the base. */
export const ART_BOX = {
  ship: { halfWidth: 21, halfLength: 42 },
  squadron: { radius: 19 },
} as const

/** Every ship drawing, by the name of its hull. */
export const ART: Record<string, ShipArt> = { ...EMPIRE_ART, ...REBEL_ART, ...REPUBLIC_ART, ...SEPARATIST_ART }

/**
 * For a ship nobody has drawn yet, on the table: an arrowhead in the ship's box that shows which
 * end of the bare base is the front.
 */
export const BOW_MARK: string = line([-12, -14], [0, -34], [12, -14])

const drawing = (art: Record<string, ShipArt>, name: string): ShipArt | null =>
  Object.hasOwn(art, name) ? art[name] : null

/** The drawing for a ship, or null when nobody has drawn its hull yet. */
export function artFor(card: { art: string }): ShipArt | null {
  return drawing(ART, card.art)
}

/** The drawing for a squadron, or null when nobody has drawn its type yet. */
export function squadronArtFor(card: { type: string }): ShipArt | null {
  return drawing(SQUADRON_ART, card.type)
}
