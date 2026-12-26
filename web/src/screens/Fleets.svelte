<!--
  Fleet building: pick a side, add ships from the catalog against the game's points limit, look at
  any ship's card, and say "ready". The other player's fleet is hidden until setup: their panel
  shows only what the lobby message gives (side, number of ships, points, ready).

  The server holds the fleet and decides what is legal. Every change is sent whole as `fleet`
  at once; what is wrong with the fleet (`problems`) and whether "ready" was taken are the
  server's. This page keeps its own copy only so that a second click before the server's answer
  to the first is not lost: once the server has answered every change that was sent (or refuses
  one, or does not answer in time, or the connection opens anew), the page shows the server's
  fleet again.

  The main heading and focus on arriving here are App's; this screen moves focus only when one of
  its own controls is replaced (the question about switching side, a ship's card on a phone).
-->
<script lang="ts">
  import { onDestroy, tick, untrack } from 'svelte'

  import ShipCard from '../components/ShipCard.svelte'
  import PointsBar from '../components/PointsBar.svelte'
  import RemovePlayer from '../components/RemovePlayer.svelte'
  import ShipSilhouette from '../components/ShipSilhouette.svelte'
  import { SEND_PENDING_MS, SIDE_TONES, TEXT, sideColour } from '../config'
  import { api } from '../lib/api'
  import type { Connection } from '../lib/connection'
  import { botLabel, factionName, playAreaLabel, sentenceOf, titled } from '../lib/format'
  import { sender } from '../lib/sender.svelte'
  import { leave } from '../lib/session'
  import type { CardInfo, Catalog, LobbySeat, Options } from '../lib/types'
  import { Button, ConnectionStatus, Panel } from '../lib/ui'

  let { connection }: { connection: Connection } = $props()
  const id = $props.id()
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
  /**
   * The fleet messages the server has not answered yet, oldest first (as text, to compare). The
   * server answers each in turn with the whole fleet it then holds, so the answer to the oldest
   * is the first message that holds exactly it; a message in between (the opponent did something)
   * still holds the fleet from before, and is not an answer. Only when none is left is the
   * server's fleet shown again.
   */
  let unanswered = $state<string[]>([])
  const checking = $derived(unanswered.length > 0)
  /** Gives up waiting when the last change sent gets no answer in time. */
  let patience: ReturnType<typeof setTimeout> | null = null
  const asText = (faction: string, cards: readonly string[]) => JSON.stringify([faction, cards])

  function stopWaiting(): void {
    if (patience !== null) clearTimeout(patience)
    patience = null
    unanswered = []
  }
  onDestroy(stopWaiting)

  $effect(() => {
    if (!me) return
    const held = { side: me.faction, fleet: me.fleet ?? [] }
    const refused = $lastError !== null
    const connected = $status === 'open'
    untrack(() => {
      if (refused || !connected) stopWaiting()
      else if (unanswered[0] === asText(held.side, held.fleet)) unanswered = unanswered.slice(1)
      if (unanswered.length) return // an older answer, or news of the opponent
      stopWaiting()
      side = held.side
      fleet = [...held.fleet]
    })
  })

  // ---- sending ----
  const connected = $derived($status === 'open')
  /** For the messages that must not go twice ("ready", removing the other player): one at a time. */
  const outbox = sender(() => connection)
  /** A change of fleet could not be sent. (Changes do not wait for each other, so not through `outbox`.) */
  let changeNotSent = $state(false)
  const notSent = $derived(changeNotSent || outbox.notSent)

  $effect(() => {
    if (connected) changeNotSent = false
  })

  function change(faction: string, cards: string[]): void {
    connection.clearError()
    changeNotSent = !connection.send({ type: 'fleet', faction, cards })
    if (changeNotSent) return
    unanswered = [...unanswered, asText(faction, cards)]
    if (patience !== null) clearTimeout(patience)
    patience = setTimeout(() => {
      stopWaiting()
      if (!me) return
      side = me.faction
      fleet = [...(me.fleet ?? [])]
    }, SEND_PENDING_MS)
    side = faction
    fleet = cards
  }

  // ---- choosing a side (the other side's cards cannot stay, so the fleet starts again) ----
  let switchingTo = $state<string | null>(null)
  let sides = $state<HTMLElement | null>(null)
  let question = $state<HTMLElement | null>(null)

  /** Focus to a side's button; to the group of sides when the button cannot take it (not connected). */
  async function focusSide(faction: string): Promise<void> {
    await tick()
    const holder = [...(sides?.querySelectorAll<HTMLElement>('[data-side]') ?? [])].find((el) => el.dataset.side === faction)
    const control = holder?.querySelector<HTMLButtonElement>('button:not(:disabled)')
    ;(control ?? sides)?.focus()
  }

  /** Close the question about switching; the control that had focus goes with it, so focus goes back to the side. */
  function closeQuestion(): void {
    const asked = switchingTo
    switchingTo = null
    if (asked !== null) void focusSide(asked)
  }

  async function pickSide(faction: string): Promise<void> {
    if (faction === side) switchingTo = null
    else if (fleet.length) {
      switchingTo = faction
      await tick()
      // To the answer that loses nothing: a stray Enter must not empty the fleet.
      ;(question?.querySelector<HTMLElement>('[data-keep]') ?? question)?.focus()
    } else change(faction, [])
  }

  function switchSide(): void {
    if (switchingTo !== null) change(switchingTo, [])
    closeQuestion()
  }

  // ---- the catalog and the fleet ----
  const shown = $derived(
    (offered?.catalog.cards ?? []).filter((card) => side !== '' && (!rules?.one_faction || card.faction === side)),
  )
  /** The shown cards by hull, the hulls and their cards in the catalog's order. */
  const hulls = $derived.by(() => {
    const by = new Map<string, CardInfo[]>()
    for (const card of shown) by.set(card.hull_id, [...(by.get(card.hull_id) ?? []), card])
    return [...by].map(([hull, cards]) => ({ hull, cards }))
  })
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
    !checking && me ? me.points : fleet.reduce((sum, id) => sum + (cardsById.get(id)?.points ?? 0), 0),
  )

  // ---- the ship whose card is open ----
  let picked = $state('')
  const open = $derived(shown.find((card) => card.id === picked) ?? shown[0] ?? null)
  let build = $state<HTMLElement | null>(null)
  let detail = $state<HTMLElement | null>(null)

  /**
   * Open a ship's card. Where the card is drawn below the list (one column: a phone) it may be
   * off the screen, so it is brought into view and focus goes to its heading; beside the list it
   * is already in sight and focus stays on the ship.
   */
  async function pick(card: CardInfo): Promise<void> {
    picked = card.id
    await tick()
    if (!build || !detail || detail.getBoundingClientRect().top <= build.getBoundingClientRect().top) return
    const heading = detail.querySelector<HTMLElement>('h2')
    if (!heading) return
    heading.tabIndex = -1
    heading.focus({ preventScroll: true })
    const calm = window.matchMedia?.('(prefers-reduced-motion: reduce)').matches ?? false
    detail.scrollIntoView?.({ behavior: calm ? 'auto' : 'smooth', block: 'start' })
  }

  // ---- ready ----
  // While a change is on its way the server's problems are those of the older fleet: not shown.
  const problems = $derived(side && $lobby && !checking ? $lobby.problems : [])
  const canBeReady = $derived(connected && side !== '' && fleet.length > 0 && problems.length === 0 && !checking)
  const ships = (count: number) => `${count} ${count === 1 ? 'ship' : 'ships'}`
</script>

<div class="fleets">
  <header class="top">
    <div>
      <h1>Build your fleet</h1>
      {#if $lobby}
        <p class="muted">
          Game {$lobby.passcode} ·
          {options?.rulesets.find((r) => r.id === $lobby.settings.ruleset)?.title ?? $lobby.settings.ruleset} ·
          {$lobby.settings.points_limit} points · {playAreaLabel($lobby.settings.play_area, options)}
          {#if rules?.max_flotillas}
            · at most {rules.max_flotillas} {rules.max_flotillas === 1 ? 'flotilla' : 'flotillas'}
          {/if}
        </p>
      {/if}
    </div>
    <ConnectionStatus {status} />
  </header>

  {#if $lobby && me}
    <div class="columns">
      <section class="build" aria-label="Your fleet and the ships you can add" bind:this={build}>
        {#if rules}
          <div class="sides" role="group" aria-label="Your side" tabindex="-1" bind:this={sides}>
            <span class="muted" aria-hidden="true">Your side</span>
            {#each rules.factions as faction (faction)}
              <span class={['side', { chosen: faction === side }]} data-side={faction} style:--side-colour={sideColour(faction)}>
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
            <div class="confirm" role="group" aria-label="Switch side" aria-describedby="{id}-switch" tabindex="-1" bind:this={question}>
              <p id="{id}-switch">Switching to the {sideName(switchingTo)} empties your fleet: its ships cannot fight for the other side.</p>
              <div class="actions">
                <Button variant="primary" disabled={!connected} onclick={switchSide}>Switch to the {sideName(switchingTo)}</Button>
                <Button data-keep onclick={closeQuestion}>Keep my fleet</Button>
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
            {#each hulls as group (group.hull)}
              <li class="hull" data-hull={group.hull}>
                <div class="drawing"><ShipSilhouette card={group.cards[0]} /></div>
                <ul class="cards">
                  {#each group.cards as card (card.id)}
                    <li class={['row', { open: card.id === open?.id }]}>
                      <button class="pick" type="button" aria-pressed={card.id === open?.id} onclick={() => pick(card)}>
                        <span class="about">
                          <span class="name">{card.name}</span>
                          <span class="muted small">{titled(card.size)} {card.kind}{card.flotilla ? ' · Flotilla' : ''} · {card.points} points</span>
                          <span class="muted small">Hull {card.hull} · Command {card.command} · Squadron {card.squadron} · Engineering {card.engineering}</span>
                        </span>
                      </button>
                      <div class="count">
                        <span class="number held">{countOf(card.id)}{' '}<span class="visually-hidden">in your fleet</span></span>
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

      <div class="detail" bind:this={detail}>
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
                  <div><RemovePlayer seat={otherIndex} name={seatName(other)} disabled={!connected || outbox.pending} send={outbox.send} /></div>
                {/if}
              {:else}
                <p class="muted">Waiting for a player to take the other seat.</p>
              {/if}
            </div>
          </Panel>
        {/if}

        <div class="ready">
          {#if checking && side && $lobby.problems.length}
            <p class="muted">Checking your fleet with the game server…</p>
          {:else if problems.length && fleet.length}
            <div class="problems">
              <p>Before you can be ready:</p>
              <ul aria-label="What is wrong with your fleet">
                {#each problems as problem, index (index)}<li>{problem}</li>{/each}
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
          {/if}
          <!-- One button for both ways, never taken out of the page: keyboard focus stays on it when the server answers. -->
          <Button
            variant={me.ready ? 'secondary' : 'primary'}
            disabled={me.ready ? !connected : !canBeReady}
            onclick={() => outbox.send({ type: 'ready', ready: !me.ready })}
          >
            {me.ready ? 'Not ready' : 'Ready'}
          </Button>
          {#if !me.ready && !side}
            <p class="muted small">Choose a side and add at least one ship first.</p>
          {:else if !me.ready && !fleet.length}
            <p class="muted small">Add at least one ship first.</p>
          {/if}
        </div>

        <div><Button onclick={leave}>Leave game</Button></div>
      </aside>
    </div>
  {:else}
    <div><Button onclick={leave}>Leave game</Button></div>
  {/if}
</div>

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

  /* The chosen side's button takes the side's colour (`sideColour`); its name is on it either way. */
  .side.chosen :global(.button) {
    --edge: var(--side-colour);
    --fill: var(--side-colour);
  }

  .confirm {
    display: grid;
    gap: var(--space-3);
    padding: var(--space-4);
    border: var(--border-width) solid var(--color-maneuver);
    background: var(--color-panel);
  }

  .catalog,
  .cards,
  .list {
    display: grid;
    gap: var(--space-3);
    margin: 0;
    padding: 0;
    list-style: none;
  }

  /*
   * A long catalog scrolls here; the padding keeps a focus ring inside what scrolls from being cut off.
   * Positioned, so that the hidden words of its buttons scroll with it and do not lengthen the page.
   */
  .catalog {
    position: relative;
    align-content: start;
    max-height: var(--catalog-height);
    overflow-y: auto;
    padding: calc(var(--focus-ring-offset) + var(--focus-ring-width));
  }

  /* A hull: its drawing once, its cards beside it; on a narrow screen the cards go under it. */
  .hull {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: center;
    gap: var(--space-3) var(--space-4);
    padding: var(--space-3);
    border: var(--border-width) solid var(--color-line);
    background: var(--color-panel);
  }

  .cards {
    flex: 1 1 var(--column-side-min);
    min-width: 0;
  }

  .row {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: flex-end;
    gap: var(--space-3) var(--space-4);
    padding: var(--space-3) var(--space-4);
    border: var(--border-width) solid var(--color-line);
    background: var(--color-panel-raised);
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
