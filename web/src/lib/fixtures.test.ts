/**
 * The examples in `fixtures/` are what the real server sent (tests/web/test_fixtures.py makes them and
 * checks they still have the server's structure). Each is declared with its type from `types.ts`, so
 * `npm run check` fails when the two disagree; here each message goes through the connection, to see
 * that it lands in the store the screens read it from.
 */
import { type Readable, get } from 'svelte/store'
import { afterEach, beforeEach, describe, expect, it } from 'vitest'

import { FakeSocket, installFakeSocket, removeFakeSocket } from '../testing/fakes'
import { type Connection, connect } from './connection'
import * as fixtures from './fixtures'
import { screenFor } from './screen'
import type { Catalog, Options, ServerMessage } from './types'

/** Every example of a server message with the store it belongs in and what that store then holds. */
const MESSAGES: [name: string, message: ServerMessage, store: (c: Connection) => Readable<unknown>, held: unknown][] = [
  ['lobbyOpen', fixtures.lobbyOpen, (c) => c.lobby, fixtures.lobbyOpen.lobby],
  ['lobbyFleets', fixtures.lobbyFleets, (c) => c.lobby, fixtures.lobbyFleets.lobby],
  ['lobbyWithBot', fixtures.lobbyWithBot, (c) => c.lobby, fixtures.lobbyWithBot.lobby],
  ['lobbySetup', fixtures.lobbySetup, (c) => c.lobby, fixtures.lobbySetup.lobby],
  ['lobbyPlaying', fixtures.lobbyPlaying, (c) => c.lobby, fixtures.lobbyPlaying.lobby],
  ['lobbyFinished', fixtures.lobbyFinished, (c) => c.lobby, fixtures.lobbyFinished.lobby],
  ['lobbyEndedByUpdate', fixtures.lobbyEndedByUpdate, (c) => c.lobby, fixtures.lobbyEndedByUpdate.lobby],
  ['setup', fixtures.setup, (c) => c.setup, fixtures.setup.setup],
  ['setupDone', fixtures.setupDone, (c) => c.setup, fixtures.setupDone.setup],
  ['gameDecision', fixtures.gameDecision, (c) => c.game, fixtures.gameDecision.view],
  ['gameFleetDecision', fixtures.gameFleetDecision, (c) => c.game, fixtures.gameFleetDecision.view],
  ['gameDialRevealed', fixtures.gameDialRevealed, (c) => c.game, fixtures.gameDialRevealed.view],
  ['gameFaceup', fixtures.gameFaceup, (c) => c.game, fixtures.gameFaceup.view],
  ['gameHidden', fixtures.gameHidden, (c) => c.game, fixtures.gameHidden.view],
  ['gameEffect', fixtures.gameEffect, (c) => c.game, fixtures.gameEffect.view],
  ['gameAttack', fixtures.gameAttack, (c) => c.game, fixtures.gameAttack.view],
  ['gameDefenseToken', fixtures.gameDefenseToken, (c) => c.game, fixtures.gameDefenseToken.view],
  ['gameAttackDamage', fixtures.gameAttackDamage, (c) => c.game, fixtures.gameAttackDamage.view],
  ['gameAttackTarget', fixtures.gameAttackTarget, (c) => c.game, fixtures.gameAttackTarget.view],
  ['gameSpeed', fixtures.gameSpeed, (c) => c.game, fixtures.gameSpeed.view],
  ['gameYaw', fixtures.gameYaw, (c) => c.game, fixtures.gameYaw.view],
  ['gameCourse', fixtures.gameCourse, (c) => c.game, fixtures.gameCourse.view],
  ['gameOpponent', fixtures.gameOpponent, (c) => c.game, fixtures.gameOpponent.view],
  ['gameOver', fixtures.gameOver, (c) => c.game, fixtures.gameOver.view],
  ['previewLegal', fixtures.previewLegal, (c) => c.preview, fixtures.previewLegal.result],
  ['previewIllegal', fixtures.previewIllegal, (c) => c.preview, fixtures.previewIllegal.result],
  ['previewUndrawable', fixtures.previewUndrawable, (c) => c.preview, fixtures.previewUndrawable.result],
  ['thinking', fixtures.thinking, (c) => c.thinking, fixtures.thinking.player],
  ['error', fixtures.error, (c) => c.lastError, fixtures.error.message],
  ['ended', fixtures.ended, (c) => c.ended, fixtures.ended.message],
  ['endedByUpdate', fixtures.endedByUpdate, (c) => c.ended, fixtures.endedByUpdate.message],
  ['summary', fixtures.summary, (c) => c.summary, fixtures.summary.summary],
]
const HTTP: { options: Options; optionsPlainBot: Options; catalog: Catalog } = {
  options: fixtures.options,
  optionsPlainBot: fixtures.optionsPlainBot,
  catalog: fixtures.catalog,
}
/** Examples that are everything one connection was sent, in order. */
const SEQUENCES: { finishedUnreplayable: ServerMessage[] } = { finishedUnreplayable: fixtures.finishedUnreplayable }

beforeEach(installFakeSocket)
afterEach(removeFakeSocket)

describe('what the real server sends', () => {
  it('every example is used here', () => {
    const used = [...MESSAGES.map(([name]) => name), ...Object.keys(HTTP), ...Object.keys(SEQUENCES)]
    expect(used.sort()).toEqual(Object.keys(fixtures).sort())
  })

  it('there is an example of every kind of server message', () => {
    const kinds: Record<ServerMessage['type'], true> = {
      lobby: true, setup: true, game: true, summary: true, ended: true, thinking: true, preview: true, error: true,
    }
    expect([...new Set(MESSAGES.map(([, message]) => message.type))].sort()).toEqual(Object.keys(kinds).sort())
  })

  it.each(MESSAGES)('%s lands in its store, as it was sent', (_name, message, store, held) => {
    const connection = connect('ABC234', 't')
    FakeSocket.last.open()
    expect(get(store(connection))).toBeNull()
    FakeSocket.last.receive(JSON.stringify(message)) // as text, the way it travels
    expect(get(store(connection))).toEqual(held)
    expect(held).not.toBeUndefined()
  })

  it('the examples say what their names say', () => {
    const { lobbyOpen, lobbyFleets, lobbyWithBot, gameDecision, gameHidden, gameCourse, gameOpponent, gameOver } = fixtures
    expect(screenFor(lobbyOpen.lobby, null)).toBe('lobby')
    expect(screenFor(lobbyFleets.lobby, null)).toBe('fleets')
    expect(lobbyFleets.lobby.problems.length).toBeGreaterThan(0)
    expect(lobbyFleets.lobby.seats.map((seat) => 'fleet' in seat)).toEqual([true, false]) // the opponent's is hidden
    expect(lobbyWithBot.lobby.seats.some((seat) => seat.is_bot && seat.bot !== null)).toBe(true)

    const pending = (message: typeof gameDecision) => {
      const found = message.view.scene.pending
      if (found?.type !== 'decision') throw new Error('no decision is pending')
      return found
    }
    // Your own decision: its options are there. Your own course: the tool's limits come with the view.
    expect(pending(gameDecision)).toMatchObject({ player: gameDecision.view.you, is_course: false })
    expect(pending(gameDecision).options?.length).toBeGreaterThan(0)
    expect(pending(gameCourse)).toMatchObject({ player: gameCourse.view.you, is_course: true })
    expect(gameCourse.view.course?.max_clicks.length).toBe(gameCourse.view.course?.speed)
    // The opponent's decision: no tool limits; a concealed one comes without its options.
    expect(pending(gameOpponent).player).not.toBe(gameOpponent.view.you)
    expect(gameOpponent.view.course).toBeUndefined()
    expect(gameOpponent.view.scene.trace).not.toBeNull()
    expect(pending(gameHidden)).toMatchObject({ hidden: true, options: null })
    expect(pending(gameHidden).player).not.toBe(gameHidden.view.you)
    expect(gameHidden.view.scene.ships.some((ship) => ship.dials === null)).toBe(true)
    expect(gameOver.view.scene).toMatchObject({ game_over: true, pending: null })
    expect(gameOver.view.scene.result).not.toBeNull()
    // A decision about one ship names it; one about which ship to take names none.
    expect(pending(gameDecision).ship).not.toBeNull()
    expect(pending(fixtures.gameFleetDecision)).toMatchObject({ player: fixtures.gameFleetDecision.view.you, ship: null })
    expect(fixtures.gameDialRevealed.view.scene.ships.some((ship) => ship.revealed_dial !== null)).toBe(true)
    expect(fixtures.gameFaceup.view.scene.ships.some((ship) => ship.faceup.length > 0)).toBe(true)

    expect(fixtures.lobbySetup.lobby.stage).toBe('setup')
    expect(fixtures.lobbyPlaying.lobby.stage).toBe('playing')
    expect(fixtures.lobbyFinished.lobby.stage).toBe('finished')
    expect(fixtures.lobbyEndedByUpdate.lobby.stage).toBe('ended_by_update')
    expect(screenFor(fixtures.lobbyEndedByUpdate.lobby, fixtures.endedByUpdate.message)).toBe('ended')
    expect(fixtures.lobbyFinished.lobby.seats.every((seat) => 'fleet' in seat)).toBe(true) // fleets are open once play begins
    expect(fixtures.lobbyOpen.lobby.seats.map((seat) => seat.host)).toEqual([true, false])
    expect(fixtures.setup.setup.next?.local.zones.length).toBe(fixtures.setup.setup.ships[0].zones.length)
    expect(fixtures.setupDone.setup).toMatchObject({ done: true, to_place: null, next: null })
    expect(fixtures.previewUndrawable.result).toMatchObject({ legal: false, planned: null, tool: [], actual: null })

    expect(fixtures.previewLegal.result).toMatchObject({ legal: true, reason: null })
    expect(fixtures.previewLegal.result.actual?.base.length).toBeGreaterThan(0)
    expect(fixtures.previewIllegal.result).toMatchObject({ legal: false, actual: null, option_index: null })
    expect(fixtures.previewIllegal.result.reason).toBeTruthy()
  })

  it('the options name what the lobby messages use', () => {
    const { options, catalog } = HTTP
    const { settings } = fixtures.lobbyFleets.lobby
    expect(options.rulesets.map((r) => r.id)).toContain(settings.ruleset)
    expect(options.factions[settings.ruleset].map((side) => side.id)).toEqual(catalog.fleet_rules[settings.ruleset].factions)
    expect(options.play_areas.presets.map((area) => area.name)).toContain(options.defaults.play_area)
    const bot = options.bots.find((b) => b.name === options.defaults.bot)
    expect(bot?.styles.map((s) => s.style)).toContain(options.defaults.bot_style)
    expect(catalog.cards.map((card) => card.id)).toEqual(expect.arrayContaining(fixtures.lobbyFleets.lobby.seats[0].fleet ?? []))
    // A default bot without play styles: there is no style to start from.
    const plain = HTTP.optionsPlainBot
    expect(plain.defaults.bot_style).toBeNull()
    expect(plain.bots.find((b) => b.name === plain.defaults.bot)?.styles).toEqual([])
  })

  it('a finished game that can no longer be replayed comes as its lobby and summary, with no game', () => {
    const connection = connect('ABC234', 't')
    FakeSocket.last.open()
    expect(SEQUENCES.finishedUnreplayable.map((message) => message.type)).toEqual(['lobby', 'summary'])
    for (const message of SEQUENCES.finishedUnreplayable) FakeSocket.last.receive(JSON.stringify(message))
    expect(get(connection.lobby)?.stage).toBe('finished')
    expect(get(connection.summary)?.finished).toBe(true)
    expect(get(connection.game)).toBeNull()
  })
})
