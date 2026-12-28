import { render, screen, within } from '@testing-library/svelte'
import { describe, expect, it } from 'vitest'

import { artFor } from '../lib/art'
import { catalog } from '../lib/fixtures'
import type { ShipCardInfo } from '../lib/types'
import Dice from './Dice.svelte'
import DiePip from './DiePip.svelte'
import PointsBar from './PointsBar.svelte'
import ShipCard from './ShipCard.svelte'
import ShipSilhouette from './ShipSilhouette.svelte'

const CARDS = catalog.cards.filter((card) => card.kind === 'ship')
const card = (id: string): ShipCardInfo => {
  const found = CARDS.find((c) => c.id === id)
  if (!found) throw new Error(`the catalog fixture has no ${id}`)
  return found
}
const VICTORY = card('victory-ii-class-star-destroyer')
const CORVETTE = card('cr90-corvette-a')

const stat = (name: string) => screen.getByText(name, { selector: 'dt' }).nextElementSibling?.textContent?.trim()
const zone = (name: string) => within(screen.getByRole('group', { name: `${name} hull zone` }))
const squash = (text: string | null) => (text ?? '').replace(/\s+/g, ' ').trim()

describe('ShipCard', () => {
  it('test_ship_card_shows_victory_ii_stats', () => {
    render(ShipCard, { card: VICTORY })
    expect(screen.getByRole('heading', { name: VICTORY.name })).toBeTruthy()
    expect(stat('Hull')).toBe('8')
    const shields = ['Front', 'Left', 'Right', 'Rear'].map((name) => squash(zone(name).getByText(/Shields/).parentElement!.textContent))
    expect(shields).toEqual(['Shields 3', 'Shields 3', 'Shields 3', 'Shields 1'])
    expect(zone('Front').getByText('3 red')).toBeTruthy()
    expect(zone('Front').getByText('3 blue')).toBeTruthy()
    expect(zone('Front').queryByText(/black/)).toBeNull()
  })

  it.each(CARDS)('shows what the catalog says about $name and nothing of its own', (shown) => {
    render(ShipCard, { card: shown })
    expect(stat('Hull')).toBe(String(shown.hull))
    expect(stat('Command')).toBe(String(shown.command))
    expect(stat('Squadron')).toBe(String(shown.squadron))
    expect(stat('Engineering')).toBe(String(shown.engineering))
    expect(stat('Top speed')).toBe(String(Math.max(...Object.keys(shown.speed_chart).map(Number))))
    expect(screen.getByText(new RegExp(`${shown.points} points`))).toBeTruthy()
    expect(screen.getByText(new RegExp(shown.faction))).toBeTruthy()
    for (const [name, shields] of Object.entries(shown.shields)) {
      const group = within(screen.getByRole('group', { name: new RegExp(`^${name} hull zone$`, 'i') }))
      expect(squash(group.getByText(/Shields/).parentElement!.textContent)).toBe(`Shields ${shields}`)
      shown.battery[name].forEach((count, index) => {
        const words = `${count} ${shown.dice_colors[index]}`
        if (count) expect(group.getByText(words)).toBeTruthy()
        else expect(group.queryByText(new RegExp(shown.dice_colors[index]))).toBeNull()
      })
    }
    const tokens = within(screen.getByRole('list', { name: 'Defense tokens' })).getAllByRole('listitem')
    expect(tokens.map((item) => squash(item.textContent).toLowerCase())).toEqual(shown.defense_tokens)
    const rows = within(screen.getByRole('table', { name: /Navigation chart/ })).getAllByRole('row').slice(1)
    expect(rows.map((row) => within(row).getAllByRole('cell').map((cell) => squash(cell.textContent)).filter(Boolean))).toEqual(
      Object.keys(shown.speed_chart)
        .sort((a, b) => Number(a) - Number(b))
        .map((speed) => shown.speed_chart[speed].map(String)),
    )
  })

  it.each(CARDS)('every die group of $name says its count and colour in words', (shown) => {
    const { container } = render(ShipCard, { card: shown })
    const groups = [...container.querySelectorAll('[data-die]')]
    const expected = [...Object.values(shown.battery), shown.anti_squadron].flat().filter((count) => count > 0).length
    expect(groups.length).toBe(expected)
    for (const group of groups) {
      const colour = group.getAttribute('data-die')!
      expect(shown.dice_colors).toContain(colour)
      const read = group.cloneNode(true) as Element // what a screen reader is given
      read.querySelectorAll('[aria-hidden="true"]').forEach((hidden) => hidden.remove())
      const words = squash(read.textContent)
      expect(words).toMatch(new RegExp(`^\\d+ ${colour}$`))
      expect(group.querySelectorAll('[aria-hidden="true"] .pip').length).toBe(Number(words.split(' ')[0]))
    }
  })

  it('calls the side what it is told to', () => {
    render(ShipCard, { card: VICTORY, side: 'The Northern Fleet' })
    expect(screen.getByText(/The Northern Fleet/)).toBeTruthy()
    expect(screen.queryByText(new RegExp(VICTORY.faction))).toBeNull()
  })

  it('names every die colour of the catalog in its legend', () => {
    render(ShipCard, { card: VICTORY })
    const legend = within(screen.getByRole('list', { name: 'Dice' }))
    for (const colour of VICTORY.dice_colors) expect(legend.getByText(new RegExp(`^${colour} die$`, 'i'))).toBeTruthy()
  })

  it('two cards on one page do not share an id', () => {
    render(ShipCard, { card: VICTORY })
    render(ShipCard, { card: CORVETTE })
    render(ShipCard, { card: CORVETTE })
    const ids = [...document.querySelectorAll('[id]')].map((element) => element.id)
    expect(ids.length).toBeGreaterThan(0)
    expect(new Set(ids).size).toBe(ids.length)
    for (const list of screen.getAllByRole('list', { name: 'Defense tokens' })) expect(list).toBeTruthy()
    for (const table of screen.getAllByRole('table', { name: 'Navigation chart' })) {
      const note = document.getElementById(table.getAttribute('aria-describedby')!)
      expect(note?.textContent).toMatch(/clicks/)
    }
  })

  it('a hull zone the page has no place for goes in a row of its own below the others', () => {
    const odd: ShipCardInfo = {
      ...VICTORY,
      shields: { ...VICTORY.shields, dorsal: 2, keel: 1 },
      battery: { ...VICTORY.battery, dorsal: [1, 0, 0], keel: [0, 1, 0] },
    }
    const { container } = render(ShipCard, { card: odd })
    const others = container.querySelector<HTMLElement>('.others')!
    expect(within(others).getAllByRole('group').map((group) => group.getAttribute('aria-label'))).toEqual([
      'Dorsal hull zone',
      'Keel hull zone',
    ])
    expect(others.contains(screen.getByRole('group', { name: 'Front hull zone' }))).toBe(false)
    expect(squash(zone('Dorsal').getByText(/Shields/).parentElement!.textContent)).toBe('Shields 2')
  })

  it('has no row of other zones for a card with the four usual ones', () => {
    const { container } = render(ShipCard, { card: VICTORY })
    expect(container.querySelector('.others')).toBeNull()
  })
})

describe('Dice', () => {
  it('shows two groups whose colours have the same name', () => {
    const { container } = render(Dice, { counts: [1, 2], colors: ['red', 'red'] })
    expect(container.querySelectorAll('[data-die]').length).toBe(2)
  })

  it('marks a colour the page does not know and still names it', () => {
    const { container } = render(Dice, { counts: [2, 1], colors: ['purple', 'black'] })
    expect(screen.getByText('2 purple')).toBeTruthy()
    expect(container.querySelectorAll('.pip.unknown').length).toBe(2)
    expect(container.querySelectorAll('.pip:not(.unknown)').length).toBe(1)
  })

  it.each(['red', 'blue', 'black'])('knows the %s die', (color) => {
    const { container } = render(DiePip, { color })
    expect(container.querySelector('.pip.unknown')).toBeNull()
    expect(container.querySelector(`.pip[data-color="${color}"]`)).toBeTruthy()
  })
})

describe('ShipSilhouette', () => {
  it('takes its colour from its side, and the interface\'s colour for a side the page does not know', () => {
    const tone = (shown: ShipCardInfo) =>
      render(ShipSilhouette, { card: shown }).container.querySelector<HTMLElement>('.silhouette')!.style.getPropertyValue('--tone')
    expect(tone(VICTORY)).toBe('var(--color-empire)')
    expect(tone(CORVETTE)).toBe('var(--color-rebels)')
    expect(tone({ ...CORVETTE, faction: 'Hutt Cartel' })).toBe('var(--color-accent)')
  })

  it('draws the ship on a base of the catalog\'s size', () => {
    const { container } = render(ShipSilhouette, { card: VICTORY })
    const drawn = container.querySelector<HTMLElement>('.silhouette')!
    expect(drawn.style.getPropertyValue('--base-width')).toBe(String(VICTORY.base_mm[0]))
    expect(drawn.style.getPropertyValue('--base-length')).toBe(String(VICTORY.base_mm[1]))
    expect(container.querySelector('.hull')).toBeTruthy()
    expect(container.querySelector('.base')).toBeTruthy()
  })

  it('a larger base is drawn larger by the same scale', () => {
    const width = (shown: ShipCardInfo) =>
      Number(render(ShipSilhouette, { card: shown }).container.querySelector<HTMLElement>('.silhouette')!.style.getPropertyValue('--base-width'))
    expect(VICTORY.base_mm[0]).toBeGreaterThan(CORVETTE.base_mm[0])
    expect(width(VICTORY) / width(CORVETTE)).toBe(VICTORY.base_mm[0] / CORVETTE.base_mm[0])
  })

  it('every card of the catalog has art', () => {
    for (const shown of CARDS) expect(artFor(shown), shown.id).not.toBeNull()
  })

  it('test_missing_art_falls_back', () => {
    const unknown: ShipCardInfo = { ...CORVETTE, id: 'a-hull-nobody-drew', art: 'a-hull-nobody-drew', name: 'Mystery Freighter' }
    expect(artFor(unknown)).toBeNull()
    const { container } = render(ShipSilhouette, { card: unknown })
    expect(container.querySelector('.hull')).toBeNull()
    expect(container.querySelector('.base')).toBeTruthy()
    expect(screen.getByText('Mystery Freighter')).toBeTruthy()
    expect(container.querySelector('svg text')).toBeNull()
  })
})

describe('PointsBar', () => {
  it('says how many points are left within the limit', () => {
    const { container } = render(PointsBar, { points: 30, limit: 100 })
    expect(squash(screen.getByText('of').parentElement!.textContent)).toBe('30 of 100')
    expect(screen.getByText('70 points left')).toBeTruthy()
    expect(container.querySelector('.over')).toBeNull()
    expect(screen.getByRole('meter', { name: 'Fleet points' }).getAttribute('aria-valuenow')).toBe('30')
  })

  it('test_points_bar_over_limit_state', () => {
    const { container } = render(PointsBar, { points: 112, limit: 100 })
    expect(container.querySelector('.over')).toBeTruthy()
    expect(screen.getByText('12 points over the limit')).toBeTruthy()
    expect(screen.getByRole('meter', { name: 'Fleet points' }).getAttribute('aria-valuetext')).toMatch(/12 points over the limit/)
  })

  it('a full fleet is not over', () => {
    const { container } = render(PointsBar, { points: 100, limit: 100 })
    expect(container.querySelector('.over')).toBeNull()
    expect(screen.getByText('0 points left')).toBeTruthy()
  })
})
