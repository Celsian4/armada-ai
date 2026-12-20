// @vitest-environment node
import { describe, expect, it, vi } from 'vitest'

import config from '../vite.config'

const NO_SERVER = 'the address of the Python server is not known'
vi.mock('../server-address', () => ({
  serverAddress: () => {
    throw new Error(NO_SERVER)
  },
}))

const settingsFor = (command: 'build' | 'serve', isPreview = false) => {
  if (typeof config !== 'function') throw new Error('vite.config.ts no longer exports a function')
  return config({ command, mode: 'test', isPreview })
}

describe('vite.config', () => {
  it('a build does not ask where the Python server is', async () => {
    const built = await settingsFor('build')
    expect(built.build?.outDir).toContain('armada/web/static')
    expect(built.server).toBeUndefined()
    await settingsFor('serve', true) // `vite preview` serves a build: no proxy either
  })

  it('the dev server does, for its proxy', () => {
    expect(() => settingsFor('serve')).toThrow(NO_SERVER)
  })
})
