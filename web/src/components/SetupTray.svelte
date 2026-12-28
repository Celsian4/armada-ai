<!--
  Setup's tray: what the player still has to place and may choose from, their next ship and their squadrons, one
  button per card with how many of it are left. The chosen one is pressed (`aria-pressed`) as well as lit. What cannot be taken
  now stays in the page and says so with `aria-disabled`, as every control of setup does (screens/Setup.svelte).
-->
<script lang="ts">
  import type { SquadronCardInfo } from '../lib/types'
  import ShipSilhouette from './ShipSilhouette.svelte'

  interface Props {
    /** The next ship's name; null when every ship is down. */
    ship: string | null
    /** The squadrons still to place, one for each card. */
    squadrons: { card: string; name: string; type: string; count: number }[]
    /** The player's side, for the drawings. */
    faction: SquadronCardInfo['faction']
    /** What is being placed: `ship`, or a squadron by its card; null while it is not the player's turn. */
    chosen: 'ship' | { squadron: string } | null
    shipOff: boolean
    squadronsOff: boolean
    /** The card of a squadron, or null for the ship. */
    onpick: (squadron: string | null) => void
  }

  let { ship, squadrons, faction, chosen, shipOff, squadronsOff, onpick }: Props = $props()
  const isChosen = (card: string) => typeof chosen === 'object' && chosen?.squadron === card
</script>

<div class="tray" role="group" aria-label="What to place">
  {#if ship !== null}
    <button type="button" class="piece" aria-pressed={chosen === 'ship'} aria-disabled={shipOff} onclick={() => !shipOff && onpick(null)}>
      <span class="name">{ship}</span>
    </button>
  {/if}
  {#each squadrons as { card, name, type, count } (card)}
    <button
      type="button"
      class="piece"
      aria-pressed={isChosen(card)}
      aria-disabled={squadronsOff}
      onclick={() => !squadronsOff && onpick(card)}
    >
      <ShipSilhouette card={{ kind: 'squadron', type, faction }} />
      <span class="name"><span class="number">{count} ×</span> {name}</span>
    </button>
  {/each}
</div>

<style>
  .tray {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(var(--tray-piece-min), 1fr));
    gap: var(--space-1);
    width: 100%;
  }

  /* As a ship's tab at the game table. */
  .piece {
    display: flex;
    align-items: center;
    gap: var(--space-2);
    min-width: 0;
    min-height: var(--control-height);
    padding: var(--space-1) var(--space-2);
    border: var(--border-width) solid var(--color-line);
    background: none;
    color: var(--color-text-muted);
    font-family: var(--font-display);
    font-size: var(--text-sm);
    text-align: left;
    cursor: pointer;
  }

  .piece:hover:not([aria-disabled='true']) {
    border-color: var(--color-line-strong);
    color: var(--color-text);
  }

  .piece[aria-pressed='true'] {
    border-color: var(--color-accent);
    background: var(--color-dial);
    color: var(--color-text);
  }

  .piece[aria-disabled='true'] {
    opacity: var(--opacity-disabled);
    cursor: default;
  }

  .name {
    min-width: 0;
    overflow-wrap: anywhere;
  }
</style>
