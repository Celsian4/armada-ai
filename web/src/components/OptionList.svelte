<!--
  A decision's options as buttons, each worded from what the option is about (lib/wording.ts),
  answering with the option's `index`. Two options that would read alike are told apart by their
  place. Used by `DecisionPanel` for any decision and by controls that still offer the plain list
  beside their own.

  An option that refers to a ship or a hull zone (lib/decisions.ts `optionTarget`) points at it
  through `highlight` while the pointer is on its button or the button has focus, so the screen can
  show on the table what the words name.
-->
<script lang="ts">
  import { type DecisionProps, optionTarget } from '../lib/decisions'
  import { Button } from '../lib/ui'
  import { optionLabels } from '../lib/wording'

  type Props = Pick<DecisionProps, 'view' | 'decision' | 'who' | 'busy' | 'answer'> & Partial<Pick<DecisionProps, 'highlight'>>
  let { view, decision, who, busy, answer, highlight }: Props = $props()

  const wording = $derived({ scene: view.scene, who })
  const labels = $derived(optionLabels(decision, wording))
  const options = $derived((decision.options ?? []).map((option, place) => ({ option, label: labels[place], target: optionTarget(decision, option, view.scene) })))
</script>

<div class="options">
  {#each options as { option, label, target } (option.index)}
    <Button
      size="small"
      disabled={busy}
      data-option={option.index}
      onclick={() => answer(option.index)}
      onpointerenter={() => target && highlight?.(target)}
      onpointerleave={() => target && highlight?.(null)}
      onfocus={() => target && highlight?.(target)}
      onblur={() => target && highlight?.(null)}
    >
      {label}
    </Button>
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
