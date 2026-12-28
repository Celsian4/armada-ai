<!--
  Fleet building: pick a side, add ships and squadrons from the catalog against the game's points limit, look at
  any card, give the ships names, and say "ready". The other player's fleet is hidden until setup: their panel
  shows only what the lobby message gives (side, number of ships and squadrons, points, ready).

  The catalog has a tab for the ships and one for the squadrons. In a game without squadrons (the `squadrons`
  switch) there are no tabs; a fleet that still has some from an earlier game is not legal there, so the fleet
  list then says so and offers to take them out.

  The fleet list has one line per ship, in the fleet's order, which is also the order the ships are
  placed in: a name belongs to one ship, not to a card. The catalog's "Remove" takes the last ship of
  its card, a line's own "Remove" that ship. Squadrons are not told apart before the game: one line per card.

  The server holds the fleet and decides what is legal. Every change, a name's too, is sent whole as
  `fleet` at once; what is wrong with the fleet (`problems`) and whether "ready" was taken are the
  server's. This page keeps its own copy only so that a second click before the server's answer
  to the first is not lost: once the server has answered every change that was sent (or refuses
  one, or does not answer in time, or the connection opens anew), the page shows the server's
  fleet again.

  The main heading and focus on arriving here are App's; this screen moves focus only when one of
  its own controls is replaced or taken away (the question about switching side, a ship's card on a
  phone, the line of a removed ship or squadron, the "Add" of a unique squadron).
-->
<script lang="ts">
  import { onDestroy, tick, untrack } from 'svelte'

  import FleetLine from '../components/FleetLine.svelte'
  import ShipCard from '../components/ShipCard.svelte'
  import PointsBar from '../components/PointsBar.svelte'
  import RemovePlayer from '../components/RemovePlayer.svelte'
  import ShipSilhouette from '../components/ShipSilhouette.svelte'
  import SquadronCard from '../components/SquadronCard.svelte'
  import { SEND_PENDING_MS, SIDE_TONES, SQUADRONS_FEATURE, TEXT, sideColour } from '../config'
  import { api } from '../lib/api'
  import type { Connection } from '../lib/connection'
  import {
    botLabel, factionName, moveTimerText, playAreaLabel, sentenceOf, squadronPoints, squadronTypeName,
    titled,
  } from '../lib/format'
  import { sender } from '../lib/sender.svelte'
  import { leave } from '../lib/session'
  import type { CardInfo, Catalog, LobbySeat, Options, SquadronCardInfo } from '../lib/types'
  import { Button, ConnectionStatus, Panel } from '../lib/ui'
  import { focusFirst } from '../lib/ui/focus'
  import { classTitles } from '../lib/wording'

  let { connection }: { connection: Connection } = $props()
  const id = $props.id()
  const { lobby, lastError, status } = $derived(connection)
  /** Why the game is back at the fleets, when a setup that could not be finished brought it here (connection.ts). */
  const broughtBack = untrack(() => $lastError)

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
  /** The ships and the squadrons, whatever this game is played with. */
  const cards = $derived(offered?.catalog.cards ?? [])
  /** The type of a squadron before the other words about it, where its name does not say it. */
  const typeWords = (card: SquadronCardInfo) => {
    const type = squadronTypeName(card, cards)
    return type ? `${type} · ` : ''
  }
  const cardsById = $derived(new Map(cards.map((card) => [card.id, card])))
  const hasSquadrons = $derived($lobby?.settings.features[SQUADRONS_FEATURE] ?? false)
  /** Whether there are squadrons to choose from; until the cards have come, whether there may be. */
  const offersSquadrons = $derived(hasSquadrons && (!offered || cards.some((card) => card.kind === 'squadron')))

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
  /** The squadrons' card ids. */
  let squadrons = $state.raw<string[]>([])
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
  const asText = (
    faction: string, ships: readonly Pick<FleetShip, 'card' | 'name'>[], flown: readonly string[],
  ): FleetText => ({
    cards: JSON.stringify([faction, ships.map((ship) => ship.card), flown]),
    names: JSON.stringify(ships.map((ship) => ship.name)),
  })
  const checking = $derived(unanswered.length > 0)
  /** Gives up waiting when the last change sent gets no answer in time. */
  let patience: ReturnType<typeof setTimeout> | null = null

  /** The ships the server holds. */
  const heldBy = (seat: LobbySeat) =>
    (seat.fleet ?? []).map((card, index) => ({ card, name: seat.names?.[index] ?? '' }))
  const heldText = (seat: LobbySeat) => asText(seat.faction, heldBy(seat), seat.squadrons ?? [])

  /** Show the server's fleet; a ship that is where the page has one of the same card keeps that one's mark. */
  function showHeld(seat: LobbySeat): void {
    side = seat.faction
    fleet = heldBy(seat).map(({ card, name }, index) =>
      fleet[index]?.card === card ? { ...fleet[index], name } : newShip(card, name),
    )
    squadrons = seat.squadrons ?? []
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
        const held = heldText(seat)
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
  function change(faction: string, ships: FleetShip[], flown: string[]): boolean {
    connection.clearError()
    const sent = connection.send({
      type: 'fleet', faction, cards: ships.map((ship) => ship.card), names: ships.map((ship) => ship.name),
      ...(flown.length ? { squadrons: flown } : {}), // left out, the fleet has none
    })
    changeNotSent = !sent
    if (!sent) return false
    unanswered = [...unanswered, asText(faction, ships, flown)]
    if (patience !== null) clearTimeout(patience)
    patience = setTimeout(() => {
      stopWaiting()
      if (me) showHeld(me)
    }, SEND_PENDING_MS)
    side = faction
    fleet = ships
    squadrons = flown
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
    else if (fleet.length || squadrons.length) {
      switchingTo = faction
      await tick()
      // To the answer that loses nothing: a stray Enter must not empty the fleet.
      ;(question?.querySelector<HTMLElement>('[data-keep]') ?? question)?.focus()
    } else change(faction, [], [])
  }

  function switchSide(): void {
    if (switchingTo !== null) change(switchingTo, [], [])
    closeQuestion()
  }

  // ---- the catalog and the fleet ----
  const TABS = [
    { kind: 'ship', name: 'Ships' },
    { kind: 'squadron', name: 'Squadrons' },
  ] as const
  type Kind = CardInfo['kind']
  let tab = $state<Kind>('ship')
  const kind = $derived<Kind>(offersSquadrons ? tab : 'ship')
  let tabList = $state<HTMLElement>()

  /** The keys of a tab list: the arrows (and Home, End) move the choice and the focus with it. */
  async function tabKeyed(event: KeyboardEvent): Promise<void> {
    const at = TABS.findIndex((one) => one.kind === kind)
    const step = { ArrowRight: 1, ArrowLeft: -1 }[event.key]
    const end = { Home: 0, End: TABS.length - 1 }[event.key] ?? null
    const to = step ? (at + step + TABS.length) % TABS.length : end
    if (to === null) return
    event.preventDefault()
    tab = TABS[to].kind
    await tick()
    tabList?.querySelector<HTMLElement>('[aria-selected="true"]')?.focus()
  }

  const shown = $derived(
    cards.filter((card) => card.kind === kind && side !== '' && (!rules?.one_faction || card.faction === side)),
  )
  /** The shown cards by their drawing (a ship's hull, a squadron's type), both in the catalog's order. */
  const groups = $derived.by(() => {
    const by = new Map<string, CardInfo[]>()
    for (const card of shown) {
      const key = card.kind === 'ship' ? card.hull_id : card.type
      by.set(key, [...(by.get(key) ?? []), card])
    }
    return [...by].map(([key, cards]) => ({ key, cards }))
  })
  const countOf = (card: CardInfo) =>
    (card.kind === 'ship' ? fleet.map((ship) => ship.card) : squadrons).filter((id) => id === card.id).length
  /** Whether the fleet has all it may hold of a card: a unique squadron is there once. The server checks the rest. */
  const isFull = (card: CardInfo) =>
    card.kind === 'squadron' && card.unique && (rules?.unique_squadrons ?? false) && countOf(card) > 0

  /** Focus to what can still be pressed in a card's `row`, once the button that was pressed cannot. */
  async function focusRow(row: HTMLElement | null): Promise<void> {
    await tick()
    focusFirst(row)
  }

  function add(card: CardInfo, row: HTMLElement | null): void {
    const sent =
      card.kind === 'ship'
        ? change(side, [...fleet, newShip(card.id, '')], squadrons)
        : change(side, fleet, [...squadrons, card.id])
    if (sent && isFull(card)) void focusRow(row)
  }

  /** `squadrons` without the last one of a card. */
  function withoutOne(id: string): string[] {
    const last = squadrons.lastIndexOf(id)
    return squadrons.filter((_, index) => index !== last)
  }

  /** Take the last ship or squadron of a card; with none left its Remove is disabled. */
  function removeOne(card: CardInfo, row: HTMLElement | null): void {
    if (countOf(card) === 0) return
    const last = fleet.map((ship) => ship.card).lastIndexOf(card.id)
    const sent =
      card.kind === 'ship'
        ? change(side, fleet.filter((_, index) => index !== last), squadrons)
        : change(side, fleet, withoutOne(card.id))
    if (sent && countOf(card) === 0) void focusRow(row)
  }

  /** The fleet list with what goes with it: what keeps focus when its last line is removed. */
  let listed = $state<HTMLElement | null>(null)

  /** Once a line of the list is gone: focus to the one that took its place, or the last one, or the list. */
  async function focusLine(index: number): Promise<void> {
    await tick()
    const buttons = listed?.querySelectorAll<HTMLElement>('[data-remove]') ?? []
    ;(buttons[Math.min(index, buttons.length - 1)] ?? listed)?.focus()
  }

  /** Take the ship of a line. */
  function removeShip(index: number): void {
    if (change(side, fleet.filter((_, at) => at !== index), squadrons)) void focusLine(index)
  }

  /** Take one squadron of the line at `index`, which goes with its last. */
  function removeSquadron(id: string, index: number): void {
    if (change(side, fleet, withoutOne(id)) && !squadrons.includes(id)) void focusLine(fleet.length + index)
  }

  function removeSquadrons(): void {
    if (change(side, fleet, [])) void tick().then(() => listed?.focus())
  }

  function nameShip(key: number, name: string): boolean {
    return change(side, fleet.map((ship) => (ship.key === key ? { ...ship, name } : ship)), squadrons)
  }

  const keywordNames = (card: SquadronCardInfo) =>
    card.keywords.map(({ title, value }) => (value === null ? title : `${title} ${value}`)).join(', ')

  /** The fleet as lines, one per ship in the fleet's order. */
  const lines = $derived.by(() => {
    const titles = classTitles(fleet.map((ship) => cardsById.get(ship.card)?.name ?? ship.card))
    return fleet.map(({ key, card, name }, index) => ({
      key, name, title: titles[index], points: cardsById.get(card)?.points ?? null,
    }))
  })
  /** The squadrons as lines, one per card. */
  const squadronLines = $derived(
    [...new Set(squadrons)].map((id) => {
      const count = squadrons.filter((other) => other === id).length
      const card = cardsById.get(id)
      return { id, count, name: card?.name ?? id, points: card ? count * card.points : null }
    }),
  )
  const cost = (ids: string[]) => ids.reduce((sum, id) => sum + (cardsById.get(id)?.points ?? 0), 0)
  // While a change is on its way the server's total is of the older fleet: count the page's copy.
  const points = $derived(!checking && me ? me.points : cost(fleet.map((ship) => ship.card)) + cost(squadrons))

  // ---- the ship or squadron whose card is open: one of each kind, so that each tab keeps its own ----
  const picked = $state<Record<Kind, string>>({ ship: '', squadron: '' })
  const open = $derived(shown.find((card) => card.id === picked[kind]) ?? shown[0] ?? null)
  let build = $state<HTMLElement | null>(null)
  let detail = $state<HTMLElement | null>(null)

  /**
   * Open a card. Where the card is drawn below the list (one column: a phone) it may be
   * off the screen, so it is brought into view and focus goes to its heading; beside the list it
   * is already in sight and focus stays on what was picked.
   */
  async function pick(card: CardInfo): Promise<void> {
    picked[card.kind] = card.id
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
    const held = heldText(me)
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
  const counted = (count: number, one: string) => `${count} ${one}${count === 1 ? '' : 's'}`
  /** How large the opponent's fleet is: all that is known of it. */
  const fleetSize = (seat: LobbySeat) =>
    [
      counted(seat.ships, 'ship'),
      ...(seat.squadron_count ? [counted(seat.squadron_count, 'squadron')] : []),
      `${seat.points} points`,
    ].join(', ')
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

  {#if $lastError !== null && $lastError === broughtBack}
    <p class="error" role="alert">{$lastError}</p>
  {/if}

  {#if $lobby && me}
    <div class="columns">
      <section
        class="build"
        aria-label="Your fleet and {offersSquadrons ? 'what you can add to it' : 'the ships you can add'}"
        bind:this={build}
      >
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
              <p id="{id}-switch">
                Switching to the {sideName(switchingTo)} empties your fleet: its
                {squadrons.length ? 'ships and squadrons' : 'ships'} cannot fight for the other side.
              </p>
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
          <p class="muted">Asking the game server which {offersSquadrons ? 'cards' : 'ships'} can be played…</p>
        {/if}

        <PointsBar {points} limit={$lobby.settings.points_limit} />

        {#if rules && side === ''}
          <p class="muted">Choose a side to see its {offersSquadrons ? 'ships and squadrons' : 'ships'}.</p>
        {:else if rules}
          {#if offersSquadrons}
            <div class="tabs" role="tablist" aria-label="What to add" bind:this={tabList}>
              {#each TABS as { kind: of, name } (of)}
                <button
                  type="button"
                  role="tab"
                  id="{id}-tab-{of}"
                  class={['tab', { on: of === kind }]}
                  aria-selected={of === kind}
                  aria-controls="{id}-catalog"
                  tabindex={of === kind ? 0 : -1}
                  onclick={() => (tab = of)}
                  onkeydown={tabKeyed}
                >
                  {name}
                </button>
              {/each}
            </div>
            <div class="tabbed" id="{id}-catalog" role="tabpanel" aria-labelledby="{id}-tab-{kind}">
              {#if kind === 'squadron'}
                <PointsBar
                  label="Squadrons"
                  unit="points"
                  points={cost(squadrons)}
                  limit={squadronPoints($lobby.settings.points_limit, rules)}
                />
              {/if}
              {@render catalogList()}
            </div>
          {:else}
            {@render catalogList()}
          {/if}
        {/if}

        {#snippet catalogList()}
          <ul class="catalog" aria-label="{kind === 'ship' ? 'Ships' : 'Squadrons'} of the {sideName(side)}">
            {#each groups as group (group.key)}
              <li class="hull" data-hull={group.key}>
                <div class="drawing"><ShipSilhouette card={group.cards[0]} /></div>
                <ul class="cards">
                  {#each group.cards as card (card.id)}
                    <li class={['row', { open: card.id === open?.id }]}>
                      <button class="pick" type="button" aria-pressed={card.id === open?.id} onclick={() => pick(card)}>
                        <span class="about">
                          <span class="name">{card.name}</span>
                          {#if card.kind === 'ship'}
                            <span class="muted small">
                              {titled(card.size)} {card.kind}{card.flotilla ? ' · Flotilla' : ''} · {card.points} points
                            </span>
                            <span class="muted small">
                              Hull {card.hull} · Command {card.command} · Squadron {card.squadron} · Engineering
                              {card.engineering}
                            </span>
                          {:else}
                            <span class="muted small">
                              {typeWords(card)}Squadron{card.unique ? ' · Unique' : ''} · {card.points} points
                            </span>
                            <span class="muted small">
                              Speed {card.speed} · Hull {card.hull}
                              {#if card.keywords.length}· {keywordNames(card)}{/if}
                            </span>
                          {/if}
                          {#if isFull(card)}<span class="small">Unique: one is the most a fleet may hold.</span>{/if}
                        </span>
                      </button>
                      <div class="count">
                        <span class="number held"
                          >{countOf(card)}{' '}<span class="visually-hidden">in your fleet</span></span
                        >
                        <Button
                          size="small"
                          disabled={!connected || countOf(card) === 0}
                          onclick={(event) => removeOne(card, event.currentTarget.parentElement)}
                        >
                          <span>Remove <span class="visually-hidden">one {card.name}</span></span>
                        </Button>
                        <Button
                          size="small"
                          variant="primary"
                          disabled={!connected || isFull(card)}
                          onclick={(event) => add(card, event.currentTarget.parentElement)}
                        >
                          <span>Add <span class="visually-hidden">{card.name}</span> to fleet</span>
                        </Button>
                      </div>
                    </li>
                  {/each}
                </ul>
              </li>
            {/each}
          </ul>
        {/snippet}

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
            {#if squadronLines.length}
              <ul class="list" aria-label="Your squadrons">
                {#each squadronLines as line, index (line.id)}
                  <li class="squadrons">
                    <span class="listed-name"><span class="number">{line.count} ×</span> {line.name}</span>
                    {#if line.points !== null}<span class="muted number">{line.points} points</span>{/if}
                    <Button
                      size="small"
                      disabled={!connected}
                      data-remove
                      onclick={() => removeSquadron(line.id, index)}
                    >
                      <span>Remove one <span class="visually-hidden">{line.name} from your fleet</span></span>
                    </Button>
                  </li>
                {/each}
              </ul>
              {#if !hasSquadrons}
                <p class="error">{TEXT.squadronsOff}</p>
                <div>
                  <Button size="small" disabled={!connected} onclick={removeSquadrons}>Take out all squadrons</Button>
                </div>
              {/if}
            {/if}
          </div>
        </Panel>
      </section>

      <div class="detail" bind:this={detail}>
        {#if open?.kind === 'ship'}
          <ShipCard card={open} side={sideName(open.faction)} />
        {:else if open}
          <SquadronCard card={open} side={sideName(open.faction)} {cards} />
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
                    Ready: {fleetSize(other)}
                  {:else}
                    Building a fleet: {fleetSize(other)} so far
                  {/if}
                </p>
                <p class="muted small">
                  Their {offersSquadrons ? 'fleet stays' : 'ships stay'} hidden until both fleets are ready.
                </p>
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
          {:else if problems.length && (fleet.length || squadrons.length)}
            <div class="problems">
              <p>Before you can be ready:</p>
              <ul aria-label="What is wrong with your fleet">
                {#each problems as problem, index (index)}<li>{problem}</li>{/each}
              </ul>
            </div>
          {/if}
          {#if $lastError && $lastError !== broughtBack}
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

  .tabs {
    display: grid;
    grid-auto-columns: 1fr;
    grid-auto-flow: column;
    gap: var(--space-1);
  }

  /* As the ships' tabs at the game table: the chosen one has an accent edge, a lighter ground and `aria-selected`. */
  .tab {
    min-height: var(--control-height);
    padding: 0 var(--space-3);
    border: var(--border-width) solid var(--color-line);
    background: none;
    color: var(--color-text-muted);
    font-family: var(--font-display);
    font-size: var(--text-sm);
    font-weight: var(--weight-display-strong);
    letter-spacing: var(--tracking-label);
    cursor: pointer;
  }

  .tab:hover {
    border-color: var(--color-line-strong);
    color: var(--color-text);
  }

  .tab.on {
    border-color: var(--color-accent);
    background: var(--color-dial);
    color: var(--color-text);
  }

  .tabbed {
    display: grid;
    gap: var(--space-4);
    min-width: 0;
  }

  /* A hull, or a type of squadron: its drawing once, its cards beside it; on a narrow screen the cards go under it. */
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

  .listed {
    display: grid;
    gap: var(--space-3);
  }

  .squadrons {
    display: grid;
    grid-template-columns: minmax(0, 1fr) auto auto;
    align-items: center;
    gap: var(--space-1) var(--space-3);
  }

  .listed-name {
    overflow-wrap: anywhere;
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
