import { render, screen, within } from '@testing-library/svelte'
import { tick } from 'svelte'
import { describe, expect, it } from 'vitest'

import BattleLog from './BattleLog.svelte'

const LINES = ['First line.', 'Second line.', 'Third line.']
const announced = () => [...document.querySelectorAll('[data-announce] p')].map((line) => line.textContent!.trim()).join(' ')

describe('BattleLog', () => {
  it('lists every line, oldest first', () => {
    render(BattleLog, { lines: LINES })
    const items = within(screen.getByRole('log', { name: 'Battle log' })).getAllByRole('listitem')
    expect(items.map((item) => item.textContent!.trim())).toEqual(LINES)
  })

  it('says so when nothing has happened yet', () => {
    render(BattleLog, { lines: [] })
    expect(screen.getByText('Nothing has happened yet.')).toBeTruthy()
  })

  it('announces only the lines that are new, not the log it starts with', async () => {
    const { rerender } = render(BattleLog, { lines: LINES.slice(0, 2) })
    await tick()
    expect(announced()).toBe('')
    await rerender({ lines: LINES })
    await tick()
    expect(announced()).toBe('Third line.')
    await rerender({ lines: [...LINES, 'Fourth line.', 'Fifth line.'] })
    await tick()
    expect(announced()).toBe('Fourth line. Fifth line.')
  })

  it('announces nothing when the log is replaced by a shorter one (another game)', async () => {
    const { rerender } = render(BattleLog, { lines: LINES })
    await rerender({ lines: LINES.slice(0, 1) })
    await tick()
    expect(announced()).toBe('')
  })

  it('keeps the newest line in sight', async () => {
    const { rerender } = render(BattleLog, { lines: LINES.slice(0, 1) })
    const list = document.querySelector<HTMLElement>('[data-log-scroll]')!
    Object.defineProperty(list, 'scrollHeight', { value: 500, configurable: true })
    await rerender({ lines: LINES })
    await tick()
    expect(list.scrollTop).toBe(500)
  })

  it('shows lines that repeat one after another as one line with a count, and still announces each as it comes', async () => {
    const dial = "Grace's Nebulon-B Escort Frigate 1: a command dial set, face down."
    const { rerender } = render(BattleLog, { lines: ['Round 1 began.', dial, dial] })
    const items = () => within(screen.getByRole('log')).getAllByRole('listitem')
    expect(items()).toHaveLength(2)
    expect(items()[1].textContent!.replace(/\s+/g, ' ').trim()).toBe(`${dial} ×2(2 times)`)
    expect(items()[1].querySelector('[data-count]')!.getAttribute('data-count')).toBe('2')
    expect(items()[0].querySelector('[data-count]')).toBeNull()
    await rerender({ lines: ['Round 1 began.', dial, dial, dial] })
    await tick()
    expect(items()).toHaveLength(2)
    expect(items()[1].querySelector('[data-count]')!.getAttribute('data-count')).toBe('3')
    expect(announced()).toBe(dial)
    // The same words later, after something else, are a line of their own.
    await rerender({ lines: ['Round 1 began.', dial, dial, dial, 'Ship phase.', dial] })
    expect(items()).toHaveLength(4)
  })
})
