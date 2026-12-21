import { fireEvent, render, screen } from '@testing-library/svelte'
import { describe, expect, it, vi } from 'vitest'

import { commandLabel } from '../lib/commands'
import { gameCourse, gameDecision } from '../lib/fixtures'
import type { DecisionOption } from '../lib/types'
import { propsFor, withDecision } from '../testing/decisions'
import CommandDial from './CommandDial.svelte'

const VIEW = gameDecision.view // the real server's: your own set_dial decision, four commands
const PENDING = VIEW.scene.pending
const OPTIONS = PENDING?.type === 'decision' ? PENDING.options! : []
const STEP = 360 / OPTIONS.length

const disc = () => document.querySelector<SVGElement>('[data-dial-disc]')!
/** The disc's turn in degrees, within one whole turn. */
const turned = () => (((parseFloat(disc().style.getPropertyValue('--turn')) % 360) + 360) % 360)
const face = (index: number) => (((-index * STEP) % 360) + 360) % 360
const radio = (name: string) => screen.getByRole<HTMLInputElement>('radio', { name })
const button = (name: string | RegExp) => screen.getByRole<HTMLButtonElement>('button', { name })

describe('CommandDial', () => {
  it('has one face per option of the decision, in the server\'s order', () => {
    render(CommandDial, propsFor(VIEW))
    expect(OPTIONS).toHaveLength(4)
    expect(screen.getAllByRole('radio').map((input) => input.closest('label')!.textContent!.trim())).toEqual(
      OPTIONS.map((option) => commandLabel(option.label)),
    )
    expect(document.querySelectorAll('[data-dial-face]')).toHaveLength(OPTIONS.length)
  })

  it('test_dial_turns_to_choice: the disc turns to bring the chosen face to the window', async () => {
    render(CommandDial, propsFor(VIEW))
    for (const [position, option] of [...OPTIONS.entries()].reverse()) {
      await fireEvent.click(radio(commandLabel(option.label)))
      expect(disc().dataset.face).toBe(String(position))
      expect(turned()).toBeCloseTo(face(position))
    }
  })

  it('turns one face at a time with the turn buttons, round and round', async () => {
    render(CommandDial, propsFor(VIEW))
    const start = Number(disc().dataset.face)
    await fireEvent.click(button('Turn dial to the next command'))
    expect(disc().dataset.face).toBe(String((start + 1) % OPTIONS.length))
    expect(radio(commandLabel(OPTIONS[(start + 1) % OPTIONS.length].label)).checked).toBe(true)
    await fireEvent.click(button('Turn dial to the previous command'))
    await fireEvent.click(button('Turn dial to the previous command'))
    expect(disc().dataset.face).toBe(String((start - 1 + OPTIONS.length) % OPTIONS.length))
    expect(turned()).toBeCloseTo(face((start - 1 + OPTIONS.length) % OPTIONS.length))
  })

  it('test_lock_sends_option_index: "Lock in dial" answers with the chosen option\'s index', async () => {
    // The server's indexes need not be the positions: these are not.
    const options: DecisionOption[] = OPTIONS.map((option, position) => ({ ...option, index: 10 + position * 3 }))
    const view = withDecision(VIEW, { kind: 'set_dial', ship: 2, context: [['ship', 2]], options })
    const answer = vi.fn()
    render(CommandDial, propsFor(view, { answer }))
    await fireEvent.click(radio('Repair'))
    await fireEvent.click(button('Lock in dial'))
    expect(answer).toHaveBeenCalledExactlyOnceWith(options.find((option) => option.label === 'repair')!.index)
  })

  it('cannot lock while an answer is on its way', () => {
    render(CommandDial, propsFor(VIEW, { busy: true }))
    expect(button('Lock in dial').disabled).toBe(true)
  })

  it('says which ship the dial is for and shows its stack with the new dial at the bottom', async () => {
    // The real view of a later moment: ship 3 has two dials set (concentrate fire on top, then repair).
    const view = withDecision(gameCourse.view, { kind: 'set_dial', ship: 3, context: [['ship', 3]], options: OPTIONS })
    render(CommandDial, propsFor(view))
    expect(screen.queryAllByText(/For Nebulon-B Escort Frigate 2: dial 3 of/)).toHaveLength(0) // no catalog: no count
    expect(screen.getByText(/For Nebulon-B Escort Frigate 2\./)).toBeTruthy()
    await fireEvent.click(radio('Squadron'))
    const stack = [...document.querySelectorAll('[data-dial]')].map((dial) => dial.textContent!.replace(/\s+/g, ' ').trim())
    expect(stack).toEqual(['Next: Concentrate fire', 'Then: Repair', 'New: Squadron'])
  })

  it('gives a command it has no drawing for a face and a name all the same', () => {
    const options = [...OPTIONS, { index: 4, label: 'jam_signals' }]
    render(CommandDial, propsFor(withDecision(VIEW, { kind: 'set_dial', ship: 2, options })))
    expect(radio('Jam signals')).toBeTruthy()
    expect(document.querySelectorAll('[data-dial-face]')).toHaveLength(5)
  })
})
