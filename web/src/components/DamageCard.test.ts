import { cleanup, fireEvent, render, screen } from '@testing-library/svelte'
import { tick } from 'svelte'
import { afterEach, describe, expect, it, vi } from 'vitest'

import { CARD_POPUP, TEXT } from '../config'
import type { DamageCardInfo } from '../lib/types'
import DamageCard from './DamageCard.svelte'

const CARD: DamageCardInfo = {
  title: 'Loose Rivets',
  text: 'Your ship rattles.',
  switch: 'damage_effects',
  works: true,
}
const show = (card: DamageCardInfo | null = CARD, on = true) => render(DamageCard, { name: 'Loose rivets', card, on })
const chip = () => screen.getByRole('button', { name: 'Loose rivets' })
const popup = () => screen.queryByRole('tooltip')
const words = () => popup()!.textContent!.replace(/\s+/g, ' ').trim()
const hover = (on: HTMLElement = chip()) => fireEvent.mouseEnter(on.closest('li')!)
const leave = (on: HTMLElement = chip()) => fireEvent.mouseLeave(on.closest('li')!)

afterEach(() => {
  cleanup()
  vi.restoreAllMocks()
})

describe('a face-up damage card', () => {
  it.each([
    ['hovering', () => hover()],
    ['focusing', () => fireEvent.focus(chip())],
    ['clicking or tapping', () => fireEvent.click(chip())],
  ])('shows its title and text on %s, tied to it as its description', async (_, act) => {
    show()
    expect(popup()).toBeNull()
    expect(chip().hasAttribute('aria-describedby')).toBe(false)
    await act()
    expect(words()).toBe('Loose Rivets Your ship rattles.')
    expect(chip().getAttribute('aria-describedby')).toBe(popup()!.id)
  })

  it('closes on Escape and keeps the focus, and opens again on a tap', async () => {
    show()
    chip().focus()
    await fireEvent.focus(chip())
    await fireEvent.keyDown(chip(), { key: 'Escape' })
    expect(popup()).toBeNull()
    expect(document.activeElement).toBe(chip())
    await fireEvent.click(chip())
    expect(popup()).not.toBeNull()
  })

  it.each([
    ['the pointer leaves', hover, () => leave()],
    ['focus leaves', () => fireEvent.focus(chip()), () => fireEvent.blur(chip())],
    ['the page is tapped elsewhere', () => fireEvent.click(chip()), () => fireEvent.pointerDown(document.body)],
  ])('closes when %s', async (_, act, end) => {
    show()
    await act()
    expect(popup()).not.toBeNull()
    await end()
    expect(popup()).toBeNull()
  })

  it('stays open when its own text is tapped', async () => {
    show()
    await fireEvent.click(chip())
    await fireEvent.pointerDown(popup()!)
    expect(popup()).not.toBeNull()
  })

  it('says when damage card effects are switched off for this game', async () => {
    show(CARD, false)
    await fireEvent.click(chip())
    expect(words()).toBe(`Loose Rivets Your ship rattles. ${TEXT.damageEffectsOff}`)
    expect(TEXT.damageEffectsOff).toBe('Damage card effects are switched off in this game.')
  })

  it('says when the card is about squadrons, whatever the switch', async () => {
    show({ ...CARD, switch: null, works: false }, false)
    await fireEvent.click(chip())
    expect(words()).toBe(`Loose Rivets Your ship rattles. ${TEXT.cardNotYet}`)
    expect(TEXT.cardNotYet).toBe('This card is about squadrons, which are not in the game yet.')
  })

  it('has nothing to say about a switch that does not take its effect', async () => {
    show({ ...CARD, switch: null }, false)
    await fireEvent.click(chip())
    expect(words()).toBe('Loose Rivets Your ship rattles.')
  })

  it('opens two copies of one card separately', async () => {
    show()
    show()
    const [first, second] = screen.getAllByRole('button', { name: 'Loose rivets' })
    await fireEvent.click(second)
    expect(screen.getAllByRole('tooltip')).toHaveLength(1)
    expect(second.getAttribute('aria-describedby')).toBe(popup()!.id)
    expect(first.hasAttribute('aria-describedby')).toBe(false)
  })

  it('stays open when the pointer passes over it and away while it has the focus', async () => {
    show()
    await fireEvent.focus(chip())
    await hover()
    await leave()
    expect(popup()).not.toBeNull()
    await fireEvent.blur(chip())
    expect(popup()).toBeNull()
  })

  it('scrolls with the arrow keys on its chip where the window is too low for it, and only there', async () => {
    show()
    await fireEvent.focus(chip())
    expect(await fireEvent.keyDown(chip(), { key: 'ArrowDown' })).toBe(true) // all of it shows: the page's own key
    vi.spyOn(popup()!, 'scrollHeight', 'get').mockReturnValue(200)
    vi.spyOn(popup()!, 'clientHeight', 'get').mockReturnValue(100)
    expect(await fireEvent.keyDown(chip(), { key: 'ArrowDown' })).toBe(false)
    expect(popup()!.scrollTop).toBe(CARD_POPUP.scrollPx)
    await fireEvent.keyDown(chip(), { key: 'ArrowUp' })
    expect(popup()!.scrollTop).toBe(0)
  })

  it('is the only one open: the last card pointed at or focused, then the focused one again', async () => {
    show()
    show()
    const [first, second] = screen.getAllByRole('button', { name: 'Loose rivets' })
    const described = () => [first, second].map((one) => one.hasAttribute('aria-describedby'))
    await fireEvent.focus(first)
    await hover(second)
    expect(described()).toEqual([false, true])
    expect(screen.getAllByRole('tooltip')).toHaveLength(1)
    await leave(second)
    expect(described()).toEqual([true, false])
    await hover(second)
    await fireEvent.blur(first)
    await fireEvent.focus(first)
    expect(described()).toEqual([true, false])
    await hover(second)
    await fireEvent.keyDown(first, { key: 'Escape' }) // closes what is open, and uncovers no other
    expect(described()).toEqual([false, false])
  })

  it('leaves the focused card to show when the one under the pointer goes', async () => {
    show()
    const gone = show()
    const [first, second] = screen.getAllByRole('button', { name: 'Loose rivets' })
    await fireEvent.focus(first)
    await hover(second)
    gone.unmount()
    await tick()
    expect(first.hasAttribute('aria-describedby')).toBe(true)
  })

  it('is a plain chip while the catalog has not said what it is', () => {
    show(null)
    expect(screen.getByRole('listitem').textContent!.trim()).toBe('Loose rivets')
    expect(screen.queryByRole('button')).toBeNull()
  })
})

describe('where the text is placed', () => {
  const EDGE = CARD_POPUP.edgePx
  const CHIP = { width: 100, height: 32 }
  /** Where the chip is; a test may move it while the text is open. */
  let at = { left: 0, top: 0 }

  /** A window, a chip and a text of these sizes; the text is as high as its `max-height` lets it be. */
  function lay(view: [number, number], chipAt: [number, number], text: [number, number]): void {
    at = { left: chipAt[0], top: chipAt[1] }
    vi.spyOn(document.documentElement, 'clientWidth', 'get').mockReturnValue(view[0])
    vi.spyOn(document.documentElement, 'clientHeight', 'get').mockReturnValue(view[1])
    vi.spyOn(Element.prototype, 'getBoundingClientRect').mockImplementation(
      () => new DOMRect(at.left, at.top, CHIP.width, CHIP.height),
    )
    vi.spyOn(HTMLElement.prototype, 'offsetWidth', 'get').mockReturnValue(text[0])
    vi.spyOn(HTMLElement.prototype, 'offsetHeight', 'get').mockImplementation(function (this: HTMLElement) {
      return Math.min(text[1], parseFloat(this.style.maxHeight) || Infinity)
    })
  }
  const placed = () => [parseFloat(popup()!.style.left), parseFloat(popup()!.style.top)]

  it.each<[string, [number, number], [number, number], [number, number], [number, number]]>([
    ['under the chip', [1280, 800], [300, 200], [288, 180], [300, 232]],
    ['above it with no room below', [1280, 800], [300, 700], [288, 180], [300, 520]],
    ['no further right than the edge', [375, 667], [250, 200], [288, 180], [375 - EDGE - 288, 232]],
    ['to its right with no room below or above', [667, 375], [100, 180], [288, 195], [200, 375 - EDGE - 195]],
    ['to its left with no room on the right', [667, 375], [500, 180], [288, 195], [212, 375 - EDGE - 195]],
    ['over it with no room on any side', [320, 300], [100, 130], [288, 200], [320 - EDGE - 288, 300 - EDGE - 200]],
    ['as high as a very short window', [667, 150], [100, 60], [288, 185], [200, EDGE]],
    ['at the edge when the chip has scrolled out above', [1280, 800], [300, -90], [288, 180], [300, EDGE]],
  ])('%s', async (_, view, chipAt, text, expected) => {
    lay(view, chipAt, text)
    show()
    await fireEvent.click(chip())
    expect(placed()).toEqual(expected)
    const [left, top] = placed()
    expect(Math.min(left, top)).toBeGreaterThanOrEqual(EDGE)
    expect(left + popup()!.offsetWidth).toBeLessThanOrEqual(view[0] - EDGE)
    expect(top + popup()!.offsetHeight).toBeLessThanOrEqual(view[1] - EDGE)
  })

  it('follows the chip when the page round it changes, and stops when it is closed', async () => {
    lay([1280, 800], [300, 200], [288, 180])
    show()
    await fireEvent.click(chip())
    at = { left: 340, top: 260 } // no scroll and no resize: something above it grew
    await vi.waitFor(() => expect(placed()).toEqual([340, 292]))
    await fireEvent.keyDown(chip(), { key: 'Escape' })
    const measured = vi.mocked(Element.prototype.getBoundingClientRect).mock.calls.length
    await new Promise((done) => requestAnimationFrame(() => requestAnimationFrame(done)))
    expect(vi.mocked(Element.prototype.getBoundingClientRect).mock.calls).toHaveLength(measured)
  })
})
