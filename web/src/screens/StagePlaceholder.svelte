<!--
  Stands in for a screen that is not built yet: says which stage the game is in and how the
  connection is. Delete this file when the last screen that uses it has been built.
-->
<script lang="ts">
  import type { Connection } from '../lib/connection'
  import { leave } from '../lib/session'
  import { Button, ConnectionStatus, Panel } from '../lib/ui'

  interface Props {
    connection: Connection
    /** The screen's name, as the player would call it. */
    name: string
    /** What the server said, when the screen is about a sentence of the server's. */
    message?: string | null
  }

  let { connection, name, message = null }: Props = $props()
  const { lobby, lastError, status } = $derived(connection)
</script>

<main class="placeholder">
  <Panel title="Stage">
    <div class="rows">
      <h1>{name}</h1>
      {#if message}<p>{message}</p>{/if}
      {#if $lobby}<p class="muted">Game <span class="number">{$lobby.passcode}</span></p>{/if}
      <ConnectionStatus {status} />
      {#if $lastError}<p class="error" role="alert">{$lastError}</p>{/if}
      <p class="muted">This screen is still being built.</p>
      <div><Button onclick={leave}>Leave game</Button></div>
    </div>
  </Panel>
</main>

<style>
  .placeholder {
    max-width: var(--content-width-narrow);
    margin: 0 auto;
    padding: var(--space-6) var(--space-4);
  }

  .rows {
    display: grid;
    gap: var(--space-3);
  }

  .error {
    color: var(--color-alert);
  }
</style>
