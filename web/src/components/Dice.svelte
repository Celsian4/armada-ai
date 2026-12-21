<!--
  A set of dice, as the catalog gives it: how many of each colour, in the order of `colors`.
  Each colour is a group of pips with its count and colour in words beside it ("3 red"), so the
  colour is never the only cue. No dice at all reads "None".
-->
<script lang="ts">
  import DiePip from './DiePip.svelte'

  interface Props {
    counts: number[]
    /** The colour name of each count (the catalog's `dice_colors`). */
    colors: string[]
  }

  let { counts, colors }: Props = $props()

  const groups = $derived(
    counts.map((count, index) => ({ count, color: colors[index] ?? '' })).filter((group) => group.count > 0),
  )
</script>

<span class="dice">
  {#each groups as group, index (index)}
    <span class="group" data-die={group.color}>
      <span class="pips" aria-hidden="true">
        {#each { length: group.count } as _}<DiePip color={group.color} />{/each}
      </span>
      <span class="words number">{group.count} {group.color}</span>
    </span>
  {:else}
    <span class="muted">None</span>
  {/each}
</span>

<style>
  .dice {
    display: inline-flex;
    flex-direction: column;
    align-items: flex-start;
    gap: var(--space-1);
    font-size: var(--text-sm);
    line-height: var(--leading-tight);
  }

  .group {
    display: inline-flex;
    flex-wrap: wrap;
    align-items: center;
    gap: var(--space-1);
  }

  .pips {
    display: inline-flex;
    gap: calc(var(--space-1) / 2);
  }

  .words {
    white-space: nowrap;
  }
</style>
