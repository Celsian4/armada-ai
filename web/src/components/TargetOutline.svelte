<!--
  A ship pointed at on the table (drawn inside PlayArea's `overlays`, in table coordinates): the
  outline of its base and, when a hull zone is named, that zone filled in. What points at it is the
  screen's business: an option under the pointer or in focus (lib/decisions.ts `optionTarget`), or
  the attack being resolved. Decoration: the same ship and zone are always named in words by
  whatever points (the option's button, the attack's summary).

  `ship` is the scene's own ship, with its `zones` (a screen that hides hull zone lines still
  passes the whole ship here).
-->
<svelte:options namespace="svg" />

<script lang="ts">
  import { pointsOf } from '../lib/table'
  import type { SceneShip } from '../lib/types'

  interface Props {
    ship: SceneShip
    /** The hull zone to fill in; null for the ship as a whole. */
    zone?: string | null
    /** Outline the base as well (off: only the zone is marked). */
    base?: boolean
  }

  let { ship, zone = null, base = true }: Props = $props()
  const outline = $derived(zone === null ? null : (ship.zones.find(([name]) => name === zone)?.[1] ?? null))
</script>

<g class="target">
  {#if base}<polygon class="ship" data-target-ship={ship.uid} points={pointsOf(ship.base)} />{/if}
  {#if outline}<polygon class="zone" data-target-zone={zone} data-of-ship={ship.uid} points={pointsOf(outline)} />{/if}
</g>

<style>
  .target {
    pointer-events: none;
  }

  polygon {
    stroke: var(--color-table-target);
    stroke-linejoin: round;
    vector-effect: non-scaling-stroke;
  }

  .ship {
    fill: none;
    stroke-width: var(--table-line-width-strong);
    stroke-dasharray: var(--table-dash);
  }

  .zone {
    fill: var(--color-table-target);
    fill-opacity: var(--table-target-opacity);
    stroke-width: var(--table-line-width);
  }
</style>
