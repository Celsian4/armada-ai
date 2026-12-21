import { fireEvent, render, screen, within } from '@testing-library/svelte'
import { get } from 'svelte/store'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { SEND_PENDING_MS, SETUP_STEPS, TEXT } from '../config'
import { lobbyWithBot, options as OPTIONS, setup as setupMessage } from '../lib/fixtures'
import { connection, enter, leave, seat } from '../lib/session'
import { centreOf, pointsOf, svgTransform, tableView } from '../lib/table'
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
  taken: true, name, is_you: isYou, host, is_bot: false, bot: null, faction, ready: true, ships: 2, points: 100,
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

const tell = async (table: SetupView) => {
  FakeSocket.last.receive({ type: 'setup', setup: table })
  await settle()
}
const refuse = async (message: string) => {
  FakeSocket.last.receive({ type: 'error', message })
  await settle()
}

async function setupScreen({ you = 0, table = TABLE as SetupView | null, open = true, lobby = lobbyOf(you) } = {}) {
  installFakeApi({ '/options': { status: 200, body: OPTIONS } })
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
const table = () => screen.getByRole('application', { name: /^Play area/ })
const ghost = () => document.querySelector('[data-ghost]')
const highlights = () => [...document.querySelectorAll('[data-zone-highlight]')].map((el) => el.getAttribute('data-zone-highlight'))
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
    expect(lines()[0].parentElement!.getAttribute('transform')).toBe(`translate(${x} ${y}) rotate(90)`)

    await fireEvent.click(table(), at(300, 800))
    await press('Rotate left')
    expect(lines()[0].parentElement!.getAttribute('transform')).toBe(
      `translate(300 ${D - 800}) rotate(${90 + SETUP_STEPS.rotateDeg})`,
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
    expect(screen.queryByRole('button', { name: 'Place ship' })).toBeNull()
    expect(screen.queryByRole('application')).toBeNull() // nothing on the table to steer
  })

  it('highlights the second seat\'s own zone on their turn', async () => {
    await setupScreen({ you: 1, table: turnOf(1) })
    expect(highlights()).toEqual(['1'])
    expect(ghost()).not.toBeNull()
  })

  it('starts the ghost in the middle of my zone, facing the other player', async () => {
    await setupScreen()
    const [x, y] = centreOf(TABLE.zones[0])
    expect(await placed()).toMatchObject({ type: 'place', x, y, heading_deg: 90 })
  })

  it('starts the second seat\'s ghost in their zone, facing the first seat', async () => {
    await setupScreen({ you: 1, table: turnOf(1) })
    const [x1, y1] = centreOf(TABLE.zones[1])
    expect(await placed()).toMatchObject({ x: x1, y: y1, heading_deg: -90 })
  })

  it('test_place_sends_pose_and_speed', async () => {
    await setupScreen()
    await fireEvent.click(table(), at(300, 800)) // 300 mm from the left, 800 mm down: in my zone at the bottom
    await press('Rotate left')
    const fastest = NEXT.speeds.at(-1)!
    await fireEvent.click(within(screen.getByRole('group', { name: 'Speed' })).getByRole('radio', { name: String(fastest) }))
    await press('Place ship')
    expect(sent()).toEqual([
      { type: 'place', x: 300, y: D - 800, heading_deg: 90 + SETUP_STEPS.rotateDeg, speed: fastest },
    ])
  })

  it('offers exactly the speeds the server allows for the next ship', async () => {
    await setupScreen()
    const speeds = () => within(screen.getByRole('group', { name: 'Speed' })).getAllByRole<HTMLInputElement>('radio')
    expect(speeds().map((radio) => Number(radio.value))).toEqual(NEXT.speeds)
    expect(speeds().filter((radio) => radio.checked)).toHaveLength(1)

    await tell({ ...TABLE, next: { ...NEXT, index: 1, speeds: [0, 3, 4] } })
    expect(speeds().map((radio) => Number(radio.value))).toEqual([0, 3, 4])
    expect((await placed()).speed).toBe(0)
  })

  it('follows the pointer until a click sets the spot, then stays put', async () => {
    await setupScreen()
    await fireEvent.pointerMove(table(), { ...at(200, 850), pointerType: 'mouse' })
    expect(await placed()).toMatchObject({ x: 200, y: D - 850 })

    await fireEvent.click(table(), at(500, 820))
    await fireEvent.pointerMove(table(), { ...at(100, 100), pointerType: 'mouse' })
    expect(await placed()).toMatchObject({ x: 500, y: D - 820 })

    await fireEvent.click(table(), at(520, 830)) // a second click moves it again
    expect(await placed()).toMatchObject({ x: 520, y: D - 830 })
  })

  it('a finger sets the spot by tapping: touching and sliding does not drag the ghost', async () => {
    await setupScreen()
    const before = await placed()
    await fireEvent.pointerMove(table(), { ...at(200, 850), pointerType: 'touch' })
    expect(await placed()).toMatchObject({ x: before.x, y: before.y })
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

  it('arrow keys nudge and Q/E turn the ghost, only while the table has focus', async () => {
    await setupScreen()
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
    const start = await placed()
    await fireEvent.keyDown(table(), { key: 'ArrowRight' })
    await fireEvent.keyDown(table(), { key: 'ArrowUp' })
    // Their right is the table's -x, and up the screen is toward the other player: the table's -y.
    near(await placed(), start.x - SETUP_STEPS.nudgeMm, start.y - SETUP_STEPS.nudgeMm)
  })

  it('the rotate buttons do what the keys do, and Enter on the table places', async () => {
    await setupScreen()
    await press('Rotate right')
    await press('Rotate right')
    await press('Rotate left')
    await fireEvent.keyDown(table(), { key: 'Enter' })
    expect(sent()).toHaveLength(1)
    expect(sent()[0].heading_deg).toBe(90 - SETUP_STEPS.rotateDeg)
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

  it('says so, without colour alone, when the ghost is not wholly inside my zone; the server still decides', async () => {
    await setupScreen()
    expect(screen.queryByText(/outside your deployment zone/)).toBeNull()
    expect(ghost()!.getAttribute('data-ghost')).toBe('inside')
    await fireEvent.click(table(), at(300, 400))
    expect(screen.getByText(/outside your deployment zone/)).toBeTruthy()
    expect(ghost()!.getAttribute('data-ghost')).toBe('outside')
    expect(button('Place ship').disabled).toBe(false)
  })

  it('sends one place per answer: a second press before the server answers is not sent', async () => {
    await setupScreen()
    await press('Place ship')
    expect(button('Place ship').disabled).toBe(true)
    await fireEvent.click(button('Place ship'))
    await fireEvent.keyDown(table(), { key: 'Enter' })
    expect(sent()).toHaveLength(1)

    await tell({ ...TABLE, next: { ...NEXT, index: 1 } }) // the server's answer: my next ship
    expect(button('Place ship').disabled).toBe(false)
  })

  it('a new ship starts from the middle of my zone again', async () => {
    await setupScreen()
    await fireEvent.click(table(), at(300, 800))
    await tell({ ...TABLE, next: { ...NEXT, index: 1 } })
    const [x, y] = centreOf(TABLE.zones[0])
    expect(await placed()).toMatchObject({ x, y, heading_deg: 90 })
  })

  it('"Place this ship automatically" sends auto_place, once', async () => {
    await setupScreen()
    await press('Place this ship automatically')
    expect(sent()).toEqual([{ type: 'auto_place' }])
    await tell({ ...TABLE, next: { ...NEXT, index: 1 } })
    expect(sent()).toHaveLength(1) // one ship was asked for, one was placed
  })

  it('"Place all my ships automatically" asks again on each of my turns until stopped', async () => {
    await setupScreen()
    await press('Place all my ships automatically')
    expect(sent()).toEqual([{ type: 'auto_place' }])

    await tell(turnOf(1)) // the other player's turn: nothing is sent for them
    expect(sent()).toHaveLength(1)
    await tell({ ...TABLE, next: { ...NEXT, index: 1 } })
    expect(sent()).toHaveLength(2)

    await tell(turnOf(1))
    await press('Stop placing automatically')
    await tell({ ...TABLE, next: { ...NEXT, index: 1 } })
    expect(sent()).toHaveLength(2)
    expect(button('Place all my ships automatically')).toBeTruthy()
  })

  it('stops placing automatically when the server refuses', async () => {
    await setupScreen()
    await press('Place all my ships automatically')
    await refuse('There is no room left in your deployment zone for Victory II-class Star Destroyer.')
    expect(screen.getByRole('alert').textContent).toContain('There is no room left')
    await tell({ ...TABLE, next: { ...NEXT, index: 1 } })
    expect(sent()).toHaveLength(1)
    expect(screen.queryByRole('button', { name: 'Stop placing automatically' })).toBeNull()
  })

  it('shows how far each fleet is, and names a bot as the server labels it', async () => {
    const bot = lobbyWithBot.lobby.seats[1]
    await setupScreen({ lobby: lobbyOf(0, [person('Ada', true, 'Galactic Empire'), bot]) })
    const fleets = screen.getByRole('list', { name: 'Fleets' })
    const rows = within(fleets).getAllByRole('listitem').map((item) => item.textContent?.replace(/\s+/g, ' ').trim())
    expect(rows[0]).toContain('You')
    expect(rows[0]).toContain(`0 of ${TABLE.unplaced[0].length} placed`)
    expect(rows[1]).toContain(OPTIONS.bots.find((b) => b.name === bot.bot)!.label)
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
    expect(button('Place ship').disabled).toBe(true)
    expect(button('Place this ship automatically').disabled).toBe(true)
    expect(sent()).toEqual([])
    expect(TEXT.notSent).not.toBe('')
  })

  it('waits for the table before drawing one', async () => {
    const { container } = await setupScreen({ table: null })
    expect(container.querySelector('svg.table')).toBeNull()
    expect(screen.getByRole('status', { name: 'Turn' }).textContent).toContain('Waiting for the table')
    expect(screen.getAllByRole('heading', { level: 1 })).toHaveLength(1)
  })

  it('lets the player ask again when no answer comes at all', async () => {
    await setupScreen()
    await press('Place ship')
    expect(button('Place ship').disabled).toBe(true)
    await vi.advanceTimersByTimeAsync(SEND_PENDING_MS)
    expect(button('Place ship').disabled).toBe(false)
  })

  it('leave goes home', async () => {
    await setupScreen()
    await press('Leave game')
    expect(get(seat)).toBeNull()
  })
})
