import { describe, expect, it } from 'vitest'

import ActivateShip from '../components/ActivateShip.svelte'
import CommandDial from '../components/CommandDial.svelte'
import DecisionPanel from '../components/DecisionPanel.svelte'
import { option } from '../testing/decisions'
import { controlFor, decisionShip, hasOwnControl, optionTarget } from './decisions'
import { gameAttack, gameDecision, gameDefenseToken, gameFleetDecision } from './fixtures'
import type { PendingDecision } from './types'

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

describe('what a decision points at on the table', () => {
  const pendingOf = (view: { scene: { pending: unknown } }) => view.scene.pending as PendingDecision
  const asked = (kind: string, context: [string, unknown][], ship: number | null = null): PendingDecision => ({
    type: 'decision', player: 0, kind, prompt: kind, context, options: [], hidden: false, is_course: false, ship,
  })
  const NO_ATTACK = { attack: null }
  const ATTACK = gameAttack.view.scene // ship 0 attacks ship 3's rear

  it('an option that is a ship points at that ship, whatever its label says', () => {
    const target = asked('attack_target', [['attacker', 0], ['attacking_zone', 'left']])
    expect(optionTarget(target, option(0, 'ship 3', { kind: 'ship', ship: 3 }), NO_ATTACK)).toEqual({ ship: 3, zone: null })
    expect(optionTarget(target, option(0, 'ship 4', { kind: 'ship', ship: 3 }), NO_ATTACK)).toEqual({ ship: 3, zone: null })
    expect(optionTarget(target, option(0, 'ship 3'), NO_ATTACK)).toBeNull() // no field: nothing is read out of the label
  })

  it('a hull zone is the defender\'s when choosing where to hit, otherwise the acting ship\'s', () => {
    const defending = asked('defending_zone', [['attacker', 0], ['attacking_zone', 'left'], ['defender', 3]])
    expect(optionTarget(defending, option(0, 'rear (medium)', { kind: 'zone', zone: 'rear' }), NO_ATTACK)).toEqual({ ship: 3, zone: 'rear' })
    const from = asked('attack_zone', [['ship', 0]], 0)
    expect(optionTarget(from, option(0, 'attack from left', { kind: 'zone', zone: 'left' }), NO_ATTACK)).toEqual({ ship: 0, zone: 'left' })
    expect(optionTarget(asked('block_choice', []), option(0, 'left', { kind: 'zone', zone: 'left' }), NO_ATTACK)).toBeNull()
  })

  it('a defense token is the defender\'s, in the zone attacked; everything else points at nothing', () => {
    const accuracy = pendingOf(gameAttack.view)
    expect(optionTarget(accuracy, accuracy.options![0], ATTACK)).toEqual({ ship: 3, zone: 'rear' })
    expect(optionTarget(accuracy, accuracy.options!.at(-1)!, ATTACK)).toBeNull() // "done"
    const dial = pendingOf(gameDecision.view)
    expect(optionTarget(dial, dial.options![0], NO_ATTACK)).toBeNull()
  })

  it('an attack is decided looking at the defender, whoever decides', () => {
    expect(decisionShip(pendingOf(gameAttack.view))).toEqual({ ship: 3, role: 'defender' }) // the attacker spends accuracy
    expect(decisionShip(pendingOf(gameDefenseToken.view))).toEqual({ ship: 3, role: 'defender' }) // the defender spends tokens
    expect(decisionShip(asked('defending_zone', [['attacker', 0], ['defender', 4]]))).toEqual({ ship: 4, role: 'defender' })
  })

  it('choosing a target starts with the first ship offered', () => {
    const target = { ...asked('attack_target', [['attacker', 0]]), options: [option(0, 'a', { kind: 'ship', ship: 4 }), option(1, 'b', { kind: 'ship', ship: 2 })] }
    expect(decisionShip(target)).toEqual({ ship: 4, role: 'target' })
  })

  it('any other decision is about the ship that acts, and "which ship to activate" about none', () => {
    expect(decisionShip(pendingOf(gameDecision.view))).toEqual({ ship: 2, role: 'subject' })
    expect(decisionShip(asked('attack_zone', [['ship', 1]]))).toEqual({ ship: 1, role: 'subject' })
    expect(decisionShip(pendingOf(gameFleetDecision.view))).toBeNull()
    expect(decisionShip(asked('a_kind_of_tomorrow', []))).toBeNull()
  })
})
