<!--
  The page: the home screen when this browser holds no seat, otherwise the game it is in.

  The page's one <main> landmark is here: a screen has none of its own, and exactly one <h1>.
  When one screen replaces another (home to lobby, a new stage of the game, back home) keyboard
  focus moves to the new screen's <h1>, so every screen gets that from here. Focus is left alone
  when the page first shows (also when a reload comes back into a game by way of "connecting") and
  when the server sends news within the same screen.
-->
<script lang="ts">
  import { tick } from 'svelte'
  import { readable } from 'svelte/store'

  import Game from './Game.svelte'
  import { screenFor } from './lib/screen'
  import { connection } from './lib/session'
  import { focusHeading } from './lib/ui'
  import Home from './screens/Home.svelte'

  const NOTHING = readable(null)
  const lobby = $derived($connection?.lobby ?? NOTHING)
  const ended = $derived($connection?.ended ?? NOTHING)
  /** The screen on show, by name: the same rule as Game.svelte uses to choose it. */
  const shown = $derived($connection ? screenFor($lobby, $ended) : 'home')

  let main = $state<HTMLElement>()
  let before: string | null = null // the screen shown last; null until the page has shown one
  let loading = true // the page has shown nothing yet but, perhaps, "connecting"

  $effect(() => {
    const now = shown
    const move = before !== null && before !== now && !loading
    before = now
    if (now !== 'connecting') loading = false
    if (move) void tick().then(() => focusHeading(main)) // once the new screen is drawn
  })
</script>

<main bind:this={main}>
  {#if $connection}
    <!-- A new connection (another game) starts every screen afresh. -->
    {#key $connection}
      <Game connection={$connection} />
    {/key}
  {:else}
    <Home />
  {/if}
</main>
