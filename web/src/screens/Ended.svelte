<!--
  A game that is over without a result: it was ended by an update to the game (its saved game no
  longer fits the rules), or the host removed this player.

  The server's own sentence says which (`connection.ended`). After an update the lobby is still
  there, at stage `ended_by_update`, and both players can start a rematch from it: back to fleet
  building with the same settings, seats and fleets. A removed player has no seat any more: they
  get a plain sentence and a way out, nothing else.
-->
<script lang="ts">
  import { TEXT } from '../config'
  import type { Connection } from '../lib/connection'
  import { sender } from '../lib/sender.svelte'
  import { leave } from '../lib/session'
  import { Button, ConnectionStatus, Panel } from '../lib/ui'

  let { connection }: { connection: Connection } = $props()
  const { lobby, ended, lastError, status } = $derived(connection)

  /** The lobby is still there to start again from: the game was ended by an update, not this player removed. */
  const canRematch = $derived($lobby?.stage === 'ended_by_update')
  const outbox = sender(() => connection)
  const connected = $derived($status === 'open')
</script>

<div class="ended">
  <Panel tone="alert">
    <div class="rows">
      <p class="meta">
        <span class="label">Game</span> <span class="number">{$lobby?.passcode ?? ''}</span>
      </p>
      <h1>{canRematch ? 'Game ended' : 'Removed from the game'}</h1>
      {#if $ended}<p class="sentence">{$ended}</p>{/if}
      {#if $lastError}<p class="refusal" role="alert">{$lastError}</p>{/if}
      {#if outbox.notSent}<p class="refusal" role="alert">{TEXT.notSent}</p>{/if}
      <div class="buttons">
        {#if canRematch}
          <Button variant="primary" disabled={!connected || outbox.pending} onclick={() => outbox.send({ type: 'rematch' })}>
            Rematch
          </Button>
        {/if}
        <Button variant={canRematch ? 'quiet' : 'primary'} onclick={leave}>Leave game</Button>
      </div>
      {#if canRematch}
        <p class="muted small">{TEXT.rematch}</p>
        <ConnectionStatus {status} />
      {/if}
    </div>
  </Panel>
</div>

<style>
  .ended {
    max-width: var(--content-width-narrow);
    margin: 0 auto;
    padding: var(--space-6) var(--space-4);
  }

  .rows {
    display: grid;
    gap: var(--space-3);
  }

  .sentence {
    font-size: var(--text-lg);
  }

  .buttons {
    display: flex;
    flex-wrap: wrap;
    gap: var(--space-3);
  }

  .small {
    font-size: var(--text-sm);
  }

  .refusal {
    color: var(--color-alert);
  }
</style>
