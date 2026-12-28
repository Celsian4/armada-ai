<!--
  What an activated squadron does next (`squadron_action`): move, attack, or stop. What it still may do is what the
  engine offers. A line says how much that is, since it is not the same in the Squadron phase as by a ship's command,
  and another names the enemy squadrons it is engaged with. "Done" where it has moved or attacked in this activation
  (the battle log says so), "Do nothing" where it has not.
-->
<script lang="ts">
  import { TEXT } from '../config'
  import { type DecisionProps, optionTarget } from '../lib/decisions'
  import { Button } from '../lib/ui'
  import { decisionTitle, optionLabels, shipTitle } from '../lib/wording'

  let { view, decision, who, busy, answer, highlight }: DecisionProps = $props()

  const wording = $derived({ scene: view.scene, who })
  const about = (key: string) => decision.context.find(([name]) => name === key)?.[1]
  const squadron = $derived(view.scene.squadrons.find((one) => one.uid === about('squadron')) ?? null)

  /** Whether it has moved or attacked since it was activated. */
  const acted = $derived.by(() => {
    const log = view.log ?? []
    const activations = log.filter((line) => line.kind === 'squadron_activated' && line.squadron === squadron?.uid)
    const last = activations.at(-1)
    return last !== undefined && log.slice(log.lastIndexOf(last) + 1).some(
      (line) =>
        (line.kind === 'squadron_moved' && line.squadron === squadron?.uid) ||
        (line.kind === 'attack_declared' && line.attacker === squadron?.uid),
    )
  })

  const labels = $derived(optionLabels(decision, wording))
  const options = $derived(
    (decision.options ?? []).map((option, place) => ({
      option,
      label: option.kind === 'done' && acted ? 'Done' : labels[place],
      target: optionTarget(decision, option, view.scene),
    })),
  )
</script>

<div class="action">
  <h2>{decisionTitle(decision, wording)}</h2>
  <p class="small muted">{about('by_command') === true ? TEXT.actsByCommand : TEXT.actsInPhase}</p>
  {#if squadron?.engaged.length}
    <p class="small" data-engaged>
      It is engaged with {squadron.engaged.map((uid) => shipTitle(view.scene, uid)).join(', ')}.
    </p>
  {/if}
  <div class="choices">
    {#each options as { option, label, target } (option.index)}
      <Button
        size="small"
        variant={option.kind === 'done' ? 'quiet' : 'secondary'}
        disabled={busy}
        data-option={option.index}
        onclick={() => answer(option.index)}
        onpointerenter={() => target && highlight(target)}
        onpointerleave={() => target && highlight(null)}
        onfocus={() => target && highlight(target)}
        onblur={() => target && highlight(null)}
      >
        {label}
      </Button>
    {/each}
  </div>
</div>

<style>
  .action {
    display: grid;
    gap: var(--space-3);
  }

  h2 {
    font-size: var(--text-md);
  }

  .small {
    font-size: var(--text-sm);
  }

  .choices {
    display: flex;
    flex-wrap: wrap;
    gap: var(--space-2);
  }

  .choices :global(.button) {
    min-width: var(--cell-min);
  }

  @media (pointer: coarse) {
    .choices :global(.button.small) {
      --height: var(--control-height);
    }
  }
</style>
