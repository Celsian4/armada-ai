<!--
  Where the round is: the phases of a round in order (config.ts), the one the server names marked.
  A phase the page does not know (a newer server's) is shown by its own name, as the current one.
-->
<script lang="ts">
  import { GAME_PHASES } from '../config'
  import { plain, sentence } from '../lib/wording'

  interface Props {
    /** `scene.phase`, as the server names it. */
    phase: string
    /** The game is over: no phase is current. */
    over?: boolean
  }

  let { phase, over = false }: Props = $props()
  const known = $derived(GAME_PHASES.some((one) => one.id === phase))
  /** The phase to mark; none once the game is over. */
  const now = $derived(over ? null : phase)
</script>

<ol class="phases" aria-label="Phases of the round">
  {#each GAME_PHASES as one, index (one.id)}
    <li class={{ current: one.id === now }} aria-current={one.id === now ? 'step' : undefined}>
      <span class="chamfer"><span class="number">{index + 1}</span> {one.label}</span>
    </li>
  {/each}
  {#if over}
    <li class="current" aria-current="step"><span class="chamfer">Game over</span></li>
  {:else if !known && phase}
    <li class="current" aria-current="step"><span class="chamfer">{sentence(plain(phase))}</span></li>
  {/if}
</ol>

<style>
  .phases {
    display: flex;
    flex-wrap: wrap;
    gap: var(--space-1);
    margin: 0;
    padding: 0;
    list-style: none;
  }

  li span.chamfer {
    --chamfer: var(--chamfer-size-small);
    display: inline-flex;
    align-items: center;
    gap: var(--space-1);
    min-height: var(--control-height-small);
    padding: 0 var(--space-3);
    background: var(--color-panel);
    color: var(--color-text-muted);
    font-family: var(--font-display);
    font-size: var(--text-sm);
    letter-spacing: var(--tracking-label);
    white-space: nowrap;
  }

  /* The current phase: filled, heavier, and said to a screen reader (`aria-current`). */
  .current span.chamfer {
    background: var(--color-accent);
    color: var(--color-on-accent);
    font-weight: var(--weight-display-strong);
  }
</style>
