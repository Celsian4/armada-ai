<!--
  TASK 17 REPLACES THIS FILE with the maneuver tool and the speed dial (and its line in
  lib/decisions.ts). Until then a course decision is answered here in the two plainest ways, so a
  whole game can be played:

  - "Straight ahead": a `course` message with every joint at no clicks and the tool on the first
    side the server allows (`view.course`), as the dev display's simplest path does;
  - any course of the engine's own list, by its option index.

  The server decides what is legal in both cases.
-->
<script lang="ts">
  import type { DecisionProps } from '../lib/decisions'
  import { Button } from '../lib/ui'
  import { decisionTitle, shipOf } from '../lib/wording'
  import OptionList from './OptionList.svelte'

  let { view, decision, who, busy, answer, course }: DecisionProps = $props()

  const wording = $derived({ scene: view.scene, who })
  const limits = $derived(view.course ?? null)
  const straight = () => limits && course(limits.max_clicks.map(() => 0), limits.sides[0] ?? null)
</script>

<div class="course">
  <h2>{decisionTitle(decision, wording)}</h2>
  {#if decision.ship !== null}<p class="small muted">For {shipOf(wording, decision.ship)}.</p>{/if}
  {#if limits}
    <Button variant="primary" disabled={busy} onclick={straight}>
      {limits.speed === 0 ? 'Stay in place (speed 0)' : `Straight ahead at speed ${limits.speed}`}
    </Button>
  {/if}
  <p class="small muted">Or any course the engine offers (each joint's clicks, and the side the tool sits on):</p>
  <div class="all"><OptionList {view} {decision} {who} {busy} {answer} /></div>
</div>

<style>
  .course {
    display: grid;
    gap: var(--space-3);
  }

  h2 {
    font-size: var(--text-md);
  }

  .small {
    font-size: var(--text-sm);
  }

  .all {
    max-height: var(--table-min-height);
    overflow-y: auto;
  }
</style>
