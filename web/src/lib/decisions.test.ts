import { describe, expect, it } from 'vitest'

import ActivateShip from '../components/ActivateShip.svelte'
import CommandDial from '../components/CommandDial.svelte'
import DecisionPanel from '../components/DecisionPanel.svelte'
import { controlFor, hasOwnControl } from './decisions'

describe('controlFor', () => {
  it('test_unknown_kind_uses_decision_panel', () => {
    expect(controlFor('a_kind_of_tomorrow')).toBe(DecisionPanel)
    expect(hasOwnControl('a_kind_of_tomorrow')).toBe(false)
    // Decisions of today that have no control of their own.
    for (const kind of ['dial_or_token', 'use_command', 'discard_command_token', 'spend_defense_token'])
      expect(controlFor(kind)).toBe(DecisionPanel)
  })

  it('gives the dial to set_dial and the ship list to activate_ship', () => {
    expect(controlFor('set_dial')).toBe(CommandDial)
    expect(controlFor('activate_ship')).toBe(ActivateShip)
    expect(hasOwnControl('course')).toBe(true)
  })

  it('is not fooled by a kind named like something every object has', () => {
    for (const kind of ['toString', 'constructor', '__proto__', '']) expect(controlFor(kind)).toBe(DecisionPanel)
  })
})
