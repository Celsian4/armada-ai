import { readFileSync } from 'node:fs'
import { dirname, join } from 'node:path'
import { fileURLToPath } from 'node:url'

import { describe, expect, it } from 'vitest'

import { MOTION_TOKENS } from './config'

const theme = readFileSync(join(dirname(fileURLToPath(import.meta.url)), 'theme.css'), 'utf8')

const MIN_TEXT_CONTRAST = 4.5 // WCAG AA for normal text
const MIN_EDGE_CONTRAST = 3 // WCAG AA for the parts of a control that must be seen (non-text contrast)
const [normal, reduced] = theme.split('@media (prefers-reduced-motion: reduce)')

function token(name: string, css = normal): string {
  const found = new RegExp(`${name}:\\s*([^;]+);`).exec(css)
  if (!found) throw new Error(`theme.css has no ${name}`)
  return found[1].trim()
}

function luminance(hex: string): number {
  const [r, g, b] = [1, 3, 5]
    .map((i) => parseInt(hex.slice(i, i + 2), 16) / 255)
    .map((v) => (v <= 0.03928 ? v / 12.92 : ((v + 0.055) / 1.055) ** 2.4))
  return 0.2126 * r + 0.7152 * g + 0.0722 * b
}

/** A colour token's value, followed through any `var(--other-token)` it is defined as. */
function colour(name: string): string {
  const value = token(name)
  const other = /^var\((--[\w-]+)\)$/.exec(value)
  return other ? colour(other[1]) : value
}

function contrast(a: string, b: string): number {
  const [hi, lo] = [luminance(colour(a)), luminance(colour(b))].sort((x, y) => y - x)
  return (hi + 0.05) / (lo + 0.05)
}

const SURFACES = ['--color-ground', '--color-panel', '--color-panel-raised']
const TEXT_COLOURS = [
  '--color-text',
  '--color-text-muted',
  '--color-accent',
  '--color-accent-bright',
  '--color-empire',
  '--color-rebels',
  '--color-republic',
  '--color-separatists',
  '--color-maneuver',
  '--color-alert',
]

describe('theme', () => {
  it.each(TEXT_COLOURS.flatMap((text) => SURFACES.map((surface) => [text, surface])))(
    '%s is readable on %s',
    (text, surface) => {
      expect(contrast(text, surface)).toBeGreaterThanOrEqual(MIN_TEXT_CONTRAST)
    },
  )

  it('names written straight on the table are readable on it and on an obstacle', () => {
    for (const surface of ['--color-table', '--color-obstacle']) {
      expect(contrast('--color-text-muted', surface)).toBeGreaterThanOrEqual(MIN_TEXT_CONTRAST)
    }
  })

  it('what is written on a chosen tab, switch or command (the dial\'s own surface) is readable on it', () => {
    for (const text of ['--color-text', '--color-accent']) {
      expect(contrast(text, '--color-dial'), text).toBeGreaterThanOrEqual(MIN_TEXT_CONTRAST)
    }
    // The chosen ship's outline shows on the table and on a base of either side.
    expect(contrast('--color-table-select', '--color-table')).toBeGreaterThanOrEqual(MIN_EDGE_CONTRAST)
    // It is the text colour by reference, not a second copy of its value.
    expect(token('--color-table-select')).toBe('var(--color-text)')
    // What an option or the attack points at shows on the table too.
    expect(contrast('--color-table-target', '--color-table')).toBeGreaterThanOrEqual(MIN_EDGE_CONTRAST)
  })

  it('text on accent controls is readable', () => {
    expect(contrast('--color-on-accent', '--color-accent')).toBeGreaterThanOrEqual(MIN_TEXT_CONTRAST)
    expect(contrast('--color-on-accent', '--color-accent-bright')).toBeGreaterThanOrEqual(MIN_TEXT_CONTRAST)
  })

  it('edges that must be seen stand out from every surface', () => {
    for (const surface of SURFACES) expect(contrast('--color-line-strong', surface)).toBeGreaterThanOrEqual(MIN_EDGE_CONTRAST)
  })

  it('each die shows on every surface: red and blue by their fill, black by its pale edge', () => {
    for (const surface of SURFACES) {
      for (const die of ['--color-die-red', '--color-die-blue', '--color-die-black-edge']) {
        expect(contrast(die, surface), `${die} on ${surface}`).toBeGreaterThanOrEqual(MIN_EDGE_CONTRAST)
      }
      // The black die's fill is darker than whatever it lies on.
      expect(luminance(token('--color-die-black'))).toBeLessThan(luminance(token(surface)))
    }
    expect(contrast('--color-die-black-edge', '--color-die-black')).toBeGreaterThanOrEqual(MIN_EDGE_CONTRAST)
  })

  it('the icons on a die\'s face show on every die colour', () => {
    for (const die of ['--color-die-red', '--color-die-blue', '--color-die-black'])
      expect(contrast('--color-text', die), `icons on ${die}`).toBeGreaterThanOrEqual(MIN_EDGE_CONTRAST)
  })

  it('the maneuver colour shows on the table, and a defense token\'s icon on its disc', () => {
    expect(contrast('--color-maneuver', '--color-table')).toBeGreaterThanOrEqual(MIN_EDGE_CONTRAST)
    expect(contrast('--color-text', '--color-dial')).toBeGreaterThanOrEqual(MIN_TEXT_CONTRAST) // a token's icon
  })

  it('reduced motion zeroes every duration token', () => {
    const durations = Object.values(MOTION_TOKENS).filter((name) => name.includes('duration'))
    expect(durations.length).toBeGreaterThan(0)
    for (const name of durations) {
      expect(parseFloat(token(name))).toBeGreaterThan(0)
      expect(parseFloat(token(name, reduced))).toBe(0)
    }
  })

  it('every motion token the config names exists', () => {
    for (const name of Object.values(MOTION_TOKENS)) expect(token(name)).not.toBe('')
  })
})
