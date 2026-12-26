import { cleanup, fireEvent, render, screen } from '@testing-library/svelte'
import { afterEach, describe, expect, it } from 'vitest'

import { TEXT } from '../config'
import type { DamageCardInfo } from '../lib/types'
import DamageCard from './DamageCard.svelte'

const CARD: DamageCardInfo = { title: 'Loose Rivets', text: 'Your ship rattles.', switch: 'damage_effects', works: true }
const show = (card: DamageCardInfo | null = CARD, on = true) => render(DamageCard, { name: 'Loose rivets', card, on })
const chip = () => screen.getByRole('button', { name: 'Loose rivets' })
const popup = () => screen.queryByRole('tooltip')
const words = () => popup()!.textContent!.replace(/\s+/g, ' ').trim()

afterEach(cleanup)

describe('a face-up damage card', () => {
  it.each([
    ['hovering', () => fireEvent.mouseEnter(chip().closest('li')!)],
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
    ['the pointer leaves', () => fireEvent.mouseLeave(chip().closest('li')!)],
    ['focus leaves', () => fireEvent.blur(chip())],
    ['the page is tapped elsewhere', () => fireEvent.pointerDown(document.body)],
  ])('closes when %s', async (_, act) => {
    show()
    await fireEvent.click(chip())
    await act()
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

  it('is a plain chip while the catalog has not said what it is', () => {
    show(null)
    expect(screen.getByRole('listitem').textContent!.trim()).toBe('Loose rivets')
    expect(screen.queryByRole('button')).toBeNull()
  })
})
