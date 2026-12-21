<!--
  Shown between taking a seat and the server's first message about the game: which game, how the
  connection stands, and why it waits when the server has refused this address for too many
  passcode attempts (the connection tries again by itself).
-->
<script lang="ts">
  import type { Connection } from '../lib/connection'
  import { leave, seat } from '../lib/session'
  import { Button, ConnectionStatus, Panel } from '../lib/ui'

  let { connection }: { connection: Connection } = $props()
  const { lastError, status } = $derived(connection)
</script>

<div class="connecting">
  <Panel>
    <div class="rows">
      {#if $seat}
        <p class="meta"><span class="label">Game</span> <span class="number">{$seat.passcode}</span></p>
      {/if}
      <h1>Connecting to the game</h1>
      <ConnectionStatus {status} />
      {#if $lastError}<p class="refusal" role="alert">{$lastError}</p>{/if}
      <div><Button variant="quiet" onclick={leave}>Leave game</Button></div>
    </div>
  </Panel>
</div>

<style>
  .connecting {
    max-width: var(--content-width-narrow);
    margin: 0 auto;
    padding: var(--space-6) var(--space-4);
  }

  .rows {
    display: grid;
    gap: var(--space-3);
  }

  .refusal {
    color: var(--color-alert);
  }
</style>
