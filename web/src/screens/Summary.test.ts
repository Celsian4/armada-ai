import { fireEvent, render, screen, within } from '@testing-library/svelte'
import { get } from 'svelte/store'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { CHART_COLOURS, SEND_PENDING_MS, TEXT } from '../config'
import { figure } from '../lib/chart'
import {
  gameOver, gameSquadronAttack, lobbyFinished, options as OPTIONS, summary as SUMMARY, summarySquadrons,
} from '../lib/fixtures'
import { connection, enter, leave } from '../lib/session'
import type { Lobby as LobbyState, Summary as Stats } from '../lib/types'
import { FakeSocket, installFakeApi, installFakeSocket, removeFakeSocket, settle } from '../testing/fakes'
import REPLAY from '../testing/replay'
import Summary from './Summary.svelte'

const SEAT = { passcode: lobbyFinished.lobby.passcode, token: 'secret-token' }
const STATS = SUMMARY.summary
/** The finished game's lobby as seat `you` reads it: Ada (seat 0, Empire) against Grace (seat 1, Rebels). */
function lobbyOf(you: number, factions?: string[]): LobbyState {
  const lobby = lobbyFinished.lobby
  return {
    ...lobby,
    is_host: you === 0,
    seats: lobby.seats.map((seat, index) => ({ ...seat, is_you: index === you, faction: factions?.[index] ?? seat.faction })),
  }
}

interface Shown {
  you?: number
  factions?: string[]
  stats?: Stats
  /** Whether the finished game itself can still be shown (it cannot once its rules have changed). */
  game?: boolean
  open?: boolean
}

async function summary({ you = 0, factions, stats = STATS, game = true, open = true }: Shown = {}) {
  const requests = installFakeApi({ '/options': { status: 200, body: OPTIONS }, '/replay': { status: 200, body: REPLAY } })
  enter(SEAT)
  const rendered = render(Summary, { connection: get(connection)! })
  if (open) FakeSocket.last.open()
  FakeSocket.last.receive({ type: 'lobby', lobby: lobbyOf(you, factions) })
  if (game) FakeSocket.last.receive({ type: 'game', view: { ...gameOver.view, you }, clock: null })
  FakeSocket.last.receive({ type: 'summary', summary: stats })
  await settle()
  return { ...rendered, requests }
}

const sent = () => FakeSocket.last.sent.map((text) => JSON.parse(text))
const button = (name: string | RegExp) => screen.getByRole<HTMLButtonElement>('button', { name })
const chart = (name: 'score' | 'damage') => document.querySelector<HTMLElement>(`[data-chart="${name}"]`)!
const tile = (label: string) => document.querySelector<HTMLElement>(`[data-tile="${label}"]`)!
/** An element's words, with every run of blanks as one. */
const words = (element: Element | null | undefined) => (element?.textContent ?? '').replace(/\s+/g, ' ').trim()
const sum = (values: number[]) => values.reduce((total, value) => total + value, 0)
const dealtBy = (player: number, stats = STATS) => sum(stats.damage_by_unit.filter((unit) => unit.player === player).map((unit) => unit.damage))
const cells = (table: HTMLElement) => [...table.querySelectorAll('tbody tr')].map((row) => [...row.children].map((cell) => cell.textContent!.trim()))

beforeEach(installFakeSocket)
afterEach(() => {
  leave()
  removeFakeSocket()
})

describe('the result', () => {
  it('test_summary_headline_names_winner: the winner is named by their seat\'s name, and the reader is told they won', async () => {
    await summary({ you: STATS.winner })
    expect(words(document.querySelector('[data-headline]'))).toContain('You won')
    expect(screen.getByText(`Ada (you) beat Grace by ${STATS.margin} points.`)).toBeTruthy()
    expect(words(screen.getByRole('heading', { level: 1 }))).toContain('After the battle')
  })

  it('tells the loser they lost, and still names the winner', async () => {
    await summary({ you: 1 - STATS.winner })
    expect(words(document.querySelector('[data-headline]'))).toContain('You lost')
    expect(screen.getByText(`Ada beat Grace (you) by ${STATS.margin} points.`)).toBeTruthy()
  })

  it('shows each player\'s final score beside their name and side', async () => {
    await summary()
    const scores = screen.getByLabelText('Final score')
    lobbyFinished.lobby.seats.forEach((seat, player) => {
      const block = within(scores).getByText(seat.name).closest('div')!
      expect(words(block)).toContain(String(STATS.scores[player]))
      expect(words(block)).toContain(seat.faction)
    })
  })

  it('says so when the scores are level or the margin is not the difference of the scores', async () => {
    const { unmount } = await summary({ stats: { ...STATS, scores: [40, 40], margin: 0, winner: 1 } })
    expect(words(document.querySelector('[data-headline]'))).toContain('You lost')
    expect(screen.getByText('Grace beat Ada (you) on the tie-break: the scores are level.')).toBeTruthy()
    unmount()
    leave()
    await summary({ stats: { ...STATS, scores: [400, 0], margin: 310 } })
    expect(screen.getByText('Ada (you) beat Grace with a margin of victory of 310.')).toBeTruthy()
  })

  it('waits for the summary without inventing a result', async () => {
    installFakeApi({ '/options': { status: 200, body: OPTIONS } })
    enter(SEAT)
    render(Summary, { connection: get(connection)! })
    FakeSocket.last.open()
    FakeSocket.last.receive({ type: 'lobby', lobby: lobbyOf(0) })
    await settle()
    expect(screen.getAllByRole('status').map(words)).toContain('The result is being worked out…')
    expect(document.querySelector('[data-headline]')).toBeNull()
    expect(document.querySelector('[data-chart]')).toBeNull()
  })
})

describe('the figures', () => {
  it('every figure is the summary\'s: damage dealt, ships lost and damage stopped, per player', async () => {
    await summary()
    const pair = (label: string) => [...tile(label).querySelectorAll('dd')].map((figureOf) => figureOf.textContent!.trim())
    expect(pair('Damage dealt by ships')).toEqual([0, 1].map((player) => String(dealtBy(player))))
    expect(pair('Ships lost')).toEqual([0, 1].map((player) => String(STATS.ships_lost.filter((ship) => ship.player === player).length)))
    expect(pair('Damage stopped by defense tokens')).toEqual(STATS.damage_stopped.map(String))
    expect([...tile('Ships lost').querySelectorAll('dt')].map((name) => name.textContent!.trim())).toEqual(['You', 'Grace'])
  })

  it('dice luck is the damage rolled against the average for those dice, with one sentence saying what that means', async () => {
    await summary()
    const luck = tile('Dice luck')
    STATS.dice.forEach((dice, player) => {
      const off = dice.actual - dice.expected
      expect(off).not.toBe(0)
      expect(words(luck.querySelectorAll('dd')[player])).toContain(`${figure(Math.abs(off))} ${off > 0 ? 'over' : 'under'}`)
      expect(words(luck)).toContain(`${dice.actual} damage rolled, ${figure(dice.expected)} on average.`)
    })
    expect(words(luck)).toContain(TEXT.diceLuck)
    expect(TEXT.diceLuck.match(/[.!?]/g)).toHaveLength(1) // one sentence
  })

  it('dice that came out as the average, and no dice at all, are said as that', async () => {
    await summary({ stats: { ...STATS, dice: [{ player: 0, actual: 5, expected: 5.04 }, { player: 1, actual: 0, expected: 0 }] } })
    const [mine, theirs] = tile('Dice luck').querySelectorAll('dd')
    expect(words(mine)).toContain('Average')
    expect(words(theirs)).toContain('No dice')
    expect(words(tile('Dice luck'))).toContain('Grace rolled no attack dice.')
  })

  it('names the ships lost as the table does, with the round, in the order they were lost', async () => {
    await summary()
    const lines = [...tile('Ships lost').querySelectorAll('p')].map((line) => line.textContent)
    // The server calls them "Nebulon-B Escort Frigate (2)", "(3)" and, with no number, the first; the table numbers all three.
    expect(lines).toEqual(["Round 2: Grace's Nebulon-B Escort Frigate 2.", "Round 4: Grace's Nebulon-B Escort Frigate 3.", "Round 4: Grace's Nebulon-B Escort Frigate 1."])
  })

  it('finds each lost ship by its uid, not by its name', async () => {
    const renamed = { ...STATS, ships_lost: STATS.ships_lost.map((ship) => ({ ...ship, name: 'A ship' })) }
    await summary({ stats: renamed })
    const lines = [...tile('Ships lost').querySelectorAll('p')].map((line) => line.textContent)
    expect(lines).toEqual(["Round 2: Grace's Nebulon-B Escort Frigate 2.", "Round 4: Grace's Nebulon-B Escort Frigate 3.", "Round 4: Grace's Nebulon-B Escort Frigate 1."])
  })

  it('without the game, ships keep the names the summary gives them', async () => {
    await summary({ game: false })
    expect(words(tile('Ships lost'))).toContain("Round 2: Grace's Nebulon-B Escort Frigate (2).")
  })
})

describe('the score chart', () => {
  it('has a legend naming both players, and each line ends in its last value', async () => {
    await summary()
    const legend = within(chart('score')).getByRole('list', { name: 'Players' })
    expect([...legend.querySelectorAll('li')].map((item) => item.textContent)).toEqual(['You', 'Grace'])
    const ends = [...chart('score').querySelectorAll('[data-end]')].map((label) => label.textContent!.replace(/\s+/g, ' ').trim())
    expect(ends).toEqual(STATS.points_by_round.map((points, player) => `${points.at(-1)}${['You', 'Grace'][player]}`))
  })

  it('tells the players apart by the shape of their mark, not by colour alone', async () => {
    await summary()
    const [first, second] = [...chart('score').querySelectorAll<SVGGElement>('[data-series]')]
    expect(first.dataset.marker).toBe('square')
    expect(second.dataset.marker).toBe('disc')
    expect(first.style.getPropertyValue('--mark')).toBe(`var(${CHART_COLOURS.empire})`)
    expect(second.style.getPropertyValue('--mark')).toBe(`var(${CHART_COLOURS.rebels})`)
    expect(chart('score').querySelector('polyline.dashed')).toBeNull()
    const keys = [...chart('score').querySelectorAll<SVGElement>('.legend [data-marker]')].map((key) => key.dataset.marker)
    expect(keys).toEqual(['square', 'disc'])
  })

  it.each(['Rebel Alliance', 'Galactic Empire'])('two players on the same side (%s) do not share a colour', async (side) => {
    await summary({ factions: [side, side] })
    for (const name of ['score', 'damage'] as const) {
      const marks = [...chart(name).querySelectorAll<HTMLElement>('[style*="--mark"]')].map((mark) => mark.style.getPropertyValue('--mark'))
      const players = [...new Set(marks)].filter(Boolean)
      expect(players).toHaveLength(2)
    }
    const [first, second] = [...chart('score').querySelectorAll<SVGGElement>('[data-series]')]
    expect(first.querySelector('polyline')!.classList.contains('dashed')).toBe(false)
    expect(second.querySelector('polyline')!.classList.contains('dashed')).toBe(true)
    expect(second.dataset.marker).not.toBe(first.dataset.marker)
    expect(second.style.getPropertyValue('--mark')).toBe(`var(${CHART_COLOURS.other})`)
  })

  it('no text wears a player\'s colour: only marks do', async () => {
    await summary()
    for (const text of chart('score').querySelectorAll('text')) expect(text.closest('[data-series]')?.querySelector('text') === text ? text.getAttribute('fill') : null).toBeNull()
    for (const text of document.querySelectorAll<HTMLElement>('text, li, dt, dd, p, h2, h3, td, th')) expect(text.style.color).toBe('')
  })

  it('a round in focus, or under the pointer, lists every player\'s score; the arrow keys go from round to round', async () => {
    await summary()
    const rounds = [...chart('score').querySelectorAll<SVGElement>('[data-round]')]
    expect(rounds).toHaveLength(STATS.rounds)
    expect(rounds.filter((round) => round.getAttribute('tabindex') === '0')).toHaveLength(1) // one tab stop
    expect(chart('score').querySelector('[data-tooltip]')).toBeNull()

    await fireEvent.pointerEnter(rounds[1])
    const note = () => chart('score').querySelector<HTMLElement>('[data-tooltip]')!
    expect(words(note())).toContain('Round 2')
    expect([...note().querySelectorAll('li')].map((line) => line.textContent)).toEqual(
      STATS.points_by_round.map((points, player) => `${points[1]}${['You', 'Grace'][player]}`),
    )
    await fireEvent.pointerLeave(chart('score').querySelector('.plot > svg')!)
    expect(chart('score').querySelector('[data-tooltip]')).toBeNull()

    rounds[2].focus()
    await settle()
    expect(words(note())).toContain('Round 3')
    await fireEvent.keyDown(rounds[2], { key: 'ArrowRight' })
    expect(document.activeElement).toBe(rounds[3])
    expect(words(note())).toContain('Round 4')
    await fireEvent.keyDown(rounds[3], { key: 'Home' })
    expect(document.activeElement).toBe(rounds[0])
    await fireEvent.keyDown(rounds[0], { key: 'Escape' })
    expect(chart('score').querySelector('[data-tooltip]')).toBeNull()
    // The same words are each round's name for a screen reader.
    expect(rounds[1].getAttribute('aria-label')).toBe(`Round 2: You ${STATS.points_by_round[0][1]}, Grace ${STATS.points_by_round[1][1]}.`)
  })

  it('test_chart_has_table_fallback: the score chart can be read as a table of the same numbers', async () => {
    await summary()
    await fireEvent.click(within(chart('score')).getByRole('button', { name: 'Show as a table' }))
    const table = within(chart('score')).getByRole('table', { name: 'Score, round by round' })
    expect([...table.querySelectorAll('thead th')].map((head) => head.textContent)).toEqual(['Round', 'You', 'Grace'])
    expect(cells(table)).toEqual(
      Array.from({ length: STATS.rounds }, (_, round) => [`Round ${round + 1}`, ...STATS.points_by_round.map((points) => String(points[round]))]),
    )
    expect(chart('score').querySelector('.plot')).toBeNull()
    await fireEvent.click(within(chart('score')).getByRole('button', { name: 'Show the chart' }))
    expect(chart('score').querySelector('table')).toBeNull()
    expect(chart('score').querySelector('polyline')).not.toBeNull()
  })
})

describe('the damage chart', () => {
  const rows = () => [...chart('damage').querySelectorAll<HTMLElement>('[data-row]')]

  it('has a bar for every ship, named as on the table, ending in its number, grouped by owner', async () => {
    await summary()
    const groups = within(chart('damage')).getAllByRole('group')
    expect(groups.map((group) => group.querySelector('h3')!.textContent!.replace(/\s+/g, ' ').trim())).toEqual([
      `Your ships ${dealtBy(0)} dealt`,
      `Grace's ships ${dealtBy(1)} dealt`,
      `Obstacles and collisions ${sum(STATS.other_damage)} taken`,
    ])
    const shown = rows().map((row) => [row.querySelector('.name')!.textContent, words(row.querySelector('.value')).replace(/^damage:\s*/, '')])
    expect(shown).toEqual([
      ['Victory II-class Star Destroyer 1', '3'], ['Victory II-class Star Destroyer 2', '1'],
      ['Nebulon-B Escort Frigate 1', '1'], ['Nebulon-B Escort Frigate 2', '0'], ['Nebulon-B Escort Frigate 3', '0'],
      ['To your ships', String(STATS.other_damage[0])], ["To Grace's ships", String(STATS.other_damage[1])],
    ])
    expect(shown.slice(0, 5).map(([, value]) => Number(value))).toEqual(STATS.damage_by_unit.map((unit) => unit.damage))
  })

  it('bars share one scale, and a ship that dealt nothing has no bar', async () => {
    await summary()
    const most = Math.max(...STATS.damage_by_unit.map((unit) => unit.damage), ...STATS.other_damage)
    const widths = rows().map((row) => row.querySelector<HTMLElement>('[data-bar]')?.style.width ?? null)
    const values = [...STATS.damage_by_unit.map((unit) => unit.damage), ...STATS.other_damage]
    values.forEach((value, index) => {
      if (value === 0) expect(widths[index]).toBeNull()
      else expect(parseFloat(widths[index]!)).toBeCloseTo((100 * value) / most)
    })
  })

  it('damage no ship dealt is shown where the damage is, so the totals add up', async () => {
    await summary()
    expect(STATS.other_damage.some((damage) => damage > 0)).toBe(true)
    const took = [0, 1].map((player) => dealtBy(1 - player) + STATS.other_damage[player])
    expect(words(chart('damage'))).toContain(`In all, your ships took ${took[0]} damage and Grace's ships took ${took[1]} damage.`)
    expect(words(tile('Damage dealt by ships'))).toContain('Damage from obstacles and collisions is counted in the chart below.')
  })

  it('says so when obstacles and collisions did one side no damage', async () => {
    await summary({ stats: { ...STATS, other_damage: [5, 0] } })
    const last = rows().at(-1)!
    await fireEvent.pointerEnter(last)
    expect(words(last.querySelector('[data-tooltip]'))).toContain("did 0 damage to Grace's ships.")
  })

  it('leaves the group out when all damage came from attacks', async () => {
    await summary({ stats: { ...STATS, other_damage: [0, 0] } })
    expect(within(chart('damage')).getAllByRole('group')).toHaveLength(2)
    expect(tile('Damage dealt by ships').querySelector('p')).toBeNull()
  })

  it('a row in focus, or under the pointer, says what it is in a sentence; the arrow keys go from row to row', async () => {
    await summary()
    const all = rows()
    expect(all.filter((row) => row.tabIndex === 0)).toHaveLength(1)
    await fireEvent.pointerEnter(all[0])
    expect(words(all[0].querySelector('[data-tooltip]'))).toContain('Your Victory II-class Star Destroyer 1 dealt 3 damage. 75% of this group.')
    await fireEvent.pointerLeave(all[0].parentElement!.closest('.groups')!)
    expect(chart('damage').querySelector('[data-tooltip]')).toBeNull()
    all[0].focus()
    await fireEvent.keyDown(all[0], { key: 'ArrowDown' })
    expect(document.activeElement).toBe(all[1])
    await settle()
    expect(words(all[1].querySelector('[data-tooltip]'))).toContain('Your Victory II-class Star Destroyer 2 dealt 1 damage.')
    await fireEvent.keyDown(all[1], { key: 'End' })
    expect(document.activeElement).toBe(all.at(-1))
    await settle()
    expect(words(all.at(-1)!.querySelector('[data-tooltip]'))).toContain("Obstacles and collisions did 2 damage to Grace's ships.")
    expect(chart('damage').querySelectorAll('[data-tooltip]')).toHaveLength(1)
  })

  it('test_chart_has_table_fallback: the damage chart can be read as a table of the same numbers', async () => {
    await summary()
    await fireEvent.click(within(chart('damage')).getByRole('button', { name: 'Show as a table' }))
    const table = within(chart('damage')).getByRole('table', { name: 'Damage dealt by each ship' })
    const rowsOf = cells(table)
    expect(rowsOf).toHaveLength(STATS.damage_by_unit.length + STATS.other_damage.length)
    expect(rowsOf[0]).toEqual(['Your ships', 'Victory II-class Star Destroyer 1', '3'])
    expect(rowsOf.at(-2)).toEqual(['Obstacles and collisions', 'To your ships', String(STATS.other_damage[0])])
    expect(rowsOf.map((row) => Number(row[2]))).toEqual([...STATS.damage_by_unit.map((unit) => unit.damage), ...STATS.other_damage])
    expect(chart('damage').querySelector('[data-row]')).toBeNull()
  })
})

describe('what next', () => {
  it('rematch sends one message, however often it is pressed, until the server answers', async () => {
    await summary()
    await fireEvent.click(button('Rematch'))
    await fireEvent.click(button('Rematch'))
    expect(sent()).toEqual([{ type: 'rematch' }])
    expect(button('Rematch').disabled).toBe(true)
    FakeSocket.last.receive({ type: 'error', message: 'A rematch can start once this game is over.' })
    await settle()
    expect(words(screen.getByRole('alert'))).toContain('A rematch can start once this game is over.')
    expect(button('Rematch').disabled).toBe(false)
  })

  it('rematch can be asked again when no answer came', async () => {
    await summary()
    await fireEvent.click(button('Rematch'))
    await vi.advanceTimersByTimeAsync(SEND_PENDING_MS)
    await fireEvent.click(button('Rematch'))
    expect(sent()).toEqual([{ type: 'rematch' }, { type: 'rematch' }])
  })

  it('rematch is off while the page is not connected, and says what it does', async () => {
    await summary({ open: false })
    expect(button('Rematch').disabled).toBe(true)
    expect(screen.getByText(TEXT.rematch)).toBeTruthy()
  })

  it('a summary without its game offers no replay and says why in one line', async () => {
    await summary({ game: false })
    expect(screen.queryByRole('button', { name: 'Watch the replay' })).toBeNull()
    expect(words(document.querySelector('[data-no-replay]'))).toContain(TEXT.noReplay)
    expect(words(document.querySelector('[data-headline]'))).toContain('You won')
    expect(button('Rematch').disabled).toBe(false)
  })

  it('with the game, the replay is offered and no such line is shown', async () => {
    await summary()
    expect(button('Watch the replay').disabled).toBe(false)
    expect(document.querySelector('[data-no-replay]')).toBeNull()
  })

  it('"Watch the replay" swaps the summary for the replay and back, with one heading and the focus following', async () => {
    const { requests } = await summary()
    await fireEvent.click(button('Watch the replay'))
    await settle()
    expect(screen.getAllByRole('heading', { level: 1 })).toHaveLength(1)
    expect(words(screen.getByRole('heading', { level: 1 }))).toContain('Replay')
    expect(document.activeElement).toBe(screen.getByRole('heading', { level: 1 }))
    expect(document.querySelector('[data-chart]')).toBeNull()
    expect(requests.filter((request) => request.path === '/replay')).toEqual([{ path: '/replay', body: SEAT }])
    await settle()
    expect(words(document.querySelector('[data-step]'))).toContain(`Step 1 of ${REPLAY.steps.length}`)

    await fireEvent.click(button('Back to the summary'))
    await settle()
    expect(words(screen.getByRole('heading', { level: 1 }))).toContain('After the battle')
    expect(document.activeElement).toBe(button('Watch the replay'))
    expect(sent()).toEqual([]) // the replay is this screen's own view: the server's stage is not touched
  })

  it('the replay is asked for once: watching again shows the one already fetched', async () => {
    const { requests } = await summary()
    for (let time = 0; time < 2; time++) {
      await fireEvent.click(button('Watch the replay'))
      await settle()
      await settle()
      expect(words(document.querySelector('[data-step]'))).toContain(`Step 1 of ${REPLAY.steps.length}`)
      await fireEvent.click(button('Back to the summary'))
      await settle()
    }
    expect(requests.filter((request) => request.path === '/replay')).toHaveLength(1)
  })

  it('leave goes home', async () => {
    await summary()
    await fireEvent.click(button('Leave game'))
    expect(get(connection)).toBeNull()
  })
})

describe('ships with names', () => {
  /** The finished game with one ship named, as the server sends it: in the scene's titles and in the figures. */
  function named(uid: number, name: string) {
    const rename = <T extends { uid: number; name: string }>(rows: T[]) =>
      rows.map((row) => (row.uid === uid ? { ...row, name } : row))
    const { scene } = gameOver.view
    const ships = scene.ships.map((ship) => (ship.uid === uid ? { ...ship, given_name: name, title: name } : ship))
    return {
      stats: { ...STATS, damage_by_unit: rename(STATS.damage_by_unit), ships_lost: rename(STATS.ships_lost) },
      view: { ...gameOver.view, scene: { ...scene, ships } },
    }
  }

  it('says the name in the chart and among the ships lost, with the game shown and without it', async () => {
    const { uid } = STATS.ships_lost[0]
    const { stats, view } = named(uid, '<b>Tantive IV</b>')
    for (const game of [true, false]) {
      await summary({ stats, game: false })
      if (game) FakeSocket.last.receive({ type: 'game', view, clock: null })
      await settle()
      expect(words(chart('damage'))).toContain('<b>Tantive IV</b>')
      expect(words(tile('Ships lost'))).toContain('<b>Tantive IV</b>.')
      expect(document.querySelector('.after b')).toBeNull()
      leave()
      removeFakeSocket()
      installFakeSocket()
      document.body.innerHTML = ''
    }
  })
})

describe('squadrons in the figures', () => {
  const WITH = summarySquadrons.summary
  const labels = () => [...document.querySelectorAll('[data-tile]')].map((one) => one.getAttribute('data-tile'))
  /** The words of the page for this summary; the game itself is there when `view` is. */
  async function read(stats: Stats, view: typeof gameOver.view | null = null) {
    await summary({ stats, game: false })
    if (view) FakeSocket.last.receive({ type: 'game', view: { ...view, you: 0 }, clock: null })
    await settle()
    return words(document.querySelector('.after'))
  }

  it('shows how many each side lost and the points for them', async () => {
    await read(WITH, gameSquadronAttack.view)
    const values = (label: string) => [...tile(label).querySelectorAll('dd')].map((one) => one.textContent)
    expect(values('Squadrons lost')).toEqual(WITH.squadrons_lost!.map(String))
    expect(values('Points from squadrons')).toEqual(WITH.points_from_squadrons!.map(String))
    expect(labels()).toContain('Damage dealt in attacks')
    expect(words(chart('score'))).toContain('Points for destroyed enemy ships and squadrons, added up over the rounds.')
    expect(words(chart('damage'))).toContain('In all, your fleet took')
  })

  it('shows them where the game itself can no longer be shown', async () => {
    await read(WITH)
    expect(labels()).toContain('Squadrons lost')
  })

  it('is word for word as before in a game without squadrons, and for a summary older than they are', async () => {
    const now = await read(STATS, gameOver.view)
    expect(now).not.toMatch(/squadron/i)
    expect(labels()).toEqual(['Damage dealt by ships', 'Dice luck', 'Ships lost', 'Damage stopped by defense tokens'])
    expect(now).toContain('Points for destroyed enemy ships, added up over the rounds.')
    expect(now).toContain("Shields removed and damage cards dealt by each ship's attacks.")
    leave()
    document.body.innerHTML = ''
    const older = structuredClone(STATS)
    delete older.squadrons_lost
    delete older.points_from_squadrons
    expect(await read(older, gameOver.view)).toBe(now)
  })
})
