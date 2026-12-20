import { fireEvent, render, screen, within } from '@testing-library/svelte'
import { get } from 'svelte/store'
import { afterEach, beforeEach, describe, expect, it } from 'vitest'

import { INVITE_PARAM, RECENT_GAMES_MAX, RECENT_GAMES_STORAGE_KEY, WS_CLOSE } from '../config'
import { options as realOptions } from '../lib/fixtures'
import { presetLabel } from '../lib/format'
import { rememberGame } from '../lib/recent'
import { leave, seat } from '../lib/session'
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
      },
    })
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
      settings: { ruleset: OPTIONS.default_ruleset, points_limit: 250, play_area: [48, 40.5] },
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
