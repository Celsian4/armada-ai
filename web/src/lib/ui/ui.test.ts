import { render, screen } from '@testing-library/svelte'
import { createRawSnippet } from 'svelte'
import { describe, expect, it, vi } from 'vitest'

import Button from './Button.svelte'
import Panel from './Panel.svelte'
import TextField from './TextField.svelte'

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

describe('TextField', () => {
  const input = () => screen.getByLabelText('Passcode') as HTMLInputElement

  it('is not marked invalid unless the form names an error', () => {
    render(TextField, { label: 'Passcode', hint: 'The host has it.' })
    expect(input().getAttribute('aria-invalid')).toBeNull()
    expect(document.getElementById(input().getAttribute('aria-describedby')!)?.textContent).toBe('The host has it.')
  })

  it('with an error it is invalid and described by the error sentence as well as its hint', () => {
    const sentence = document.createElement('p')
    sentence.id = 'the-error'
    sentence.textContent = 'There is no game with that passcode.'
    document.body.append(sentence)
    render(TextField, { label: 'Passcode', hint: 'The host has it.', errorId: 'the-error' })
    expect(input().getAttribute('aria-invalid')).toBe('true')
    const described = input().getAttribute('aria-describedby')!.split(' ').map((id) => document.getElementById(id)?.textContent)
    expect(described).toEqual(['The host has it.', 'There is no game with that passcode.'])
    sentence.remove()
  })

  it('with an error and no hint it is described by the error sentence alone', () => {
    render(TextField, { label: 'Passcode', errorId: 'the-error' })
    expect(input().getAttribute('aria-describedby')).toBe('the-error')
  })
})
