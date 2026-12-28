import { fireEvent, render, screen, within } from '@testing-library/svelte'
import { get } from 'svelte/store'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { SEND_PENDING_MS, SETUP_STEPS, TABLE_ONE_COLUMN_QUERY, TEXT } from '../config'
import {
  catalog as catalogFixture, lobbyWithBot, options as OPTIONS, setup as setupMessage, setupDone, setupNamed, setupSquadrons,
} from '../lib/fixtures'
import { connection, enter, leave, seat } from '../lib/session'
import { spotFault, startSpot } from '../lib/setupSquadrons'
import { HEADING_UP_DEG, centreOf, pointsOf, svgTransform, tableView } from '../lib/table'
import type { Lobby as LobbyState, LobbySeat, SetupView } from '../lib/types'
import { FakeSocket, installFakeApi, installFakeSocket, removeFakeSocket, settle } from '../testing/fakes'
import Setup from './Setup.svelte'

const SEAT = { passcode: 'ABC234', token: 'secret-token' }
const TABLE = setupMessage.setup // the real server's: player 0 places a Victory next, player 1 has one ship down
const W = TABLE.play_area.width_mm
const D = TABLE.play_area.depth_mm
const NEXT = TABLE.next!

/** The screen matrix a laid-out SVG would have: half size, its corner at (40, 100) of the window. */
const SCREEN = { a: 0.5, b: 0, c: 0, d: 0.5, e: 40, f: 100 }
/** A pointer position that many millimetres right and down of the SVG's top left corner. */
const at = (right: number, down: number) => ({ clientX: SCREEN.e + right * SCREEN.a, clientY: SCREEN.f + down * SCREEN.d })

const person = (name: string, isYou: boolean, faction: string, host = false): LobbySeat => ({
  taken: true, name, is_you: isYou, host, is_bot: false, bot: null, faction, ready: true, ships: 2, squadron_count: 0, points: 100,
})
/** The lobby of a game in setup, seen from seat `you`. */
function lobbyOf(you: number, seats?: LobbySeat[]): LobbyState {
  return {
    ...lobbyWithBot.lobby,
    passcode: SEAT.passcode,
    stage: 'setup',
    problems: [],
    is_host: you === 0,
    seats: seats ?? [person('Ada', you === 0, 'Galactic Empire', true), person('Grace', you === 1, 'Rebel Alliance')],
  }
}
/** The same table with the other player to place. */
function turnOf(player: number, table: SetupView = TABLE): SetupView {
  return { ...table, to_place: player, next: { ...NEXT, player } }
}
/** The same table with my second ship to place: the server's answer to a placement, once the turn is back. */
const secondShip = (): SetupView => ({ ...TABLE, next: { ...NEXT, index: 1 } })

const tell = async (table: SetupView) => {
  FakeSocket.last.receive({ type: 'setup', setup: table })
  await settle()
}
const refuse = async (message: string) => {
  FakeSocket.last.receive({ type: 'error', message })
  await settle()
}

async function setupScreen({ you = 0, table = TABLE as SetupView | null, open = true, lobby = lobbyOf(you), catalog = false } = {}) {
  installFakeApi({ '/options': { status: 200, body: OPTIONS }, ...(catalog ? { '/catalog': { status: 200, body: catalogFixture } } : {}) })
  enter(SEAT)
  const view = render(Setup, { connection: get(connection)! })
  if (open) FakeSocket.last.open()
  FakeSocket.last.receive({ type: 'lobby', lobby })
  await settle()
  if (table) await tell(table)
  return view
}

const sent = () => FakeSocket.last.sent.map((text) => JSON.parse(text))
const button = (name: string | RegExp) => screen.getByRole<HTMLButtonElement>('button', { name })
const press = (name: string | RegExp) => fireEvent.click(button(name))
/**
 * Whether a button says it cannot be used now. The setup controls say it with `aria-disabled` and
 * are never `disabled`: a browser takes the focus away from a button that becomes disabled.
 */
function off(control: HTMLButtonElement): boolean {
  expect(control.disabled).toBe(false)
  return control.getAttribute('aria-disabled') === 'true'
}
const table = () => screen.getByRole('application', { name: /^Play area/ })
const ghost = () => document.querySelector('[data-ghost]')
/** Where the ghost is drawn: read from the group that carries its pose. */
function ghostPose(): { x: number; y: number; heading: number } {
  const transform = ghost()!.querySelector('[data-hull-zone]')!.parentElement!.getAttribute('transform')!
  const [x, y, heading] = [...transform.matchAll(/-?\d+(?:\.\d+)?(?:e-?\d+)?/g)].map(Number)
  return { x, y, heading }
}
const highlights = () => [...document.querySelectorAll('[data-zone-highlight]')].map((el) => el.getAttribute('data-zone-highlight'))
/** Set the spot where the ghost is, without moving or turning it: a turn one way and back. */
async function pin(): Promise<void> {
  await press('Rotate left')
  await press('Rotate right')
}
/** Where "Place ship" would put the ship now: asked of the page by placing, read from the message. */
async function placed() {
  const before = sent().length
  await press('Place ship')
  const message = sent()[before]
  // Let the next press through: the server answers, here with a refusal that changes nothing on the table.
  await refuse('That overlaps the station.')
  return message as { type: string; x: number; y: number; heading_deg: number; speed: number }
}

/** Steps are added to millimetres with fractions: compare as a ruler would, not bit for bit. */
function near(message: { x: number; y: number }, x: number, y: number): void {
  expect(message.x).toBeCloseTo(x, 6)
  expect(message.y).toBeCloseTo(y, 6)
}

beforeEach(() => {
  installFakeSocket()
  Object.defineProperty(SVGElement.prototype, 'getScreenCTM', { configurable: true, value: () => SCREEN })
})
afterEach(() => {
  delete (SVGElement.prototype as { getScreenCTM?: unknown }).getScreenCTM
  leave()
  removeFakeSocket()
})

describe('Setup', () => {
  it('shows a refusal exactly as the server worded it: the page mends nothing', async () => {
    await setupScreen()
    await refuse('words the server sent, as they are')
    expect(screen.getByRole('alert').textContent).toBe('words the server sent, as they are')
  })

  it('draws the hull zone lines of the ships placed, from the shapes the server sent', async () => {
    const { container } = await setupScreen()
    const ships = [...container.querySelectorAll('[data-ship]')]
    expect(ships.length).toBeGreaterThan(0)
    ships.forEach((ship, index) => {
      const lines = [...ship.querySelectorAll('[data-hull-zone]')]
      expect(lines.map((line) => line.getAttribute('data-hull-zone'))).toEqual(TABLE.ships[index].zones.map(([zone]) => zone))
      expect(lines[0].getAttribute('points')).toBe(pointsOf(TABLE.ships[index].zones[0][1]))
    })
  })

  it('draws the ghost\'s hull zone lines from the next ship\'s own shapes, turned and moved by the ghost\'s pose', async () => {
    await setupScreen()
    const lines = () => [...ghost()!.querySelectorAll('[data-hull-zone]')]
    expect(lines().map((line) => line.getAttribute('data-hull-zone'))).toEqual(NEXT.local.zones.map(([zone]) => zone))
    // The outlines are the ship's own frame as sent; the group around them carries the pose (see `SetupNext.local`).
    expect(lines()[0].getAttribute('points')).toBe(pointsOf(NEXT.local.zones[0][1]))
    const [x, y] = centreOf(TABLE.zones[0])
    expect(lines()[0].parentElement!.getAttribute('transform')).toBe(`translate(${x} ${y}) rotate(${HEADING_UP_DEG})`)

    await fireEvent.click(table(), at(300, 800))
    await press('Rotate left')
    expect(lines()[0].parentElement!.getAttribute('transform')).toBe(
      `translate(300 ${D - 800}) rotate(${HEADING_UP_DEG + SETUP_STEPS.rotateDeg})`,
    )
    expect(lines()[0].getAttribute('points')).toBe(pointsOf(NEXT.local.zones[0][1])) // the shapes themselves never change
  })

  it('draws the server\'s table: its size, obstacles and the ships placed so far', async () => {
    const { container } = await setupScreen()
    expect(container.querySelector('svg.table')!.getAttribute('viewBox')).toBe(`0 0 ${W} ${D}`)
    expect(container.querySelectorAll('[data-obstacle]')).toHaveLength(TABLE.obstacles.length)
    expect(container.querySelectorAll('[data-ship]')).toHaveLength(TABLE.ships.length)
    expect(container.querySelectorAll('[data-zone]')).toHaveLength(TABLE.zones.length)
  })

  it('test_zone_highlight_on_my_turn_only: my zone and a ghost on my turn, neither on the other player\'s', async () => {
    await setupScreen()
    expect(highlights()).toEqual(['0'])
    expect(ghost()).not.toBeNull()
    expect(screen.getByRole('status', { name: 'Turn' }).textContent).toContain(`Your turn: place ${NEXT.name}`)

    await tell(turnOf(1))
    expect(highlights()).toEqual([])
    expect(ghost()).toBeNull()
    expect(screen.getByRole('status', { name: 'Turn' }).textContent).toContain(`Grace is placing ${NEXT.name}`)
  })

  it('keeps the controls in the page while the other player places: there, off, and saying why', async () => {
    await setupScreen()
    await tell(turnOf(1))
    expect(table().getAttribute('tabindex')).toBe('0') // still a stop for the Tab key, with the same role
    const controls = ['Place ship', 'Rotate left', 'Rotate right', 'Move left', 'Move right', 'Move up', 'Move down']
    for (const name of controls) expect(off(button(name))).toBe(true)
    expect(off(button('Place this ship automatically'))).toBe(true)
    expect(screen.getByText(/Waiting for Grace to place/)).toBeTruthy()

    // Nothing to steer and nothing to send: neither the buttons nor the table's keys do anything.
    for (const name of [...controls, 'Place this ship automatically']) await press(name)
    for (const key of ['ArrowLeft', 'q', 'Enter']) await fireEvent.keyDown(table(), { key })
    await fireEvent.click(table(), at(300, 800))
    expect(sent()).toEqual([])
    expect(ghost()).toBeNull()

    await tell(secondShip())
    expect(off(button('Rotate left'))).toBe(false)
    expect(screen.queryByText(/Waiting for Grace to place/)).toBeNull()
  })

  it('places two ships in a row from the keyboard on the table: the focus is still there each time the turn comes back', async () => {
    await setupScreen()
    const theTable = table()
    theTable.focus()
    await fireEvent.keyDown(theTable, { key: 'ArrowRight' })
    await fireEvent.keyDown(theTable, { key: 'Enter' })
    expect(sent()).toHaveLength(1)

    await tell(turnOf(1)) // the server's answer: the ship is down and the other player places
    expect(theTable.isConnected).toBe(true)
    expect(document.activeElement).toBe(theTable)
    expect(table()).toBe(theTable)

    await tell(secondShip()) // my turn again
    expect(document.activeElement).toBe(theTable)
    await fireEvent.keyDown(theTable, { key: 'ArrowLeft' })
    await fireEvent.keyDown(theTable, { key: 'Enter' })
    expect(sent()).toHaveLength(2)
    expect(sent()[1].type).toBe('place')

    await tell(turnOf(1, { ...TABLE, unplaced: [[], TABLE.unplaced[1]] })) // my last ship is down; the other player still places
    expect(document.activeElement).toBe(theTable)
  })

  it('places two ships in a row from the buttons by keyboard: "Place ship" keeps the focus through every answer', async () => {
    await setupScreen()
    await press('Move right')
    const place = button('Place ship')
    place.focus()
    await fireEvent.click(place)
    expect(sent()).toHaveLength(1)
    expect(document.activeElement).toBe(place) // waiting for the answer: off, and still where the focus is

    await tell(turnOf(1))
    expect(place.isConnected).toBe(true)
    expect(document.activeElement).toBe(place)
    expect(off(place)).toBe(true)

    await tell(secondShip())
    expect(document.activeElement).toBe(place)
    expect(button('Place ship')).toBe(place)
    await press('Move left')
    await fireEvent.click(place)
    expect(sent()).toHaveLength(2)

    await tell(turnOf(1, { ...TABLE, unplaced: [[], TABLE.unplaced[1]] }))
    expect(place.isConnected).toBe(true) // nothing left of mine to place, and the focus is not thrown to the page
    expect(document.activeElement).toBe(place)
  })

  it('the automatic buttons keep the focus too: one button that changes its words, never one that goes away', async () => {
    await setupScreen()
    const all = button('Place all my ships automatically')
    all.focus()
    await fireEvent.click(all)
    expect(button('Stop placing automatically')).toBe(all)
    await tell(turnOf(1))
    expect(document.activeElement).toBe(all)
    await fireEvent.click(all)
    expect(button('Place all my ships automatically')).toBe(all)
    expect(document.activeElement).toBe(all)
  })

  it('highlights the second seat\'s own zone on their turn', async () => {
    await setupScreen({ you: 1, table: turnOf(1) })
    expect(highlights()).toEqual(['1'])
    expect(ghost()).not.toBeNull()
  })

  it('starts the ghost in the middle of my zone, facing the other player', async () => {
    await setupScreen()
    const [x, y] = centreOf(TABLE.zones[0])
    expect(ghostPose()).toEqual({ x, y, heading: HEADING_UP_DEG })
    await pin()
    expect(await placed()).toMatchObject({ type: 'place', x, y, heading_deg: HEADING_UP_DEG })
  })

  it('starts the second seat\'s ghost in their zone, facing the first seat', async () => {
    await setupScreen({ you: 1, table: turnOf(1) })
    const [x1, y1] = centreOf(TABLE.zones[1])
    await pin()
    expect(await placed()).toMatchObject({ x: x1, y: y1, heading_deg: -HEADING_UP_DEG })
  })

  it('test_place_sends_pose_and_speed', async () => {
    await setupScreen()
    await fireEvent.click(table(), at(300, 800)) // 300 mm from the left, 800 mm down: in my zone at the bottom
    await press('Rotate left')
    const fastest = NEXT.speeds.at(-1)!
    await fireEvent.click(within(screen.getByRole('group', { name: 'Speed' })).getByRole('radio', { name: String(fastest) }))
    await press('Place ship')
    expect(sent()).toEqual([
      { type: 'place', x: 300, y: D - 800, heading_deg: HEADING_UP_DEG + SETUP_STEPS.rotateDeg, speed: fastest },
    ])
  })

  it('offers exactly the speeds the server allows for the next ship', async () => {
    await setupScreen()
    const speeds = () => within(screen.getByRole('group', { name: 'Speed' })).getAllByRole<HTMLInputElement>('radio')
    expect(speeds().map((radio) => Number(radio.value))).toEqual(NEXT.speeds)
    expect(speeds().filter((radio) => radio.checked)).toHaveLength(1)

    await tell({ ...TABLE, next: { ...NEXT, index: 1, speeds: [0, 3, 4] } })
    expect(speeds().map((radio) => Number(radio.value))).toEqual([0, 3, 4])
    await pin()
    expect((await placed()).speed).toBe(0)
  })

  it('follows the pointer until a click sets the spot, then stays put', async () => {
    await setupScreen()
    await fireEvent.pointerMove(table(), { ...at(200, 850), pointerType: 'mouse' })
    expect(ghostPose()).toMatchObject({ x: 200, y: D - 850 })

    await fireEvent.click(table(), at(500, 820))
    await fireEvent.pointerMove(table(), { ...at(100, 100), pointerType: 'mouse' })
    expect(await placed()).toMatchObject({ x: 500, y: D - 820 })

    await fireEvent.click(table(), at(520, 830)) // a second click moves it again
    expect(await placed()).toMatchObject({ x: 520, y: D - 830 })
  })

  it('asks for the spot to be set before "Place ship" works: where the mouse happened to leave the table is not a choice', async () => {
    await setupScreen()
    const hint = () => screen.queryByText(/Set the spot first/)
    expect(off(button('Place ship'))).toBe(true)
    expect(hint()).not.toBeNull()

    await fireEvent.pointerMove(table(), { ...at(5, 850), pointerType: 'mouse' }) // on its way out over the left edge
    expect(off(button('Place ship'))).toBe(true)
    await press('Place ship')
    await fireEvent.keyDown(table(), { key: 'Enter' })
    expect(sent()).toEqual([])

    await fireEvent.click(table(), at(300, 800))
    expect(off(button('Place ship'))).toBe(false)
    expect(hint()).toBeNull()

    await tell(secondShip()) // a new ship: its spot is to be set again
    expect(off(button('Place ship'))).toBe(true)
    await fireEvent.keyDown(table(), { key: 'ArrowUp' }) // the keyboard sets it as well as a click
    expect(off(button('Place ship'))).toBe(false)
  })

  it('a finger sets the spot by tapping: touching and sliding does not drag the ghost', async () => {
    await setupScreen()
    const before = ghostPose()
    await fireEvent.pointerMove(table(), { ...at(200, 850), pointerType: 'touch' })
    expect(ghostPose()).toEqual(before)
    await fireEvent.click(table(), at(200, 850))
    expect(await placed()).toMatchObject({ x: 200, y: D - 850 })
  })

  it('the second seat sees the table turned round, and place still sends the server\'s coordinates', async () => {
    const { container } = await setupScreen({ you: 1, table: turnOf(1) })
    expect(container.querySelector('g[data-table]')!.getAttribute('transform')).toBe(
      svgTransform(tableView(TABLE.play_area, 1)),
    )
    // The same spot on the screen as in the first seat's test: bottom of the screen, 300 mm from its left.
    await fireEvent.click(table(), at(300, 800))
    const message = await placed()
    expect(message.x).toBeCloseTo(W - 300, 6)
    expect(message.y).toBeCloseTo(800, 6)
    // That spot is inside the second seat's zone as the server sent it.
    const ys = TABLE.zones[1].map(([, y]) => y)
    expect(message.y).toBeGreaterThan(Math.min(...ys))
    expect(message.y).toBeLessThan(Math.max(...ys))
  })

  it('reads the pose out as the player sees the table, for either seat; what is sent stays the server\'s', async () => {
    const readout = () => document.querySelector('[data-pose]')!.textContent!.replace(/\s+/g, ' ')
    for (const you of [0, 1]) {
      const view = await setupScreen({ you, table: turnOf(you) })
      // Facing the other player is facing up the screen, whichever seat looks.
      expect(readout()).toContain(`heading ${HEADING_UP_DEG}°`)
      await fireEvent.click(table(), at(300, 800))
      // 300 mm from the left of the screen, and what is left of the depth under 800 mm from its bottom.
      expect(readout()).toContain(`${300}, ${Math.round(D - 800)} mm`)
      await press('Rotate left') // anticlockwise on the screen for both
      expect(readout()).toContain(`heading ${HEADING_UP_DEG + SETUP_STEPS.rotateDeg}°`)
      const message = await placed()
      expect(message.heading_deg).toBe((you === 0 ? HEADING_UP_DEG : -HEADING_UP_DEG) + SETUP_STEPS.rotateDeg)
      view.unmount()
      leave()
    }
  })

  it('arrow keys nudge and Q/E turn the ghost, only while the table has focus', async () => {
    await setupScreen()
    await pin()
    const start = await placed()

    // Keys pressed anywhere else do nothing: there is no handler on the page or the window.
    for (const target of [document.body, window, button('Place ship')]) {
      await fireEvent.keyDown(target, { key: 'ArrowRight' })
      await fireEvent.keyDown(target, { key: 'q' })
    }
    expect(await placed()).toEqual(start)

    table().focus()
    expect(document.activeElement).toBe(table())
    await fireEvent.keyDown(table(), { key: 'ArrowRight' })
    await fireEvent.keyDown(table(), { key: 'ArrowUp' })
    await fireEvent.keyDown(table(), { key: 'ArrowUp' })
    near(await placed(), start.x + SETUP_STEPS.nudgeMm, start.y + 2 * SETUP_STEPS.nudgeMm)
    await fireEvent.keyDown(table(), { key: 'ArrowLeft' })
    await fireEvent.keyDown(table(), { key: 'ArrowDown' })
    await fireEvent.keyDown(table(), { key: 'ArrowDown' })
    near(await placed(), start.x, start.y)

    await fireEvent.keyDown(table(), { key: 'q' })
    expect((await placed()).heading_deg).toBe(start.heading_deg + SETUP_STEPS.rotateDeg)
    await fireEvent.keyDown(table(), { key: 'E' })
    await fireEvent.keyDown(table(), { key: 'e' })
    expect((await placed()).heading_deg).toBe(start.heading_deg - SETUP_STEPS.rotateDeg)

    // With Shift held the steps are the fine ones.
    await fireEvent.keyDown(table(), { key: 'ArrowRight', shiftKey: true })
    near(await placed(), start.x + SETUP_STEPS.nudgeFineMm, start.y)
  })

  it('arrow keys move the ghost the way the second seat sees it', async () => {
    await setupScreen({ you: 1, table: turnOf(1) })
    const start = ghostPose()
    await fireEvent.keyDown(table(), { key: 'ArrowRight' })
    await fireEvent.keyDown(table(), { key: 'ArrowUp' })
    // Their right is the table's -x, and up the screen is toward the other player: the table's -y.
    near(await placed(), start.x - SETUP_STEPS.nudgeMm, start.y - SETUP_STEPS.nudgeMm)
  })

  it('the four move buttons do what the arrow keys do, as each seat sees the table', async () => {
    for (const you of [0, 1]) {
      const view = await setupScreen({ you, table: turnOf(you) })
      const start = ghostPose()
      const way = you === 0 ? 1 : -1 // the second seat's right and up are the table's -x and -y
      const moves = within(screen.getByRole('group', { name: 'Move' }))
      expect(moves.getAllByRole('button')).toHaveLength(4)
      await press('Move right')
      await press('Move up')
      await press('Move up')
      near(ghostPose(), start.x + way * SETUP_STEPS.nudgeMm, start.y + way * 2 * SETUP_STEPS.nudgeMm)
      await press('Move left')
      await press('Move down')
      near(await placed(), start.x, start.y + way * SETUP_STEPS.nudgeMm) // and a press sets the spot
      view.unmount()
      leave()
    }
  })

  it('the rotate buttons do what the keys do, and Enter on the table places', async () => {
    await setupScreen()
    await press('Rotate right')
    await press('Rotate right')
    await press('Rotate left')
    await fireEvent.keyDown(table(), { key: 'Enter' })
    expect(sent()).toHaveLength(1)
    expect(sent()[0].heading_deg).toBe(HEADING_UP_DEG - SETUP_STEPS.rotateDeg)
  })

  it('test_refusal_shown: the server\'s sentence above the table, and the ghost stays where it was', async () => {
    const { container } = await setupScreen()
    await fireEvent.click(table(), at(300, 400)) // the middle of the table: not my zone, and the page sends it anyway
    await press('Place ship')
    const asked = sent()[0]
    expect(asked).toMatchObject({ x: 300, y: D - 400 })

    await refuse('That is outside your deployment zone.')
    const alert = screen.getByRole('alert')
    expect(alert.textContent).toBe('That is outside your deployment zone.')
    expect(alert.compareDocumentPosition(container.querySelector('.play-area')!) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
    expect(ghost()).not.toBeNull()

    await press('Place ship') // nothing moved: the same pose is asked again, and the old refusal is gone meanwhile
    expect(screen.queryByRole('alert')).toBeNull()
    expect(sent()[1]).toEqual(asked)
  })

  it('repeats the refusal beside "Place ship", where a phone shows it; only the one above the table is announced', async () => {
    const { container } = await setupScreen()
    await fireEvent.click(table(), at(300, 400))
    await press('Place ship')
    await refuse('That is outside your deployment zone.')
    const said = screen.getAllByText('That is outside your deployment zone.')
    expect(said).toHaveLength(2)
    const beside = said.find((element) => element.getAttribute('role') !== 'alert')!
    expect(beside.parentElement).toBe(button('Place ship').parentElement)
    expect(container.querySelectorAll('[role="alert"], [aria-live="assertive"]')).toHaveLength(1)
    expect(beside.closest('[role="status"], [aria-live]')).toBeNull()
  })

  it('says so, without colour alone, when the ghost is not wholly inside my zone; the server still decides', async () => {
    await setupScreen()
    expect(screen.queryByText(/outside your deployment zone/)).toBeNull()
    expect(ghost()!.getAttribute('data-ghost')).toBe('inside')
    await fireEvent.click(table(), at(300, 400))
    expect(screen.getByText(/outside your deployment zone/)).toBeTruthy()
    expect(ghost()!.getAttribute('data-ghost')).toBe('outside')
    expect(off(button('Place ship'))).toBe(false)
  })

  it('sends one place per answer: a second press before the server answers is not sent', async () => {
    await setupScreen()
    await pin()
    await press('Place ship')
    expect(off(button('Place ship'))).toBe(true)
    await fireEvent.click(button('Place ship'))
    await fireEvent.keyDown(table(), { key: 'Enter' })
    expect(sent()).toHaveLength(1)

    await tell(secondShip()) // the server's answer: my next ship
    await pin()
    expect(off(button('Place ship'))).toBe(false)
  })

  it('a new ship starts from the middle of my zone again', async () => {
    await setupScreen()
    await fireEvent.click(table(), at(300, 800))
    await tell(secondShip())
    const [x, y] = centreOf(TABLE.zones[0])
    expect(ghostPose()).toEqual({ x, y, heading: HEADING_UP_DEG })
  })

  it('"Place this ship automatically" sends auto_place, once', async () => {
    await setupScreen()
    await press('Place this ship automatically')
    expect(sent()).toEqual([{ type: 'auto_place' }])
    await tell(secondShip())
    expect(sent()).toHaveLength(1) // one ship was asked for, one was placed
  })

  it('"Place all my ships automatically" asks again on each of my turns until stopped', async () => {
    await setupScreen()
    await press('Place all my ships automatically')
    expect(sent()).toEqual([{ type: 'auto_place' }])

    await tell(turnOf(1)) // the other player's turn: nothing is sent for them
    expect(sent()).toHaveLength(1)
    await tell(secondShip())
    expect(sent()).toHaveLength(2)

    await tell(turnOf(1))
    await press('Stop placing automatically')
    await tell(secondShip())
    expect(sent()).toHaveLength(2)
    expect(button('Place all my ships automatically')).toBeTruthy()
  })

  it('stops placing automatically when the server refuses', async () => {
    await setupScreen()
    await press('Place all my ships automatically')
    await refuse('There is no room left in your deployment zone for Victory II-class Star Destroyer.')
    expect(screen.getByRole('alert').textContent).toContain('There is no room left')
    await tell(secondShip())
    expect(sent()).toHaveLength(1)
    expect(screen.queryByRole('button', { name: 'Stop placing automatically' })).toBeNull()
  })

  it('stops placing automatically, and says so, when no answer comes: it does not ask a second time', async () => {
    await setupScreen()
    await press('Place all my ships automatically')
    expect(sent()).toEqual([{ type: 'auto_place' }])
    await vi.advanceTimersByTimeAsync(SEND_PENDING_MS)
    expect(sent()).toHaveLength(1) // a second auto_place could be answered "not your turn" once the first went through
    expect(button('Place all my ships automatically')).toBeTruthy()
    expect(screen.getByText(/No answer came/).closest('[role="status"]')).not.toBeNull()
    await vi.advanceTimersByTimeAsync(SEND_PENDING_MS * 3)
    expect(sent()).toHaveLength(1)

    await tell(secondShip()) // the answer, late: the player decides what next
    expect(sent()).toHaveLength(1)
    await press('Place all my ships automatically') // starting again is theirs to do, and clears the note
    expect(sent()).toHaveLength(2)
    expect(screen.queryByText(/No answer came/)).toBeNull()
  })

  it('a wait that ran out earlier does not stop a loop started afterwards', async () => {
    await setupScreen()
    await pin()
    await press('Place ship')
    await vi.advanceTimersByTimeAsync(SEND_PENDING_MS) // no answer to the place
    await press('Place all my ships automatically')
    expect(sent().map((message) => message.type)).toEqual(['place', 'auto_place'])
    expect(button('Stop placing automatically')).toBeTruthy()
  })

  it('leaves nothing running when the screen goes away while placing automatically', async () => {
    const view = await setupScreen()
    await press('Place all my ships automatically')
    const socket = FakeSocket.last
    expect(socket.sent).toHaveLength(1)
    view.unmount()
    socket.receive({ type: 'setup', setup: turnOf(1) })
    socket.receive({ type: 'setup', setup: secondShip() }) // my turn again, and nobody is there to ask
    await vi.advanceTimersByTimeAsync(SEND_PENDING_MS * 2)
    expect(socket.sent).toHaveLength(1)
    expect(vi.getTimerCount()).toBe(0)
  })

  it('lists each fleet\'s ships by name with how far each is: placed, next or waiting', async () => {
    await setupScreen()
    const fleets = screen.getByRole('list', { name: 'Fleets' })
    expect(fleets.closest('[role="application"]')).toBeNull() // ordinary text, outside the table
    const rowsOf = (name: string) =>
      within(within(fleets).getByRole('list', { name })).getAllByRole('listitem').map((item) => item.textContent!.replace(/\s+/g, ' ').trim())
    // Mine: every ship. The fixture has two of the same card to place and none down.
    expect(rowsOf('Your ships')).toEqual([`${NEXT.name} Next`, `${NEXT.name} Waiting`])
    // Theirs: what the message shows, which is the ship on the table and the card still to come.
    const theirs = rowsOf("Grace's ships")
    expect(theirs).toHaveLength(TABLE.ships.length + TABLE.unplaced[1].length)
    expect(theirs[0]).toBe(`${TABLE.ships[0].name} Placed`)
    expect(theirs[1]).toMatch(/ Next$/)

    await tell(turnOf(1, { ...TABLE, ships: [...TABLE.ships, { ...TABLE.ships[0], owner: 0, name: NEXT.name, card_id: NEXT.card_id }], unplaced: [TABLE.unplaced[0].slice(1), TABLE.unplaced[1]] }))
    expect(rowsOf('Your ships')).toEqual([`${NEXT.name} Placed`, `${NEXT.name} Next`])
  })

  describe('ships with names', () => {
    const NAMED = setupNamed.setup // the real server's
    const you = NAMED.to_place!
    const rowsOf = (list: string) =>
      within(screen.getByRole('list', { name: list })).getAllByRole('listitem')
        .map((item) => item.textContent!.replace(/\s+/g, ' ').trim())

    it('says the next ship\'s name in the turn line, on the table and, with its class, over the controls', async () => {
      await setupScreen({ you, table: NAMED })
      const { given_name: called, name: card, index } = NAMED.next!
      expect(screen.getByRole('status', { name: 'Turn' }).textContent).toBe(`Your turn: place ${called}.`)
      expect(screen.getByRole('application', { name: `Play area: steer ${called} into your deployment zone` })).toBeTruthy()
      const heading = screen.getByRole('heading', { name: called! })
      expect(heading.nextElementSibling!.textContent).toBe(`${card} ${index + 1}`)
      expect(rowsOf('Your ships')).toContain(`${called} ${card} ${index + 1} Next`)
    })

    it('says it to the other player as well', async () => {
      await setupScreen({ you: 1 - you, table: NAMED })
      const { given_name: called, name: card, index } = NAMED.next!
      expect(screen.getByRole('status', { name: 'Turn' }).textContent).toMatch(new RegExp(`is placing ${called}\\.$`))
      expect(screen.getByText(new RegExp(`to place ${called}\\.`))).toBeTruthy()
      expect(rowsOf(`${you === 0 ? 'Ada' : 'Grace'}'s ships`)).toContain(`${called} ${card} ${index + 1} Next`)
    })

    it('lists every placed ship by its name, and an unnamed one as before', async () => {
      const { container } = await setupScreen({ table: setupDone.setup })
      const ships = setupDone.setup.ships
      for (const [owner, list] of [[0, 'Your ships'], [1, "Grace's ships"]] as const) {
        const fleet = ships.filter((ship) => ship.owner === owner)
        const wanted = fleet.map((ship, index) =>
          ship.given_name ? `${ship.given_name} ${ship.name} ${index + 1} Placed` : `${ship.name} Placed`)
        expect(rowsOf(list)).toEqual(wanted)
        expect(fleet.some((ship) => ship.given_name)).toBe(true)
      }
      const labels = [...container.querySelectorAll('[data-ship-label] .name')].map((label) => label.textContent)
      expect(labels).toEqual(ships.map((ship) => ship.given_name ?? ship.name))
    })

    it('shows a name as text', async () => {
      const awkward = '"><b>x</b> 🚀'
      const next = { ...NEXT, given_name: awkward }
      await setupScreen({ table: { ...TABLE, next, unplaced_names: [[awkward, ''], ['', '']] } })
      expect(screen.getByRole('heading', { name: awkward })).toBeTruthy()
      expect(document.querySelector('.setup b')).toBeNull()
    })
  })

  it('shows every ship\'s name on the table unless the player turns that off; a tap on a ship then names it', async () => {
    const { container } = await setupScreen()
    const label = () => container.querySelector('[data-ship-label]')!
    const names = screen.getByRole<HTMLInputElement>('checkbox', { name: 'Show ship names' })
    expect(names.checked).toBe(true)
    expect(label().classList.contains('named')).toBe(true)

    await fireEvent.click(names)
    expect(label().classList.contains('named')).toBe(false)
    expect(label().textContent).toContain(TABLE.ships[0].name) // still in the page for a screen reader

    const before = ghostPose()
    await fireEvent.click(container.querySelector('[data-ship]')!, at(700, 100)) // a tap on the ship
    expect(label().classList.contains('named')).toBe(true)
    expect(container.querySelector('[data-selected]')).not.toBeNull()
    expect(ghostPose()).toEqual(before) // the ghost was not sent there
    expect(off(button('Place ship'))).toBe(true) // and no spot was set
    await fireEvent.click(container.querySelector('[data-ship]')!, at(700, 100)) // a second tap lets go
    expect(label().classList.contains('named')).toBe(false)
  })

  it('shows how far each fleet is, and names a bot as the server labels it', async () => {
    const bot = lobbyWithBot.lobby.seats[1]
    await setupScreen({ lobby: lobbyOf(0, [person('Ada', true, 'Galactic Empire'), bot]) })
    const rows = [...screen.getByRole('list', { name: 'Fleets' }).querySelectorAll(':scope > li')].map((item) =>
      item.textContent?.replace(/\s+/g, ' ').trim(),
    )
    expect(rows[0]).toContain('You')
    expect(rows[0]).toContain(`0 of ${TABLE.unplaced[0].length} placed`)
    expect(rows[1]).toContain(OPTIONS.bot_labels[bot.bot!])
    expect(rows[1]).toContain(`1 of ${TABLE.unplaced[1].length + 1} placed`)
  })

  it('says when every ship is down, and offers nothing more to place', async () => {
    await setupScreen({ table: { ...TABLE, to_place: null, next: null, done: true, unplaced: [[], []] } })
    expect(screen.getByRole('status', { name: 'Turn' }).textContent).toContain('Every ship is placed')
    expect(ghost()).toBeNull()
    expect(screen.queryByRole('button', { name: 'Place ship' })).toBeNull()
  })

  it('does not pretend to send while the page is not connected', async () => {
    await setupScreen({ open: false })
    await pin()
    expect(off(button('Place ship'))).toBe(true)
    expect(off(button('Place this ship automatically'))).toBe(true)
    await press('Place ship')
    await press('Place this ship automatically')
    expect(sent()).toEqual([])
    expect(TEXT.notSent).not.toBe('')
  })

  describe('without squadrons reads as it did before there were any', () => {
    const read = () => document.querySelector('.setup')!.textContent!.replace(/\s+/g, ' ')
    const noSquadronWords = () => {
      expect(read()).not.toMatch(/squadron/i)
      for (const one of document.querySelectorAll('.setup [aria-label], .setup [title]')) {
        expect(`${one.getAttribute('aria-label')} ${one.getAttribute('title')}`).not.toMatch(/squadron/i)
      }
    }

    it('in its help', async () => {
      await setupScreen({ catalog: true })
      expect(read()).toContain(
        'On your turn: click or tap the table to set the spot. With the table selected, the arrow keys move the ship, ' +
          'Q and E turn it and Enter places it; hold Shift for small steps. A click or tap on a placed ship names it. ' +
          "A ship's place is read out in millimetres",
      )
      expect(read()).not.toContain('If you find no place for a ship')
      noSquadronWords()
    })

    it('when all my ships are down and the other player\'s are not', async () => {
      await setupScreen({ table: { ...turnOf(1), unplaced: [[], TABLE.unplaced[1]] } })
      expect(screen.getByRole('heading', { name: 'All your ships are placed' })).toBeTruthy()
      noSquadronWords()
    })

    it('when placing automatically gets no answer', async () => {
      vi.useFakeTimers()
      try {
        await setupScreen()
        await press('Place all my ships automatically')
        await vi.advanceTimersByTimeAsync(SEND_PENDING_MS)
        expect(read()).toContain(
          'No answer came from the game server, so placing automatically has stopped. If the ship does not appear, try again.',
        )
        noSquadronWords()
      } finally {
        vi.useRealTimers()
      }
    })
  })

  it('waits for the table before drawing one', async () => {
    const { container } = await setupScreen({ table: null })
    expect(container.querySelector('svg.table')).toBeNull()
    expect(screen.getByRole('status', { name: 'Turn' }).textContent).toContain('Waiting for the table')
    expect(screen.getAllByRole('heading', { level: 1 })).toHaveLength(1)
  })

  it('lets the player ask again when no answer comes at all', async () => {
    await setupScreen()
    await pin()
    await press('Place ship')
    expect(off(button('Place ship'))).toBe(true)
    await vi.advanceTimersByTimeAsync(SEND_PENDING_MS)
    expect(off(button('Place ship'))).toBe(false)
  })

  it('leave goes home', async () => {
    await setupScreen()
    await press('Leave game')
    expect(get(seat)).toBeNull()
  })
})

describe('squadrons in setup', () => {
  const SQUADRONS = setupSquadrons.setup // the real server's: the second player may place a ship or a squadron
  const you = SQUADRONS.to_place!
  const TRAY = SQUADRONS.unplaced_squadrons[you]
  const NAMES: Record<string, string> = Object.fromEntries(catalogFixture.cards.map((card) => [card.id, card.name]))
  const RADIUS = SQUADRONS.squadron_radius_mm
  const SHIP = SQUADRONS.next!
  const begin = (table: SetupView = SQUADRONS) => setupScreen({ you, table, catalog: true })
  const turnLine = () => screen.getByRole('status', { name: 'Turn' }).textContent
  const tray = () => within(screen.getByRole('group', { name: 'What to place' }))
  const choice = (name: string | RegExp) => tray().getByRole<HTMLButtonElement>('button', { name })
  const chosen = () => tray().getAllByRole('button').filter((one) => one.getAttribute('aria-pressed') === 'true').map(words)
  const words = (element: Element) => element.textContent!.replace(/\s+/g, ' ').trim()
  const take = (card: string) => fireEvent.click(choice(new RegExp(NAMES[card])))
  /** Where the ghost of a squadron is, in the server's coordinates. */
  function spot(): { x: number; y: number } {
    const [x, y] = ghost()!.querySelector('.token')!.getAttribute('transform')!.match(/-?[\d.]+(?:e-?\d+)?/g)!.map(Number)
    return { x, y }
  }
  /** A pointer over a place given in the server's coordinates, for the second seat's view of the table. */
  const over = (x: number, y: number) => at(SQUADRONS.play_area.width_mm - x, y)
  /** After the first of a pair: the same table with that squadron down and the turn not over. */
  const begunPair = (): SetupView => ({
    ...SQUADRONS,
    may_place: ['squadron'],
    next: null,
    squadrons: [...SQUADRONS.squadrons, { ...SQUADRONS.squadrons[0], card_id: TRAY[0], name: NAMES[TRAY[0]], type: 'x-wing', owner: you, ...startingSpot }],
    unplaced_squadrons: SQUADRONS.unplaced_squadrons.map((cards, player) => (player === you ? cards.slice(1) : cards)),
  })
  const mineOnTable = SQUADRONS.ships.find((ship) => ship.owner === you)!
  const startingSpot = { x: startSpot(SQUADRONS, you)![0], y: startSpot(SQUADRONS, you)![1] }

  it('lets the player pick the ship or a squadron of the tray when both may be placed', async () => {
    await begin()
    expect(turnLine()).toBe(`Your turn: place ${SHIP.name} or two squadrons.`)
    expect(tray().getAllByRole('button').map(words)).toEqual([SHIP.name, ...TRAY.map((card) => `1 × ${NAMES[card]}`)])
    expect(chosen()).toEqual([SHIP.name])
    expect(ghost()!.querySelector('[data-hull-zone]')).not.toBeNull()
    expect(screen.getByRole('group', { name: 'Speed' })).toBeTruthy()
    expect(button('Place ship')).toBeTruthy()

    await take(TRAY[1])
    expect(chosen()).toEqual([`1 × ${NAMES[TRAY[1]]}`])
    expect(ghost()!.querySelector('circle.base')).not.toBeNull()
    expect(ghost()!.querySelector('[data-hull-zone]')).toBeNull()
    expect(screen.queryByRole('group', { name: 'Speed' })).toBeNull()
    expect(off(button('Rotate left'))).toBe(true) // a squadron has no heading
    expect(highlights()).toEqual([]) // not the ships' zone but the reach round my ships
    expect(document.querySelectorAll('[data-reach]').length).toBeGreaterThan(0)
    expect(table().getAttribute('aria-label')).toContain(NAMES[TRAY[1]])

    await fireEvent.click(choice(SHIP.name))
    expect(ghost()!.querySelector('[data-hull-zone]')).not.toBeNull()
    expect(document.querySelector('[data-reach]')).toBeNull()
  })

  it('sends the squadron\'s card and the centre of its base, once the spot is set', async () => {
    await begin()
    await take(TRAY[1])
    expect(off(button('Place squadron'))).toBe(true)
    await fireEvent.click(table(), over(startingSpot.x, startingSpot.y))
    await press('Place squadron')
    expect(sent()).toHaveLength(1)
    expect(sent()[0]).toMatchObject({ type: 'place_squadron', card: TRAY[1] })
    near(sent()[0], startingSpot.x, startingSpot.y)
  })

  it('moves the ghost with the pointer, a tap, the arrow keys and the Move buttons, and Enter places it', async () => {
    await begin()
    await take(TRAY[0])
    expect(spotFault(SQUADRONS, you, [spot().x, spot().y])).toBeNull() // it starts where it may stand
    await fireEvent.pointerMove(table(), { ...over(300, 700), pointerType: 'mouse' })
    near(spot(), 300, 700)
    await fireEvent.click(table(), over(320, 690)) // a tap comes as a click alone
    near(spot(), 320, 690)
    await fireEvent.pointerMove(table(), { ...over(100, 100), pointerType: 'mouse' })
    near(spot(), 320, 690)

    const step = SETUP_STEPS.nudgeMm // the second seat's right and up are the table's -x and -y
    await fireEvent.keyDown(table(), { key: 'ArrowRight' })
    await fireEvent.keyDown(table(), { key: 'ArrowUp' })
    near(spot(), 320 - step, 690 - step)
    await press('Move left')
    await fireEvent.keyDown(table(), { key: 'ArrowDown', shiftKey: true })
    near(spot(), 320, 690 - step + SETUP_STEPS.nudgeFineMm)
    await fireEvent.keyDown(table(), { key: 'q' })
    near(spot(), 320, 690 - step + SETUP_STEPS.nudgeFineMm)
    await fireEvent.keyDown(table(), { key: 'Enter' })
    expect(sent().map((message) => message.type)).toEqual(['place_squadron'])
  })

  it('shows the ghost as outside, in words too, when it is too far, overlaps or is off the setup area; the server still decides', async () => {
    await begin()
    await take(TRAY[0])
    const state = () => ghost()!.getAttribute('data-ghost')
    expect(state()).toBe('inside')
    const middle = centreOf(mineOnTable.base)
    for (const [where, sentence] of [
      [[middle[0], 200], /too far from your ships/],
      [middle, new RegExp(`overlaps ${mineOnTable.name}`)],
      [[middle[0], SQUADRONS.play_area.depth_mm + RADIUS], /outside the setup area/],
    ] as const) {
      await fireEvent.click(table(), over(where[0], where[1]))
      expect(state()).toBe('outside')
      expect(ghost()!.querySelector('.token.outside')).not.toBeNull()
      expect(screen.getByText(sentence)).toBeTruthy()
      expect(off(button('Place squadron'))).toBe(false)
    }
    await fireEvent.click(table(), over(startingSpot.x, startingSpot.y))
    expect(state()).toBe('inside')
    expect(screen.queryByText(/too far from|overlaps|outside the setup area/)).toBeNull()
  })

  it('in one column says it under the table too, where the ghost is', async () => {
    vi.stubGlobal('matchMedia', (query: string) => ({ matches: query === TABLE_ONE_COLUMN_QUERY }))
    const { container } = await begin()
    await take(TRAY[0])
    await fireEvent.click(table(), over(SQUADRONS.play_area.width_mm / 2, 200))
    expect(container.querySelector('.table-column')!.textContent).toMatch(/too far from your ships/)
    expect(container.querySelector('.side')!.textContent).toMatch(/too far from your ships/)
  })

  it('leaves the ships\' names off at first in a game with squadrons, whose places they would cover', async () => {
    const { container } = await begin()
    const names = screen.getByRole<HTMLInputElement>('checkbox', { name: 'Show ship names' })
    expect(names.checked).toBe(false)
    expect(container.querySelector('[data-ship-label].named')).toBeNull()
    await fireEvent.click(names)
    expect(names.checked).toBe(true)
    expect(container.querySelectorAll('[data-ship-label].named')).toHaveLength(SQUADRONS.ships.length)
    await tell(begunPair())
    expect(names.checked).toBe(true) // the player's own choice stays
  })

  it('after the first of a pair turns the ship\'s controls off and says one more', async () => {
    await begin()
    await take(TRAY[0])
    await tell(begunPair())
    expect(turnLine()).toBe('Your turn: place one more squadron.')
    expect(off(choice(SHIP.name))).toBe(true)
    expect(off(button('Rotate left'))).toBe(true)
    expect(screen.queryByRole('group', { name: 'Speed' })).toBeNull()
    expect(chosen()).toEqual([`1 × ${NAMES[TRAY[1]]}`]) // the first card is all down: the next one is taken
    await fireEvent.click(choice(SHIP.name))
    expect(chosen()).toEqual([`1 × ${NAMES[TRAY[1]]}`])
    expect(ghost()!.querySelector('circle.base')).not.toBeNull()
    expect(spot()).not.toEqual(startingSpot) // a new squadron starts at a free place, with its spot still to set
    expect(off(button('Place squadron'))).toBe(true)
  })

  it('keeps the card of the tray while it has more of it', async () => {
    const twice = { ...SQUADRONS, unplaced_squadrons: SQUADRONS.unplaced_squadrons.map((cards, player) => (player === you ? [TRAY[0], TRAY[1], TRAY[1]] : cards)) }
    await begin(twice)
    expect(choice(new RegExp(NAMES[TRAY[1]])).textContent).toContain('2')
    await take(TRAY[1])
    await tell({ ...begunPair(), unplaced_squadrons: twice.unplaced_squadrons.map((cards, player) => (player === you ? [TRAY[0], TRAY[1]] : cards)) })
    expect(chosen()).toEqual([`1 × ${NAMES[TRAY[1]]}`])
  })

  it('with every ship down asks for a squadron and does not guess which of the turn it is', async () => {
    await begin({ ...SQUADRONS, may_place: ['squadron'], next: null, unplaced: SQUADRONS.unplaced.map(() => []) })
    expect(turnLine()).toBe('Your turn: place a squadron.')
    expect(tray().queryByRole('button', { name: SHIP.name })).toBeNull()
    expect(chosen()).toHaveLength(1)
  })

  it('says that the squadrons wait when only the ship may go down', async () => {
    await begin({ ...SQUADRONS, may_place: ['ship'] })
    expect(turnLine()).toBe(`Your turn: place ${SHIP.name}.`)
    expect(screen.getByText(TEXT.squadronsWait)).toBeTruthy()
    for (const card of TRAY) {
      expect(off(choice(new RegExp(NAMES[card])))).toBe(true)
      await take(card)
    }
    expect(chosen()).toEqual([SHIP.name])
    expect(ghost()!.querySelector('[data-hull-zone]')).not.toBeNull()
  })

  it('says what the other player may be placing', async () => {
    const other = 1 - you
    await setupScreen({ you: other, table: SQUADRONS, catalog: true })
    expect(turnLine()).toBe(`Grace is placing ${SHIP.name} or two squadrons.`)
    await tell(begunPair())
    expect(turnLine()).toBe('Grace is placing a squadron.')
    expect(ghost()).toBeNull()
    for (const one of tray().getAllByRole<HTMLButtonElement>('button')) expect(off(one)).toBe(true)
  })

  it('draws the squadrons on the table and lists both fleets\' with how far each is', async () => {
    const { container } = await begin()
    expect(container.querySelectorAll('[data-squadron]')).toHaveLength(SQUADRONS.squadrons.length)
    const rows = (name: string) => within(screen.getByRole('list', { name })).getAllByRole('listitem').map(words)
    expect(rows('Your squadrons')).toEqual(TRAY.map((card) => `1 × ${NAMES[card]} Waiting`))
    expect(rows("Ada's squadrons")).toEqual([
      ...SQUADRONS.squadrons.map(({ name }) => `Ada: ${name} Placed`),
      ...SQUADRONS.unplaced_squadrons[1 - you].map((card) => `1 × ${NAMES[card]} Waiting`),
    ])
    const mineAll = SQUADRONS.ships.filter((ship) => ship.owner === you).length + SQUADRONS.unplaced[you].length + TRAY.length
    expect(screen.getByRole('list', { name: 'Fleets' }).textContent).toContain(`1 of ${mineAll} placed`)
  })

  it('says the type of a squadron with a name of its own: placed, waiting, in the tray and on the table', async () => {
    const [one] = SQUADRONS.squadrons
    const corran = { ...one, card_id: 'corran-horn', name: 'Corran Horn', type: 'e-wing', owner: 1 - you }
    const waiting = SQUADRONS.unplaced_squadrons.map(() => ['corran-horn'])
    const { container } = await begin({ ...SQUADRONS, squadrons: [corran], unplaced_squadrons: waiting })
    const rows = (name: string) => within(screen.getByRole('list', { name })).getAllByRole('listitem').map(words)
    expect(rows("Ada's squadrons")).toEqual(['Ada: Corran Horn E-wing Placed', '1 × Corran Horn E-wing Waiting'])
    expect(words(within(screen.getByRole('group', { name: 'What to place' })).getByRole('button', { name: /Corran/ })))
      .toBe('1 × Corran Horn (E-wing)')
    expect(words(container.querySelector('[data-squadron-label]')!)).toContain('Corran Horn (E-wing)')
  })

  it('takes several new squadrons of either player and the end of the turn in one message', async () => {
    const { container } = await begin()
    await take(TRAY[0])
    const [one] = SQUADRONS.squadrons
    const added = [0, 1, 2].map((index) => ({ ...one, owner: index % 2, x: 100 + 60 * index }))
    await tell({ ...SQUADRONS, to_place: 1 - you, may_place: ['squadron'], next: null, squadrons: [...SQUADRONS.squadrons, ...added] })
    expect(container.querySelectorAll('[data-squadron]')).toHaveLength(SQUADRONS.squadrons.length + 3)
    expect(ghost()).toBeNull()
    expect(turnLine()).toBe('Ada is placing a squadron.')
  })

  it('says so when the server placed a squadron as near as it fits, and when it left one out', async () => {
    const [one] = SQUADRONS.squadrons
    await begin({
      ...SQUADRONS,
      squadrons: [{ ...one, owner: you, nearest_free: true }, { ...one, nearest_free: false }],
      left_out_squadrons: SQUADRONS.left_out_squadrons.map((_, player) => (player === you ? [] : ['tie-bomber-squadron', 'tie-bomber-squadron'])),
    })
    const said = screen.getByRole('status', { name: 'Squadrons without room' })
    expect(words(said)).toBe(
      `There was no free place left for 2 × ${NAMES['tie-bomber-squadron']} of Ada: they are not in this game. ` +
        `There was no room left near your ships for ${one.name}, so the server placed it as near as it fits.`,
    )
    const rows = (name: string) => within(screen.getByRole('list', { name })).getAllByRole('listitem').map(words)
    expect(rows('Your squadrons')[0]).toBe(`You: ${one.name} Placed as near as it fits`)
    expect(rows("Ada's squadrons")).toContain(`2 × ${NAMES['tie-bomber-squadron']} Not in this game`)
  })

  it('says nothing about room when there was enough', async () => {
    await begin()
    expect(words(screen.getByRole('status', { name: 'Squadrons without room' }))).toBe('')
  })

  it('auto-place says what it places: the ship while one may go down, squadrons otherwise', async () => {
    await begin()
    await take(TRAY[0]) // the server still places the ship first
    await press('Place the next ship automatically')
    expect(sent()).toEqual([{ type: 'auto_place' }])
    await tell(begunPair())
    await press('Place squadrons automatically')
    expect(sent()).toHaveLength(2)
  })

  it('places the whole fleet automatically, through turns with squadrons alone, until nothing is left', async () => {
    await begin()
    await press('Place my whole fleet automatically')
    expect(sent()).toHaveLength(1)
    const alone = { ...SQUADRONS, may_place: ['squadron' as const], next: null, unplaced: SQUADRONS.unplaced.map(() => []) }
    await tell({ ...alone, to_place: 1 - you })
    expect(sent()).toHaveLength(1)
    await tell(alone)
    expect(sent()).toHaveLength(2)
    await tell({ ...alone, to_place: 1 - you, unplaced_squadrons: SQUADRONS.unplaced_squadrons.map((cards, player) => (player === you ? [] : cards)) })
    expect(screen.queryByRole('button', { name: 'Stop placing automatically' })).toBeNull()
    expect(sent()).toHaveLength(2)
  })

  describe('the rows of the placed squadrons', () => {
    /** Two of one card for me beside the server's own: mine are numbered. */
    const twoOfMine = (): SetupView => {
      const table = begunPair()
      const last = table.squadrons.at(-1)!
      return { ...table, squadrons: [...table.squadrons, { ...last, x: last.x + 3 * RADIUS }] }
    }
    const row = (name: string) => screen.getByRole<HTMLButtonElement>('button', { name: new RegExp(`^(You|Ada): ${name} Placed`) })
    const pressed = () => [...document.querySelectorAll('.fleets [aria-pressed="true"]')].map((one) => words(one.querySelector('.name')!))
    const named = () => [...document.querySelectorAll('[data-squadron-label].named')].map((one) => words(one).replace(/^.*?: /, ''))
    const marked = () => [...document.querySelectorAll('circle[data-selected]')].map((one) => [Number(one.getAttribute('cx')), Number(one.getAttribute('cy'))])

    it('name and highlight any squadron, either player\'s, and leave the ghost and its spot as they were', async () => {
      const table = twoOfMine()
      await begin(table)
      await press('Move left') // the spot is set
      const before = spot()
      const mine = NAMES[TRAY[0]]
      const [first, second] = table.squadrons.slice(-2)
      for (const [name, { x, y }] of [[`${mine} 1`, first], [`${mine} 2`, second], [table.squadrons[0].name, table.squadrons[0]]] as const) {
        row(name).focus()
        expect(document.activeElement).toBe(row(name))
        await fireEvent.click(row(name)) // what a browser makes of Enter and Space too
        expect(pressed()).toEqual([name])
        expect(named()).toEqual([name])
        expect(marked()).toEqual([[x, y]])
        expect(document.activeElement).toBe(row(name))
      }
      await fireEvent.click(row(table.squadrons[0].name)) // once more lets go
      expect([pressed(), named(), marked()]).toEqual([[], [], []])
      expect(spot()).toEqual(before)
      expect(off(button('Place squadron'))).toBe(false)
      expect(sent()).toEqual([])
    })

    it('mark the squadron that is clicked on the table while the other player places', async () => {
      const { container } = await begin({ ...twoOfMine(), to_place: 1 - you })
      const token = [...container.querySelectorAll('[data-squadron]')].at(-1)!
      await fireEvent.click(token, over(500, 500))
      expect([pressed(), named()]).toEqual([[`${NAMES[TRAY[0]]} 2`], [`${NAMES[TRAY[0]]} 2`]])
      await fireEvent.click(token, over(500, 500)) // once more lets go
      expect([pressed(), named()]).toEqual([[], []])
    })

    it('in one column bring the table into view, where the squadron is', async () => {
      vi.stubGlobal('matchMedia', (query: string) => ({ matches: query === TABLE_ONE_COLUMN_QUERY }))
      const scrolled = vi.fn()
      Element.prototype.scrollIntoView = function (this: Element) { scrolled(this.className) }
      try {
        await begin()
        const [one] = SQUADRONS.squadrons
        await fireEvent.click(row(one.name))
        expect(scrolled).toHaveBeenCalledTimes(1)
        expect(scrolled.mock.calls[0][0]).toContain('table-column')
        await fireEvent.click(row(one.name)) // letting go moves nothing
        expect(scrolled).toHaveBeenCalledTimes(1)
      } finally {
        delete (Element.prototype as { scrollIntoView?: unknown }).scrollIntoView
      }
    })
  })

  it('tells who steers with the keys why the ghost may not stand there, in a polite live region that is there before', async () => {
    await begin()
    await take(TRAY[0])
    const region = document.querySelector('.side [data-fault]')!
    expect(region.getAttribute('aria-live')).toBe('polite')
    expect(words(region)).toBe('')
    await fireEvent.click(table(), over(SQUADRONS.play_area.width_mm / 2, 200))
    expect(document.querySelector('.side [data-fault]')).toBe(region)
    expect(words(region)).toMatch(/too far from your ships/)
  })

  it('on my own turn takes a click on a placed squadron as a spot, like any other: the rows name it', async () => {
    const { container } = await begin()
    await take(TRAY[0])
    const [one] = SQUADRONS.squadrons
    await fireEvent.click(container.querySelector('[data-squadron]')!, over(one.x, one.y))
    expect(spot().x).toBeCloseTo(one.x, 6)
    expect(spot().y).toBeCloseTo(one.y, 6)
    expect(document.querySelector('.fleets [aria-pressed="true"]')).toBeNull()
    expect(container.querySelector('circle[data-selected]')).toBeNull()
    expect(container.querySelector('.can-pick-squadron')).toBeNull()
    expect(words(screen.getByText(/With the table selected/))).toContain(
      "A click or tap on a placed ship names it. A squadron is named by its button in the list of fleets, " +
        "and while the other player's turn lasts by a click or tap on it too.",
    )
  })

  it('works without the catalog: a squadron is then called by its card\'s id and drawn by its initials', async () => {
    await setupScreen({ you, table: SQUADRONS })
    await fireEvent.click(choice(/X-wing-squadron/))
    expect(ghost()!.querySelector('[data-initials]')!.textContent).toBe('XWS')
  })

  it('says when every ship and squadron is down', async () => {
    await begin({ ...SQUADRONS, to_place: null, may_place: [], next: null, done: true, unplaced: [[], []], unplaced_squadrons: [[], []] })
    expect(turnLine()).toBe('Every ship and squadron is placed. The battle is about to begin.')
  })

  it('points to the server\'s choice when a ship finds no place', async () => {
    await begin()
    expect(screen.getByText(TEXT.noPlaceForShip)).toBeTruthy()
  })
})

describe('the layout', () => {
  it('takes its one-column width from the config, as the game table does: no width is written in its style', async () => {
    vi.stubGlobal('matchMedia', (query: string) => ({ matches: query === TABLE_ONE_COLUMN_QUERY }))
    await setupScreen()
    expect(document.querySelector('.setup')!.classList.contains('stacked')).toBe(true)
  })

  it('is two columns in a wide window', async () => {
    vi.stubGlobal('matchMedia', () => ({ matches: false }))
    await setupScreen()
    expect(document.querySelector('.setup')!.classList.contains('stacked')).toBe(false)
  })
})

describe('the screens\' styles', () => {
  it('write no width of their own into a media query (a media query cannot read the config or the theme)', () => {
    const files = import.meta.glob('../**/*.{svelte,css}', { query: '?raw', import: 'default', eager: true })
    const widths = Object.entries(files).filter(([, text]) => /@media[^{]*\d/.test(String(text)))
    expect(widths.map(([name]) => name)).toEqual([])
  })
  it("let a click go through setup's ghost, which covers a placed ship when the pointer is on one", () => {
    const files = import.meta.glob('./Setup.svelte', { query: '?raw', import: 'default', eager: true })
    const css = String(files['./Setup.svelte']).split('<style>')[1]
    expect(css).toMatch(/\[data-ghost\] \{\s*pointer-events: none;\s*\}/)
  })
})
