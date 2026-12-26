import { fireEvent, render, screen } from '@testing-library/svelte'
import { describe, expect, it, vi } from 'vitest'

import { gameDecision } from '../lib/fixtures'
import type { TablePlayer } from '../lib/table'
import ShipTabs from './ShipTabs.svelte'

const SHIPS = gameDecision.view.scene.ships // Ada: 0, 1; Grace: 2, 3, 4
const PLAYERS: TablePlayer[] = [{ name: 'You', tone: 'empire' }, { name: 'Grace', tone: 'rebels' }]
const tabs = () => screen.getAllByRole('tab')
const uids = () => tabs().map((one) => Number(one.dataset.uid))

function shown(ships = SHIPS, over: Record<string, unknown> = {}) {
  const onselect = vi.fn()
  render(ShipTabs, {
    ships, players: PLAYERS, selected: ships[0].uid, onselect, panelId: 'panel', tabId: (uid: number) => `tab-${uid}`, you: 0, ...over,
  })
  return onselect
}

describe('ShipTabs', () => {
  it('the arrow keys go by the tabs as they are on the page, also when the ships came in another order', async () => {
    // Fleets interleaved: the page still shows fleet by fleet (0, 1, then 2, 3, 4).
    const mixed = [SHIPS[0], SHIPS[2], SHIPS[1], SHIPS[3], SHIPS[4]]
    const onselect = shown(mixed)
    expect(uids()).toEqual([0, 1, 2, 3, 4])
    tabs()[0].focus()
    await fireEvent.keyDown(tabs()[0], { key: 'ArrowRight' })
    // The next tab on the page is ship 1, not the next ship of the list (ship 2).
    expect(onselect).toHaveBeenLastCalledWith(1)
    expect(document.activeElement).toBe(tabs()[1])
    await fireEvent.keyDown(tabs()[1], { key: 'ArrowRight' })
    expect(onselect).toHaveBeenLastCalledWith(2)
    await fireEvent.keyDown(tabs()[0], { key: 'ArrowLeft' })
    expect(onselect).toHaveBeenLastCalledWith(4)
    await fireEvent.keyDown(tabs()[3], { key: 'Home' })
    expect(onselect).toHaveBeenLastCalledWith(0)
    await fireEvent.keyDown(tabs()[1], { key: 'End' })
    expect(onselect).toHaveBeenLastCalledWith(4)
    expect(document.activeElement).toBe(tabs()[4])
  })

  it('is one stop for the Tab key: the chosen ship\'s tab, or the first on the page when none is chosen', () => {
    shown([SHIPS[2], SHIPS[0], SHIPS[1]], { selected: null, you: 1 })
    expect(tabs().map((one) => one.tabIndex)).toEqual([0, -1, -1])
    expect(uids()[0]).toBe(2)
  })

  it('captions each fleet and writes a ship\'s number apart from its name', () => {
    shown([{ ...SHIPS[0], class_title: SHIPS[0].name }, ...SHIPS.slice(1)], { players: [PLAYERS[0], { name: 'Beginner bot (neutral)', tone: 'rebels' }] })
    expect(document.body.textContent).toContain('Your ships')
    expect(document.body.textContent).toContain('Ships of Beginner bot (neutral)')
    expect(tabs()[1].querySelector('.number')!.textContent!.trim()).toBe('2')
    expect(tabs()[0].querySelector('.number')).toBeNull()
  })
  it('writes a named ship\'s name, as text and with no number, whatever is in it', () => {
    const called = (given_name: string) => ({ ...SHIPS[1], given_name, title: given_name })
    for (const name of ['Tantive IV', SHIPS[1].class_title, '<b>x</b> 🚀']) {
      shown([SHIPS[0], called(name)])
      const [, tab] = tabs()
      expect(tab.querySelector('.name')!.textContent).toBe(name)
      expect(tab.querySelector('.number')).toBeNull()
      expect(tab.querySelector('b')).toBeNull()
      document.body.innerHTML = ''
    }
  })
})
