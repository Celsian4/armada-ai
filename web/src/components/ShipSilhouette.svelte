<!--
  A ship (or squadron) drawn from above on its base. The base is the card's `base_mm` at the
  theme's scale for `size` (one length per millimetre for every ship, so a larger base is drawn
  larger), and the drawing from lib/art.ts is laid over it. A card nobody has drawn yet shows its
  base outline and its name (HTML over the SVG, never SVG text).

  The drawing is decoration: whoever uses it names the ship in text beside it.
-->
<script lang="ts">
  import { SIDE_TONES } from '../config'
  import { ART_BOX, artFor } from '../lib/art'
  import type { CardInfo } from '../lib/types'

  interface Props {
    card: Pick<CardInfo, 'id' | 'name' | 'kind' | 'faction' | 'base_mm'>
    /** Which of the theme's scales to draw at. */
    size?: 'row' | 'card'
  }

  let { card, size = 'row' }: Props = $props()

  const art = $derived(artFor(card))
  const round = $derived(card.kind === 'squadron')
  const width = $derived(card.base_mm[0])
  const length = $derived(round ? card.base_mm[0] : card.base_mm[1])
  // The art's box onto the base, in millimetres.
  const fit = $derived(
    round
      ? `scale(${width / 2 / ART_BOX.squadron.radius})`
      : `scale(${width / 2 / ART_BOX.ship.halfWidth} ${length / 2 / ART_BOX.ship.halfLength})`,
  )
  const tone = $derived(SIDE_TONES[card.faction] ?? 'plain')
</script>

<span class="silhouette {size} tone-{tone}" style:--base-width={width} style:--base-length={length}>
  <svg viewBox="{-width / 2} {-length / 2} {width} {length}" aria-hidden="true" focusable="false">
    {#if round}
      <circle class="base" r={width / 2} />
    {:else}
      <rect class="base" x={-width / 2} y={-length / 2} {width} height={length} />
    {/if}
    {#if art}
      <g transform={fit}>
        <path class="hull" d={art.hull} />
        {#each art.raised as deck (deck)}<path class="deck" d={deck} />{/each}
        <path class="recess" d={art.recess} />
        <path class="lines" d={art.lines} />
        <path class="glow" d={art.glow} />
      </g>
    {/if}
  </svg>
  {#if !art}<span class="name">{card.name}</span>{/if}
</span>

<style>
  .silhouette {
    --tone: var(--color-accent);
    --mm: var(--ship-mm-row);
    position: relative;
    display: inline-block;
    flex: none;
    width: calc(var(--base-width) * var(--mm));
    height: calc(var(--base-length) * var(--mm));
  }

  .card {
    --mm: var(--ship-mm-card);
  }

  .tone-empire {
    --tone: var(--color-empire);
  }

  .tone-rebels {
    --tone: var(--color-rebels);
  }

  svg {
    display: block;
    width: 100%;
    height: 100%;
    overflow: visible;
  }

  .base {
    fill: var(--color-ground);
    stroke: var(--tone);
    stroke-width: var(--border-width);
    vector-effect: non-scaling-stroke;
  }

  .hull {
    fill: var(--tone);
  }

  .deck {
    fill: var(--color-text);
    fill-opacity: var(--ship-deck-opacity);
    stroke: var(--color-ground);
    stroke-opacity: var(--ship-line-opacity);
    stroke-width: var(--border-width);
    vector-effect: non-scaling-stroke;
  }

  .recess {
    fill: var(--color-ground);
    fill-opacity: var(--ship-recess-opacity);
  }

  .lines {
    fill: none;
    stroke: var(--color-ground);
    stroke-opacity: var(--ship-line-opacity);
    stroke-width: var(--border-width);
    vector-effect: non-scaling-stroke;
  }

  .glow {
    fill: var(--color-engine-glow);
  }

  /* In a list row the drawing is too small for its thin lines: the outline and decks carry it. */
  .row .lines {
    display: none;
  }

  .row .deck {
    stroke: none;
  }

  .name {
    position: absolute;
    inset: 0;
    display: grid;
    place-items: center;
    padding: var(--space-1);
    overflow: hidden;
    color: var(--color-text);
    font-family: var(--font-display);
    font-size: var(--text-xs);
    line-height: var(--leading-tight);
    text-align: center;
    overflow-wrap: anywhere;
  }
</style>
