import { describe, expect, it } from 'vitest'

import ActivateShip from '../components/ActivateShip.svelte'
import CommandDial from '../components/CommandDial.svelte'
import DecisionPanel from '../components/DecisionPanel.svelte'
import DefenseTokens from '../components/DefenseTokens.svelte'
import ManeuverTool from '../components/ManeuverTool.svelte'
import PickSquadron from '../components/PickSquadron.svelte'
import SpeedDial from '../components/SpeedDial.svelte'
import SquadronAction from '../components/SquadronAction.svelte'
import SquadronMove from '../components/SquadronMove.svelte'
import YawControl from '../components/YawControl.svelte'
import { option } from '../testing/decisions'
import { controlFor, decisionShip, hasOwnControl, optionAt, optionTarget } from './decisions'
import {
  gameAttack, gameAttackDamage, gameAttackTarget, gameDecision, gameDefenseToken, gameFleetDecision, gameSquadronAction,
  gameSquadronAttack, gameSquadronChoice, gameSquadronMove, gameSquadronPlace,
} from './fixtures'
import type { Point, PendingDecision, Polygon } from './types'

describe('controlFor', () => {
  it('test_unknown_kind_uses_decision_panel', () => {
    expect(controlFor('a_kind_of_tomorrow')).toBe(DecisionPanel)
    expect(hasOwnControl('a_kind_of_tomorrow')).toBe(false)
    // Decisions of today that have no control of their own.
    for (const kind of ['dial_or_token', 'use_command', 'discard_command_token', 'attack_zone', 'attack_target', 'defending_zone', 'redirect_amount', 'remove_obstructed_die', 'critical_effect'])
      expect(controlFor(kind)).toBe(DecisionPanel)
  })

  it('gives each decision with a control of its own that control', () => {
    expect(controlFor('set_dial')).toBe(CommandDial)
    expect(controlFor('activate_ship')).toBe(ActivateShip)
    expect(controlFor('course')).toBe(ManeuverTool)
    expect(controlFor('change_speed')).toBe(SpeedDial)
    expect(controlFor('add_yaw')).toBe(YawControl)
    expect(controlFor('spend_accuracy')).toBe(DefenseTokens)
    expect(controlFor('spend_defense_token')).toBe(DefenseTokens)
    for (const kind of ['activate_squadron', 'command_squadron', 'overlapped_squadron'])
      expect(controlFor(kind)).toBe(PickSquadron)
    expect(controlFor('squadron_action')).toBe(SquadronAction)
    for (const kind of ['squadron_move', 'place_squadron']) expect(controlFor(kind)).toBe(SquadronMove)
    for (const kind of ['reroll_dice', 'clear_raid_tokens', 'raid_command'])
      expect(controlFor(kind)).toBe(DecisionPanel)
  })

  it('is not fooled by a kind named like something every object has', () => {
    for (const kind of ['toString', 'constructor', '__proto__', '']) expect(controlFor(kind)).toBe(DecisionPanel)
  })
})

describe('what a decision points at on the table', () => {
  const pendingOf = (view: { scene: { pending: unknown } }) => view.scene.pending as PendingDecision
  const asked = (kind: string, context: [string, unknown][], ship: number | null = null): PendingDecision => ({
    type: 'decision', player: 0, kind, prompt: kind, context, options: [], hidden: false, is_course: false, ship, open: false, spot: null,
  })
  const NO_ATTACK = { attack: null }
  const ATTACK = gameAttack.view.scene // ship 4 attacks ship 1's front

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
    expect(optionTarget(accuracy, accuracy.options![0], ATTACK)).toEqual({ ship: 1, zone: 'front' })
    expect(optionTarget(accuracy, accuracy.options!.at(-1)!, ATTACK)).toBeNull() // "done"
    // An attack from one zone on another (ship 2's left on ship 1's front): it is the defender's.
    expect(optionTarget(accuracy, accuracy.options![0], gameAttackDamage.view.scene)).toEqual({ ship: 1, zone: 'front' })
    const dial = pendingOf(gameDecision.view)
    expect(optionTarget(dial, dial.options![0], NO_ATTACK)).toBeNull()
  })

  it('an attack is decided looking at the defender, whoever decides', () => {
    expect(decisionShip(pendingOf(gameAttack.view))).toEqual({ ship: 1, role: 'defender' }) // the attacker spends accuracy
    expect(decisionShip(pendingOf(gameDefenseToken.view))).toEqual({ ship: 1, role: 'defender' }) // the defender spends tokens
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

describe('a click on the table', () => {
  const pendingOf = (view: { scene: { pending: unknown } }) => view.scene.pending as PendingDecision
  /** The mean of a convex outline's corners: inside it. */
  const middle = (outline: Polygon): Point => [outline.reduce((sum, [x]) => sum + x, 0) / outline.length, outline.reduce((sum, [, y]) => sum + y, 0) / outline.length]

  it('on a ship that is an option chooses that option, wherever on the ship it is', () => {
    const target = pendingOf(gameAttackTarget.view) // the real server's: attack ship 2 or ship 4
    const scene = gameAttackTarget.view.scene
    for (const offered of target.options!) {
      if (offered.kind !== 'ship') continue
      expect(optionAt(target, scene, offered.ship, null)).toBe(offered.index)
      const ship = scene.ships.find((one) => one.uid === offered.ship)!
      expect(optionAt(target, scene, offered.ship, middle(ship.zones[0][1]))).toBe(offered.index)
    }
    expect(optionAt(target, scene, 0, null)).toBeNull() // the attacker itself is no target
  })

  it('on a hull zone that is an option chooses it; on another zone, or nowhere in particular, nothing', () => {
    const scene = gameAttackTarget.view.scene
    const defender = scene.ships.find((one) => one.uid === 2)!
    const [front, rear] = ['front', 'rear'].map((zone) => defender.zones.find(([name]) => name === zone)![1])
    const left = defender.zones.find(([name]) => name === 'left')![1]
    const zone = {
      type: 'decision', player: 0, kind: 'defending_zone', prompt: 'defending hull zone', hidden: false, is_course: false, ship: null, open: false, spot: null,
      context: [['attacker', 0], ['attacking_zone', 'front'], ['defender', 2]],
      options: [option(4, 'front (long)', { kind: 'zone', zone: 'front' }), option(7, 'rear (long)', { kind: 'zone', zone: 'rear' })],
    } satisfies PendingDecision
    expect(optionAt(zone, scene, 2, middle(front))).toBe(4)
    expect(optionAt(zone, scene, 2, middle(rear))).toBe(7)
    expect(optionAt(zone, scene, 2, middle(left))).toBeNull()
    expect(optionAt(zone, scene, 2, null)).toBeNull()
    expect(optionAt(zone, scene, 0, middle(front))).toBeNull()
  })

  it('chooses nothing when two options fit the same ship', () => {
    const scene = gameAttackTarget.view.scene
    const twice = { ...pendingOf(gameAttackTarget.view), options: [option(0, 'a', { kind: 'ship', ship: 2 }), option(1, 'b', { kind: 'ship', ship: 2 })] }
    expect(optionAt(twice, scene, 2, null)).toBeNull()
  })
})

describe('squadrons on the table', () => {
  const pendingOf = (view: { scene: { pending: unknown } }) => view.scene.pending as PendingDecision
  const FIGHT = gameSquadronAttack.view.scene // squadron 4 attacks squadron 7

  it('an option that is a squadron points at it, and a click on it chooses that option', () => {
    const { view } = gameSquadronChoice
    const choice = pendingOf(view)
    expect(optionTarget(choice, choice.options![0], view.scene)).toEqual({ squadron: 7 })
    expect(optionAt(choice, view.scene, 8, null)).toBe(1)
    expect(optionAt(choice, view.scene, 4, null)).toBeNull() // the opponent's
  })

  it('a defense token of a squadron points at the squadron', () => {
    const token = pendingOf(gameSquadronAttack.view)
    expect(optionTarget(token, token.options![0], FIGHT)).toEqual({ squadron: 7 })
  })

  it('"move" points at the squadron that moves, so that a click on it takes it up; no other does anything', () => {
    const { view } = gameSquadronAction
    const action = pendingOf(view)
    expect(optionTarget(action, action.options![0], view.scene)).toEqual({ squadron: 8 })
    expect(optionAt(action, view.scene, 8, null)).toBe(0)
    expect(optionAt(action, view.scene, 4, null)).toBeNull()
  })

  it('a decision is about the squadron that is attacked, acts or is placed, or the ship that commands', () => {
    const { squadrons } = FIGHT
    expect(decisionShip(pendingOf(gameSquadronAttack.view), squadrons)).toEqual({ squadron: 7, role: 'defender' })
    expect(decisionShip(pendingOf(gameSquadronAction.view), squadrons)).toEqual({ squadron: 8, role: 'subject' })
    expect(decisionShip(pendingOf(gameSquadronMove.view), squadrons)).toEqual({ squadron: 8, role: 'subject' })
    expect(decisionShip(pendingOf(gameSquadronPlace.view), squadrons)).toEqual({ squadron: 3, role: 'subject' })
    expect(decisionShip(pendingOf(gameSquadronChoice.view), squadrons)).toBeNull()
    const about = (kind: string, context: [string, unknown][], ...uids: number[]): PendingDecision => ({
      ...pendingOf(gameSquadronChoice.view), kind, context,
      options: uids.map((uid, at) => option(at, 'x', { kind: 'squadron', squadron: uid })),
    })
    const command = about('command_squadron', [['ship', 2], ['left', 1]], 8)
    expect(decisionShip(command, squadrons)).toEqual({ ship: 2, role: 'subject' })
    for (const attacker of [8, 2])
      expect(decisionShip(about('attack_target', [['attacker', attacker]], 5, 6), squadrons)).toEqual({
        squadron: 5, role: 'target',
      })
  })
})
