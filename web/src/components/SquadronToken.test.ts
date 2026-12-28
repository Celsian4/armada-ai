import { render } from '@testing-library/svelte'
import { describe, expect, it } from 'vitest'

import { squadronArtFor } from '../lib/art'
import { setupSquadrons } from '../lib/fixtures'
import SquadronToken from './SquadronToken.svelte'

const { squadrons, squadron_radius_mm: RADIUS } = setupSquadrons.setup
const [FIGHTER, BOMBER] = squadrons
const show = (more: Record<string, unknown> = {}) =>
  render(SquadronToken, { type: FIGHTER.type, centre: [FIGHTER.x, FIGHTER.y], radius: RADIUS, ...more }).container
const token = (container: Element) => container.querySelector('.token')!
const words = (container: Element, selector: string) => container.querySelector(selector)?.textContent?.trim()

describe('a squadron on the table', () => {
  it('is a round base of the server\'s radius, where the server says, with its type\'s drawing', () => {
    const container = show({ tone: 'empire' })
    expect(token(container).getAttribute('transform')).toBe(`translate(${FIGHTER.x} ${FIGHTER.y})`)
    expect(token(container).classList.contains('tone-empire')).toBe(true)
    expect(Number(container.querySelector('circle.base')!.getAttribute('r'))).toBe(RADIUS)
    expect(container.querySelector('.hull')!.getAttribute('d')).toBe(squadronArtFor(FIGHTER)!.hull)
    expect(container.querySelector('text')).toBeNull()
    expect(show({ type: BOMBER.type }).querySelector('.hull')!.getAttribute('d')).toBe(squadronArtFor(BOMBER)!.hull)
  })

  it('is its base with the type\'s initials when nobody has drawn the type', () => {
    const container = show({ type: 'made-up-fighter' })
    expect(container.querySelector('circle.base')).not.toBeNull()
    expect(container.querySelector('.hull')).toBeNull()
    expect(words(container, '[data-initials]')).toBe('MUF')
  })

  it('shows the hull it has left as a number and as a part of its rim, when it is told', () => {
    const container = show({ hull: 2, maxHull: 5 })
    expect(words(container, '[data-hull]')).toBe('2')
    const rim = container.querySelector('.rim')!
    expect(rim.getAttribute('pathLength')).toBe('5')
    expect(rim.getAttribute('stroke-dasharray')).toBe('2 3')
    expect(show().querySelector('[data-hull], .rim')).toBeNull()
    // No hull left and not destroyed yet (it may still counter): the number says so, and nothing of the rim is left.
    const spent = show({ hull: 0, maxHull: 5 })
    expect(words(spent, '[data-hull]')).toBe('0')
    expect(spent.querySelector('.rim')).toBeNull()
  })

  it('has a mark once it is activated, not another colour alone', () => {
    expect(show({ activated: true }).querySelector('[data-activated]')).not.toBeNull()
    expect(show().querySelector('[data-activated]')).toBeNull()
  })

  it('as a ghost is drawn as one, and as outside where it may not go', () => {
    expect(token(show({ ghost: true })).classList.contains('ghost')).toBe(true)
    expect(token(show({ ghost: true })).classList.contains('outside')).toBe(false)
    expect(token(show({ ghost: true, outside: true })).classList.contains('outside')).toBe(true)
  })
})
