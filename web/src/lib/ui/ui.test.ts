import { render, screen } from '@testing-library/svelte'
import { createRawSnippet } from 'svelte'
import { describe, expect, it, vi } from 'vitest'

import Button from './Button.svelte'
import Panel from './Panel.svelte'

const text = (words: string) => createRawSnippet(() => ({ render: () => `<span>${words}</span>` }))

describe('Button', () => {
  it('is a real button that is not a submit button unless asked', () => {
    const onclick = vi.fn()
    render(Button, { children: text('Ready'), onclick })
    const button = screen.getByRole('button', { name: 'Ready' }) as HTMLButtonElement
    expect(button.tagName).toBe('BUTTON')
    expect(button.type).toBe('button')
    button.click()
    expect(onclick).toHaveBeenCalledOnce()
  })

  it('passes disabled and other attributes to the button, and a disabled button does nothing', () => {
    const onclick = vi.fn()
    render(Button, { children: text('Ready'), onclick, disabled: true, type: 'submit', 'aria-pressed': true })
    const button = screen.getByRole('button', { name: 'Ready' }) as HTMLButtonElement
    expect(button.disabled).toBe(true)
    expect(button.type).toBe('submit')
    expect(button.getAttribute('aria-pressed')).toBe('true')
    button.click()
    expect(onclick).not.toHaveBeenCalled()
  })

  it('keeps the cut corners off the focusable element, so the focus ring is not clipped', () => {
    render(Button, { children: text('Ready') })
    const button = screen.getByRole('button')
    expect(button.classList.contains('chamfer')).toBe(false)
    expect(button.querySelector('.chamfer')).not.toBeNull()
  })
})

describe('Panel', () => {
  it('shows its title and content in the element asked for', () => {
    const { container } = render(Panel, { children: text('Inside'), title: 'Your fleet', as: 'aside' })
    expect(container.querySelector('aside.panel')).not.toBeNull()
    expect(screen.getByRole('heading', { name: 'Your fleet' })).toBeTruthy()
    expect(screen.getByText('Inside')).toBeTruthy()
  })
})
