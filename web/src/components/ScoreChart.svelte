<!--
  The score, round by round: one line per player over the rounds of the game, on one value axis.

  Who is who: a legend names both players beside their mark (a square for the first seat, a disc
  for the second: the colour only supports it), and each line ends in its last value, with the
  player's name when it is short. A point is marked where a player scored and at the end of the
  line; the rest is the line.

  Reading a value: point at a round, or move to the chart with Tab and along the rounds with the
  arrow keys: a line marks the round and a note lists every player's score at it. Nothing is only
  in that note: "Show as a table" swaps the drawing for the same numbers as a table.

  The drawing is as wide as the space it is given and `CHART.height` tall, in CSS pixels, so its
  text is the page's own size on every screen.
-->
<script lang="ts">
  import { CHART } from '../config'
  import { type SeriesLook, niceTicks, pointKey, spreadLabels } from '../lib/chart'
  import { Button } from '../lib/ui'
  import ChartKey from './ChartKey.svelte'

  export interface ScoreSeries {
    /** The player, as the screen calls them ("You", "Grace"). */
    name: string
    /** Their score at the end of each round, in order. */
    points: number[]
    look: SeriesLook
  }

  interface Props {
    title: string
    /** One line under the title saying what is counted. */
    note?: string
    series: ScoreSeries[]
  }

  let { title, note, series }: Props = $props()
  const uid = $props.id()

  let asTable = $state(false)
  /** The width the drawing is given, kept up as the page is resized; unknown (0) where nothing is laid out. */
  let measured = $state(0)
  let box = $state<HTMLElement>()
  $effect(() => {
    const held = box
    if (!held) return
    measured = held.clientWidth
    if (typeof ResizeObserver === 'undefined') return
    const watch = new ResizeObserver(() => (measured = held.clientWidth))
    watch.observe(held)
    return () => watch.disconnect()
  })
  const width = $derived(measured || CHART.fallbackWidth)
  const narrow = $derived(width < CHART.narrowBelow)
  const margin = $derived({ ...CHART.margin, ...(narrow ? CHART.narrow : {}) })
  const rounds = $derived(Math.max(0, ...series.map((one) => one.points.length)))
  const ticks = $derived(niceTicks(Math.max(0, ...series.flatMap((one) => one.points)), CHART.yTicks))
  const top = $derived(ticks.at(-1) ?? 1)
  const plot = $derived({
    left: margin.left,
    right: width - margin.right,
    top: margin.top,
    bottom: CHART.height - margin.bottom,
  })
  /** The first and last rounds stand a mark's width inside the plot, so their marks are whole. */
  const span = $derived(Math.max(0, plot.right - plot.left - 2 * CHART.marker))
  const step = $derived(rounds > 1 ? span / (rounds - 1) : span)
  const x = (round: number) => (rounds > 1 ? plot.left + CHART.marker + round * step : (plot.left + plot.right) / 2)
  const y = (value: number) => plot.bottom - (value / top) * (plot.bottom - plot.top)
  const line = (points: number[]) => points.map((value, round) => `${x(round)},${y(value)}`).join(' ')
  /** The rounds whose point is marked: where the player scored, and the last one. */
  const marked = (points: number[]) =>
    points.map((value, round) => ({ value, round })).filter(({ value, round }) => round === points.length - 1 || (round > 0 && value > points[round - 1]))

  /** Each line's last value, written at its end; two that would touch are moved apart. */
  const ends = $derived.by(() => {
    const last = series.map((one) => one.points.at(-1) ?? 0)
    const at = spreadLabels(last.map(y), CHART.endLabelGap, plot.top, plot.bottom)
    return series.map((one, index) => ({
      value: last[index],
      name: !narrow && one.name.length <= CHART.endNameChars ? one.name : '',
      y: at[index],
    }))
  })

  // ---- the round under the pointer, or in focus ----
  let hovered = $state<number | null>(null)
  let focused = $state<number | null>(null)
  /** The round that is the chart's tab stop: the one last in focus, at first the last round. */
  let stop = $state<number | null>(null)
  const active = $derived(hovered ?? focused)
  const tabStop = $derived(Math.min(stop ?? rounds - 1, rounds - 1))
  let columns = $state<SVGGElement>()

  function keyed(event: KeyboardEvent, round: number): void {
    if (event.key === 'Escape') {
      hovered = focused = null
      return
    }
    const to = pointKey(event, round, rounds)
    if (to !== null) columns?.querySelector<SVGElement>(`[data-round="${to}"]`)?.focus()
  }

  const said = (round: number) => `Round ${round + 1}: ${series.map((one) => `${one.name} ${one.points[round] ?? 0}`).join(', ')}.`
</script>

<section class="chart" aria-labelledby="{uid}-title" data-chart="score">
  <header>
    <div>
      <h2 id="{uid}-title">{title}</h2>
      {#if note}<p class="muted note">{note}</p>{/if}
    </div>
    <Button size="small" variant="quiet" onclick={() => (asTable = !asTable)}>{asTable ? 'Show the chart' : 'Show as a table'}</Button>
  </header>

  {#if asTable}
    <table>
      <caption class="visually-hidden">{title}</caption>
      <thead>
        <tr>
          <th scope="col">Round</th>
          {#each series as one (one.name)}<th scope="col" class="amount">{one.name}</th>{/each}
        </tr>
      </thead>
      <tbody>
        {#each { length: rounds }, round (round)}
          <tr>
            <th scope="row">Round {round + 1}</th>
            {#each series as one (one.name)}<td class="number amount">{one.points[round] ?? 0}</td>{/each}
          </tr>
        {/each}
      </tbody>
    </table>
  {:else}
    <ul class="legend" aria-label="Players">
      {#each series as one (one.name)}
        <li><ChartKey look={one.look} line />{one.name}</li>
      {/each}
    </ul>

    <div class="plot" bind:this={box} style:height="{CHART.height}px">
      <!-- svelte-ignore a11y_no_static_element_interactions (the pointer's shortcut to what the rounds, real tab stops, also give) -->
      <svg {width} height={CHART.height} viewBox="0 0 {width} {CHART.height}" role="group" aria-label="{title}: chart" onpointerleave={() => (hovered = null)}>
        <g class="grid" aria-hidden="true">
          {#each ticks as tick (tick)}
            <line x1={plot.left} y1={y(tick)} x2={plot.right} y2={y(tick)} />
            <text class="tick" x={plot.left - CHART.tickGap} y={y(tick)} text-anchor="end" dominant-baseline="middle">{tick}</text>
          {/each}
          {#each { length: rounds }, round (round)}
            <text class="tick" x={x(round)} y={plot.bottom + CHART.tickGap} text-anchor="middle" dominant-baseline="hanging">R{round + 1}</text>
          {/each}
        </g>

        {#if active !== null}<line class="crosshair" x1={x(active)} y1={plot.top} x2={x(active)} y2={plot.bottom} aria-hidden="true" />{/if}

        {#each series as one, seat (one.name)}
          <g class="series" style:--mark={one.look.colour} aria-hidden="true" data-series={seat} data-marker={one.look.marker}>
            <polyline class={{ dashed: one.look.dashed }} points={line(one.points)} />
            {#each marked(one.points) as point (point.round)}
              {@render mark(one.look, x(point.round), y(point.value))}
            {/each}
            {#if active !== null && one.points[active] !== undefined}
              {@render mark(one.look, x(active), y(one.points[active]))}
            {/if}
            <text class="end" x={x(one.points.length - 1) + CHART.endLabelOffset} y={ends[seat].y} dominant-baseline="middle" data-end>
              <tspan class="end-value">{ends[seat].value}</tspan>{#if ends[seat].name}<tspan class="end-name" dx={CHART.endNameGap}>{ends[seat].name}</tspan>{/if}
            </text>
          </g>
        {/each}

        <!-- One column per round takes the pointer and the keyboard: far larger than any mark. -->
        <g bind:this={columns}>
          {#each { length: rounds }, round (round)}
            <!-- svelte-ignore a11y_no_noninteractive_tabindex, a11y_no_noninteractive_element_interactions (the rounds are the chart's one tab stop: arrow keys go from round to round, and the round in focus or under the pointer shows its note; a round does nothing else) -->
            <rect
              class="column"
              data-round={round}
              x={x(round) - (step || span) / 2}
              y={plot.top}
              width={Math.max(step || span, CHART.marker)}
              height={plot.bottom - plot.top}
              role="img"
              aria-label={said(round)}
              tabindex={round === tabStop ? 0 : -1}
              onpointerenter={() => (hovered = round)}
              onfocus={() => ((focused = round), (stop = round))}
              onblur={() => (focused = null)}
              onkeydown={(event) => keyed(event, round)}
            />
          {/each}
        </g>
      </svg>

      {#if active !== null}
        <div class={['tooltip', { flip: x(active) > width / 2 }]} style:left="{x(active)}px" style:top="{plot.top}px" data-tooltip>
          <p class="label">Round {active + 1}</p>
          <ul>
            {#each series as one (one.name)}
              <li><ChartKey look={one.look} line /><strong class="number">{one.points[active] ?? 0}</strong><span class="muted">{one.name}</span></li>
            {/each}
          </ul>
        </div>
      {/if}
    </div>
    <p class="muted hint">Point at a round, or use the arrow keys on the chart, for each player's score.</p>
  {/if}
</section>

{#snippet mark(look: SeriesLook, cx: number, cy: number)}
  {#if look.marker === 'square'}
    <rect class="mark" x={cx - CHART.marker / 2} y={cy - CHART.marker / 2} width={CHART.marker} height={CHART.marker} stroke-width={CHART.markerRing} />
  {:else}
    <circle class="mark" {cx} {cy} r={CHART.marker / 2} stroke-width={CHART.markerRing} />
  {/if}
{/snippet}

<style>
  .chart {
    display: grid;
    gap: var(--space-3);
    min-width: 0;
  }

  header {
    display: grid;
    justify-items: start;
    gap: var(--space-1);
  }

  h2 {
    font-size: var(--text-lg);
  }

  .note,
  .hint {
    font-size: var(--text-sm);
  }

  .legend {
    display: flex;
    flex-wrap: wrap;
    gap: var(--space-2) var(--space-5);
    margin: 0;
    padding: 0;
    list-style: none;
    font-size: var(--text-sm);
  }

  .legend li {
    display: inline-flex;
    align-items: center;
    gap: var(--space-2);
  }

  .plot {
    position: relative;
    min-width: 0;
  }

  svg {
    display: block;
    overflow: visible;
  }

  .grid line {
    stroke: var(--color-line);
    stroke-width: var(--chart-grid-width);
  }

  .tick {
    fill: var(--color-text-muted);
    font-size: var(--text-xs);
    font-variant-numeric: tabular-nums;
  }

  .crosshair {
    stroke: var(--color-line-strong);
    stroke-width: var(--chart-grid-width);
  }

  polyline {
    fill: none;
    stroke: var(--mark);
    stroke-width: var(--chart-line-width);
    stroke-linejoin: round;
    stroke-linecap: round;
  }

  polyline.dashed {
    stroke-dasharray: var(--chart-dash);
  }

  /* A point's mark, with a ring of the panel's colour so it stays whole where it crosses a line. */
  .mark {
    fill: var(--mark);
    stroke: var(--color-panel);
  }

  .end {
    fill: var(--color-text);
    font-size: var(--text-sm);
  }

  .end-value {
    font-family: var(--font-display);
    font-weight: var(--weight-display-strong);
  }

  .end-name {
    fill: var(--color-text-muted);
  }

  .column {
    fill: transparent;
    outline-offset: calc(-1 * var(--focus-ring-width));
  }

  .tooltip {
    position: absolute;
    z-index: 1;
    display: grid;
    gap: var(--space-1);
    max-width: var(--chart-tooltip-width);
    padding: var(--space-2) var(--space-3);
    border: var(--border-width) solid var(--color-line-strong);
    background: var(--color-ground);
    font-size: var(--text-sm);
    pointer-events: none;
    transform: translateX(var(--space-3));
    white-space: nowrap;
  }

  .tooltip.flip {
    transform: translateX(calc(-100% - var(--space-3)));
  }

  .tooltip ul {
    display: grid;
    gap: var(--space-1);
    margin: 0;
    padding: 0;
    list-style: none;
  }

  .tooltip li {
    display: flex;
    align-items: center;
    gap: var(--space-2);
  }

  table {
    width: 100%;
    border-collapse: collapse;
    font-size: var(--text-sm);
  }

  th,
  td {
    padding: var(--space-1) var(--space-2);
    border-bottom: var(--border-width) solid var(--color-line);
    text-align: left;
    font-weight: var(--weight-body);
  }

  thead th {
    color: var(--color-text-muted);
  }

  .amount {
    text-align: right;
  }
</style>
