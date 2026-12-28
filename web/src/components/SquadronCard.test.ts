import { render, screen, within } from '@testing-library/svelte'
import { describe, expect, it } from 'vitest'

import { TEXT } from '../config'
import { catalog as CATALOG } from '../lib/fixtures'
import type { SquadronCardInfo } from '../lib/types'
import SquadronCard from './SquadronCard.svelte'

const SQUADRONS = CATALOG.cards.filter((card) => card.kind === 'squadron')
const card = (id: string): SquadronCardInfo => {
  const found = SQUADRONS.find((one) => one.id === id)
  if (!found) throw new Error(`the catalog has no ${id}`)
  return found
}
const said = (element: Element | null | undefined) => element?.textContent?.replace(/\s+/g, ' ').trim()
/** The value beside a name of the card's figures. */
const stat = (name: string) => said(screen.getByText(name, { selector: 'dt' }).nextElementSibling)

describe('SquadronCard', () => {
  it('shows the catalog\'s numbers: speed, hull, points and both sets of dice', () => {
    const shown = card('tie-fighter-squadron')
    render(SquadronCard, { card: shown, side: 'Northern Fleet' })
    expect(said(screen.getByRole('heading', { level: 2 }))).toBe(shown.name)
    expect(screen.getByText(new RegExp(`Squadron · ${shown.points} points · Northern Fleet`))).toBeTruthy()
    expect(stat('Speed')).toBe(String(shown.speed))
    expect(stat('Hull')).toBe(String(shown.hull))
    expect(stat('Against squadrons')).toBe('3 blue')
    expect(stat('Against ships')).toBe('1 blue')
  })

  it('says the type of a squadron with a name of its own, and not twice of another', () => {
    const under = () => said(screen.getByRole('heading', { level: 2 }).nextElementSibling)
    const { unmount } = render(SquadronCard, { card: card('corran-horn'), cards: CATALOG.cards })
    expect(under()).toMatch(/^E-wing · Unique squadron · /)
    unmount()
    render(SquadronCard, { card: card('e-wing-squadron'), cards: CATALOG.cards })
    expect(under()).toMatch(/^Squadron · /)
  })

  it.each(SQUADRONS.map((one) => [one.id, one] as const))('gives every keyword of %s with its number and its help', (_id, shown) => {
    render(SquadronCard, { card: shown })
    const list = screen.getByRole('list', { name: 'Keywords' })
    const items = within(list).getAllByRole('listitem').map(said)
    expect(items).toEqual(
      shown.keywords.map(({ title, value, help, works }) =>
        [value === null ? title : `${title} ${value}`, help, ...(works ? [] : [TEXT.keywordNotYet])].join(' ')),
    )
  })

  it('says of a keyword that does nothing yet that it has no effect yet', () => {
    render(SquadronCard, { card: card('vcx-100-freighter') })
    const strategic = within(screen.getByRole('list', { name: 'Keywords' })).getAllByRole('listitem').filter((item) => said(item)!.startsWith('Strategic'))
    expect(strategic).toHaveLength(1)
    expect(said(strategic[0])).toMatch(/It has no effect in the game yet\.$/)
    expect(screen.getAllByText(TEXT.keywordNotYet)).toHaveLength(1)
  })

  it('names the defense tokens, each of two alike, and says when there are none', () => {
    render(SquadronCard, { card: card('corran-horn') })
    const tokens = within(screen.getByRole('list', { name: 'Defense tokens' })).getAllByRole('listitem').map(said)
    expect(tokens).toEqual(['Brace', 'Brace'])
    expect(screen.getByText(/Unique squadron/)).toBeTruthy()
  })

  it('says None for a squadron without defense tokens', () => {
    render(SquadronCard, { card: card('x-wing-squadron') })
    expect(said(screen.getByText('Defense tokens').nextElementSibling)).toBe('None')
    expect(screen.queryByText(/Unique/)).toBeNull()
  })

  it('draws the type, and its initials when nobody has drawn it', () => {
    const { container, unmount } = render(SquadronCard, { card: card('x-wing-squadron') })
    expect(container.querySelector('.silhouette .hull')).not.toBeNull()
    unmount()
    const unknown = render(SquadronCard, { card: { ...card('x-wing-squadron'), type: 'made-up' } }).container
    expect(unknown.querySelector('.silhouette .hull')).toBeNull()
    expect(said(unknown.querySelector('.silhouette'))).toBe('MU')
  })
})
