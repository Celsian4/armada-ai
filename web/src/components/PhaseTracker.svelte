<!--
  Where the round is: the phases of a round in order, the one the server names marked. The list is
  the game's own (`scene.rules.phases`: the ruleset decides which phases a round has); the page
  only words the server's identifiers. A phase that is not in the list (the page has no list yet,
  or a newer server names another) is shown by its own name, as the current one.
-->
<script lang="ts">
  import { plain, sentence } from '../lib/wording'

  interface Props {
    /** The round's phases in order, as the server names them (`scene.rules.phases`). */
    phases: readonly string[]
    /** `scene.phase`, as the server names it. */
    phase: string
    /** The game is over: no phase is current. */
    over?: boolean
  }

  let { phases, phase, over = false }: Props = $props()

  const known = $derived(phases.includes(phase))
  /** The phase to mark; none once the game is over. */
  const now = $derived(over ? null : phase)
</script>

<ol class="phases" aria-label="Phases of the round">
  {#each phases as one, index (one)}
    <li class={{ current: one === now }} aria-current={one === now ? 'step' : undefined} data-phase={one}>
      <span class="chamfer"><span class="number">{index + 1}</span> {sentence(plain(one))}</span>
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
