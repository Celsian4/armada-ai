import { fireEvent, render, screen, within } from '@testing-library/svelte'
import { get } from 'svelte/store'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { GAME_PHASES, SEND_PENDING_MS, TABLE_ZOOM, TEXT } from '../config'
import {
  catalog as CATALOG, gameCourse, gameDecision, gameDialRevealed, gameFaceup, gameFleetDecision, gameHidden, gameOpponent, gameOver,
  lobbyWithBot, options as OPTIONS,
} from '../lib/fixtures'
import { botLabel } from '../lib/format'
import { connection, enter, leave } from '../lib/session'
import type { GameView, Lobby as LobbyState, LobbySeat, PendingDecision } from '../lib/types'
import { withDecision } from '../testing/decisions'
import { FakeSocket, installFakeApi, installFakeSocket, removeFakeSocket, settle } from '../testing/fakes'
import Table from './Table.svelte'

const SEAT = { passcode: 'ABC234', token: 'secret-token' }
const COMMANDS = /Navigate|Squadron|Concentrate fire|Repair/

const person = (name: string, isYou: boolean, faction: string, host = false): LobbySeat => ({
  taken: true, name, is_you: isYou, host, is_bot: false, bot: null, faction, ready: true, ships: 2, points: 100,
})
/** The lobby of a game being played, seen from seat `you`: Ada (seat 0) against Grace (seat 1). */
function lobbyOf(you: number, seats?: LobbySeat[]): LobbyState {
  return {
    ...lobbyWithBot.lobby, passcode: SEAT.passcode, stage: 'playing', problems: [], is_host: you === 0,
    seats: seats ?? [person('Ada', you === 0, 'Galactic Empire', true), person('Grace', you === 1, 'Rebel Alliance')],
  }
}

const tell = async (view: GameView) => {
  FakeSocket.last.receive({ type: 'game', view })
  await settle()
}
const refuse = async (message: string) => {
  FakeSocket.last.receive({ type: 'error', message })
  await settle()
}

async function table(view: GameView | null, { open = true, lobby = lobbyOf(view?.you ?? 0) } = {}) {
  installFakeApi({ '/options': { status: 200, body: OPTIONS }, '/catalog': { status: 200, body: CATALOG } })
  enter(SEAT)
  const rendered = render(Table, { connection: get(connection)! })
  if (open) FakeSocket.last.open()
  FakeSocket.last.receive({ type: 'lobby', lobby })
  await settle()
  if (view) await tell(view)
  return rendered
}

const sent = () => FakeSocket.last.sent.map((text) => JSON.parse(text))
const button = (name: string | RegExp) => screen.getByRole<HTMLButtonElement>('button', { name })
const press = (name: string | RegExp) => fireEvent.click(button(name))
const decisionArea = () => screen.queryByRole('region', { name: 'Your decision' })
const tab = (name: string | RegExp) => screen.getByRole('tab', { name })
const shipPanel = () => screen.getByRole('tabpanel')
const shipsOnTable = () => [...document.querySelectorAll<SVGGElement>('[data-ship]')]
const pendingOf = (view: GameView) => view.scene.pending as PendingDecision

/** A real view in which you (Grace, seat 1) are asked which ship to activate: ships 2 and 4 can, or pass. */
const ACTIVATE = withDecision(gameCourse.view, {
  kind: 'activate_ship', prompt: 'activate a ship or pass',
  options: [{ index: 0, label: 'activate ship 2' }, { index: 1, label: 'activate ship 4' }, { index: 2, label: 'pass (spend a pass token)' }],
})

beforeEach(installFakeSocket)
afterEach(() => {
  leave()
  removeFakeSocket()
})

describe('whose decision it is', () => {
  it('test_no_controls_when_not_my_turn: the opponent\'s decision is named, with nothing to press for it', async () => {
    await table(gameOpponent.view)
    expect(decisionArea()).toBeNull()
    expect(screen.getByText('Waiting for Grace: Resolve next: ship overlaps obstacle.')).toBeTruthy()
    for (const option of pendingOf(gameOpponent.view).options!)
      expect(screen.queryByRole('button', { name: new RegExp(option.label.replace('.', '. ?'), 'i') })).toBeNull()
    expect(screen.queryByRole('button', { name: 'Done' })).toBeNull()
    expect(screen.queryByRole('button', { name: /Lock in dial|Activate|Straight ahead/ })).toBeNull()
  })

  it('shows a concealed decision of the opponent as a wait, without options', async () => {
    await table(gameHidden.view)
    expect(pendingOf(gameHidden.view).options).toBeNull()
    expect(decisionArea()).toBeNull()
    expect(screen.getByText('Waiting for Grace: Set a command dial.')).toBeTruthy()
    expect(screen.queryByRole('radio')).toBeNull()
  })

  it('gives your own decision its control', async () => {
    await table(gameDecision.view)
    const area = decisionArea()!
    expect(within(area).getByRole('button', { name: 'Lock in dial' })).toBeTruthy()
    expect(within(area).getAllByRole('radio')).toHaveLength(pendingOf(gameDecision.view).options!.length)
    expect(screen.queryByText(/Waiting for/)).toBeNull()
  })

  it('says whose bot is thinking', async () => {
    const seats = lobbyWithBot.lobby.seats
    const bot = seats.findIndex((seat) => seat.is_bot)
    const you = seats.findIndex((seat) => seat.is_you)
    const view: GameView = { ...gameOpponent.view, you, scene: { ...gameOpponent.view.scene, pending: { ...pendingOf(gameOpponent.view), player: bot } } }
    await table(view, { lobby: { ...lobbyWithBot.lobby, stage: 'playing' } })
    expect(screen.queryByText(/is thinking/)).toBeNull()
    FakeSocket.last.receive({ type: 'thinking', player: bot })
    await settle()
    expect(screen.getByText(`${botLabel(seats[bot].bot!, OPTIONS)} is thinking…`)).toBeTruthy()
    expect(decisionArea()).toBeNull()
  })

  it('renders a finished game without controls', async () => {
    await table(gameOver.view)
    expect(gameOver.view.scene.pending).toBeNull()
    expect(decisionArea()).toBeNull()
    expect(screen.getByText(/The game is over/)).toBeTruthy()
    expect(screen.queryByText(/Waiting for/)).toBeNull()
    const living = gameOver.view.scene.ships.filter((ship) => !ship.destroyed)
    expect(shipsOnTable()).toHaveLength(living.length)
    expect(screen.getAllByRole('tab')).toHaveLength(gameOver.view.scene.ships.length)
  })

  it('shows the table before any view has come', async () => {
    await table(null)
    expect(screen.getByRole('heading', { level: 1 })).toBeTruthy()
    expect(decisionArea()).toBeNull()
  })
})

describe('answering', () => {
  it('an answer carries the view\'s count of answers', async () => {
    await table({ ...gameDecision.view, answered: 41 })
    await fireEvent.click(screen.getByRole('radio', { name: 'Concentrate fire' }))
    await press('Lock in dial')
    const option = pendingOf(gameDecision.view).options!.find((one) => one.label === 'concentrate_fire')!
    expect(sent()).toEqual([{ type: 'answer', option: option.index, answered: 41 }])
  })

  it('a double click sends once; the next view makes the control ready again', async () => {
    await table(gameDecision.view)
    const lock = button('Lock in dial')
    await fireEvent.click(lock)
    await fireEvent.click(lock)
    expect(sent()).toHaveLength(1)
    expect(button('Lock in dial').disabled).toBe(true)
    await tell({ ...gameDecision.view, answered: 1 })
    expect(button('Lock in dial').disabled).toBe(false)
    await press('Lock in dial')
    expect(sent().map((message) => message.answered)).toEqual([0, 1])
  })

  it('shows a refusal and stays usable; the next view is the truth', async () => {
    await table(gameDecision.view)
    await press('Lock in dial')
    await refuse('that decision has already been answered')
    expect(screen.getByRole('alert').textContent).toContain('That decision has already been answered.')
    expect(button('Lock in dial').disabled).toBe(false)
    await tell(gameOpponent.view)
    expect(decisionArea()).toBeNull()
    expect(screen.getByText(/Waiting for/)).toBeTruthy()
    expect(sent()).toHaveLength(1)
  })

  it('moves keyboard focus to what follows an answer, and leaves it alone otherwise', async () => {
    await table(gameDecision.view)
    const turn = document.querySelector<HTMLElement>('.turn')!
    // News while the player is elsewhere on the page does not take the focus.
    tab(/Nebulon-B Escort Frigate 2/).focus()
    await tell({ ...gameDecision.view, answered: 1 })
    expect(document.activeElement).toBe(tab(/Nebulon-B Escort Frigate 2/))
    // The answered control is gone with the next view: focus goes to what took its place.
    button('Lock in dial').focus()
    await press('Lock in dial')
    await tell(gameOpponent.view)
    expect(document.activeElement).toBe(turn)
    expect(turn.textContent).toContain('Waiting for')
  })

  it('can ask again when no answer comes', async () => {
    await table(gameDecision.view)
    await press('Lock in dial')
    expect(button('Lock in dial').disabled).toBe(true)
    vi.advanceTimersByTime(SEND_PENDING_MS)
    await settle()
    expect(button('Lock in dial').disabled).toBe(false)
  })

  it('a decision without a control of its own is answered through the list of options', async () => {
    const view = withDecision(gameCourse.view, {
      kind: 'spend_defense_token', prompt: 'spend a defense token',
      options: [{ index: 0, label: 'evade' }, { index: 1, label: 'brace' }, { index: 2, label: 'done' }],
    })
    await table(view)
    await fireEvent.click(within(decisionArea()!).getByRole('button', { name: 'Brace' }))
    expect(sent()).toEqual([{ type: 'answer', option: 1, answered: view.answered }])
  })

  it('a course can be answered straight ahead with a course message (until the maneuver tool is built)', async () => {
    await table(gameCourse.view)
    const limits = gameCourse.view.course!
    await press(/Straight ahead at speed/)
    expect(sent()).toEqual([
      { type: 'course', clicks: limits.max_clicks.map(() => 0), side: limits.sides[0], answered: gameCourse.view.answered },
    ])
  })

  it('and by any course the engine offers', async () => {
    await table(gameCourse.view)
    const options = pendingOf(gameCourse.view).options!
    const offered = within(decisionArea()!).getAllByRole('button').filter((one) => /Joint|Straight ahead \(/.test(one.textContent!))
    expect(offered).toHaveLength(options.length)
    await fireEvent.click(offered[3])
    expect(sent()).toEqual([{ type: 'answer', option: options[3].index, answered: gameCourse.view.answered }])
  })

  it('does not answer while not connected, and says so', async () => {
    await table(gameDecision.view, { open: false })
    expect(button('Lock in dial').disabled).toBe(true)
    expect(sent()).toHaveLength(0)
  })

  it('tells when a message could not be sent', async () => {
    await table(gameDecision.view)
    FakeSocket.last.drop()
    await settle()
    expect(button('Lock in dial').disabled).toBe(true)
    expect(screen.getByText(TEXT.status.connecting)).toBeTruthy()
  })
})

describe('ship by ship', () => {
  it('has a tab for every ship, yours first, and shows the ship the decision is about', async () => {
    await table(gameDecision.view) // you are Grace: ships 2, 3, 4; the dial is for ship 2
    const names = screen.getAllByRole('tab').map((one) => one.textContent!.replace(/\s+/g, ' ').trim())
    expect(names.slice(0, 3).every((name) => name.includes('Nebulon-B'))).toBe(true)
    expect(names.slice(3).every((name) => name.includes('Victory'))).toBe(true)
    expect(tab(/Nebulon-B Escort Frigate 1/).getAttribute('aria-selected')).toBe('true')
    expect(within(shipPanel()).getByRole('heading').textContent).toContain('Nebulon-B Escort Frigate 1')
  })

  it('selecting a ship on the table selects its tab, and the reverse', async () => {
    await table(gameDecision.view)
    const ships = gameDecision.view.scene.ships
    const third = ships.findIndex((ship) => ship.uid === 4)
    await fireEvent.click(shipsOnTable()[third])
    expect(tab(/Nebulon-B Escort Frigate 3/).getAttribute('aria-selected')).toBe('true')
    expect(tab(/Nebulon-B Escort Frigate 1/).getAttribute('aria-selected')).toBe('false')
    expect(within(shipPanel()).getByRole('heading').textContent).toContain('Nebulon-B Escort Frigate 3')
    expect(shipsOnTable()[third].querySelector('[data-selected]')).not.toBeNull()

    await fireEvent.click(tab(/Victory II-class Star Destroyer 2/))
    const enemy = ships.findIndex((ship) => ship.uid === 1)
    expect(shipsOnTable()[enemy].querySelector('[data-selected]')).not.toBeNull()
    expect(shipsOnTable()[third].querySelector('[data-selected]')).toBeNull()
    expect(within(shipPanel()).getByText(/Ada's ship/)).toBeTruthy()
  })

  it('moves between tabs with the arrow keys', async () => {
    await table(gameDecision.view)
    const first = tab(/Nebulon-B Escort Frigate 1/)
    first.focus()
    await fireEvent.keyDown(first, { key: 'ArrowRight' })
    expect(tab(/Nebulon-B Escort Frigate 2/).getAttribute('aria-selected')).toBe('true')
    expect(document.activeElement).toBe(tab(/Nebulon-B Escort Frigate 2/))
  })

  it('shows the chosen ship\'s shields by hull zone, defense tokens and speed', async () => {
    await table(gameDecision.view)
    const ship = gameDecision.view.scene.ships.find((one) => one.uid === 2)!
    const panel = shipPanel()
    for (const [zone, value] of ship.shields) {
      const cell = panel.querySelector(`[data-shield="${zone}"]`)!
      expect(cell.textContent).toContain(String(value))
    }
    const tokens = within(panel).getByRole('list', { name: 'Defense tokens' })
    expect(within(tokens).getAllByRole('listitem')).toHaveLength(ship.tokens.length)
    expect(panel.textContent).toContain(`Speed ${ship.speed}`)
  })

  it('takes hull and shield limits from the catalog, not from itself', async () => {
    await table(gameDecision.view)
    const card = CATALOG.cards.find((one) => one.id === 'nebulon-b-escort-frigate')!
    expect(shipPanel().textContent!.replace(/\s+/g, ' ')).toContain(`Hull ${card.hull} of ${card.hull}`)
  })

  it('draws the opponent\'s unrevealed dials face down, with no command named', async () => {
    await table(gameOpponent.view) // you are Ada; Grace's ship 3 holds two dials you may not see
    const hidden = gameOpponent.view.scene.ships.find((ship) => ship.uid === 3)!
    expect(hidden.dials).toBeNull()
    await fireEvent.click(tab(/Nebulon-B Escort Frigate 2/))
    const panel = shipPanel()
    expect(panel.querySelectorAll('[data-dial="facedown"]')).toHaveLength(hidden.dial_count)
    expect(panel.querySelectorAll('[data-dial="faceup"]')).toHaveLength(0)
    expect(panel.textContent).not.toMatch(COMMANDS)
    expect(panel.innerHTML).not.toMatch(/navigate|squadron|concentrate|repair/i)
  })

  it('shows your own dial stack, the next to be revealed first', async () => {
    await table(gameOpponent.view)
    await fireEvent.click(tab(/Victory II-class Star Destroyer 1/))
    const mine = gameOpponent.view.scene.ships.find((ship) => ship.uid === 0)!
    const dials = [...shipPanel().querySelectorAll('[data-dial="faceup"]')].map((dial) => dial.textContent!.replace(/\s+/g, ' ').trim())
    expect(mine.dials).toEqual(['concentrate_fire', 'navigate', 'squadron'])
    expect(dials).toEqual(['Next: Concentrate fire', 'Then: Navigate', 'Then: Squadron'])
  })

  it('marks the ships that can activate and activates the chosen one', async () => {
    await table(ACTIVATE)
    expect(tab(/Nebulon-B Escort Frigate 1/).textContent).toContain('Can activate')
    expect(tab(/Nebulon-B Escort Frigate 2/).textContent).not.toContain('Can activate')
    expect(tab(/Nebulon-B Escort Frigate 3/).textContent).toContain('Can activate')
    await fireEvent.click(tab(/Nebulon-B Escort Frigate 3/))
    await fireEvent.click(within(decisionArea()!).getByRole('button', { name: 'Activate Nebulon-B Escort Frigate 3' }))
    expect(sent()).toEqual([{ type: 'answer', option: 1, answered: ACTIVATE.answered }])
  })

  it('plays the real server\'s "activate a ship": every ship it offers can activate', async () => {
    const view = gameFleetDecision.view // you are Grace; ships 2, 3 and 4 are offered
    await table(view)
    for (const number of [1, 2, 3]) expect(tab(new RegExp(`Nebulon-B Escort Frigate ${number}`)).textContent).toContain('Can activate')
    expect(tab(/Victory II-class Star Destroyer 1/).textContent).not.toContain('Can activate')
    await fireEvent.click(shipsOnTable()[view.scene.ships.findIndex((ship) => ship.uid === 3)])
    await fireEvent.click(within(decisionArea()!).getByRole('button', { name: 'Activate Nebulon-B Escort Frigate 2' }))
    const option = pendingOf(view).options!.find((one) => one.label === 'activate ship 3')!
    expect(sent()).toEqual([{ type: 'answer', option: option.index, answered: view.answered }])
  })

  it('shows the dial a ship revealed apart from its stack, and asks what to do with it', async () => {
    await table(gameDialRevealed.view) // your Nebulon-B 1 revealed Navigate and has one more dial set
    const ship = gameDialRevealed.view.scene.ships.find((one) => one.uid === 2)!
    const panel = shipPanel()
    expect(panel.textContent!.replace(/\s+/g, ' ')).toContain(`Revealed: Navigate`)
    expect(panel.querySelectorAll('[data-dial="faceup"]')).toHaveLength(ship.dials!.length)
    const area = decisionArea()!
    expect(within(area).getByRole('heading').textContent).toBe('Navigate dial revealed: keep it or take a token')
    await fireEvent.click(within(area).getByRole('button', { name: 'Spend it for a navigate token' }))
    expect(sent()).toEqual([{ type: 'answer', option: 1, answered: gameDialRevealed.view.answered }])
  })

  it('shows damage cards and the hull that is left', async () => {
    await table(gameFaceup.view) // your Victory 1 holds one face-up damage card
    await fireEvent.click(tab(/Victory II-class Star Destroyer 1/))
    const card = CATALOG.cards.find((one) => one.id === 'victory-ii-class-star-destroyer')!
    const panel = shipPanel()
    expect(within(within(panel).getByRole('list', { name: 'Damage cards' })).getByText('Structural damage')).toBeTruthy()
    expect(panel.textContent!.replace(/\s+/g, ' ')).toContain(`Hull ${card.hull - 1} of ${card.hull}`)
    expect(within(screen.getByRole('log')).getAllByRole('listitem').at(-1)!.textContent).toContain('face-up damage card: structural damage')
  })

  it('offers what is not a ship (a pass) as well', async () => {
    await table(ACTIVATE)
    await fireEvent.click(within(decisionArea()!).getByRole('button', { name: /Pass/ }))
    expect(sent()).toEqual([{ type: 'answer', option: 2, answered: ACTIVATE.answered }])
  })
})

describe('the round, the overlays and the log', () => {
  it('marks the phase the server says, of the round the server says', async () => {
    await table(gameCourse.view)
    const tracker = screen.getByRole('list', { name: 'Phases of the round' })
    const current = tracker.querySelector('[aria-current="step"]')!
    expect(current.textContent).toContain(GAME_PHASES.find((phase) => phase.id === gameCourse.view.scene.phase)!.label)
    expect(document.querySelector('[data-round]')!.textContent).toBe(`Round ${gameCourse.view.scene.round}`)
  })

  it('shows hull zone lines until switched off', async () => {
    await table(gameDecision.view)
    expect(button('Hull zones').getAttribute('aria-pressed')).toBe('true')
    expect(document.querySelectorAll('[data-hull-zone]').length).toBeGreaterThan(0)
    await press('Hull zones')
    expect(button('Hull zones').getAttribute('aria-pressed')).toBe('false')
    expect(document.querySelectorAll('[data-hull-zone]')).toHaveLength(0)
  })

  it('draws the chosen ship\'s firing arcs when asked, from the scene\'s own outlines', async () => {
    await table(gameDecision.view)
    expect(document.querySelectorAll('[data-arc]')).toHaveLength(0)
    await press('Firing arcs')
    const ship = gameDecision.view.scene.ships.find((one) => one.uid === 2)!
    const arcs = [...document.querySelectorAll('[data-arc]')]
    expect(arcs.map((arc) => arc.getAttribute('data-arc'))).toEqual(ship.arcs.map(([zone]) => zone))
    expect(arcs[0].getAttribute('points')).toBe(ship.arcs[0][1].map(([x, y]) => `${x},${y}`).join(' '))
  })

  it('keeps the zoom when the next view comes, and starts from the whole table on a table of another size', async () => {
    await table(gameDecision.view)
    const scale = () => Number(document.querySelector('[data-zoom]')!.getAttribute('data-zoom'))
    await press('Zoom in')
    await press('Zoom in')
    const zoomed = scale()
    expect(zoomed).toBeCloseTo(TABLE_ZOOM.step ** 2)
    await tell({ ...gameOpponent.view }) // a new scene object for the same table
    expect(scale()).toBe(zoomed)
    const area = gameOpponent.view.scene.play_area
    await tell({ ...gameOpponent.view, scene: { ...gameOpponent.view.scene, play_area: { width: area.width / 2, depth: area.depth } } })
    expect(scale()).toBe(TABLE_ZOOM.min)
  })

  it('"Find on table" brings the chosen ship closer', async () => {
    await table(gameDecision.view)
    await press('Find on table')
    expect(Number(document.querySelector('[data-zoom]')!.getAttribute('data-zoom'))).toBe(TABLE_ZOOM.find)
    expect(button('Whole table').disabled).toBe(false)
  })

  it('offers no switch that does nothing', async () => {
    await table(gameDecision.view)
    expect(screen.queryByRole('button', { name: /maneuver|range/i })).toBeNull()
  })

  it('lists the log so far in the order it happened', async () => {
    await table(gameOver.view)
    const log = screen.getByRole('log', { name: 'Battle log' })
    expect(within(log).getAllByRole('listitem')).toHaveLength(gameOver.view.scene.events.length)
    expect(within(log).getAllByRole('listitem').at(-1)!.textContent).toContain('Your Victory II-class Star Destroyer 1 revealed Navigate.')
  })
})
