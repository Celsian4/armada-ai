/**
 * The engine's words as the page says them: who a ship is, what a decision asks, what each of its
 * options does, and what a line of the event log says.
 *
 * The server sends a decision's `kind`, `prompt`, `context` and, per option, an `index` and the
 * engine's own `label`. The labels are short and written for a developer (`concentrate_fire`,
 * `not_now`, `ship 3`, `(0, -1, 2) left`, `red hit_hit`): this file words them for a player. Nothing
 * here decides anything: an option is still answered by its `index`, and a label or a kind this
 * file does not know is shown in the engine's own words (underscores as blanks, ships by name).
 *
 * Every table below is keyed by the server's identifiers; armada/rules/flow/*.py and
 * armada/rules/blocks.py are where they come from.
 */
import { DIE_COLOURS } from '../config'
import { commandLabel, isCommand } from './commands'
import type { DecisionOption, PendingDecision, PlayerIndex, Scene, SceneEvent } from './types'

/** Who is reading, and what each player is called (`names[you]` is "You"). */
export interface Speaker {
  you: PlayerIndex | null
  names: string[]
}

/** What the wording functions need to know of the game. */
export interface Wording {
  scene: Pick<Scene, 'ships' | 'obstacles'>
  who: Speaker
}

// ---- small tools ----

/** First letter upper case. */
export function sentence(text: string): string {
  return text.charAt(0).toUpperCase() + text.slice(1)
}

/** An identifier of the engine's in plain words: `hit_hit` → "hit hit", `obstacle.station` → "obstacle: station". */
export function plain(text: string): string {
  return text.replace(/_/g, ' ').replace(/(\w)\.(\w)/g, '$1: $2')
}

export function playerName(who: Speaker, player: PlayerIndex): string {
  return who.names[player] ?? `Player ${player + 1}`
}

/** "your" or "Grace's". */
export function possessive(who: Speaker, player: PlayerIndex): string {
  return player === who.you ? 'your' : `${playerName(who, player)}'s`
}

/**
 * A ship's name on its own. A fleet may hold several ships of one card: those are told apart by a
 * number, in the order of their ids ("Nebulon-B Escort Frigate 2").
 */
export function shipTitle(scene: Pick<Scene, 'ships'>, uid: number): string {
  const ship = scene.ships.find((one) => one.uid === uid)
  if (!ship) return `ship ${uid}`
  const number = shipNumber(scene, uid)
  return number === null ? ship.name : `${ship.name} ${number}`
}

/** The number that tells a ship from its owner's others of the same card; null when it is the only one. */
export function shipNumber(scene: Pick<Scene, 'ships'>, uid: number): number | null {
  const ship = scene.ships.find((one) => one.uid === uid)
  if (!ship) return null
  const alike = scene.ships.filter((one) => one.owner === ship.owner && one.name === ship.name)
  return alike.length > 1 ? alike.indexOf(ship) + 1 : null
}

/** A ship with its owner: "your Victory II-class Star Destroyer", "Grace's CR90 Corvette A". */
export function shipOf({ scene, who }: Wording, uid: number): string {
  const ship = scene.ships.find((one) => one.uid === uid)
  return ship ? `${possessive(who, ship.owner)} ${shipTitle(scene, uid)}` : `ship ${uid}`
}

const SHIP_IN_LABEL = /\bship (\d+)\b/

/** The ship an option names (`activate ship 3`, `ship 3`), or null: for marking it on the table. */
export function optionShip(option: DecisionOption): number | null {
  const found = SHIP_IN_LABEL.exec(option.label)
  return found ? Number(found[1]) : null
}

/** The engine's text with its ships named, its command identifiers worded and its underscores gone. */
function reworded(text: string, wording: Wording): string {
  if (isCommand(text)) return commandLabel(text)
  return plain(text.replace(new RegExp(SHIP_IN_LABEL, 'g'), (_, uid: string) => shipOf(wording, Number(uid))))
}

// ---- options ----

/** `(0, -1, 2) left`: the clicks of each joint (positive turns left: armada/geometry/maneuver.py) and the tool's side. */
const COURSE_LABEL = /^\(([-\d,\s]*)\)\s*(\w+)?$/

function courseLabel(label: string): string | null {
  const found = COURSE_LABEL.exec(label)
  if (!found) return null
  const clicks = found[1].split(',').map((part) => part.trim()).filter(Boolean).map(Number)
  if (clicks.some((click) => !Number.isInteger(click))) return null
  const bends = clicks
    .map((click, joint) => (click === 0 ? null : `joint ${joint + 1}: ${Math.abs(click)} ${click > 0 ? 'left' : 'right'}`))
    .filter((bend) => bend !== null)
  const course = clicks.length === 0 ? 'Stay in place' : bends.length === 0 ? 'Straight ahead' : sentence(bends.join(', '))
  const side = found[2] && found[2] !== 'None' ? ` (tool on the ${found[2]})` : ''
  return course + side
}

/**
 * `red hit_hit`: a die of the pool by colour and face; `red`: a die by colour alone. Only for the
 * dice colours the page knows (a `block_choice` may also ask for a hull zone or a card).
 */
function dieLabel(label: string): string | null {
  const found = /^([a-z]+)(?: ([a-z_]+))?$/.exec(label)
  if (!found || !DIE_COLOURS.includes(found[1])) return null
  return found[2] ? `${sentence(found[1])} die: ${found[2].split('_').join(' + ')}` : `${sentence(found[1])} die`
}

/** `move_shield (1)`: something to buy and what it costs. */
function pricedLabel(label: string): string | null {
  const found = /^(\w+) \((\d+)\)$/.exec(label)
  return found ? `${sentence(plain(found[1]))} (costs ${found[2]})` : null
}

/** `right (long)`: a hull zone and the range to it. */
function zoneAtRangeLabel(label: string): string | null {
  const found = /^(\w+) \((\w+)\)$/.exec(label)
  return found ? `${sentence(found[1])} hull zone, at ${found[2]} range` : null
}

const amount = (unit: (n: string) => string) => (label: string) => (/^\d+$/.test(label) ? unit(label) : null)

/** How to spend a command (`use_command`): the engine's one-word answers. */
const COMMAND_USES: Record<string, string> = {
  dial: 'Spend the dial',
  token: 'Spend the token',
  both: 'Spend the dial and the token',
  not_now: 'Not now',
}

/**
 * Per decision kind, how its options' labels are worded when the engine's own are not plain
 * words. A function answers null for a label it does not recognise: the general wording is then used.
 */
const OPTION_WORDING: Record<string, (label: string, wording: Wording) => string | null> = {
  use_command: (label) => COMMAND_USES[label] ?? null,
  course: courseLabel,
  block_choice: dieLabel,
  remove_obstructed_die: dieLabel,
  spend_points: pricedLabel,
  defending_zone: zoneAtRangeLabel,
  change_speed: amount((n) => `Speed ${n}`),
  redirect_amount: amount((n) => `${n} damage`),
}

/** What an option's button says. */
export function optionLabel(decision: Pick<PendingDecision, 'kind'>, option: DecisionOption, wording: Wording): string {
  const special = OPTION_WORDING[decision.kind]?.(option.label, wording)
  return special ?? sentence(reworded(option.label, wording))
}

// ---- what a decision asks ----

/** Per decision kind, its heading when the engine's `prompt` is not one (several prompts are only a command's or an effect's identifier). */
const TITLES: Record<string, (decision: PendingDecision, wording: Wording) => string> = {
  set_dial: () => 'Set a command dial',
  activate_ship: () => 'Activate a ship',
  dial_or_token: (decision) => `${commandLabel(decision.prompt)} dial revealed: keep it or take a token`,
  use_command: (decision) => `Resolve ${commandLabel(decision.prompt)} now?`,
  spend_points: (decision) => `${commandLabel(decision.prompt)}: spend your points`,
  course: () => 'Choose a course',
  change_speed: () => 'Change speed',
  block_choice: (decision) => `Choose ${/^[aeiou]/.test(decision.prompt) ? 'an' : 'a'} ${plain(decision.prompt)}`,
  use_effect: (decision) => `Resolve next: ${plain(decision.prompt).replace(': ', ' ')}`,
}

/** The heading of a decision. */
export function decisionTitle(decision: PendingDecision, wording: Wording): string {
  return TITLES[decision.kind]?.(decision, wording) ?? sentence(reworded(decision.prompt, wording))
}

/** Context keys that name a ship by its id. */
const SHIP_KEYS = new Set(['ship', 'attacker', 'defender'])
/** Context keys that say nothing to a player (the owner is in the ship's name; `pool` is only a marker). */
const SILENT_KEYS = new Set(['owner', 'pool'])

/**
 * What the decision is about, as "name: value" pairs from the engine's `context`: ships by name,
 * everything else in the engine's own words. Values that are not a word or a number are left out.
 */
export function decisionContext(decision: PendingDecision, wording: Wording): { name: string; value: string }[] {
  const lines = []
  for (const [key, value] of decision.context) {
    if (SILENT_KEYS.has(key)) continue
    if (typeof value !== 'string' && typeof value !== 'number') continue
    const name = sentence(plain(key))
    if (SHIP_KEYS.has(key) && typeof value === 'number') lines.push({ name, value: sentence(shipOf(wording, value)) })
    else if (key === 'obstacle' && typeof value === 'number')
      lines.push({ name, value: sentence(plain(wording.scene.obstacles[value]?.kind ?? String(value))) })
    else lines.push({ name, value: plain(String(value)) })
  }
  return lines
}

/** The line shown while somebody else decides. */
export function waitingLine(decision: PendingDecision, wording: Wording): string {
  return `Waiting for ${playerName(wording.who, decision.player)}: ${decisionTitle(decision, wording)}.`
}

// ---- the event log ----

const tuple = (data: unknown): unknown[] => (Array.isArray(data) ? data : [])
const isUid = (value: unknown): value is number => typeof value === 'number'

/**
 * Per event kind (`Event(...)` in armada/rules and armada/engine/deck.py), its sentence. `data` is
 * what the player may know: an event hidden from them arrives in its redacted form (a dial set by
 * the opponent has no command). Null when the data is not as expected: the general line is used.
 */
const EVENTS: Record<string, (data: unknown[], wording: Wording) => string | null> = {
  dial_set: ([uid, command], wording) => {
    if (!isUid(uid)) return null
    const ship = sentence(shipOf(wording, uid))
    return typeof command === 'string'
      ? `${ship}: ${commandLabel(command)} dial set.`
      : `${ship}: a command dial set, face down.`
  },
  dial_revealed: ([uid, command], wording) =>
    isUid(uid) && typeof command === 'string'
      ? `${sentence(shipOf(wording, uid))} revealed ${commandLabel(command)}.`
      : null,
  damage_card_dealt: ([uid, face, card], wording) => {
    if (!isUid(uid)) return null
    const ship = sentence(shipOf(wording, uid))
    if (face === 'faceup' && typeof card === 'string') return `${ship} was dealt a face-up damage card: ${plain(card)}.`
    return `${ship} was dealt a ${face === 'faceup' ? 'face-up' : 'face-down'} damage card.`
  },
  ship_destroyed: ([uid], wording) => (isUid(uid) ? `${sentence(shipOf(wording, uid))} was destroyed.` : null),
  deck_reshuffled: () => 'The damage deck was reshuffled.',
}

/** One line of the battle log. An event this page does not know is named in the engine's words, never dropped. */
export function eventSentence(event: SceneEvent, wording: Wording): string {
  const known = typeof event?.kind === 'string' ? EVENTS[event.kind]?.(tuple(event.data), wording) : null
  if (known) return known
  return `${sentence(plain(String(event?.kind ?? 'event')))}.`
}
