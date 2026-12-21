<!--
  A decision's options as buttons, each with the engine's label as the page words it
  (lib/wording.ts), answering with the option's `index`. Used by `DecisionPanel` for any decision
  and by controls that still offer the plain list beside their own.
-->
<script lang="ts">
  import type { DecisionProps } from '../lib/decisions'
  import { Button } from '../lib/ui'
  import { optionLabel } from '../lib/wording'

  type Props = Pick<DecisionProps, 'view' | 'decision' | 'who' | 'busy' | 'answer'>
  let { view, decision, who, busy, answer }: Props = $props()

  const wording = $derived({ scene: view.scene, who })
  const options = $derived(decision.options ?? [])
</script>

<div class="options">
  {#each options as option (option.index)}
    <Button size="small" disabled={busy} onclick={() => answer(option.index)}>{optionLabel(decision, option, wording)}</Button>
  {/each}
</div>

<style>
  .options {
    display: flex;
    flex-wrap: wrap;
    gap: var(--space-2);
  }

  /* Each option is as wide as its words need, but a short one is still easy to hit. */
  .options :global(.button) {
    flex: 1 1 auto;
    min-width: var(--cell-min);
  }

  .options :global(.face) {
    padding-block: var(--space-1);
    text-align: left;
    white-space: normal;
  }
</style>
