import { svelte } from '@sveltejs/vite-plugin-svelte'
import { defineConfig } from 'vite'

import { serverAddress } from './server-address'
import { API_PATH, WS_PATH } from './src/config'

// The build is served by the Python server from armada/web/static (not committed).
// `npm run dev` serves the page itself and passes the API and the live connection on to the Python server.
export default defineConfig(() => {
  const target = serverAddress()
  return {
    plugins: [svelte()],
    build: { outDir: '../armada/web/static', emptyOutDir: true },
    server: {
      proxy: {
        [API_PATH]: { target },
        [WS_PATH]: { target, ws: true },
      },
    },
  }
})
