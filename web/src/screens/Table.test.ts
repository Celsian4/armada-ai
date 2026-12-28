import { fireEvent, render, screen, within } from '@testing-library/svelte'
import { get } from 'svelte/store'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { DECISION_LOCKOUT_MS, PREVIEW_DEBOUNCE_MS, RECONNECT_DELAYS_MS, REDUCED_MOTION_QUERY, SEND_PENDING_MS, TABLE_ONE_COLUMN_QUERY, TABLE_WHEEL, TABLE_ZOOM, TEXT } from '../config'
import {
  gameAttack, gameAttackDamage, gameAttackTarget, gameCourse, gameDecision, gameDefenseToken, gameDialRevealed, gameFaceup, gameFleetDecision, gameHidden,
  gameOpponent, gameOver, gameOverWhole, lobbyWithBot, options as OPTIONS, previewIllegal, previewLegal, gameSpeed, gameDefendingZone, gameDamageChoice, gameTimed, gameTimedOut,
  catalog as CATALOG,
} from '../lib/fixtures'
import { connection, enter, leave } from '../lib/session'
import { centreOf, tableView, toSvg } from '../lib/table'
import type { GameClock, GameView, Lobby as LobbyState, LobbySeat, Pending, PendingDecision } from '../lib/types'
import { groupRepeats, logSentence, plain, sentence } from '../lib/wording'
import { option, withDecision } from '../testing/decisions'
import { type ApiAnswer, FakeSocket, installFakeApi, installFakeSocket, removeFakeSocket, settle } from '../testing/fakes'
import Table from './Table.svelte'

const SEAT = { passcode: 'ABC234', token: 'secret-token' }
const COMMANDS = /Navigate|Squadron|Concentrate fire|Repair/

const person = (name: string, isYou: boolean, faction: string, host = false): LobbySeat => ({
  taken: true, name, is_you: isYou, host, is_bot: false, bot: null, faction, ready: true, ships: 2, squadron_count: 0, points: 100,
})
/** The lobby of a game being played, seen from seat `you`: Ada (seat 0) against Grace (seat 1). */
function lobbyOf(you: number, seats?: LobbySeat[]): LobbyState {
  return {
    ...lobbyWithBot.lobby, passcode: SEAT.passcode, stage: 'playing', problems: [], is_host: you === 0,
    seats: seats ?? [person('Ada', you === 0, 'Galactic Empire', true), person('Grace', you === 1, 'Rebel Alliance')],
  }
}

/** Let the lockout of a control that has just come up pass (config.ts `DECISION_LOCKOUT_MS`). */
const settleControl = async () => {
  await vi.advanceTimersByTimeAsync(DECISION_LOCKOUT_MS)
  await settle()
}
/** The server sends a view. `ready: false` stops right there: the control that came up is still locked. */
const tell = async (view: GameView, { ready = true, clock = null as GameClock | null } = {}) => {
  FakeSocket.last.receive({ type: 'game', view, clock })
  await settle()
  if (ready) await settleControl()
}
const refuse = async (message: string) => {
  FakeSocket.last.receive({ type: 'error', message })
  await settle()
}

let requests: { path: string }[] = []
/** What the server says of the cards and of what it offers: the real server's answers, unless a test has them fail. */
let catalogAnswer: ApiAnswer = { status: 200, body: CATALOG }
let optionsAnswer: ApiAnswer = { status: 200, body: OPTIONS }
async function table(view: GameView | null, { open = true, lobby = lobbyOf(view?.you ?? 0), ready = true, clock = null as GameClock | null } = {}) {
  requests = installFakeApi({ '/options': () => optionsAnswer, '/catalog': () => catalogAnswer })
  enter(SEAT)
  const rendered = render(Table, { connection: get(connection)! })
  if (open) FakeSocket.last.open()
  FakeSocket.last.receive({ type: 'lobby', lobby })
  await settle()
  if (view) await tell(view, { ready, clock })
  return rendered
}

const sent = () => FakeSocket.last.sent.map((text) => JSON.parse(text))
/** The maneuver tool as it comes up for the real course decision: every joint straight, on the first side. */
const straight = () => ({ clicks: gameCourse.view.course!.max_clicks.map(() => 0), side: gameCourse.view.course!.sides[0] })
const verdictLine = () => document.querySelector('[data-course-verdict]')!.textContent
const setting3 = () => document.querySelector('[data-joint="2"] [data-clicks]')!.textContent
const button = (name: string | RegExp) => screen.getByRole<HTMLButtonElement>('button', { name })
const press = (name: string | RegExp) => fireEvent.click(button(name))
const decisionArea = () => screen.queryByRole('region', { name: 'Your decision' })
const tab = (name: string | RegExp) => screen.getByRole('tab', { name })
const shipPanel = () => screen.getByRole('tabpanel')
const shipsOnTable = () => [...document.querySelectorAll<SVGGElement>('[data-ship]')]
const pendingOf = (view: GameView) => view.scene.pending as PendingDecision
const radio = (name: string) => screen.getByRole<HTMLInputElement>('radio', { name })
/** Choose a command on the dial and lock it in. */
const lockIn = async (command = 'Navigate') => {
  await fireEvent.click(radio(command))
  await press('Lock in dial')
}
const next = (view: GameView, by = 1): GameView => ({ ...view, answered: view.answered + by })
const labelOf = (uid: number, view: GameView) =>
  [...document.querySelectorAll<HTMLElement>('[data-ship-label]')][view.scene.ships.filter((ship) => !ship.destroyed).findIndex((ship) => ship.uid === uid)]
const panelShip = () => Number(shipPanel().getAttribute('data-panel-ship'))
const selectedTab = () => screen.getAllByRole('tab').find((one) => one.getAttribute('aria-selected') === 'true')!

/** A real view in which you (Grace, seat 1) are asked which ship to activate: ships 2 and 4 can, or pass. */
const ACTIVATE = withDecision(gameCourse.view, {
  kind: 'activate_ship', prompt: 'activate a ship or pass',
  // The labels say nothing true about the ships: only the fields are read.
  options: [option(0, 'activate ship 9', { kind: 'ship', ship: 2 }), option(1, 'x', { kind: 'ship', ship: 4 }), option(2, 'pass (spend a pass token)', { kind: 'pass' })],
})

/** You (Grace) choose which of Ada's two ships to attack from your Nebulon-B 1's front. */
const TARGET = withDecision(gameCourse.view, {
  kind: 'attack_target', prompt: 'target for front', context: [['attacker', 2], ['attacking_zone', 'front']],
  options: [option(0, 'ship 0', { kind: 'ship', ship: 0 }), option(1, 'ship 1', { kind: 'ship', ship: 1 })],
})
/** ...and then which hull zone of Ada's Victory 2 to hit. */
const DEFENDING = withDecision(gameCourse.view, {
  kind: 'defending_zone', prompt: 'defending hull zone of ship 1',
  context: [['attacker', 2], ['attacking_zone', 'front'], ['defender', 1], ['ranges', [['front', 'long'], ['rear', 'medium']]]],
  options: [
    option(0, 'front (long)', { kind: 'zone', zone: 'front', range: 'long' }),
    option(1, 'rear (medium)', { kind: 'zone', zone: 'rear', range: 'medium' }),
  ],
})

beforeEach(() => {
  installFakeSocket()
  catalogAnswer = { status: 200, body: CATALOG }
  optionsAnswer = { status: 200, body: OPTIONS }
})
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

  it('says whose bot is thinking, by a name that reads as one', async () => {
    const seats = lobbyWithBot.lobby.seats
    const bot = seats.findIndex((seat) => seat.is_bot)
    const you = seats.findIndex((seat) => seat.is_you)
    const styled = seats.map((seat, index) => (index === bot ? { ...seat, bot: 'beginner@neutral' } : seat))
    const view: GameView = { ...gameOpponent.view, you, scene: { ...gameOpponent.view.scene, pending: { ...pendingOf(gameOpponent.view), player: bot } } }
    await table(view, { lobby: { ...lobbyWithBot.lobby, stage: 'playing', seats: styled } })
    expect(screen.queryByText(/is thinking/)).toBeNull()
    FakeSocket.last.receive({ type: 'thinking', player: bot })
    await settle()
    expect(screen.getByText('Beginner bot (neutral) is thinking…')).toBeTruthy()
    expect(decisionArea()).toBeNull()
    // A name that cannot take 's is not given one.
    expect(document.body.textContent).not.toContain(")'s")
    expect(document.body.textContent).toContain('Ships of Beginner bot (neutral)')
    expect(document.body.textContent).toContain('Edge of Beginner bot (neutral)')
  })

  it('waits, without crashing, when the game waits on something this page does not know', async () => {
    for (const pending of [{ type: 'chance', kind: 'roll_dice' }, { type: 'vote_of_tomorrow' }, {}]) {
      const view: GameView = { ...gameDecision.view, scene: { ...gameDecision.view.scene, pending: pending as unknown as Pending } }
      const { unmount } = await table(view)
      expect(decisionArea()).toBeNull()
      expect(document.querySelector('.turn .waiting')!.textContent).toBe('The game is working out what happens next…')
      expect(screen.getAllByRole('tab')).toHaveLength(view.scene.ships.length)
      expect(shipsOnTable().length).toBeGreaterThan(0)
      unmount()
      leave()
    }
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
    await lockIn('Concentrate fire')
    const option = pendingOf(gameDecision.view).options!.find((one) => one.label === 'concentrate_fire')!
    expect(sent()).toEqual([{ type: 'answer', option: option.index, answered: 41 }])
  })

  it('a double click sends once; the next view brings a dial with nothing chosen', async () => {
    await table(gameDecision.view)
    await fireEvent.click(radio('Navigate'))
    const lock = button('Lock in dial')
    await fireEvent.click(lock)
    await fireEvent.click(lock)
    expect(sent()).toHaveLength(1)
    expect(button('Lock in dial').disabled).toBe(true)
    await tell(next(gameDecision.view))
    // The next ship's dial: nothing is chosen, so there is nothing a stray click could lock.
    expect(screen.getAllByRole<HTMLInputElement>('radio').some((one) => one.checked)).toBe(false)
    expect(button('Lock in dial').disabled).toBe(true)
    await press('Lock in dial')
    expect(sent()).toHaveLength(1)
    await lockIn('Repair')
    expect(sent().map((message) => message.answered)).toEqual([0, 1])
  })

  describe('the lockout of a control that has just come up', () => {
    /** A decision answered with plain buttons, the same one twice running (as "Done" after "Done"). */
    const TOKENS = withDecision(gameCourse.view, {
      kind: 'discard_command_token', prompt: 'discard a command token',
      options: [option(0, 'evade'), option(1, 'done', { kind: 'done' })],
    })
    const done = () => within(decisionArea()!).getByRole<HTMLButtonElement>('button', { name: 'Done' })

    it('two clicks either side of a new view send one answer', async () => {
      await table(TOKENS)
      await fireEvent.click(done())
      expect(sent()).toHaveLength(1)
      // The server answers at once with the next decision, whose "Done" is where the last one was...
      await tell(next(TOKENS), { ready: false })
      expect(done().disabled).toBe(true)
      expect(decisionArea()!.getAttribute('aria-busy')).toBe('true')
      // ...and the second click of the double click lands on it.
      await fireEvent.click(done())
      expect(sent()).toHaveLength(1)

      await vi.advanceTimersByTimeAsync(DECISION_LOCKOUT_MS - 1)
      expect(done().disabled).toBe(true)
      await vi.advanceTimersByTimeAsync(1)
      await settle()
      expect(done().disabled).toBe(false)
      expect(decisionArea()!.getAttribute('aria-busy')).toBe('false')
      await fireEvent.click(done())
      expect(sent().map((message) => message.answered)).toEqual([TOKENS.answered, TOKENS.answered + 1])
    })

    it('holds for any way of pressing: an answer is not taken even from a control that forgot to disable itself', async () => {
      await table(TOKENS, { ready: false })
      const pressed = done()
      pressed.disabled = false // as a control that ignores `busy` would be (a key held down reaches it too)
      await fireEvent.click(pressed)
      await fireEvent.keyDown(pressed, { key: 'Enter' })
      await fireEvent.keyUp(pressed, { key: ' ' })
      expect(sent()).toHaveLength(0)
      await settleControl()
      await fireEvent.click(done())
      expect(sent()).toHaveLength(1)
    })

    it('covers the maneuver tool too', async () => {
      await table(gameCourse.view, { ready: false })
      const move = button('Move ship')
      expect(move.disabled).toBe(true)
      move.disabled = false
      await fireEvent.click(move)
      expect(sent().filter((message) => message.type === 'course')).toHaveLength(0)
    })

    it('is a guard, not an animation: it applies with reduced motion as well', async () => {
      vi.stubGlobal('matchMedia', (query: string) => ({ matches: query === REDUCED_MOTION_QUERY }))
      await table(TOKENS, { ready: false })
      expect(done().disabled).toBe(true)
      await fireEvent.click(done())
      expect(sent()).toHaveLength(0)
      await settleControl()
      expect(done().disabled).toBe(false)
    })

    it('does not start again when a view repeats the same decision (the count of answers is the same)', async () => {
      await table(TOKENS)
      await tell({ ...TOKENS }, { ready: false })
      expect(done().disabled).toBe(false)
    })
  })

  it('shows a refusal in the server\'s own words and stays usable; the next view is the truth and the refusal goes', async () => {
    await table(gameDecision.view)
    await lockIn()
    await refuse('That decision has already been answered.')
    expect(screen.getByRole('alert').textContent).toBe('That decision has already been answered.')
    expect(button('Lock in dial').disabled).toBe(false)
    // The same view again changes nothing: the refusal is about it.
    await tell({ ...gameDecision.view })
    expect(screen.getByRole('alert').textContent).toBe('That decision has already been answered.')
    // A new view: what was refused is history.
    await tell({ ...gameOpponent.view, answered: gameDecision.view.answered + 1 })
    expect(screen.queryByRole('alert')).toBeNull()
    expect(decisionArea()).toBeNull()
    expect(screen.getByText(/Waiting for/)).toBeTruthy()
    expect(sent()).toHaveLength(1)
  })

  it('a refusal does not outlive the decision it was about: nothing stale stands over a new decision of your own', async () => {
    await table(gameDecision.view)
    await lockIn()
    await refuse('That decision has already been answered.')
    await tell(next(gameDecision.view))
    expect(screen.queryByRole('alert')).toBeNull()
    expect(decisionArea()).not.toBeNull()
  })

  it('moves keyboard focus to what follows an answer, and leaves it alone otherwise', async () => {
    await table(gameDecision.view)
    const turn = document.querySelector<HTMLElement>('.turn')!
    // News while the player is elsewhere on the page does not take the focus.
    tab(/Nebulon-B Escort Frigate 2/).focus()
    await tell({ ...gameDecision.view, answered: 1 })
    expect(document.activeElement).toBe(tab(/Nebulon-B Escort Frigate 2/))
    // The answered control is gone with the next view: focus goes to what took its place.
    await fireEvent.click(radio('Navigate'))
    button('Lock in dial').focus()
    await press('Lock in dial')
    await tell(gameOpponent.view)
    expect(document.activeElement).toBe(turn)
    expect(turn.textContent).toContain('Waiting for')
  })

  it('can ask again when no answer comes', async () => {
    await table(gameDecision.view)
    await lockIn()
    expect(button('Lock in dial').disabled).toBe(true)
    vi.advanceTimersByTime(SEND_PENDING_MS)
    await settle()
    expect(button('Lock in dial').disabled).toBe(false)
  })

  it('a decision without a control of its own is answered through the list of options', async () => {
    const view = withDecision(gameCourse.view, {
      kind: 'a_kind_of_tomorrow', prompt: 'choose a thing',
      options: [option(0, 'evade'), option(1, 'brace'), option(2, 'done', { kind: 'done' })],
    })
    await table(view)
    await fireEvent.click(within(decisionArea()!).getByRole('button', { name: 'Brace' }))
    expect(sent()).toEqual([{ type: 'answer', option: 1, answered: view.answered }])
  })

  it('a course is set on the maneuver tool, previewed by the server, and answered with a course message', async () => {
    await table(gameCourse.view)
    const limits = gameCourse.view.course!
    // The tool asks where it goes once the control has come up and the player has had the preview's wait.
    expect(sent()).toEqual([])
    await vi.advanceTimersByTimeAsync(PREVIEW_DEBOUNCE_MS)
    expect(sent()).toEqual([{ type: 'preview', clicks: limits.max_clicks.map(() => 0), side: limits.sides[0] }])
    await press('Joint 3: one click more to the left')
    await vi.advanceTimersByTimeAsync(PREVIEW_DEBOUNCE_MS)
    expect(sent().at(-1)).toEqual({ type: 'preview', clicks: [0, 0, 1], side: limits.sides[0] })
    // Each answer is drawn on the table: the tool's segments and where the ship ends, as a ghost.
    FakeSocket.last.receive({ ...previewLegal, clicks: limits.max_clicks.map(() => 0), side: limits.sides[0] })
    FakeSocket.last.receive({ ...previewLegal, clicks: [0, 0, 1], side: limits.sides[0] })
    await settle()
    expect(document.querySelectorAll('[data-course="preview"] [data-course-tool]')).toHaveLength(previewLegal.result.tool.length)
    expect(document.querySelector('[data-course-planned]')!.getAttribute('points')).toBe(previewLegal.result.planned!.map(([x, y]) => `${x},${y}`).join(' '))
    expect(document.querySelector('[data-course="preview"] .ghost')).not.toBeNull()
    await press('Move ship')
    expect(sent().at(-1)).toEqual({ type: 'course', clicks: [0, 0, 1], side: limits.sides[0], answered: gameCourse.view.answered })
  })

  it('a course the server will not allow is drawn as such, says why, and cannot be sent', async () => {
    await table(gameCourse.view)
    FakeSocket.last.receive({ ...previewIllegal, ...straight() })
    await settle()
    expect(document.querySelector('[data-course="refused"]')).not.toBeNull()
    expect(within(decisionArea()!).getByText(previewIllegal.result.reason!)).toBeTruthy()
    expect(button('Move ship').disabled).toBe(true)
  })

  it('sends no preview while not connected, and asks once connected', async () => {
    await table(gameCourse.view, { open: false })
    await vi.advanceTimersByTimeAsync(PREVIEW_DEBOUNCE_MS)
    expect(sent()).toHaveLength(0)
    expect(verdictLine()).toBe(TEXT.courseNotChecked)
    FakeSocket.last.open()
    await settle()
    await vi.advanceTimersByTimeAsync(PREVIEW_DEBOUNCE_MS)
    expect(sent()).toEqual([{ type: 'preview', ...straight() }])
    expect(verdictLine()).toBe(TEXT.checkingCourse)
  })

  it('after a reconnect in the middle of a course the setting shown is checked again, and a refused one stays refused', async () => {
    await table(gameCourse.view)
    await press('Joint 3: one click more to the left')
    await vi.advanceTimersByTimeAsync(PREVIEW_DEBOUNCE_MS)
    const setting = { clicks: [0, 0, 1], side: gameCourse.view.course!.sides[0] }
    FakeSocket.last.receive({ ...previewIllegal, ...setting })
    await settle()
    expect(button('Move ship').disabled).toBe(true)
    // The phone slept: the page connects again and the server sends the same view again.
    FakeSocket.last.drop()
    await vi.advanceTimersByTimeAsync(RECONNECT_DELAYS_MS[0])
    FakeSocket.last.open()
    await tell(gameCourse.view)
    expect(setting3()).toBe('1 left') // the same decision: the tool keeps its setting
    expect(sent()).toEqual([{ type: 'preview', ...setting }])
    FakeSocket.last.receive({ ...previewIllegal, ...setting })
    await settle()
    expect(button('Move ship').disabled).toBe(true)
    expect(within(decisionArea()!).getByText(previewIllegal.result.reason!)).toBeTruthy()
  })

  it('a preview the server would not check leaves the course unchecked, and the next setting is checked as usual', async () => {
    await table(gameCourse.view)
    await refuse('No course is being asked for.')
    expect(verdictLine()).toBe(TEXT.courseNotChecked)
    expect(button('Move ship').disabled).toBe(false)
    await press('Joint 3: one click more to the left')
    await vi.advanceTimersByTimeAsync(PREVIEW_DEBOUNCE_MS)
    expect(sent().at(-1)).toEqual({ type: 'preview', clicks: [0, 0, 1], side: gameCourse.view.course!.sides[0] })
    FakeSocket.last.receive({ ...previewLegal, clicks: [0, 0, 1], side: gameCourse.view.course!.sides[0] })
    await settle()
    expect(document.querySelector('[data-course="preview"]')).not.toBeNull()
  })

  it('nothing is sent after "Move ship": a change not yet previewed is not previewed', async () => {
    await table(gameCourse.view)
    await vi.advanceTimersByTimeAsync(PREVIEW_DEBOUNCE_MS)
    await press('Joint 3: one click more to the left')
    await press('Move ship')
    await vi.advanceTimersByTimeAsync(SEND_PENDING_MS)
    expect(sent()).toEqual([{ type: 'preview', ...straight() }, { type: 'course', clicks: [0, 0, 1], side: gameCourse.view.course!.sides[0], answered: gameCourse.view.answered }])
  })

  it('a refused "Move ship" gives the keyboard focus back to it', async () => {
    await table(gameCourse.view)
    const moveShip = button('Move ship')
    moveShip.focus()
    await fireEvent.click(moveShip)
    expect(moveShip.disabled).toBe(true)
    moveShip.blur() // a browser drops the focus of a control that is disabled
    await refuse('That course turns further than the ship\'s speed chart allows.')
    await settle()
    expect(moveShip.disabled).toBe(false)
    expect(document.activeElement).toBe(moveShip)
  })

  it('does not answer while not connected, and says so', async () => {
    await table(gameDecision.view, { open: false })
    expect(screen.getByRole<HTMLFieldSetElement>('group', { name: 'Commands' }).disabled).toBe(true)
    expect(button('Lock in dial').disabled).toBe(true)
    expect(sent()).toHaveLength(0)
  })

  it('tells when a message could not be sent', async () => {
    await table(gameDecision.view)
    await fireEvent.click(radio('Navigate'))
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

  it('takes hull and shield limits from the scene\'s own ship, not the catalog\'s', async () => {
    const ships = gameDecision.view.scene.ships.map((ship) => (ship.uid === 2 ? { ...ship, hull: 9, max_shields: ship.max_shields.map(([zone]) => [zone, 7] as [string, number]) } : ship))
    await table({ ...gameDecision.view, scene: { ...gameDecision.view.scene, ships } })
    const text = shipPanel().textContent!.replace(/\s+/g, ' ')
    expect(text).toContain('Hull 9 of 9')
    expect(shipPanel().querySelector('[data-shield="front"]')!.textContent!.replace(/\s+/g, ' ')).toMatch(/3 ?of ?\/7/)
    expect(requests.map((request) => request.path).sort()).toEqual(['/catalog', '/options'])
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
    const option = pendingOf(view).options!.find((one) => one.kind === 'ship' && one.ship === 3)!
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
    await table(gameFaceup.view) // your Victory 1 holds a face-up damage card, and face-down ones
    await fireEvent.click(tab(/Victory II-class Star Destroyer 1/))
    const ship = gameFaceup.view.scene.ships.find((one) => one.uid === 0)!
    const card = ship.faceup.at(-1)!
    const panel = shipPanel()
    expect(within(within(panel).getByRole('list', { name: 'Damage cards' })).getByText(sentence(plain(card)))).toBeTruthy()
    expect(panel.textContent!.replace(/\s+/g, ' ')).toContain(`Hull ${ship.hull - (ship.faceup.length + ship.facedown_count)} of ${ship.hull}`)
    expect(within(screen.getByRole('log')).getAllByRole('listitem').at(-1)!.textContent).toContain(`face-up damage card: ${plain(card)}`)
  })

  it('says what a face-up damage card does, and that its effects are off when the game has them off', async () => {
    const lobby = lobbyOf(1)
    const off = { ...lobby, settings: { ...lobby.settings, features: { ...lobby.settings.features, damage_effects: false } } }
    await table(gameFaceup.view, { lobby: off })
    await fireEvent.click(tab(/Victory II-class Star Destroyer 1/))
    await fireEvent.focus(within(shipPanel()).getByRole('button', { name: 'Life support failure' }))
    const text = screen.getByRole('tooltip').textContent!.replace(/\s+/g, ' ')
    expect(text).toContain('You cannot have any command tokens.')
    expect(text).toContain('This card does nothing in this game: “Damage card effects” is switched off.')
  })

  it('says of Point-Defense Failure, which is about squadrons, that they are what is off', async () => {
    const lobby = lobbyOf(1)
    const { features } = lobby.settings
    const switched = { ...features, damage_effects: true, squadrons: false }
    const off = { ...lobby, settings: { ...lobby.settings, features: switched } }
    const view = structuredClone(gameFaceup.view)
    view.scene.ships.find((one) => one.uid === 0)!.faceup = ['point_defense_failure']
    await table(view, { lobby: off })
    await fireEvent.click(tab(/Victory II-class Star Destroyer 1/))
    await fireEvent.focus(within(shipPanel()).getByRole('button', { name: 'Point defense failure' }))
    expect(screen.getByRole('tooltip').textContent).toContain(
      'This card does nothing in this game: “Squadrons” is switched off.',
    )
  })

  it('does not say a card is off in a game with the effects on', async () => {
    await table(gameFaceup.view)
    await fireEvent.click(tab(/Victory II-class Star Destroyer 1/))
    await fireEvent.focus(within(shipPanel()).getByRole('button', { name: 'Life support failure' }))
    expect(screen.getByRole('tooltip').textContent).not.toContain('switched off')
  })

  it('counts the face-down damage cards as text, never as a control: there is nothing to read', async () => {
    await table(gameFaceup.view)
    await fireEvent.click(tab(/Victory II-class Star Destroyer 1/))
    const ship = gameFaceup.view.scene.ships.find((one) => one.uid === 0)!
    const items = within(within(shipPanel()).getByRole('list', { name: 'Damage cards' })).getAllByRole('listitem')
    const facedown = items.find((item) => item.textContent === `${ship.facedown_count} face down`)!
    expect(within(facedown).queryByRole('button')).toBeNull()
    expect(facedown.closest('button')).toBeNull()
    expect(facedown.tabIndex).toBe(-1)
  })

  it('shows the plain chip while the catalog has not come', async () => {
    catalogAnswer = { status: 500, body: { error: 'No.' } }
    await table(gameFaceup.view)
    await fireEvent.click(tab(/Victory II-class Star Destroyer 1/))
    expect(within(shipPanel()).getByRole('list', { name: 'Damage cards' }).textContent).toContain('Life support failure')
    expect(within(shipPanel()).queryByRole('button', { name: 'Life support failure' })).toBeNull()
  })

  it('asks the choice a face-up damage card leaves to you in words of its own, with every option it offers', async () => {
    const view = gameDamageChoice.view // the real server's: a damage card dealt to your ship asks you to choose
    const decision = pendingOf(view)
    const ship = view.scene.ships.find((one) => one.uid === decision.ship)!
    const card = decision.context.find(([key]) => key === 'card')![1] as number
    await table(view)
    const area = decisionArea()!
    const heading = { lose_most_shielded_zone: 'Choose the hull zone that loses all its shields', remove_die_to_roll: 'Choose a die to remove before the roll' }
    expect(within(area).getByRole('heading').textContent).toBe(heading[decision.prompt as keyof typeof heading])
    expect(within(area).getByRole('list', { name: 'About this decision' }).textContent).toContain(`Card: ${sentence(plain(ship.faceup[card]))}`)
    const words = decision.options!.map((one) => (one.kind === 'zone' ? `${sentence(one.zone)} hull zone` : one.kind === 'die' ? `${sentence(one.color)} die` : one.label))
    for (const name of words) expect(within(area).getByRole('button', { name })).toBeTruthy()
    await fireEvent.click(within(area).getByRole('button', { name: words.at(-1) }))
    expect(sent()).toEqual([{ type: 'answer', option: decision.options!.at(-1)!.index, answered: view.answered }])
  })

  it('offers what is not a ship (a pass) as well', async () => {
    await table(ACTIVATE)
    await fireEvent.click(within(decisionArea()!).getByRole('button', { name: /Pass/ }))
    expect(sent()).toEqual([{ type: 'answer', option: 2, answered: ACTIVATE.answered }])
  })
})

describe('the round, the overlays and the log', () => {
  it('marks the phase the server says, of the round the server says, out of the rounds and phases the game has', async () => {
    await table(gameCourse.view)
    const tracker = screen.getByRole('list', { name: 'Phases of the round' })
    const rules = gameCourse.view.scene.rules
    expect(within(tracker).getAllByRole('listitem').map((item) => item.getAttribute('data-phase'))).toEqual(rules.phases)
    expect(tracker.querySelector('[aria-current="step"]')!.getAttribute('data-phase')).toBe(gameCourse.view.scene.phase)
    expect(document.querySelector('[data-round]')!.textContent!.replace(/\s+/g, ' ').trim()).toBe(`Round ${gameCourse.view.scene.round} of ${rules.rounds}`)
  })

  it('has no list of phases or number of rounds of its own: another game\'s are shown as they come', async () => {
    const scene = { ...gameCourse.view.scene, round: 3, phase: 'boarding', rules: { ...gameCourse.view.scene.rules, rounds: 9, phases: ['orders', 'boarding'] } }
    await table({ ...gameCourse.view, scene })
    const items = within(screen.getByRole('list', { name: 'Phases of the round' })).getAllByRole('listitem')
    expect(items.map((item) => item.textContent!.replace(/\s+/g, ' ').trim())).toEqual(['1 Orders', '2 Boarding'])
    expect(items[1].getAttribute('aria-current')).toBe('step')
    expect(document.querySelector('[data-round]')!.textContent!.replace(/\s+/g, ' ').trim()).toBe('Round 3 of 9')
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

  it('lists the log the view carries (`view.log`, whole on a new connection), in the order it happened, repeats as one line', async () => {
    const view = gameOverWhole.view
    await table(view)
    const wording = { scene: view.scene, who: { you: view.you, names: ['You', 'Grace'] } }
    const lines = groupRepeats(view.log.map((entry) => logSentence(entry, wording)))
    const items = within(screen.getByRole('log', { name: 'Battle log' })).getAllByRole('listitem')
    expect(view.log.length).toBeGreaterThan(view.scene.events.length) // not the engine's short event list
    expect(lines.length).toBeLessThan(view.log.length) // some lines repeat
    expect(items).toHaveLength(lines.length)
    expect(items[0].textContent).toContain('Round 1 began.')
    const counted = lines.findIndex((line) => line.count > 1)
    expect(items[counted].querySelector('[data-count]')!.getAttribute('data-count')).toBe(String(lines[counted].count))
    expect(items.at(-1)!.textContent).toContain(lines.at(-1)!.text)
  })

  it('keeps the log as the views bring it: later lines are added, a view from line 0 starts it again', async () => {
    const whole = gameOverWhole.view.log
    const ended = whole.findIndex((entry) => entry.kind === 'attack_ended')
    expect(ended).toBeGreaterThan(0)
    const piece = (from: number, to: number): GameView => ({ ...gameOverWhole.view, log: whole.slice(from, to), log_from: from })
    const shown = () => within(screen.getByRole('log', { name: 'Battle log' })).getAllByRole('listitem').map((item) => item.textContent!)
    await table(piece(0, ended))
    const before = shown().length
    expect(shown().join(' ')).not.toMatch(/finished its attack/)
    await tell(piece(ended, ended + 1))
    expect(shown()).toHaveLength(before + 1)
    expect(shown().at(-1)).toMatch(/finished its attack on .*: (no damage|\d+ damage)/)
    await tell(piece(0, 2))
    expect(shown()).toHaveLength(groupRepeats(whole.slice(0, 2).map((entry) => entry.kind)).length)
  })

  it('shows a log line of a kind it does not know in neutral words', async () => {
    const log = [...gameDecision.view.log, { kind: 'squadron_scrambled', round: 1, phase: 'command' } as unknown as GameView['log'][number]]
    await table({ ...gameDecision.view, log })
    expect(within(screen.getByRole('log')).getAllByRole('listitem').at(-1)!.textContent!.trim()).toBe('Squadron scrambled.')
  })
})

describe('what a decision points at', () => {
  const hover = (name: string | RegExp) => fireEvent.pointerEnter(within(decisionArea()!).getByRole('button', { name }))
  const unhover = (name: string | RegExp) => fireEvent.pointerLeave(within(decisionArea()!).getByRole('button', { name }))
  const outlined = () => [...document.querySelectorAll('[data-target-ship]')].map((one) => Number(one.getAttribute('data-target-ship')))
  const zones = () => [...document.querySelectorAll('[data-target-zone]')].map((one) => `${one.getAttribute('data-of-ship')}:${one.getAttribute('data-target-zone')}`)
  const showing = () => shipPanel().querySelector('[data-showing]')?.textContent ?? null

  it('names every ship the options refer to on the table, with its number, without being pointed at', async () => {
    await table(TARGET)
    for (const uid of [0, 1]) {
      const label = labelOf(uid, TARGET)
      expect(label.classList.contains('named')).toBe(true)
      expect(label.textContent!.replace(/\s+/g, ' ')).toContain(TARGET.scene.ships.find((ship) => ship.uid === uid)!.title)
    }
    expect(labelOf(4, TARGET).classList.contains('named')).toBe(false)
  })

  it('choosing a target starts with the first candidate in the panel, and says so', async () => {
    await table(TARGET)
    expect(panelShip()).toBe(0)
    expect(showing()).toBe("Showing a possible target: Ada's Victory II-class Star Destroyer 1. Point at an option to see its ship.")
    expect(selectedTab().textContent).toContain('Victory II-class Star Destroyer')
  })

  it('pointing at an option outlines its ship on the table and previews it in the panel', async () => {
    await table(TARGET)
    expect(outlined()).toEqual([])
    await hover("Ada's Victory II-class Star Destroyer 2")
    expect(outlined()).toEqual([1])
    expect(panelShip()).toBe(1)
    expect(showing()).toBe("Preview of the option: Ada's Victory II-class Star Destroyer 2.")
    expect(within(shipPanel()).getByRole('heading').textContent).toContain('Victory II-class Star Destroyer 2')
    // Looking is not choosing: the tabs still hold the ship that was chosen, and nothing was sent.
    expect(selectedTab().id).toBe('ship-tab-0')
    expect(sent()).toHaveLength(0)
    await unhover("Ada's Victory II-class Star Destroyer 2")
    expect(outlined()).toEqual([])
    expect(panelShip()).toBe(0)
  })

  it('keyboard focus on an option does the same as the pointer', async () => {
    await table(TARGET)
    const second = within(decisionArea()!).getByRole('button', { name: "Ada's Victory II-class Star Destroyer 2" })
    await fireEvent.focus(second)
    expect(outlined()).toEqual([1])
    expect(panelShip()).toBe(1)
    await fireEvent.blur(second)
    expect(outlined()).toEqual([])
  })

  it('choosing the defending hull zone shows the defender, and pointing at a zone marks it on that ship', async () => {
    await table(DEFENDING)
    expect(within(decisionArea()!).getByRole('heading').textContent).toBe("Choose the hull zone of Ada's Victory II-class Star Destroyer 2 to attack")
    expect(panelShip()).toBe(1)
    expect(showing()).toBe("Showing the defender: Ada's Victory II-class Star Destroyer 2.")
    await hover('Rear hull zone, at medium range')
    expect(outlined()).toEqual([1])
    expect(zones()).toEqual(['1:rear'])
    // The zone is marked from the scene's own outline, also with the hull zone lines switched off.
    await press('Hull zones')
    expect(zones()).toEqual(['1:rear'])
    const outline = DEFENDING.scene.ships.find((ship) => ship.uid === 1)!.zones.find(([zone]) => zone === 'rear')![1]
    expect(document.querySelector('[data-target-zone]')!.getAttribute('points')).toBe(outline.map(([x, y]) => `${x},${y}`).join(' '))
  })

  it('spending accuracy against the defender\'s tokens shows the defender (the real attack of the fixture)', async () => {
    const view = gameAttack.view // you are Grace: your Nebulon-B 3 attacks Ada's Victory 2 from the front, at its front
    await table(view, { lobby: lobbyOf(1) })
    expect(panelShip()).toBe(1)
    expect(showing()).toBe("Showing the defender: Ada's Victory II-class Star Destroyer 2.")
    expect(within(shipPanel()).getByRole('list', { name: 'Defense tokens' })).toBeTruthy()
    // With no option pointed at, the two hull zones of the attack are marked.
    expect(zones().sort()).toEqual(['1:front', '4:front'])
    await hover('Lock the brace token')
    expect(outlined()).toEqual([1])
    expect(zones()).toEqual(['1:front'])
  })

  it('summarises the attack being resolved above the options: who, where, the dice, the damage', async () => {
    const view = gameAttack.view
    const attack = view.scene.attack!
    await table(view, { lobby: lobbyOf(1) })
    const summary = screen.getByRole('region', { name: 'Attack being resolved' })
    const text = summary.textContent!.replace(/\s+/g, ' ')
    expect(text).toContain('Your Nebulon-B Escort Frigate 3, front hull zone attacks Ada\'s Victory II-class Star Destroyer 2, front hull zone')
    expect(text).toContain('At long range.')
    const dice = within(within(summary).getByRole('list', { name: 'Attack dice' })).getAllByRole('listitem')
    expect(dice.map((die) => die.textContent!.replace(/\s+/g, ' ').trim())).toEqual(['Red: hit + hit', 'Red: accuracy', 'Red: blank'])
    expect(dice.map((die) => die.querySelector('[data-color]')!.getAttribute('data-color'))).toEqual(attack.pool.map((die) => die.color))
    expect(text).toContain(`Damage so far ${attack.pool_damage}`)
    expect(within(summary).queryAllByRole('button')).toHaveLength(0)
    // It stands above the options, in the same place.
    const turn = document.querySelector('.turn')!
    expect(summary.compareDocumentPosition(decisionArea()!) & Node.DOCUMENT_POSITION_FOLLOWING).toBeTruthy()
    expect(turn.contains(summary)).toBe(true)
  })

  it('the summary says which dice and tokens are spent or locked, and the final damage once the engine has totaled it', async () => {
    await table(gameDefenseToken.view, { lobby: lobbyOf(0) }) // you are Ada, defending: one die spent, a redirect locked
    let text = screen.getByRole('region', { name: 'Attack being resolved' }).textContent!.replace(/\s+/g, ' ')
    expect(text).toContain('Red: accuracy (spent)')
    expect(text).toContain('Defense tokens locked by accuracy: redirect.')
    expect(panelShip()).toBe(1) // your own ship: the defender
    leave()
    document.body.innerHTML = ''
    await table(gameAttackDamage.view, { lobby: lobbyOf(0) })
    text = screen.getByRole('region', { name: 'Attack being resolved' }).textContent!.replace(/\s+/g, ' ')
    expect(text).toContain(`Damage ${gameAttackDamage.view.scene.attack!.damage}`)
    expect(text).not.toContain('Damage so far')
    expect(text).toContain('Defense tokens spent: brace, redirect.')
    expect(text).toContain('Critical effect: standard.')
    // Ship 2's left on ship 1's front: each zone is marked on its own ship.
    expect([...document.querySelectorAll('[data-target-zone]')].map((one) => `${one.getAttribute('data-of-ship')}:${one.getAttribute('data-target-zone')}`).sort()).toEqual(['1:front', '2:left'])
  })

  it('shows no attack summary when no attack is being resolved', async () => {
    await table(gameDecision.view)
    expect(screen.queryByRole('region', { name: 'Attack being resolved' })).toBeNull()
    expect(zones()).toEqual([])
  })

  it('a new view does not take the reader\'s chosen ship away unless the decision is about another ship', async () => {
    await table(gameDecision.view) // the dial is for ship 2
    expect(selectedTab().id).toBe('ship-tab-2')
    await fireEvent.click(tab(/Victory II-class Star Destroyer 2/))
    expect(selectedTab().id).toBe('ship-tab-1')
    // The same ship is asked about again (its next dial): the reader keeps looking where they were.
    await tell(next(gameDecision.view))
    expect(selectedTab().id).toBe('ship-tab-1')
    // The opponent's turn in between changes nothing either.
    await tell(next({ ...gameOpponent.view, you: gameDecision.view.you }, 2))
    expect(selectedTab().id).toBe('ship-tab-1')
    // A decision about another ship brings that ship up.
    const other = withDecision(next(gameDecision.view, 3), { ...pendingOf(gameDecision.view), ship: 3, context: [['ship', 3]] })
    await tell(other)
    expect(selectedTab().id).toBe('ship-tab-3')
  })

  it('an option that is gone points at nothing', async () => {
    await table(TARGET)
    await hover("Ada's Victory II-class Star Destroyer 2")
    await tell(next(gameDecision.view))
    expect(outlined()).toEqual([])
    expect(shipPanel().querySelector('[data-showing]')).toBeNull()
  })

  it('two options that name the same ship are two buttons, each answering with its own index', async () => {
    const twice = withDecision(gameCourse.view, {
      kind: 'activate_ship', prompt: 'activate a ship or pass',
      options: [option(5, 'a', { kind: 'ship', ship: 2 }), option(8, 'a', { kind: 'ship', ship: 2 }), option(9, 'a', { kind: 'ship', ship: 4 })],
    })
    await table(twice)
    const buttons = within(decisionArea()!).getAllByRole('button', { name: /Activate Nebulon-B Escort Frigate 1/ })
    expect(buttons.map((one) => one.textContent!.replace(/\s+/g, ' ').trim())).toEqual([
      'Activate Nebulon-B Escort Frigate 1 (option 1)', 'Activate Nebulon-B Escort Frigate 1 (option 2)',
    ])
    await fireEvent.click(buttons[1])
    expect(sent()).toEqual([{ type: 'answer', option: 8, answered: twice.answered }])
  })
})

describe('the table as a control, and what is drawn on it', () => {
  const shipToken = (view: GameView, uid: number) => shipsOnTable()[view.scene.ships.filter((ship) => !ship.destroyed).findIndex((ship) => ship.uid === uid)]

  it('a click on a ship that is one of the options answers with that option, as its button does', async () => {
    const view = gameAttackTarget.view // the real server's: you (Ada) choose between Grace's ships 2 and 4
    await table(view, { lobby: lobbyOf(0) })
    const offered = pendingOf(view).options!.find((one) => one.kind === 'ship' && one.ship === 4)!
    await fireEvent.click(shipToken(view, 4))
    expect(sent()).toEqual([{ type: 'answer', option: offered.index, answered: view.answered }])
    expect(selectedTab().id).toBe('ship-tab-4')
  })

  it('a click on a ship that is not an option only chooses it; nothing is answered during the lockout either', async () => {
    const view = gameAttackTarget.view
    await table(view, { lobby: lobbyOf(0), ready: false })
    await fireEvent.click(shipToken(view, 2)) // an option, but the control has only just come up
    await fireEvent.click(shipToken(view, 1)) // your own ship: not an option
    expect(sent()).toHaveLength(0)
    expect(selectedTab().id).toBe('ship-tab-1')
    expect(screen.getByText(TEXT.pickOnTable)).toBeTruthy()
  })

  it('a click on a hull zone of the defender that is an option answers with it (the real defending_zone decision)', async () => {
    const view = gameDefendingZone.view // the real server's: you (Grace) choose where to hit Ada's ship 0
    const decision = pendingOf(view)
    expect(decision.kind).toBe('defending_zone')
    // The screen as the SVG's own units, so a click's place is the table point it is drawn at.
    Object.defineProperty(SVGElement.prototype, 'getScreenCTM', { configurable: true, value: () => ({ a: 1, b: 0, c: 0, d: 1, e: 0, f: 0 }) })
    try {
      await table(view, { lobby: lobbyOf(1) })
      const defender = view.scene.ships.find((ship) => ship.uid === 0)!
      const clickZone = async (zone: string) => {
        const [x, y] = toSvg(tableView(view.scene.play_area, view.you), centreOf(defender.zones.find(([name]) => name === zone)![1]))
        await fireEvent.click(shipToken(view, 0), { clientX: x, clientY: y })
      }
      await clickZone('right') // a hull zone that is not offered: only chooses the ship
      expect(sent()).toHaveLength(0)
      const rear = decision.options!.find((one) => one.kind === 'zone' && one.zone === 'rear')!
      await clickZone('rear')
      expect(sent()).toEqual([{ type: 'answer', option: rear.index, answered: view.answered }])
    } finally {
      delete (SVGElement.prototype as { getScreenCTM?: unknown }).getScreenCTM
    }
  })

  it('while choosing an attack, the range bands of the attacking hull zone are drawn and named', async () => {
    const view = gameAttackTarget.view // ship 0 attacks from its front
    await table(view, { lobby: lobbyOf(0) })
    const zone = document.querySelector('[data-range-ship="0"] [data-range-zone]')!
    expect(zone.getAttribute('data-range-zone')).toBe('front')
    const ruler = view.scene.measures.range_ruler
    expect([...zone.querySelectorAll('[data-range-band]')].map((band) => [band.getAttribute('data-range-band'), Number(band.getAttribute('stroke-width'))])).toEqual([
      ['long', 2 * ruler.long_mm], ['medium', 2 * ruler.medium_mm], ['close', 2 * ruler.close_mm],
    ])
    expect([...document.querySelectorAll('[data-range-label]')].map((label) => label.textContent!.trim())).toEqual(['close', 'medium', 'long'])
    expect(document.querySelector('[data-range-words]')!.textContent).toContain('Range from Victory II-class Star Destroyer 1, front')
    await press('Range')
    expect(document.querySelector('[data-range-zone]')).toBeNull()
    expect(document.querySelector('[data-range-label]')).toBeNull()
  })

  it('draws no range bands for a decision that is not about choosing an attack', async () => {
    await table(gameDecision.view)
    expect(document.querySelector('[data-range-zone]')).toBeNull()
    expect(screen.queryByRole('button', { name: 'Range' })).toBeNull()
  })

  it('draws the last course moved, faintly, until switched off', async () => {
    const view = gameAttack.view
    const trace = view.scene.trace!
    await table(view, { lobby: lobbyOf(1) })
    const drawn = document.querySelector('[data-course="trace"]')!
    expect(drawn.querySelectorAll('[data-course-tool]')).toHaveLength(trace.tool.length)
    expect(drawn.querySelector('[data-course-start]')!.getAttribute('points')).toBe(trace.start.map(([x, y]) => `${x},${y}`).join(' '))
    expect(document.querySelector('[data-trace-words]')!.textContent).toContain(`Last move: ${view.scene.ships.find((ship) => ship.uid === trace.ship)!.title}`)
    await press('Last move')
    expect(document.querySelector('[data-course="trace"]')).toBeNull()
  })

  it('a speed is set on the speed dial', async () => {
    const view = gameSpeed.view
    await table(view, { lobby: lobbyOf(1) })
    await press('Faster')
    await press('Set speed 2')
    expect(sent()).toEqual([{ type: 'answer', option: pendingOf(view).options!.find((one) => one.kind === 'speed' && one.speed === 2)!.index, answered: view.answered }])
  })

  it('the defender spends a token on the token itself', async () => {
    const view = gameDefenseToken.view
    await table(view, { lobby: lobbyOf(0) })
    await press('Spend the redirect token')
    expect(sent()).toEqual([{ type: 'answer', option: pendingOf(view).options![1].index, answered: view.answered }])
  })
})

describe('the move timer', () => {
  const { warn } = OPTIONS.move_timer
  const clockOf = (left: (number | null)[], running: number | null): GameClock => ({ seconds: 60, left, running })
  const timers = () => screen.queryByRole('list', { name: 'Move timer' })
  /** The clocks as they are read: whose, the time, and whether it runs. */
  const read = () => within(timers()!).getAllByRole('listitem').map((item) => {
    const words = item.cloneNode(true) as HTMLElement
    words.querySelector('[aria-live]')?.remove()
    return words.textContent!.replace(/\s+/g, ' ').trim()
  })
  const warned = () => [...timers()!.querySelectorAll<HTMLElement>('[data-low]')].map((item) => item.dataset.clock)
  const said = () => [...timers()!.querySelectorAll('[aria-live="polite"]')].map((item) => item.textContent!.trim()).filter(Boolean)
  const pass = async (ms: number) => {
    await vi.advanceTimersByTimeAsync(ms)
    await settle()
  }
  /** Not the battle log's line, which says the same. */
  const lockLine = () => within(document.querySelector<HTMLElement>('.turn')!).queryByText(TEXT.outOfTime)
  const again = (view: GameView, clock: GameClock) => tell(view, { clock, ready: false })

  /** You (Ada) set a command dial; and the game waits for Grace. */
  const MINE = gameTimed.view
  const THEIRS = gameTimedOut.view

  it('is not there in a game without one', async () => {
    await table(MINE)
    expect(timers()).toBeNull()
    await vi.advanceTimersByTimeAsync(SEND_PENDING_MS)
    expect(vi.getTimerCount()).toBe(0)
  })

  it('shows both clocks with their names, and only the running one counts down', async () => {
    await table(MINE, { ready: false, clock: clockOf([60, 42], 0) })
    expect(read()).toEqual(['You 1:00 running', 'Grace 0:42'])
    await pass(999)
    expect(read()).toEqual(['You 1:00 running', 'Grace 0:42'])
    await pass(1)
    expect(read()).toEqual(['You 0:59 running', 'Grace 0:42'])
    await pass(9000)
    expect(read()).toEqual(['You 0:50 running', 'Grace 0:42'])
    await again(next(MINE), clockOf([49.8, 42], 1)) // the server's word, whatever was counted here
    expect(read()).toEqual(['You 0:50', 'Grace 0:42 running'])
    await pass(2000)
    expect(read()).toEqual(['You 0:50', 'Grace 0:40 running'])
  })

  it('a real game against a bot: the bot has no clock, and while it moves nothing ticks', async () => {
    await table(gameTimed.view, { clock: gameTimed.clock, ready: false })
    expect(read()).toEqual(['You 0:48 running'])
    await again(gameTimedOut.view, gameTimedOut.clock!)
    expect(read()).toEqual(['You 0:00'])
    expect(lockLine()).toBeNull() // it is not you the game waits for
    await vi.advanceTimersByTimeAsync(SEND_PENDING_MS)
    expect(vi.getTimerCount()).toBe(0)
  })

  it('never goes below 0:00, and stops ticking there', async () => {
    await table(MINE, { ready: false, clock: clockOf([3, 42], 0) })
    await pass(60_000)
    expect(read()).toEqual(['You 0:00 running', 'Grace 0:42'])
    expect(vi.getTimerCount()).toBe(0)
  })

  it('leaves no timer behind when the screen goes', async () => {
    const { unmount } = await table(MINE, { clock: clockOf([60, 60], 0) })
    expect(vi.getTimerCount()).toBeGreaterThan(0)
    unmount()
    expect(vi.getTimerCount()).toBe(0)
  })

  it('stands still while the connection is lost, and goes on from what the server says then', async () => {
    await table(MINE, { ready: false, clock: clockOf([60, 42], 0) })
    await pass(5000)
    FakeSocket.last.drop()
    await settle()
    expect(read()).toEqual(['You 0:55', 'Grace 0:42'])
    await pass(RECONNECT_DELAYS_MS[0])
    expect(read()).toEqual(['You 0:55', 'Grace 0:42'])
    FakeSocket.last.open()
    await again(MINE, clockOf([54.2, 42], 0))
    expect(read()).toEqual(['You 0:55 running', 'Grace 0:42'])
  })

  it('is marked and says so once, politely, when little is left of it; a new turn takes that back', async () => {
    await table(MINE, { ready: false, clock: clockOf([warn + 2, 42], 0) })
    await pass(1000)
    expect(warned()).toEqual([])
    expect(said()).toEqual([])
    const heard: string[] = []
    const region = timers()!.querySelector('[data-clock="0"] [aria-live="polite"]')!
    const listener = new MutationObserver(() => heard.push(region.textContent!.trim()))
    listener.observe(region, { childList: true, characterData: true, subtree: true })
    await pass(1000)
    expect(read()[0]).toBe(`You 0:${warn} running`)
    expect(warned()).toEqual(['0'])
    // The same turn goes on: a view that gives a little more than was counted here, a decision of the other player's.
    await again(next(MINE), clockOf([warn + 0.4, 42], 0))
    await again(next(THEIRS, 2), clockOf([warn - 3, 42], 1))
    await again(next(MINE, 3), clockOf([warn - 3, 41], 0))
    await pass(5000)
    expect(said()).toEqual(['You have less than 15 seconds left.'])
    expect(heard).toEqual(said())

    await again(next(MINE, 4), clockOf([60, 60], 0))
    expect(warned()).toEqual([])
    expect(said()).toEqual([])
    await pass((60 - warn) * 1000)
    expect(heard).toEqual([said()[0], '', said()[0]])
    listener.disconnect()
  })

  it('says it of the other player\'s clock by their name', async () => {
    await table(MINE, { clock: clockOf([60, warn - 1], 1) })
    expect(warned()).toEqual(['1'])
    expect(said()).toEqual(['Grace has less than 15 seconds left.'])
  })

  it('asks again what the server warns at when the connection opens, if it was not told', async () => {
    const asked = (path: string) => requests.filter((request) => request.path === path).length
    optionsAnswer = { status: 503, body: {} }
    catalogAnswer = { status: 503, body: {} }
    await table(MINE, { ready: false, clock: clockOf([warn - 1, 42], 0) })
    expect(asked('/options')).toBe(1)
    expect(warned()).toEqual([])
    optionsAnswer = { status: 200, body: OPTIONS }
    catalogAnswer = { status: 200, body: CATALOG }
    const reconnect = async () => {
      FakeSocket.last.drop()
      await pass(RECONNECT_DELAYS_MS[0])
      FakeSocket.last.open()
      await again(MINE, clockOf([warn - 1, 42], 0))
    }
    await reconnect()
    expect(warned()).toEqual(['0'])
    expect([asked('/options'), asked('/catalog')]).toEqual([2, 2])
    await reconnect() // it knows by now
    expect([asked('/options'), asked('/catalog')]).toEqual([2, 2])
  })

  describe('at zero', () => {
    const lock = () => button('Lock in dial')

    it('your choices are locked and one sentence says why; the next view with time left unlocks them', async () => {
      await table(MINE, { clock: clockOf([2, 42], 0) })
      await fireEvent.click(radio('Navigate'))
      expect(lock().disabled).toBe(false)
      expect(lockLine()).toBeNull()
      lock().focus()
      await pass(2000)
      expect(lock().disabled).toBe(true)
      expect(lockLine()).toBeTruthy()
      expect(document.activeElement).toBe(document.querySelector('.turn')) // not lost with the disabled button
      lock().disabled = false
      await fireEvent.click(lock())
      expect(sent()).toEqual([]) // the page neither takes an answer nor sends one by itself

      await again(MINE, clockOf([60, 60], 0)) // the server could not answer: full clocks, the same decision
      expect(lock().disabled).toBe(false)
      expect(lockLine()).toBeNull()
      expect(radio('Navigate').checked).toBe(true) // what was chosen is still there
    })

    it('a decision that comes when your time is already up is locked from the start', async () => {
      await table(MINE, { clock: clockOf([0, 42], 0) })
      expect(lockLine()).toBeTruthy()
      expect(radio('Navigate').closest('fieldset')!.disabled).toBe(true)
    })

    it('the sentence comes into a place that was there before it, so that a screen reader says it', async () => {
      await table(THEIRS, { clock: clockOf([1, 42], 1) })
      const places = [...document.querySelectorAll('.turn [role="status"]')]
      await again(next(MINE), clockOf([1, 42], 0))
      expect(lockLine()).toBeNull()
      await pass(1000)
      const line = lockLine()!
      expect(places).toContain(line.closest('[role="status"]'))
      await again(next(THEIRS, 2), clockOf([0, 42], 1))
      expect(line.isConnected && line.textContent).toBe('')
      await again(next(MINE, 3), clockOf([0, 42], 0)) // a decision that comes too late from the start
      expect(lockLine()).toBe(line)
    })

    it('a ship clicked on the table is only looked at', async () => {
      const view = gameAttackTarget.view // you (Ada) choose between Grace's ships 2 and 4
      const click = (uid: number) =>
        fireEvent.click(shipsOnTable()[view.scene.ships.filter((ship) => !ship.destroyed).findIndex((ship) => ship.uid === uid)])
      await table(view, { lobby: lobbyOf(0), clock: clockOf([1, 42], 0) })
      await pass(1000)
      await click(4)
      expect(sent()).toEqual([])
      expect(selectedTab().id).toBe('ship-tab-4')
      await again(view, clockOf([60, 42], 0))
      await click(4)
      expect(sent()).toHaveLength(1)
    })

    it('"Move ship" does not go out, even from a button that forgot to disable itself', async () => {
      const courses = () => sent().filter((message) => message.type === 'course')
      await table(gameCourse.view, { clock: clockOf([42, 1], 1) })
      FakeSocket.last.receive({ ...previewLegal, ...straight() })
      await settle()
      expect(button('Move ship').disabled).toBe(false)
      await pass(1000)
      expect(button('Move ship').disabled).toBe(true)
      button('Move ship').disabled = false
      await press('Move ship')
      expect(courses()).toEqual([])
      await again(gameCourse.view, clockOf([42, 60], 1))
      await press('Move ship')
      expect(courses()).toHaveLength(1)
    })

    it('an answer that was on its way and is refused leaves the choices locked, with both sentences and the focus kept', async () => {
      await table(MINE, { clock: clockOf([1, 42], 0) })
      await fireEvent.click(radio('Navigate'))
      lock().focus()
      await fireEvent.click(lock())
      lock().blur() // a browser drops the focus of a control that is disabled
      await pass(1500)
      expect(lockLine()).toBeNull()
      await refuse('That decision has already been answered.')
      await settle()
      expect(screen.getByRole('alert').textContent).toBe('That decision has already been answered.')
      expect(lockLine()).toBeTruthy()
      expect(lock().disabled).toBe(true)
      expect(document.activeElement).toBe(document.querySelector('.turn'))
      lock().disabled = false
      await fireEvent.click(lock())
      expect(sent()).toHaveLength(1)
    })

    it('stays locked when the connection is lost and comes back, until the server gives more time', async () => {
      await table(MINE, { clock: clockOf([1, 42], 0) })
      await fireEvent.click(radio('Navigate'))
      await pass(1000)
      FakeSocket.last.drop()
      await settle()
      expect(lock().disabled).toBe(true)
      await pass(RECONNECT_DELAYS_MS[0])
      FakeSocket.last.open()
      await settle()
      expect(lock().disabled).toBe(true) // connected, and the server has not spoken yet
      expect(lockLine()).toBeTruthy()
      await again(MINE, clockOf([0, 42], 0))
      expect(lock().disabled).toBe(true)
      expect(lockLine()).toBeTruthy()
      await again(MINE, clockOf([60, 42], 0))
      expect(lock().disabled).toBe(false)
      expect(lockLine()).toBeNull()
    })

    it('a choice already sent is not called too late: its answer is waited for', async () => {
      await table(MINE, { clock: clockOf([1, 42], 0) })
      await lockIn()
      await pass(1500)
      expect(sent()).toHaveLength(1)
      expect(lockLine()).toBeNull()
      expect(lock().disabled).toBe(true)
      await again(next(THEIRS), clockOf([0, 42], 1))
      expect(decisionArea()).toBeNull()
      expect(sent()).toHaveLength(1)
    })

    it('the other player\'s clock at zero locks nothing', async () => {
      await table(MINE, { clock: clockOf([30, 0], 0) })
      expect(lockLine()).toBeNull()
      await lockIn()
      expect(sent()).toHaveLength(1)
    })
  })
})

describe('the way out and the narrow layout', () => {
  it('"Leave game" asks first while the game is being played, in the page, with "Stay" in focus', async () => {
    await table(gameDecision.view)
    await press('Leave game')
    expect(get(connection)).not.toBeNull()
    const question = screen.getByRole('group', { name: 'Leave game' })
    expect(document.activeElement).toBe(within(question).getByRole('button', { name: 'Stay' }))
    await fireEvent.click(within(question).getByRole('button', { name: 'Stay' }))
    await settle()
    expect(screen.queryByRole('group', { name: 'Leave game' })).toBeNull()
    expect(document.activeElement).toBe(button('Leave game'))
    expect(get(connection)).not.toBeNull()

    await press('Leave game')
    await fireEvent.click(within(screen.getByRole('group', { name: 'Leave game' })).getByRole('button', { name: 'Leave game' }))
    expect(get(connection)).toBeNull()
  })

  it('leaves at once when the game is over: there is nothing to lose', async () => {
    await table(gameOver.view)
    await press('Leave game')
    expect(get(connection)).toBeNull()
  })

  const wheelOn = (init: WheelEventInit) => {
    const wheel = new WheelEvent('wheel', { deltaY: -100, bubbles: true, cancelable: true, ...init })
    document.querySelector('.play-area')!.dispatchEvent(wheel)
    return wheel.defaultPrevented
  }
  const scale = () => Number(document.querySelector('[data-zoom]')!.getAttribute('data-zoom'))

  it('in the wide layout the wheel over the table zooms it, and there is no hint', async () => {
    await table(gameDecision.view)
    expect(document.querySelector('[data-wheel-hint]')).toBeNull()
    expect(wheelOn({})).toBe(true)
    await settle()
    expect(scale()).toBeCloseTo(TABLE_WHEEL.perNotch)
  })

  it('in the one-column layout the page scrolls under the wheel; zooming takes Ctrl or Cmd, and a line says so', async () => {
    vi.stubGlobal('matchMedia', (query: string) => ({ matches: query === TABLE_ONE_COLUMN_QUERY }))
    await table(gameDecision.view)
    expect(document.querySelector('.game')!.classList.contains('stacked')).toBe(true)
    expect(document.querySelector('[data-wheel-hint]')!.textContent).toBe(TEXT.wheelNeedsModifier)
    expect(wheelOn({})).toBe(false)
    await settle()
    expect(scale()).toBe(TABLE_ZOOM.min)
    expect(wheelOn({ ctrlKey: true })).toBe(true)
    await settle()
    expect(scale()).toBeCloseTo(TABLE_WHEEL.perNotch)
  })
})

describe('ships with names', () => {
  const VIEW = gameFaceup.view // the real server's: Ada's second ship is Relentless, Grace's last Redemption
  const RELENTLESS = VIEW.scene.ships.find((ship) => ship.given_name === 'Relentless')!

  it('calls a named ship by its name in its tab, on the table and in the panel, over its class and number', async () => {
    await table(VIEW)
    const named = screen.getAllByRole('tab').find((one) => Number(one.dataset.uid) === RELENTLESS.uid)!
    expect(named.textContent).toContain('Relentless')
    expect(named.textContent).not.toContain(RELENTLESS.name)
    expect(labelOf(RELENTLESS.uid, VIEW).textContent!.replace(/\s+/g, ' ')).toContain('Relentless')
    await fireEvent.click(named)
    expect(within(shipPanel()).getByRole('heading').textContent).toBe('Relentless')
    expect(within(shipPanel()).getByText(RELENTLESS.class_title)).toBeTruthy()
  })

  it('shows an unnamed ship as before: its title once, and no class under it', async () => {
    await table(VIEW)
    const unnamed = VIEW.scene.ships.find((ship) => ship.owner === VIEW.you && !ship.given_name)!
    await fireEvent.click(screen.getAllByRole('tab').find((one) => Number(one.dataset.uid) === unnamed.uid)!)
    expect(within(shipPanel()).getAllByText(unnamed.class_title)).toHaveLength(1)
    expect(within(shipPanel()).getByRole('heading').textContent).toBe(unnamed.class_title)
  })

  it('offers its activation and writes the battle log by its name', async () => {
    const log = [{ kind: 'ship_activated', ship: RELENTLESS.uid }] as GameView['log']
    const view = withDecision({ ...VIEW, you: 0, log }, {
      kind: 'activate_ship', prompt: 'activate a ship', player: 0,
      options: [option(0, 'x', { kind: 'ship', ship: RELENTLESS.uid })],
    })
    await table(view)
    expect(button('Activate Relentless')).toBeTruthy()
    expect(document.querySelector('.log')!.textContent).toContain('Your Relentless activated.')
  })
})
