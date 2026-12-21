<!--
  "Activate a ship": the engine's options are ships (and sometimes a pass). Every ship that can
  activate has its button; the one chosen in the tabs or on the table has the main one. Anything
  that is not a ship (a pass) is offered as the engine words it. Which ships can activate is
  exactly what the options say.
-->
<script lang="ts">
  import type { DecisionProps } from '../lib/decisions'
  import { Button } from '../lib/ui'
  import { decisionTitle, optionLabel, optionShip, shipTitle } from '../lib/wording'

  let { view, decision, who, busy, selected, answer }: DecisionProps = $props()

  const wording = $derived({ scene: view.scene, who })
  const options = $derived(decision.options ?? [])
  const ships = $derived(
    options.flatMap((option) => {
      const uid = optionShip(option)
      return uid !== null && view.scene.ships.some((ship) => ship.uid === uid) ? [{ option, uid }] : []
    }),
  )
  const others = $derived(options.filter((option) => !ships.some((ship) => ship.option === option)))
</script>

<div class="activate">
  <h2>{decisionTitle(decision, wording)}</h2>
  {#if ships.length && !ships.some((ship) => ship.uid === selected)}
    <p class="small muted">Choose one of your ships that can activate.</p>
  {/if}
  <div class="ships">
    {#each ships as ship (ship.uid)}
      <Button
        variant={ship.uid === selected ? 'primary' : 'secondary'}
        size={ship.uid === selected ? 'normal' : 'small'}
        disabled={busy}
        onclick={() => answer(ship.option.index)}
      >
        Activate {shipTitle(view.scene, ship.uid)}
      </Button>
    {/each}
    {#each others as option (option.index)}
      <Button size="small" disabled={busy} onclick={() => answer(option.index)}>{optionLabel(decision, option, wording)}</Button>
    {/each}
  </div>
</div>

<style>
  .activate {
    display: grid;
    gap: var(--space-3);
  }

  h2 {
    font-size: var(--text-md);
  }

  .small {
    font-size: var(--text-sm);
  }

  .ships {
    align-items: center;
    display: flex;
    flex-wrap: wrap;
    gap: var(--space-2);
  }
</style>
