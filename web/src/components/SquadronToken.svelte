<!--
  One squadron on the table, the round sibling of ShipToken, drawn inside PlayArea's `<g>` in table coordinates
  (millimetres): its base with the drawing of its type (lib/art.ts) laid over it. A type nobody has drawn yet is
  its base with the type's initials.

  A squadron has no facing in the rules, so everything on the base stands upright for whoever looks: PlayArea
  gives the turn that does it as `--table-upright`, for a ghost among its overlays too.

  In a game `hull` and `maxHull` show the hull it has left, as a number and as the part of the rim that is
  thick; `activated` puts a tick on it. All of it grows as the player looks closer. The table says the same in
  words (PlayArea's labels): nothing here is told by its colour alone.

  `ghost` is a squadron that is not down yet: dashed and in the maneuver colour, never a side's; `outside` (a ghost
  where it may not go) is red, dotted and hollow, and whoever sets it says so in words.
-->
<svelte:options namespace="svg" />

<script lang="ts">
  import { SQUADRON_TOKEN } from '../config'
  import { ART_BOX, squadronArtFor } from '../lib/art'
  import { typeInitials } from '../lib/format'
  import type { Tone } from '../lib/table'
  import type { Point } from '../lib/types'

  interface Props {
    /** The type of squadron, which its drawing goes by. */
    type: string
    centre: Point
    /** The base's, in millimetres. */
    radius: number
    tone?: Tone
    /** The hull points left, and all it has; without them (before the game) no hull is shown. */
    hull?: number
    maxHull?: number
    activated?: boolean
    ghost?: boolean
    outside?: boolean
  }

  let {
    type, centre, radius, tone = 'plain', hull, maxHull, activated = false, ghost = false, outside = false,
  }: Props = $props()

  const art = $derived(squadronArtFor({ type }))
  const badge = $derived(radius * SQUADRON_TOKEN.badgeRadius)
  const aside = $derived(radius * SQUADRON_TOKEN.badgeAside)
</script>

<g class={['token', `tone-${tone}`, { ghost, outside, activated }]} transform="translate({centre[0]} {centre[1]})">
  <circle class="base" r={radius} />
  <g class="upright">
    {#if hull && maxHull}
      <circle class="rim" r={radius} pathLength={maxHull} stroke-dasharray="{hull} {maxHull - hull}" transform="rotate(-90)" />
    {/if}
    {#if art}
      <g class="art" transform="scale({radius / ART_BOX.squadron.radius})">
        <path class="hull" d={art.hull} />
        {#each art.raised as deck (deck)}<path class="deck" d={deck} />{/each}
        <path class="recess" d={art.recess} />
        <path class="glow" d={art.glow} />
      </g>
    {:else}
      <text class="initials" data-initials font-size={radius * SQUADRON_TOKEN.initials}>{typeInitials(type)}</text>
    {/if}
    {#if hull !== undefined}
      <g class="badge" transform="translate({aside} {aside})">
        <circle r={badge} />
        <text data-hull font-size={badge * SQUADRON_TOKEN.badgeText}>{hull}</text>
      </g>
    {/if}
    {#if activated}
      <g class="badge" data-activated transform="translate({-aside} {aside})">
        <circle r={badge} />
        <path d="M-0.5 0 L-0.1 0.4 L0.5 -0.4" transform="scale({badge})" />
      </g>
    {/if}
  </g>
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

  .outside {
    --tone: var(--color-alert);
  }

  .upright {
    transform: var(--table-upright, none);
  }

  /* On the ground first: a squadron may stand where the table's own lines run, and its drawing is small. */
  .base {
    fill: color-mix(in srgb, var(--tone) calc(var(--table-base-opacity) * 100%), var(--color-table));
    stroke: var(--tone);
    stroke-width: var(--table-line-width);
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

  .rim {
    fill: none;
    stroke: var(--tone);
    stroke-width: var(--squadron-rim);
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

  .ghost .art,
  .activated .art {
    opacity: var(--table-ghost-opacity);
  }

  text {
    fill: var(--color-text);
    font-family: var(--font-display);
    font-weight: var(--weight-display-strong);
    text-anchor: middle;
    dominant-baseline: central;
  }

  .badge circle {
    fill: var(--color-ground);
    stroke: var(--tone);
    stroke-width: var(--table-line-width-thin);
    vector-effect: non-scaling-stroke;
  }

  .badge path {
    fill: none;
    stroke: var(--color-text);
    stroke-width: var(--table-line-width);
    stroke-linecap: round;
    stroke-linejoin: round;
    vector-effect: non-scaling-stroke;
  }
</style>
