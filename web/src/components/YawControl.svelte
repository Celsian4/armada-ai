<!--
  The yaw control, for an `add_yaw` decision (a navigate command used as a token or dial): which
  joint of the maneuver tool may turn one click further this move, or none. One button per joint
  the engine offers, in the order of the tool; the maneuver tool that follows then allows that
  joint the extra click. Anything else the engine offers is a button in its own words.
-->
<script lang="ts">
  import type { DecisionProps } from '../lib/decisions'
  import { Button } from '../lib/ui'
  import { decisionTitle, optionLabels, sentence, shipOf } from '../lib/wording'

  let { view, decision, who, busy, answer }: DecisionProps = $props()

  const wording = $derived({ scene: view.scene, who })
  const ship = $derived(view.scene.ships.find((one) => one.uid === decision.ship) ?? null)
  const labels = $derived(optionLabels(decision, wording))
  const options = $derived(
    (decision.options ?? []).map((option, place) => ({
      option,
      label: option.kind === 'joint' ? `One more click at joint ${option.joint + 1}` : option.kind === 'none' ? 'No extra click' : labels[place],
      joint: option.kind === 'joint',
    })),
  )
</script>

<div class="yaw">
  <h2>{decision.kind === 'add_yaw' ? 'Add a click of yaw' : decisionTitle(decision, wording)}</h2>
  <p class="small muted">
    The navigate command lets one joint of the maneuver tool turn one click further this move{#if ship}{' '}for {shipOf(wording, ship.uid)} (speed {ship.speed}){/if}.
  </p>
  <div class="options">
    {#each options as { option, label, joint } (option.index)}
      <Button
        variant={joint ? 'secondary' : 'quiet'}
        size="small"
        disabled={busy}
        data-option={option.index}
        onclick={() => !busy && answer(option.index)}
      >
        {sentence(label)}
      </Button>
    {/each}
  </div>
</div>

<style>
  .yaw {
    display: grid;
    gap: var(--space-3);
  }

  h2 {
    font-size: var(--text-md);
  }

  .small {
    font-size: var(--text-sm);
  }

  .options {
    display: flex;
    flex-wrap: wrap;
    gap: var(--space-2);
  }
</style>
