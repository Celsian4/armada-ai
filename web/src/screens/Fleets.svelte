<!--
  Fleet building: pick a side, add ships from the catalog against the game's points limit, look at
  any ship's card, give the ships names, and say "ready". The other player's fleet is hidden until
  setup: their panel shows only what the lobby message gives (side, number of ships, points, ready).

  The fleet list has one line per ship, in the fleet's order, which is also the order the ships are
  placed in: a name belongs to one ship, not to a card. The catalog's "Remove" takes the last ship of
  its card, a line's own "Remove" that ship.

  The server holds the fleet and decides what is legal. Every change, a name's too, is sent whole as
  `fleet` at once; what is wrong with the fleet (`problems`) and whether "ready" was taken are the
  server's. This page keeps its own copy only so that a second click before the server's answer
  to the first is not lost: once the server has answered every change that was sent (or refuses
  one, or does not answer in time, or the connection opens anew), the page shows the server's
  fleet again.

  The main heading and focus on arriving here are App's; this screen moves focus only when one of
  its own controls is replaced or taken away (the question about switching side, a ship's card on a
  phone, the line of a removed ship).
-->
<script lang="ts">
  import { onDestroy, tick, untrack } from 'svelte'

  import FleetLine from '../components/FleetLine.svelte'
  import ShipCard from '../components/ShipCard.svelte'
  import PointsBar from '../components/PointsBar.svelte'
  import RemovePlayer from '../components/RemovePlayer.svelte'
  import ShipSilhouette from '../components/ShipSilhouette.svelte'
  import { SEND_PENDING_MS, SIDE_TONES, TEXT, sideColour } from '../config'
  import { api } from '../lib/api'
  import type { Connection } from '../lib/connection'
  import { botLabel, factionName, moveTimerText, playAreaLabel, sentenceOf, titled } from '../lib/format'
  import { sender } from '../lib/sender.svelte'
  import { leave } from '../lib/session'
  import type { ShipCardInfo, Catalog, LobbySeat, Options } from '../lib/types'
  import { Button, ConnectionStatus, Panel } from '../lib/ui'
  import { focusFirst } from '../lib/ui/focus'
  import { classTitles } from '../lib/wording'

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
  /** The catalog holds squadrons too, which this screen does not offer yet. */
  const shipCards = $derived((offered?.catalog.cards ?? []).filter((card) => card.kind === 'ship'))
  const cardsById = $derived(new Map(shipCards.map((card) => [card.id, card])))

  // ---- the seats ----
  const me = $derived($lobby?.seats.find((seat) => seat.is_you) ?? null)
  const otherIndex = $derived($lobby ? $lobby.seats.findIndex((seat) => !seat.is_you) : -1)
  const other = $derived($lobby?.seats[otherIndex] ?? null)
  /** A side by the name the server gives it under this game's rules. */
  const sideName = (id: string) => factionName(id, $lobby?.settings.ruleset ?? '', options)
  const seatName = (seat: LobbySeat) => (seat.bot === null ? seat.name : botLabel(seat.bot, options))

  // ---- my side and fleet: the server's, except between sending a change and its answer ----
  interface FleetShip {
    /** The page's own mark of this ship: its line, and what is typed there, stay with it when others come and go. */
    key: number
    card: string
    /** '' when it has none. */
    name: string
  }
  let nextKey = 0
  const newShip = (card: string, name: string): FleetShip => ({ key: nextKey++, card, name })

  let side = $state('')
  let fleet = $state.raw<FleetShip[]>([])
  /**
   * The fleet messages the server has not answered yet, oldest first (as text, to compare). The
   * server answers each in turn with the whole fleet it then holds, so the answer to the oldest
   * is the first message that holds exactly it; a message in between (the opponent did something)
   * still holds the fleet from before, and is not an answer. Only when none is left is the
   * server's fleet shown again.
   */
  let unanswered = $state.raw<FleetText[]>([])
  interface FleetText {
    /** The side and its cards. */
    cards: string
    names: string
  }
  const asText = (faction: string, ships: readonly Pick<FleetShip, 'card' | 'name'>[]): FleetText => ({
    cards: JSON.stringify([faction, ships.map((ship) => ship.card)]),
    names: JSON.stringify(ships.map((ship) => ship.name)),
  })
  const checking = $derived(unanswered.length > 0)
  /** Gives up waiting when the last change sent gets no answer in time. */
  let patience: ReturnType<typeof setTimeout> | null = null

  /** The fleet the server holds. */
  const heldBy = (seat: LobbySeat) =>
    (seat.fleet ?? []).map((card, index) => ({ card, name: seat.names?.[index] ?? '' }))

  /** Show the server's fleet; a ship that is where the page has one of the same card keeps that one's mark. */
  function showHeld(seat: LobbySeat): void {
    side = seat.faction
    fleet = heldBy(seat).map(({ card, name }, index) =>
      fleet[index]?.card === card ? { ...fleet[index], name } : newShip(card, name),
    )
  }

  function stopWaiting(): void {
    if (patience !== null) clearTimeout(patience)
    patience = null
    unanswered = []
  }
  onDestroy(stopWaiting)

  $effect(() => {
    if (!me) return
    const seat = me
    const refused = $lastError !== null
    const connected = $status === 'open'
    untrack(() => {
      if (refused || !connected) stopWaiting()
      else if (unanswered.length) {
        const held = asText(seat.faction, heldBy(seat))
        if (unanswered[0].cards === held.cards && unanswered[0].names === held.names) unanswered = unanswered.slice(1)
      }
      if (unanswered.length) return // an older answer, or news of the opponent
      stopWaiting()
      showHeld(seat)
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

  /** Send the fleet as it is to be, and show it; false when it could not be sent. */
  function change(faction: string, ships: FleetShip[]): boolean {
    connection.clearError()
    const sent = connection.send({
      type: 'fleet', faction, cards: ships.map((ship) => ship.card), names: ships.map((ship) => ship.name),
    })
    changeNotSent = !sent
    if (!sent) return false
    unanswered = [...unanswered, asText(faction, ships)]
    if (patience !== null) clearTimeout(patience)
    patience = setTimeout(() => {
      stopWaiting()
      if (me) showHeld(me)
    }, SEND_PENDING_MS)
    side = faction
    fleet = ships
    return true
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
    shipCards.filter((card) => side !== '' && (!rules?.one_faction || card.faction === side)),
  )
  /** The shown cards by hull, the hulls and their cards in the catalog's order. */
  const hulls = $derived.by(() => {
    const by = new Map<string, ShipCardInfo[]>()
    for (const card of shown) by.set(card.hull_id, [...(by.get(card.hull_id) ?? []), card])
    return [...by].map(([hull, cards]) => ({ hull, cards }))
  })
  const countOf = (id: string) => fleet.filter((ship) => ship.card === id).length

  function add(card: ShipCardInfo): void {
    change(side, [...fleet, newShip(card.id, '')])
  }

  /** Take the last ship of a card. With none left its Remove is disabled: focus goes to Add, beside it in `row`. */
  async function removeOne(card: ShipCardInfo, row: HTMLElement | null): Promise<void> {
    const last = fleet.map((ship) => ship.card).lastIndexOf(card.id)
    if (last < 0 || !change(side, fleet.filter((_, index) => index !== last)) || countOf(card.id) > 0) return
    await tick()
    focusFirst(row)
  }

  /** The fleet list with what goes with it: what keeps focus when its last line is removed. */
  let listed = $state<HTMLElement | null>(null)

  /** Take the ship of a line. Focus goes to the line that took its place, or the last one. */
  async function removeShip(index: number): Promise<void> {
    if (!change(side, fleet.filter((_, at) => at !== index))) return
    await tick()
    const buttons = listed?.querySelectorAll<HTMLElement>('[data-remove]') ?? []
    ;(buttons[Math.min(index, buttons.length - 1)] ?? listed)?.focus()
  }

  function nameShip(key: number, name: string): boolean {
    return change(side, fleet.map((ship) => (ship.key === key ? { ...ship, name } : ship)))
  }

  /** The fleet as lines, one per ship in the fleet's order. */
  const lines = $derived.by(() => {
    const titles = classTitles(fleet.map((ship) => cardsById.get(ship.card)?.name ?? ship.card))
    return fleet.map(({ key, card, name }, index) => ({
      key, name, title: titles[index], points: cardsById.get(card)?.points ?? null,
    }))
  })
  // While a change is on its way the server's total is of the older fleet: count the page's copy.
  const points = $derived(
    !checking && me ? me.points : fleet.reduce((sum, ship) => sum + (cardsById.get(ship.card)?.points ?? 0), 0),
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
  async function pick(card: ShipCardInfo): Promise<void> {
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
  /**
   * The cards themselves are being checked. While only names are, "Ready" stays: pressing it is often what
   * ends the typing of a name, and a button disabled by that would lose the press. The server gets the
   * name first and refuses "ready" when something is wrong with it.
   */
  const checkingCards = $derived.by(() => {
    if (!checking || !me) return false
    const held = asText(me.faction, heldBy(me))
    return unanswered.some((sent) => sent.cards !== held.cards)
  })
  const canBeReady = $derived(
    connected && side !== '' && fleet.length > 0 && $lobby?.problems.length === 0 && !checkingCards,
  )
  /**
   * What the button said when a press of it began: a press straight from a name's field leaves the field first, and
   * the server's answer to the new name (no longer ready) can change the button before the press is over.
   */
  let pressed: boolean | null = null
  const pressing = () => (pressed = !me?.ready)
  const notPressing = () => (pressed = null)

  /** Only the button that clicks: a right or middle press opens a menu or scrolls, and ends in no click. */
  function pointerPressing(event: PointerEvent): void {
    if (event.button === 0) pressing()
  }

  /** Only the keys that press a button, and not again while one is held down: the press began with the first. */
  function keyPressing(event: KeyboardEvent): void {
    if (!event.repeat && (event.key === 'Enter' || event.key === ' ')) pressing()
  }

  let readyArea = $state<HTMLElement>()
  /**
   * A press let go beside the button never becomes a click. By place, not by the event's target: a finger's release
   * is told to the button it went down on, wherever it was lifted.
   */
  function letGo({ clientX, clientY }: PointerEvent): void {
    const box = readyArea?.querySelector('button')?.getBoundingClientRect()
    if (!box || clientX < box.left || clientX > box.right || clientY < box.top || clientY > box.bottom) notPressing()
  }

  function sayReady(): void {
    outbox.send({ type: 'ready', ready: pressed ?? !me?.ready })
    notPressing()
  }
  const readyLine = $derived(
    `You are ready. The game moves on to deployment when ${other?.taken ? seatName(other) : 'your opponent'} is ready too.`,
  )
  const ships = (count: number) => `${count} ${count === 1 ? 'ship' : 'ships'}`
</script>

<svelte:window onpointerup={letGo} />

<div class="fleets">
  <header class="top">
    <div>
      <h1>Build your fleet</h1>
      {#if $lobby}
        <p class="muted">
          Game {$lobby.passcode} ·
          {options?.rulesets.find((r) => r.id === $lobby.settings.ruleset)?.title ?? $lobby.settings.ruleset} ·
          {$lobby.settings.points_limit} points · {playAreaLabel($lobby.settings.play_area, options)} ·
          Move timer: {moveTimerText($lobby.settings.move_seconds)}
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
                        <Button
                          size="small"
                          disabled={!connected || countOf(card.id) === 0}
                          onclick={(event) => removeOne(card, event.currentTarget.parentElement)}
                        >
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
          <div class="listed" role="group" aria-label="Fleet list" tabindex="-1" bind:this={listed}>
            <ul class="list" aria-label="Your fleet">
              {#each lines as line, index (line.key)}
                <FleetLine
                  ship={line.title}
                  points={line.points}
                  name={line.name}
                  maxChars={options?.ship_name_max_chars}
                  {connected}
                  onname={(name) => nameShip(line.key, name)}
                  onremove={() => removeShip(index)}
                />
              {/each}
            </ul>
            {#if lines.length === 0}
              <p class="muted">{side ? 'Add ships from the list above.' : 'No ships yet.'}</p>
            {/if}
          </div>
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

        <div class="ready" bind:this={readyArea}>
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

          <!-- Its room is kept while it says nothing, so that the button under it does not move while it is pressed. -->
          <div class="ready-line" data-room-for={readyLine}><p role="status">{me.ready ? readyLine : ''}</p></div>
          <!-- One button for both ways, never taken out of the page: keyboard focus stays on it when the server answers. -->
          <Button
            variant={me.ready ? 'secondary' : 'primary'}
            disabled={me.ready ? !connected : !canBeReady}
            onpointerdown={pointerPressing}
            onkeydown={keyPressing}
            onpointercancel={notPressing}
            onblur={notPressing}
            onclick={sayReady}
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

  .ready-line {
    display: grid;
  }

  .ready-line::before {
    content: attr(data-room-for);
    visibility: hidden;
  }

  .ready-line::before,
  .ready-line p {
    grid-area: 1 / 1;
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
