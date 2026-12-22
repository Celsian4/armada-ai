<!--
  The attack range bands of a ship's hull zones (drawn inside PlayArea's `overlays`, in table
  coordinates), from the scene's own range ruler (`scene.measures.range_ruler`): for each zone,
  everything within close, medium and long range of the hull zone's outline, cut to that zone's
  firing arc and to the table. Nearer bands are lighter. Decoration only: whether a ship is in
  arc and at what range is the engine's word, said in the options; the bands are named in words
  over the table by the screen (`rangeSpots` says where).

  "Within a distance of the zone" is the zone's outline drawn with a line twice that wide and
  round corners: exactly the points no further than that from it.
-->
<svelte:options namespace="svg" />

<script lang="ts" module>
  import type { Measures, Point, SceneShip } from '../lib/types'

  export const RANGE_BANDS = ['close', 'medium', 'long'] as const
  export type RangeBand = (typeof RANGE_BANDS)[number]

  /** How far each band reaches from the hull zone, in millimetres. */
  export function bandEnds(ruler: Measures['range_ruler']): Record<RangeBand, number> {
    return { close: ruler.close_mm, medium: ruler.medium_mm, long: ruler.long_mm }
  }

  /**
   * Where to name each band of a hull zone: out from the ship's middle through the zone's
   * targeting point, halfway across the band.
   */
  export function rangeSpots(ship: SceneShip, zone: string, ruler: Measures['range_ruler']): { band: RangeBand; at: Point }[] {
    const target = ship.targeting.find(([name]) => name === zone)?.[1]
    if (!target) return []
    const [x, y] = ship.pose
    const [dx, dy] = [target[0] - x, target[1] - y]
    const length = Math.hypot(dx, dy) || 1
    const ends = bandEnds(ruler)
    let inner = 0
    return RANGE_BANDS.map((band) => {
      const middle = (inner + ends[band]) / 2
      inner = ends[band]
      return { band, at: [target[0] + (dx / length) * middle, target[1] + (dy / length) * middle] as Point }
    })
  }
</script>

<script lang="ts">
  import { type TableView, pointsOf } from '../lib/table'

  interface Props {
    ship: SceneShip
    zones: string[]
    ruler: Measures['range_ruler']
    table: TableView
  }

  let { ship, zones, ruler, table }: Props = $props()
  const uid = $props.id()
  const ends = $derived(bandEnds(ruler))
  /** Farthest first, so each nearer band is drawn over it. */
  const drawn = [...RANGE_BANDS].reverse()
  const shown = $derived(
    zones.flatMap((zone) => {
      const outline = ship.zones.find(([name]) => name === zone)?.[1]
      const arc = ship.arcs.find(([name]) => name === zone)?.[1]
      return outline && arc ? [{ zone, outline, arc }] : []
    }),
  )
</script>

<clipPath id="range-table-{uid}"><rect width={table.width} height={table.depth} /></clipPath>
<g class="ranges" clip-path="url(#range-table-{uid})" data-range-ship={ship.uid}>
  {#each shown as { zone, outline, arc } (zone)}
    <clipPath id="range-arc-{uid}-{zone}"><polygon points={pointsOf(arc)} /></clipPath>
    <g class="zone" clip-path="url(#range-arc-{uid}-{zone})" data-range-zone={zone}>
      {#each drawn as band (band)}
        <polygon class="band {band}" data-range-band={band} points={pointsOf(outline)} stroke-width={2 * ends[band]} />
      {/each}
    </g>
  {/each}
</g>

<style>
  .ranges {
    pointer-events: none;
  }

  .zone {
    opacity: var(--table-range-opacity);
  }

  .band {
    stroke-linejoin: round;
  }

  .close {
    fill: var(--color-range-close);
    stroke: var(--color-range-close);
  }

  .medium {
    fill: var(--color-range-medium);
    stroke: var(--color-range-medium);
  }

  .long {
    fill: var(--color-range-long);
    stroke: var(--color-range-long);
  }
</style>
