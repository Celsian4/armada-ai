/** How the screens word what the server names with identifiers: play areas, bots, passcodes. */
import { INCHES_PER_FOOT } from '../config'
import type { Options, PlayAreaChoice } from './types'

/** A table's size as players say it: whole feet when it is ("6 × 3 ft"), otherwise inches ("48 × 40.5 in"). */
export function tableSize(widthIn: number, lengthIn: number): string {
  const wholeFeet = [widthIn, lengthIn].every((side) => Number.isInteger(side / INCHES_PER_FOOT))
  return wholeFeet
    ? `${widthIn / INCHES_PER_FOOT} × ${lengthIn / INCHES_PER_FOOT} ft`
    : `${widthIn} × ${lengthIn} in`
}

/** A game's play area in words. A preset this page was not told about keeps the server's name. */
export function playAreaLabel(area: PlayAreaChoice, options: Options | null): string {
  if (typeof area !== 'string') return tableSize(area[0], area[1])
  const preset = options?.play_areas.presets.find((p) => p.name === area)
  return preset ? tableSize(preset.width_in, preset.length_in) : area
}

/** An identifier of the server's as a name: first letter upper case. */
export function titled(name: string): string {
  return name.charAt(0).toUpperCase() + name.slice(1)
}

/** A bot seat in words ("Beginner bot, aggressive"), from the name `set_bot` took. */
export function botLabel(seatBot: string, options: Options | null): string {
  for (const bot of options?.bots ?? []) {
    if (bot.name === seatBot) return `${titled(bot.name)} bot`
    const style = bot.styles.find((s) => s.name === seatBot)
    if (style) return `${titled(bot.name)} bot, ${style.label.toLowerCase()}`
  }
  return `${titled(seatBot)} bot`
}

/** A passcode as the page shows it while it is typed: upper case, without blanks. */
export function tidyPasscode(typed: string): string {
  return typed.toUpperCase().replace(/\s+/g, '')
}

/** The sentence of a failure, for the player. */
export function sentenceOf(error: unknown): string {
  return error instanceof Error ? error.message : String(error)
}
