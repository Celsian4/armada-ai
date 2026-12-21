<!--
  A course on the table (drawn inside PlayArea's `overlays`, in table coordinates), in the
  maneuver colour, never a side's: the maneuver tool's segments as the server laid them, and where
  the tool puts the ship (`planned`), with the ship's drawing there as a ghost when its pose can be
  told from the outline. When the engine would leave the ship somewhere else (`actual`: stopped
  short by an overlap) that base is drawn too, dotted.

  `variant`: `preview` (the setting of the maneuver tool now: a `preview` answer), `refused` (a
  preview the server says is not allowed: dotted and hollow), `trace` (the last course that was
  moved, faint, with the base it started from). Decoration: the maneuver tool and the screen say
  the same in words.
-->
<svelte:options namespace="svg" />

<script lang="ts">
  import { poseOnBase } from '../lib/maneuver'
  import { pointsOf } from '../lib/table'
  import type { Polygon, SceneShip } from '../lib/types'
  import ShipToken from './ShipToken.svelte'

  interface Props {
    /** The ship that moves (for its drawing and its corners): the scene's own. */
    ship: SceneShip | null
    tool: Polygon[]
    planned: Polygon | null
    /** Where the engine leaves the ship, when that is not `planned`. */
    actual?: Polygon | null
    /** Where the ship was before (a trace). */
    start?: Polygon | null
    variant: 'preview' | 'refused' | 'trace'
  }

  let { ship, tool, planned, actual = null, start = null, variant }: Props = $props()
  const ghostPose = $derived(ship && planned && variant !== 'trace' ? poseOnBase(ship, planned) : null)
</script>

<g class={['course', variant]} data-course={variant}>
  {#if start}<polygon class="start" data-course-start points={pointsOf(start)} />{/if}
  {#each tool as segment, index (index)}
    <polygon class="segment" data-course-tool={index} points={pointsOf(segment)} />
  {/each}
  {#if ship && ghostPose && planned}
    <ShipToken cardId={ship.card_id} pose={ghostPose} base={planned} ghost outside={variant === 'refused'} />
  {/if}
  {#if planned}<polygon class="planned" data-course-planned points={pointsOf(planned)} />{/if}
  {#if actual}<polygon class="actual" data-course-actual points={pointsOf(actual)} />{/if}
</g>

<style>
  .course {
    pointer-events: none;
    stroke: var(--color-maneuver);
    stroke-linejoin: round;
  }

  polygon {
    vector-effect: non-scaling-stroke;
    stroke-width: var(--table-line-width);
  }

  .segment {
    fill: var(--color-maneuver);
    fill-opacity: var(--table-tool-opacity);
  }

  .planned {
    fill: none;
    stroke-dasharray: var(--table-dash);
  }

  .actual,
  .start {
    fill: none;
    stroke-width: var(--table-line-width-strong);
    stroke-dasharray: var(--table-dash-dot);
  }

  .refused .segment {
    fill: none;
    stroke-dasharray: var(--table-dash-wide);
  }

  .refused .planned {
    stroke-dasharray: var(--table-dash-wide);
  }

  .trace {
    opacity: var(--table-trace-opacity);
  }

  .trace .segment {
    fill-opacity: 0;
  }
</style>
