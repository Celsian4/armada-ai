import { fireEvent, render, screen, within } from '@testing-library/svelte'
import { get } from 'svelte/store'
import { afterEach, beforeEach, describe, expect, it } from 'vitest'

import {
  INVITE_PARAM,
  PLAYER_NAME_STORAGE_KEY,
  RECENT_GAMES_MAX,
  RECENT_GAMES_STORAGE_KEY,
  SEAT_STORAGE_KEY,
  WS_CLOSE,
} from '../config'
import { options as realOptions } from '../lib/fixtures'
import { presetLabel } from '../lib/format'
import { rememberGame } from '../lib/recent'
import { leave, resume, seat } from '../lib/session'
import { FakeSocket, OPTIONS, installFakeApi, installFakeSocket, removeFakeSocket, settle } from '../testing/fakes'
import Home from './Home.svelte'

const SEAT = { passcode: 'ABC234', token: 'secret-token' }
const created = { '/lobbies': { status: 201, body: SEAT } }

async function home(answers: Parameters<typeof installFakeApi>[0] = {}) {
  const requests = installFakeApi(answers)
  render(Home)
  await settle()
  return requests
}

const field = (label: string | RegExp) => screen.getByLabelText(label) as HTMLInputElement
const group = (name: string) => within(screen.getByRole('group', { name }))
const choose = (groupName: string, choice: string) => fireEvent.click(group(groupName).getByRole('radio', { name: choice }))
const type = (label: string, text: string) => fireEvent.input(field(label), { target: { value: text } })
const press = (name: string) => fireEvent.click(screen.getByRole('button', { name }))
const chosen = (groupName: string) =>
  (group(groupName).getAllByRole('radio') as HTMLInputElement[]).filter((radio) => radio.checked).map((radio) => radio.value)
const [SMALL, WIDE] = OPTIONS.play_areas.presets.map(presetLabel)
/** The switches of a ruleset, each as the server's default has it. */
const defaultSwitches = (ruleset: string, offered = OPTIONS) =>
  Object.fromEntries(offered.features[ruleset].map((f) => [f.name, f.default]))
const switchBox = (title: string) => screen.getByRole('checkbox', { name: title }) as HTMLInputElement
const descriptionOf = (element: Element) =>
  (element.getAttribute('aria-describedby') ?? '')
    .split(' ')
    .map((id) => document.getElementById(id)?.textContent?.trim())
    .join(' ')
const savedRecent = () => JSON.parse(localStorage.getItem(RECENT_GAMES_STORAGE_KEY) ?? '[]') as { passcode: string }[]

beforeEach(installFakeSocket)
afterEach(() => {
  leave()
  history.replaceState(null, '', '/')
  removeFakeSocket()
})

describe('Home: create a game', () => {
  it('offers what the server offers, with its defaults chosen', async () => {
    await home()
    for (const ruleset of OPTIONS.rulesets) expect(group('Rules').getByRole('radio', { name: ruleset.title })).toBeTruthy()
    const rules = OPTIONS.rulesets.find((r) => r.id === OPTIONS.default_ruleset)!
    expect((group('Rules').getByRole('radio', { name: rules.title }) as HTMLInputElement).checked).toBe(true)
    for (const preset of OPTIONS.points.presets) {
      expect(group('Fleet points').getByRole('radio', { name: String(preset) })).toBeTruthy()
    }
    expect(group('Play area').getAllByRole('radio')).toHaveLength(OPTIONS.play_areas.presets.length + 1)
    expect(field('Your name').maxLength).toBe(OPTIONS.name_max_chars)
    // The defaults are the server's, which are not the first of each list here.
    expect((group('Fleet points').getByRole('radio', { name: String(OPTIONS.defaults.points) }) as HTMLInputElement).checked).toBe(true)
    expect((group('Play area').getByRole('radio', { name: WIDE }) as HTMLInputElement).checked).toBe(true)
  })

  it('names each table preset with the server\'s label and its size', async () => {
    await home()
    expect(SMALL).toBe('Kitchen table (3 × 3 ft)')
    for (const label of [SMALL, WIDE]) expect(group('Play area').getByRole('radio', { name: label })).toBeTruthy()
  })

  it('a game created without choosing anything has the server\'s defaults', async () => {
    const requests = await home(created)
    await type('Your name', 'Ada')
    await press('Create game')
    await settle()
    expect(requests.at(-1)?.body).toEqual({
      name: 'Ada',
      settings: {
        ruleset: OPTIONS.default_ruleset,
        points_limit: OPTIONS.defaults.points,
        play_area: OPTIONS.defaults.play_area,
        features: defaultSwitches(OPTIONS.default_ruleset),
        move_seconds: null,
      },
    })
  })

  it('default points that are not a preset start in the custom field', async () => {
    const points = OPTIONS.points.presets[0] + 1
    const offered = { ...OPTIONS, defaults: { ...OPTIONS.defaults, points } }
    const requests = await home({ ...created, '/options': { status: 200, body: offered } })
    expect(chosen('Fleet points')).toEqual(['custom'])
    expect(field('Points for each fleet').value).toBe(String(points))
    await press('Create game')
    await settle()
    expect(requests.at(-1)?.body).toMatchObject({ settings: { points_limit: points } })
  })

  it('shows what the real server offers (the answer in fixtures/options)', async () => {
    const requests = await home({ ...created, '/options': { status: 200, body: realOptions } })
    const area = realOptions.play_areas.presets.find((preset) => preset.name === realOptions.defaults.play_area)!
    expect((group('Play area').getByRole('radio', { name: presetLabel(area) }) as HTMLInputElement).checked).toBe(true)
    expect(group('Rules').getAllByRole('radio')).toHaveLength(realOptions.rulesets.length)
    await press('Create game')
    await settle()
    expect(requests.at(-1)?.body).toMatchObject({
      settings: {
        ruleset: realOptions.default_ruleset,
        points_limit: realOptions.defaults.points,
        play_area: realOptions.defaults.play_area,
        features: defaultSwitches(realOptions.default_ruleset, realOptions),
      },
    })
  })

  it('offers the switches of the chosen rules, each with its description, at the server\'s default', async () => {
    await home()
    const offered = OPTIONS.features[OPTIONS.default_ruleset]
    const switches = within(screen.getByRole('group', { name: 'Rules options' })).getAllByRole('checkbox')
    expect(switches).toHaveLength(offered.length)
    for (const feature of offered) {
      expect(switchBox(feature.title).checked).toBe(feature.default)
      expect(descriptionOf(switchBox(feature.title))).toBe(feature.description)
    }
    // Other rules, other switches.
    await choose('Rules', OPTIONS.rulesets[0].title)
    for (const feature of offered) expect(screen.queryByRole('checkbox', { name: feature.title })).toBeNull()
    for (const feature of OPTIONS.features[OPTIONS.rulesets[0].id]) {
      expect(switchBox(feature.title).checked).toBe(feature.default)
    }
  })

  it('sends the switches as chosen, and keeps each rules\' own choices', async () => {
    const requests = await home(created)
    await type('Your name', 'Ada')
    const [on, off] = OPTIONS.features[OPTIONS.default_ruleset]
    await fireEvent.click(switchBox(on.title))
    await fireEvent.click(switchBox(off.title))
    await choose('Rules', OPTIONS.rulesets[0].title)
    await choose('Rules', OPTIONS.rulesets[1].title)
    expect(switchBox(on.title).checked).toBe(!on.default)
    await press('Create game')
    await settle()
    expect(requests.at(-1)?.body).toMatchObject({
      settings: { ruleset: OPTIONS.default_ruleset, features: { [on.name]: !on.default, [off.name]: !off.default } },
    })
  })

  it('a ruleset with no switches offers none and sends none', async () => {
    const offered = { ...OPTIONS, features: { ...OPTIONS.features, [OPTIONS.default_ruleset]: [] } }
    const requests = await home({ ...created, '/options': { status: 200, body: offered } })
    expect(screen.queryByRole('group', { name: 'Rules options' })).toBeNull()
    await press('Create game')
    await settle()
    expect(requests.at(-1)?.body).toMatchObject({ settings: { features: {} } })
  })

  it('the real server\'s switches are offered with their own titles and sent off when switched off', async () => {
    const requests = await home({ ...created, '/options': { status: 200, body: realOptions } })
    const [feature] = realOptions.features[realOptions.default_ruleset]
    expect(switchBox(feature.title).checked).toBe(feature.default)
    expect(descriptionOf(switchBox(feature.title))).toBe(feature.description)
    await fireEvent.click(switchBox(feature.title))
    await press('Create game')
    await settle()
    expect(requests.at(-1)?.body).toMatchObject({ settings: { features: { [feature.name]: !feature.default } } })
  })

  it('test_custom_size_shows_inputs', async () => {
    await home()
    expect(screen.queryByLabelText('Width (inches)')).toBeNull()
    await choose('Play area', 'Custom size')
    const { min_in, max_in } = OPTIONS.play_areas.custom
    for (const label of ['Width (inches)', 'Length (inches)']) {
      expect(field(label).type).toBe('number')
      expect(field(label).min).toBe(String(min_in))
      expect(field(label).max).toBe(String(max_in))
    }
    expect(screen.getByText(/deployment zones and obstacles/i)).toBeTruthy()
    await choose('Play area', SMALL)
    expect(screen.queryByLabelText('Width (inches)')).toBeNull()
  })

  it('the custom points input keeps to the bounds the server gives', async () => {
    await home()
    expect(screen.queryByLabelText('Points for each fleet')).toBeNull()
    await choose('Fleet points', 'Custom')
    const points = field('Points for each fleet')
    expect(points.type).toBe('number')
    expect(points.min).toBe(String(OPTIONS.points.min))
    expect(points.max).toBe(String(OPTIONS.points.max))
    expect(Number(points.value)).toBeGreaterThanOrEqual(OPTIONS.points.min)
    expect(Number(points.value)).toBeLessThanOrEqual(OPTIONS.points.max)
  })

  it('test_create_sends_settings', async () => {
    const requests = await home(created)
    await type('Your name', 'Ada')
    await choose('Rules', OPTIONS.rulesets[0].title)
    await choose('Fleet points', String(OPTIONS.points.presets[0]))
    await choose('Play area', SMALL)
    await press('Create game')
    await settle()
    expect(requests.at(-1)).toEqual({
      path: '/lobbies',
      body: {
        name: 'Ada',
        settings: {
          ruleset: OPTIONS.rulesets[0].id,
          points_limit: OPTIONS.points.presets[0],
          play_area: OPTIONS.play_areas.presets[0].name,
          features: defaultSwitches(OPTIONS.rulesets[0].id),
          move_seconds: null,
        },
      },
    })
    // The page is now in that game.
    expect(get(seat)).toEqual(SEAT)
    expect(new URL(FakeSocket.last.url).searchParams.get('passcode')).toBe(SEAT.passcode)
  })

  it('custom points and a custom size are sent as numbers', async () => {
    const requests = await home(created)
    await type('Your name', 'Ada')
    await choose('Fleet points', 'Custom')
    await type('Points for each fleet', '250')
    await choose('Play area', 'Custom size')
    await type('Width (inches)', '48')
    await type('Length (inches)', '40.5')
    await press('Create game')
    await settle()
    expect(requests.at(-1)?.body).toEqual({
      name: 'Ada',
      settings: {
        ruleset: OPTIONS.default_ruleset,
        points_limit: 250,
        play_area: [48, 40.5],
        features: defaultSwitches(OPTIONS.default_ruleset),
        move_seconds: null,
      },
    })
  })

  describe('the move timer', () => {
    const offering = (move_timer: Partial<typeof OPTIONS.move_timer>) =>
      ({ ...created, '/options': { status: 200, body: { ...OPTIONS, move_timer: { ...OPTIONS.move_timer, ...move_timer } } } })
    const labels = () => group('Move timer').getAllByRole('radio').map((radio) => radio.closest('label')!.textContent!.trim())
    const sentTimer = async (requests: { body: unknown }[]) => {
      await press('Create game')
      await settle()
      return (requests.at(-1)!.body as { settings: { move_seconds: unknown } }).settings.move_seconds
    }

    it('is off, one of the server\'s times or a time of one\'s own', async () => {
      await home({ '/options': { status: 200, body: realOptions } })
      expect(labels()).toEqual(['Off', '1 min', '2 min', '3 min', '5 min', 'Custom'])
      expect(chosen('Move timer')).toEqual(['off'])
      expect(screen.queryByLabelText('Minutes for each turn')).toBeNull()
    })

    it('a time of the server\'s is sent in seconds, and Off as null', async () => {
      const requests = await home(created)
      expect(labels()).toEqual(['Off', '45 s', '1 min 30 s', 'Custom'])
      await choose('Move timer', '1 min 30 s')
      expect(await sentTimer(requests)).toBe(90)
      await choose('Move timer', 'Off')
      expect(await sentTimer(requests)).toBeNull()
    })

    it.each([['1.5', 90], ['7', 420], ['0.7', 42], ['1.01', 61]])('%s minutes of one\'s own are sent as %d whole seconds', async (typed, seconds) => {
      const requests = await home(created)
      await choose('Move timer', 'Custom')
      await type('Minutes for each turn', typed)
      expect(await sentTimer(requests)).toBe(seconds)
    })

    it('the custom field takes parts of a minute and says the server\'s bounds', async () => {
      const { min, max } = realOptions.move_timer
      await home({ '/options': { status: 200, body: realOptions } })
      await choose('Move timer', 'Custom')
      const minutes = field('Minutes for each turn')
      expect([minutes.type, minutes.step, minutes.min, minutes.max]).toEqual(['number', 'any', String(min / 60), String(max / 60)])
      expect(descriptionOf(minutes)).toBe('From 0.5 to 30.')
    })

    it.each(['', '0', '0.001'])('Custom with no time in it (%j) is not quietly Off: the server is asked and refuses it', async (typed) => {
      const requests = await home(created)
      await choose('Move timer', 'Custom')
      await type('Minutes for each turn', typed)
      expect(await sentTimer(requests)).toBe('')
    })

    it('starts from the server\'s default, a preset or not', async () => {
      await home(offering({ default: 90 }))
      expect(chosen('Move timer')).toEqual(['90'])
      leave()
      document.body.innerHTML = ''
      const requests = await home(offering({ default: 100 }))
      expect(chosen('Move timer')).toEqual(['custom'])
      expect(await sentTimer(requests)).toBe(100)
    })

    it('the server\'s refusal marks the field', async () => {
      const sentence = 'A move timer is off, or from 30 seconds to 30 minutes.'
      await home({ '/lobbies': { status: 400, body: { error: sentence } } })
      await choose('Move timer', 'Custom')
      await type('Minutes for each turn', '99')
      await press('Create game')
      await settle()
      expect(field('Minutes for each turn').getAttribute('aria-invalid')).toBe('true')
      expect(descriptionOf(field('Minutes for each turn'))).toContain(sentence)
      expect(field('Your name').getAttribute('aria-invalid')).toBeNull()
    })
  })

  it('test_server_error_shown', async () => {
    const sentence = 'Fleet points must be a whole number from 90 to 700.'
    await home({ '/lobbies': { status: 400, body: { error: sentence } } })
    await type('Your name', 'Ada')
    await press('Create game')
    await settle()
    expect(screen.getByRole('alert').textContent).toBe(sentence)
    expect(get(seat)).toBeNull()
    expect(FakeSocket.instances).toHaveLength(0)
    expect((screen.getByRole('button', { name: 'Create game' }) as HTMLButtonElement).disabled).toBe(false)
  })

  it('too many new games (429) shows the sentence the server gave', async () => {
    const sentence = 'Too many new games from here; wait a minute and try again.'
    await home({ '/lobbies': { status: 429, body: { error: sentence } } })
    await press('Create game')
    await settle()
    expect(screen.getByRole('alert').textContent).toBe(sentence)
  })

  it('says so and offers to ask again when the server does not answer', async () => {
    const sentence = 'The server is being updated.'
    await home({ '/options': { status: 503, body: { error: sentence } } })
    expect(screen.getByRole('alert').textContent).toBe(sentence)
    expect(screen.queryByRole('button', { name: 'Create game' })).toBeNull()
    installFakeApi()
    await press('Try again')
    await settle()
    expect(screen.getByRole('button', { name: 'Create game' })).toBeTruthy()
  })
})

describe('Home: join a game', () => {
  it('test_join_normalises_display', async () => {
    const requests = await home({ '/join': { status: 200, body: SEAT } })
    await type('Passcode', 'abc 234')
    expect(field('Passcode').value).toBe('ABC234')
    await type('Your name', 'Grace')
    await press('Join game')
    await settle()
    expect(requests.at(-1)).toEqual({ path: '/join', body: { passcode: 'ABC234', name: 'Grace' } })
    expect(get(seat)).toEqual(SEAT)
  })

  it('a refused join shows the server\'s sentence beside the join form', async () => {
    const sentence = 'There is no game with that passcode.'
    await home({ '/join': { status: 404, body: { error: sentence } } })
    await type('Passcode', 'zzz999')
    await press('Join game')
    await settle()
    const alert = screen.getByRole('alert')
    expect(alert.textContent).toBe(sentence)
    expect(screen.getByRole('form', { name: 'Join a game' }).contains(alert)).toBe(true)
  })

  it('an invite link fills in the passcode', async () => {
    history.replaceState(null, '', `/?${INVITE_PARAM}=abc234`)
    await home()
    expect(field('Passcode').value).toBe('ABC234')
  })
})

describe('Home: recent games', () => {
  it('a game created here is remembered with its passcode, the name used and when', async () => {
    await home(created)
    await type('Your name', 'Ada')
    await press('Create game')
    await settle()
    const [game, ...others] = JSON.parse(localStorage.getItem(RECENT_GAMES_STORAGE_KEY) ?? '[]')
    expect(others).toHaveLength(0)
    expect(game).toMatchObject({ passcode: SEAT.passcode, name: 'Ada' })
    expect(typeof game.when).toBe('number')
  })

  it('lists the games played from this browser, newest first, and no more than the limit', async () => {
    for (let i = 0; i < RECENT_GAMES_MAX + 2; i++) rememberGame({ passcode: `GAME${i}`, token: `t${i}` }, 'Ada', i)
    expect(savedRecent()).toHaveLength(RECENT_GAMES_MAX)
    await home()
    const items = within(screen.getByRole('list', { name: 'Recent games' })).getAllByRole('listitem')
    expect(items).toHaveLength(RECENT_GAMES_MAX)
    expect(items[0].textContent).toContain(`GAME${RECENT_GAMES_MAX + 1}`)
    expect(items[0].textContent).toContain('Ada')
    expect(document.body.textContent).not.toContain('t3')
  })

  it('says so when there are none', async () => {
    await home()
    expect(screen.queryByRole('list', { name: 'Recent games' })).toBeNull()
    expect(screen.getByText(/games you create or join/i)).toBeTruthy()
  })

  it('goes back into a recent game, and forgets one the server no longer knows', async () => {
    rememberGame({ passcode: 'OLD234', token: 'old-token' }, 'Ada', 1)
    rememberGame(SEAT, 'Ada', 2)
    await home()
    await press(`Return to game ${SEAT.passcode}`)
    expect(get(seat)).toEqual(SEAT)
    expect(new URL(FakeSocket.last.url).searchParams.get('token')).toBe(SEAT.token)
    FakeSocket.last.drop(WS_CLOSE.noSeat)
    expect(get(seat)).toBeNull()
    expect(savedRecent().map((game) => game.passcode)).toEqual(['OLD234'])
  })

  it('a dropped connection that is not "no such seat" keeps the game in the list', async () => {
    rememberGame(SEAT, 'Ada', 1)
    await home()
    await press(`Return to game ${SEAT.passcode}`)
    FakeSocket.last.drop()
    expect(savedRecent()).toHaveLength(1)
  })
})

describe('Home: one request at a time', () => {
  const button = (name: string) => screen.getByRole('button', { name }) as HTMLButtonElement
  const asked = (requests: { path: string }[]) => requests.map((request) => request.path).filter((path) => path !== '/options')

  it('while a join is being asked, neither form can be sent', async () => {
    const requests = await home({ ...created, '/join': { status: 200, body: SEAT } })
    await press('Join game') // asked, not yet answered
    expect(button('Join game').disabled).toBe(true)
    expect(button('Create game').disabled).toBe(true)
    fireEvent.submit(screen.getByRole('form', { name: 'New game' })) // Enter in a field does not need the button
    button('Create game').click()
    await settle()
    expect(asked(requests)).toEqual(['/join'])
  })

  it('while a new game is being asked, neither form can be sent; after a refusal both can again', async () => {
    const requests = await home({ '/lobbies': { status: 400, body: { error: 'Not like that.' } } })
    await press('Create game')
    expect(button('Create game').disabled).toBe(true)
    expect(button('Join game').disabled).toBe(true)
    fireEvent.submit(screen.getByRole('form', { name: 'Join a game' }))
    await settle()
    expect(asked(requests)).toEqual(['/lobbies'])
    expect(button('Create game').disabled).toBe(false)
    expect(button('Join game').disabled).toBe(false)
  })
})

describe('Home: an error that is about one field', () => {
  /** The sentences that describe a field, by the ids in its aria-describedby. */
  const described = (label: string) =>
    (field(label).getAttribute('aria-describedby') ?? '').split(' ').map((id) => document.getElementById(id)?.textContent)
  const invalid = (label: string) => field(label).getAttribute('aria-invalid') === 'true'

  it('an unknown passcode marks the passcode field and ties it to the sentence', async () => {
    const sentence = 'There is no game with that passcode.'
    await home({ '/join': { status: 404, body: { error: sentence } } })
    expect(invalid('Passcode')).toBe(false)
    await type('Passcode', 'zzz999')
    await press('Join game')
    await settle()
    expect(screen.getByRole('alert').textContent).toBe(sentence)
    expect(invalid('Passcode')).toBe(true)
    expect(described('Passcode')).toContain(sentence)
    expect(invalid('Your name')).toBe(false)
  })

  it('a refused name marks the name field, whichever form was sent', async () => {
    const sentence = 'Please enter a name.'
    await home({ '/join': { status: 400, body: { error: sentence } } })
    await press('Join game')
    await settle()
    expect(invalid('Your name')).toBe(true)
    expect(described('Your name')).toContain(sentence)
    expect(invalid('Passcode')).toBe(false)
  })

  it('refused custom points mark the points field', async () => {
    const sentence = 'Fleet points must be a whole number from 90 to 700.'
    await home({ '/lobbies': { status: 400, body: { error: sentence } } })
    await choose('Fleet points', 'Custom')
    await type('Points for each fleet', '5')
    await press('Create game')
    await settle()
    expect(invalid('Points for each fleet')).toBe(true)
    expect(described('Points for each fleet')).toContain(sentence)
    expect(invalid('Your name')).toBe(false)
  })

  it('a refused custom size marks both of its fields', async () => {
    const sentence = "A custom table's width and length must each be from 30 to 80 inches."
    await home({ '/lobbies': { status: 400, body: { error: sentence } } })
    await choose('Play area', 'Custom size')
    await press('Create game')
    await settle()
    for (const label of ['Width (inches)', 'Length (inches)']) {
      expect(invalid(label), label).toBe(true)
      expect(described(label), label).toContain(sentence)
    }
  })

  it('a sentence about no field in particular marks none: the form\'s alert says it', async () => {
    const sentence = 'Too many new games from here; wait a minute and try again.'
    await home({ '/lobbies': { status: 429, body: { error: sentence } } })
    await choose('Fleet points', 'Custom')
    await choose('Play area', 'Custom size')
    await press('Create game')
    await settle()
    expect(screen.getByRole('alert').textContent).toBe(sentence)
    expect(document.querySelectorAll('[aria-invalid="true"]')).toHaveLength(0)
  })

  it('a stale error is cleared by a retry that works', async () => {
    let attempts = 0
    await home({
      '/join': () => (++attempts === 1 ? { status: 404, body: { error: 'There is no game with that passcode.' } } : { status: 200, body: SEAT }),
    })
    await type('Passcode', 'abc234')
    await press('Join game')
    await settle()
    expect(screen.getByRole('alert')).toBeTruthy()
    await press('Join game')
    await settle()
    expect(attempts).toBe(2)
    expect(screen.queryByRole('alert')).toBeNull()
    expect(document.querySelectorAll('[aria-invalid="true"]')).toHaveLength(0)
    expect(get(seat)).toEqual(SEAT)
  })
})

describe('Home: typing a passcode', () => {
  /** What the browser does when a key is typed: the value changes, the caret stands after the new character. */
  async function typedAt(input: HTMLInputElement, value: string, caret: number) {
    input.value = value
    input.setSelectionRange(caret, caret)
    await fireEvent.input(input)
  }

  it('tidying a character typed in the middle keeps the caret where it was', async () => {
    await home()
    await type('Passcode', 'AB234')
    await typedAt(field('Passcode'), 'ABc234', 3)
    expect(field('Passcode').value).toBe('ABC234')
    expect(field('Passcode').selectionStart).toBe(3)
    expect(field('Passcode').selectionEnd).toBe(3)
  })

  it('a blank typed in the middle is taken out and the caret stays before what followed it', async () => {
    await home()
    await typedAt(field('Passcode'), 'AB C234', 3)
    expect(field('Passcode').value).toBe('ABC234')
    expect(field('Passcode').selectionStart).toBe(2)
  })

  it('is cut to the length the server\'s passcodes have', async () => {
    const requests = await home({ '/join': { status: 200, body: SEAT } })
    await type('Passcode', 'abc 234 xyz')
    expect(field('Passcode').value).toBe('ABC234XYZ'.slice(0, OPTIONS.passcode_length))
    await press('Join game')
    await settle()
    expect(requests.at(-1)?.body).toMatchObject({ passcode: 'ABC234' })
  })
})

describe('Home: what is kept and what is never shown', () => {
  it('the seat tokens of recent games are nowhere in the page or the address', async () => {
    const tokens = [0, 1, 2].map((i) => `seat-secret-${i}`)
    tokens.forEach((token, i) => rememberGame({ passcode: `GAME${i}`, token }, 'Ada', i))
    await home(created)
    for (const token of tokens) {
      expect(document.body.innerHTML).not.toContain(token)
      expect(location.href).not.toContain(token)
    }
    await press('Create game')
    await settle()
    expect(document.body.innerHTML).not.toContain(SEAT.token)
    expect(location.href).not.toContain(SEAT.token)
  })

  it('the invite is taken off the address once a seat is taken', async () => {
    history.replaceState(null, '', `/?${INVITE_PARAM}=abc234`)
    await home({ '/join': { status: 200, body: SEAT } })
    await press('Join game')
    await settle()
    expect(get(seat)).toEqual(SEAT)
    expect(location.search).toBe('')
    expect(location.pathname).toBe('/')
  })

  it('a refused join leaves the invite in the address', async () => {
    history.replaceState(null, '', `/?${INVITE_PARAM}=abc234`)
    await home({ '/join': { status: 404, body: { error: 'There is no game with that passcode.' } } })
    await press('Join game')
    await settle()
    expect(location.search).toBe(`?${INVITE_PARAM}=abc234`)
  })

  it('the name used is remembered for the next visit', async () => {
    const first = render(Home)
    installFakeApi(created)
    await settle()
    first.unmount()
    await home(created)
    expect(field('Your name').value).toBe('')
    await type('Your name', '  Ada ')
    await press('Create game')
    await settle()
    expect(localStorage.getItem(PLAYER_NAME_STORAGE_KEY)).toBe('Ada')
    leave()
    render(Home)
    await settle()
    expect((screen.getAllByLabelText('Your name') as HTMLInputElement[]).at(-1)?.value).toBe('Ada')
  })
})

describe('Home: an invite link while this browser holds a seat in another game', () => {
  const OLD = { passcode: 'OLD234', token: 'old-token' }
  const NEW = { passcode: 'XYZ789', token: 'new-token' }

  async function invitedWithSavedSeat(answers: Parameters<typeof installFakeApi>[0] = {}) {
    localStorage.setItem(SEAT_STORAGE_KEY, JSON.stringify(OLD))
    history.replaceState(null, '', `/?${INVITE_PARAM}=${NEW.passcode}`)
    resume()
    return home(answers)
  }

  it('shows the join form filled in, and offers the way back to the saved game', async () => {
    await invitedWithSavedSeat()
    expect(get(seat)).toBeNull()
    expect(field('Passcode').value).toBe(NEW.passcode)
    expect(document.body.textContent).toContain(`You are still in game ${OLD.passcode}.`)
    expect(document.body.innerHTML).not.toContain(OLD.token)
    await press('Return to it')
    expect(get(seat)).toEqual(OLD)
    expect(new URL(FakeSocket.last.url).searchParams.get('token')).toBe(OLD.token)
    expect(location.search).toBe('')
  })

  it('the saved seat is kept until the new game is joined', async () => {
    await invitedWithSavedSeat({ '/join': { status: 200, body: NEW } })
    const savedSeat = () => JSON.parse(localStorage.getItem(SEAT_STORAGE_KEY) ?? 'null')
    expect(savedSeat()).toEqual(OLD)
    await type('Your name', 'Grace')
    await press('Join game')
    await settle()
    expect(get(seat)).toEqual(NEW)
    expect(savedSeat()).toEqual(NEW)
  })

  it('says nothing of the kind when no seat was set aside', async () => {
    history.replaceState(null, '', `/?${INVITE_PARAM}=${NEW.passcode}`)
    resume()
    await home()
    expect(document.body.textContent).not.toContain('You are still in game')
    expect(screen.queryByRole('button', { name: 'Return to it' })).toBeNull()
  })
})
