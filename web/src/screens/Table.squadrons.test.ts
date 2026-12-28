/** The game table in a game with squadrons, and that nothing of them is on the table of one without. */
import { fireEvent, render, screen, within } from '@testing-library/svelte'
import { get } from 'svelte/store'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import {
  COARSE_POINTER_QUERY, DECISION_LOCKOUT_MS, PREVIEW_DEBOUNCE_MS, SPOT_CHECK_TRIES, SPOT_STEPS, TEXT, TOUCH_TARGET_PX,
} from '../config'
import {
  catalog as CATALOG, gameAttack, gameAttackTarget, gameCourse, gameDamageChoice, gameDecision, gameDefenseToken,
  gameFaceup, gameRaidTokens, gameSquadronAction, gameSquadronAttack, gameSquadronChoice, gameSquadronMove,
  gameSquadronPlace, lobbyWithBot, options as OPTIONS, previewSpotIllegal, previewSpotLegal,
} from '../lib/fixtures'
import { connection, enter, leave } from '../lib/session'
import { apart, besideBase, distanceToPolygon, tableView, toSvg } from '../lib/table'
import type { GameView, LobbySeat, PendingDecision, Point, SpotPreviewResult } from '../lib/types'
import { option, withDecision } from '../testing/decisions'
import { FakeSocket, installFakeApi, installFakeSocket, removeFakeSocket, settle } from '../testing/fakes'
import Table from './Table.svelte'

const SEAT = { passcode: 'ABC234', token: 'secret-token' }
const person = (name: string, isYou: boolean, faction: string): LobbySeat => ({
  taken: true, name, is_you: isYou, host: !isYou, is_bot: false, bot: null, faction, ready: true,
  ships: 2, squadron_count: 0, points: 100,
})
const settleControl = async () => {
  await vi.advanceTimersByTimeAsync(DECISION_LOCKOUT_MS)
  await settle()
}
const tell = async (view: GameView) => {
  FakeSocket.last.receive({ type: 'game', view, clock: null })
  await settle()
  await settleControl()
}
async function table(view: GameView) {
  installFakeApi({ '/options': { status: 200, body: OPTIONS }, '/catalog': { status: 200, body: CATALOG } })
  enter(SEAT)
  const rendered = render(Table, { connection: get(connection)! })
  FakeSocket.last.open()
  const seats = [person('Ada', view.you === 0, 'Galactic Empire'), person('Grace', view.you === 1, 'Rebel Alliance')]
  FakeSocket.last.receive({ type: 'lobby', lobby: { ...lobbyWithBot.lobby, stage: 'playing', problems: [], seats } })
  await settle()
  await tell(view)
  return rendered
}

const sent = () => FakeSocket.last.sent.map((text) => JSON.parse(text))
const spots = () => sent().filter((message) => message.type === 'spot')
const asked = () => sent().filter((message) => message.type === 'preview_spot')
const answers = () => sent().filter((message) => message.type === 'answer' || message.type === 'spot')
const words = (element: Element | null) => (element?.textContent ?? '').replace(/\s+/g, ' ').trim()
const button = (name: string | RegExp) => screen.getByRole<HTMLButtonElement>('button', { name })
/** Whether a button does nothing now, though it can have the focus. */
const off = (name: string) => button(name).getAttribute('aria-disabled') === 'true'
const press = (name: string | RegExp) => fireEvent.click(button(name))
const area = () => document.querySelector<HTMLElement>('.play-area')!
const verdict = () => document.querySelector('[data-spot-verdict]')!
const ghost = () => document.querySelector<SVGGElement>('[data-ghost]')!
const ghostAt = (): Point => {
  const [, x, y] = /translate\((\S+) (\S+)\)/.exec(ghost().querySelector('.token')!.getAttribute('transform')!)!
  return [Number(x), Number(y)]
}
const row = (uid: number) => document.querySelector(`[data-squadron-row="${uid}"] button`)!
const onTable = (uid: number) => document.querySelector(`[data-squadron="${uid}"]`)!
const mark = (selector: string) => [...document.querySelectorAll<HTMLElement>(selector)]

/** One pixel of the screen is half a millimetre of the table. */
const SCALE = 2
const client = (view: GameView, point: Point) => {
  const [x, y] = toSvg(tableView(view.scene.play_area, view.you), point)
  return { clientX: x * SCALE, clientY: y * SCALE }
}
const mouse = (at: { clientX: number; clientY: number }) => ({ ...at, pointerType: 'mouse' })
/** A click as a browser makes one: a PointerEvent that says what clicked. */
function clickEvent(at: object): MouseEvent {
  const event = new MouseEvent('click', { bubbles: true, cancelable: true, ...at })
  if ('pointerType' in at) Object.defineProperty(event, 'pointerType', { value: at.pointerType })
  return event
}
const answerSpot = async (result: Partial<SpotPreviewResult> = {}, at = asked().at(-1)) => {
  const { x, y } = at
  const allowed = { legal: true, reason: null, engages: [], attacks: [] }
  FakeSocket.last.receive({ type: 'preview_spot', x, y, result: { ...allowed, ...result } })
  await settle()
}
/** Let the page ask about the spot the ghost is at, and allow it. */
const allow = async (result: Partial<SpotPreviewResult> = {}) => {
  await vi.advanceTimersByTimeAsync(PREVIEW_DEBOUNCE_MS)
  await answerSpot(result)
}

const MOVE = gameSquadronMove.view
const PLACE = gameSquadronPlace.view
const HOME: Point = MOVE.scene.squadrons.find((one) => one.uid === 8)!.centre
const TO: Point = [HOME[0] - 60, HOME[1] - 40]
const pendingOf = (view: GameView) => view.scene.pending as PendingDecision
const optionSpots = (view: GameView) =>
  pendingOf(view).options!.flatMap((one): Point[] => (one.kind === 'spot' ? [[one.x, one.y]] : []))

beforeEach(() => {
  installFakeSocket()
  Object.defineProperty(SVGElement.prototype, 'getScreenCTM', {
    configurable: true, value: () => ({ a: SCALE, b: 0, c: 0, d: SCALE, e: 0, f: 0 }),
  })
})
afterEach(() => {
  leave()
  removeFakeSocket()
  delete (SVGElement.prototype as { getScreenCTM?: unknown }).getScreenCTM
})

/** One event of a pointer on the ghost, straight on the element. */
function pointer(type: string, at: object): void {
  const event = new MouseEvent(type, { bubbles: true, cancelable: true, button: 0, ...at })
  Object.defineProperty(event, 'pointerId', { value: 1 })
  ghost().dispatchEvent(event)
}

async function drag(view: GameView, from: Point, to: Point) {
  const [start, end] = [client(view, from), client(view, to)]
  pointer('pointerdown', start)
  pointer('pointermove', end)
  pointer('pointerup', end)
  ghost().dispatchEvent(new MouseEvent('click', { bubbles: true, ...end })) // as a browser ends a drag
  await settle()
}

describe('moving a squadron', () => {
  it('starts with the ghost where the squadron is, its reach as a circle and the suggested spots as dots', async () => {
    await table(MOVE)
    expect(ghostAt()).toEqual(HOME)
    // its name would hide the ghost
    expect(document.querySelector('[data-squadron-label="8"]')!.classList.contains('named')).toBe(false)
    const reach = document.querySelector('[data-reach]')!
    expect(Number(reach.getAttribute('r'))).toBe(pendingOf(MOVE).spot!.reach_mm)
    expect(mark('[data-suggestion]')).toHaveLength(optionSpots(MOVE).length - 1) // not the one it is on
  })

  it.each<[string, () => Promise<unknown>, Point]>([
    ['a drag', () => drag(MOVE, HOME, TO), TO],
    ['a click', async () => fireEvent(area(), clickEvent(mouse(client(MOVE, TO)))), TO],
    ['the arrow keys', async () => {
      await fireEvent.keyDown(area(), { key: 'ArrowRight' })
      await fireEvent.keyDown(area(), { key: 'ArrowUp', shiftKey: true })
    }, [HOME[0] - SPOT_STEPS.nudgeMm, HOME[1] - SPOT_STEPS.nudgeFineMm]], // seen from the far side
  ])('%s and Confirm send the spot', async (_, act, expected) => {
    await table(MOVE)
    await act()
    await settle()
    await allow()
    await press('Confirm move')
    expect(spots()).toHaveLength(1)
    const [{ x, y, answered }] = spots()
    expect([x, y]).toEqual([expect.closeTo(expected[0], 6), expect.closeTo(expected[1], 6)])
    expect(answered).toBe(MOVE.answered)
    expect(answers()).toHaveLength(1)
  })

  it('takes the arrow keys and Escape in its control too, and its buttons', async () => {
    await table(MOVE)
    await fireEvent.keyDown(button('Stay'), { key: 'ArrowLeft' })
    await press('Move the ghost left')
    expect(ghostAt()[0]).toBeCloseTo(HOME[0] + 2 * SPOT_STEPS.nudgeMm)
    await fireEvent.keyDown(button('Stay'), { key: 'Escape' })
    expect(ghostAt()).toEqual(HOME)
  })

  it('confirms with Enter on the table, and puts the ghost back with Escape', async () => {
    await table(MOVE)
    await fireEvent.keyDown(area(), { key: 'ArrowLeft' })
    await fireEvent.keyDown(area(), { key: 'Escape' })
    expect(ghostAt()).toEqual(HOME)
    await fireEvent.keyDown(area(), { key: 'ArrowLeft' })
    await allow()
    await fireEvent.keyDown(area(), { key: 'Enter' })
    expect(spots()).toHaveLength(1)
  })

  it('asks about the spot at most once in a while, also while it is dragged', async () => {
    await table(MOVE)
    for (let step = 1; step <= 10; step += 1) {
      await drag(MOVE, ghostAt(), [HOME[0] - 8 * step, HOME[1]])
      await vi.advanceTimersByTimeAsync(PREVIEW_DEBOUNCE_MS / 5)
    }
    expect(asked()).toHaveLength(2)
    await vi.advanceTimersByTimeAsync(PREVIEW_DEBOUNCE_MS)
    expect(asked().at(-1).x).toBeCloseTo(HOME[0] - 80)
  })

  it('does not scroll the page under the finger that drags the ghost, and does under any other', async () => {
    await table(MOVE)
    const slide = () => fireEvent(ghost(), new Event('touchmove', { bubbles: true, cancelable: true }))
    expect(await slide()).toBe(true)
    pointer('pointerdown', client(MOVE, HOME))
    expect(await slide()).toBe(false)
    pointer('pointerup', client(MOVE, HOME))
    expect(await slide()).toBe(true)
  })

  it('drops a late answer about an older spot, and cannot be confirmed until the new one is answered', async () => {
    await table(MOVE)
    await vi.advanceTimersByTimeAsync(PREVIEW_DEBOUNCE_MS)
    const first = asked().at(-1)
    await fireEvent.keyDown(area(), { key: 'ArrowRight' })
    await answerSpot({}, first)
    expect(verdict().getAttribute('data-spot-verdict')).toBe('checking')
    expect(off('Confirm move')).toBe(true)
    await vi.advanceTimersByTimeAsync(PREVIEW_DEBOUNCE_MS)
    await answerSpot({}, first) // the second is asked: the first one's answer comes once more
    expect(off('Confirm move')).toBe(true)
    await answerSpot()
    expect(off('Confirm move')).toBe(false)
  })

  it('says why a spot is refused, in a polite live region, marks the ghost and does not confirm it', async () => {
    await table(MOVE)
    await allow({ legal: false, reason: previewSpotIllegal.result.reason })
    expect(words(verdict())).toBe(previewSpotIllegal.result.reason)
    expect(verdict().getAttribute('role')).toBe('status')
    expect(ghost().querySelector('.token')!.classList.contains('outside')).toBe(true)
    expect(off('Confirm move')).toBe(true)
    await fireEvent.keyDown(area(), { key: 'Enter' })
    expect(spots()).toEqual([])
  })

  it('shows and says whom it would be engaged with and what would be in reach, and promises no attack', async () => {
    await table(MOVE)
    await allow({ engages: previewSpotLegal.result.engages, attacks: [4, 0] })
    expect(words(verdict())).toBe(
      'Engaged there with Mandalorian Gauntlet Fighter 2. ' +
        'In reach from there: Mandalorian Gauntlet Fighter 2, Victory II-class Star Destroyer.',
    )
    expect(mark('[data-engages]').map((one) => one.dataset.engages)).toEqual(['4'])
    expect(mark('[data-in-reach]').map((one) => one.dataset.inReach)).toEqual(['4', '0'])
    expect(words(screen.getByRole('region', { name: 'Your decision' }))).not.toMatch(/(can|could|will) attack/i)
  })

  /** The server answers the check it is asked for with an error. */
  const failCheck = async () => {
    await vi.advanceTimersByTimeAsync(PREVIEW_DEBOUNCE_MS)
    FakeSocket.last.receive({ type: 'error', message: 'No spot is asked for.' })
    await settle()
  }

  it('asks again when an error comes in place of an answer, and stays closed until one comes', async () => {
    await table(MOVE)
    await drag(MOVE, HOME, TO)
    await failCheck()
    expect(off('Confirm move')).toBe(true)
    expect(verdict().getAttribute('data-spot-verdict')).toBe('checking')
    await press('Confirm move')
    expect(spots()).toEqual([])
    await allow()
    expect(asked()).toHaveLength(2)
    expect(asked()[1]).toEqual(asked()[0])
    expect(off('Confirm move')).toBe(false)
  })

  it('gives a spot up after a few tries, says so, and still takes a suggested one or "Stay"', async () => {
    await table(MOVE)
    await drag(MOVE, HOME, TO)
    for (let times = 0; times < SPOT_CHECK_TRIES + 2; times += 1) await failCheck()
    expect(asked()).toHaveLength(SPOT_CHECK_TRIES)
    expect(words(verdict())).toBe(TEXT.spotUncheckedMove)
    expect(off('Confirm move')).toBe(true)
    expect(button('Stay').disabled).toBe(false)
    await press('Next suggested spot')
    expect(words(verdict())).toBe(TEXT.spotSuggested)
    expect(off('Confirm move')).toBe(false)
    await press('Confirm move')
    const [x, y] = optionSpots(MOVE)[1]
    expect(spots()).toEqual([{ type: 'spot', x, y, answered: MOVE.answered }])
  })

  it('does not take a suggested spot that the server then refuses', async () => {
    await table(MOVE)
    for (let times = 0; times < SPOT_CHECK_TRIES; times += 1) await failCheck()
    await press('Next suggested spot')
    await allow({ legal: false, reason: previewSpotIllegal.result.reason })
    expect(off('Confirm move')).toBe(true)
  })

  it('keeps the focus, and so the arrow keys, on Confirm while the ghost moves', async () => {
    await table(MOVE)
    await allow()
    const confirm = button('Confirm move')
    confirm.focus()
    for (let times = 0; times < 2; times += 1) {
      await fireEvent.keyDown(document.activeElement!, { key: 'ArrowUp' })
      expect(off('Confirm move')).toBe(true)
      expect(document.activeElement).toBe(confirm)
    }
    expect(apart(ghostAt(), HOME)).toBeCloseTo(2 * SPOT_STEPS.nudgeMm)
  })

  it('tells of the keys only where there is likely a keyboard, and of fingers otherwise', async () => {
    const said = () =>
      `${words(screen.getByRole('region', { name: 'Your decision' }))} ${area().getAttribute('aria-label')}`
    const first = await table(MOVE)
    expect(said()).toMatch(/arrow keys.*Shift.*Enter.*Escape/)
    first.unmount()
    leave()
    vi.stubGlobal('matchMedia', (query: string) => ({ matches: query === COARSE_POINTER_QUERY }))
    try {
      const second = await table(MOVE)
      expect(said()).toMatch(/finger.*tap a spot.*arrow buttons/)
      expect(said()).not.toMatch(/keys|Shift|Enter|Escape|click/i)
      second.unmount()
      leave()
      await table(PLACE)
      expect(said()).toMatch(/finger.*tap a spot.*arrow buttons/)
      expect(said()).not.toMatch(/keys|Shift|Enter|Escape|click/i)
    } finally {
      vi.unstubAllGlobals()
      installFakeSocket()
    }
  })

  it('sends one message for a double press', async () => {
    await table(MOVE)
    await allow()
    const confirm = button('Confirm move')
    await fireEvent.click(confirm)
    await fireEvent.click(confirm)
    await fireEvent.keyDown(area(), { key: 'Enter' })
    expect(answers()).toHaveLength(1)
  })

  it('"Stay" is one press, without waiting for a check, wherever the ghost is', async () => {
    await table(MOVE)
    await fireEvent.keyDown(area(), { key: 'ArrowRight' })
    await press('Stay')
    expect(answers()).toEqual([{ type: 'spot', x: HOME[0], y: HOME[1], answered: MOVE.answered }])
  })

  it('goes through the suggested spots with its buttons, and takes one by a tap near it', async () => {
    await table(MOVE)
    const [first, second] = optionSpots(MOVE).slice(1)
    await press('Next suggested spot')
    expect(ghostAt()).toEqual(first)
    await press('Next suggested spot')
    expect(ghostAt()).toEqual(second)
    expect(words(document.querySelector('[data-suggested]'))).toMatch(/^Suggested spot 2 of/)
    const near: Point = [first[0] + (TOUCH_TARGET_PX / 2 - 1) / SCALE, first[1]]
    await fireEvent(area(), clickEvent({ ...client(MOVE, near), pointerType: 'touch' }))
    expect(ghostAt()).toEqual(first)
    await fireEvent(area(), clickEvent(mouse(client(MOVE, near)))) // a mouse means what it points at
    expect(apart(ghostAt(), near)).toBeLessThan(1e-6)
  })

  it('names a squadron by its row without moving the ghost or sending anything', async () => {
    await table(MOVE)
    await vi.advanceTimersByTimeAsync(PREVIEW_DEBOUNCE_MS)
    const before = sent()
    await fireEvent.click(row(7))
    expect(row(7).getAttribute('aria-pressed')).toBe('true')
    expect(document.querySelector('[data-panel-squadron="7"]')).toBeTruthy()
    expect(ghostAt()).toEqual(HOME)
    expect(sent()).toEqual(before)
  })

  it('has no touch areas around the squadrons: the ground beside them is the table\'s', async () => {
    await table(MOVE)
    expect(mark('[data-touch]')).toEqual([])
    await tell({ ...gameSquadronChoice.view, answered: MOVE.answered + 1 })
    expect(mark('[data-touch]').length).toBeGreaterThan(0)
  })

  it('starts the next decision afresh, and keeps the ghost when the same one is sent again', async () => {
    await table(MOVE)
    await drag(MOVE, HOME, TO)
    const at = ghostAt()
    await tell(MOVE)
    expect(ghostAt()).toEqual(at)
    await tell({ ...MOVE, answered: MOVE.answered + 1 })
    expect(ghostAt()).toEqual(HOME)
  })
})

describe('placing a squadron beside the ship that moved onto it', () => {
  const { squadron: uid, ship: beside } = pendingOf(PLACE).spot!
  const ship = PLACE.scene.ships.find((one) => one.uid === beside)!
  const { radius } = PLACE.scene.squadrons.find((one) => one.uid === uid)!

  it('does not draw the last move, which would run through the spots, and draws it again afterwards', async () => {
    await table(PLACE)
    expect(PLACE.scene.trace).toBeTruthy()
    expect(screen.queryByRole('button', { name: 'Last move' })).toBeNull()
    expect(document.querySelector('[data-trace-words]')).toBeNull()
    const view = withDecision(PLACE, gameSquadronChoice.view.scene.pending as PendingDecision)
    await tell({ ...view, answered: PLACE.answered + 1 })
    expect(button('Last move')).toBeTruthy()
  })

  it('starts at the first suggestion, with no reach and no "Stay"', async () => {
    await table(PLACE)
    expect(ghostAt()).toEqual(optionSpots(PLACE)[0])
    expect(document.querySelector('[data-reach]')).toBeNull()
    expect(screen.queryByRole('button', { name: 'Stay' })).toBeNull()
  })

  it('keeps a dragged ghost touching the ship', async () => {
    await table(PLACE)
    const to: Point = [ship.pose[0] + 150, ship.pose[1] + 90]
    await drag(PLACE, ghostAt(), to)
    expect(distanceToPolygon(ghostAt(), ship.base)).toBeCloseTo(radius)
    expect(apart(ghostAt(), besideBase(ship.base, radius, to))).toBeLessThan(1e-6)
    await allow()
    await press('Confirm placement')
    expect(spots()).toHaveLength(1)
  })

  it('takes a click on the ship itself, and on a base under it, as one on the table', async () => {
    await table(PLACE)
    const middle: Point = [ship.pose[0], ship.pose[1]]
    await press('Next suggested spot')
    const before = ghostAt()
    await fireEvent(document.querySelector(`[data-ship="${ship.card_id}"]`)!, clickEvent(mouse(client(PLACE, middle))))
    expect(ghostAt()).not.toEqual(before)
    expect(mark('.ship-name.named')).toEqual([]) // a name would lie over the spots
    await press('Next suggested spot')
    const again = ghostAt()
    await fireEvent(onTable(uid), clickEvent(mouse(client(PLACE, middle))))
    expect(ghostAt()).not.toEqual(again)
  })

  it('can be finished where nothing beside the ship has room: the one place is taken exactly as sent', async () => {
    const far: Point = [120.5, 130.25]
    const only = withDecision(PLACE, {
      ...pendingOf(PLACE), options: [option(0, 'x', { kind: 'spot', x: far[0], y: far[1] })],
    })
    await table(only)
    expect(ghostAt()).toEqual(far)
    await fireEvent.keyDown(area(), { key: 'ArrowLeft' })
    expect(ghostAt()).not.toEqual(far) // beside the ship
    await fireEvent(area(), clickEvent({ ...client(only, [far[0] + 2, far[1]]), pointerType: 'touch' }))
    expect(ghostAt()).toEqual(far)
    await fireEvent.keyDown(area(), { key: 'ArrowLeft' })
    await press('Next suggested spot')
    expect(ghostAt()).toEqual(far)
    await allow()
    await press('Confirm placement')
    expect(spots()).toEqual([{ type: 'spot', x: far[0], y: far[1], answered: only.answered }])
  })
})

describe('choosing a squadron', () => {
  const CHOICE = gameSquadronChoice.view

  it('activates by its button or by a click on it, and once', async () => {
    await table(CHOICE)
    await press(/^Activate X-wing Squadron/)
    expect(answers()).toEqual([{ type: 'answer', option: 1, answered: CHOICE.answered }])
    await tell({ ...CHOICE, answered: CHOICE.answered + 1 })
    await fireEvent.click(onTable(8))
    await fireEvent.click(onTable(8))
    expect(answers().slice(1)).toEqual([{ type: 'answer', option: 1, answered: CHOICE.answered + 1 }])
  })

  it('rings the ones offered and says that they can be clicked', async () => {
    await table(CHOICE)
    expect(mark('[data-offered]').map((one) => one.dataset.targetSquadron).sort()).toEqual(['7', '8', '9'])
    expect(screen.getByText(TEXT.pickSquadronOnTable)).toBeTruthy()
  })

  it('a click on any other only names it: its row, its card, its outline', async () => {
    await table(CHOICE)
    await fireEvent.click(onTable(4))
    expect(answers()).toEqual([])
    expect(row(4).getAttribute('aria-pressed')).toBe('true')
    expect(onTable(4).querySelector('[data-selected]')).toBeTruthy()
    const shown = document.querySelector<HTMLElement>('[data-panel-squadron="4"]')!
    expect(within(shown).getByRole('article')).toBeTruthy() // the card
    expect(screen.queryByRole('tabpanel')).toBeNull()
    await fireEvent.click(screen.getAllByRole('tab')[0])
    expect(screen.getByRole('tabpanel')).toBeTruthy()
    expect(document.querySelector('[data-panel-squadron]')).toBeNull()
  })

  it('a click on the squadron asked what it does takes up its move', async () => {
    const { view } = gameSquadronAction
    await table(view)
    expect(screen.getByText(TEXT.pickToMove)).toBeTruthy()
    await fireEvent.click(onTable(8))
    expect(answers()).toEqual([{ type: 'answer', option: 0, answered: view.answered }])
  })

  it('says what it may do: move or attack in the Squadron phase, both by a command, "Done" once it has', async () => {
    const { view } = gameSquadronAction
    await table(view)
    expect(screen.getByText(TEXT.actsInPhase)).toBeTruthy()
    expect(button('Do nothing')).toBeTruthy()
    const log = [
      ...view.log,
      { round: 1, phase: 'ship', kind: 'squadron_activated', squadron: 8, by_command: true },
      { round: 1, phase: 'ship', kind: 'squadron_moved', squadron: 8, from: [1, 1], to: [2, 2] },
    ] as GameView['log']
    const byCommand = withDecision({ ...view, log, log_from: 0, answered: view.answered + 1 }, {
      ...pendingOf(view), context: [['squadron', 8], ['by_command', true]],
      options: [option(0, 'attack', { kind: 'attack' }), option(1, 'done', { kind: 'done' })],
    })
    await tell(byCommand)
    expect(screen.getByText(TEXT.actsByCommand)).toBeTruthy()
    await press('Done')
    expect(answers()).toEqual([{ type: 'answer', option: 1, answered: byCommand.answered }])
  })

  it('draws how far a ship\'s Squadron command reaches while it is resolved, and says so', async () => {
    const command = withDecision(CHOICE, {
      kind: 'command_squadron', context: [['ship', 2], ['left', 2]], ship: 2,
      options: [option(0, 'x', { kind: 'squadron', squadron: 8 }), option(1, 'no more', { kind: 'none' })],
    })
    await table(command)
    const line = document.querySelector('[data-command-range="2"]')!
    expect(line.getAttribute('d')).toContain(`A${CHOICE.scene.measures.range_ruler.medium_mm} `)
    const said = words(document.querySelector('[data-range-words]'))
    expect(said).toMatch(/squadrons whose bases are at least partly within it, and others that one with Relay/)
    await press('Range')
    expect(document.querySelector('[data-command-range]')).toBeNull()
    await press('Activate no more')
    expect(answers()).toEqual([{ type: 'answer', option: 1, answered: command.answered }])
  })

  it('says the type of a squadron with a name of its own, on the table, in its row, panel and card', async () => {
    await table(CHOICE)
    const label = document.querySelector('[data-squadron-label="7"]')!
    await fireEvent.pointerEnter(onTable(7))
    expect(label.classList.contains('named')).toBe(true)
    expect(words(label)).toMatch(/^You: Corran Horn \(E-wing\)/)
    expect(words(row(7))).toMatch(/^Corran Horn E-wing Hull/)
    expect(words(row(8))).toMatch(/^X-wing Squadron Hull/)
    await fireEvent.click(row(7))
    const panel = document.querySelector('[data-panel-squadron="7"]')!
    expect(words(panel.querySelector('[data-type]'))).toBe('E-wing')
    expect(words(panel.querySelector('article header'))).toMatch(/^Corran Horn E-wing · Unique squadron/)
  })

  it('leaves the chosen one\'s name off the table while several are offered, and on it otherwise', async () => {
    await table(CHOICE)
    const named = () => mark('.squadron-name.named').map((one) => one.dataset.squadronLabel)
    await fireEvent.click(row(8))
    expect(named()).toEqual([])
    expect(onTable(8).querySelector('[data-selected]')).toBeTruthy()
    await fireEvent.click(row(4)) // none of those offered
    expect(named()).toEqual(['4'])
  })

  it('chooses which overlapped one to place next', async () => {
    const overlapped = withDecision(PLACE, {
      kind: 'overlapped_squadron', context: [['ship', 0]],
      options: [option(0, 'x', { kind: 'squadron', squadron: 3 }), option(1, 'x', { kind: 'squadron', squadron: 5 })],
    })
    await table(overlapped)
    await press(/^Place TIE Interceptor/)
    expect(answers()).toEqual([{ type: 'answer', option: 1, answered: overlapped.answered }])
  })
})

describe('what the table shows of squadrons', () => {
  it('an attack on one: both are ringed, the defender is in the panel and its tokens can be spent', async () => {
    await table(gameSquadronAttack.view)
    const ringed = mark('[data-target-squadron]:not([data-offered])').map((one) => one.dataset.targetSquadron)
    expect(ringed.sort()).toEqual(['4', '7'])
    expect(document.querySelector('[data-panel-squadron="7"]')).toBeTruthy()
    expect(words(document.querySelector('[data-showing]'))).toBe('Showing the defender: your Corran Horn.')
    expect(screen.getAllByRole('button', { name: /Spend the brace token/ })).toHaveLength(2)
  })

  it('one with no hull left that is not destroyed is still on the table; a destroyed one is not', async () => {
    const view = structuredClone(gameSquadronAttack.view)
    const [first, second] = view.scene.squadrons
    first.hull = 0
    second.hull = 0
    second.destroyed = true
    await table(view)
    expect(words(onTable(first.uid).querySelector('[data-hull]'))).toBe('0')
    expect(document.querySelector(`[data-squadron="${second.uid}"]`)).toBeNull()
    expect(words(row(second.uid))).toContain('Destroyed')
  })

  it('a ship\'s raid tokens, in its panel, and what they mean', async () => {
    await table(gameRaidTokens.view)
    const uid = gameRaidTokens.view.scene.ships.find((ship) => ship.raid_tokens.length)!.uid
    await fireEvent.click(document.querySelector(`#ship-tab-${uid}`)!)
    const list = screen.getByRole('list', { name: 'Raid tokens' })
    expect(within(list).getAllByRole('listitem').map(words)).toEqual(['Navigate'])
    expect(words(document.querySelector('[data-raid-tokens]'))).toContain(
      'It cannot resolve that command until it is cleared.',
    )
  })

  it('marks the Squadron phase among the round\'s phases', async () => {
    await table({ ...MOVE, scene: { ...MOVE.scene, phase: 'squadron' } })
    expect(words(document.querySelector('[aria-current="step"]'))).toMatch(/ Squadron$/)
  })
})

describe('a table without squadrons', () => {
  /** The word was there before there were any, as a command: in the dial's list, on a token, on the next dial. */
  const OLD = [
    'Commands Navigate Squadron Concentrate fire Repair', 'Command tokens Squadron Command dials',
    'Then: Squadron Only you can see your dials.',
  ]

  it.each([
    ['a ship to activate', gameDecision], ['a course', gameCourse], ['an attack', gameAttack],
    ['a target', gameAttackTarget], ['a defense token', gameDefenseToken], ['a damage card', gameFaceup],
    ['a choice of damage', gameDamageChoice],
  ])('has nothing of them, in sight or for a screen reader: %s', async (_, { view }) => {
    expect(view.scene.squadrons).toEqual([])
    await table(view)
    expect(mark('[data-squadron], [data-touch], [data-ghost], [data-squadron-row], [data-command-range]')).toEqual([])
    expect(screen.queryByRole('region', { name: 'Squadrons' })).toBeNull()
    const phases = document.querySelector('[aria-label="Phases of the round"]')
    phases?.remove()
    const game = document.querySelector('.game')!
    const said = [
      words(game),
      ...['aria-label', 'title'].flatMap((name) =>
        [...game.querySelectorAll(`[${name}]`)].map((one) => one.getAttribute(name)),
      ),
    ].map((text) => OLD.reduce((left, phrase) => left.replaceAll(phrase, ' '), text ?? ''))
    for (const text of said) expect(text).not.toMatch(/squadron|raid|engaged/i)
    expect(screen.queryByText(TEXT.pickPieceOnTable)).toBeNull()
    expect(area().getAttribute('role')).toBe('group')
  })
})
