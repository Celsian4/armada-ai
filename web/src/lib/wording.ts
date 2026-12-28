/**
 * The engine's words as the page says them: who a ship is, what a decision asks, what each of its
 * options does, and what a line of the battle log says.
 *
 * The server sends a decision's `kind`, `prompt`, `context` and, per option, an `index`, the
 * engine's own `label` (short, written for a developer: `ship 3`, `(0, -1, 2) left`) and what the
 * option is about as named fields (`kind: 'ship', ship: 3`: lib/types.ts `OptionFields`). The page
 * words an option from those fields and never reads anything out of a label; a label is shown,
 * tidied, only where the fields say nothing more than "this is some choice". Nothing here decides
 * anything: an option is still answered by its `index`, and a kind this file does not know is
 * shown in the engine's own words (underscores as blanks).
 *
 * Every table below is keyed by the server's identifiers; armada/rules/flow/*.py,
 * armada/rules/blocks.py, armada/view/options.py and armada/view/log.py are where they come from.
 */
import { commandLabel, isCommand } from './commands'
import type { DecisionOption, LogEntry, PendingDecision, PlayerIndex, Scene, SceneEvent } from './types'

/** Who is reading, and what each player is called (`names[you]` is "You"). */
export interface Speaker {
  you: PlayerIndex | null
  names: string[]
}

/** What the wording functions need to know of the game. */
export interface Wording {
  /** `attack` (the attack being resolved) names the dice and the defender's tokens an option points at. */
  scene: Pick<Scene, 'ships' | 'obstacles'> & Partial<Pick<Scene, 'attack' | 'squadrons'>>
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

/** "your" or "Grace's". (Only for a name that reads well so: `owned` handles every name.) */
export function possessive(who: Speaker, player: PlayerIndex): string {
  return player === who.you ? 'your' : `${playerName(who, player)}'s`
}

/**
 * Something as somebody's, by their name: "Grace's ships". The one place the page makes a
 * possessive. A name that does not end in a letter or a digit (a bot's, "Beginner bot (neutral)")
 * cannot take 's: it gets "ships of Beginner bot (neutral)".
 */
export function owned(name: string, thing: string): string {
  return /[\p{L}\p{N}]$/u.test(name) ? `${name}'s ${thing}` : `${thing} of ${name}`
}

/** Something as a player's, as the reader says it: "your score", "Grace's score". */
export function ownedBy(who: Speaker, player: PlayerIndex, thing: string): string {
  return player === who.you ? `your ${thing}` : owned(playerName(who, player), thing)
}

/** The squadron of this uid; undefined when it is a ship's or nobody's. */
const squadronIn = (scene: Partial<Pick<Scene, 'squadrons'>>, uid: unknown) =>
  scene.squadrons?.find((one) => one.uid === uid)

/**
 * A ship's name on its own: the scene's `title` (the name its player gave it, or else the card's name,
 * numbered by the server when the fleet holds several of that card: "Nebulon-B Escort Frigate 2"). A list
 * of ships without titles (not a table's scene) is numbered here by the same rule. A squadron, whose uid no
 * ship has, is named by its `title` too.
 */
export function shipTitle(
  scene: { ships: Pick<Scene['ships'][number], 'uid' | 'owner' | 'name'>[] } & Partial<Pick<Scene, 'squadrons'>>,
  uid: number,
): string {
  const ship = scene.ships.find((one) => one.uid === uid)
  if (!ship) return squadronIn(scene, uid)?.title ?? `ship ${uid}`
  if ('title' in ship && typeof ship.title === 'string' && ship.title) return ship.title
  const alike = scene.ships.filter((one) => one.owner === ship.owner && one.name === ship.name)
  return alike.length > 1 ? `${ship.name} ${alike.indexOf(ship) + 1}` : ship.name
}

/**
 * A ship as a tab and a label over the table write it: its name and, apart from it, the number that tells
 * it from its fleet's others of the same card (a long name is cut short there; the number never is).
 * A ship its player named has no number. A ship of the setup message has no `class_title` and so none either.
 */
export function shipLabel(
  ship: Pick<Scene['ships'][number], 'name' | 'given_name'> & { class_title?: string },
): { name: string; number: string } {
  if (ship.given_name) return { name: ship.given_name, number: '' }
  return { name: ship.name, number: (ship.class_title ?? ship.name).slice(ship.name.length).trim() }
}

/**
 * The ships of one fleet, given by their cards' names in fleet order, numbered where the fleet has several of a
 * card: the `class_title` the scene will give them, for the screens before the game.
 */
export function classTitles(cards: readonly string[]): string[] {
  return cards.map((card, index) => {
    const several = cards.filter((other) => other === card).length > 1
    return several ? `${card} ${cards.slice(0, index + 1).filter((other) => other === card).length}` : card
  })
}

/** A ship or squadron with its owner: "your Victory II-class Star Destroyer", "Grace's CR90 Corvette A". */
export function shipOf({ scene, who }: Wording, uid: number): string {
  const ship = scene.ships.find((one) => one.uid === uid) ?? squadronIn(scene, uid)
  return ship ? ownedBy(who, ship.owner, shipTitle(scene, uid)) : `ship ${uid}`
}

/** The ship an option is about (the option's own field), or null. */
export function optionShip(option: DecisionOption): number | null {
  return option.kind === 'ship' ? option.ship : null
}

/** The engine's text tidied: a command's identifier worded, underscores gone. Nothing is read out of it. */
function tidied(text: string): string {
  return isCommand(text) ? commandLabel(text) : plain(text)
}

/** "a" or "an" for the word that follows. */
const article = (word: string) => (/^[aeiou]/i.test(word) ? 'an' : 'a')

/** A die's face in words: `hit_crit` is "hit + crit". */
export function faceWords(face: string): string {
  return face.split('_').join(' + ')
}

// ---- options ----

/** The clicks of each joint (positive turns left: armada/geometry/maneuver.py) and the tool's side. */
function courseWords(clicks: number[], side: string | null): string {
  const bends = clicks
    .map((click, joint) => (click === 0 ? null : `joint ${joint + 1}: ${Math.abs(click)} ${click > 0 ? 'left' : 'right'}`))
    .filter((bend) => bend !== null)
  const course = clicks.length === 0 ? 'Stay in place' : bends.length === 0 ? 'Straight ahead' : sentence(bends.join(', '))
  return course + (side ? ` (tool on the ${side})` : '')
}

/** How to spend a command (`use_command`): the engine's one-word answers. */
const COMMAND_USES: Record<string, string> = {
  dial: 'Spend the dial',
  token: 'Spend the token',
  both: 'Spend the dial and the token',
  not_now: 'Not now',
}

/** The words after a hull zone for the range the option's field gives (a defending zone's); none without one. */
const rangeWords = (range: string | undefined): string => (range ? `, at ${plain(range)} range` : '')

/** A defense token of the ship or squadron being attacked, by its place among its tokens. */
function defenderToken({ scene }: Wording, index: number): string | null {
  const attack = scene.attack
  const defender = attack
    ? (scene.ships.find((ship) => ship.uid === attack.defender) ?? squadronIn(scene, attack.defender))
    : undefined
  return defender?.tokens[index]?.[0] ?? null
}

/** The decision an option is of, as far as its words need it. */
type Asked = Pick<PendingDecision, 'kind'> & Partial<Pick<PendingDecision, 'context'>>

/** What a rule of the squadrons' does, where its identifier does not say it. */
const ENTRY_WORDS: Record<string, string> = {
  'squadron_obstacle.station': 'Station: recover hull',
}

/** A rule that applies now: a squadron's keyword by its name, any other in the engine's words. */
function entryWords(entry: string): string {
  if (Object.hasOwn(ENTRY_WORDS, entry)) return ENTRY_WORDS[entry]
  const keyword = /^keyword\.(.+)$/.exec(entry)?.[1]
  return sentence(keyword ? `${plain(keyword)} (keyword)` : plain(entry))
}

/** `done`: what stopping here means, for the decisions where the engine's word does not say it. */
function doneWords(decision: Asked): string | null {
  if (decision.kind === 'squadron_action') return 'Do nothing'
  if (decision.kind === 'clear_raid_tokens') return 'Keep the raid tokens'
  if (decision.kind !== 'reroll_dice') return null
  return tuple(about(decision, 'chosen')).length ? 'Choose no more: roll' : 'Reroll none'
}

type Worded<K extends DecisionOption['kind']> = (
  option: Extract<DecisionOption, { kind: K }>,
  decision: Asked,
  wording: Wording,
) => string | null

/**
 * Per kind of option (what its fields are), what its button says. Null: the fields are not what
 * this page expects, or say nothing a player would read; the engine's label is then shown, tidied.
 */
const OPTION_WORDING: { [K in DecisionOption['kind']]?: Worded<K> } = {
  ship: (option, decision, wording) => {
    const ship = shipOf(wording, option.ship)
    return decision.kind === 'activate_ship' ? `Activate ${ship}` : sentence(ship)
  },
  squadron: (option, decision, wording) => {
    const squadron = shipOf(wording, option.squadron)
    if (decision.kind === 'overlapped_squadron') return `Place ${squadron}`
    const activates = decision.kind === 'activate_squadron' || decision.kind === 'command_squadron'
    return activates ? `Activate ${squadron}` : sentence(squadron)
  },
  spot: (option, decision, wording) => {
    const moved = decision.kind === 'squadron_move' ? squadronIn(wording.scene, about(decision, 'squadron')) : undefined
    const centre = moved?.centre
    return centre && centre[0] === option.x && centre[1] === option.y ? 'Stay where it is' : 'A suggested spot'
  },
  move: () => 'Move',
  attack: () => 'Attack',
  done: (_option, decision) => doneWords(decision),
  none: (_option, decision) => (decision.kind === 'command_squadron' ? 'Activate no more' : null),
  zone: (option, decision) =>
    decision.kind === 'attack_zone'
      ? `Attack from the ${option.zone} hull zone`
      : `${sentence(plain(option.zone))} hull zone${rangeWords(option.range)}`,
  token: (option, decision, wording) => {
    const name = defenderToken(wording, option.token_index)
    if (name === null) return null
    return decision.kind === 'spend_accuracy' ? `Lock the ${plain(name)} token` : `${sentence(plain(name))} token`
  },
  die: (option) => `${sentence(option.color)} die`,
  pool_die: (option, _decision, wording) => {
    const die = wording.scene.attack?.pool[option.die_index]
    return die ? `${sentence(die.color)} die: ${faceWords(die.face)}` : null
  },
  color: (option) => `${sentence(option.color)} dice`,
  joint: (option) => `Joint ${option.joint + 1}`,
  course: (option) => courseWords(option.clicks, option.side),
  obstacle: (option, _decision, wording) => {
    const obstacle = wording.scene.obstacles[option.obstacle]
    return obstacle ? sentence(plain(obstacle.kind)) : null
  },
  faceup: (option) => `${sentence(plain(option.card))} (face up)`,
  facedown: () => 'A face-down card',
  command: (option, decision) => `${decision.kind === 'raid_command' ? 'Block ' : ''}${commandLabel(option.command)}`,
  command_token: (option) =>
    `Discard the ${commandLabel(option.command)} token: clear the ${commandLabel(option.command)} raid token`,
  choice: (option, decision) => {
    if (decision.kind === 'clear_raid_tokens' && option.choice === 'dial') return 'Discard the dial: clear them all'
    return decision.kind === 'use_command' ? (COMMAND_USES[option.choice] ?? null) : null
  },
  speed: (option) => `Speed ${option.speed}`,
  amount: (option) => `${option.amount} damage`,
  item: (option) => `${sentence(plain(option.item))} (costs ${option.cost})`,
  entry: (option) => entryWords(option.entry),
}

/** What an option's button says. */
export function optionLabel(decision: Asked, option: DecisionOption, wording: Wording): string {
  const worded = Object.hasOwn(OPTION_WORDING, option.kind) ? (OPTION_WORDING[option.kind] as Worded<DecisionOption['kind']>) : undefined
  return worded?.(option, decision, wording) ?? sentence(tidied(option.label))
}

/**
 * Every option's words, with the ones that would read alike told apart by their place ("Brace
 * token (2)"): two options are never the same button. In the order of `decision.options`.
 */
export function optionLabels(decision: Asked & Pick<PendingDecision, 'options'>, wording: Wording): string[] {
  const labels = (decision.options ?? []).map((option) => optionLabel(decision, option, wording))
  const seen = new Map<string, number>()
  return labels.map((label) => {
    if (labels.filter((other) => other === label).length < 2) return label
    const place = (seen.get(label) ?? 0) + 1
    seen.set(label, place)
    return `${label} (${place})`
  })
}

// ---- what a decision asks ----

/** A value of the decision's `context` by its key. */
const about = (decision: Asked, key: string): unknown => decision.context?.find(([name]) => name === key)?.[1]

/**
 * The headings of the `block_choice` prompts that are not the name of what is chosen (`hull_zone`) but of
 * the rule asking (a damage card's): what the player chooses, said in full.
 */
const BLOCK_CHOICE_TITLES: Record<string, string> = {
  remove_die_to_roll: 'Choose a die to remove before the roll',
  lose_most_shielded_zone: 'Choose the hull zone that loses all its shields',
  spend_die_for_raid: 'Choose the die to spend for a raid token',
}

/** A ship or squadron the context names, in a sentence; the fallback when it names none. */
const pieceOf = (decision: Asked, key: string, wording: Wording, otherwise: string): string => {
  const uid = about(decision, key)
  return typeof uid === 'number' ? shipOf(wording, uid) : otherwise
}

/** " (2 left)" from the context's count; nothing without one. */
const leftWords = (decision: Asked): string => {
  const left = about(decision, 'left')
  return typeof left === 'number' ? ` (${left} left)` : ''
}

/**
 * Per decision kind, its heading when the engine's `prompt` is not one: several prompts are only a
 * command's or an effect's identifier, and some name a ship by its id (`defending hull zone of
 * ship 0`), which the `context` says properly. Null: the context is not as expected; the prompt is shown.
 */
const TITLES: Record<string, (decision: PendingDecision, wording: Wording) => string | null> = {
  set_dial: () => 'Set a command dial',
  activate_ship: () => 'Activate a ship',
  dial_or_token: (decision) => `${commandLabel(decision.prompt)} dial revealed: keep it or take a token`,
  use_command: (decision) => `Resolve ${commandLabel(decision.prompt)} now?`,
  spend_points: (decision) => `${commandLabel(decision.prompt)}: spend your points`,
  course: () => 'Choose a course',
  change_speed: () => 'Change speed',
  activate_squadron: (decision) => {
    const [turn, of] = [about(decision, 'activation'), about(decision, 'of')]
    const counted = typeof turn === 'number' && typeof of === 'number' && of > 1
    return `Activate a squadron${counted ? ` (${turn} of ${of})` : ''}`
  },
  command_squadron: (decision, wording) =>
    `Squadron command of ${pieceOf(decision, 'ship', wording, 'the ship')}: activate a squadron${leftWords(decision)}`,
  squadron_action: (decision, wording) => `Choose what ${pieceOf(decision, 'squadron', wording, 'the squadron')} does`,
  squadron_move: (decision, wording) => `Move ${pieceOf(decision, 'squadron', wording, 'the squadron')}`,
  overlapped_squadron: (decision, wording) =>
    `Choose which squadron to place next beside ${pieceOf(decision, 'ship', wording, 'the ship')}`,
  place_squadron: (decision, wording) => {
    const ship = pieceOf(decision, 'ship', wording, 'the ship')
    return `Place ${pieceOf(decision, 'squadron', wording, 'the squadron')} beside ${ship}`
  },
  reroll_dice: (decision) => `Choose a die to reroll${leftWords(decision)}`,
  clear_raid_tokens: (decision, wording) =>
    `Clear the raid tokens of ${pieceOf(decision, 'ship', wording, 'the ship')}`,
  raid_command: (decision, wording) =>
    `Choose the command to block on ${pieceOf(decision, 'defender', wording, 'the ship')}`,
  attack_target: (decision, wording) => {
    const zone = about(decision, 'attacking_zone')
    const attacker = about(decision, 'attacker')
    if (squadronIn(wording.scene, attacker)) return `Choose a target for ${shipOf(wording, attacker as number)}`
    return typeof zone === 'string' ? `Choose a target for the ${plain(zone)} hull zone` : 'Choose a target'
  },
  defending_zone: (decision, wording) => {
    const defender = about(decision, 'defender')
    return typeof defender === 'number' ? `Choose the hull zone of ${shipOf(wording, defender)} to attack` : 'Choose the defending hull zone'
  },
  block_choice: (decision) =>
    Object.hasOwn(BLOCK_CHOICE_TITLES, decision.prompt)
      ? BLOCK_CHOICE_TITLES[decision.prompt]
      : `Choose ${article(decision.prompt)} ${plain(decision.prompt)}`,
  use_effect: (decision) => `Resolve next: ${plain(decision.prompt).replace(': ', ' ')}`,
}

/** The kind of attack (`scene.attack.kind`, a log line's `attack_kind`) a defender answers with. */
export const SALVO = 'salvo'

/** A salvo attack in words: who fires back at whom. */
const firesBack = (attacker: string, defender: string) => `${attacker} fires back at ${defender} (salvo)`

/** The kind of attack a squadron answers one on it with. */
export const COUNTER = 'counter'

/** Per kind of attack that answers another, who attacks whom in words. */
export const ANSWERS: Record<string, (attacker: string, defender: string) => string> = {
  [SALVO]: firesBack,
  [COUNTER]: (attacker, defender) => `${attacker} strikes back at ${defender} (counter)`,
}

/** The heading of a decision; while a salvo or a counter is being resolved, it says so first. */
export function decisionTitle(decision: PendingDecision, wording: Wording): string {
  const worded = Object.hasOwn(TITLES, decision.kind) ? TITLES[decision.kind](decision, wording) : null
  const title = worded ?? sentence(tidied(decision.prompt))
  const attack = wording.scene.attack
  if (!attack || !Object.hasOwn(ANSWERS, attack.kind)) return title
  const answers = ANSWERS[attack.kind]
  return `${answers(sentence(shipOf(wording, attack.attacker)), shipOf(wording, attack.defender))}. ${title}`
}

/** Context keys that name a ship or a squadron by its id. */
const SHIP_KEYS = new Set(['ship', 'attacker', 'defender', 'squadron'])
/**
 * Context keys that say nothing to a player (the owner is in the ship's name; `pool` is only a marker), or that the
 * heading says in words (how many squadrons to activate, how many dice to reroll); `own` and `x` are a keyword's
 * squadron, which the context names as the attacker too, and its number.
 */
const SILENT_KEYS = new Set(['owner', 'pool', 'activation', 'of', 'by_command', 'left', 'chosen', 'own', 'x'])

/**
 * What the decision is about, as "name: value" pairs from the engine's `context`: ships, obstacles and
 * damage cards by name, everything else in the engine's own words. Values that are not a word or a number are left out.
 */
export function decisionContext(decision: PendingDecision, wording: Wording): { name: string; value: string }[] {
  const lines = []
  for (const [key, value] of decision.context) {
    if (SILENT_KEYS.has(key)) continue
    // A squadron's reach is not one of the ruler's ranges, whatever the server calls it.
    if (key === 'range' && squadronIn(wording.scene, about(decision, 'attacker'))) continue
    if (typeof value !== 'string' && typeof value !== 'number') continue
    const name = sentence(plain(key))
    if (SHIP_KEYS.has(key) && typeof value === 'number') lines.push({ name, value: sentence(shipOf(wording, value)) })
    else if (key === 'obstacle' && typeof value === 'number')
      lines.push({ name, value: sentence(plain(wording.scene.obstacles[value]?.kind ?? String(value))) })
    else if (key === 'card' && typeof value === 'number') {
      // a damage card that asks something: its index in the face-up cards of the context's `ship`
      const card = wording.scene.ships.find((ship) => ship.uid === about(decision, 'ship'))?.faceup[value]
      lines.push({ name, value: card === undefined ? String(value) : sentence(plain(card)) })
    }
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

/** A damage card as far as the reader may know it; a way of lying this page does not know is not guessed at. */
function damageCard(face: unknown, card: unknown): string {
  if (face === 'faceup') return typeof card === 'string' ? `a face-up damage card: ${plain(card)}` : 'a face-up damage card'
  return face === 'facedown' ? 'a face-down damage card' : 'a damage card'
}
const isUid = (value: unknown): value is number => typeof value === 'number'

/**
 * The engine's own events (`scene.events`: positional data; a replay's steps carry these). Per
 * event kind (`Event(...)` in armada/rules and armada/engine/deck.py), its sentence. `data` is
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
    return `${ship} was dealt ${damageCard(face, card)}.`
  },
  ship_destroyed: ([uid], wording) => (isUid(uid) ? `${sentence(shipOf(wording, uid))} was destroyed.` : null),
  deck_reshuffled: () => 'The damage deck was reshuffled.',
}

/** One engine event as a sentence. An event this page does not know is named in the engine's words, never dropped. */
export function eventSentence(event: SceneEvent, wording: Wording): string {
  const known = typeof event?.kind === 'string' && Object.hasOwn(EVENTS, event.kind) ? EVENTS[event.kind](tuple(event.data), wording) : null
  if (known) return known
  return `${sentence(plain(String(event?.kind ?? 'event')))}.`
}

// ---- the battle log (`view.log`) ----

type Fields = Record<string, unknown>
/** A number as text; null when the field is not a number. */
const num = (value: unknown): string | null => (typeof value === 'number' ? String(value) : null)
const textOf = (value: unknown): string | null => (typeof value === 'string' ? value : null)
const count = (n: number, one: string, many = `${one}s`) => `${n} ${n === 1 ? one : many}`

/** A ship of a log line at the start of its sentence; null when the field is not a ship's id. */
function shipAt(wording: Wording, value: unknown): string | null {
  return typeof value === 'number' ? sentence(shipOf(wording, value)) : null
}

/** A ship of a log line within its sentence. */
function shipIn(wording: Wording, value: unknown): string | null {
  return typeof value === 'number' ? shipOf(wording, value) : null
}

/** A pool of dice in words: "red hit + hit, red blank, blue crit". */
function diceWords(pool: unknown): string | null {
  if (!Array.isArray(pool)) return null
  const dice = pool.map((die: Fields) => (textOf(die?.color) && textOf(die?.face) ? `${die.color} ${faceWords(String(die.face))}` : null))
  if (dice.some((die) => die === null)) return null
  return dice.length ? dice.join(', ') : 'no dice'
}

/** A sentence from parts that may be missing (null): null when any is. */
function said(parts: (string | null)[], make: (...parts: string[]) => string): string | null {
  return parts.every((part) => part !== null) ? make(...(parts as string[])) : null
}

const commandOf = (value: unknown): string | null => (typeof value === 'string' ? commandLabel(value) : null)
const zoneOf = (value: unknown): string | null => (typeof value === 'string' ? `${plain(value)} hull zone` : null)
const amountOf = (value: unknown, one: string): string | null => (typeof value === 'number' ? count(value, one) : null)

/** The ship or squadron a defense token of a log line belongs to. */
const tokenOwner = (entry: Fields): unknown => entry.ship ?? entry.squadron

/** An attack in the past, where no hull zone stands against another: a squadron attacks, or is attacked. */
function squadronAttack(entry: Fields, w: Wording): string | null {
  const [from, at] = [entry.attacking_zone, entry.defending_zone]
  if ((from !== null && zoneOf(from) === null) || (at !== null && zoneOf(at) === null)) return null
  const parts = [shipAt(w, entry.attacker), shipIn(w, entry.defender), textOf(entry.range)]
  return said(parts, (attacker, defender, range) => {
    let line = `${attacker} attacked ${defender}`
    if (entry.attack_kind === COUNTER) line = `${attacker} struck back at ${defender} (counter)`
    if (entry.attack_kind === SALVO) line = firesBack(attacker, defender)
    if (entry.attack_kind === 'snipe') line += ' from farther away (snipe)'
    if (at !== null) line += ` in its ${zoneOf(at)}`
    // A squadron's reach is not one of the ruler's ranges, whatever the server calls it: only a ship's is said.
    if (from !== null) line += ` from its ${zoneOf(from)}, at ${plain(range)} range`
    return `${line}${entry.obstructed === true ? ', obstructed' : ''}.`
  })
}

/**
 * Per kind of log line (armada/view/log.py), its sentence. A line hidden from the reader arrives
 * without what they may not know (the opponent's dial has no `command`, a face-down card no
 * `card`). Null when a field is not as expected: the neutral line is used.
 */
const LOG: Record<string, (entry: Fields, wording: Wording) => string | null> = {
  round_started: (entry) => said([num(entry.round)], () => `Round ${entry.round} began.`),
  phase_started: (entry) => said([textOf(entry.phase)], (phase) => `${sentence(plain(phase))} phase.`),
  ship_activated: (entry, w) => said([shipAt(w, entry.ship)], (ship) => `${ship} activated.`),
  dial_set: (entry, w) =>
    said([shipAt(w, entry.ship)], (ship) =>
      typeof entry.command === 'string' ? `${ship}: ${commandLabel(entry.command)} dial set.` : `${ship}: a command dial set, face down.`,
    ),
  dial_revealed: (entry, w) => said([shipAt(w, entry.ship), commandOf(entry.command)], (ship, command) => `${ship} revealed ${command}.`),
  command_resolved: (entry, w) => said([shipAt(w, entry.ship), commandOf(entry.command)], (ship, command) => `${ship} resolved ${command}.`),
  command_token_gained: (entry, w) =>
    said([shipAt(w, entry.ship), commandOf(entry.command)], (ship, command) => `${ship} took ${article(command)} ${command} token.`),
  command_token_spent: (entry, w) =>
    said([shipAt(w, entry.ship), commandOf(entry.command)], (ship, command) => `${ship} spent ${article(command)} ${command} token.`),
  command_token_discarded: (entry, w) =>
    said([shipAt(w, entry.ship), commandOf(entry.command)], (ship, command) => `${ship} discarded ${article(command)} ${command} token (over its limit).`),
  speed_changed: (entry, w) =>
    said([shipAt(w, entry.ship), num(entry.was), num(entry.speed)], (ship) => `${ship} changed speed from ${entry.was} to ${entry.speed}.`),
  ship_moved: (entry, w) => said([shipAt(w, entry.ship), num(entry.speed)], (ship) => `${ship} moved at speed ${entry.speed}.`),
  attack_declared: (entry, w) => {
    if (entry.attacking_zone === null || entry.defending_zone === null) return squadronAttack(entry, w)
    return said(
      [shipAt(w, entry.attacker), shipIn(w, entry.defender), zoneOf(entry.attacking_zone), zoneOf(entry.defending_zone), textOf(entry.range)],
      (attacker, defender, from, at, range) => {
        const who = entry.attack_kind === SALVO ? firesBack(attacker, defender) : `${attacker} attacked ${defender}`
        return `${who}: ${from} against ${at}, at ${plain(range)} range${entry.obstructed === true ? ', obstructed' : ''}.`
      },
    )
  },
  dice_rolled: (entry, w) => said([shipAt(w, entry.attacker), diceWords(entry.pool)], (attacker, dice) => `${attacker} rolled ${dice}.`),
  dice_changed: (entry, w) => said([shipAt(w, entry.attacker), diceWords(entry.pool)], (attacker, dice) => `${attacker}: the dice are now ${dice}.`),
  accuracy_spent: (entry, w) =>
    said(
      [shipAt(w, entry.attacker), shipIn(w, entry.defender), textOf(entry.token_type)],
      (attacker, defender, token) => `${attacker} spent an accuracy: the ${plain(token)} token of ${defender} is locked.`,
    ),
  defense_token_spent: (entry, w) =>
    said([shipAt(w, tokenOwner(entry)), textOf(entry.token_type), textOf(entry.state)], (ship, token, state) =>
      `${ship} spent ${article(token)} ${plain(token)} token (now ${plain(state)}).`,
    ),
  defense_token_changed: (entry, w) =>
    said(
      [shipAt(w, tokenOwner(entry)), textOf(entry.token_type), textOf(entry.state), textOf(entry.was)],
      (ship, token, state, was) =>
        state === 'ready'
          ? `${ship} readied its ${plain(token)} token.`
          : `${ship}: its ${plain(token)} token is now ${plain(state)} (was ${plain(was)}).`,
    ),
  damage_totaled: (entry, w) =>
    said(
      [shipAt(w, entry.attacker), shipIn(w, entry.defender), num(entry.damage)],
      (attacker, defender) =>
        `${attacker} deals ${entry.damage} damage to ${defender}${typeof entry.was === 'number' ? ` (${entry.was} before the defense tokens)` : ''}.`,
    ),
  shields_lost: (entry, w) =>
    said([shipAt(w, entry.ship), amountOf(entry.amount, 'shield'), zoneOf(entry.zone), num(entry.shields)], (ship, lost, zone) =>
      `${ship} lost ${lost} in the ${zone}${entry.redirected === true ? ' (redirected)' : ''}: ${entry.shields} left.`,
    ),
  shields_gained: (entry, w) =>
    said([shipAt(w, entry.ship), amountOf(entry.amount, 'shield'), zoneOf(entry.zone), num(entry.shields)], (ship, gained, zone) =>
      `${ship} recovered ${gained} in the ${zone}: now ${entry.shields}.`,
    ),
  shields_moved: (entry, w) =>
    said([shipAt(w, entry.ship), amountOf(entry.amount, 'shield'), zoneOf(entry.from_zone), zoneOf(entry.to_zone)], (ship, moved, from, to) =>
      `${ship} moved ${moved} from the ${from} to the ${to}.`,
    ),
  hull_damaged: (entry, w) =>
    said([shipAt(w, entry.ship), amountOf(entry.amount, 'damage card')], (ship, cards) =>
      `${ship} took ${cards}${typeof entry.zone === 'string' ? ` through the ${plain(entry.zone)} hull zone` : ''}.`,
    ),
  attack_ended: (entry, w) =>
    said([shipAt(w, entry.attacker), shipIn(w, entry.defender), num(entry.damage)], (attacker, defender) => {
      const damage = entry.damage === 0 ? 'no damage' : `${entry.damage} damage`
      return `${attacker} finished its attack on ${defender}: ${damage}${entry.destroyed === true ? ', destroying it' : ''}.`
    }),
  damage_card_dealt: (entry, w) => said([shipAt(w, entry.ship)], (ship) => `${ship} was dealt ${damageCard(entry.face, entry.card)}.`),
  damage_card_discarded: (entry, w) => said([shipAt(w, entry.ship)], (ship) => `${ship} discarded ${damageCard(entry.face, entry.card)}.`),
  ship_destroyed: (entry, w) => said([shipAt(w, entry.ship)], (ship) => `${ship} was destroyed.`),
  squadron_activated: (entry, w) =>
    said([shipAt(w, entry.squadron)], (one) =>
      `${one} activated${entry.by_command === true ? ', by a Squadron command' : ''}.`,
    ),
  squadron_moved: (entry, w) =>
    said([shipAt(w, entry.squadron)], (one) => {
      const [from, to] = [tuple(entry.from), tuple(entry.to)]
      const stayed = from.length > 0 && from.every((part, axis) => part === to[axis])
      return stayed ? `${one} stayed where it was.` : `${one} moved.`
    }),
  squadron_placed: (entry, w) =>
    said([shipAt(w, entry.squadron), shipIn(w, entry.ship)], (one, ship) =>
      `${one} was placed beside ${ship}, which had moved onto it.`,
    ),
  squadron_damaged: (entry, w) =>
    said([shipAt(w, entry.squadron), num(entry.amount), num(entry.hull)], (one, amount, hull) =>
      `${one} took ${amount} damage: hull ${hull} left.`,
    ),
  squadron_recovered: (entry, w) =>
    said([shipAt(w, entry.squadron), num(entry.amount), num(entry.hull)], (one, amount, hull) =>
      `${one} recovered ${amount} hull: now ${hull}.`,
    ),
  squadron_destroyed: (entry, w) =>
    said([shipAt(w, entry.squadron), amountOf(entry.points, 'point')], (one, points) => {
      const scorer = w.who.names.findIndex((_, player) => player !== entry.owner)
      const to = scorer < 0 ? '' : ` for ${scorer === w.who.you ? 'you' : playerName(w.who, scorer as PlayerIndex)}`
      return `${one} was destroyed (${points}${to}).`
    }),
  raid_token_gained: (entry, w) =>
    said([shipAt(w, entry.ship), commandOf(entry.command)], (ship, command) =>
      `${ship} got ${article(command)} ${command} raid token: it cannot resolve that command until it is cleared.`,
    ),
  raid_tokens_cleared: (entry, w) => {
    const commands = tuple(entry.commands).map(commandOf)
    return said([shipAt(w, entry.ship), ...commands], (ship, ...names) =>
      `${ship} cleared its raid ${names.length === 1 ? 'token' : 'tokens'}: ${names.join(', ')}.`,
    )
  },
  pass_token_spent: (entry, w) =>
    said([typeof entry.player === 'number' ? playerName(w.who, entry.player) : null], (player) => `${player} passed, spending a pass token.`),
  score_changed: (entry, w) =>
    said(
      [typeof entry.player === 'number' ? sentence(ownedBy(w.who, entry.player, 'score')) : null, num(entry.score), num(entry.was)],
      (score) => `${score} is now ${entry.score} (was ${entry.was}).`,
    ),
  time_ran_out: (entry, w) =>
    said([typeof entry.player === 'number' ? sentence(ownedBy(w.who, entry.player, 'time')) : null], (time) => `${time} ran out.`),
  deck_reshuffled: () => 'The damage deck was reshuffled.',
  // An engine event the log has no fields for: named by the engine's word.
  event: (entry) => said([textOf(entry.event)], (event) => `${sentence(plain(event))}.`),
}

/** One line of the battle log. A kind this page does not know is named in the server's word, never dropped. */
export function logSentence(entry: LogEntry, wording: Wording): string {
  const fields = entry as unknown as Fields | null
  const kind = typeof fields?.kind === 'string' ? fields.kind : null
  const known = kind !== null && Object.hasOwn(LOG, kind) ? LOG[kind](fields as Fields, wording) : null
  return known ?? `${sentence(plain(kind ?? 'event'))}.`
}

/** Lines that follow each other and say the same (a dial set face down, three times) as one line with a count. */
export function groupRepeats(lines: string[]): { text: string; count: number }[] {
  const groups: { text: string; count: number }[] = []
  for (const text of lines) {
    const last = groups.at(-1)
    if (last && last.text === text) last.count += 1
    else groups.push({ text, count: 1 })
  }
  return groups
}
