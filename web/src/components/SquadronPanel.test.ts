import { fireEvent, render, screen, within } from '@testing-library/svelte'
import { describe, expect, it, vi } from 'vitest'

import { catalog, gameSquadronAttack } from '../lib/fixtures'
import type { SceneSquadron, SquadronCardInfo } from '../lib/types'
import SquadronPanel from './SquadronPanel.svelte'

const { squadrons } = gameSquadronAttack.view.scene
const by = (uid: number) => squadrons.find((one) => one.uid === uid)!
const cardOf = (one: SceneSquadron) => catalog.cards.find((card) => card.id === one.card_id) as SquadronCardInfo
const words = (element: Element | null) => (element?.textContent ?? '').replace(/\s+/g, ' ').trim()
const row = (name: string | RegExp) => screen.getByRole<HTMLButtonElement>('button', { name })

function show(more: Record<string, unknown> = {}) {
  const onselect = vi.fn()
  render(SquadronPanel, {
    squadrons, players: [{ name: 'Ada', tone: 'empire' }, { name: 'You', tone: 'rebels' }],
    factions: ['Galactic Empire', 'Rebel Alliance'], cards: catalog.cards, you: 1, onselect, ...more,
  })
  return onselect
}

describe('the list of squadrons', () => {
  it('has a row for each, the reader\'s first, those of a type together', () => {
    show()
    const lists = screen.getAllByRole('list')
    expect(screen.getAllByRole('heading', { level: 3 }).map(words)).toEqual(['Your squadrons', "Ada's squadrons"])
    const types = within(lists[1]).getAllByRole('listitem').map((item) => by(Number(item.dataset.squadronRow)).type)
    expect(types).toHaveLength(squadrons.filter((one) => one.owner === 0).length)
    const runs = types.filter((type, at) => type !== types[at - 1])
    expect(runs).toHaveLength(new Set(types).size)
  })

  it('says of each its hull and whether it has activated, is engaged or was destroyed', () => {
    const changed = squadrons.map((one) =>
      one.uid === 7 ? { ...one, hull: 0, activated: false, engaged: [] }
        : one.uid === 8 ? { ...one, hull: 2, max_hull: 5, activated: true, engaged: [4] }
        : one.uid === 9 ? { ...one, hull: 0, destroyed: true } : one)
    show({ squadrons: changed })
    // Still on the table: it may yet strike back.
    expect(words(row(/Corran Horn/))).toMatch(/^Corran Horn E-wing Hull 0 of \d+$/)
    expect(words(row(/X-wing Squadron/))).toBe('X-wing Squadron Hull 2 of 5, Activated, Engaged')
    expect(words(row(/Y-wing Squadron/))).toBe('Y-wing Squadron Destroyed')
  })

  it('chooses the squadron of the row pressed', async () => {
    const onselect = show({ selected: 8 })
    expect(row(/X-wing/).getAttribute('aria-pressed')).toBe('true')
    await fireEvent.click(row(/Corran Horn/))
    expect(onselect).toHaveBeenCalledWith(7)
  })
})

describe('the squadron shown', () => {
  it('is named with its owner, hull, whom it is engaged with and its tokens, and has its card', () => {
    const one = { ...by(7), hull: 2, max_hull: 5, engaged: [4] }
    show({ shown: one, card: cardOf(one), showing: 'Showing the defender: your Corran Horn.' })
    const shown = document.querySelector('[data-panel-squadron]')!
    expect(words(shown)).toContain(
      'Showing the defender: your Corran Horn. Corran Horn E-wing Your squadron Hull 2 of 5',
    )
    expect(words(shown)).toContain('Engaged with Mandalorian Gauntlet Fighter 2.')
    expect(words(shown)).toMatch(/Defense tokens: brace \(\w+\), brace \(\w+\)\./)
    expect(within(shown as HTMLElement).getByRole('article')).toBeTruthy()
  })

  it('can be found on the table, unless it is gone', async () => {
    const onfind = vi.fn()
    show({ shown: by(7), onfind })
    await fireEvent.click(row('Find on table'))
    expect(onfind).toHaveBeenCalledOnce()
  })
})
