<!--
  Any decision of the engine, playable as it is: what it asks, what it is about, and every option
  as a button. The decisions that have no control of their own are shown with this (lib/decisions.ts),
  so a decision the engine gains tomorrow can be answered the day it appears.
-->
<script lang="ts">
  import type { DecisionProps } from '../lib/decisions'
  import { decisionContext, decisionTitle } from '../lib/wording'
  import OptionList from './OptionList.svelte'

  let { view, decision, who, busy, answer, highlight }: DecisionProps = $props()

  const wording = $derived({ scene: view.scene, who })
  const about = $derived(decisionContext(decision, wording))
</script>

<div class="decision">
  <h2>{decisionTitle(decision, wording)}</h2>
  {#if about.length}
    <ul class="about" aria-label="About this decision">
      {#each about as line (line.name)}
        <li><span class="muted">{line.name}:</span> {line.value}</li>
      {/each}
    </ul>
  {/if}
  <OptionList {view} {decision} {who} {busy} {answer} {highlight} />
</div>

<style>
  .decision {
    display: grid;
    gap: var(--space-3);
  }

  h2 {
    font-size: var(--text-md);
  }

  .about {
    display: grid;
    gap: var(--space-1);
    margin: 0;
    padding: 0;
    list-style: none;
    font-size: var(--text-sm);
  }
</style>
