<!--
  A ship's stack of set command dials, the next to be revealed first.

  Your own (`dials` is the list the server sent): each dial face up to you, named. The opponent's
  (`dials` is null: the server does not send them): `count` dials lying face down, one over the
  other, with nothing of their commands in the page. `incoming` is the dial being set now: it goes
  under the stack, so it is shown last, as "New".
-->
<script lang="ts">
  import { commandLabel } from '../lib/commands'
  import DialDisc from './DialDisc.svelte'

  interface Props {
    /** The stack, top first; null when hidden from the reader. */
    dials: string[] | null
    /** How many dials the stack holds (known also when they are hidden). */
    count: number
    /** The command of the dial being set, to show where it will lie. */
    incoming?: string | null
  }

  let { dials, count, incoming = null }: Props = $props()
  const hidden = $derived(Array.from({ length: dials === null ? count : 0 }, (_, index) => index))
  const empty = $derived((dials === null ? count : dials.length) === 0 && incoming === null)
</script>

{#if empty}
  <p class="none muted">No dials set.</p>
{:else if dials === null}
  <ol class="stack facedown" aria-label="Command dial stack">
    {#each hidden as index (index)}
      <li data-dial="facedown"><DialDisc command={null} /><span class="visually-hidden">Face-down dial</span></li>
    {/each}
  </ol>
{:else}
  <ol class="stack" aria-label="Command dial stack">
    {#each dials as command, index (index)}
      <li data-dial="faceup">
        <DialDisc {command} />
        <span class="place">{index === 0 ? 'Next' : 'Then'}<span class="visually-hidden">: </span></span>
        <span class="name">{commandLabel(command)}</span>
      </li>
    {/each}
    {#if incoming !== null}
      <li class="incoming" data-dial="new">
        <DialDisc command={incoming} lit />
        <span class="place">New<span class="visually-hidden">: </span></span>
        <span class="name">{commandLabel(incoming)}</span>
      </li>
    {/if}
  </ol>
{/if}

<style>
  .stack {
    display: flex;
    flex-wrap: wrap;
    gap: var(--space-2) var(--space-3);
    margin: 0;
    padding: 0;
    list-style: none;
  }

  li {
    display: grid;
    justify-items: center;
    font-size: var(--text-xs);
    line-height: var(--leading-tight);
    text-align: center;
  }

  .place {
    margin-top: var(--space-1);
    color: var(--color-text-muted);
    font-family: var(--font-display);
    letter-spacing: var(--tracking-label);
  }

  .incoming .place {
    color: var(--color-accent);
  }

  /* Dials nobody may read lie one over the other, as a stack does. */
  .facedown {
    gap: 0;
    padding-left: calc(-1 * var(--dial-stack-overlap));
  }

  .facedown li {
    margin-left: var(--dial-stack-overlap);
  }

  .none {
    font-size: var(--text-sm);
  }
</style>
