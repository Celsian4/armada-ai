<!--
  Damage dealt, ship by ship: one bar per ship on one shared scale, in groups headed by whose ships
  they are (name and mark: the colour only supports it), each bar ending in its number.

  Damage that no ship's attack did (obstacles, collisions) has its own group, by the fleet that
  took it, in a colour that is no side's; a last line gives what each fleet took in all, so the
  bars add up to it.

  Reading a value: every row shows its number. Pointing at a row (the whole row, not just its bar),
  or moving along the rows with the arrow keys, adds a note with the row's share of its group.
  "Show as a table" swaps the bars for the same numbers as a table.
-->
<script lang="ts">
  import { type SeriesLook, figure, pointKey } from '../lib/chart'
  import { Button } from '../lib/ui'
  import ChartKey from './ChartKey.svelte'

  export interface DamageRow {
    /** What the bar is: a ship's name, or the fleet that took the damage. */
    name: string
    value: number
    /** The row as a whole sentence, for the note and a screen reader ("Your Victory II dealt 3 damage."). */
    said: string
  }

  export interface DamageGroup {
    /** Whose bars these are ("Your ships"), or what kind of damage ("Not from attacks"). */
    heading: string
    /** What the group's total is called after its number ("dealt", "taken"). */
    totalWord: string
    /** The player's look; null for a group that is no player's (drawn in a neutral colour). */
    look: SeriesLook | null
    rows: DamageRow[]
  }

  interface Props {
    title: string
    note?: string
    groups: DamageGroup[]
    /** A closing sentence: what each fleet took in all. */
    closing?: string
  }

  let { title, note, groups, closing }: Props = $props()
  const uid = $props.id()

  let asTable = $state(false)
  /** All bars share one scale, so any two can be compared. */
  const most = $derived(Math.max(1, ...groups.flatMap((group) => group.rows.map((row) => row.value))))
  /** A row's name among all rows: its group's place and its own. */
  const keyOf = (group: number, row: number) => `${group}-${row}`
  const rows = $derived(groups.flatMap((group, g) => group.rows.map((row, r) => ({ key: keyOf(g, r), group, row }))))
  const totalOf = (group: DamageGroup) => group.rows.reduce((sum, row) => sum + row.value, 0)
  const shareOf = (group: DamageGroup, row: DamageRow) => {
    const total = totalOf(group)
    return total > 0 && group.rows.length > 1 ? ` ${figure((100 * row.value) / total)}% of this group.` : ''
  }

  let hovered = $state<string | null>(null)
  let focused = $state<string | null>(null)
  let stop = $state<string | null>(null)
  const active = $derived(hovered ?? focused)
  const tabStop = $derived(rows.some((one) => one.key === stop) ? stop : rows[0]?.key)
  let list = $state<HTMLElement>()

  function keyed(event: KeyboardEvent, key: string): void {
    if (event.key === 'Escape') {
      hovered = focused = null
      return
    }
    const to = pointKey(event, rows.findIndex((one) => one.key === key), rows.length)
    if (to !== null) list?.querySelector<HTMLElement>(`[data-row="${rows[to].key}"]`)?.focus()
  }
</script>

<section class="chart" aria-labelledby="{uid}-title" data-chart="damage">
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
        <tr><th scope="col">Group</th><th scope="col">Ship or fleet</th><th scope="col" class="amount">Damage</th></tr>
      </thead>
      <tbody>
        {#each groups as group, g (g)}
          {#each group.rows as row, r (r)}
            <tr>
              <td>{group.heading}</td>
              <th scope="row">{row.name}</th>
              <td class="number amount">{row.value}</td>
            </tr>
          {/each}
        {/each}
      </tbody>
    </table>
  {:else}
    <div class="groups" bind:this={list} onpointerleave={() => (hovered = null)} role="presentation">
      {#each groups as group, g (g)}
        <div class="group" role="group" aria-labelledby="{uid}-group-{g}" style:--mark={group.look?.colour}>
          <h3 id="{uid}-group-{g}">
            {#if group.look}<ChartKey look={group.look} />{:else}<span class="neutral-key" aria-hidden="true"></span>{/if}
            {group.heading}
            <span class="muted total"><span class="number">{totalOf(group)}</span> {group.totalWord}</span>
          </h3>
          <ul>
            {#each group.rows as row, r (r)}
              <!-- svelte-ignore a11y_no_noninteractive_tabindex, a11y_no_noninteractive_element_interactions (the rows are the chart's one tab stop: arrow keys go from row to row, and the row in focus or under the pointer shows its note; a row does nothing else) -->
              <li
                class={['row', { lit: keyOf(g, r) === active }]}
                data-row={keyOf(g, r)}
                tabindex={keyOf(g, r) === tabStop ? 0 : -1}
                onpointerenter={() => (hovered = keyOf(g, r))}
                onfocus={() => ((focused = keyOf(g, r)), (stop = keyOf(g, r)))}
                onblur={() => (focused = null)}
                onkeydown={(event) => keyed(event, keyOf(g, r))}
              >
                <span class="name">{row.name}</span>
                <span class="track" aria-hidden="true">
                  {#if row.value > 0}<span class="bar" data-bar style:width="{(100 * row.value) / most}%"></span>{/if}
                </span>
                <span class="value number"><span class="visually-hidden">damage: </span>{row.value}</span>
                {#if keyOf(g, r) === active}
                  <span class="tooltip" data-tooltip>{row.said}{shareOf(group, row)}</span>
                {/if}
              </li>
            {/each}
          </ul>
        </div>
      {/each}
    </div>
    {#if closing}<p class="closing">{closing}</p>{/if}
  {/if}
</section>

<style>
  .chart {
    display: grid;
    align-content: start;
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
  .closing {
    font-size: var(--text-sm);
  }

  .closing {
    color: var(--color-text-muted);
  }

  .groups {
    display: grid;
    gap: var(--space-4);
  }

  .group {
    --mark: var(--color-line-strong);
    display: grid;
    gap: var(--space-1);
  }

  h3 {
    display: flex;
    align-items: center;
    gap: var(--space-2);
    font-family: var(--font-display);
    font-size: var(--text-sm);
    font-weight: var(--weight-display-strong);
  }

  .total {
    margin-left: auto;
    font-family: var(--font-body);
    font-weight: var(--weight-body);
  }

  /* The key of the group that is no player's: an outline, unlike either seat's filled mark. */
  .neutral-key {
    width: calc(var(--chart-key-width) / 2);
    height: calc(var(--chart-key-width) / 2);
    border: var(--border-width) solid var(--color-line-strong);
    transform: rotate(var(--status-mark-closed-turn));
  }

  ul {
    display: grid;
    margin: 0;
    padding: 0;
    list-style: none;
  }

  .row {
    position: relative;
    display: grid;
    /* The name has a line of its own, whole; under it the bar, ending in its number. */
    grid-template: 'name name' auto 'bar value' auto / minmax(0, 1fr) var(--chart-value-width);
    align-items: center;
    gap: 0 var(--space-3);
    min-height: var(--chart-row-min);
    padding: var(--space-1) 0;
    font-size: var(--text-sm);
    outline-offset: calc(-1 * var(--focus-ring-width));
  }

  .row.lit {
    background: var(--color-panel-raised);
  }

  .name {
    grid-area: name;
    overflow-wrap: anywhere;
  }

  .track {
    grid-area: bar;
    display: block;
    height: var(--chart-bar-height);
  }

  /* Square on the baseline, rounded at the end that carries the value. */
  .bar {
    display: block;
    height: 100%;
    border-radius: 0 var(--chart-bar-radius) var(--chart-bar-radius) 0;
    background: var(--mark);
  }

  .value {
    grid-area: value;
    text-align: right;
    font-weight: var(--weight-display-strong);
  }

  .tooltip {
    position: absolute;
    z-index: 1;
    top: 100%;
    right: 0;
    max-width: min(100%, var(--chart-tooltip-width));
    padding: var(--space-2) var(--space-3);
    border: var(--border-width) solid var(--color-line-strong);
    background: var(--color-ground);
    pointer-events: none;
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
