import { afterEach, describe, expect, it, vi } from 'vitest'

import { API_PATH, TEXT } from '../config'
import { ApiError, api } from './api'

function answer(status: number, body: unknown): Response {
  const text = typeof body === 'string' ? body : JSON.stringify(body)
  return new Response(text, { status, headers: { 'Content-Type': 'application/json' } })
}

function serverAnswers(status: number, body: unknown) {
  const fetchMock = vi.fn(async (_url: string, _init?: RequestInit) => answer(status, body))
  vi.stubGlobal('fetch', fetchMock)
  return fetchMock
}

async function refusal(promise: Promise<unknown>): Promise<ApiError> {
  const error = await promise.then(
    () => null,
    (e: unknown) => e,
  )
  expect(error).toBeInstanceOf(ApiError)
  return error as ApiError
}

afterEach(() => vi.unstubAllGlobals())

describe('api', () => {
  it('options and catalog are read from the server', async () => {
    const fetchMock = serverAnswers(200, { default_ruleset: 'r1' })
    expect(await api.options()).toEqual({ default_ruleset: 'r1' })
    expect(fetchMock.mock.calls[0][0]).toBe(`${API_PATH}/options`)
    await api.catalog()
    expect(fetchMock.mock.calls[1][0]).toBe(`${API_PATH}/catalog`)
  })

  it('createLobby posts the name and settings and returns the seat', async () => {
    const fetchMock = serverAnswers(201, { passcode: 'ABC234', token: 'tok' })
    const settings = { points_limit: 400, play_area: 'standard' }
    expect(await api.createLobby(settings, 'Carter')).toEqual({ passcode: 'ABC234', token: 'tok' })
    const [url, init] = fetchMock.mock.calls[0]
    expect(url).toBe(`${API_PATH}/lobbies`)
    expect(init?.method).toBe('POST')
    expect(JSON.parse(String(init?.body))).toEqual({ name: 'Carter', settings })
  })

  it('every post says it is JSON: the server takes no other kind (a form on another site cannot post)', async () => {
    const fetchMock = serverAnswers(200, { passcode: 'ABC234', token: 'tok' })
    await api.createLobby({ points_limit: 400, play_area: 'standard' }, 'Carter')
    await api.join('ABC234', 'Sam')
    await api.replay('ABC234', 'tok')
    for (const [, init] of fetchMock.mock.calls) {
      expect(init?.method).toBe('POST')
      expect(new Headers(init?.headers).get('Content-Type')).toBe('application/json')
    }
  })

  it('join posts the passcode and name', async () => {
    const fetchMock = serverAnswers(200, { passcode: 'ABC234', token: 'tok' })
    expect(await api.join('abc 234', 'Sam')).toEqual({ passcode: 'ABC234', token: 'tok' })
    const [url, init] = fetchMock.mock.calls[0]
    expect(url).toBe(`${API_PATH}/join`)
    expect(JSON.parse(String(init?.body))).toEqual({ passcode: 'abc 234', name: 'Sam' })
  })

  it.each([
    [429, 'rate_limited', 'too many attempts, wait a minute'],
    [400, 'refused', 'A game needs a name for its host.'],
    [404, 'not_found', 'There is no game with that passcode.'],
    [413, 'too_large', 'That is too much to send.'],
  ] as const)('a %i answer becomes a typed error with the sentence', async (status, kind, sentence) => {
    serverAnswers(status, { error: sentence })
    const error = await refusal(api.join('ABC234', 'Sam'))
    expect(error.kind).toBe(kind)
    expect(error.status).toBe(status)
    expect(error.message).toBe(sentence)
  })

  it('creating a lobby can be rate limited too', async () => {
    serverAnswers(429, { error: 'too many attempts, wait a minute' })
    const error = await refusal(api.createLobby({ points_limit: 400, play_area: 'core' }, 'Carter'))
    expect(error.kind).toBe('rate_limited')
    expect(error.message).toBe('too many attempts, wait a minute')
  })

  it.each([
    [500, 'Internal Server Error'],
    [503, 'The website has not been built.'],
    [502, { detail: 'no error key' }],
    [400, { error: 42 }],
  ])('a %i answer without a sentence is a server error with the page\'s own sentence', async (status, body) => {
    serverAnswers(status, body)
    const error = await refusal(api.options())
    expect(error.kind).toBe(status === 400 ? 'refused' : 'server')
    expect(error.status).toBe(status)
    expect(error.message).toBe(TEXT.badAnswer)
  })

  it('a good status with a body that is not JSON is a server error', async () => {
    serverAnswers(200, '<html>the page</html>')
    const error = await refusal(api.options())
    expect(error.kind).toBe('server')
    expect(error.message).toBe(TEXT.badAnswer)
  })

  it('no answer at all is a network error', async () => {
    vi.stubGlobal('fetch', vi.fn().mockRejectedValue(new TypeError('Failed to fetch')))
    const error = await refusal(api.options())
    expect(error.kind).toBe('network')
    expect(error.status).toBeNull()
    expect(error.message).toBe(TEXT.noAnswer)
  })
})
