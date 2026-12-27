/** How the screens word what the server names with identifiers: play areas, bots, sides, passcodes. */
import { INCHES_PER_FOOT } from '../config'
import type { Options, PlayAreaChoice, PlayAreaPreset } from './types'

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

/** A passcode as the page shows it while it is typed: upper case, without blanks. */
export function tidyPasscode(typed: string): string {
  return typed.toUpperCase().replace(/\s+/g, '')
}

/** The sentence of a failure, for the player. */
export function sentenceOf(error: unknown): string {
  return error instanceof Error ? error.message : String(error)
}
