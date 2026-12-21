import { fireEvent, render, screen } from '@testing-library/svelte'
import { describe, expect, it, vi } from 'vitest'

import { gameCourse, gameOpponent } from '../lib/fixtures'
import { asDecider, propsFor, withDecision } from '../testing/decisions'
import DecisionPanel from './DecisionPanel.svelte'

/** The real server's `use_effect` decision, read by the player who decides it. */
const EFFECT = asDecider(gameOpponent.view)
const buttons = () => screen.getAllByRole<HTMLButtonElement>('button')

describe('DecisionPanel', () => {
  it('test_decision_panel_lists_options: every option of the engine is a button', () => {
    render(DecisionPanel, propsFor(EFFECT))
    expect(buttons().map((one) => one.textContent!.trim())).toEqual(['Obstacle: station', 'Done'])
    expect(screen.getByRole('heading').textContent).toMatch(/ship overlaps obstacle/)
  })

  it('answers with the index of the option pressed', async () => {
    const options = [{ index: 7, label: 'evade' }, { index: 9, label: 'done' }]
    const answer = vi.fn()
    render(DecisionPanel, propsFor(withDecision(EFFECT, { kind: 'spend_defense_token', options }), { answer }))
    await fireEvent.click(screen.getByRole('button', { name: 'Done' }))
    expect(answer).toHaveBeenCalledExactlyOnceWith(9)
  })

  it('lists every option of a long decision (the real course decision)', () => {
    const view = gameCourse.view
    const pending = view.scene.pending
    const options = pending?.type === 'decision' ? pending.options! : []
    render(DecisionPanel, propsFor(view))
    expect(options.length).toBeGreaterThan(8)
    expect(buttons()).toHaveLength(options.length)
  })

  it('says what the decision is about, ships by name', () => {
    const context: [string, unknown][] = [['attacker', 0], ['attacking_zone', 'front'], ['defender', 3], ['pool', 'pool'], ['range', 'long']]
    render(DecisionPanel, propsFor(withDecision(EFFECT, { kind: 'spend_defense_token', prompt: 'spend a defense token', context, options: [] })))
    const about = screen.getByRole('list', { name: 'About this decision' }).textContent!.replace(/\s+/g, ' ')
    expect(about).toContain('Attacker: Ada\'s Victory II-class Star Destroyer 1')
    expect(about).toContain('Defender: Your Nebulon-B Escort Frigate 2')
    expect(about).toContain('Range: long')
    expect(about).not.toContain('pool')
  })

  it('disables every option while an answer is on its way', () => {
    render(DecisionPanel, propsFor(EFFECT, { busy: true }))
    expect(buttons().every((one) => one.disabled)).toBe(true)
  })

  it('shows a decision without options as one, with nothing to press', () => {
    render(DecisionPanel, propsFor(withDecision(EFFECT, { kind: 'brand_new', prompt: 'brand_new thing', options: [] })))
    expect(screen.getByRole('heading').textContent).toBe('Brand new thing')
    expect(screen.queryAllByRole('button')).toHaveLength(0)
  })
})
