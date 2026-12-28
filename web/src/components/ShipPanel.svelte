<!--
  One ship, as the reader may know it: what it is called (with its class and number under a name its
  player gave it), whose it is, speed, hull, shields by hull zone drawn
  around the ship, defense tokens, command tokens, raid tokens (commands it cannot resolve now), damage
  cards, the dial it revealed and its
  stack of set dials. All of this is the scene's own ship, its card's numbers included (`hull`,
  `max_shields`); the drawing is fitted to the base the scene sends, in its side's colour (`faction`).
  Only what a face-up damage card does (`DamageCard`) is the catalog's (`cards`).
  An opponent's ship shows its public state the same way; its dials are the server's `null`, so
  they are drawn face down and counted, never named.

  `showing` is a line of the screen's about why this ship is in the panel when it is not the one
  chosen in the tabs (the defender of an attack, the ship an option points at).
-->
<script lang="ts">
  import { commandLabel } from '../lib/commands'
  import { switchedOff } from '../lib/format'
  import { type TablePlayer, baseSize, poseOf } from '../lib/table'
  import type { DamageCardInfo, FeatureOption, SceneShip } from '../lib/types'
  import { Button } from '../lib/ui'
  import { owned, plain, sentence } from '../lib/wording'
  import DamageCard from './DamageCard.svelte'
  import DialDisc from './DialDisc.svelte'
  import DialStack from './DialStack.svelte'
  import ShipSilhouette from './ShipSilhouette.svelte'
  import SideMark from './SideMark.svelte'

  interface Props {
    ship: SceneShip
    /** What the ship is called: the name its player gave it, or its class and number ("Nebulon-B Escort Frigate 2"). */
    title: string
    /** Its owner as the panel names them, and the owner's colour. */
    owner: TablePlayer
    /** True for the reader's own ship. */
    mine: boolean
    /** The side the owner flies (the lobby's seat), for the drawing's colour; '' when not known. */
    faction?: string
    /** The catalog's damage cards under this game's rules, by the name `faceup` gives them; null until it has come. */
    cards?: Record<string, DamageCardInfo> | null
    /** The game's switches (the lobby's settings). */
    features?: Record<string, boolean>
    /** The rules' switches, for their names (the server's options); without them their own words are used. */
    switches?: FeatureOption[]
    /** Why this ship is shown, when it is not the one chosen in the tabs; said before everything else. */
    showing?: string | null
    id: string
    /** The id of the tab this panel belongs to. */
    labelledby: string
    /** Bring the ship into the middle of the table. */
    onfind?: () => void
  }

  let {
    ship, title, owner, mine, faction = '', cards = null, features = {}, switches = [], showing = null,
    id, labelledby, onfind,
  }: Props = $props()

  /** The ship as `ShipSilhouette` draws one: its card's drawing on a base of the size the scene's outline has. */
  const drawn = $derived.by(() => {
    const size = baseSize(ship.base, poseOf(ship).headingDeg)
    return { id: ship.card_id, art: ship.art, name: ship.name, kind: 'ship' as const, faction, base_mm: [size.width, size.length] as [number, number] }
  })
  /** Each hull zone's most shields, from the ship's card. */
  const most = $derived(new Map(ship.max_shields ?? []))

  /** A ship has taken one damage card per point of hull it has lost. */
  const damage = $derived(ship.faceup.length + ship.facedown_count)
  /** Where each hull zone's shields are drawn around the ship; a zone the page does not know is listed under them. */
  const PLACES = ['front', 'left', 'right', 'rear']
  const placed = $derived(ship.shields.filter(([zone]) => PLACES.includes(zone)))
  const loose = $derived(ship.shields.filter(([zone]) => !PLACES.includes(zone)))
</script>

<div class="ship" role="tabpanel" {id} aria-labelledby={labelledby} tabindex="-1" data-panel-ship={ship.uid}>
  {#if showing}<p class="showing" data-showing>{showing}</p>{/if}
  <div class="head">
    <div class="title">
      <h2>{title}</h2>
      {#if ship.given_name}<p class="small muted">{ship.class_title}</p>{/if}
    </div>
    {#if onfind && !ship.destroyed}<Button size="small" variant="quiet" onclick={onfind}>Find on table</Button>{/if}
  </div>
  <p class="facts">
    <span class="owner"><SideMark player={ship.owner} tone={owner.tone} />{mine ? 'Your ship' : sentence(owned(owner.name, 'ship'))}</span>
    {#if ship.destroyed}<strong class="destroyed">Destroyed</strong>{/if}
    <span><span class="muted">Speed</span> <span class="number">{ship.speed}</span></span>
    {#if typeof ship.hull === 'number'}
      <span><span class="muted">Hull</span> <span class="number">{Math.max(ship.hull - damage, 0)} of {ship.hull}</span></span>
    {:else}
      <span><span class="muted">Damage cards</span> <span class="number">{damage}</span></span>
    {/if}
    {#if ship.activated && !ship.destroyed}<span class="muted">Activated this round</span>{/if}
  </p>

  <div class="body">
    <div class="shields" role="group" aria-label="Shields by hull zone">
      {#each placed as [zone, value] (zone)}
        <div class="shield at-{zone}" data-shield={zone}>
          <span class="zone">{sentence(zone)}</span>
          <span class={['number', 'value', { down: value === 0 }]}>
            {value}{#if most.has(zone)}<span class="of"><span class="visually-hidden"> of </span><span aria-hidden="true">/</span>{most.get(zone)}</span>{/if}
          </span>
        </div>
      {/each}
      <div class="hull-art">
        <ShipSilhouette card={drawn} size="row" />
      </div>
    </div>

    <div class="lists">
      {#each loose as [zone, value] (zone)}
        <p class="small" data-shield={zone}><span class="muted">{sentence(plain(zone))} shields</span> <span class="number">{value}</span></p>
      {/each}

      <div>
        <span class="label" id="{id}-tokens">Defense tokens</span>
        {#if ship.tokens.length}
          <ul class="chips" aria-labelledby="{id}-tokens">
            {#each ship.tokens as [name, state], index (index)}
              <li class={['chip', { spent: state !== 'ready' }]}>
                {sentence(plain(name))}{#if state !== 'ready'}<span class="state">{' '}({plain(state)})</span>{/if}
              </li>
            {/each}
          </ul>
        {:else}
          <p class="small muted">None left.</p>
        {/if}
      </div>

      {#if ship.command_tokens.length}
        <div>
          <span class="label" id="{id}-commands">Command tokens</span>
          <ul class="chips" aria-labelledby="{id}-commands">
            {#each ship.command_tokens as command, index (index)}<li class="chip">{commandLabel(command)}</li>{/each}
          </ul>
        </div>
      {/if}

      {#if ship.raid_tokens?.length}
        <div data-raid-tokens>
          <span class="label" id="{id}-raids">Raid tokens</span>
          <ul class="chips" aria-labelledby="{id}-raids">
            {#each ship.raid_tokens as command, index (index)}<li class="chip hurt">{commandLabel(command)}</li>{/each}
          </ul>
          <p class="small muted">
            It cannot resolve
            {ship.raid_tokens.length === 1 ? 'that command until it is' : 'those commands until they are'} cleared.
          </p>
        </div>
      {/if}

      {#if damage > 0}
        <div>
          <span class="label" id="{id}-damage">Damage cards</span>
          <ul class="chips" aria-labelledby="{id}-damage">
            {#each ship.faceup as card, index (index)}
              {const info = $derived(cards?.[card] ?? null)}
              <DamageCard name={sentence(plain(card))} card={info} off={switchedOff(info, features, switches)} />
            {/each}
            {#if ship.facedown_count}<li class="chip hurt">{ship.facedown_count} face down</li>{/if}
          </ul>
        </div>
      {/if}
    </div>
  </div>

  {#if !ship.destroyed}
    <div class="dials">
      <span class="label">Command dials</span>
      {#if ship.revealed_dial !== null}
        <p class="revealed">
          <DialDisc command={ship.revealed_dial} lit />
          <span><span class="muted">Revealed:</span> {commandLabel(ship.revealed_dial)}</span>
        </p>
      {/if}
      <DialStack dials={ship.dials} count={ship.dial_count} />
      {#if ship.dial_count > 0}
        <p class="small muted">
          {#if mine}
            Only you can see your dials. The next one is revealed when the ship activates.
          {:else}
            {ship.dial_count} {ship.dial_count === 1 ? 'dial' : 'dials'}, face down until the ship activates.
          {/if}
        </p>
      {/if}
    </div>
  {/if}
</div>

<style>
  .ship {
    display: grid;
    gap: var(--space-2);
  }

  /* Why this ship is in the panel: said first, in the interface's own colour. */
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

  .title {
    min-width: 0;
  }

  h2 {
    font-size: var(--text-md);
    overflow-wrap: anywhere;
  }

  .head :global(.button) {
    flex: none;
    white-space: nowrap;
  }

  .facts {
    display: flex;
    flex-wrap: wrap;
    gap: var(--space-1) var(--space-3);
    font-size: var(--text-sm);
  }

  .owner {
    display: inline-flex;
    align-items: center;
    gap: var(--space-1);
  }

  .destroyed {
    color: var(--color-alert);
  }

  .body {
    display: flex;
    flex-wrap: wrap;
    align-items: flex-start;
    gap: var(--space-3) var(--space-4);
  }

  /* The four hull zones around the ship, front at the top as on its card. */
  .shields {
    display: grid;
    flex: none;
    grid-template: 'a front b' auto 'left ship right' 1fr 'c rear d' auto / 1fr auto 1fr;
    align-items: center;
    justify-items: center;
    gap: var(--space-1);
    width: var(--shield-box);
  }

  .at-front {
    grid-area: front;
  }

  .at-left {
    grid-area: left;
  }

  .at-right {
    grid-area: right;
  }

  .at-rear {
    grid-area: rear;
  }

  .hull-art {
    grid-area: ship;
    display: grid;
  }


  .shield {
    display: grid;
    justify-items: center;
    line-height: var(--leading-tight);
  }

  .zone {
    color: var(--color-text-muted);
    font-family: var(--font-display);
    font-size: var(--text-xs);
    letter-spacing: var(--tracking-label);
  }

  .value {
    color: var(--color-accent);
    font-size: var(--text-lg);
    font-weight: var(--weight-display-strong);
  }

  /* No shields left in the zone: the number says so; the colour only supports it. */
  .value.down {
    color: var(--color-alert);
  }

  .of {
    color: var(--color-text-muted);
    font-size: var(--text-xs);
    font-weight: var(--weight-display);
  }

  .lists {
    display: grid;
    flex: 1 1 var(--stat-width);
    gap: var(--space-2);
    min-width: 0;
  }

  .chips {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: var(--space-1);
    margin: var(--space-1) 0 0;
    padding: 0;
    list-style: none;
  }

  .chip {
    padding: 0 var(--space-2);
    border: var(--border-width) solid var(--color-line-strong);
    font-size: var(--text-sm);
  }

  .chip.spent {
    border-style: dashed;
    color: var(--color-text-muted);
  }

  .chip.hurt {
    border-color: var(--color-alert);
  }

  .dials {
    display: grid;
    gap: var(--space-2);
    padding-top: var(--space-2);
    border-top: var(--border-width) solid var(--color-line);
  }

  .revealed {
    display: flex;
    align-items: center;
    gap: var(--space-2);
    font-size: var(--text-sm);
  }

  .small {
    font-size: var(--text-sm);
  }
</style>
