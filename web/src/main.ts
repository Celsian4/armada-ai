// Fonts are served by the site itself (no outside font service): only the weights the theme uses.
import '@fontsource/chakra-petch/500.css'
import '@fontsource/chakra-petch/700.css'
import '@fontsource/barlow/400.css'
import '@fontsource/barlow/600.css'
import './theme.css'
import './base.css'

import { mount } from 'svelte'

import App from './App.svelte'
import { resume } from './lib/session'

const target = document.getElementById('app')
if (!target) throw new Error('index.html has no #app element')

resume() // rejoin the game this browser was in, if any
mount(App, { target })
