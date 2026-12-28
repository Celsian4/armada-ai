import { describe, expect, it } from 'vitest'

import { option } from '../testing/decisions'

import * as fixtures from './fixtures'
import {
  gameAttack, gameAttackDamage, gameCourse, gameDecision, gameDefendingZone, gameDefenseToken, gameDialRevealed, gameEffect, gameFaceup, gameHidden,
  gameOpponent, gameOver, gameRaidTokens, gameSquadronAction, gameSquadronAttack, gameSquadronChoice, gameSquadronMove,
  gameSquadronPlace, setup,
} from './fixtures'
import type { GameView, LogEntry, OptionFields, PendingDecision, SceneEvent } from './types'
import {
  type Wording,
  classTitles,
  decisionContext,
  decisionTitle,
  eventSentence,
  groupRepeats,
  logSentence,
  optionLabel,
  optionLabels,
  optionShip,
  owned,
  ownedBy,
  sentence,
  shipLabel,
  shipOf,
  shipTitle,
  waitingLine,
} from './wording'

/** Seat 0 (Ada) flies two Victories (ships 0, 1); seat 1 (Grace) three Nebulon-Bs (2, 3, 4). */
const scene = gameCourse.view.scene
const asGrace: Wording = { scene, who: { you: 1, names: ['Ada', 'You'] } }
const asAda: Wording = { scene, who: { you: 0, names: ['You', 'Grace'] } }
const label = (kind: string, text: string, fields: OptionFields = { kind: 'value' }, wording = asGrace) =>
  optionLabel({ kind }, option(0, text, fields), wording)
const decision = (kind: string, prompt: string, context: [string, unknown][] = []): PendingDecision => ({
  type: 'decision', player: 1, kind, prompt, context, options: [], hidden: false, is_course: false, ship: null, open: false, spot: null,
})

describe('ship names', () => {
  it('uses the title the server gives a ship (numbered within its fleet)', () => {
    expect(shipTitle(scene, 0)).toBe('Victory II-class Star Destroyer 1')
    expect(shipTitle(scene, 4)).toBe('Nebulon-B Escort Frigate 3')
    expect(shipTitle(gameFaceup.view.scene, 1)).toBe('Relentless')
  })

  it('writes a ship as a name and, apart from it, the number of an unnamed one', () => {
    const [unnamed] = scene.ships
    expect(shipLabel(unnamed)).toEqual({ name: 'Victory II-class Star Destroyer', number: '1' })
    expect(shipLabel(gameFaceup.view.scene.ships[1])).toEqual({ name: 'Relentless', number: '' })
    // Named like another ship's class and number: that is its name, and no number of its own.
    const pose = 'Victory II-class Star Destroyer 2'
    expect(shipLabel({ ...unnamed, given_name: pose })).toEqual({ name: pose, number: '' })
    // A ship of the setup message carries no class title.
    const [placed] = setup.setup.ships
    expect(shipLabel(placed)).toEqual({ name: placed.name, number: '' })
  })

  it('numbers the ships of one card within their fleet, as the server does', () => {
    expect(classTitles(['CR90 Corvette A', 'Nebulon-B Escort Frigate', 'CR90 Corvette A'])).toEqual([
      'CR90 Corvette A 1', 'Nebulon-B Escort Frigate', 'CR90 Corvette A 2',
    ])
    for (const owner of [0, 1]) {
      const fleet = gameFaceup.view.scene.ships.filter((ship) => ship.owner === owner)
      expect(classTitles(fleet.map((ship) => ship.name))).toEqual(fleet.map((ship) => ship.class_title))
    }
  })

  it('calls a named ship by its name in a heading, an option and the log', () => {
    const { scene: faceup } = gameFaceup.view
    const wording: Wording = { scene: faceup, who: { you: 1, names: ['Ada', 'You'] } }
    expect(shipOf(wording, 1)).toBe("Ada's Relentless")
    expect(logSentence({ kind: 'ship_activated', ship: 1 } as LogEntry, wording)).toBe("Ada's Relentless activated.")
    expect(label('activate_ship', 'x', { kind: 'ship', ship: 4 }, wording)).toBe('Activate your Redemption')
  })

  it('numbers ships of one card itself only where the list has no titles', () => {
    const bare = { ships: scene.ships.map(({ uid, owner, name }) => ({ uid, owner, name })) }
    expect(shipTitle(bare, 1)).toBe('Victory II-class Star Destroyer 2')
    expect(shipTitle({ ships: bare.ships.filter((ship) => ship.uid !== 1) }, 0)).toBe('Victory II-class Star Destroyer')
  })

  it('names the owner as the reader knows them', () => {
    expect(shipOf(asGrace, 3)).toBe('your Nebulon-B Escort Frigate 2')
    expect(shipOf(asAda, 3)).toBe("Grace's Nebulon-B Escort Frigate 2")
    expect(shipOf(asAda, 99)).toBe('ship 99')
  })

  it('makes possessives in one place, also of a name that cannot take one', () => {
    expect(owned('Grace', 'ships')).toBe("Grace's ships")
    expect(owned('R2-D2', 'ships')).toBe("R2-D2's ships")
    expect(owned('Beginner bot (neutral)', 'ships')).toBe('ships of Beginner bot (neutral)')
    expect(ownedBy(asAda.who, 0, 'score')).toBe('your score')
    expect(ownedBy(asAda.who, 1, 'score')).toBe("Grace's score")
    const againstBot: Wording = { scene, who: { you: 0, names: ['You', 'Beginner bot (neutral)'] } }
    expect(shipOf(againstBot, 3)).toBe('Nebulon-B Escort Frigate 2 of Beginner bot (neutral)')
  })
})

describe('optionLabel', () => {
  const ATTACK = gameAttack.view.scene // Grace's Nebulon-B 3 attacks Ada's Victory 2 (brace, redirect, redirect)
  const inAttack: Wording = { scene: ATTACK, who: { you: 1, names: ['Ada', 'You'] } }
  const inTotaledAttack: Wording = { ...inAttack, scene: gameAttackDamage.view.scene } // a red hit and a blue crit

  it('words commands', () => {
    expect(label('set_dial', 'concentrate_fire', { kind: 'command', command: 'concentrate_fire' })).toBe('Concentrate fire')
    expect(label('discard_command_token', 'x', { kind: 'command', command: 'navigate' })).toBe('Navigate')
    expect(label('set_dial', 'jam_signals', { kind: 'command', command: 'jam_signals' })).toBe('Jam signals')
  })

  it('names the ship an option is about from the option\'s field, never from its label', () => {
    expect(label('activate_ship', 'activate ship 3', { kind: 'ship', ship: 3 })).toBe('Activate your Nebulon-B Escort Frigate 2')
    expect(label('attack_target', 'ship 1', { kind: 'ship', ship: 1 })).toBe("Ada's Victory II-class Star Destroyer 2")
    // The label is not read: one that names another ship, or none, changes nothing.
    expect(label('attack_target', 'ship 4', { kind: 'ship', ship: 1 })).toBe("Ada's Victory II-class Star Destroyer 2")
    expect(optionShip(option(0, 'anything', { kind: 'ship', ship: 3 }))).toBe(3)
    expect(optionShip(option(0, 'activate ship 3'))).toBeNull()
    expect(label('a_kind_of_tomorrow', 'ram ship 3')).toBe('Ram ship 3')
  })

  it('words the one-word answers of use_command', () => {
    expect(['dial', 'token', 'both', 'not_now'].map((choice) => label('use_command', choice, { kind: 'choice', choice }))).toEqual([
      'Spend the dial', 'Spend the token', 'Spend the dial and the token', 'Not now',
    ])
    // The same field under another decision keeps the engine's own sentence.
    expect(label('dial_or_token', 'keep the dial', { kind: 'choice', choice: 'dial' })).toBe('Keep the dial')
  })

  it('words a course: positive clicks turn left', () => {
    expect(label('course', 'x', { kind: 'course', clicks: [0, -1, 2], side: 'left' })).toBe('Joint 2: 1 right, joint 3: 2 left (tool on the left)')
    expect(label('course', 'x', { kind: 'course', clicks: [0, 0], side: 'right' })).toBe('Straight ahead (tool on the right)')
    expect(label('course', 'x', { kind: 'course', clicks: [], side: '' })).toBe('Stay in place')
  })

  it('words every real course option of the fixture', () => {
    const pending = scene.pending as PendingDecision
    for (const option of pending.options!) expect(optionLabel(pending, option, asGrace)).toMatch(/^(Straight ahead|Joint \d)/)
  })

  it('words hull zones, with the range the option\'s field gives, never read out of the label', () => {
    expect(label('attack_zone', 'attack from left', { kind: 'zone', zone: 'left' })).toBe('Attack from the left hull zone')
    expect(label('defending_zone', 'right (long)', { kind: 'zone', zone: 'right', range: 'long' })).toBe('Right hull zone, at long range')
    expect(label('defending_zone', 'right (long)', { kind: 'zone', zone: 'right' })).toBe('Right hull zone')
    expect(label('defending_zone', 'right', { kind: 'zone', zone: 'right', range: 'close' })).toBe('Right hull zone, at close range')
    expect(label('block_choice', 'right', { kind: 'zone', zone: 'right' })).toBe('Right hull zone')
  })

  it('words the real defending-zone options with the range each has', () => {
    const decision = gameDefendingZone.view.scene.pending as PendingDecision
    expect(decision.kind).toBe('defending_zone')
    for (const one of decision.options!) {
      if (one.kind !== 'zone') throw new Error('a defending zone option that is not a zone')
      expect(one.range).toMatch(/^(close|medium|long)$/)
      expect(optionLabel(decision, one, asGrace)).toBe(`${sentence(one.zone)} hull zone, at ${one.range} range`)
    }
  })

  it('words dice and defense tokens from the attack being resolved', () => {
    expect(label('block_choice', 'red hit_hit', { kind: 'pool_die', die_index: 0 }, inAttack)).toBe('Red die: hit + hit')
    expect(label('block_choice', 'blue crit', { kind: 'pool_die', die_index: 1 }, inTotaledAttack)).toBe('Blue die: crit')
    expect(label('remove_obstructed_die', 'blue', { kind: 'die', color: 'blue' })).toBe('Blue die')
    expect(label('block_choice', 'red', { kind: 'color', color: 'red' })).toBe('Red dice')
    expect(label('spend_accuracy', 'lock brace', { kind: 'token', token_index: 0 }, inAttack)).toBe('Lock the brace token')
    expect(label('spend_defense_token', 'redirect', { kind: 'token', token_index: 1 }, inAttack)).toBe('Redirect token')
    // No attack in the scene (or a die that is not there): the engine's own words.
    expect(label('block_choice', 'red hit_hit', { kind: 'pool_die', die_index: 0 })).toBe('Red hit hit')
    expect(label('spend_defense_token', 'brace', { kind: 'token', token_index: 9 }, inAttack)).toBe('Brace')
  })

  it('words prices, amounts, speeds, joints, cards and obstacles', () => {
    expect(label('spend_points', 'recover_shield (2)', { kind: 'item', cost: 2, item: 'recover_shield' })).toBe('Recover shield (costs 2)')
    expect(label('spend_points', 'done', { kind: 'done' })).toBe('Done')
    expect(label('change_speed', '2', { kind: 'speed', speed: 2 })).toBe('Speed 2')
    expect(label('redirect_amount', '1', { kind: 'amount', amount: 1 })).toBe('1 damage')
    expect(label('add_yaw', 'joint 2', { kind: 'joint', joint: 1 })).toBe('Joint 2')
    expect(label('block_choice', 'structural_damage', { kind: 'faceup', card_index: 0, card: 'structural_damage' })).toBe('Structural damage (face up)')
    expect(label('block_choice', 'face-down card', { kind: 'facedown', card_index: 1 })).toBe('A face-down card')
    expect(label('obstacle_order', scene.obstacles[0].name, { kind: 'obstacle', obstacle: 0 })).toBe(sentence(scene.obstacles[0].kind))
    expect(label('block_choice', 'none', { kind: 'none' })).toBe('None')
  })

  it('keeps the engine\'s words for anything else, tidied', () => {
    expect(label('use_effect', 'obstacle.station', { kind: 'entry', entry: 'obstacle.station', key: ['station', 0] })).toBe('Obstacle: station')
    expect(label('dial_or_token', 'spend it for a repair token')).toBe('Spend it for a repair token')
    expect(label('attack_zone', 'no more attacks', { kind: 'pass' })).toBe('No more attacks')
    expect(label('critical_effect', 'standard: the first damage card face up', { kind: 'effect', effect: 'standard' })).toBe('Standard: the first damage card face up')
    expect(label('a_kind_of_tomorrow', 'do_the_new_thing')).toBe('Do the new thing')
    expect(label('toString', 'x', { kind: 'toString' } as unknown as OptionFields)).toBe('X')
  })

  it('tells options apart that would read alike (two redirect tokens), by their place', () => {
    const pending = gameAttack.view.scene.pending as PendingDecision
    const wording: Wording = { scene: gameAttack.view.scene, who: { you: 1, names: ['Ada', 'You'] } }
    expect(pending.options!.map((one) => one.label)).toEqual(['lock brace', 'lock redirect', 'lock redirect', 'done'])
    expect(optionLabels(pending, wording)).toEqual(['Lock the brace token', 'Lock the redirect token (1)', 'Lock the redirect token (2)', 'Done'])
    expect(optionLabels({ kind: 'x', options: null }, wording)).toEqual([])
  })

  it('words every option of every real decision of the fixtures as a phrase with no identifier left in it', () => {
    for (const message of [gameAttack, gameAttackDamage, gameCourse, gameDecision, gameDefendingZone, gameDefenseToken, gameDialRevealed, gameEffect, gameFaceup]) {
      const pending = message.view.scene.pending as PendingDecision
      const wording: Wording = { scene: message.view.scene, who: { you: message.view.you, names: ['Ada', 'Grace'] } }
      const labels = optionLabels(pending, wording)
      expect(new Set(labels).size).toBe(labels.length)
      for (const text of labels) expect(text).toMatch(/^[A-Z0-9][^_]*$/)
      for (const text of labels) expect(text).not.toMatch(/\bship \d/)
    }
  })
})

describe('what a decision asks', () => {
  it('has a heading for every decision of the fixtures', () => {
    expect(decisionTitle(gameDecision.view.scene.pending as PendingDecision, asGrace)).toBe('Set a command dial')
    expect(decisionTitle(gameCourse.view.scene.pending as PendingDecision, asGrace)).toBe('Choose a course')
    expect(decisionTitle(gameOpponent.view.scene.pending as PendingDecision, asAda)).toBe('Resolve next: ship overlaps obstacle')
    expect(decisionTitle(gameFaceup.view.scene.pending as PendingDecision, asAda)).toBe('Activate a ship')
    const revealed = gameDialRevealed.view.scene.pending as PendingDecision
    expect(decisionTitle(revealed, asGrace)).toBe('Navigate dial revealed: keep it or take a token')
    expect(revealed.options!.map((option) => optionLabel(revealed, option, asGrace))).toEqual(['Keep the dial', 'Spend it for a navigate token'])
  })

  it('words prompts that are only an identifier', () => {
    expect(decisionTitle(decision('dial_or_token', 'concentrate_fire'), asGrace)).toBe(
      'Concentrate fire dial revealed: keep it or take a token',
    )
    expect(decisionTitle(decision('use_command', 'repair'), asGrace)).toBe('Resolve Repair now?')
    expect(decisionTitle(decision('block_choice', 'attack_die'), asGrace)).toBe('Choose an attack die')
  })

  it('says in full what the choices of damage cards ask, which are named after the card\'s rule', () => {
    expect(decisionTitle(decision('block_choice', 'remove_die_to_roll'), asGrace)).toBe('Choose a die to remove before the roll')
    expect(label('block_choice', 'blue', { kind: 'die', color: 'blue' })).toBe('Blue die')
    expect(decisionTitle(decision('block_choice', 'lose_most_shielded_zone'), asGrace)).toBe('Choose the hull zone that loses all its shields')
  })

  it('names the ships of an attack from the context, not from the prompt', () => {
    const context: [string, unknown][] = [['attacker', 2], ['attacking_zone', 'left'], ['defender', 0]]
    expect(decisionTitle(decision('defending_zone', 'defending hull zone of ship 0', context), asGrace)).toBe(
      "Choose the hull zone of Ada's Victory II-class Star Destroyer 1 to attack",
    )
    expect(decisionTitle(decision('defending_zone', 'defending hull zone of ship 1', context), asGrace)).toContain('Destroyer 1')
    expect(decisionTitle(decision('defending_zone', 'defending hull zone of ship 0'), asGrace)).toBe('Choose the defending hull zone')
    expect(decisionTitle(decision('attack_target', 'target for left', context), asGrace)).toBe('Choose a target for the left hull zone')
  })

  it('uses the engine\'s prompt otherwise, as it is', () => {
    expect(decisionTitle(decision('a_kind_of_tomorrow', 'pick_a_thing'), asGrace)).toBe('Pick a thing')
    expect(decisionTitle(decision('redirect_amount', 'redirect to right'), asGrace)).toBe('Redirect to right')
    expect(decisionTitle(decision('constructor', 'spend accuracy'), asGrace)).toBe('Spend accuracy')
  })

  it('lists the context, leaving out what says nothing', () => {
    const about = decisionContext(gameOpponent.view.scene.pending as PendingDecision, asAda)
    expect(about).toEqual([
      { name: 'Obstacle', value: 'Station' },
      { name: 'Ship', value: "Grace's Nebulon-B Escort Frigate 1" },
    ])
    expect(decisionContext(decision('x', 'x', [['pool', 'pool'], ['odd', { a: 1 }], ['attacking_zone', 'front']]), asAda)).toEqual([
      { name: 'Attacking zone', value: 'front' },
    ])
  })

  it('says who is being waited for, also for a concealed decision', () => {
    expect(waitingLine(gameHidden.view.scene.pending as PendingDecision, asAda)).toBe('Waiting for Grace: Set a command dial.')
  })
})

describe('eventSentence', () => {
  const GAMES = [gameCourse, gameOpponent, gameOver, gameFaceup, gameDialRevealed]
  const kinds = new Set(GAMES.flatMap((message) => message.view.scene.events.map((event) => event.kind)))

  it('has the fixtures\' event kinds to word', () => {
    expect([...kinds].sort()).toEqual(['damage_card_dealt', 'dial_revealed', 'dial_set', 'ship_destroyed'])
  })

  it('words the real face-up damage card of the fixture', () => {
    const scene = gameFaceup.view.scene
    const dealt = scene.events.find((event) => event.kind === 'damage_card_dealt')!
    expect(eventSentence(dealt, { scene, who: { you: 0, names: ['You', 'Grace'] } })).toBe(
      'Your Victory II-class Star Destroyer 1 was dealt a face-up damage card: structural damage.',
    )
  })

  it('words a dial set: with its command for your own, face down for the opponent\'s', () => {
    expect(eventSentence({ kind: 'dial_set', data: [3, 'repair'] }, asGrace)).toBe('Your Nebulon-B Escort Frigate 2: Repair dial set.')
    const hidden = eventSentence({ kind: 'dial_set', data: [0] }, asGrace)
    expect(hidden).toBe("Ada's Victory II-class Star Destroyer 1: a command dial set, face down.")
  })

  it('words a reveal, a destroyed ship, damage cards and a reshuffle', () => {
    expect(eventSentence({ kind: 'dial_revealed', data: [2, 'navigate'] }, asAda)).toBe("Grace's Nebulon-B Escort Frigate 1 revealed Navigate.")
    expect(eventSentence({ kind: 'ship_destroyed', data: [3] }, asAda)).toBe("Grace's Nebulon-B Escort Frigate 2 was destroyed.")
    expect(eventSentence({ kind: 'damage_card_dealt', data: [0, 'facedown'] }, asAda)).toBe(
      'Your Victory II-class Star Destroyer 1 was dealt a face-down damage card.',
    )
    expect(eventSentence({ kind: 'damage_card_dealt', data: [0, 'faceup', 'thruster_fissure'] }, asAda)).toBe(
      'Your Victory II-class Star Destroyer 1 was dealt a face-up damage card: thruster fissure.',
    )
    expect(eventSentence({ kind: 'deck_reshuffled', data: [0] }, asAda)).toBe('The damage deck was reshuffled.')
  })

  it('does not guess how a damage card lies when the face is not one it knows', () => {
    expect(eventSentence({ kind: 'damage_card_dealt', data: [0, 'sideways'] }, asAda)).toBe(
      'Your Victory II-class Star Destroyer 1 was dealt a damage card.',
    )
    expect(eventSentence({ kind: 'damage_card_dealt', data: [0] }, asAda)).toBe('Your Victory II-class Star Destroyer 1 was dealt a damage card.')
  })

  it('gives every real event of the fixtures a sentence', () => {
    for (const message of GAMES) {
      const wording: Wording = { scene: message.view.scene, who: { you: message.view.you, names: ['You', 'Grace'] } }
      for (const event of message.view.scene.events) expect(eventSentence(event, wording)).toMatch(/^[A-Z].*\.$/)
    }
  })

  it('falls back to a neutral line for an event it does not know, and never throws', () => {
    expect(eventSentence({ kind: 'squadron_scrambled', data: [1, 2] }, asAda)).toBe('Squadron scrambled.')
    expect(eventSentence({ kind: 'dial_set', data: null }, asAda)).toBe('Dial set.')
    expect(eventSentence({ kind: 'dial_revealed', data: ['x'] }, asAda)).toBe('Dial revealed.')
    expect(eventSentence({ kind: 'ship_destroyed', data: { ship: 1 } }, asAda)).toBe('Ship destroyed.')
    expect(eventSentence({} as SceneEvent, asAda)).toBe('Event.')
    expect(eventSentence(null as unknown as SceneEvent, asAda)).toBe('Event.')
  })
})

describe('logSentence (the battle log: view.log)', () => {
  const VIEWS: GameView[] = Object.values(fixtures as Record<string, unknown>)
    .map((message) => (message as { view?: GameView }).view)
    .filter((view): view is GameView => Array.isArray(view?.log))
  const line = (entry: object, wording = asAda) => logSentence({ round: 2, phase: 'ship', ...entry } as LogEntry, wording)
  const V1 = 'Your Victory II-class Star Destroyer 1'
  const N2 = "Grace's Nebulon-B Escort Frigate 2"

  it('words the round and its phases', () => {
    expect(line({ kind: 'round_started', round: 3 })).toBe('Round 3 began.')
    expect(line({ kind: 'phase_started', phase: 'command' })).toBe('Command phase.')
    expect(line({ kind: 'ship_activated', ship: 0 })).toBe(`${V1} activated.`)
  })

  it('words dials and command tokens; the opponent\'s dial has no command', () => {
    expect(line({ kind: 'dial_set', ship: 0, command: 'repair' })).toBe(`${V1}: Repair dial set.`)
    expect(line({ kind: 'dial_set', ship: 3 })).toBe(`${N2}: a command dial set, face down.`)
    expect(line({ kind: 'dial_revealed', ship: 3, command: 'navigate' })).toBe(`${N2} revealed Navigate.`)
    expect(line({ kind: 'command_resolved', ship: 0, command: 'concentrate_fire' })).toBe(`${V1} resolved Concentrate fire.`)
    expect(line({ kind: 'command_token_gained', ship: 0, command: 'navigate' })).toBe(`${V1} took a Navigate token.`)
    expect(line({ kind: 'command_token_spent', ship: 0, command: 'squadron' })).toBe(`${V1} spent a Squadron token.`)
    expect(line({ kind: 'command_token_discarded', ship: 0, command: 'repair' })).toBe(`${V1} discarded a Repair token (over its limit).`)
  })

  it('words moves', () => {
    expect(line({ kind: 'speed_changed', ship: 0, speed: 0, was: 1 })).toBe(`${V1} changed speed from 1 to 0.`)
    expect(line({ kind: 'ship_moved', ship: 3, speed: 2, from: [0, 0, 0], to: [1, 1, 1] })).toBe(`${N2} moved at speed 2.`)
  })

  it('words an attack from its declaration to the damage', () => {
    const declared = { kind: 'attack_declared', attacker: 3, attacking_zone: 'front', defender: 0, defending_zone: 'left', range: 'long', obstructed: false, attack_kind: 'ship' }
    expect(line(declared)).toBe(`${N2} attacked your Victory II-class Star Destroyer 1: front hull zone against left hull zone, at long range.`)
    expect(line({ ...declared, obstructed: true })).toMatch(/at long range, obstructed\.$/)
    const pool = [{ color: 'red', face: 'hit_hit' }, { color: 'red', face: 'blank' }, { color: 'blue', face: 'crit' }]
    expect(line({ kind: 'dice_rolled', attacker: 3, pool })).toBe(`${N2} rolled red hit + hit, red blank, blue crit.`)
    expect(line({ kind: 'dice_changed', attacker: 3, pool: pool.slice(1) })).toBe(`${N2}: the dice are now red blank, blue crit.`)
    expect(line({ kind: 'dice_changed', attacker: 3, pool: [] })).toBe(`${N2}: the dice are now no dice.`)
    expect(line({ kind: 'accuracy_spent', attacker: 0, defender: 3, token_index: 0, token_type: 'evade' })).toBe(
      `${V1} spent an accuracy: the evade token of Grace's Nebulon-B Escort Frigate 2 is locked.`,
    )
    expect(line({ kind: 'defense_token_spent', ship: 0, token_index: 2, token_type: 'redirect', state: 'exhausted' })).toBe(
      `${V1} spent a redirect token (now exhausted).`,
    )
    expect(line({ kind: 'defense_token_spent', ship: 0, token_index: 0, token_type: 'evade', state: 'discarded' })).toBe(
      `${V1} spent an evade token (now discarded).`,
    )
    expect(line({ kind: 'damage_totaled', attacker: 3, defender: 0, damage: 2 })).toBe(`${N2} deals 2 damage to your Victory II-class Star Destroyer 1.`)
    expect(line({ kind: 'damage_totaled', attacker: 3, defender: 0, damage: 1, was: 3 })).toMatch(/deals 1 damage to .* \(3 before the defense tokens\)\.$/)
  })

  it('says a salvo fires back, in the log and in the headings of its decisions', () => {
    const declared = { kind: 'attack_declared', attacker: 3, attacking_zone: 'rear', defender: 0, defending_zone: 'left', range: 'long', obstructed: false, attack_kind: 'salvo' }
    expect(line(declared)).toBe(`${N2} fires back at your Victory II-class Star Destroyer 1 (salvo): rear hull zone against left hull zone, at long range.`)
    const pending = gameDefenseToken.view.scene.pending as PendingDecision
    const attack = gameDefenseToken.view.scene.attack!
    const wording: Wording = { scene: { ...gameDefenseToken.view.scene, attack: { ...attack, kind: 'salvo' } }, who: { you: 0, names: ['You', 'Grace'] } }
    const usual = decisionTitle(pending, { ...wording, scene: gameDefenseToken.view.scene })
    expect(usual).not.toContain('salvo')
    const fires = `${sentence(shipOf(wording, attack.attacker))} fires back at ${shipOf(wording, attack.defender)} (salvo)`
    expect(decisionTitle(pending, wording)).toBe(`${fires}. ${usual}`)
  })

  it('words the end of an attack: the damage it did, and whether the defender was destroyed', () => {
    const ended = { kind: 'attack_ended', attacker: 3, attacking_zone: 'front', defender: 0, defending_zone: 'left', damage: 3, destroyed: false }
    expect(line(ended)).toBe(`${N2} finished its attack on your Victory II-class Star Destroyer 1: 3 damage.`)
    expect(line({ ...ended, damage: 0 })).toBe(`${N2} finished its attack on your Victory II-class Star Destroyer 1: no damage.`)
    expect(line({ ...ended, damage: 4, destroyed: true })).toBe(`${N2} finished its attack on your Victory II-class Star Destroyer 1: 4 damage, destroying it.`)
    expect(line({ ...ended, damage: 'x' })).toBe('Attack ended.')
  })

  it('words a defense token that changed other than by being spent', () => {
    const changed = { kind: 'defense_token_changed', ship: 0, token_index: 1, token_type: 'brace', state: 'ready', was: 'exhausted' }
    expect(line(changed)).toBe(`${V1} readied its brace token.`)
    expect(line({ ...changed, state: 'discarded', was: 'ready' })).toBe(`${V1}: its brace token is now discarded (was ready).`)
    expect(line({ ...changed, token_type: 3 })).toBe('Defense token changed.')
  })

  it('words shields, the hull and damage cards', () => {
    expect(line({ kind: 'shields_lost', ship: 0, zone: 'right', amount: 2, shields: 1, attack: true, redirected: true })).toBe(
      `${V1} lost 2 shields in the right hull zone (redirected): 1 left.`,
    )
    expect(line({ kind: 'shields_lost', ship: 0, zone: 'front', amount: 1, shields: 0, attack: true, redirected: false })).toBe(
      `${V1} lost 1 shield in the front hull zone: 0 left.`,
    )
    expect(line({ kind: 'shields_gained', ship: 0, zone: 'front', amount: 1, shields: 2 })).toBe(`${V1} recovered 1 shield in the front hull zone: now 2.`)
    expect(line({ kind: 'shields_moved', ship: 0, from_zone: 'rear', to_zone: 'front', amount: 1 })).toBe(
      `${V1} moved 1 shield from the rear hull zone to the front hull zone.`,
    )
    expect(line({ kind: 'hull_damaged', ship: 0, amount: 2, attack: true, zone: 'left' })).toBe(`${V1} took 2 damage cards through the left hull zone.`)
    expect(line({ kind: 'hull_damaged', ship: 0, amount: 1, attack: false })).toBe(`${V1} took 1 damage card.`)
    expect(line({ kind: 'damage_card_dealt', ship: 0, face: 'faceup', card: 'structural_damage' })).toBe(`${V1} was dealt a face-up damage card: structural damage.`)
    expect(line({ kind: 'damage_card_dealt', ship: 0, face: 'facedown' })).toBe(`${V1} was dealt a face-down damage card.`)
    expect(line({ kind: 'damage_card_dealt', ship: 0, face: 'sideways' })).toBe(`${V1} was dealt a damage card.`)
    expect(line({ kind: 'damage_card_discarded', ship: 0, face: 'faceup', card: 'thruster_fissure' })).toBe(`${V1} discarded a face-up damage card: thruster fissure.`)
    expect(line({ kind: 'ship_destroyed', ship: 3 })).toBe(`${N2} was destroyed.`)
  })

  it('words passes, the score, a timeout and the deck, for you and for the other player', () => {
    expect(line({ kind: 'pass_token_spent', player: 0 })).toBe('You passed, spending a pass token.')
    expect(line({ kind: 'pass_token_spent', player: 1 })).toBe('Grace passed, spending a pass token.')
    expect(line({ kind: 'score_changed', player: 0, score: 57, was: 0 })).toBe('Your score is now 57 (was 0).')
    expect(line({ kind: 'score_changed', player: 1, score: 9, was: 4 })).toBe("Grace's score is now 9 (was 4).")
    expect(line({ kind: 'time_ran_out', player: 0 })).toBe('Your time ran out.')
    expect(line({ kind: 'time_ran_out', player: 1 })).toBe("Grace's time ran out.")
    expect(line({ kind: 'time_ran_out' })).toBe('Time ran out.')
    expect(line({ kind: 'deck_reshuffled', deck: 0 })).toBe('The damage deck was reshuffled.')
    expect(line({ kind: 'event', event: 'squadron_scrambled', data: [1] })).toBe('Squadron scrambled.')
  })

  it('has a sentence of its own for every kind of line in the real logs of the fixtures', () => {
    const kinds = new Set<string>()
    for (const view of VIEWS) {
      const wording: Wording = { scene: view.scene, who: { you: view.you, names: ['Ada', 'Grace'].map((name, seat) => (seat === view.you ? 'You' : name)) } }
      for (const entry of view.log) {
        kinds.add(entry.kind)
        const text = logSentence(entry, wording)
        expect(text).toMatch(/^[A-Z].*\.$/)
        expect(text).not.toMatch(/_|\bship \d|undefined|null/)
        // Not the neutral line: the kind's own words.
        expect(text).not.toBe(`${sentence(entry.kind.replace(/_/g, ' '))}.`)
      }
    }
    expect(kinds.size).toBeGreaterThan(20)
    expect(kinds).toContain('attack_ended')
    expect(kinds).toContain('defense_token_changed')
  })

  it('falls back to a neutral line for a kind it does not know or a line that is not as expected, and never throws', () => {
    expect(line({ kind: 'squadron_scrambled', squadron: 4 })).toBe('Squadron scrambled.')
    expect(line({ kind: 'dial_revealed', ship: 'x' })).toBe('Dial revealed.')
    expect(line({ kind: 'dice_rolled', attacker: 0, pool: [{ color: 'red' }] })).toBe('Dice rolled.')
    expect(line({ kind: 'shields_lost', ship: 0 })).toBe('Shields lost.')
    expect(line({ kind: 'toString' })).toBe('ToString.')
    expect(line({ kind: 'event' })).toBe('Event.')
    expect(logSentence({} as LogEntry, asAda)).toBe('Event.')
    expect(logSentence(null as unknown as LogEntry, asAda)).toBe('Event.')
  })

  it('groups lines that follow each other and say the same', () => {
    const lines = ['A.', 'B.', 'B.', 'B.', 'A.', 'A.', 'C.']
    expect(groupRepeats(lines)).toEqual([
      { text: 'A.', count: 1 }, { text: 'B.', count: 3 }, { text: 'A.', count: 2 }, { text: 'C.', count: 1 },
    ])
    expect(groupRepeats([])).toEqual([])
  })
})

describe('squadrons in words', () => {
  /** Grace (you) flies Nebulon-Bs 1 and 2, Corran Horn 7, an X-wing 8 and a Y-wing 9; Ada a Victory 0 and 3 to 6. */
  const inFight: Wording = { scene: gameSquadronAttack.view.scene, who: { you: 1, names: ['Ada', 'You'] } }
  const said = (entry: object) => logSentence({ round: 2, phase: 'squadron', ...entry } as LogEntry, inFight)
  const asks = (kind: string, prompt: string, context: [string, unknown][] = []) =>
    decisionTitle(decision(kind, prompt, context), inFight)
  const words = (kind: string, fields: OptionFields, context: [string, unknown][] = []) =>
    optionLabel(decision(kind, kind, context), option(0, 'the_label', fields), inFight)
  const pendingOf = (message: { view: GameView }) => message.view.scene.pending as PendingDecision
  const TIE = "Ada's TIE Interceptor Squadron"

  it('names a squadron as a ship is named: its owner, and its number where there are several of its card', () => {
    expect(shipOf(inFight, 8)).toBe('your X-wing Squadron')
    expect(shipOf(inFight, 4)).toBe("Ada's Mandalorian Gauntlet Fighter 2")
    expect(shipTitle(inFight.scene, 7)).toBe('Corran Horn')
  })

  it('has a heading of its own for each of their decisions', () => {
    expect(asks('activate_squadron', 'x', [['activation', 1], ['of', 2]])).toBe('Activate a squadron (1 of 2)')
    expect(asks('command_squadron', 'x', [['ship', 2], ['left', 3]])).toBe(
      'Squadron command of your Nebulon-B Escort Frigate 2: activate a squadron (3 left)',
    )
    expect(asks('squadron_action', 'x', [['squadron', 8], ['by_command', false]])).toBe(
      'Choose what your X-wing Squadron does',
    )
    expect(asks('squadron_move', 'x', [['squadron', 8]])).toBe('Move your X-wing Squadron')
    expect(asks('overlapped_squadron', 'x', [['ship', 0]])).toBe(
      "Choose which squadron to place next beside Ada's Victory II-class Star Destroyer",
    )
    expect(asks('place_squadron', 'x', [['ship', 0], ['squadron', 5]])).toBe(
      `Place ${TIE} beside Ada's Victory II-class Star Destroyer`,
    )
    expect(asks('attack_target', 'target for squadron 8', [['attacker', 8], ['attacking_zone', null]])).toBe(
      'Choose a target for your X-wing Squadron',
    )
    expect(asks('reroll_dice', 'x', [['chosen', []], ['left', 2]])).toBe('Choose a die to reroll (2 left)')
    expect(asks('clear_raid_tokens', 'x', [['ship', 2]])).toBe(
      'Clear the raid tokens of your Nebulon-B Escort Frigate 2',
    )
    expect(asks('raid_command', 'x', [['attacker', 8], ['defender', 0]])).toBe(
      "Choose the command to block on Ada's Victory II-class Star Destroyer",
    )
    expect(asks('block_choice', 'spend_die_for_raid')).toBe('Choose the die to spend for a raid token')
  })

  it('words what each of their options does', () => {
    expect(words('activate_squadron', { kind: 'squadron', squadron: 8 })).toBe('Activate your X-wing Squadron')
    expect(words('command_squadron', { kind: 'squadron', squadron: 8 })).toBe('Activate your X-wing Squadron')
    expect(words('command_squadron', { kind: 'none' })).toBe('Activate no more')
    expect(words('overlapped_squadron', { kind: 'squadron', squadron: 5 })).toBe(`Place ${TIE}`)
    expect(words('attack_target', { kind: 'squadron', squadron: 5 })).toBe(TIE)
    expect(words('squadron_action', { kind: 'move' })).toBe('Move')
    expect(words('squadron_action', { kind: 'attack' })).toBe('Attack')
    expect(words('squadron_action', { kind: 'done' })).toBe('Do nothing')
    const at = inFight.scene.squadrons!.find((one) => one.uid === 8)!.centre
    const moved: [string, unknown][] = [['squadron', 8]]
    expect(words('squadron_move', { kind: 'spot', x: at[0], y: at[1] }, moved)).toBe('Stay where it is')
    expect(words('squadron_move', { kind: 'spot', x: at[0] + 9, y: at[1] }, moved)).toBe('A suggested spot')
    expect(words('clear_raid_tokens', { kind: 'choice', choice: 'dial' })).toBe('Discard the dial: clear them all')
    expect(words('clear_raid_tokens', { kind: 'command_token', command: 'navigate' })).toBe(
      'Discard the Navigate token: clear the Navigate raid token',
    )
    expect(words('clear_raid_tokens', { kind: 'done' })).toBe('Keep the raid tokens')
    expect(words('raid_command', { kind: 'command', command: 'repair' })).toBe('Block Repair')
    expect(words('reroll_dice', { kind: 'pool_die', die_index: 1 })).toBe('Blue die: hit')
    expect(words('reroll_dice', { kind: 'done' }, [['chosen', []]])).toBe('Reroll none')
    expect(words('reroll_dice', { kind: 'done' }, [['chosen', [1]]])).toBe('Choose no more: roll')
    expect(words('use_effect', { kind: 'entry', entry: 'keyword.counter', key: [] })).toBe('Counter (keyword)')
    expect(words('use_effect', { kind: 'entry', entry: 'squadron_obstacle.station', key: [] })).toBe(
      'Station: recover hull',
    )
  })

  it('says of the real decisions what they are about without an identifier or a number of the engine\'s', () => {
    for (const message of [
      gameSquadronChoice, gameSquadronAction, gameSquadronMove, gameSquadronPlace, gameSquadronAttack, gameRaidTokens,
    ]) {
      const pending = pendingOf(message)
      const wording: Wording = { scene: message.view.scene, who: { you: 1, names: ['Ada', 'You'] } }
      for (const label of [decisionTitle(pending, wording), ...optionLabels(pending, wording)])
        expect(label).not.toMatch(/_|\b(ship|squadron) \d|undefined|null/)
    }
    expect(decisionContext(pendingOf(gameSquadronChoice), inFight)).toEqual([])
    expect(decisionContext(pendingOf(gameSquadronAttack), inFight)).toEqual([
      { name: 'Attacker', value: "Ada's Mandalorian Gauntlet Fighter 2" },
      { name: 'Defender', value: 'Your Corran Horn' },
    ])
  })

  it('writes the battle log of what they do and suffer', () => {
    const X = 'Your X-wing Squadron'
    expect(said({ kind: 'squadron_activated', squadron: 8, by_command: false })).toBe(`${X} activated.`)
    expect(said({ kind: 'squadron_activated', squadron: 8, by_command: true })).toBe(
      `${X} activated, by a Squadron command.`,
    )
    expect(said({ kind: 'squadron_moved', squadron: 8, from: [1, 2], to: [3, 4] })).toBe(`${X} moved.`)
    expect(said({ kind: 'squadron_moved', squadron: 8, from: [1, 2], to: [1, 2] })).toBe(`${X} stayed where it was.`)
    expect(said({ kind: 'squadron_placed', squadron: 8, ship: 0, to: [1, 2] })).toBe(
      `${X} was placed beside Ada's Victory II-class Star Destroyer, which had moved onto it.`,
    )
    expect(said({ kind: 'squadron_damaged', squadron: 8, amount: 1, hull: 2 })).toBe(`${X} took 1 damage: hull 2 left.`)
    expect(said({ kind: 'squadron_recovered', squadron: 8, amount: 1, hull: 3 })).toBe(`${X} recovered 1 hull: now 3.`)
    expect(said({ kind: 'squadron_destroyed', squadron: 5, owner: 0, points: 11 })).toBe(
      `${TIE} was destroyed (11 points for you).`,
    )
    expect(said({ kind: 'squadron_destroyed', squadron: 8, owner: 1, points: 13 })).toBe(
      `${X} was destroyed (13 points for Ada).`,
    )
    expect(said({ kind: 'raid_token_gained', ship: 0, command: 'navigate' })).toBe(
      "Ada's Victory II-class Star Destroyer got a Navigate raid token: " +
        'it cannot resolve that command until it is cleared.',
    )
    expect(said({ kind: 'raid_tokens_cleared', ship: 2, commands: ['navigate', 'repair'] })).toBe(
      'Your Nebulon-B Escort Frigate 2 cleared its raid tokens: Navigate, Repair.',
    )
    const token = { squadron: 7, token_index: 0, token_type: 'brace' }
    expect(said({ kind: 'defense_token_spent', ...token, state: 'exhausted' })).toBe(
      'Your Corran Horn spent a brace token (now exhausted).',
    )
    expect(said({ kind: 'defense_token_changed', ...token, state: 'ready', was: 'exhausted' })).toBe(
      'Your Corran Horn readied its brace token.',
    )
  })

  it('writes an attack with no hull zone where there is none, and says what kind of attack it is', () => {
    const fight = { attacker: 8, attacking_zone: null, defender: 5, defending_zone: null }
    const attack = { kind: 'attack_declared', ...fight, range: 'close', obstructed: false, attack_kind: 'squadron' }
    expect(said(attack)).toBe(`Your X-wing Squadron attacked ${TIE}.`)
    expect(said({ ...attack, obstructed: true })).toBe(`Your X-wing Squadron attacked ${TIE}, obstructed.`)
    expect(said({ ...attack, attack_kind: 'counter' })).toBe(`Your X-wing Squadron struck back at ${TIE} (counter).`)
    expect(said({ ...attack, attack_kind: 'snipe' })).toBe(
      `Your X-wing Squadron attacked ${TIE} from farther away (snipe).`,
    )
    expect(said({ ...attack, defender: 0, defending_zone: 'front' })).toBe(
      "Your X-wing Squadron attacked Ada's Victory II-class Star Destroyer in its front hull zone.",
    )
    expect(said({ ...attack, attacker: 2, attacking_zone: 'left', attack_kind: 'ship', range: 'medium' })).toBe(
      `Your Nebulon-B Escort Frigate 2 attacked ${TIE} from its left hull zone, at medium range.`,
    )
    expect(said({ kind: 'attack_ended', ...fight, damage: 2, destroyed: true })).toBe(
      `Your X-wing Squadron finished its attack on ${TIE}: 2 damage, destroying it.`,
    )
    // Not as expected: nothing is guessed.
    expect(said({ ...attack, attacking_zone: undefined })).toBe('Attack declared.')
  })

  it('says in a heading that a counter is being resolved', () => {
    const scene = { ...inFight.scene, attack: { ...inFight.scene.attack!, kind: 'counter' } }
    expect(decisionTitle(pendingOf(gameSquadronAttack), { ...inFight, scene })).toBe(
      "Ada's Mandalorian Gauntlet Fighter 2 strikes back at your Corran Horn (counter). Spend a defense token",
    )
  })
})
