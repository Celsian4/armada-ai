/** A stand-in for the browser's WebSocket in tests: records what is sent and lets a test play the server. */
import { vi } from 'vitest'

import type { ServerMessage } from './types'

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
