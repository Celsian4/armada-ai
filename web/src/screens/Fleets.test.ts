import { fireEvent, render, screen, within } from '@testing-library/svelte'
import { get } from 'svelte/store'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { SEND_PENDING_MS, SIDE_TONES, TEXT, sideColour } from '../config'
import { catalog as CATALOG, lobbyFleets, options as OPTIONS } from '../lib/fixtures'
import { connection, enter, leave, seat } from '../lib/session'
import type { Catalog, Lobby as LobbyState, LobbySeat, Options, ShipCardInfo, SquadronCardInfo } from '../lib/types'
import { FakeSocket, installFakeApi, installFakeSocket, removeFakeSocket, settle } from '../testing/fakes'
import Fleets from './Fleets.svelte'

const SEAT = { passcode: 'ABC234', token: 'secret-token' }
const RULESET = OPTIONS.default_ruleset
const [EMPIRE, REBELS] = CATALOG.fleet_rules[RULESET].factions
const SHIP_CARDS = CATALOG.cards.filter((card) => card.kind === 'ship')
const of = (faction: string): ShipCardInfo[] => SHIP_CARDS.filter((card) => card.faction === faction)
const DESTROYER = of(EMPIRE)[0]
const CORVETTE = of(REBELS)[0]
const LIMIT = DESTROYER.points * 2 + 1
/** What a ship is called while the cards are not known. */
const CARD_ID = DESTROYER.id

const person = (name: string, isYou: boolean, more: Partial<LobbySeat> = {}): LobbySeat => ({
  taken: true, name, is_you: isYou, host: false, is_bot: false, bot: null, faction: '', ready: false, ships: 0, squadron_count: 0, points: 0,
  ...(isYou ? { fleet: [], squadrons: [] } : {}),
  ...more,
})
const mine = (faction: string, fleet: ShipCardInfo[], more: Partial<LobbySeat> = {}): LobbySeat =>
  person('Ada', true, {
    faction, fleet: fleet.map((card) => card.id), names: fleet.map(() => ''), ships: fleet.length, points: fleet.reduce((sum, card) => sum + card.points, 0), ...more,
  })

function lobbyOf(seats: LobbySeat[], more: Partial<LobbyState> = {}): LobbyState {
  return {
    passcode: SEAT.passcode,
    stage: 'fleets',
    settings: { ruleset: RULESET, points_limit: LIMIT, play_area: 'wide', features: {}, move_seconds: null },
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

/** `offer`: the server's answer to what it offers, when a test has it come later. */
async function fleets(
  state: LobbyState,
  { open = true, options = OPTIONS, catalog = CATALOG, offer }: { open?: boolean; options?: Options; catalog?: Catalog; offer?: Promise<Response> } = {},
) {
  installFakeApi({ '/catalog': { status: 200, body: catalog }, '/options': { status: 200, body: options } })
  if (offer) {
    const answer = fetch
    vi.stubGlobal('fetch', (url: string) => (url.endsWith('/options') ? offer : answer(url)))
  }
  enter(SEAT)
  render(Fleets, { connection: get(connection)! })
  if (open) FakeSocket.last.open()
  await say(state)
}

const sent = () => FakeSocket.last.sent.map((text) => JSON.parse(text))
const button = (name: string | RegExp) => screen.getByRole<HTMLButtonElement>('button', { name })
const press = (name: string | RegExp) => fireEvent.click(button(name))
const fleetLines = () => within(screen.getByRole('list', { name: 'Your fleet' })).queryAllByRole('listitem')
/** The fleet list as the player reads it: each line's ship, its points and the name in its field. */
const fleetList = () =>
  fleetLines().map((line) => {
    const said = line.textContent!.replace(/\s+/g, ' ').trim()
    const field = within(line).getByRole<HTMLInputElement>('textbox')
    const [, ship, points] = /^(.*) (\d+) points/.exec(said)!
    return `${ship}, ${points} points: ${field.value}`
  })
/** The lines of a fleet of one card's ships, by their names. */
const rows = (card: ShipCardInfo, ...names: string[]) =>
  names.map((name, index) => `${card.name}${names.length > 1 ? ` ${index + 1}` : ''}, ${card.points} points: ${name}`)
const field = (ship: string) => screen.getByRole<HTMLInputElement>('textbox', { name: `Name for ${ship}` })
/** Type a name and leave the field (or press Enter): a browser says `change` for both. */
async function type(ship: string, name: string): Promise<void> {
  await fireEvent.input(field(ship), { target: { value: name } })
  await fireEvent.change(field(ship))
}
const add = (card: ShipCardInfo) => press(`Add ${card.name} to fleet`)
const remove = (card: ShipCardInfo) => press(`Remove one ${card.name}`)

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
    expect(sent()).toEqual([{ type: 'fleet', faction: REBELS, cards: [], names: [] }])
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
    expect(sent()).toEqual([{ type: 'fleet', faction: REBELS, cards: [], names: [] }])
  })

  it('shows what the real server sent for this stage', async () => {
    await fleets(lobbyFleets.lobby)
    const held = lobbyFleets.lobby.seats[0]
    expect(fleetList().length).toBe(held.fleet!.length)
    const listed = within(screen.getByRole('list', { name: 'What is wrong with your fleet' })).getAllByRole('listitem')
    expect(listed.map((item) => item.textContent?.trim())).toEqual(lobbyFleets.lobby.problems)
    expect(button('Ready').disabled).toBe(true)
  })

  it('offers only the chosen side\'s cards, with their points', async () => {
    await fleets(asHost(mine(REBELS, [])))
    const offered = within(screen.getByRole('list', { name: `Ships of the ${REBELS}` }))
    expect(offered.getAllByRole('button', { name: /to fleet$/ }).length).toBe(of(REBELS).length)
    for (const card of of(REBELS)) {
      expect(offered.getByRole('button', { name: new RegExp(`^${card.name} ?${card.size} ship`, 'i') })).toBeTruthy() // "Mark I" is not "Mark II"
      expect(offered.getAllByText(new RegExp(`${card.points} points`)).length).toBeGreaterThan(0)
    }
    for (const card of of(EMPIRE)) expect(screen.queryByText(card.name)).toBeNull()
  })

  const card = (id: string, faction: string, hull: string, more: Partial<ShipCardInfo> = {}): ShipCardInfo =>
    ({ ...CORVETTE, id, name: id, faction, hull_id: hull, art: hull, ...more })
  const REPUBLIC = 'Galactic Republic'
  const HULLS = [
    card('alpha one', REPUBLIC, 'alpha'),
    card('beta one', REPUBLIC, 'beta', { flotilla: true }),
    card('alpha two', REPUBLIC, 'alpha'),
    card('beta two', REPUBLIC, 'beta', { flotilla: true }),
    card('gamma one', EMPIRE, 'gamma'),
  ]
  const FOUR: Catalog = {
    cards: HULLS,
    fleet_rules: {
      [RULESET]: { ...CATALOG.fleet_rules[RULESET], factions: [EMPIRE, REBELS, REPUBLIC, 'Separatist Alliance'], max_flotillas: 2 },
    },
    damage_cards: {},
  }

  it('without squadrons in the game offers the ships of a side alone, with no tabs', async () => {
    await fleets(asHost(mine(REPUBLIC, [])))
    const list = screen.getByRole('list', { name: `Ships of the ${REPUBLIC}` })
    expect(within(list).getAllByRole('button', { name: /to fleet$/ })).toHaveLength(of(REPUBLIC).length)
    const squadron = CATALOG.cards.find((card) => card.kind === 'squadron' && card.faction === REPUBLIC)!
    expect(screen.queryByText(squadron.name)).toBeNull()
    expect(screen.queryByRole('tablist')).toBeNull()
  })

  describe('without squadrons reads as it did before there were any', () => {
    const NO_SQUADRONS = { ...CATALOG, cards: SHIP_CARDS }
    const featured = (on: boolean) => {
      const state = asHost(mine(EMPIRE, [DESTROYER]))
      return { ...state, settings: { ...state.settings, features: { squadrons: on } } }
    }
    it.each([
      ['the switch is off', featured(false), CATALOG],
      ['no squadron cards are on offer', featured(true), NO_SQUADRONS],
    ])('when %s', async (_why, state, catalog) => {
      await fleets(state, { catalog })
      expect(screen.getByRole('region', { name: 'Your fleet and the ships you can add' })).toBeTruthy()
      expect(screen.getByText('Their ships stay hidden until both fleets are ready.')).toBeTruthy()
      expect(screen.queryByRole('tab')).toBeNull()
      // But for what a ship's card has always said: its Squadron value and its dice against squadrons.
      const read = document.body.textContent!.replace(/\s+/g, ' ').replaceAll(/Squadron ?\d|Against squadrons/g, '')
      expect(read).not.toMatch(/squadron/i)
    })

    it('while it asks for the cards', async () => {
      await fleets(featured(false), { offer: new Promise(() => undefined) })
      expect(screen.getByText('Asking the game server which ships can be played…')).toBeTruthy()
    })
  })

  it('groups a side\'s cards under their hull, each addable, and shows only that side', async () => {
    await fleets(asHost(mine(REPUBLIC, [])), { catalog: FOUR })
    const list = screen.getByRole('list', { name: `Ships of the ${REPUBLIC}` })
    const groups = [...list.querySelectorAll<HTMLElement>('[data-hull]')]
    expect(groups.map((group) => group.dataset.hull)).toEqual(['alpha', 'beta'])
    for (const group of groups) {
      expect(group.querySelectorAll('.silhouette').length).toBe(1) // one drawing for the hull
      const names = within(group).getAllByRole('button', { name: /to fleet$/ }).map((add) => add.textContent?.replace(/\s+/g, ' ').trim())
      expect(names).toEqual([`Add ${group.dataset.hull} one to fleet`, `Add ${group.dataset.hull} two to fleet`])
    }
    expect(screen.queryByText('gamma one')).toBeNull()
    for (const one of HULLS.filter((held) => held.faction === REPUBLIC)) {
      await add(one)
      expect(sent().at(-1).cards).toContain(one.id)
    }
  })

  it('marks a flotilla with the word and says the flotilla limit', async () => {
    await fleets(asHost(mine(REPUBLIC, [])), { catalog: FOUR })
    const about = (name: string) => button(new RegExp(`^${name}`)).textContent
    expect(about('beta one')).toContain('Flotilla')
    expect(about('alpha one')).not.toContain('Flotilla')
    expect(screen.getByText(/at most 2 flotillas/)).toBeTruthy()
  })

  it('says no flotilla limit when the rules have none', async () => {
    await fleets(asHost(mine(REBELS, [])))
    expect(screen.queryByText(/at most \d+ flotillas/)).toBeNull()
  })

  it('each of the four sides has a colour of its own', async () => {
    await fleets(asHost(mine(REPUBLIC, [])), { catalog: FOUR })
    const factions = FOUR.fleet_rules[RULESET].factions
    expect(new Set(factions.map(sideColour)).size).toBe(factions.length)
    for (const faction of factions) expect(SIDE_TONES[faction]).toBeTruthy()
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
    expect(sent()).toEqual([{ type: 'fleet', faction: EMPIRE, cards: [DESTROYER.id], names: [''] }])
    expect(fleetList()).toEqual(rows(DESTROYER, ''))

    await add(DESTROYER) // before the server has answered the first one
    expect(sent().at(-1)).toEqual({ type: 'fleet', faction: EMPIRE, cards: [DESTROYER.id, DESTROYER.id], names: ['', ''] })
    await say(asHost(mine(EMPIRE, [DESTROYER]))) // the answer to the first: the second is not lost
    expect(fleetList()).toEqual(rows(DESTROYER, '', ''))
    await say(asHost(mine(EMPIRE, [DESTROYER, DESTROYER])))
    expect(screen.getByText(`${LIMIT - DESTROYER.points * 2} points left`)).toBeTruthy()

    await remove(DESTROYER)
    expect(sent().at(-1)).toEqual({ type: 'fleet', faction: EMPIRE, cards: [DESTROYER.id], names: [''] })
    expect(fleetList()).toEqual(rows(DESTROYER, ''))
  })

  it('an answer to an older change is told from news of the opponent by the order of what was sent', async () => {
    const withOpponent = (fleet: ShipCardInfo[], ships: number) =>
      lobbyOf([mine(EMPIRE, fleet), person('Grace', false, { faction: REBELS, ships, points: CORVETTE.points * ships })])
    const one = rows(DESTROYER, '')
    await fleets(withOpponent([DESTROYER], 0))
    await add(DESTROYER)
    await remove(DESTROYER)
    expect(sent().map((message) => message.cards.length)).toEqual([2, 1])
    expect(fleetList()).toEqual(one)

    await say(withOpponent([DESTROYER], 1)) // the opponent added a ship: the server has not seen either change yet
    expect(fleetList()).toEqual(one)
    expect(button('Ready').disabled).toBe(true)
    await say(withOpponent([DESTROYER, DESTROYER], 1)) // the answer to the first change
    expect(fleetList()).toEqual(one)
    expect(screen.getByText(`${LIMIT - DESTROYER.points} points left`)).toBeTruthy()
    expect(button('Ready').disabled).toBe(true)
    await say(withOpponent([DESTROYER], 1)) // the answer to the second
    expect(fleetList()).toEqual(one)
    expect(button('Ready').disabled).toBe(false)
  })

  it('goes back to the server\'s fleet when no answer comes', async () => {
    await fleets(asHost(mine(EMPIRE, [DESTROYER])))
    await add(DESTROYER)
    expect(fleetList()).toEqual(rows(DESTROYER, '', ''))
    vi.advanceTimersByTime(SEND_PENDING_MS)
    await settle()
    expect(fleetList()).toEqual(rows(DESTROYER, ''))
    expect(button('Ready').disabled).toBe(false)
  })

  it('does not show the older fleet\'s problems while a change is being checked', async () => {
    const problems = ['The fleet costs 999 points; the limit is 1.']
    const wrong = () => screen.queryByRole('list', { name: 'What is wrong with your fleet' })
    await fleets(asHost(mine(EMPIRE, [DESTROYER, DESTROYER, DESTROYER]), { problems }))
    expect(wrong()).toBeTruthy()
    expect(screen.queryByText(/Checking your fleet/)).toBeNull()

    await remove(DESTROYER)
    expect(wrong()).toBeNull()
    expect(document.body.textContent).not.toContain(problems[0])
    expect(screen.getByText(/Checking your fleet/)).toBeTruthy()
    expect(button('Ready').disabled).toBe(true)

    await say(asHost(mine(EMPIRE, [DESTROYER, DESTROYER]), { problems }))
    expect(within(wrong()!).getAllByRole('listitem').length).toBe(1)
    expect(screen.queryByText(/Checking your fleet/)).toBeNull()
  })

  it('lists two problems that read the same', async () => {
    const problems = ['Too many of one ship.', 'Too many of one ship.']
    await fleets(asHost(mine(EMPIRE, [DESTROYER]), { problems }))
    expect(within(screen.getByRole('list', { name: 'What is wrong with your fleet' })).getAllByRole('listitem').length).toBe(2)
  })

  it('shows the fleet the server holds (after a reload)', async () => {
    await fleets(asHost(mine(REBELS, [CORVETTE, CORVETTE])))
    expect(fleetList()).toEqual(rows(CORVETTE, '', ''))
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

  it('says what move timer the game has', async () => {
    const state = asHost(mine(EMPIRE, []))
    await fleets({ ...state, settings: { ...state.settings, move_seconds: 120 } })
    expect(screen.getByText(/Move timer: 2 minutes/)).toBeTruthy()
    await say(state)
    expect(screen.getByText(/Move timer: Off/)).toBeTruthy()
  })

  it('ready and not ready are one button, so keyboard focus stays on it', async () => {
    await fleets(asHost(mine(EMPIRE, [DESTROYER])))
    const ready = button('Ready')
    // The label says what a press does; a pressed state beside it would read "Not ready, pressed" when ready.
    expect(ready.hasAttribute('aria-pressed')).toBe(false)
    ready.focus()
    await fireEvent.click(ready)
    await say(asHost(mine(EMPIRE, [DESTROYER], { ready: true })))
    expect(button('Not ready')).toBe(ready)
    expect(ready.hasAttribute('aria-pressed')).toBe(false)
    expect(screen.getByText(/You are ready/).getAttribute('role')).toBe('status')
    expect(document.activeElement).toBe(ready)

    await fireEvent.click(ready)
    await say(asHost(mine(EMPIRE, [DESTROYER])))
    expect(button('Ready')).toBe(ready)
    expect(document.activeElement).toBe(ready)
  })

  it('a second press of ready before the answer sends nothing more', async () => {
    await fleets(asHost(mine(EMPIRE, [DESTROYER])))
    await press('Ready')
    await press('Ready')
    expect(sent()).toEqual([{ type: 'ready', ready: true }])
  })

  it('switching side with an empty fleet sends the new side at once', async () => {
    await fleets(asHost(mine(EMPIRE, [])))
    await press(REBELS)
    expect(sent()).toEqual([{ type: 'fleet', faction: REBELS, cards: [], names: [] }])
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
    expect(sent()).toEqual([{ type: 'fleet', faction: REBELS, cards: [], names: [] }])
    expect(fleetList()).toEqual([])
    expect(screen.queryByText(/empties your fleet/)).toBeNull()
  })

  it('the question about switching side takes keyboard focus and gives it back to the side', async () => {
    await fleets(asHost(mine(EMPIRE, [DESTROYER])))
    button(REBELS).focus()
    await press(REBELS)
    await settle()
    const question = screen.getByRole('group', { name: 'Switch side' })
    // Focus lands on the answer that loses nothing, not on the one that empties the fleet.
    expect(document.activeElement).toBe(button('Keep my fleet'))
    expect(question.getAttribute('aria-describedby')).toBe(screen.getByText(/empties your fleet/).id)

    await press('Keep my fleet')
    await settle()
    expect(document.activeElement).toBe(button(REBELS))

    await press(REBELS)
    await settle()
    await press(`Switch to the ${REBELS}`)
    await settle()
    expect(document.activeElement).toBe(button(REBELS))
    await say(asHost(mine(REBELS, [])))
    expect(document.activeElement).toBe(button(REBELS))
  })

  it('focus is not lost when the question closes while not connected', async () => {
    await fleets(asHost(mine(EMPIRE, [DESTROYER])))
    await press(REBELS)
    await settle()
    FakeSocket.last.drop()
    await settle()
    await press('Keep my fleet')
    await settle()
    expect(button(REBELS).disabled).toBe(true)
    expect(document.activeElement).toBe(screen.getByRole('group', { name: 'Your side' }))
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
    expect(button('Remove Grace').disabled).toBe(true) // until the server answers
    await press('Remove Grace')
    expect(sent()).toEqual([{ type: 'remove_player', seat: 1 }])
    await say(asHost(mine(EMPIRE, [])))
    expect(button('Remove Grace').disabled).toBe(false)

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
    expect(fleetList()).toEqual(rows(DESTROYER, '')) // back to what the server holds

    await add(DESTROYER)
    expect(screen.queryByRole('alert')).toBeNull()
  })

  it('nothing changes while not connected', async () => {
    await fleets(asHost(mine(EMPIRE, [DESTROYER])), { open: false })
    expect(button(`Add ${DESTROYER.name} to fleet`).disabled).toBe(true)
    expect(button(REBELS).disabled).toBe(true)
    expect(sent()).toEqual([])
  })

  it('says how many of a ship are in the fleet in words a screen reader is given', async () => {
    await fleets(asHost(mine(EMPIRE, [DESTROYER, DESTROYER])))
    const row = button(`Add ${DESTROYER.name} to fleet`).closest('li')!
    const count = within(row).getByText(/in your fleet/).closest('.held')!
    expect(count.textContent?.replace(/\s+/g, ' ').trim()).toBe('2 in your fleet')
    expect(document.querySelector('span[aria-label]')).toBeNull()
  })

  it('has one main heading, no main region of its own, and leaves focus on a new screen to the app', async () => {
    await fleets(asHost(mine(EMPIRE, [])))
    expect(document.querySelectorAll('h1').length).toBe(1)
    expect(document.querySelector('main')).toBeNull()
    expect(document.activeElement).toBe(document.body)
    expect(document.getElementById('problems-caption')).toBeNull()
  })

  describe('picking a ship', () => {
    const scrolled: ScrollIntoViewOptions[] = []
    /** The card is drawn below the list (a phone) when `below`, beside it otherwise. */
    function layout(below: boolean, reducedMotion = false): void {
      vi.spyOn(Element.prototype, 'getBoundingClientRect').mockImplementation(function (this: Element) {
        return { top: this.classList.contains('detail') && below ? 900 : 0 } as DOMRect
      })
      vi.stubGlobal('matchMedia', (query: string) => ({ matches: reducedMotion && query.includes('prefers-reduced-motion') }))
    }
    beforeEach(() => {
      scrolled.length = 0
      Element.prototype.scrollIntoView = function (options?: boolean | ScrollIntoViewOptions) {
        scrolled.push(options as ScrollIntoViewOptions)
      }
    })
    afterEach(() => {
      vi.restoreAllMocks()
      delete (Element.prototype as Partial<Element>).scrollIntoView
    })

    it('on a phone brings its card into view and puts focus on the card\'s heading', async () => {
      await fleets(asHost(mine(REBELS, [])))
      layout(true)
      const second = of(REBELS)[1]
      await press(new RegExp(`^${second.name}`))
      await settle()
      expect(document.activeElement).toBe(screen.getByRole('heading', { name: second.name }))
      expect(scrolled).toEqual([{ behavior: 'smooth', block: 'start' }])
    })

    it('does not glide there for a player who asked for less motion', async () => {
      await fleets(asHost(mine(REBELS, [])))
      layout(true, true)
      await press(new RegExp(`^${of(REBELS)[1].name}`))
      await settle()
      expect(scrolled).toEqual([{ behavior: 'auto', block: 'start' }])
    })

    it('leaves focus on the ship when the card is beside the list', async () => {
      await fleets(asHost(mine(REBELS, [])))
      layout(false)
      const pick = button(new RegExp(`^${of(REBELS)[1].name}`))
      pick.focus()
      await fireEvent.click(pick)
      await settle()
      expect(document.activeElement).toBe(pick)
      expect(scrolled).toEqual([])
    })
  })

  describe('names', () => {
    const ONE = `${DESTROYER.name} 1`
    const TWO = `${DESTROYER.name} 2`
    const [CRUISER] = of(EMPIRE).filter((card) => card.id !== DESTROYER.id)
    const named = (cards: ShipCardInfo[], names: string[], more: Partial<LobbyState> = {}) =>
      asHost(mine(EMPIRE, cards, { names }), more)
    const fleet = (cards: ShipCardInfo[], names: string[]) =>
      ({ type: 'fleet', faction: EMPIRE, cards: cards.map((card) => card.id), names })

    it('each ship has a line of its own with a field for its name, which the server\'s length limits', async () => {
      await fleets(named([DESTROYER, DESTROYER, CRUISER], ['', 'Tantive IV', '']))
      expect(fleetList()).toEqual([
        ...rows(DESTROYER, '', 'Tantive IV'), ...rows(CRUISER, ''),
      ])
      for (const ship of [ONE, TWO, CRUISER.name]) expect(field(ship).maxLength).toBe(OPTIONS.ship_name_max_chars)
    })

    it('sends a name when its field is left, tidied, as one message with the whole fleet', async () => {
      await fleets(named([DESTROYER, DESTROYER], ['', '']))
      await fireEvent.input(field(TWO), { target: { value: '  Tantive   IV ' } })
      expect(sent()).toEqual([]) // not at every key
      await fireEvent.change(field(TWO))
      expect(sent()).toEqual([fleet([DESTROYER, DESTROYER], ['', 'Tantive IV'])])
      expect(field(TWO).value).toBe('Tantive IV')

      await say(named([DESTROYER, DESTROYER], ['', 'Tantive IV'])) // recognised as the answer: nothing is waited for
      expect(button('Ready').disabled).toBe(false)
      expect(vi.getTimerCount()).toBe(0)
      await type(TWO, 'Tantive IV  ') // the same name again is no change
      expect(sent()).toHaveLength(1)
      expect(field(TWO).value).toBe('Tantive IV')
      await type(TWO, '   ')
      expect(sent().at(-1)).toEqual(fleet([DESTROYER, DESTROYER], ['', '']))
    })

    it('naming, adding and removing before the first answer: the last state wins, each name stays with its ship', async () => {
      await fleets(named([DESTROYER, CRUISER, DESTROYER], ['First', '', '']))
      await type(TWO, 'Second')
      await add(DESTROYER)
      await type(`${DESTROYER.name} 3`, 'Third')
      await press('Remove First from your fleet')
      await type(CRUISER.name, 'Cruiser')
      const states: [ShipCardInfo[], string[]][] = [
        [[DESTROYER, CRUISER, DESTROYER], ['First', '', 'Second']],
        [[DESTROYER, CRUISER, DESTROYER, DESTROYER], ['First', '', 'Second', '']],
        [[DESTROYER, CRUISER, DESTROYER, DESTROYER], ['First', '', 'Second', 'Third']],
        [[CRUISER, DESTROYER, DESTROYER], ['', 'Second', 'Third']],
        [[CRUISER, DESTROYER, DESTROYER], ['Cruiser', 'Second', 'Third']],
      ]
      expect(sent()).toEqual(states.map(([cards, names]) => fleet(cards, names)))
      const last = [...rows(CRUISER, 'Cruiser'), ...rows(DESTROYER, 'Second', 'Third')]
      expect(fleetList()).toEqual(last)
      for (const [cards, names] of states) {
        await say(named(cards, names))
        expect(fleetList()).toEqual(last)
      }
      expect(vi.getTimerCount()).toBe(0) // every answer was recognised
    })

    it('a line\'s Remove takes that ship with its name; the catalog\'s takes the card\'s last ship with its', async () => {
      await fleets(named([DESTROYER, CRUISER, DESTROYER, DESTROYER], ['One', 'Two', 'Three', 'Four']))
      await press('Remove Three from your fleet')
      expect(sent().at(-1)).toEqual(fleet([DESTROYER, CRUISER, DESTROYER], ['One', 'Two', 'Four']))
      await remove(DESTROYER)
      expect(sent().at(-1)).toEqual(fleet([DESTROYER, CRUISER], ['One', 'Two']))
      expect(fleetList()).toEqual([...rows(DESTROYER, 'One'), ...rows(CRUISER, 'Two')])
    })

    it('says which ship an unnamed line\'s Remove takes', async () => {
      await fleets(named([DESTROYER, DESTROYER], ['', 'Two']))
      await press(`Remove ${ONE} from your fleet`)
      expect(sent()).toEqual([fleet([DESTROYER], ['Two'])])
    })

    it('keeps keyboard focus in the list when a line is removed', async () => {
      await fleets(named([DESTROYER, DESTROYER, DESTROYER], ['One', 'Two', 'Three']))
      for (const [removed, next] of [['Two', 'Three'], ['Three', 'One']]) {
        button(`Remove ${removed} from your fleet`).focus()
        await press(`Remove ${removed} from your fleet`)
        await settle()
        expect(document.activeElement).toBe(button(`Remove ${next} from your fleet`))
      }
      await press('Remove One from your fleet')
      await settle()
      expect(document.activeElement).toBe(screen.getByRole('group', { name: 'Fleet list' }))
    })

    it('keeps keyboard focus on the card\'s row when the catalog\'s Remove took its last ship', async () => {
      await fleets(named([DESTROYER, DESTROYER], ['', '']))
      const removeOne = button(`Remove one ${DESTROYER.name}`)
      removeOne.focus()
      await fireEvent.click(removeOne)
      await settle()
      expect(document.activeElement).toBe(removeOne)
      await fireEvent.click(removeOne)
      await settle()
      expect(document.activeElement).toBe(button(`Add ${DESTROYER.name} to fleet`))
    })

    it('what is being typed is not lost to news from the server or to the removal of another ship', async () => {
      await fleets(named([DESTROYER, DESTROYER], ['One', '']))
      const typing = field(TWO)
      typing.focus()
      await fireEvent.input(typing, { target: { value: 'Tanti' } })
      const same = mine(EMPIRE, [DESTROYER, DESTROYER], { names: ['One', ''] })
      await say(lobbyOf([same, person('Grace', false, { faction: REBELS, ships: 1 })]))
      expect(typing.value).toBe('Tanti')
      await press('Remove One from your fleet')
      await say(named([DESTROYER], ['']))
      expect(field(DESTROYER.name)).toBe(typing) // the same field, on the same ship
      expect(typing.value).toBe('Tanti')
    })

    it('switching side drops the names with the ships', async () => {
      await fleets(named([DESTROYER], ['Relentless']))
      await press(REBELS)
      await press(`Switch to the ${REBELS}`)
      expect(sent()).toEqual([{ type: 'fleet', faction: REBELS, cards: [], names: [] }])
      await add(CORVETTE)
      expect(sent().at(-1)).toEqual({ type: 'fleet', faction: REBELS, cards: [CORVETTE.id], names: [''] })
    })

    it('shows the server\'s names again after a refusal, no answer, or a name that could not be sent', async () => {
      await fleets(named([DESTROYER], ['Relentless']))
      await type(DESTROYER.name, 'Devastator')
      expect(fleetList()).toEqual(rows(DESTROYER, 'Devastator'))
      FakeSocket.last.receive({ type: 'error', message: 'Fleets can no longer be changed.' })
      await settle()
      expect(fleetList()).toEqual(rows(DESTROYER, 'Relentless'))

      await type(DESTROYER.name, 'Devastator')
      vi.advanceTimersByTime(SEND_PENDING_MS)
      await settle()
      expect(fleetList()).toEqual(rows(DESTROYER, 'Relentless'))

      await fireEvent.input(field(DESTROYER.name), { target: { value: 'Devastator' } })
      FakeSocket.last.drop()
      await settle()
      expect(field(DESTROYER.name).readOnly).toBe(true) // not disabled: that would drop the focus
      await fireEvent.change(field(DESTROYER.name))
      expect(fleetList()).toEqual(rows(DESTROYER, 'Relentless'))
      expect(screen.getByRole('alert').textContent).toContain('not sent')
    })

    it('Ready pressed straight from a name\'s field is not lost: the name goes first, then ready', async () => {
      await fleets(named([DESTROYER, DESTROYER], ['', '']))
      await type(ONE, 'Relentless')
      expect(button('Ready').disabled).toBe(false) // the cards are the ones the server has found legal
      await press('Ready')
      expect(sent()).toEqual([fleet([DESTROYER, DESTROYER], ['Relentless', '']), { type: 'ready', ready: true }])

      await say(named([DESTROYER, DESTROYER], ['Relentless', '']))
      await type(TWO, 'relentless')
      await say(named([DESTROYER, DESTROYER], ['Relentless', 'relentless'], { problems: ['Two ships share a name.'] }))
      await type(TWO, 'Devastator')
      expect(button('Ready').disabled).toBe(true) // whether that mends it is the server's to say
    })

    describe('"Not ready" pressed straight from a name\'s field', () => {
      const ready = named([DESTROYER], [''], {})
      ready.seats[0].ready = true
      /** Leave the field with a new name; the server answers before the press is over: no longer ready. */
      const renamed = async () => {
        await type(DESTROYER.name, 'Relentless')
        await say(named([DESTROYER], ['Relentless']))
      }

      it.each([
        ['pointer', (on: HTMLElement) => fireEvent.pointerDown(on)],
        ['key', (on: HTMLElement) => fireEvent.keyDown(on, { key: ' ' })],
      ])('sends what the button said when the %s went down', async (_how, down) => {
        await fleets(ready)
        const pressed = button('Not ready')
        await down(pressed)
        await renamed()
        expect(button('Ready')).toBe(pressed)
        await fireEvent.click(pressed)
        expect(sent().at(-1)).toEqual({ type: 'ready', ready: false })
        // The press is over: the next one says what the button says now.
        await say(named([DESTROYER], ['Relentless']))
        await fireEvent.click(pressed)
        expect(sent().at(-1)).toEqual({ type: 'ready', ready: true })
      })

      it('a key held down does not change what its press began with', async () => {
        await fleets(ready)
        const pressed = button('Not ready')
        await fireEvent.keyDown(pressed, { key: ' ' })
        await renamed()
        await fireEvent.keyDown(pressed, { key: ' ', repeat: true })
        await fireEvent.click(pressed)
        expect(sent().at(-1)).toEqual({ type: 'ready', ready: false })
      })

      /** The button from (0, 0) to (100, 40), as the browser would lay it out. */
      const laidOut = (on: HTMLElement) =>
        vi.spyOn(on, 'getBoundingClientRect').mockReturnValue({ left: 0, top: 0, right: 100, bottom: 40 } as DOMRect)

      it.each([
        ['the focus went elsewhere', async () => field(DESTROYER.name).focus()],
        ['the browser took it (a scroll)', async (on: HTMLElement) => fireEvent.pointerCancel(on)],
        ['it was let go beside the button', async () => fireEvent.pointerUp(document.body, { clientX: 50, clientY: 41 })],
        // A finger's release is told to the button it went down on, wherever it was.
        ['a finger was lifted beside the button', async (on: HTMLElement) => fireEvent.pointerUp(on, { clientX: 101, clientY: 20 })],
        ['the key was one that presses nothing', async (on: HTMLElement) => fireEvent.keyDown(on, { key: 'Shift' }), 'key'],
      ])('a press that came to nothing is forgotten: %s', async (_how, end, by = 'pointer') => {
        await fleets(ready)
        const pressed = button('Not ready')
        laidOut(pressed)
        pressed.focus()
        if (by === 'pointer') await fireEvent.pointerDown(pressed)
        await end(pressed)
        await renamed()
        await fireEvent.click(pressed) // by a screen reader: no pointer or key comes before it
        expect(sent().at(-1)).toEqual({ type: 'ready', ready: true })
      })

      it.each([['right', 2], ['middle', 1]])('the %s mouse button presses nothing', async (_which, which) => {
        await fleets(ready)
        const pressed = button('Not ready')
        laidOut(pressed)
        await fireEvent.pointerDown(pressed, { button: which, clientX: 1, clientY: 1 })
        await fireEvent.pointerUp(pressed, { button: which, clientX: 1, clientY: 1 })
        await renamed()
        await fireEvent.click(pressed)
        expect(sent().at(-1)).toEqual({ type: 'ready', ready: true })
      })

      it('a press let go on the button counts, wherever on it', async () => {
        await fleets(ready)
        const pressed = button('Not ready')
        laidOut(pressed)
        await fireEvent.pointerDown(pressed, { clientX: 1, clientY: 1 })
        await renamed()
        await fireEvent.pointerUp(pressed, { clientX: 99, clientY: 39 })
        await fireEvent.click(pressed)
        expect(sent().at(-1)).toEqual({ type: 'ready', ready: false })
      })

      it('the button stays where it is: the room of the line above it is kept while there is nothing to say', async () => {
        await fleets(ready)
        const line = screen.getByText(/You are ready/)
        const room = line.closest<HTMLElement>('[data-room-for]')!
        expect(room.dataset.roomFor).toBe(line.textContent)
        await renamed()
        expect(line.isConnected && line.textContent).toBe('')
        expect(room.isConnected && room.dataset.roomFor).toMatch(/^You are ready\./)
      })
    })

    it('a name can be typed only once the server has said how long it may be', async () => {
      let offer: (answer: Response) => void = () => {}
      await fleets(named([DESTROYER], ['']), { offer: new Promise((resolve) => (offer = resolve)) })
      expect(field(CARD_ID).readOnly).toBe(true)
      offer(new Response(JSON.stringify(OPTIONS), { status: 200 }))
      await settle()
      expect(field(DESTROYER.name).readOnly).toBe(false)
      expect(field(DESTROYER.name).maxLength).toBe(OPTIONS.ship_name_max_chars)
    })

    it('shows a name as text, whatever is in it', async () => {
      const awkward = '"><b>x</b> 🚀'
      await fleets(named([DESTROYER], [awkward]))
      expect(field(DESTROYER.name).value).toBe(awkward)
      expect(button(`Remove ${awkward} from your fleet`)).toBeTruthy()
      expect(fleetLines()[0].querySelector('b')).toBeNull()
    })
  })

  it('leave goes home', async () => {
    await fleets(asHost(mine(EMPIRE, [])))
    await press('Leave game')
    expect(get(seat)).toBeNull()
  })
})

describe('squadrons in the fleet', () => {
  const SQUADRONS = CATALOG.cards.filter((card) => card.kind === 'squadron')
  const flown = (faction: string): SquadronCardInfo[] => SQUADRONS.filter((card) => card.faction === faction)
  const named = (id: string): SquadronCardInfo => {
    const found = SQUADRONS.find((card) => card.id === id)
    if (!found) throw new Error(`the catalog has no ${id}`)
    return found
  }
  const FIGHTER = named('tie-fighter-squadron')
  const BLACK = named('black-squadron') // unique, and drawn as a TIE fighter
  const LIMIT_400 = 400
  const cost = (cards: SquadronCardInfo[]) => cards.reduce((sum, card) => sum + card.points, 0)
  const withSquadrons = (
    ships: ShipCardInfo[], squadrons: SquadronCardInfo[], { on = true, seat = {}, ...more }: Partial<LobbyState> & { on?: boolean; seat?: Partial<LobbySeat> } = {},
  ): LobbyState => {
    const own = mine(EMPIRE, ships)
    const state = asHost(
      { ...own, squadrons: squadrons.map((card) => card.id), squadron_count: squadrons.length, points: own.points + cost(squadrons), ...seat },
      more,
    )
    return { ...state, settings: { ...state.settings, points_limit: LIMIT_400, features: { squadrons: on } } }
  }
  const tab = (name: string) => screen.getByRole<HTMLButtonElement>('tab', { name })
  const openSquadrons = () => fireEvent.click(tab('Squadrons'))
  const words = (element: Element) => element.textContent!.replace(/\s+/g, ' ').trim()
  const addSquadron = (card: SquadronCardInfo) => press(`Add ${card.name} to fleet`)
  const removeSquadron = (card: SquadronCardInfo) => press(`Remove one ${card.name}`)
  const lines = () => within(screen.getByRole('list', { name: 'Your squadrons' })).getAllByRole('listitem').map(words)
  const fleet = (ships: ShipCardInfo[], squadrons: SquadronCardInfo[]) => ({
    type: 'fleet', faction: EMPIRE, cards: ships.map((card) => card.id), names: ships.map(() => ''),
    ...(squadrons.length ? { squadrons: squadrons.map((card) => card.id) } : {}),
  })

  it('has a Squadrons tab beside Ships, worked by pointer and arrow keys', async () => {
    await fleets(withSquadrons([DESTROYER], []))
    expect(screen.getAllByRole('tab').map(words)).toEqual(['Ships', 'Squadrons'])
    expect(tab('Ships').getAttribute('aria-selected')).toBe('true')
    expect(screen.getByRole('list', { name: `Ships of the ${EMPIRE}` })).toBeTruthy()

    await openSquadrons()
    expect(tab('Squadrons').getAttribute('aria-selected')).toBe('true')
    expect(screen.queryByRole('list', { name: `Ships of the ${EMPIRE}` })).toBeNull()
    expect(screen.getByRole('list', { name: `Squadrons of the ${EMPIRE}` })).toBeTruthy()
    expect(screen.getByRole('tabpanel').getAttribute('aria-labelledby')).toBe(tab('Squadrons').id)

    tab('Squadrons').focus()
    await fireEvent.keyDown(tab('Squadrons'), { key: 'ArrowRight' })
    expect(document.activeElement).toBe(tab('Ships'))
    expect(tab('Ships').getAttribute('aria-selected')).toBe('true')
    expect(tab('Squadrons').tabIndex).toBe(-1)
    await fireEvent.keyDown(tab('Ships'), { key: 'ArrowLeft' })
    expect(document.activeElement).toBe(tab('Squadrons'))
  })

  it('offers only the own side\'s squadrons, one drawing for each type', async () => {
    await fleets(withSquadrons([DESTROYER], []))
    await openSquadrons()
    const list = screen.getByRole('list', { name: `Squadrons of the ${EMPIRE}` })
    const offered = within(list).getAllByRole('button', { name: /to fleet$/ }).map(words)
    expect(offered.sort()).toEqual(flown(EMPIRE).map((card) => `Add ${card.name} to fleet`).sort())
    expect(list.querySelectorAll('.silhouette')).toHaveLength(new Set(flown(EMPIRE).map((card) => card.type)).size)
    for (const card of flown(REBELS)) expect(screen.queryByText(card.name)).toBeNull()
  })

  it('adds and removes them one by one, sent with the ships and their names, and counts their points in words', async () => {
    await fleets(withSquadrons([DESTROYER], []))
    await openSquadrons()
    const counter = () => words(screen.getByRole('meter', { name: 'Squadrons' }).parentElement!)
    expect(counter()).toContain('Squadrons 0 of 134 points')
    await addSquadron(FIGHTER)
    await addSquadron(FIGHTER) // before the answer to the first
    await addSquadron(BLACK)
    expect(sent()).toEqual([
      fleet([DESTROYER], [FIGHTER]), fleet([DESTROYER], [FIGHTER, FIGHTER]), fleet([DESTROYER], [FIGHTER, FIGHTER, BLACK]),
    ])
    const spent = cost([FIGHTER, FIGHTER, BLACK])
    expect(counter()).toContain(`Squadrons ${spent} of 134 points`)
    expect(counter()).toContain(`${134 - spent} points left`)
    expect(screen.getByText(`${LIMIT_400 - DESTROYER.points - spent} points left`)).toBeTruthy() // of the fleet's
    expect(lines()).toEqual([
      `2 × ${FIGHTER.name} ${2 * FIGHTER.points} points Remove one ${FIGHTER.name} from your fleet`,
      `1 × ${BLACK.name} ${BLACK.points} points Remove one ${BLACK.name} from your fleet`,
    ])
    for (const held of [[FIGHTER], [FIGHTER, FIGHTER], [FIGHTER, FIGHTER, BLACK]]) await say(withSquadrons([DESTROYER], held))
    expect(vi.getTimerCount()).toBe(0) // every answer was recognised
    expect(button('Ready').disabled).toBe(false)

    await removeSquadron(FIGHTER)
    expect(sent().at(-1)).toEqual(fleet([DESTROYER], [FIGHTER, BLACK]))
    await press(`Remove one ${BLACK.name} from your fleet`) // in the fleet list
    expect(sent().at(-1)).toEqual(fleet([DESTROYER], [FIGHTER]))
  })

  it('a change to the ships keeps the squadrons', async () => {
    await fleets(withSquadrons([DESTROYER], [FIGHTER]))
    await add(DESTROYER)
    expect(sent().at(-1)).toEqual(fleet([DESTROYER, DESTROYER], [FIGHTER]))
    await type(`${DESTROYER.name} 1`, 'Relentless')
    expect(sent().at(-1)).toEqual({ ...fleet([DESTROYER, DESTROYER], [FIGHTER]), names: ['Relentless', ''] })
  })

  it('stops a unique squadron at one, says so, and leaves the focus on its row', async () => {
    await fleets(withSquadrons([DESTROYER], []))
    await openSquadrons()
    const row = button(`Add ${BLACK.name} to fleet`).closest('li')!
    expect(words(row)).toContain('TIE Fighter · Squadron · Unique')
    const adding = button(`Add ${BLACK.name} to fleet`)
    adding.focus()
    await fireEvent.click(adding)
    await settle()
    expect(adding.disabled).toBe(true)
    expect(words(row)).toContain('Unique: one is the most')
    expect(document.activeElement).toBe(button(`Remove one ${BLACK.name}`))
    await addSquadron(FIGHTER)
    await addSquadron(FIGHTER)
    expect(button(`Add ${FIGHTER.name} to fleet`).disabled).toBe(false)
  })

  it('leaves a unique squadron unlimited under rules that do not limit it', async () => {
    const free: Catalog = {
      ...CATALOG, fleet_rules: { [RULESET]: { ...CATALOG.fleet_rules[RULESET], unique_squadrons: false } },
    }
    await fleets(withSquadrons([DESTROYER], [BLACK]), { catalog: free })
    await openSquadrons()
    expect(button(`Add ${BLACK.name} to fleet`).disabled).toBe(false)
  })

  it('says in words when they cost too much, with the server\'s problems', async () => {
    const many = Array<SquadronCardInfo>(17).fill(FIGHTER)
    const problems = ['The squadrons cost 136 points; at most 134 of a fleet\'s 400 points may be squadrons.']
    await fleets(withSquadrons([DESTROYER], many, { problems }))
    await openSquadrons()
    expect(screen.getByText('2 points over the limit')).toBeTruthy()
    expect(within(screen.getByRole('list', { name: 'What is wrong with your fleet' })).getByText(problems[0])).toBeTruthy()
    expect(button('Ready').disabled).toBe(true)
  })

  it('opens the card of the squadron that is picked, and the ship\'s again on the Ships tab', async () => {
    await fleets(withSquadrons([DESTROYER], []))
    await openSquadrons()
    await press(new RegExp(`^${BLACK.name}`))
    expect(screen.getByRole('heading', { level: 2, name: BLACK.name })).toBeTruthy()
    expect(screen.getByRole('list', { name: 'Keywords' })).toBeTruthy()
    await fireEvent.click(tab('Ships'))
    expect(screen.queryByRole('heading', { level: 2, name: BLACK.name })).toBeNull()
    expect(screen.getByRole('heading', { level: 2, name: DESTROYER.name })).toBeTruthy()
  })

  it('keeps the focus in the fleet list when a squadron\'s last is removed there', async () => {
    await fleets(withSquadrons([DESTROYER], [FIGHTER, BLACK]))
    for (const [card, next] of [[FIGHTER, BLACK], [BLACK, null]] as const) {
      const taking = button(`Remove one ${card.name} from your fleet`)
      taking.focus()
      await fireEvent.click(taking)
      await settle()
      expect(document.activeElement).toBe(
        button(next ? `Remove one ${next.name} from your fleet` : `Remove ${DESTROYER.name} from your fleet`),
      )
    }
  })

  it('switching side asks first when there are only squadrons, and drops them', async () => {
    await fleets(withSquadrons([], [FIGHTER]))
    await press(REBELS)
    expect(screen.getByText(/empties your fleet: its ships and squadrons cannot fight/)).toBeTruthy()
    await press(`Switch to the ${REBELS}`)
    expect(sent()).toEqual([{ type: 'fleet', faction: REBELS, cards: [], names: [] }])
    expect(screen.queryByRole('list', { name: 'Your squadrons' })).toBeNull()
  })

  it('says what is wrong with a fleet of squadrons alone', async () => {
    await fleets(withSquadrons([], [FIGHTER], { problems: ['A fleet needs at least one ship.'] }))
    expect(screen.getByRole('list', { name: 'What is wrong with your fleet' })).toBeTruthy()
  })

  it('in a game without squadrons shows no tab, why a fleet that still has some is not ready, and a way to take them out', async () => {
    const problems = ['This game is played without squadrons; take the squadrons out of your fleet.']
    await fleets(withSquadrons([DESTROYER], [FIGHTER, FIGHTER], { on: false, problems }))
    expect(screen.queryByRole('tablist')).toBeNull()
    expect(within(screen.getByRole('list', { name: 'What is wrong with your fleet' })).getByText(problems[0])).toBeTruthy()
    expect(lines()).toHaveLength(1)
    const list = screen.getByRole('group', { name: 'Fleet list' })
    expect(within(list).getByText(TEXT.squadronsOff)).toBeTruthy()

    await press('Take out all squadrons')
    await settle()
    expect(sent()).toEqual([fleet([DESTROYER], [])])
    expect(document.activeElement).toBe(list)
    await say(withSquadrons([DESTROYER], [], { on: false }))
    expect(screen.queryByRole('list', { name: 'Your squadrons' })).toBeNull()
    expect(screen.queryByText(TEXT.squadronsOff)).toBeNull()
    expect(button('Ready').disabled).toBe(false)
  })

  it('counts the opponent\'s squadrons, and names none', async () => {
    const state = withSquadrons([DESTROYER], [])
    const opponent = person('Grace', false, { faction: REBELS, ships: 1, squadron_count: 3, points: 90 })
    await fleets({ ...state, seats: [state.seats[0], opponent] })
    const panel = within(screen.getByRole('region', { name: 'Your opponent' }))
    expect(panel.getByText('Building a fleet: 1 ship, 3 squadrons, 90 points so far')).toBeTruthy()
    await say({ ...state, seats: [state.seats[0], { ...opponent, squadron_count: 1, ready: true }] })
    expect(panel.getByText('Ready: 1 ship, 1 squadron, 90 points')).toBeTruthy()
  })
})

describe('coming back from a setup that could not be finished', () => {
  const WHY = 'There is no room left in Ada\'s deployment zone for the Relentless, so this setup cannot be finished: it starts again from the fleets.'

  it('says why, at the top, until the player changes something', async () => {
    installFakeApi({ '/catalog': { status: 200, body: CATALOG }, '/options': { status: 200, body: OPTIONS } })
    enter(SEAT)
    const socket = FakeSocket.last
    socket.open()
    const state = asHost(mine(EMPIRE, [DESTROYER]))
    socket.receive({ type: 'lobby', lobby: { ...state, stage: 'setup' } })
    socket.receive({ type: 'error', message: WHY })
    socket.receive({ type: 'lobby', lobby: state })
    render(Fleets, { connection: get(connection)! })
    await settle()
    const alert = screen.getByRole('alert')
    expect(alert.textContent).toBe(WHY)
    expect(alert.compareDocumentPosition(screen.getByRole('group', { name: 'Your side' })) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
    await say(state) // news of the other player
    expect(screen.getByRole('alert').textContent).toBe(WHY)

    await add(DESTROYER)
    expect(screen.queryByRole('alert')).toBeNull()
    socket.receive({ type: 'error', message: 'A fleet can have at most 1 cards.' })
    await settle()
    expect(screen.getByRole('alert').closest('.ready')).not.toBeNull() // an ordinary refusal, where it always is
  })
})
