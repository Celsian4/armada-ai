<!--
  The squadrons of the game, beside the table: one row each, by side and by type, with its type in words where its name
  does not say it, the hull it has left and whether it has activated, is engaged or was destroyed, all in words. A row
  is a button: it chooses its squadron, which is then outlined on the table and shown here first, with its state now
  and its card from the catalog. This is the way to name a squadron without a pointer, and while the table takes the
  clicks for a spot; it never answers a decision.

  `showing` is a line of the screen's about why the chosen one is shown (it is attacked, an option points at it).
-->
<script lang="ts">
  import { squadronTypeName } from '../lib/format'
  import type { TablePlayer } from '../lib/table'
  import type { CardInfo, SceneSquadron, SquadronCardInfo } from '../lib/types'
  import { Button } from '../lib/ui'
  import { owned, plain, sentence, shipTitle } from '../lib/wording'
  import PieceButton from './PieceButton.svelte'
  import ShipSilhouette from './ShipSilhouette.svelte'
  import SideMark from './SideMark.svelte'
  import SquadronCard from './SquadronCard.svelte'

  interface Props {
    squadrons: SceneSquadron[]
    /** By player index: how the panel names the owner, and the owner's colour. */
    players: TablePlayer[]
    /** By player index: the side each flies, for the drawings' colour. */
    factions: string[]
    you?: number | null
    /** The one shown: an option points at it, or it is the chosen one. */
    shown?: SceneSquadron | null
    /** The chosen one's uid: its row is pressed. */
    selected?: number | null
    onselect: (uid: number) => void
    /** The catalog's card of the one shown; null until it has come. */
    card?: SquadronCardInfo | null
    /** All the catalog's cards, for the words of a squadron's type. */
    cards?: readonly CardInfo[] | null
    showing?: string | null
    /** Bring the one shown into the middle of the table. */
    onfind?: () => void
  }

  let {
    squadrons, players, factions, you = null, shown = null, selected = null, onselect, card = null, cards = null,
    showing = null, onfind,
  }: Props = $props()

  const uid = $props.id()

  const nameOf = (owner: number) => players[owner]?.name ?? `Player ${owner + 1}`

  /** The reader's own side first; in each side, those of a type together. */
  const sides = $derived(
    [...new Set(squadrons.map((one) => one.owner))]
      .sort((one, other) => Number(other === you) - Number(one === you) || one - other)
      .map((owner) => ({
        owner,
        name: owner === you ? 'Your squadrons' : sentence(owned(nameOf(owner), 'squadrons')),
        rows: squadrons
          .filter((one) => one.owner === owner)
          .sort((one, other) => one.type.localeCompare(other.type) || one.number - other.number),
      })),
  )

  const typeOf = (one: SceneSquadron) => squadronTypeName(one, cards)

  function stateOf(one: SceneSquadron): string {
    if (one.destroyed) return 'Destroyed'
    const parts = [`Hull ${one.hull} of ${one.max_hull}`]
    if (one.activated) parts.push('Activated')
    if (one.engaged.length) parts.push('Engaged')
    return parts.join(', ')
  }
  const engagedWith = $derived((shown?.engaged ?? []).map((one) => shipTitle({ ships: [], squadrons }, one)).join(', '))
</script>

<section class="squadrons" aria-label="Squadrons">
  {#if shown}
    <div class="shown" data-panel-squadron={shown.uid}>
      {#if showing}<p class="showing" data-showing>{showing}</p>{/if}
      <div class="head">
        <div>
          <h2>{shown.title}</h2>
          {#if typeOf(shown)}<p class="small muted" data-type>{typeOf(shown)}</p>{/if}
        </div>
        {#if onfind && !shown.destroyed}
          <Button size="small" variant="quiet" onclick={onfind}>Find on table</Button>
        {/if}
      </div>
      <p class="facts">
        <span class="owner">
          <SideMark player={shown.owner} tone={players[shown.owner]?.tone ?? 'plain'} />{shown.owner === you
            ? 'Your squadron'
            : sentence(owned(nameOf(shown.owner), 'squadron'))}
        </span>
        {#if shown.destroyed}
          <strong class="destroyed">Destroyed</strong>
        {:else}
          <span><span class="muted">Hull</span> <span class="number">{shown.hull} of {shown.max_hull}</span></span>
          {#if shown.activated}<span class="muted">Activated this round</span>{/if}
        {/if}
      </p>
      {#if engagedWith}<p class="small">Engaged with {engagedWith}.</p>{/if}
      {#if shown.tokens.length && !shown.destroyed}
        <p class="small" data-tokens>
          Defense tokens: {shown.tokens.map(([name, state]) => `${plain(name)} (${plain(state)})`).join(', ')}.
        </p>
      {/if}
      {#if card}<SquadronCard {card} {cards} />{/if}
    </div>
  {/if}

  {#each sides as side (side.owner)}
    <div class="fleet">
      <h3 class="label caption" id="{uid}-{side.owner}">
        <SideMark player={side.owner} tone={players[side.owner]?.tone ?? 'plain'} />{side.name}
      </h3>
      <ul aria-labelledby="{uid}-{side.owner}">
        {#each side.rows as one (one.uid)}
          <li class={{ gone: one.destroyed }} data-squadron-row={one.uid}>
            <PieceButton pressed={selected === one.uid} onclick={() => onselect(one.uid)}>
              {#snippet drawing()}
                <ShipSilhouette card={{ kind: 'squadron', type: one.type, faction: factions[one.owner] ?? '' }} />
              {/snippet}
              <span class="name">{one.title}</span>{' '}
              {#if typeOf(one)}<span class="state" data-type>{typeOf(one)}</span>{' '}{/if}
              <span class="state">{stateOf(one)}</span>
            </PieceButton>
          </li>
        {/each}
      </ul>
    </div>
  {/each}
</section>

<style>
  .squadrons,
  .shown,
  .fleet {
    display: grid;
    gap: var(--space-2);
    min-width: 0;
  }

  .squadrons {
    gap: var(--space-4);
  }

  .showing {
    color: var(--color-accent);
    font-family: var(--font-display);
    font-size: var(--text-sm);
  }

  .head {
    display: flex;
    align-items: center;
    justify-content: space-between;
    gap: var(--space-2);
  }

  .head :global(.button) {
    flex: none;
    white-space: nowrap;
  }

  h2 {
    font-size: var(--text-md);
    overflow-wrap: anywhere;
  }

  .facts {
    display: flex;
    flex-wrap: wrap;
    gap: var(--space-1) var(--space-3);
    font-size: var(--text-sm);
  }

  .owner,
  .caption {
    display: inline-flex;
    align-items: center;
    gap: var(--space-1);
  }

  .destroyed {
    color: var(--color-alert);
  }

  .small {
    font-size: var(--text-sm);
  }

  ul {
    display: grid;
    grid-template-columns: repeat(auto-fill, minmax(min(100%, var(--squadron-row-width)), 1fr));
    gap: var(--space-1);
    margin: 0;
    padding: 0;
    list-style: none;
  }

  .name {
    color: var(--color-text);
  }

  .state {
    font-family: var(--font-body);
    font-size: var(--text-xs);
  }

  /* Said in words as well. */
  .gone {
    opacity: var(--opacity-disabled);
  }

  .gone .name {
    text-decoration: line-through;
  }

  @media (pointer: coarse) {
    .head :global(.button.small) {
      --height: var(--control-height);
    }
  }
</style>
