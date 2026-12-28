<!--
  The detail card of one squadron, the sibling of ShipCard, every number from the catalog: its type's drawing on its
  round base, its speed and hull, its dice against squadrons and against ships, its defense tokens, and each keyword
  with its number and what it does in the server's words. A keyword the rules do not play yet says so. A squadron with
  a name of its own says its type under it.
-->
<script lang="ts">
  import { SIDE_TONES, TEXT } from '../config'
  import { squadronTypeName, titled } from '../lib/format'
  import type { CardInfo, SquadronCardInfo } from '../lib/types'
  import { Panel } from '../lib/ui'
  import Dice from './Dice.svelte'
  import ShipSilhouette from './ShipSilhouette.svelte'

  interface Props {
    card: SquadronCardInfo
    /** What the page calls the card's side (the server's name for it); the card's own word when not given. */
    side?: string
    /** The catalog's cards, for the words of its type. */
    cards?: readonly CardInfo[] | null
  }

  let { card, side = card.faction, cards = null }: Props = $props()
  const id = $props.id()
  const type = $derived(squadronTypeName(card, cards))
</script>

<Panel tone={SIDE_TONES[card.faction] ?? 'plain'} as="article">
  <div class="card">
    <header>
      <h2>{card.name}</h2>
      <p class="muted">
        {type ? `${type} · ` : ''}{card.unique ? 'Unique squadron' : 'Squadron'} · {card.points} points · {side}
      </p>
    </header>

    <div class="facts">
      <ShipSilhouette {card} size="card" />
      <dl class="stats">
        <div>
          <dt class="muted">Speed</dt>
          <dd class="number value">{card.speed}</dd>
        </div>
        <div>
          <dt class="muted">Hull</dt>
          <dd class="number value">{card.hull}</dd>
        </div>
        <div>
          <dt class="muted">Against squadrons</dt>
          <dd><Dice counts={card.anti_squadron} colors={card.dice_colors} /></dd>
        </div>
        <div>
          <dt class="muted">Against ships</dt>
          <dd><Dice counts={card.battery} colors={card.dice_colors} /></dd>
        </div>
      </dl>
    </div>

    <section>
      <h3 class="caption muted" id="{id}-tokens">Defense tokens</h3>
      {#if card.defense_tokens.length}
        <ul class="tokens" aria-labelledby="{id}-tokens">
          {#each card.defense_tokens as token, index (index)}<li>{titled(token)}</li>{/each}
        </ul>
      {:else}
        <p>None</p>
      {/if}
    </section>

    <section>
      <h3 class="caption muted" id="{id}-keywords">Keywords</h3>
      {#if card.keywords.length}
        <ul class="keywords" aria-labelledby="{id}-keywords">
          {#each card.keywords as keyword (keyword.name)}
            <li>
              <strong class="keyword">{keyword.title}{keyword.value === null ? '' : ` ${keyword.value}`}</strong>
              <p>{keyword.help}</p>
              {#if !keyword.works}<p class="muted">{TEXT.keywordNotYet}</p>{/if}
            </li>
          {/each}
        </ul>
      {:else}
        <p>None</p>
      {/if}
    </section>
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

  .facts {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: var(--space-5);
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

  .keywords {
    display: grid;
    gap: var(--space-3);
    margin: var(--space-2) 0 0;
    padding: 0;
    list-style: none;
  }

  .keyword {
    font-family: var(--font-display);
    font-weight: var(--weight-display-strong);
  }
</style>
