<!--
  The key of one player in a chart's legend or tooltip: their mark (the shape says which seat, the
  colour only supports it) and, for a line chart, a stroke of their line. Whoever uses it writes
  the player's name beside it.
-->
<script lang="ts">
  import type { SeriesLook } from '../lib/chart'

  interface Props {
    look: SeriesLook
    /** Draw a stroke of the player's line under the mark (a line chart's key). */
    line?: boolean
  }

  let { look, line = false }: Props = $props()
</script>

<svg class={['key', { line }]} viewBox={line ? '0 0 20 10' : '0 0 10 10'} aria-hidden="true" focusable="false" style:--mark={look.colour} data-marker={look.marker}>
  {#if line}<line class={{ dashed: look.dashed }} x1="0" y1="5" x2="20" y2="5" />{/if}
  {#if look.marker === 'square'}
    <rect x={line ? 6 : 1} y="1" width="8" height="8" />
  {:else}
    <circle cx={line ? 10 : 5} cy="5" r="4" />
  {/if}
</svg>

<style>
  .key {
    flex: none;
    width: calc(var(--chart-key-width) / 2);
    height: calc(var(--chart-key-width) / 2);
    overflow: visible;
  }

  .key.line {
    width: var(--chart-key-width);
  }

  line {
    stroke: var(--mark);
    stroke-width: var(--chart-line-width);
    vector-effect: non-scaling-stroke;
  }

  line.dashed {
    stroke-dasharray: 3 2;
  }

  rect,
  circle {
    fill: var(--mark);
  }
</style>
