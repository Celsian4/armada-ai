import { fireEvent, render, screen, within } from '@testing-library/svelte'
import { get } from 'svelte/store'
import { afterEach, beforeEach, describe, expect, it } from 'vitest'

import { catalog as CATALOG, lobbyFleets, options as OPTIONS } from '../lib/fixtures'
import { connection, enter, leave, seat } from '../lib/session'
import type { CardInfo, Lobby as LobbyState, LobbySeat, Options } from '../lib/types'
import { FakeSocket, installFakeApi, installFakeSocket, removeFakeSocket, settle } from '../testing/fakes'
import Fleets from './Fleets.svelte'

const SEAT = { passcode: 'ABC234', token: 'secret-token' }
const RULESET = OPTIONS.default_ruleset
const [EMPIRE, REBELS] = CATALOG.fleet_rules[RULESET].factions
const of = (faction: string): CardInfo[] => CATALOG.cards.filter((card) => card.faction === faction)
const DESTROYER = of(EMPIRE)[0]
const CORVETTE = of(REBELS)[0]
const LIMIT = DESTROYER.points * 2 + 1

const person = (name: string, isYou: boolean, more: Partial<LobbySeat> = {}): LobbySeat => ({
  taken: true, name, is_you: isYou, is_bot: false, bot: null, faction: '', ready: false, ships: 0, points: 0,
  ...(isYou ? { fleet: [] } : {}),
  ...more,
})
const mine = (faction: string, fleet: CardInfo[], more: Partial<LobbySeat> = {}): LobbySeat =>
  person('Ada', true, {
    faction, fleet: fleet.map((card) => card.id), ships: fleet.length, points: fleet.reduce((sum, card) => sum + card.points, 0), ...more,
  })

function lobbyOf(seats: LobbySeat[], more: Partial<LobbyState> = {}): LobbyState {
  return {
    passcode: SEAT.passcode,
    stage: 'fleets',
    settings: { ruleset: RULESET, points_limit: LIMIT, play_area: 'wide' },
    seats,
    is_host: seats[0].is_you,
    problems: [],
    ...more,
  }
}
const asHost = (own: LobbySeat, more: Partial<LobbyState> = {}) => lobbyOf([own, person('Grace', false)], more)

const say = async (state: LobbyState) => {
  FakeSocket.last.receive({ type: 'lobby', lobby: state })
  await settle()
}

async function fleets(state: LobbyState, { open = true, options = OPTIONS }: { open?: boolean; options?: Options } = {}) {
  installFakeApi({ '/catalog': { status: 200, body: CATALOG }, '/options': { status: 200, body: options } })
  enter(SEAT)
  render(Fleets, { connection: get(connection)! })
  if (open) FakeSocket.last.open()
  await say(state)
}

const sent = () => FakeSocket.last.sent.map((text) => JSON.parse(text))
const button = (name: string | RegExp) => screen.getByRole<HTMLButtonElement>('button', { name })
const press = (name: string | RegExp) => fireEvent.click(button(name))
const fleetList = () => within(screen.getByRole('list', { name: 'Your fleet' })).queryAllByRole('listitem').map((item) => item.textContent?.replace(/\s+/g, ' ').trim())
const add = (card: CardInfo) => press(`Add ${card.name} to fleet`)
const remove = (card: CardInfo) => press(`Remove one ${card.name}`)

beforeEach(installFakeSocket)
afterEach(() => {
  leave()
  removeFakeSocket()
})

describe('Fleets', () => {
  it('asks for a side first and offers the sides of the game\'s rules', async () => {
    await fleets(asHost(person('Ada', true)))
    const sides = within(screen.getByRole('group', { name: 'Your side' }))
    expect(sides.getByRole('button', { name: EMPIRE })).toBeTruthy()
    expect(sides.getByRole('button', { name: REBELS })).toBeTruthy()
    expect(screen.queryByRole('button', { name: /to fleet$/ })).toBeNull()
    expect(button('Ready').disabled).toBe(true)

    await press(REBELS)
    expect(sent()).toEqual([{ type: 'fleet', faction: REBELS, cards: [] }])
  })

  it('calls a side by the name the server gives it and sends its id', async () => {
    const renamed: Options = {
      ...OPTIONS,
      factions: { ...OPTIONS.factions, [RULESET]: [{ id: EMPIRE, name: 'Northern Fleet' }, { id: REBELS, name: 'Southern Fleet' }] },
    }
    const opponent = person('Grace', false, { faction: REBELS })
    await fleets(lobbyOf([mine(EMPIRE, []), opponent]), { options: renamed })
    expect(button('Northern Fleet').getAttribute('aria-pressed')).toBe('true')
    expect(screen.getByRole('list', { name: 'Ships of the Northern Fleet' })).toBeTruthy()
    expect(within(screen.getByRole('region', { name: 'Your opponent' })).getByText('Southern Fleet')).toBeTruthy()
    expect(document.body.textContent).not.toContain(EMPIRE)
    await press('Southern Fleet')
    expect(sent()).toEqual([{ type: 'fleet', faction: REBELS, cards: [] }])
  })

  it('shows what the real server sent for this stage', async () => {
    await fleets(lobbyFleets.lobby)
    const held = lobbyFleets.lobby.seats[0]
    expect(fleetList().length).toBe(new Set(held.fleet).size)
    const listed = within(screen.getByRole('list', { name: 'What is wrong with your fleet' })).getAllByRole('listitem')
    expect(listed.map((item) => item.textContent?.trim())).toEqual(lobbyFleets.lobby.problems)
    expect(button('Ready').disabled).toBe(true)
  })

  it('offers only the chosen side\'s cards, with their points', async () => {
    await fleets(asHost(mine(REBELS, [])))
    const offered = within(screen.getByRole('list', { name: `Ships of the ${REBELS}` }))
    expect(offered.getAllByRole('listitem').length).toBe(of(REBELS).length)
    for (const card of of(REBELS)) {
      expect(offered.getByRole('button', { name: new RegExp(`^${card.name}`) })).toBeTruthy()
      expect(offered.getAllByText(new RegExp(`${card.points} points`)).length).toBeGreaterThan(0)
    }
    for (const card of of(EMPIRE)) expect(screen.queryByText(card.name)).toBeNull()
  })

  it('opens the card of the ship that is picked', async () => {
    await fleets(asHost(mine(REBELS, [])))
    const [first, second] = of(REBELS)
    expect(screen.getByRole('heading', { name: first.name })).toBeTruthy()
    await press(new RegExp(`^${second.name}`))
    expect(screen.getByRole('heading', { name: second.name })).toBeTruthy()
    expect(screen.queryByRole('heading', { name: first.name })).toBeNull()
  })

  it('test_add_remove_updates_list', async () => {
    await fleets(asHost(mine(EMPIRE, [])))
    expect(fleetList()).toEqual([])
    expect(button(`Remove one ${DESTROYER.name}`).disabled).toBe(true)

    await add(DESTROYER)
    expect(sent()).toEqual([{ type: 'fleet', faction: EMPIRE, cards: [DESTROYER.id] }])
    expect(fleetList()).toEqual([`1 × ${DESTROYER.name} ${DESTROYER.points} points`])

    await add(DESTROYER) // before the server has answered the first one
    expect(sent().at(-1)).toEqual({ type: 'fleet', faction: EMPIRE, cards: [DESTROYER.id, DESTROYER.id] })
    await say(asHost(mine(EMPIRE, [DESTROYER]))) // the answer to the first: the second is not lost
    expect(fleetList()).toEqual([`2 × ${DESTROYER.name} ${DESTROYER.points * 2} points`])
    await say(asHost(mine(EMPIRE, [DESTROYER, DESTROYER])))
    expect(screen.getByText(`${LIMIT - DESTROYER.points * 2} points left`)).toBeTruthy()

    await remove(DESTROYER)
    expect(sent().at(-1)).toEqual({ type: 'fleet', faction: EMPIRE, cards: [DESTROYER.id] })
    expect(fleetList()).toEqual([`1 × ${DESTROYER.name} ${DESTROYER.points} points`])
  })

  it('shows the fleet the server holds (after a reload)', async () => {
    await fleets(asHost(mine(REBELS, [CORVETTE, CORVETTE])))
    expect(fleetList()).toEqual([`2 × ${CORVETTE.name} ${CORVETTE.points * 2} points`])
    expect(button(REBELS).getAttribute('aria-pressed')).toBe('true')
    expect(button(EMPIRE).getAttribute('aria-pressed')).toBe('false')
  })

  it('goes over the limit when asked, and says so', async () => {
    await fleets(asHost(mine(EMPIRE, [DESTROYER, DESTROYER])))
    await add(DESTROYER)
    expect(sent().at(-1).cards.length).toBe(3)
    expect(screen.getByText(`${DESTROYER.points * 3 - LIMIT} points over the limit`)).toBeTruthy()
  })

  it('test_ready_disabled_with_server_problems', async () => {
    const problems = ['The fleet costs 999 points; the limit is 1.', 'Another thing the server says.']
    await fleets(asHost(mine(EMPIRE, [DESTROYER]), { problems }))
    const listed = within(screen.getByRole('list', { name: 'What is wrong with your fleet' })).getAllByRole('listitem')
    expect(listed.map((item) => item.textContent?.trim())).toEqual(problems)
    expect(button('Ready').disabled).toBe(true)

    await say(asHost(mine(EMPIRE, [DESTROYER])))
    expect(screen.queryByRole('list', { name: 'What is wrong with your fleet' })).toBeNull()
    expect(button('Ready').disabled).toBe(false)
  })

  it('ready is not offered for an empty fleet or while not connected', async () => {
    await fleets(asHost(mine(EMPIRE, [])))
    expect(button('Ready').disabled).toBe(true)
    leave()
    removeFakeSocket()
    installFakeSocket()
    document.body.innerHTML = ''
    await fleets(asHost(mine(EMPIRE, [DESTROYER])), { open: false })
    expect(button('Ready').disabled).toBe(true)
  })

  it('ready sends ready and can be taken back', async () => {
    await fleets(asHost(mine(EMPIRE, [DESTROYER])))
    await press('Ready')
    expect(sent()).toEqual([{ type: 'ready', ready: true }])

    await say(asHost(mine(EMPIRE, [DESTROYER], { ready: true })))
    expect(screen.getByText(/You are ready/)).toBeTruthy()
    expect(screen.queryByRole('button', { name: 'Ready' })).toBeNull()
    await press('Not ready')
    expect(sent().at(-1)).toEqual({ type: 'ready', ready: false })
  })

  it('switching side with an empty fleet sends the new side at once', async () => {
    await fleets(asHost(mine(EMPIRE, [])))
    await press(REBELS)
    expect(sent()).toEqual([{ type: 'fleet', faction: REBELS, cards: [] }])
    expect(screen.getByRole('list', { name: `Ships of the ${REBELS}` })).toBeTruthy()
  })

  it('switching side asks first when there is a fleet, then empties it', async () => {
    await fleets(asHost(mine(EMPIRE, [DESTROYER])))
    await press(REBELS)
    expect(sent()).toEqual([])
    expect(screen.getByText(/empties your fleet/)).toBeTruthy()

    await press('Keep my fleet')
    expect(sent()).toEqual([])
    expect(fleetList().length).toBe(1)

    await press(REBELS)
    await press(`Switch to the ${REBELS}`)
    expect(sent()).toEqual([{ type: 'fleet', faction: REBELS, cards: [] }])
    expect(fleetList()).toEqual([])
    expect(screen.queryByText(/empties your fleet/)).toBeNull()
  })

  it('the opponent line shows progress only, never card names', async () => {
    // Even if a fleet were in the message (the server leaves it out), the panel does not draw it.
    const opponent = person('Grace', false, { faction: REBELS, ships: 2, points: CORVETTE.points * 2, fleet: [CORVETTE.id, CORVETTE.id] })
    await fleets(lobbyOf([mine(EMPIRE, [DESTROYER]), opponent]))
    const panel = screen.getByRole('region', { name: 'Your opponent' })
    expect(within(panel).getByText('Grace')).toBeTruthy()
    expect(within(panel).getByText(REBELS)).toBeTruthy()
    expect(within(panel).getByText(`Building a fleet: 2 ships, ${CORVETTE.points * 2} points so far`)).toBeTruthy()
    for (const card of CATALOG.cards) expect(panel.textContent).not.toContain(card.name)
    expect(document.body.textContent).not.toContain(CORVETTE.name)

    await say(lobbyOf([mine(EMPIRE, [DESTROYER]), { ...opponent, ships: 1, points: CORVETTE.points, ready: true }]))
    expect(within(panel).getByText(`Ready: 1 ship, ${CORVETTE.points} points`)).toBeTruthy()
  })

  it('an opponent who has not chosen a side yet', async () => {
    await fleets(asHost(mine(EMPIRE, [])))
    const panel = within(screen.getByRole('region', { name: 'Your opponent' }))
    expect(panel.getByText('Has not chosen a side yet')).toBeTruthy()
  })

  it('the host can remove the other player, a guest cannot', async () => {
    await fleets(asHost(mine(EMPIRE, [])))
    await press('Remove Grace')
    expect(sent()).toEqual([{ type: 'remove_player', seat: 1 }])

    leave()
    removeFakeSocket()
    installFakeSocket()
    document.body.innerHTML = ''
    await fleets(lobbyOf([person('Grace', false), mine(EMPIRE, [])]))
    expect(screen.queryByRole('button', { name: /^Remove (Grace|Ada)$/ })).toBeNull()
  })

  it('shows the server\'s refusal, and acting again clears it', async () => {
    await fleets(asHost(mine(EMPIRE, [DESTROYER])))
    await add(DESTROYER)
    FakeSocket.last.receive({ type: 'error', message: 'A fleet can have at most 1 cards.' })
    await settle()
    expect(screen.getByRole('alert').textContent).toContain('A fleet can have at most 1 cards.')
    expect(fleetList()).toEqual([`1 × ${DESTROYER.name} ${DESTROYER.points} points`]) // back to what the server holds

    await add(DESTROYER)
    expect(screen.queryByRole('alert')).toBeNull()
  })

  it('nothing changes while not connected', async () => {
    await fleets(asHost(mine(EMPIRE, [DESTROYER])), { open: false })
    expect(button(`Add ${DESTROYER.name} to fleet`).disabled).toBe(true)
    expect(button(REBELS).disabled).toBe(true)
    expect(sent()).toEqual([])
  })

  it('leave goes home', async () => {
    await fleets(asHost(mine(EMPIRE, [])))
    await press('Leave game')
    expect(get(seat)).toBeNull()
  })
})
