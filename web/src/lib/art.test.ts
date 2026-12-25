import { describe, expect, it } from 'vitest'

import { artFor, squadronArtFor } from './art'

describe('artFor', () => {
  it('finds a ship drawing by the art the card names', () => {
    const corvette = artFor({ art: 'cr90' })
    expect(corvette).not.toBeNull()
    expect(corvette).not.toBe(artFor({ art: 'victory' }))
    expect(artFor({ art: 'nope' })).toBeNull()
  })

  it('has no drawing for a name every object has', () => {
    expect(artFor({ art: 'constructor' })).toBeNull()
  })

  it('finds a squadron drawing by its id', () => {
    expect(squadronArtFor({ id: 'x-wing-squadron' })).not.toBeNull()
    expect(squadronArtFor({ id: 'tie-fighter-squadron' })).not.toBeNull()
    expect(squadronArtFor({ id: 'nope' })).toBeNull()
  })
})
