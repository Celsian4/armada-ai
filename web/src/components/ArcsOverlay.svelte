<!--
  A ship's firing arcs on the table (drawn inside PlayArea's `overlays`, in table coordinates):
  the scene's own outlines, one per hull zone, cut off at the table's edge (they reach far beyond
  it) and drawn in the colour of the ship's side. Decoration: the screen says in words whose arcs
  these are.
-->
<svelte:options namespace="svg" />

<script lang="ts">
  import { type TableView, type Tone, pointsOf } from '../lib/table'
  import type { SceneShip } from '../lib/types'

  interface Props {
    ship: SceneShip
    tone?: Tone
    /** The table the arcs are cut off at. */
    table: TableView
  }

  let { ship, tone = 'plain', table }: Props = $props()
  const uid = $props.id()
  const clipId = `table-clip-${uid}`
</script>

<clipPath id={clipId}><rect width={table.width} height={table.depth} /></clipPath>
<g class={['arcs', `tone-${tone}`]} clip-path="url(#{clipId})">
  {#each ship.arcs as [zone, outline] (zone)}
    <polygon data-arc={zone} points={pointsOf(outline)} />
  {/each}
</g>

<style>
  /* A firing arc's edges, from the scene's own outlines. */
  .arcs {
    --tone: var(--color-accent);
    fill: none;
    stroke: var(--tone);
    stroke-width: var(--table-line-width);
    stroke-dasharray: var(--table-arc-dash);
    stroke-opacity: var(--table-arc-opacity);
    pointer-events: none;
  }

  .arcs.tone-empire {
    --tone: var(--color-empire);
  }

  .arcs.tone-rebels {
    --tone: var(--color-rebels);
  }

  .arcs.tone-republic {
    --tone: var(--color-republic);
  }

  .arcs.tone-separatists {
    --tone: var(--color-separatists);
  }

  .arcs polygon {
    vector-effect: non-scaling-stroke;
  }
</style>
