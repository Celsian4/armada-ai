import { fireEvent, render, screen } from '@testing-library/svelte'
import { describe, expect, it, vi } from 'vitest'

import { TEXT } from '../config'
import { commandLabel } from '../lib/commands'
import { gameCourse, gameDecision } from '../lib/fixtures'
import type { DecisionOption } from '../lib/types'
import { option, propsFor, withDecision } from '../testing/decisions'
import CommandDial from './CommandDial.svelte'

const VIEW = gameDecision.view // the real server's: your own set_dial decision, four commands
const PENDING = VIEW.scene.pending
const OPTIONS = PENDING?.type === 'decision' ? PENDING.options! : []
const STEP = 360 / OPTIONS.length

const disc = () => document.querySelector<SVGElement>('[data-dial-disc]')!
/** The disc's turn in degrees, within one whole turn. */
const turned = () => (((parseFloat(disc().style.getPropertyValue('--turn')) % 360) + 360) % 360)
/** Where the disc stands with face `index` under the window: the faces are printed anticlockwise, so it has turned clockwise. */
const face = (index: number) => (((index * STEP) % 360) + 360) % 360
/** The disc's turn as written (not reduced to one turn): larger is further clockwise. */
const turnOf = () => parseFloat(disc().style.getPropertyValue('--turn'))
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

  it('starts with no command chosen: nothing to lock until the player picks one', async () => {
    const answer = vi.fn()
    render(CommandDial, propsFor(VIEW, { answer }))
    expect(screen.getAllByRole<HTMLInputElement>('radio').some((input) => input.checked)).toBe(false)
    expect(disc().dataset.face).toBe('')
    expect(button('Lock in dial').disabled).toBe(true)
    expect(screen.getByText(TEXT.chooseCommand)).toBeTruthy()
    expect(document.querySelector('[data-dial="new"]')).toBeNull()
    // The window is over the gap between two faces, not over a command.
    expect(turned() % STEP).toBeCloseTo(STEP / 2)
    await fireEvent.click(button('Lock in dial'))
    expect(answer).not.toHaveBeenCalled()

    await fireEvent.click(radio('Squadron'))
    expect(button('Lock in dial').disabled).toBe(false)
    expect(screen.queryByText(TEXT.chooseCommand)).toBeNull()
    expect(document.querySelector('[data-in-window]')!.textContent!.replace(/\s+/g, ' ').trim()).toBe('Command in the window: Squadron')
  })

  it('turns one face at a time with the turn buttons, round and round', async () => {
    render(CommandDial, propsFor(VIEW))
    // From rest, "next" brings the first command and "previous" the last.
    await fireEvent.click(button('Turn dial to the next command'))
    expect(disc().dataset.face).toBe('0')
    await fireEvent.click(button('Turn dial to the next command'))
    expect(disc().dataset.face).toBe('1')
    expect(radio(commandLabel(OPTIONS[1].label)).checked).toBe(true)
    for (let press = 0; press < 3; press++) await fireEvent.click(button('Turn dial to the previous command'))
    expect(disc().dataset.face).toBe(String(OPTIONS.length - 2))
    expect(turned()).toBeCloseTo(face(OPTIONS.length - 2))
  })

  it('"previous" from rest goes to the last command; a click on the dial goes one on', async () => {
    render(CommandDial, propsFor(VIEW))
    await fireEvent.click(button('Turn dial to the previous command'))
    expect(disc().dataset.face).toBe(String(OPTIONS.length - 1))
    await fireEvent.click(document.querySelector('.dial')!)
    expect(disc().dataset.face).toBe('0')
  })

  it('each turn button\'s arrow is drawn the way the disc turns', async () => {
    render(CommandDial, propsFor(VIEW))
    const next = button('Turn dial to the next command')
    const previous = button('Turn dial to the previous command')
    const mirrored = (within: Element) => within.querySelector('path')!.getAttribute('transform') === 'scale(-1 1)'
    // The arrow's own path runs clockwise (lib/commands.ts); mirrored it runs anticlockwise.
    expect(next.querySelector('[data-turn]')!.getAttribute('data-turn')).toBe('clockwise')
    expect(mirrored(next)).toBe(false)
    expect(previous.querySelector('[data-turn]')!.getAttribute('data-turn')).toBe('anticlockwise')
    expect(mirrored(previous)).toBe(true)
    await fireEvent.click(next)
    const from = turnOf()
    await fireEvent.click(next)
    expect(turnOf() - from).toBeCloseTo(STEP) // a larger CSS rotation is clockwise
    await fireEvent.click(previous)
    expect(turnOf() - from).toBeCloseTo(0)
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

  it('cannot lock, or turn the dial, while an answer is on its way', async () => {
    const { rerender } = render(CommandDial, propsFor(VIEW))
    await fireEvent.click(radio('Repair'))
    await rerender({ busy: true })
    expect(button('Lock in dial').disabled).toBe(true)
    await fireEvent.click(document.querySelector('.dial')!)
    expect(radio('Repair').checked).toBe(true)
  })

  it('says which command is in the window also for a dial that is for no ship in particular', async () => {
    const view = withDecision(VIEW, { kind: 'set_dial', ship: null, context: [], options: OPTIONS })
    render(CommandDial, propsFor(view))
    expect(screen.getByText(TEXT.chooseCommand)).toBeTruthy()
    await fireEvent.click(radio('Navigate'))
    expect(document.querySelector('[data-in-window]')!.textContent).toContain('Navigate')
    expect(screen.queryByText(/^For /)).toBeNull()
  })

  it('takes the stack\'s size from the scene\'s own ship: "dial 2 of 3"', () => {
    const ship = gameCourse.view.scene.ships.find((one) => one.uid === 3)!
    const scene = { ...gameCourse.view.scene, ships: gameCourse.view.scene.ships.map((one) => (one.uid === 3 ? { ...one, command: 3, dial_count: 1, dials: ['repair'] } : one)) }
    const view = withDecision({ ...gameCourse.view, scene }, { kind: 'set_dial', ship: 3, context: [['ship', 3]], options: OPTIONS })
    render(CommandDial, propsFor(view))
    expect(ship.command).toBeGreaterThan(0)
    expect(screen.getByText(/For Nebulon-B Escort Frigate 2: dial 2 of 3\./)).toBeTruthy()
  })

  it('says which ship the dial is for and shows its stack with the new dial at the bottom', async () => {
    // The real view of a later moment: ship 3 has two dials set (concentrate fire on top, then repair).
    const view = withDecision(gameCourse.view, { kind: 'set_dial', ship: 3, context: [['ship', 3]], options: OPTIONS })
    render(CommandDial, propsFor(view))
    expect(screen.getByText(/For Nebulon-B Escort Frigate 2[.:]/)).toBeTruthy()
    await fireEvent.click(radio('Squadron'))
    const stack = [...document.querySelectorAll('[data-dial]')].map((dial) => dial.textContent!.replace(/\s+/g, ' ').trim())
    expect(stack).toEqual(['Next: Concentrate fire', 'Then: Repair', 'New: Squadron'])
  })

  it('gives a command it has no drawing for a face and a name all the same', () => {
    const options = [...OPTIONS, option(4, 'jam_signals', { kind: 'command', command: 'jam_signals' })]
    render(CommandDial, propsFor(withDecision(VIEW, { kind: 'set_dial', ship: 2, options })))
    expect(radio('Jam signals')).toBeTruthy()
    expect(document.querySelectorAll('[data-dial-face]')).toHaveLength(5)
  })
})
