/** Stand-ins for the server in tests: the browser's WebSocket (records what is sent and lets a test play the
 * server) and the HTTP API. */
import { tick } from 'svelte'
import { vi } from 'vitest'

import { API_PATH } from '../config'
import type { Catalog, FleetRules, Options, ServerMessage } from '../lib/types'

export class FakeSocket {
  static instances: FakeSocket[] = []
  static get last(): FakeSocket {
    const socket = FakeSocket.instances.at(-1)
    if (!socket) throw new Error('no socket was opened')
    return socket
  }

  sent: string[] = []
  closedByPage = false
  onopen: (() => void) | null = null
  onmessage: ((event: { data: string }) => void) | null = null
  onclose: ((event: { code: number }) => void) | null = null
  onerror: (() => void) | null = null

  constructor(readonly url: string) {
    FakeSocket.instances.push(this)
  }

  send(data: string): void {
    this.sent.push(data)
  }

  close(): void {
    this.closedByPage = true
  }

  // ---- the server's side ----
  open(): void {
    this.onopen?.()
  }

  receive(message: ServerMessage | string): void {
    this.onmessage?.({ data: typeof message === 'string' ? message : JSON.stringify(message) })
  }

  drop(code = 1006): void {
    this.onclose?.({ code })
  }
}

/** Use FakeSocket as the page's WebSocket, with fake timers and an empty localStorage. */
export function installFakeSocket(): void {
  FakeSocket.instances = []
  localStorage.clear()
  vi.useFakeTimers()
  vi.stubGlobal('WebSocket', FakeSocket)
}

export function removeFakeSocket(): void {
  vi.unstubAllGlobals()
  vi.useRealTimers()
  localStorage.clear()
}

// ---- the HTTP API, played by a test ----

/**
 * What a test's server offers for a new game: small and unlike the real settings, so nothing can pass by a
 * literal. No default is the first of its list, no label is its identifier with a capital, a side's name is
 * not its id, and the two rulesets have different sides. (The real server's answer is `fixtures/options`.)
 */
export const OPTIONS: Options = {
  rulesets: [
    { id: 'rules-a', title: 'Rules A' },
    { id: 'rules-b', title: 'Rules B' },
  ],
  default_ruleset: 'rules-b',
  factions: {
    'rules-a': [
      { id: 'side-n', name: 'Northern Fleet' },
      { id: 'side-s', name: 'Southern Fleet' },
    ],
    'rules-b': [
      { id: 'side-e', name: 'Eastern Fleet' },
      { id: 'side-w', name: 'Western Fleet' },
    ],
  },
  features: {
    'rules-a': [{ name: 'fog', title: 'Fog of war', description: 'Ships far away are hidden.', default: false }],
    'rules-b': [
      { name: 'echoes', title: 'Echo dice', description: 'A blank die is rolled again once.', default: true },
      { name: 'tides', title: 'Solar tides', description: 'Speed changes by one each round.', default: false },
    ],
  },
  defaults: { points: 300, play_area: 'wide', bot: 'cadet', bot_style: 'bold' },
  points: { presets: [150, 300], min: 90, max: 700 },
  play_areas: {
    presets: [
      { name: 'small', label: 'Kitchen table', width_in: 36, length_in: 36 },
      { name: 'wide', label: 'Club table', width_in: 72, length_in: 36 },
    ],
    custom: { min_in: 30, max_in: 80 },
  },
  bots: [
    { name: 'drifter', label: 'Wanderer', styles: [] },
    {
      name: 'cadet',
      label: 'Trainee',
      styles: [
        { name: 'cadet@careful', style: 'careful', label: 'Careful' },
        { name: 'cadet@bold', style: 'bold', label: 'Bold' },
        { name: 'cadet@reckless', style: 'reckless', label: 'Reckless' },
      ],
    },
  ],
  // every bot the server has, offered or not
  bot_labels: { drifter: 'Wanderer', cadet: 'Trainee', relic: 'Old hand' },
  move_timer: { presets: [45, 90], min: 20, max: 600, default: 0, warn: 10 },
  name_max_chars: 12,
  ship_name_max_chars: 16,
  passcode_length: 6,
  passcode_alphabet: 'ABCDEFGHJKMNPQRSTUVWXYZ23456789',
}

const FLEET_RULES: FleetRules = {
  one_faction: true,
  factions: ['Galactic Empire', 'Rebel Alliance'],
  max_flotillas: 0,
  squadron_share: [1, 3],
  points_per_ace: 100,
  unique_squadrons: true,
}

export const CATALOG: Catalog = {
  cards: [],
  fleet_rules: { 'rules-a': FLEET_RULES, 'rules-b': FLEET_RULES },
  damage_cards: {},
}

export interface ApiAnswer {
  status: number
  body: unknown
}

/** What the page asked the test's server: the path under the API and the JSON it sent (null for a GET). */
export interface ApiRequest {
  path: string
  body: unknown
}

/**
 * Use a stand-in for the server's HTTP API. `answers` maps a path under the API (`/lobbies`) to
 * its answer; `/options` and `/catalog` answer with `OPTIONS` and `CATALOG` unless given.
 * Returns the requests made so far, in order.
 */
export function installFakeApi(answers: Record<string, ApiAnswer | ((body: unknown) => ApiAnswer)> = {}): ApiRequest[] {
  const all: Record<string, ApiAnswer | ((body: unknown) => ApiAnswer)> = {
    '/options': { status: 200, body: OPTIONS },
    '/catalog': { status: 200, body: CATALOG },
    ...answers,
  }
  const requests: ApiRequest[] = []
  vi.stubGlobal(
    'fetch',
    vi.fn(async (url: string, init?: RequestInit) => {
      const path = url.slice(API_PATH.length)
      const body: unknown = typeof init?.body === 'string' ? JSON.parse(init.body) : null
      requests.push({ path, body })
      const found = all[path] ?? { status: 404, body: { error: 'There is nothing at this address.' } }
      const { status, body: answer } = typeof found === 'function' ? found(body) : found
      return new Response(JSON.stringify(answer), { status, headers: { 'Content-Type': 'application/json' } })
    }),
  )
  return requests
}

/** Let answers that are already on their way (promises, a rendered update) arrive. */
export async function settle(): Promise<void> {
  await vi.advanceTimersByTimeAsync(0)
  await tick()
}
