<!--
  Which squadron next: one to activate (`activate_squadron`, `command_squadron`), or one to put down beside the ship
  that moved onto it (`overlapped_squadron`). The sibling of ActivateShip: a button per squadron offered, the one
  chosen in the squadrons' list or on the table as the main one, and whatever else the engine offers (no more)
  after them. A button points at its squadron on the table while the pointer is on it or it has focus.
-->
<script lang="ts">
  import type { DecisionProps } from '../lib/decisions'
  import { Button } from '../lib/ui'
  import { decisionTitle, optionLabels, shipTitle } from '../lib/wording'

  let { view, decision, who, busy, selected, answer, highlight }: DecisionProps = $props()

  const wording = $derived({ scene: view.scene, who })
  const labels = $derived(optionLabels(decision, wording))
  const options = $derived((decision.options ?? []).map((option, place) => ({ option, label: labels[place] })))
  const verb = $derived(decision.kind === 'overlapped_squadron' ? 'Place' : 'Activate')
  const squadrons = $derived(
    options.flatMap(({ option }) => (option.kind === 'squadron' ? [{ option, uid: option.squadron }] : [])),
  )
  const others = $derived(options.filter(({ option }) => option.kind !== 'squadron'))
  const point = (uid: number | null) => highlight(uid === null ? null : { squadron: uid })
</script>

<div class="pick">
  <h2>{decisionTitle(decision, wording)}</h2>
  <div class="choices">
    {#each squadrons as { option, uid } (option.index)}
      <Button
        variant={uid === selected ? 'primary' : 'secondary'}
        size="small"
        disabled={busy}
        data-option={option.index}
        onclick={() => answer(option.index)}
        onpointerenter={() => point(uid)}
        onpointerleave={() => point(null)}
        onfocus={() => point(uid)}
        onblur={() => point(null)}
      >
        {verb} {shipTitle(view.scene, uid)}
      </Button>
    {/each}
    {#each others as { option, label } (option.index)}
      <Button
        size="small"
        variant="quiet"
        disabled={busy}
        data-option={option.index}
        onclick={() => answer(option.index)}
      >
        {label}
      </Button>
    {/each}
  </div>
</div>

<style>
  .pick {
    display: grid;
    gap: var(--space-3);
  }

  h2 {
    font-size: var(--text-md);
  }

  .choices {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: var(--space-2);
  }

  /* A finger needs more of a button than a mouse does. */
  @media (pointer: coarse) {
    .choices :global(.button.small) {
      --height: var(--control-height);
    }
  }
</style>
