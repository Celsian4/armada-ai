<!--
  A ship or a squadron drawn from above on its base. A ship's base is the card's `base_mm` at the
  theme's scale for `size` (one length per millimetre for every ship, so a larger base is drawn
  larger); a squadron's is round and has a size of its own in the theme (every one has the same base,
  which its card does not give; at the ships' scale nothing could be made out on it). The drawing
  from lib/art.ts is laid over it. What nobody has drawn yet is its base outline with, in HTML over
  the SVG and never SVG text, a ship's name or the initials of a squadron's type.

  The drawing is decoration: whoever uses it names the ship in text beside it.
-->
<script lang="ts">
  import { sideColour } from '../config'
  import { ART_BOX, artFor, squadronArtFor } from '../lib/art'
  import { typeInitials } from '../lib/format'
  import type { ShipCardInfo, SquadronCardInfo } from '../lib/types'

  interface Props {
    card:
      | Pick<ShipCardInfo, 'kind' | 'name' | 'faction' | 'base_mm' | 'art'>
      | Pick<SquadronCardInfo, 'kind' | 'faction' | 'type'>
    /** Which of the theme's scales to draw at. */
    size?: 'row' | 'card'
  }

  let { card, size = 'row' }: Props = $props()

  const round = $derived(card.kind === 'squadron')
  const art = $derived(card.kind === 'squadron' ? squadronArtFor(card) : artFor(card))
  const standsIn = $derived(card.kind === 'squadron' ? typeInitials(card.type) : card.name)
  /** The base: a ship's in millimetres, a squadron's in the units of its drawing. */
  const [width, length] = $derived(
    card.kind === 'squadron' ? [2 * ART_BOX.squadron.radius, 2 * ART_BOX.squadron.radius] : card.base_mm,
  )
  /** The drawing's box onto the base. */
  const fit = $derived(
    round ? undefined : `scale(${width / 2 / ART_BOX.ship.halfWidth} ${length / 2 / ART_BOX.ship.halfLength})`,
  )
</script>

<span class={['silhouette', size, { round }]} style:--tone={sideColour(card.faction)} style:--base-width={width} style:--base-length={length}>
  <svg viewBox="{-width / 2} {-length / 2} {width} {length}" aria-hidden="true" focusable="false">
    {#if round}
      <circle class="base" r={width / 2} />
    {:else}
      <rect class="base" x={-width / 2} y={-length / 2} {width} height={length} />
    {/if}
    {#if art}
      <g transform={fit}>
        <path class="hull" d={art.hull} />
        {#each art.raised as deck, index (index)}<path class="deck" d={deck} />{/each}
        <path class="recess" d={art.recess} />
        <path class="lines" d={art.lines} />
        <path class="glow" d={art.glow} />
      </g>
    {/if}
  </svg>
  {#if !art}<span class="name">{standsIn}</span>{/if}
</span>

<style>
  .silhouette {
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

  .round {
    width: var(--squadron-size-row);
    height: var(--squadron-size-row);
  }

  .round.card {
    width: var(--squadron-size-card);
    height: var(--squadron-size-card);
  }

  svg {
    display: block;
    width: 100%;
    height: 100%;
    overflow: visible;
  }

  /* --tone is the side's colour (`sideColour`), set on the element. */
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
