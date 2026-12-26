import { fireEvent, render, screen } from '@testing-library/svelte'
import { describe, expect, it, vi } from 'vitest'

import { gameAttack, gameDefenseToken, gameSpeed, gameYaw } from '../lib/fixtures'
import type { GameView, PendingDecision } from '../lib/types'
import { propsFor } from '../testing/decisions'
import DefenseTokens from './DefenseTokens.svelte'
import SpeedDial from './SpeedDial.svelte'
import YawControl from './YawControl.svelte'

const optionsOf = (view: GameView) => (view.scene.pending as PendingDecision).options!
const button = (name: string | RegExp) => screen.getByRole<HTMLButtonElement>('button', { name })
const radio = (name: string | RegExp) => screen.getByRole<HTMLInputElement>('radio', { name })

describe('SpeedDial (change_speed)', () => {
  const VIEW = gameSpeed.view // the real server's: a navigate command lets your Nebulon-B 3 (speed 1) go 0, 1 or 2
  const ship = VIEW.scene.ships.find((one) => one.uid === (VIEW.scene.pending as PendingDecision).ship)!

  it('has a speed on the dial for every option, starting at the ship\'s speed now', () => {
    render(SpeedDial, propsFor(VIEW))
    const offered = optionsOf(VIEW).map((option) => (option.kind === 'speed' ? option.speed : null))
    expect(screen.getAllByRole('radio').map((one) => one.closest('label')!.textContent!.trim())).toEqual(offered.map((speed) => `Speed ${speed}`))
    expect(radio(`Speed ${ship.speed}`).checked).toBe(true)
    expect(button(`Keep speed ${ship.speed}`)).toBeTruthy()
    expect(document.querySelector('[data-needle]')!.getAttribute('data-speed')).toBe(String(ship.speed))
  })

  it('turns with Slower and Faster, within the speeds offered, and answers with that option', async () => {
    const answer = vi.fn()
    render(SpeedDial, propsFor(VIEW, { answer }))
    const slowest = optionsOf(VIEW)[0]
    await fireEvent.click(button('Slower'))
    await fireEvent.click(button('Slower'))
    expect(button('Slower').getAttribute('aria-disabled')).toBe('true')
    expect(document.querySelector('[data-needle]')!.getAttribute('data-speed')).toBe(slowest.kind === 'speed' ? String(slowest.speed) : '')
    await fireEvent.click(button(/^Set speed/))
    expect(answer).toHaveBeenCalledWith(slowest.index)
    await fireEvent.click(radio(/Speed 2/))
    await fireEvent.click(button('Set speed 2'))
    expect(answer).toHaveBeenLastCalledWith(optionsOf(VIEW)[2].index)
  })

  it('answers nothing while busy', async () => {
    const answer = vi.fn()
    render(SpeedDial, propsFor(VIEW, { answer, busy: true }))
    expect(button(/speed/).disabled).toBe(true)
    await fireEvent.click(button(/speed/))
    expect(answer).not.toHaveBeenCalled()
  })
})

describe('YawControl (add_yaw)', () => {
  const VIEW = gameYaw.view // the real server's: a navigate token adds a click at joint 1, or none

  it('offers each joint the engine offers, and no extra click', async () => {
    const answer = vi.fn()
    render(YawControl, propsFor(VIEW, { answer }))
    const options = optionsOf(VIEW)
    expect(screen.getAllByRole('button')).toHaveLength(options.length)
    await fireEvent.click(button('One more click at joint 1'))
    expect(answer).toHaveBeenCalledWith(options[0].index)
    await fireEvent.click(button('No extra click'))
    expect(answer).toHaveBeenLastCalledWith(options[1].index)
  })
})

describe('DefenseTokens (spend_accuracy, spend_defense_token)', () => {
  const tokens = () => screen.getAllByRole('listitem').filter((item) => item.hasAttribute('data-token'))

  it('shows every token of the defender, and offers the ones the engine lets the attacker lock', async () => {
    const answer = vi.fn()
    render(DefenseTokens, propsFor(gameAttack.view, { answer })) // you attack Ada's Victory 2: brace, redirect, redirect
    expect(tokens().map((item) => item.getAttribute('data-token'))).toEqual(['brace', 'redirect', 'redirect'])
    await fireEvent.click(button('Lock the brace token'))
    expect(answer).toHaveBeenCalledWith(0)
    await fireEvent.click(button('Lock the redirect token (2)'))
    expect(answer).toHaveBeenLastCalledWith(2)
    await fireEvent.click(button(/Lock no token/))
    expect(answer).toHaveBeenLastCalledWith(optionsOf(gameAttack.view).at(-1)!.index)
  })

  it('draws an icon, not an initial, for the salvo, scatter and contain tokens', () => {
    const { scene } = gameDefenseToken.view
    const defender = scene.attack!.defender
    const types = ['salvo', 'scatter', 'contain']
    const ships = scene.ships.map((ship) => (ship.uid === defender ? { ...ship, tokens: types.map((type) => [type, 'ready'] as [string, string]) } : ship))
    render(DefenseTokens, propsFor({ ...gameDefenseToken.view, scene: { ...scene, ships } }))
    expect(tokens().map((item) => item.getAttribute('data-token'))).toEqual(types)
    for (const item of tokens()) {
      expect(item.querySelector('path.icon'), item.getAttribute('data-token')!).toBeTruthy()
      expect(item.querySelector('.initial')).toBeNull()
    }
  })

  it('says why a token cannot be spent: locked by an accuracy', () => {
    render(DefenseTokens, propsFor(gameDefenseToken.view)) // you defend: your first redirect is locked, the others are offered
    const [brace, locked, redirect] = tokens()
    expect(locked.textContent).toContain('locked by accuracy')
    expect(locked.querySelector('button')).toBeNull()
    expect([brace, redirect].map((item) => item.querySelector('button')!.getAttribute('aria-label'))).toEqual([
      'Spend the brace token', 'Spend the redirect token',
    ])
    expect(button('Spend no token')).toBeTruthy()
  })

  it('points at the defender\'s hull zone while a token is under the pointer', async () => {
    const highlight = vi.fn()
    render(DefenseTokens, propsFor(gameAttack.view, { highlight }))
    await fireEvent.pointerEnter(button('Lock the brace token'))
    expect(highlight).toHaveBeenLastCalledWith({ ship: 1, zone: 'front' })
    await fireEvent.pointerLeave(button('Lock the brace token'))
    expect(highlight).toHaveBeenLastCalledWith(null)
  })

  it('answers nothing while busy', async () => {
    const answer = vi.fn()
    render(DefenseTokens, propsFor(gameAttack.view, { answer, busy: true }))
    for (const one of screen.getAllByRole<HTMLButtonElement>('button')) {
      expect(one.disabled).toBe(true)
      await fireEvent.click(one)
    }
    expect(answer).not.toHaveBeenCalled()
  })
})
