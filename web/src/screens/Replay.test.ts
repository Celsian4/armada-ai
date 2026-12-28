import { fireEvent, render, screen, within } from '@testing-library/svelte'
import { afterEach, beforeEach, describe, expect, it, vi } from 'vitest'

import { REDUCED_MOTION_QUERY, REPLAY as SETTINGS, TEXT } from '../config'
import { catalog, gameSquadronMove, gameSquadronPlace, lobbyWithBot, options } from '../lib/fixtures'
import { enter, leave } from '../lib/session'
import type { TablePlayer } from '../lib/table'
import type { Replay as ReplayAnswer } from '../lib/types'
import { type ApiAnswer, FakeSocket, installFakeApi, installFakeSocket, removeFakeSocket, settle } from '../testing/fakes'
import { logSentence, shipTitle } from '../lib/wording'
import REPLAY from '../testing/replay'
import Replay from './Replay.svelte'

const SEAT = { passcode: 'ABC234', token: 'secret-token' }
const PLAYERS: TablePlayer[] = [
  { name: 'You', tone: 'empire', edge: 'Your edge' },
  { name: 'Grace', tone: 'rebels', edge: "Grace's edge" },
]
const WHO = { you: 0, names: ['You', 'Grace'] }
const STEPS = REPLAY.steps
const LAST = STEPS.length - 1
const speedMs = (name: string) => SETTINGS.speeds.find((one) => one.name === name)!.stepMs

async function replay(answer: ApiAnswer | ((body: unknown) => ApiAnswer) = { status: 200, body: REPLAY }) {
  const requests = installFakeApi({ '/replay': answer })
  enter(SEAT)
  const onclose = vi.fn()
  const rendered = render(Replay, { players: PLAYERS, who: WHO, onclose })
  await settle()
  await settle()
  return { ...rendered, requests, onclose }
}

const button = (name: string | RegExp) => screen.getByRole<HTMLButtonElement>('button', { name })
const words = (element: Element | null) => (element?.textContent ?? '').replace(/\s+/g, ' ').trim()
const where = () => words(document.querySelector('[data-step]'))
const at = (index: number) => `Step ${index + 1} of ${STEPS.length}`
const told = () => [...document.querySelectorAll('[data-told] p')].map(words)
const slider = () => screen.getByRole<HTMLInputElement>('slider')
const root = () => document.querySelector<HTMLElement>('.replay')!
const key = (name: string, on: Element = root()) => fireEvent.keyDown(on, { key: name })
const shipsOnTable = () => document.querySelectorAll('[data-ship]').length

function reducedMotion(on: boolean): void {
  vi.stubGlobal('matchMedia', (query: string) => ({ matches: on && query === REDUCED_MOTION_QUERY }))
}

beforeEach(installFakeSocket)
afterEach(() => {
  leave()
  removeFakeSocket()
})

describe('getting the replay', () => {
  it('asks for it with the seat in the body, never in the address, and says it is loading meanwhile', async () => {
    const requests = installFakeApi({ '/replay': { status: 200, body: REPLAY } })
    enter(SEAT)
    render(Replay, { players: PLAYERS, who: WHO, onclose: () => undefined })
    expect(screen.getAllByRole('status').map(words)).toEqual(['Loading the replay…'])
    expect(screen.getByRole('heading', { level: 1 }).textContent).toBe('Replay')
    await settle()
    await settle()
    expect(requests.filter((request) => request.path !== '/catalog')).toEqual([{ path: '/replay', body: SEAT }])
    expect(screen.queryByText('Loading the replay…')).toBeNull()
    expect(where()).toBe(at(0))
    expect(FakeSocket.last.sent).toEqual([]) // watching sends the game nothing
  })

  it('shows the server\'s sentence when it refuses, and asks again on "Try again"', async () => {
    let refuse = true
    const { requests } = await replay(() =>
      refuse ? { status: 400, body: { error: 'The replay can be watched once the game is over.' } } : { status: 200, body: REPLAY },
    )
    expect(words(screen.getByRole('alert'))).toBe('The replay can be watched once the game is over.')
    expect(document.querySelector('[data-step]')).toBeNull()
    refuse = false
    await fireEvent.click(button('Try again'))
    await settle()
    await settle()
    expect(requests.filter((request) => request.path === '/replay')).toHaveLength(2)
    expect(screen.queryByRole('alert')).toBeNull()
    expect(where()).toBe(at(0))
  })

  it.each([
    [404, 'There is no finished game with that passcode that you played in.'],
    [429, 'Too many attempts from here; wait a minute and try again.'],
  ])('shows the server\'s own sentence for a %i refusal', async (status, sentence) => {
    await replay({ status, body: { error: sentence } })
    expect(words(screen.getByRole('alert'))).toBe(sentence)
    expect(button('Try again')).toBeTruthy()
  })

  it('"Back to the summary" is there in every state', async () => {
    const { onclose } = await replay({ status: 404, body: { error: 'There is no finished game with that passcode that you played in.' } })
    await fireEvent.click(button('Back to the summary'))
    expect(onclose).toHaveBeenCalledOnce()
  })
})

describe('the table at a step', () => {
  it('is the step\'s scene, turned the reader\'s way, without the ships destroyed by then', async () => {
    await replay()
    const alive = (index: number) => STEPS[index].scene.ships.filter((ship) => !ship.destroyed).length
    expect(alive(LAST)).toBeLessThan(alive(0))
    expect(shipsOnTable()).toBe(alive(0))
    expect(words(document.querySelector('[data-round]'))).toBe(`Round ${STEPS[0].scene.round}`)
    await key('End')
    expect(shipsOnTable()).toBe(alive(LAST))
    expect(words(document.querySelector('[data-round]'))).toBe(`Round ${STEPS[LAST].scene.round}`)
    expect(screen.getByRole('group', { name: /Play area at this step/ })).toBeTruthy()
  })

  it('the table is read-only: it has no decision controls and sends nothing', async () => {
    await replay()
    expect(screen.queryByRole('region', { name: 'Your decision' })).toBeNull()
    await fireEvent.click(document.querySelector('[data-ship]')!)
    expect(FakeSocket.last.sent).toEqual([])
  })

  it('for the second seat the table is turned half round', async () => {
    const other: ReplayAnswer = { ...REPLAY, you: 1 }
    await replay({ status: 200, body: other })
    const { width, depth } = STEPS[0].scene.play_area
    expect(document.querySelector('[data-table]')!.getAttribute('transform')).toBe(`matrix(-1 0 0 1 ${width} 0)`)
    expect(depth).toBeGreaterThan(0)
  })
})

describe('stepping', () => {
  it('"Next" and "Previous" go one step, and stop at the ends', async () => {
    await replay()
    expect(button('Previous').disabled).toBe(true)
    await fireEvent.click(button('Next'))
    expect(where()).toBe(at(1))
    await fireEvent.click(button('Previous'))
    expect(where()).toBe(at(0))
    for (let i = 0; i < LAST; i++) await fireEvent.click(button('Next'))
    expect(where()).toBe(at(LAST))
    expect(button('Next').disabled).toBe(true)
  })

  it('stepping by keyboard: the arrow keys, Home and End, with focus anywhere in the replay', async () => {
    await replay()
    for (const next of SETTINGS.keys.next) await key(next)
    expect(where()).toBe(at(SETTINGS.keys.next.length))
    await key(SETTINGS.keys.previous[0])
    expect(where()).toBe(at(SETTINGS.keys.next.length - 1))
    await key(SETTINGS.keys.last[0])
    expect(where()).toBe(at(LAST))
    await key(SETTINGS.keys.next[0]) // nothing past the end
    expect(where()).toBe(at(LAST))
    await key(SETTINGS.keys.first[0])
    expect(where()).toBe(at(0))
    await key(SETTINGS.keys.next[0], button('Next')) // from a control inside it as well
    expect(where()).toBe(at(1))
  })

  it('the slider goes to any step and keeps its own arrow keys', async () => {
    await replay()
    expect(slider().max).toBe(String(LAST))
    await fireEvent.input(slider(), { target: { value: '3' } })
    expect(where()).toBe(at(3))
    expect(slider().getAttribute('aria-valuetext')).toBe(`Step 4 of ${STEPS.length}, round ${STEPS[3].scene.round}`)
    // An arrow key on the slider is the slider's own (the browser moves it and tells the page by `input`): not stepped twice.
    await key('ArrowRight', slider())
    expect(where()).toBe(at(3))
    await fireEvent.click(button('Next'))
    expect(slider().value).toBe('4')
  })

  it('has a mark for every round, each going to the round\'s first step', async () => {
    await replay()
    const firstOf = new Map<number, number>()
    STEPS.forEach((step, index) => {
      if (!firstOf.has(step.scene.round)) firstOf.set(step.scene.round, index)
    })
    expect(firstOf.size).toBeGreaterThan(2)
    const marks = [...screen.getByRole('list', { name: 'Rounds' }).querySelectorAll('button')]
    expect(marks.map(words)).toEqual([...firstOf.keys()].map((round) => `R${round}`))
    for (const [round, index] of firstOf) {
      const mark = screen.getByRole('button', { name: `Go to round ${round}` })
      await fireEvent.click(mark)
      expect(where()).toBe(at(index))
      expect(mark.getAttribute('aria-current')).toBe('step')
      expect(marks.filter((one) => one.hasAttribute('aria-current'))).toHaveLength(1)
      expect(mark.parentElement!.style.left).toMatch(/%$/)
      expect(parseFloat(mark.parentElement!.style.left)).toBeCloseTo((100 * index) / LAST)
    }
  })
})

describe('what a step was', () => {
  it('starts with the game beginning, and the opening lines of the battle log', async () => {
    await replay()
    expect(STEPS[0].log.map((entry) => entry.kind)).toEqual(['round_started', 'phase_started'])
    expect(told()).toEqual(['The game begins.', 'Round 1 began.', 'Command phase.'])
  })

  it('names who answered what, in the table\'s wording, and what the game logged', async () => {
    await replay()
    await fireEvent.click(button('Next'))
    const asked = STEPS[0].scene.pending
    expect(asked?.type === 'decision' && asked.kind === 'set_dial' && asked.player === 0).toBe(true)
    expect(STEPS[1].log.map((entry) => entry.kind)).toEqual(['dial_set'])
    const [answer, logged] = told()
    expect(answer).toMatch(/^You: Set a command dial: (Navigate|Squadron|Concentrate fire|Repair)\.$/)
    // After the game nothing is hidden: the log names the command, not "face down".
    expect(logged).toMatch(/^Your Victory II-class Star Destroyer 1: (Navigate|Squadron|Concentrate fire|Repair) dial set\.$/)
    expect(answer.includes(logged.split(': ')[1].split(' dial')[0])).toBe(true)
  })

  it('shows each step\'s battle log lines, in the live table\'s words, after what was answered', async () => {
    await replay()
    for (const [index, step] of STEPS.entries()) {
      const lines = step.log.map((entry) => logSentence(entry, { scene: step.scene, who: WHO }))
      const shown = told()
      const opening = 1 // the answer, or "The game begins."
      expect(shown.slice(opening, opening + lines.length), `step ${index}`).toEqual(lines)
      if (index < LAST) await fireEvent.click(button('Next'))
    }
  })

  it('tells how an attack ended and a defense token readied', async () => {
    const step = STEPS[1]
    const log = [
      { kind: 'attack_ended', round: 1, phase: 'ship', attacker: 2, attacking_zone: 'front', defender: 0, defending_zone: 'left', damage: 2, destroyed: false },
      { kind: 'defense_token_changed', round: 1, phase: 'status', ship: 0, token_index: 0, token_type: 'brace', state: 'ready', was: 'exhausted' },
    ] as ReplayAnswer['steps'][number]['log']
    await replay({ status: 200, body: { ...REPLAY, steps: [STEPS[0], { ...step, log }] } })
    await fireEvent.click(button('Next'))
    expect(told().slice(1)).toEqual([
      expect.stringMatching(/ finished its attack on your Victory II-class Star Destroyer 1: 2 damage\.$/),
      'Your Victory II-class Star Destroyer 1 readied its brace token.',
    ])
  })

  it('says when the game is over', async () => {
    await replay()
    await key('End')
    expect(told().at(-1)).toBe('The game is over.')
    expect(told().some((line) => /was destroyed\.$/.test(line))).toBe(true)
  })

  it('outlines the ship the answered decision was about', async () => {
    await replay()
    expect(document.querySelector('[data-selected]')).toBeNull()
    await fireEvent.click(button('Next'))
    const asked = STEPS[0].scene.pending
    expect(asked?.type === 'decision' && asked.ship !== null).toBe(true)
    expect(document.querySelectorAll('[data-selected]')).toHaveLength(1)
  })
})

describe('whose side it is seen from', () => {
  const toggle = () => screen.getByRole<HTMLInputElement>('checkbox', { name: TEXT.replayShowHidden })
  const hidden = () => [...document.querySelectorAll('[data-hidden] li')].map(words)
  /** The first step reached by the other player's answer to a decision hidden from the reader. */
  const afterTheirs = STEPS.findIndex((_, index) => {
    const asked = index > 0 ? STEPS[index - 1].scene.pending : null
    return asked?.type === 'decision' && asked.player !== WHO.you && asked.options === null
  })

  it('is the reader\'s own side at first: what the other player kept hidden then stays hidden', async () => {
    expect(afterTheirs).toBeGreaterThan(0)
    await replay()
    expect(toggle().checked).toBe(false)
    await fireEvent.input(slider(), { target: { value: String(afterTheirs) } })
    expect(told()[0]).toBe('Grace: Set a command dial: answered.')
    expect(document.querySelector('[data-hidden]')).toBeNull()
  })

  it('shows both sides\' hidden information when asked, at every step until it is turned off', async () => {
    await replay()
    await fireEvent.click(toggle())
    expect(toggle().checked).toBe(true)
    await fireEvent.input(slider(), { target: { value: String(afterTheirs) } })
    expect(told()[0]).toMatch(/^Grace: Set a command dial: (Navigate|Squadron|Concentrate fire|Repair)\.$/)
    const theirs = STEPS[afterTheirs].open.ships.filter((ship) => ship.owner !== WHO.you && ship.dials.length > 0)
    expect(theirs.length).toBeGreaterThan(0)
    expect(hidden().some((line) => /^Grace's .+: dials (Navigate|Squadron|Concentrate fire|Repair)/.test(line))).toBe(true)
    await key('End')
    const cards = STEPS[LAST].open.ships.flatMap((ship) => ship.facedown)
    expect(cards.length).toBeGreaterThan(0)
    expect(hidden().some((line) => line.includes('face-down damage'))).toBe(true)
    await fireEvent.click(toggle())
    expect(document.querySelector('[data-hidden]')).toBeNull()
  })

  it('the toggle is a control of its own: its space key is not "Play"', async () => {
    await replay()
    await key(' ', toggle())
    expect(screen.queryByRole('button', { name: 'Pause' })).toBeNull()
  })
})

describe('playing by itself', () => {
  it('"Play" steps at the chosen speed until the end, then stops', async () => {
    await replay()
    await fireEvent.click(button('Play'))
    expect(button('Pause')).toBeTruthy()
    const stepMs = speedMs(SETTINGS.defaultSpeed)
    await vi.advanceTimersByTimeAsync(stepMs - 1)
    expect(where()).toBe(at(0))
    await vi.advanceTimersByTimeAsync(1)
    expect(where()).toBe(at(1))
    await vi.advanceTimersByTimeAsync(stepMs * LAST)
    expect(where()).toBe(at(LAST))
    expect(button('Play')).toBeTruthy()
    // From the end it starts over.
    await fireEvent.click(button('Play'))
    expect(where()).toBe(at(0))
  })

  it('"Pause", and any step by hand, stop it', async () => {
    await replay()
    const stepMs = speedMs(SETTINGS.defaultSpeed)
    await fireEvent.click(button('Play'))
    await vi.advanceTimersByTimeAsync(stepMs)
    await fireEvent.click(button('Pause'))
    await vi.advanceTimersByTimeAsync(stepMs * 3)
    expect(where()).toBe(at(1))
    await fireEvent.click(button('Play'))
    await fireEvent.click(button('Next'))
    expect(button('Play')).toBeTruthy()
    await vi.advanceTimersByTimeAsync(stepMs * 3)
    expect(where()).toBe(at(2))
  })

  it('the speed is one of the configured ones and takes effect while playing', async () => {
    await replay()
    const speed = screen.getByRole<HTMLSelectElement>('combobox', { name: 'Speed' })
    expect([...speed.options].map((option) => option.value)).toEqual(SETTINGS.speeds.map((one) => one.name))
    expect(speed.value).toBe(SETTINGS.defaultSpeed)
    const fastest = [...SETTINGS.speeds].sort((a, b) => a.stepMs - b.stepMs)[0]
    expect(fastest.name).not.toBe(SETTINGS.defaultSpeed)
    await fireEvent.click(button('Play'))
    await fireEvent.change(speed, { target: { value: fastest.name } })
    await vi.advanceTimersByTimeAsync(fastest.stepMs)
    expect(where()).toBe(at(1))
  })

  it('the play key toggles it, but a space on a button is the button\'s own', async () => {
    await replay()
    const letter = SETTINGS.keys.toggle.find((one) => one !== ' ')!
    await key(letter)
    expect(button('Pause')).toBeTruthy()
    await key(' ', button('Next'))
    expect(button('Pause')).toBeTruthy()
    await key(' ')
    expect(button('Play')).toBeTruthy()
  })

  it('a screen reader is told a step taken by hand, and not every step while it plays', async () => {
    await replay()
    const region = document.querySelector('[data-told]')!
    expect(region.getAttribute('aria-live')).toBe('polite')
    await fireEvent.click(button('Play'))
    expect(region.getAttribute('aria-live')).toBe('off')
  })

  it('stops its timer when the replay is closed', async () => {
    const { unmount } = await replay()
    await fireEvent.click(button('Play'))
    expect(vi.getTimerCount()).toBeGreaterThan(0)
    unmount()
    expect(vi.getTimerCount()).toBe(0)
  })

  it('with reduced motion "Play" is still offered: stepping by a timer is not an animation', async () => {
    reducedMotion(true)
    await replay()
    expect(screen.getByRole<HTMLSelectElement>('combobox', { name: 'Speed' }).value).toBe(SETTINGS.defaultSpeed)
    await fireEvent.click(button('Play'))
    await vi.advanceTimersByTimeAsync(speedMs(SETTINGS.defaultSpeed))
    expect(where()).toBe(at(1))
    await fireEvent.click(button('Pause'))
    const letter = SETTINGS.keys.toggle.find((one) => one !== ' ')!
    await key(letter)
    expect(button('Pause')).toBeTruthy()
  })

  it('without reduced motion "Play" is offered', async () => {
    reducedMotion(false)
    await replay()
    expect(button('Play')).toBeTruthy()
  })
})

describe('ships with names', () => {
  it('calls a named ship by its name in every line about it, on the table and in the hidden information', async () => {
    const uid = 0
    const rename = <T extends { uid: number; title: string; given_name: string | null }>(ships: T[]) =>
      ships.map((ship) => (ship.uid === uid ? { ...ship, title: 'Tantive IV', given_name: 'Tantive IV' } : ship))
    const answer: ReplayAnswer = {
      ...REPLAY,
      steps: STEPS.map((step) => ({
        ...step,
        scene: { ...step.scene, ships: rename(step.scene.ships) },
        open: { ...step.open, ships: rename(step.open.ships) },
      })),
    }
    const index = STEPS.findIndex(
      (step) => step.open.ships[uid].dials.length > 0 && step.log.some((entry) => 'ship' in entry && entry.ship === uid),
    )
    expect(index).toBeGreaterThan(0)
    await replay({ status: 200, body: answer })
    await fireEvent.input(slider(), { target: { value: String(index) } })
    expect(told().join(' ')).toContain('Your Tantive IV')
    expect(document.querySelector('[data-ship-label] .name')!.textContent).toBe('Tantive IV')
    await fireEvent.click(screen.getByRole('checkbox', { name: TEXT.replayShowHidden }))
    expect(words(document.querySelector('[data-hidden]'))).toContain('Your Tantive IV: dials')
  })
})

describe('face-up damage cards', () => {
  /** The replay with a face-up card (and one the catalog does not know) on its first ship at the first step. */
  const dealt = (): ReplayAnswer => {
    const answer = structuredClone(REPLAY)
    answer.steps[0].scene.ships[0].faceup = ['life_support_failure', 'a_card_since_dropped']
    return answer
  }
  const SETTINGS_ON = lobbyWithBot.lobby.settings

  async function watch(settings = SETTINGS_ON, answer = dealt()) {
    installFakeApi({ '/replay': { status: 200, body: answer }, '/catalog': { status: 200, body: catalog } })
    enter(SEAT)
    const switches = options.features[settings.ruleset]
    render(Replay, { players: PLAYERS, who: WHO, settings, switches, onclose: () => undefined })
    await settle()
    await settle()
  }

  it('are listed under their ship at that step, and say what they do', async () => {
    await watch()
    const list = screen.getByRole('list', { name: new RegExp(shipTitle(STEPS[0].scene, STEPS[0].scene.ships[0].uid)) })
    await fireEvent.click(within(list).getByRole('button', { name: 'Life support failure' }))
    expect(screen.getByRole('tooltip').textContent).toContain('You cannot have any command tokens.')
    expect(screen.getByRole('tooltip').textContent).not.toContain('switched off')
    // A card the catalog no longer knows is still named, and is no control.
    expect(list.textContent).toContain('A card since dropped')
    expect(within(list).getAllByRole('button')).toHaveLength(1)
    await fireEvent.click(button('Next'))
    expect(screen.queryByRole('region', { name: TEXT.replayFaceup })).toBeNull()
  })

  it('say that the effects are off when the game had them off', async () => {
    await watch({ ...SETTINGS_ON, features: { ...SETTINGS_ON.features, damage_effects: false } })
    await fireEvent.click(button('Life support failure'))
    expect(screen.getByRole('tooltip').textContent).toContain(
      'This card does nothing in this game: “Damage card effects” is switched off.',
    )
  })

  it('hand the focus to the controls when a step takes the focused card away, so the keys go on working', async () => {
    await watch()
    const card = button('Life support failure')
    card.focus()
    await key('ArrowRight', card)
    await settle()
    expect(where()).toBe(at(1))
    expect(card.isConnected).toBe(false)
    expect(document.activeElement).toBe(button('Play'))
    await key('ArrowRight', document.activeElement!)
    expect(where()).toBe(at(2))
  })

  it('leave the focus where it is when a step takes away a card without it', async () => {
    await watch()
    slider().focus()
    await key('.', root())
    await settle()
    expect(where()).toBe(at(1))
    expect(document.activeElement).toBe(slider())
  })
})

describe('a game with squadrons', () => {
  const FREE: [number, number] = [700, 800]
  /** Two steps of a game: a squadron is asked where it goes, and then stands there. */
  function moved(answer: { option?: number; spot?: [number, number] }, from = gameSquadronMove): ReplayAnswer {
    const before = structuredClone(from.view.scene)
    const after = structuredClone(before)
    const asked = before.pending!
    const chosen = asked.options!.find((one) => one.index === answer.option)
    const to = answer.spot ?? (chosen?.kind === 'spot' ? ([chosen.x, chosen.y] as [number, number]) : null)
    if (to) after.squadrons.find((one) => one.uid === asked.spot!.squadron)!.centre = to
    after.pending = null
    const step = (scene: typeof before) => ({ ...STEPS[0], scene, open: { ...scene, ships: [] } })
    return {
      ...REPLAY, you: 1,
      steps: [
        { ...step(before), answer: null, spot: null, log: [] },
        { ...step(after), answer: answer.option ?? null, spot: answer.spot ?? null, log: [] },
      ],
    } as unknown as ReplayAnswer
  }
  const WHO_SECOND = { you: 1, names: ['Ada', 'You'] }
  async function watch(body: ReplayAnswer) {
    installFakeApi({ '/replay': { status: 200, body } })
    enter(SEAT)
    render(Replay, { players: PLAYERS, who: WHO_SECOND, onclose: () => undefined })
    await settle()
    await settle()
    await key('End')
  }
  const way = () => document.querySelector('[data-sent-to]')

  it('draws them, and the free spot one was sent to with its way there from where it was', async () => {
    await watch(moved({ spot: FREE }))
    const { squadrons } = gameSquadronMove.view.scene
    expect(document.querySelectorAll('[data-squadron]')).toHaveLength(squadrons.filter((one) => !one.destroyed).length)
    const [x, y] = squadrons.find((one) => one.uid === 8)!.centre
    expect(way()!.getAttribute('data-sent-to')).toBe('free')
    const line = way()!.querySelector('line')!
    expect(['x1', 'y1', 'x2', 'y2'].map((name) => Number(line.getAttribute(name)))).toEqual([x, y, ...FREE])
    expect(told()).toEqual(['You: Move your X-wing Squadron: A free spot.'])
    expect(document.querySelector('[data-squadron="8"] [data-selected]')).toBeTruthy()
  })

  it('says of a listed spot that it was suggested, and of its own that it stayed, with no way drawn', async () => {
    await watch(moved({ option: 1 }))
    expect(way()!.getAttribute('data-sent-to')).toBe('suggested')
    expect(told()).toEqual(['You: Move your X-wing Squadron: A suggested spot.'])
  })

  it.each([
    ['by the listed option', { option: 0 }],
    ['as a free spot', { spot: gameSquadronMove.view.scene.squadrons.find((one) => one.uid === 8)!.centre }],
  ])('says that it stayed where it was, %s', async (_, answer) => {
    await watch(moved(answer))
    expect(way()).toBeNull()
    expect(told()).toEqual(['You: Move your X-wing Squadron: Stay where it is.'])
  })

  it('draws where a ship\'s move put one', async () => {
    await watch(moved({ option: 1 }, gameSquadronPlace))
    expect(way()).toBeTruthy()
  })

  it('has none of it in a game without', async () => {
    await replay()
    for (let at = 0; at < STEPS.length; at += 1) {
      expect(document.querySelector('[data-squadron], [data-sent-to]')).toBeNull()
      const page = document.body.cloneNode(true) as HTMLElement
      page.querySelector('[aria-label="Phases of the round"]')!.remove()
      const names = ['aria-label', 'title'].flatMap((name) =>
        [...page.querySelectorAll(`[${name}]`)].map((one) => one.getAttribute(name)))
      for (const text of [page.textContent, ...names]) expect(text).not.toMatch(/squadron|raid|engaged|a free spot/i)
      await key('ArrowRight')
    }
  })
})
