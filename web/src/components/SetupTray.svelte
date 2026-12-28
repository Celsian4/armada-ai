<!--
  Setup's tray: what the player still has to place and may choose from, their next ship and their squadrons, one
  button per card with how many of it are left.
-->
<script lang="ts">
  import type { SquadronCardInfo } from '../lib/types'
  import PieceButton from './PieceButton.svelte'
  import ShipSilhouette from './ShipSilhouette.svelte'

  interface Props {
    /** The next ship's name; null when every ship is down. */
    ship: string | null
    /** The squadrons still to place, one for each card; `typeName` where its name does not say its type. */
    squadrons: { card: string; name: string; type: string; typeName: string | null; count: number }[]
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
    <PieceButton pressed={chosen === 'ship'} off={shipOff} onclick={() => onpick(null)}>{ship}</PieceButton>
  {/if}
  {#each squadrons as { card, name, type, typeName, count } (card)}
    <PieceButton pressed={isChosen(card)} off={squadronsOff} onclick={() => onpick(card)}>
      {#snippet drawing()}<ShipSilhouette card={{ kind: 'squadron', type, faction }} />{/snippet}
      <span><span class="number">{count} ×</span> {name}{typeName ? ` (${typeName})` : ''}</span>
    </PieceButton>
  {/each}
</div>

<style>
  .tray {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(var(--tray-piece-min), 1fr));
    gap: var(--space-1);
    width: 100%;
  }
</style>
