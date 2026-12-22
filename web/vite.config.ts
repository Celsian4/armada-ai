import { svelte } from '@sveltejs/vite-plugin-svelte'
import { defineConfig } from 'vite'

import { serverAddress } from './server-address'
import { API_PATH, WS_PATH } from './src/config'

// The build is served by the Python server from armada/web/static (not committed).
// `npm run dev` serves the page itself and passes the API and the live connection on to the Python server.
// Only the dev server needs to know where the Python server is: a build must not fail for want of it.
export default defineConfig(({ command, isPreview }) => {
  const built = { plugins: [svelte()], build: { outDir: '../armada/web/static', emptyOutDir: true } }
  if (command !== 'serve' || isPreview) return built
  const target = serverAddress()
  return {
    ...built,
    server: {
      proxy: {
        [API_PATH]: { target },
        [WS_PATH]: { target, ws: true },
      },
    },
  }
})
