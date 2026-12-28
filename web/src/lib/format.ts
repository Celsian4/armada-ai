/** How the screens word what the server names with identifiers (play areas, bots, sides), and tidy what is typed. */
import { INCHES_PER_FOOT, SECONDS_PER_MINUTE, TEXT, TYPE_INITIALS_MAX } from '../config'
import type {
  CardInfo, DamageCardInfo, FeatureOption, FleetRules, Options, PlayAreaChoice, PlayAreaPreset, SquadronCardInfo,
} from './types'

/** A table's size as players say it: whole feet when it is ("6 × 3 ft"), otherwise inches ("48 × 40.5 in"). */
export function tableSize(widthIn: number, lengthIn: number): string {
  const wholeFeet = [widthIn, lengthIn].every((side) => Number.isInteger(side / INCHES_PER_FOOT))
  return wholeFeet
    ? `${widthIn / INCHES_PER_FOOT} × ${lengthIn / INCHES_PER_FOOT} ft`
    : `${widthIn} × ${lengthIn} in`
}

/** A preset table as the pills and the lobby name it: the server's label and its size ("Standard (6 × 3 ft)"). */
export function presetLabel(preset: PlayAreaPreset): string {
  return `${preset.label} (${tableSize(preset.width_in, preset.length_in)})`
}

/** A game's play area in words. A preset this page was not told about keeps the server's name. */
export function playAreaLabel(area: PlayAreaChoice, options: Options | null): string {
  if (typeof area !== 'string') return tableSize(area[0], area[1])
  const preset = options?.play_areas.presets.find((p) => p.name === area)
  return preset ? presetLabel(preset) : area
}

/** An identifier of the server's as a name: first letter upper case. Only for what the server gives no label. */
export function titled(name: string): string {
  return name.charAt(0).toUpperCase() + name.slice(1)
}

/**
 * The switches a damage card's effect needs that are off in a game, by the titles the server's options give them
 * (`switches`; the switch's own words until those have come). A switch the game says nothing of counts as on.
 */
export function switchedOff(
  card: Pick<DamageCardInfo, 'switches'> | null,
  features: Record<string, boolean>,
  switches: Pick<FeatureOption, 'name' | 'title'>[],
): string[] {
  return (card?.switches ?? [])
    .filter((name) => features[name] === false)
    .map((name) => switches.find((one) => one.name === name)?.title ?? titled(name.replaceAll('_', ' ')))
}

const plainWords = (text: string): string[] => text.toLowerCase().split(/[^\p{L}\p{N}]+/u).filter((word) => word !== '')

/**
 * The type of a squadron in words, where its own name does not say it: "E-wing" for Corran Horn, null for an "E-wing
 * Squadron". The words are the server's: the name of the type's ordinary card in the catalog (`cards`), less its
 * "Squadron"; the type's identifier while the catalog has not come, or has no such card.
 */
export function squadronTypeName(
  { type, name }: Pick<SquadronCardInfo, 'type' | 'name'>, cards: readonly CardInfo[] | null | undefined,
): string | null {
  const said = plainWords(name)
  if (plainWords(type).every((word) => said.includes(word))) return null
  const ordinary = cards?.find((card) => card.kind === 'squadron' && card.type === type && !card.unique)
  return ordinary ? ordinary.name.replace(/ Squadron$/, '') : titled(type)
}

/** What stands for a type of squadron nobody has drawn: the first letters of its words (`tie-fighter` is "TF"). */
export function typeInitials(type: string): string {
  const words = type.split(/[^\p{L}\p{N}]+/u).filter((word) => word !== '')
  return words.slice(0, TYPE_INITIALS_MAX).map((word) => word.charAt(0).toUpperCase()).join('')
}

/** The most points squadrons may cost in a fleet of `limit` points (`squadron_points` in armada/web/fleets.py). */
export function squadronPoints(limit: number, rules: Pick<FleetRules, 'squadron_share'>): number {
  const [part, whole] = rules.squadron_share
  return Math.ceil((limit * part) / whole)
}

/** A bot seat's two parts as the server labels them: the bot and, when it has one, its style of play. */
function botParts(seatBot: string, options: Options | null): { bot: string; style: string | null } {
  for (const bot of options?.bots ?? []) {
    if (bot.name === seatBot) return { bot: bot.label, style: null }
    const style = bot.styles.find((s) => s.name === seatBot)
    if (style) return { bot: bot.label, style: style.label.toLowerCase() }
  }
  return { bot: options?.bot_labels[seatBot] ?? seatBot, style: null }
}

/**
 * A bot seat in words ("Beginner bot, aggressive"), from the name `set_bot` took and the labels the
 * server gives. A bot that is not offered is called by
 * its label in `bot_labels`; one this page was not told about keeps the server's name.
 */
export function botLabel(seatBot: string, options: Options | null): string {
  const { bot, style } = botParts(seatBot, options)
  return style === null ? `${bot} bot` : `${bot} bot, ${style}`
}

/**
 * A bot seat as a name inside a sentence ("Beginner bot (neutral) is thinking…"): the style in
 * brackets, so the sentence does not read as a list.
 */
export function botName(seatBot: string, options: Options | null): string {
  const { bot, style } = botParts(seatBot, options)
  return style === null ? `${bot} bot` : `${bot} bot (${style})`
}

/** A side by the name the server gives it under the game's rules; a side this page was not told about keeps its id. */
export function factionName(id: string, ruleset: string, options: Options | null): string {
  return options?.factions[ruleset]?.find((side) => side.id === id)?.name ?? id
}

/** A time of at least a second in words: "2 minutes", "1 minute 30 seconds"; `short` for a button: "1 min 30 s". */
export function durationText(seconds: number, short = false): string {
  const part = (count: number, unit: string, brief: string) =>
    count === 0 ? [] : [short ? `${count} ${brief}` : `${count} ${unit}${count === 1 ? '' : 's'}`]
  const minutes = Math.floor(seconds / SECONDS_PER_MINUTE)
  return [...part(minutes, 'minute', 'min'), ...part(seconds % SECONDS_PER_MINUTE, 'second', 's')].join(' ')
}

/** The move timer in a game's settings (`Settings.move_seconds`; null: it has none), beside the words "Move timer". */
export function moveTimerText(seconds: number | null): string {
  return seconds === null ? TEXT.moveTimerOff : durationText(seconds)
}

/** A time in minutes, to two decimals: near enough to give the same whole seconds back (`secondsOf`). */
export function minutesOf(seconds: number): number {
  return Number((seconds / SECONDS_PER_MINUTE).toFixed(2))
}

/** Minutes as they were typed (parts of one too), in whole seconds. */
export function secondsOf(minutes: number): number {
  return Math.round(minutes * SECONDS_PER_MINUTE)
}

/** A passcode as the page shows it while it is typed: upper case, without blanks. */
export function tidyPasscode(typed: string): string {
  return typed.toUpperCase().replace(/\s+/g, '')
}

/** Every blank the server knows: what the browser calls white space, and a few control characters. */
const BLANKS = /[\s\x1c-\x1f\x85]+/u
/** Only characters that show nothing by themselves: blanks, control and zero-width ones, a few letters and marks. */
const NOTHING_TO_SEE =
  /^[\p{Z}\p{Cc}\p{Cf}\u034f\u115f\u1160\u17b4\u17b5\u2800\u3164\uffa0\ufe00-\ufe0f\u{e0100}-\u{e01ef}]*$/u
/** What sets the direction of the text after it, a name's even beyond its end: embeddings, overrides, isolates. */
const DIRECTIONS = /[\u202a-\u202e\u2066-\u2069]/gu

/**
 * A ship's name as the server will keep it (`_ship_name` in armada/web/lobby.py): without marks that set the
 * text's direction, composed, no blanks around it, single ones within, at most `maxChars` characters; '' when
 * there is nothing in it to see.
 * The fleet screen sends names in this form, since it knows the server's answer by the names in it: what
 * this gives, the server must leave as it is.
 */
export function tidyShipName(typed: string, maxChars: number | undefined): string {
  const words = typed.replace(DIRECTIONS, '').normalize('NFC').split(BLANKS).filter((word) => word !== '')
  const name = Array.from(words.join(' ')).slice(0, maxChars).join('').trimEnd()
  return NOTHING_TO_SEE.test(name) ? '' : name
}

/** The sentence of a failure, for the player. */
export function sentenceOf(error: unknown): string {
  return error instanceof Error ? error.message : String(error)
}
