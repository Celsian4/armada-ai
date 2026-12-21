import { describe, expect, it } from 'vitest'

import { option } from '../testing/decisions'

import { gameCourse, gameDecision, gameDialRevealed, gameFaceup, gameHidden, gameOpponent, gameOver } from './fixtures'
import type { PendingDecision, SceneEvent } from './types'
import {
  type Wording,
  decisionContext,
  decisionTitle,
  eventSentence,
  optionLabel,
  optionShip,
  shipOf,
  shipTitle,
  waitingLine,
} from './wording'

/** Seat 0 (Ada) flies two Victories (ships 0, 1); seat 1 (Grace) three Nebulon-Bs (2, 3, 4). */
const scene = gameCourse.view.scene
const asGrace: Wording = { scene, who: { you: 1, names: ['Ada', 'You'] } }
const asAda: Wording = { scene, who: { you: 0, names: ['You', 'Grace'] } }
const label = (kind: string, text: string, wording = asGrace) => optionLabel({ kind }, option(0, text), wording)
const decision = (kind: string, prompt: string, context: [string, unknown][] = []): PendingDecision => ({
  type: 'decision', player: 1, kind, prompt, context, options: [], hidden: false, is_course: false, ship: null,
})

describe('ship names', () => {
  it('numbers ships of one card within a fleet', () => {
    expect(shipTitle(scene, 0)).toBe('Victory II-class Star Destroyer 1')
    expect(shipTitle(scene, 4)).toBe('Nebulon-B Escort Frigate 3')
    const alone = { ships: scene.ships.filter((ship) => ship.uid !== 1) }
    expect(shipTitle(alone, 0)).toBe('Victory II-class Star Destroyer')
  })

  it('names the owner as the reader knows them', () => {
    expect(shipOf(asGrace, 3)).toBe('your Nebulon-B Escort Frigate 2')
    expect(shipOf(asAda, 3)).toBe("Grace's Nebulon-B Escort Frigate 2")
    expect(shipOf(asAda, 99)).toBe('ship 99')
  })
})

describe('optionLabel', () => {
  it('words commands', () => {
    expect(label('set_dial', 'concentrate_fire')).toBe('Concentrate fire')
    expect(label('discard_command_token', 'navigate')).toBe('Navigate')
  })

  it('names the ship an option is about', () => {
    expect(label('activate_ship', 'activate ship 3')).toBe('Activate your Nebulon-B Escort Frigate 2')
    expect(label('attack_target', 'ship 1')).toBe("Ada's Victory II-class Star Destroyer 2")
    expect(optionShip(option(0, 'activate ship 3'))).toBe(3)
    expect(optionShip(option(1, 'pass (spend a pass token)'))).toBeNull()
  })

  it('words the one-word answers of use_command', () => {
    expect(['dial', 'token', 'both', 'not_now'].map((text) => label('use_command', text))).toEqual([
      'Spend the dial', 'Spend the token', 'Spend the dial and the token', 'Not now',
    ])
  })

  it('words a course: positive clicks turn left', () => {
    expect(label('course', '(0, -1, 2) left')).toBe('Joint 2: 1 right, joint 3: 2 left (tool on the left)')
    expect(label('course', '(0, 0) right')).toBe('Straight ahead (tool on the right)')
    expect(label('course', '() None')).toBe('Stay in place')
  })

  it('words every real course option of the fixture', () => {
    const pending = scene.pending as PendingDecision
    for (const option of pending.options!) expect(optionLabel(pending, option, asGrace)).toMatch(/^(Straight ahead|Joint \d)/)
  })

  it('words dice, prices, zones at range and amounts', () => {
    expect(label('block_choice', 'red hit_hit')).toBe('Red die: hit + hit')
    expect(label('block_choice', 'none')).toBe('None')
    expect(label('block_choice', 'right')).toBe('Right') // a hull zone asked the same way is not a die
    expect(label('remove_obstructed_die', 'blue')).toBe('Blue die')
    expect(label('spend_points', 'recover_shield (2)')).toBe('Recover shield (costs 2)')
    expect(label('spend_points', 'done')).toBe('Done')
    expect(label('defending_zone', 'right (long)')).toBe('Right hull zone, at long range')
    expect(label('change_speed', '2')).toBe('Speed 2')
    expect(label('redirect_amount', '1')).toBe('1 damage')
  })

  it('keeps the engine\'s words for anything else, tidied', () => {
    expect(label('use_effect', 'obstacle.station')).toBe('Obstacle: station')
    expect(label('dial_or_token', 'spend it for a repair token')).toBe('Spend it for a repair token')
    expect(label('attack_zone', 'no more attacks')).toBe('No more attacks')
    expect(label('a_kind_of_tomorrow', 'do_the_new_thing')).toBe('Do the new thing')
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

  it('uses the engine\'s prompt otherwise, with ships named', () => {
    expect(decisionTitle(decision('defending_zone', 'defending hull zone of ship 0'), asGrace)).toBe(
      "Defending hull zone of Ada's Victory II-class Star Destroyer 1",
    )
    expect(decisionTitle(decision('a_kind_of_tomorrow', 'pick_a_thing'), asGrace)).toBe('Pick a thing')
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
