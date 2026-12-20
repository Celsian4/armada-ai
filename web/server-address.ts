/**
 * Where the Python server (`python -m armada.web`) listens, for the dev proxy.
 *
 * The address is not written here: the default is read from the server's own settings file
 * (armada/web/web.toml), and the environment variable ARMADA_WEB_SERVER (a full address such as
 * http://127.0.0.1:9000) replaces it, for a server started with `--port` or another config.
 */
import { readFileSync } from 'node:fs'
import { fileURLToPath } from 'node:url'

export const SERVER_ENV = 'ARMADA_WEB_SERVER'
const SERVER_SETTINGS = fileURLToPath(new URL('../armada/web/web.toml', import.meta.url))

function setting(text: string, key: string): string {
  const found = new RegExp(`^${key}\\s*=\\s*"?([^"#\\s]+)"?`, 'm').exec(text)
  if (!found) throw new Error(`${SERVER_SETTINGS} has no ${key}; set ${SERVER_ENV} to the server's address`)
  return found[1]
}

export function serverAddress(env: Record<string, string | undefined> = process.env): string {
  const fromEnv = env[SERVER_ENV]
  if (fromEnv) return fromEnv
  const text = readFileSync(SERVER_SETTINGS, 'utf8')
  return `http://${setting(text, 'host')}:${setting(text, 'port')}`
}
