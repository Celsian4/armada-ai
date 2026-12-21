<!--
  "Activate a ship": the engine's options are ships (and sometimes a pass). Every ship option has
  its button (one per option, by the option's index: two options never share one); the one for the
  ship chosen in the tabs or on the table is the main one. Anything that is not a ship (a pass) is
  offered as the engine words it. Which ships can activate is exactly what the options say: the
  ship is the option's own field, never read out of its label. A button points at its ship on the
  table while the pointer is on it or it has focus.
-->
<script lang="ts">
  import type { DecisionProps } from '../lib/decisions'
  import { Button } from '../lib/ui'
  import { decisionTitle, optionLabel, shipTitle } from '../lib/wording'

  let { view, decision, who, busy, selected, answer, highlight }: DecisionProps = $props()

  const wording = $derived({ scene: view.scene, who })
  const options = $derived(decision.options ?? [])
  const ships = $derived(
    options.flatMap((option) =>
      option.kind === 'ship' && view.scene.ships.some((ship) => ship.uid === option.ship) ? [{ option, uid: option.ship }] : [],
    ),
  )
  /** Two options for one ship (should the engine ever offer them) are told apart by their place among them. */
  const placeOf = (ship: (typeof ships)[number]) => {
    const same = ships.filter((other) => other.uid === ship.uid)
    return same.length > 1 ? ` (option ${same.indexOf(ship) + 1})` : ''
  }
  const others = $derived(options.filter((option) => !ships.some((ship) => ship.option === option)))
  const point = (uid: number | null) => highlight(uid === null ? null : { ship: uid, zone: null })
</script>

<div class="activate">
  <h2>{decisionTitle(decision, wording)}</h2>
  {#if ships.length && !ships.some((ship) => ship.uid === selected)}
    <p class="small muted">Choose one of your ships that can activate.</p>
  {/if}
  <div class="ships">
    {#each ships as ship (ship.option.index)}
      <Button
        variant={ship.uid === selected ? 'primary' : 'secondary'}
        size={ship.uid === selected ? 'normal' : 'small'}
        disabled={busy}
        data-option={ship.option.index}
        onclick={() => answer(ship.option.index)}
        onpointerenter={() => point(ship.uid)}
        onpointerleave={() => point(null)}
        onfocus={() => point(ship.uid)}
        onblur={() => point(null)}
      >
        Activate {shipTitle(view.scene, ship.uid)}{placeOf(ship)}
      </Button>
    {/each}
    {#each others as option (option.index)}
      <Button size="small" disabled={busy} data-option={option.index} onclick={() => answer(option.index)}>{optionLabel(decision, option, wording)}</Button>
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
