import { render, screen, within } from '@testing-library/svelte'
import { describe, expect, it } from 'vitest'

import { gameAttack, gameAttackDamage, gameDefenseToken, gameSquadronAttack } from '../lib/fixtures'
import type { GameView } from '../lib/types'
import { speakerOf } from '../testing/decisions'
import DiceTray from './DiceTray.svelte'

const trayOf = (view: GameView) => render(DiceTray, { attack: view.scene.attack!, wording: { scene: view.scene, who: speakerOf(view.you) } })
const text = (element: HTMLElement) => element.textContent!.replace(/\s+/g, ' ').trim()
const tray = () => screen.getByRole('region', { name: 'Attack being resolved' })
const dice = () => within(within(tray()).getByRole('list', { name: 'Attack dice' })).getAllByRole('listitem')

describe('DiceTray', () => {
  it('test_dice_tray_counts_by_colour: the pool is counted by colour, in words', () => {
    const attack = gameAttackDamage.view.scene.attack! // red hit, blue crit
    trayOf(gameAttackDamage.view)
    const byColour = new Map<string, number>()
    for (const die of attack.pool) byColour.set(die.color, (byColour.get(die.color) ?? 0) + 1)
    const counts = [...byColour].map(([colour, count]) => `${count} ${colour}`)
    expect(counts).toEqual(['1 red', '1 blue'])
    expect(text(within(tray()).getByTestId('dice-count'))).toBe(`${attack.pool.length} dice: ${counts.join(', ')}`)
  })

  it('counts several dice of one colour together', () => {
    trayOf(gameAttack.view) // three red dice
    expect(text(within(tray()).getByTestId('dice-count'))).toBe('3 dice: 3 red')
  })

  it('shows each die with its colour as a shape and a word, and its face as icons and words', () => {
    const shapes = new Map<string, string | null>()
    for (const [view, faces] of [
      [gameAttack.view, ['Red: hit + hit', 'Red: accuracy', 'Red: blank']],
      [gameAttackDamage.view, ['Red: hit', 'Blue: crit']],
    ] as const) {
      const attack = view.scene.attack!
      const { unmount } = trayOf(view)
      expect(dice().map(text)).toEqual(faces)
      for (const [index, die] of attack.pool.entries()) {
        const shown = dice()[index].querySelector('[data-die]')!
        expect(shown.getAttribute('data-color')).toBe(die.color)
        // One icon per hit, crit and accuracy the face shows, drawn on the die.
        for (const [icon, count] of Object.entries(die.icons)) expect(shown.querySelectorAll(`[data-icon="${icon}"]`)).toHaveLength(count)
        shapes.set(die.color, shown.getAttribute('data-shape'))
      }
      unmount()
    }
    // No two colours share a shape: colour is never the only cue.
    expect([...shapes.keys()]).toEqual(['red', 'blue'])
    expect(new Set(shapes.values()).size).toBe(shapes.size)
  })

  it('names who attacks whom, from which hull zone and at what range', () => {
    trayOf(gameAttack.view)
    const words = text(tray())
    expect(words).toContain("Your Nebulon-B Escort Frigate 3, front hull zone attacks Ada's Victory II-class Star Destroyer 2, front hull zone")
    expect(words).toContain('At long range.')
    expect(words).toContain(`Damage so far ${gameAttack.view.scene.attack!.pool_damage}`)
    expect(within(tray()).queryAllByRole('button')).toHaveLength(0)
  })

  it('says which dice are spent and which tokens are locked', () => {
    trayOf(gameDefenseToken.view)
    expect(dice().map(text)).toContain('Red: accuracy (spent)')
    expect(text(tray())).toContain('Defense tokens locked by accuracy: redirect.')
    expect(text(within(tray()).getByTestId('dice-count'))).toMatch(/1 spent/)
  })

  it('gives the engine\'s total once it is made, and what was spent against it', () => {
    trayOf(gameAttackDamage.view)
    const words = text(tray())
    expect(words).toContain(`Damage ${gameAttackDamage.view.scene.attack!.damage}`)
    expect(words).not.toContain('Damage so far')
    expect(words).toContain('Defense tokens spent: brace, redirect.')
    expect(words).toContain('Critical effect: standard.')
    // This attack goes from one zone to another, so the two cannot be taken for each other.
    expect(words).toMatch(/left hull zone attacks .*front hull zone/)
  })

  it('lists the spent tokens in the order they were spent', () => {
    const view = gameAttackDamage.view
    trayOf({ ...view, scene: { ...view.scene, attack: { ...view.scene.attack!, spent_types: ['redirect', 'brace'] } } })
    expect(text(tray())).toContain('Defense tokens spent: redirect, brace.')
  })

  it('says no dice are left when a defense token cancelled them all', () => {
    const view = gameAttack.view
    const attack = { ...view.scene.attack!, pool: [], pool_damage: 0, spent_types: ['scatter'] }
    render(DiceTray, { attack, wording: { scene: view.scene, who: speakerOf(view.you) } })
    expect(text(tray())).toContain('No dice left.')
    expect(text(tray())).not.toContain('not been rolled')
  })

  it('says a salvo is a salvo, firing back', () => {
    const view = gameAttack.view
    trayOf({ ...view, scene: { ...view.scene, attack: { ...view.scene.attack!, kind: 'salvo' } } })
    expect(text(within(tray()).getByRole('heading'))).toBe('Salvo attack')
    expect(text(tray())).toContain('front hull zone fires back at Ada')
  })
})

describe('an attack with squadrons in it', () => {
  const { view } = gameSquadronAttack
  const as = (attack: Partial<NonNullable<GameView['scene']['attack']>>): GameView => ({
    ...view, scene: { ...view.scene, attack: { ...view.scene.attack!, ...attack } },
  })
  const heading = () => text(screen.getByRole('heading', { level: 2 }))

  it('names the squadrons, and no hull zone or range that they do not have', () => {
    trayOf(view)
    expect(text(tray().querySelector<HTMLElement>('.who')!)).toBe(
      "Ada's Mandalorian Gauntlet Fighter 2 attacks your Corran Horn",
    )
    expect(text(tray())).not.toMatch(/hull zone|range|null/)
  })

  it('names the zone and the range of the ship where one takes part, and the squadron\'s tokens', () => {
    const ship = { attacker: 2, attacking_zone: 'left', kind: 'ship', range: 'medium' }
    trayOf(as({ ...ship, obstructed: true, locked_tokens: [0] }))
    expect(text(tray())).toContain(
      'Your Nebulon-B Escort Frigate 2, left hull zone attacks your Corran Horn At medium range, obstructed.',
    )
    expect(text(tray())).toContain('Defense tokens locked by accuracy: brace.')
  })

  it('says that a squadron strikes back, and that one attacks from farther away', () => {
    const { unmount } = trayOf(as({ kind: 'counter' }))
    expect(heading()).toBe('Counter attack')
    expect(text(tray())).toContain('strikes back at')
    unmount()
    trayOf(as({ kind: 'snipe' }))
    expect(text(tray())).toContain('From farther away (snipe).')
  })
})
