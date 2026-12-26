<!--
  One ship on the table, drawn inside PlayArea's `<g>` in table coordinates (millimetres, y up):
  its base exactly as the server sent it, the hull zone lines the server sent (`zones`: the outlines
  on the table, as the game scene and the setup message carry them for a ship that is placed; or
  `localZones`: the outlines in the ship's own frame, as the setup message carries them for the
  next ship, which this turns and moves to `pose`), and the drawing from lib/art.ts fitted to the
  base and turned to the ship's heading. A card nobody has drawn yet is its base with an arrowhead at
  the front; PlayArea writes its name over the table in HTML.

  `ghost` is a ship that is not on the table yet (the next one to place, later a maneuver's end):
  dashed and in the maneuver colour, never a side's; `outside` (a ghost that is not wholly where it
  may go) is dotted and hollow, and whoever sets it says so in words.
-->
<svelte:options namespace="svg" />

<script lang="ts">
  import { ART_BOX, BOW_MARK, artFor } from '../lib/art'
  import { type TablePose, type Tone, baseSize, pointsOf } from '../lib/table'
  import type { ByZone, Polygon } from '../lib/types'

  interface Props {
    /** The hull whose drawing the ship uses. */
    art: string
    pose: TablePose
    /** The base's outline on the table. */
    base: Polygon
    /** The hull zones' outlines on the table, when the server sent them. */
    zones?: ByZone<Polygon>
    /**
     * The hull zones' outlines in the ship's own frame (`SetupNext.local.zones`: origin at the centre
     * of the base, +x forward, +y to its left), for a ship that is wherever `pose` says.
     */
    localZones?: ByZone<Polygon>
    tone?: Tone
    ghost?: boolean
    outside?: boolean
  }

  let { art: hull, pose, base, zones = [], localZones = [], tone = 'plain', ghost = false, outside = false }: Props =
    $props()

  const art = $derived(artFor({ art: hull }))
  const size = $derived(baseSize(base, pose.headingDeg))
  /** The ship's own frame onto the table: turned by the heading, then moved (the table's group flips y for the screen). */
  const placed = $derived(`translate(${pose.x} ${pose.y}) rotate(${pose.headingDeg})`)
  /**
   * The drawing's box onto the base. The drawing is made with its front toward -y and y down; on
   * the table a ship's front is its +x and its left its +y (y up). So the drawing's -y goes to the
   * ship's +x and the drawing's +x (its right) to the ship's -y.
   */
  const fit = $derived(
    `${placed} ` +
      `matrix(0 ${-size.width / 2 / ART_BOX.ship.halfWidth} ${-size.length / 2 / ART_BOX.ship.halfLength} 0 0 0)`,
  )
</script>

<g class={['token', `tone-${tone}`, { ghost, outside }]}>
  <polygon class="base" points={pointsOf(base)} />
  {#each zones as [zone, outline] (zone)}
    <polygon class="zone" data-hull-zone={zone} points={pointsOf(outline)} />
  {/each}
  {#if localZones.length}
    <g transform={placed}>
      {#each localZones as [zone, outline] (zone)}
        <polygon class="zone" data-hull-zone={zone} points={pointsOf(outline)} />
      {/each}
    </g>
  {/if}
  {#if art}
    <g class="art" transform={fit}>
      <path class="hull" d={art.hull} />
      {#each art.raised as deck (deck)}<path class="deck" d={deck} />{/each}
      <path class="recess" d={art.recess} />
      <path class="glow" d={art.glow} />
    </g>
  {:else}
    <path class="bow" transform={fit} d={BOW_MARK} />
  {/if}
</g>

<style>
  .token {
    --tone: var(--color-accent);
  }

  .tone-empire {
    --tone: var(--color-empire);
  }

  .tone-rebels {
    --tone: var(--color-rebels);
  }

  .tone-republic {
    --tone: var(--color-republic);
  }

  .tone-separatists {
    --tone: var(--color-separatists);
  }

  .ghost {
    --tone: var(--color-maneuver);
  }

  .base {
    fill: var(--tone);
    fill-opacity: var(--table-base-opacity);
    stroke: var(--tone);
    stroke-width: var(--table-line-width);
    stroke-linejoin: round;
    vector-effect: non-scaling-stroke;
  }

  .ghost .base {
    stroke-dasharray: var(--table-dash);
  }

  .outside .base {
    fill: none;
    stroke-dasharray: var(--table-dash-wide);
    stroke-linecap: round;
  }

  .zone {
    fill: none;
    stroke: var(--tone);
    stroke-width: var(--table-line-width-thin);
    stroke-linejoin: round;
    vector-effect: non-scaling-stroke;
  }

  .hull {
    fill: var(--tone);
  }

  .deck {
    fill: var(--color-text);
    fill-opacity: var(--ship-deck-opacity);
  }

  .recess {
    fill: var(--color-ground);
    fill-opacity: var(--ship-recess-opacity);
  }

  .glow {
    fill: var(--color-engine-glow);
  }

  .bow {
    fill: none;
    stroke: var(--tone);
    stroke-width: var(--table-line-width);
    stroke-linecap: round;
    stroke-linejoin: round;
    vector-effect: non-scaling-stroke;
  }

  .ghost .art {
    opacity: var(--table-ghost-opacity);
  }
</style>
