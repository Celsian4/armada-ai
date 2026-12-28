<!--
  The detail card of one ship, every number from the catalog: the ship drawn on its base with each
  hull zone's shields and battery dice around it (front above, rear below, left and right beside),
  its values, its dice against squadrons, its defense tokens and its navigation chart.

  The numbers are HTML laid out around the drawing, not SVG text, so they stay crisp and a screen
  reader reads each zone as a group ("Front hull zone: shields 3, battery 3 red, 3 blue").
-->
<script lang="ts">
  import { SIDE_TONES } from '../config'
  import { titled } from '../lib/format'
  import type { ShipCardInfo } from '../lib/types'
  import { Panel } from '../lib/ui'
  import Dice from './Dice.svelte'
  import DiePip from './DiePip.svelte'
  import ShipSilhouette from './ShipSilhouette.svelte'

  interface Props {
    card: ShipCardInfo
    /** What the page calls the card's side (the server's name for it); the card's own word when not given. */
    side?: string
  }

  let { card, side = card.faction }: Props = $props()
  const id = $props.id()

  /** The hull zones the diagram has a place for, around the base. Any other goes in a row below. */
  const PLACED = ['front', 'left', 'right', 'rear']
  const zones = $derived(Object.keys(card.shields))
  const placed = $derived(zones.filter((zone) => PLACED.includes(zone)))
  const others = $derived(zones.filter((zone) => !PLACED.includes(zone)))
  const speeds = $derived(Object.keys(card.speed_chart).sort((a, b) => Number(a) - Number(b)))
  const joints = $derived(Math.max(0, ...speeds.map((speed) => card.speed_chart[speed].length)))
  const stats = $derived([
    { name: 'Hull', value: card.hull },
    { name: 'Command', value: card.command },
    { name: 'Squadron', value: card.squadron },
    { name: 'Engineering', value: card.engineering },
    // The catalog has no "top speed": it is the largest speed the navigation chart has a row for.
    { name: 'Top speed', value: speeds.at(-1) ?? '' },
  ])
</script>

{#snippet hullZone(zone: string)}
  <div class="zone zone-{zone}" role="group" aria-label="{titled(zone)} hull zone">
    <span class="where muted">{titled(zone)}</span>
    <span class="shield"><span class="hex"><span class="visually-hidden">Shields</span> <b class="number">{card.shields[zone]}</b></span></span>
    <span class="battery">
      <span class="visually-hidden">Battery:</span> <Dice counts={card.battery[zone] ?? []} colors={card.dice_colors} />
    </span>
  </div>
{/snippet}

<Panel tone={SIDE_TONES[card.faction] ?? 'plain'} as="article">
  <div class="card">
    <header>
      <h2>{card.name}</h2>
      <p class="muted">{titled(card.size)} {card.kind} · {card.points} points · {side}</p>
    </header>

    <div class="facts">
      <div class="diagram">
        <div class="base"><ShipSilhouette {card} size="card" /></div>
        {#each placed as zone (zone)}{@render hullZone(zone)}{/each}
        {#if others.length}
          <div class="others">
            {#each others as zone (zone)}{@render hullZone(zone)}{/each}
          </div>
        {/if}
      </div>

      <dl class="stats">
        {#each stats as stat (stat.name)}
          <div>
            <dt class="muted">{stat.name}</dt>
            <dd class="number value">{stat.value}</dd>
          </div>
        {/each}
        <div>
          <dt class="muted">Against squadrons</dt>
          <dd><Dice counts={card.anti_squadron} colors={card.dice_colors} /></dd>
        </div>
      </dl>
    </div>

    <ul class="legend muted" aria-label="Dice">
      {#each card.dice_colors as color, index (index)}
        <li><DiePip {color} /> {titled(color)} die</li>
      {/each}
      <li class="key"><span class="hex small" aria-hidden="true"></span> Shields of a hull zone</li>
    </ul>

    <div class="more">
      <section>
        <h3 class="caption muted" id="{id}-tokens">Defense tokens</h3>
        <ul class="tokens" aria-labelledby="{id}-tokens">
          {#each card.defense_tokens as token, index (index)}
            <li>{titled(token)}</li>
          {/each}
        </ul>
      </section>

      <section>
        <h3 class="caption muted" id="{id}-chart">Navigation chart</h3>
        <table class="chart number" aria-labelledby="{id}-chart" aria-describedby="{id}-chart-note">
          <thead>
            <tr>
              <td></td>
              {#each { length: joints } as _, joint}<th scope="col" class="muted">Joint {joint + 1}</th>{/each}
            </tr>
          </thead>
          <tbody>
            {#each speeds as speed (speed)}
              <tr>
                <th scope="row" class="muted">Speed {speed}</th>
                {#each { length: joints } as _, joint}
                  <td class={{ none: card.speed_chart[speed][joint] === undefined }}>{card.speed_chart[speed][joint] ?? ''}</td>
                {/each}
              </tr>
            {/each}
          </tbody>
        </table>
        <p class="note muted" id="{id}-chart-note">The most clicks each joint of the maneuver tool may turn at that speed.</p>
      </section>
    </div>
  </div>
</Panel>

<style>
  .card {
    display: grid;
    gap: var(--space-5);
    min-width: 0;
  }

  h2 {
    font-size: var(--text-xl);
    overflow-wrap: anywhere;
  }

  /*
   * The base in the middle, a hull zone on each of its four sides; a zone with any other name
   * (none in today's catalog) in a fifth row below.
   */
  .diagram {
    display: grid;
    grid-template-areas:
      'front front front'
      'left base right'
      'rear rear rear';
    grid-template-columns: var(--zone-width) auto var(--zone-width);
    flex: none;
    align-items: center;
    justify-content: center;
    margin-inline: auto;
    gap: var(--space-3) var(--space-4);
  }

  .base {
    grid-area: base;
    display: grid;
    place-items: center;
  }

  .zone {
    display: flex;
    align-items: center;
    gap: var(--space-2);
    min-width: 0;
  }

  .zone-front {
    grid-area: front;
    justify-self: center;
  }

  .zone-rear {
    grid-area: rear;
    justify-self: center;
  }

  .others {
    grid-row: 4;
    grid-column: 1 / -1;
    display: flex;
    flex-wrap: wrap;
    justify-content: center;
    gap: var(--space-3) var(--space-4);
  }

  .zone-left {
    grid-area: left;
    flex-direction: column;
    align-items: flex-end;
    text-align: right;
  }

  .zone-right {
    grid-area: right;
    flex-direction: column;
    align-items: flex-start;
  }

  .zone-left :global(.dice) {
    align-items: flex-end;
  }

  .zone-left :global(.group) {
    flex-direction: row-reverse;
  }

  .where {
    font-family: var(--font-display);
    font-size: var(--text-xs);
    letter-spacing: var(--tracking-label);
  }

  /* A hexagon with an edge: the outer layer shows through as the edge. */
  .shield,
  .hex.small {
    display: inline-grid;
    flex: none;
    place-items: center;
    width: var(--shield-size);
    height: var(--shield-size);
    background: var(--color-accent);
    clip-path: polygon(50% 0, 93% 25%, 93% 75%, 50% 100%, 7% 75%, 7% 25%);
  }

  .shield .hex {
    display: grid;
    place-items: center;
    width: calc(100% - 2 * var(--focus-ring-width));
    height: calc(100% - 2 * var(--focus-ring-width));
    background: var(--color-panel-raised);
    clip-path: polygon(50% 0, 93% 25%, 93% 75%, 50% 100%, 7% 75%, 7% 25%);
    color: var(--color-text);
    font-size: var(--text-md);
    line-height: 1;
  }

  .hex.small {
    width: var(--die-size);
    height: var(--die-size);
  }

  .facts,
  .more {
    display: flex;
    flex-wrap: wrap;
    align-items: flex-start;
    gap: var(--space-5);
  }

  .facts {
    align-items: center;
  }

  .legend {
    display: flex;
    flex-wrap: wrap;
    gap: var(--space-2) var(--space-4);
    margin: 0;
    padding: 0;
    list-style: none;
    font-size: var(--text-sm);
  }

  .legend li {
    display: flex;
    align-items: center;
    gap: var(--space-2);
  }

  .stats {
    display: grid;
    flex: 1 1 var(--stat-width);
    grid-template-columns: repeat(auto-fit, minmax(var(--stat-width), 1fr));
    gap: var(--space-3) var(--space-4);
    margin: 0;
  }

  dt,
  .caption {
    font-family: var(--font-body);
    font-size: var(--text-sm);
    font-weight: var(--weight-body);
    letter-spacing: 0;
  }

  dd {
    margin: 0;
  }

  .value {
    font-size: var(--text-lg);
    font-weight: var(--weight-display-strong);
    line-height: var(--leading-tight);
  }

  .tokens {
    display: flex;
    flex-wrap: wrap;
    gap: var(--space-2);
    margin: var(--space-2) 0 0;
    padding: 0;
    list-style: none;
  }

  .tokens li {
    padding: var(--space-1) var(--space-3);
    border: var(--border-width) solid var(--color-line-strong);
    font-family: var(--font-display);
    font-size: var(--text-sm);
  }

  .chart {
    border-collapse: collapse;
    margin-top: var(--space-2);
    font-size: var(--text-sm);
  }

  .note {
    max-width: var(--column-side-min);
    margin-top: var(--space-2);
    font-size: var(--text-xs);
  }

  .chart th {
    padding: var(--space-1) var(--space-3) var(--space-1) 0;
    font-weight: var(--weight-display);
    text-align: left;
    white-space: nowrap;
  }

  .chart thead th {
    padding: 0 var(--space-1) var(--space-1);
    font-size: var(--text-xs);
    text-align: center;
  }

  .chart tbody td {
    min-width: var(--cell-min);
    padding: var(--space-1) var(--space-2);
    border: var(--border-width) solid var(--color-line-strong);
    text-align: center;
  }

  .chart tbody td.none {
    border-color: transparent;
  }
</style>
