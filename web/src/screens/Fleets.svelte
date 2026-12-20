<!--
  Fleet building: pick a side, add ships from the catalog against the game's points limit, look at
  any ship's card, and say "ready". The other player's fleet is hidden until setup: their panel
  shows only what the lobby message gives (side, number of ships, points, ready).

  The server holds the fleet and decides what is legal. Every change is sent whole as `fleet`
  at once; what is wrong with the fleet (`problems`) and whether "ready" was taken are the
  server's. This page keeps its own copy only so that a second click before the server's answer
  to the first is not lost: once the server holds what was last sent (or refuses it, or the
  connection opens anew), the page shows the server's fleet again.
-->
<script lang="ts">
  import { untrack } from 'svelte'

  import ShipCard from '../components/ShipCard.svelte'
  import PointsBar from '../components/PointsBar.svelte'
  import RemovePlayer from '../components/RemovePlayer.svelte'
  import ShipSilhouette from '../components/ShipSilhouette.svelte'
  import { SIDE_TONES, TEXT } from '../config'
  import { api } from '../lib/api'
  import type { Connection } from '../lib/connection'
  import { botLabel, factionName, playAreaLabel, sentenceOf, titled } from '../lib/format'
  import { leave } from '../lib/session'
  import type { CardInfo, Catalog, ClientMessage, LobbySeat, Options } from '../lib/types'
  import { Button, ConnectionStatus, Panel } from '../lib/ui'

  let { connection }: { connection: Connection } = $props()
  const { lobby, lastError, status } = $derived(connection)

  // ---- what the server offers (the cards, the sides, the names of rules and bots) ----
  let offered = $state<{ options: Options; catalog: Catalog } | null>(null)
  let offerError = $state<string | null>(null)

  async function askOffer(): Promise<void> {
    offerError = null
    try {
      const [options, catalog] = await Promise.all([api.options(), api.catalog()])
      offered = { options, catalog }
    } catch (error) {
      offerError = sentenceOf(error)
    }
  }
  void askOffer()

  const options = $derived(offered?.options ?? null)
  const rules = $derived(($lobby && offered?.catalog.fleet_rules[$lobby.settings.ruleset]) || null)
  const cardsById = $derived(new Map((offered?.catalog.cards ?? []).map((card) => [card.id, card])))

  // ---- the seats ----
  const me = $derived($lobby?.seats.find((seat) => seat.is_you) ?? null)
  const otherIndex = $derived($lobby ? $lobby.seats.findIndex((seat) => !seat.is_you) : -1)
  const other = $derived($lobby?.seats[otherIndex] ?? null)
  /** A side by the name the server gives it under this game's rules. */
  const sideName = (id: string) => factionName(id, $lobby?.settings.ruleset ?? '', options)
  const seatName = (seat: LobbySeat) => (seat.bot === null ? seat.name : botLabel(seat.bot, options))

  // ---- my side and fleet: the server's, except between sending a change and its answer ----
  let side = $state('')
  let fleet = $state<string[]>([])
  /** The fleet message the server has not answered yet (as text, to compare), or null. */
  let awaited = $state<string | null>(null)
  const asText = (faction: string, cards: readonly string[]) => JSON.stringify([faction, cards])

  $effect(() => {
    if (!me) return
    const held = { side: me.faction, fleet: me.fleet ?? [] }
    const refused = $lastError !== null
    const connected = $status === 'open'
    untrack(() => {
      if (awaited !== null && !refused && connected && asText(held.side, held.fleet) !== awaited) return // an older answer
      awaited = null
      side = held.side
      fleet = [...held.fleet]
    })
  })

  // ---- sending ----
  let notSent = $state(false)
  const connected = $derived($status === 'open')

  function send(message: ClientMessage): boolean {
    connection.clearError()
    notSent = !connection.send(message)
    return !notSent
  }

  function change(faction: string, cards: string[]): void {
    if (!send({ type: 'fleet', faction, cards })) return
    awaited = asText(faction, cards)
    side = faction
    fleet = cards
  }

  // ---- choosing a side (the other side's cards cannot stay, so the fleet starts again) ----
  let switchingTo = $state<string | null>(null)

  function pickSide(faction: string): void {
    if (faction === side) switchingTo = null
    else if (fleet.length) switchingTo = faction
    else change(faction, [])
  }

  function switchSide(): void {
    if (switchingTo !== null) change(switchingTo, [])
    switchingTo = null
  }

  // ---- the catalog and the fleet ----
  const shown = $derived(
    (offered?.catalog.cards ?? []).filter((card) => side !== '' && (!rules?.one_faction || card.faction === side)),
  )
  const countOf = (id: string) => fleet.filter((held) => held === id).length

  function add(card: CardInfo): void {
    change(side, [...fleet, card.id])
  }

  function removeOne(card: CardInfo): void {
    const at = fleet.lastIndexOf(card.id)
    if (at >= 0) change(side, fleet.filter((_, index) => index !== at))
  }

  /** The fleet as lines: each card once, in the order it was first added. */
  const lines = $derived(
    [...new Set(fleet)].map((id) => {
      const card = cardsById.get(id)
      const count = countOf(id)
      return { id, count, name: card?.name ?? id, points: card ? card.points * count : null }
    }),
  )
  // While a change is on its way the server's total is of the older fleet: count the page's copy.
  const points = $derived(
    awaited === null && me ? me.points : fleet.reduce((sum, id) => sum + (cardsById.get(id)?.points ?? 0), 0),
  )

  // ---- the ship whose card is open ----
  let picked = $state('')
  const open = $derived(shown.find((card) => card.id === picked) ?? shown[0] ?? null)

  // ---- ready ----
  const problems = $derived(side && $lobby ? $lobby.problems : [])
  const canBeReady = $derived(connected && side !== '' && fleet.length > 0 && problems.length === 0 && awaited === null)
  const ships = (count: number) => `${count} ${count === 1 ? 'ship' : 'ships'}`
</script>

<main class="fleets">
  <header class="top">
    <div>
      <h1>Build your fleet</h1>
      {#if $lobby}
        <p class="muted">
          Game {$lobby.passcode} ·
          {options?.rulesets.find((r) => r.id === $lobby.settings.ruleset)?.title ?? $lobby.settings.ruleset} ·
          {$lobby.settings.points_limit} points · {playAreaLabel($lobby.settings.play_area, options)}
        </p>
      {/if}
    </div>
    <ConnectionStatus {status} />
  </header>

  {#if $lobby && me}
    <div class="columns">
      <section class="build" aria-label="Your fleet and the ships you can add">
        {#if rules}
          <div class="sides" role="group" aria-label="Your side">
            <span class="muted" aria-hidden="true">Your side</span>
            {#each rules.factions as faction (faction)}
              <span class={['side', `tone-${SIDE_TONES[faction] ?? 'plain'}`, { chosen: faction === side }]}>
                <Button
                  variant={faction === side ? 'primary' : 'secondary'}
                  aria-pressed={faction === side}
                  disabled={!connected}
                  onclick={() => pickSide(faction)}
                >
                  {sideName(faction)}
                </Button>
              </span>
            {/each}
          </div>

          {#if switchingTo !== null}
            <div class="confirm" role="group" aria-label="Switch side">
              <p>Switching to the {sideName(switchingTo)} empties your fleet: its ships cannot fight for the other side.</p>
              <div class="actions">
                <Button variant="primary" disabled={!connected} onclick={switchSide}>Switch to the {sideName(switchingTo)}</Button>
                <Button onclick={() => (switchingTo = null)}>Keep my fleet</Button>
              </div>
            </div>
          {/if}
        {:else if offerError}
          <p class="error">{offerError}</p>
          <div><Button size="small" onclick={askOffer}>Try again</Button></div>
        {:else}
          <p class="muted">Asking the game server which ships can be played…</p>
        {/if}

        <PointsBar {points} limit={$lobby.settings.points_limit} />

        {#if rules && side === ''}
          <p class="muted">Choose a side to see its ships.</p>
        {:else if rules}
          <ul class="catalog" aria-label="Ships of the {sideName(side)}">
            {#each shown as card (card.id)}
              <li class={['row', { open: card.id === open?.id }]}>
                <button class="pick" type="button" aria-pressed={card.id === open?.id} onclick={() => (picked = card.id)}>
                  <ShipSilhouette {card} />
                  <span class="about">
                    <span class="name">{card.name}</span>
                    <span class="muted small">{titled(card.size)} {card.kind} · {card.points} points</span>
                    <span class="muted small">Hull {card.hull} · Command {card.command} · Squadron {card.squadron} · Engineering {card.engineering}</span>
                  </span>
                </button>
                <div class="count">
                  <span class="number held" aria-label="{countOf(card.id)} in your fleet">{countOf(card.id)}</span>
                  <Button size="small" disabled={!connected || countOf(card.id) === 0} onclick={() => removeOne(card)}>
                    <span>Remove <span class="visually-hidden">one {card.name}</span></span>
                  </Button>
                  <Button size="small" variant="primary" disabled={!connected} onclick={() => add(card)}>
                    <span>Add <span class="visually-hidden">{card.name}</span> to fleet</span>
                  </Button>
                </div>
              </li>
            {/each}
          </ul>
        {/if}

        <Panel title="Fleet list">
          <ul class="list" aria-label="Your fleet">
            {#each lines as line (line.id)}
              <li>
                <span><span class="number">{line.count} ×</span> {line.name}</span>
                {#if line.points !== null}<span class="muted number">{line.points} points</span>{/if}
              </li>
            {/each}
          </ul>
          {#if lines.length === 0}
            <p class="muted">{side ? 'Add ships from the list above.' : 'No ships yet.'}</p>
          {/if}
        </Panel>
      </section>

      <div class="detail">
        {#if open}
          <ShipCard card={open} side={sideName(open.faction)} />
        {/if}
      </div>

      <aside class="status" aria-label="Your opponent and getting ready">
        {#if other}
          <Panel title="Your opponent" as="section" tone={SIDE_TONES[other.faction] ?? 'plain'}>
            <div class="opponent" role="region" aria-label="Your opponent">
              {#if other.taken}
                <p class="name">{seatName(other)}</p>
                <p>{other.faction ? sideName(other.faction) : 'Has not chosen a side yet'}</p>
                <p class="muted">
                  {#if other.ready}
                    Ready: {ships(other.ships)}, {other.points} points
                  {:else}
                    Building a fleet: {ships(other.ships)}, {other.points} points so far
                  {/if}
                </p>
                <p class="muted small">Their ships stay hidden until both fleets are ready.</p>
                {#if $lobby.is_host}
                  <div><RemovePlayer seat={otherIndex} name={seatName(other)} disabled={!connected} {send} /></div>
                {/if}
              {:else}
                <p class="muted">Waiting for a player to take the other seat.</p>
              {/if}
            </div>
          </Panel>
        {/if}

        <div class="ready">
          {#if problems.length && fleet.length}
            <div class="problems">
              <p id="problems-caption">Before you can be ready:</p>
              <ul aria-label="What is wrong with your fleet">
                {#each problems as problem (problem)}<li>{problem}</li>{/each}
              </ul>
            </div>
          {/if}
          {#if $lastError}
            <p class="error" role="alert">{$lastError}</p>
          {:else if notSent}
            <p class="error" role="alert">{TEXT.notSent}</p>
          {/if}

          {#if me.ready}
            <p role="status">You are ready. The game moves on to deployment when {other?.taken ? seatName(other) : 'your opponent'} is ready too.</p>
            <Button disabled={!connected} onclick={() => send({ type: 'ready', ready: false })}>Not ready</Button>
          {:else}
            <Button variant="primary" disabled={!canBeReady} onclick={() => send({ type: 'ready', ready: true })}>Ready</Button>
            {#if !side}
              <p class="muted small">Choose a side and add at least one ship first.</p>
            {:else if !fleet.length}
              <p class="muted small">Add at least one ship first.</p>
            {/if}
          {/if}
        </div>

        <div><Button onclick={leave}>Leave game</Button></div>
      </aside>
    </div>
  {:else}
    <div><Button onclick={leave}>Leave game</Button></div>
  {/if}
</main>

<style>
  .fleets {
    display: grid;
    gap: var(--space-5);
    max-width: var(--content-width);
    margin: 0 auto;
    padding: var(--space-6) var(--space-4) var(--space-7);
  }

  .top {
    display: flex;
    flex-wrap: wrap;
    align-items: baseline;
    justify-content: space-between;
    gap: var(--space-3);
  }

  /*
   * Wide: building on the left, the open ship's card on the right beside it and beside the status
   * block. Narrow: one column in reading order (build, card, status).
   */
  .columns {
    display: grid;
    grid-template-columns: repeat(auto-fit, minmax(min(var(--column-main-min), 100%), 1fr));
    grid-template-rows: auto 1fr;
    align-items: start;
    gap: var(--space-5);
  }

  .build,
  .status {
    display: grid;
    gap: var(--space-5);
    min-width: 0;
  }

  .detail {
    grid-row: span 2;
    min-width: 0;
  }

  .sides,
  .actions {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: var(--space-3);
  }

  /* The chosen side's button takes the side's colour; its name is on it either way. */
  .side.chosen.tone-empire :global(.button) {
    --edge: var(--color-empire);
    --fill: var(--color-empire);
  }

  .side.chosen.tone-rebels :global(.button) {
    --edge: var(--color-rebels);
    --fill: var(--color-rebels);
  }

  .confirm {
    display: grid;
    gap: var(--space-3);
    padding: var(--space-4);
    border: var(--border-width) solid var(--color-maneuver);
    background: var(--color-panel);
  }

  .catalog,
  .list {
    display: grid;
    gap: var(--space-3);
    margin: 0;
    padding: 0;
    list-style: none;
  }

  .row {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: flex-end;
    gap: var(--space-3) var(--space-4);
    padding: var(--space-3) var(--space-4);
    border: var(--border-width) solid var(--color-line);
    background: var(--color-panel);
    transition: border-color var(--motion-duration) var(--ease-out);
  }

  .row.open {
    border-color: var(--color-accent);
  }

  .pick {
    display: flex;
    flex: 1 1 var(--column-side-min);
    align-items: center;
    gap: var(--space-4);
    min-width: 0;
    min-height: var(--control-height);
    padding: 0;
    border: 0;
    background: none;
    cursor: pointer;
    text-align: left;
  }

  .about {
    display: grid;
    min-width: 0;
  }

  .name {
    font-family: var(--font-display);
    font-size: var(--text-lg);
    font-weight: var(--weight-display-strong);
    line-height: var(--leading-tight);
    overflow-wrap: anywhere;
  }

  .pick:hover .name {
    color: var(--color-accent-bright);
  }

  .count {
    display: flex;
    align-items: center;
    gap: var(--space-2);
  }

  .held {
    min-width: var(--space-5);
    font-size: var(--text-lg);
    font-weight: var(--weight-display-strong);
    text-align: center;
  }

  .list li {
    display: flex;
    flex-wrap: wrap;
    justify-content: space-between;
    gap: var(--space-1) var(--space-4);
  }

  .list:empty {
    display: none;
  }

  .opponent,
  .ready {
    display: grid;
    gap: var(--space-2);
  }

  .ready {
    gap: var(--space-3);
  }

  .ready :global(.button) {
    width: 100%;
  }

  .problems ul {
    margin: var(--space-1) 0 0;
    padding-left: var(--space-5);
  }

  .problems,
  .error {
    color: var(--color-alert);
  }

  .small {
    font-size: var(--text-sm);
  }
</style>
