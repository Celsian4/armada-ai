<!--
  The game table: the round and its phases on top, the table in the middle (drawn to scale, with
  zoom), and a side column for going ship by ship: a tab per ship, the chosen ship's state, and
  under it whatever the game is waiting for. The battle log is under the table.

  Everything shown is one `game` message (the reader's own view: lib/types.ts `GameView`). The page
  holds nothing of the game but which ship is chosen and which overlays are on.

  Decisions. When the pending decision is the reader's own, its control is shown: the one
  lib/decisions.ts names for its `kind`, or `DecisionPanel` (every option as a button) for any
  other, so no decision can leave the game stuck. Every answer carries the view's `answered` count;
  the server refuses a stale or doubled answer with a sentence, shown here, and the next `game`
  message is the truth either way. While an answer is on its way nothing more is sent (lib/sender).
  When the decision is somebody else's there are no controls: a line says who is deciding what,
  or whose bot is thinking.

  Hidden information: the page draws what the view holds. The opponent's unrevealed dials are the
  server's `null` and a count: drawn face down. Nothing is inferred.

  Layout slots (Task 17 builds on these): `.top` (tracker), `.board` (overlay switches, the
  `PlayArea` with its `overlays` snippet for anything drawn on the table), `.side` (ship tabs,
  ship panel, and `.turn`: the decision's control), `.log`.
-->
<script lang="ts">
  import { tick, untrack } from 'svelte'

  import BattleLog from '../components/BattleLog.svelte'
  import PhaseTracker from '../components/PhaseTracker.svelte'
  import PlayArea from '../components/PlayArea.svelte'
  import ShipPanel from '../components/ShipPanel.svelte'
  import ShipTabs from '../components/ShipTabs.svelte'
  import SideMark from '../components/SideMark.svelte'
  import ZoomButtons from '../components/ZoomButtons.svelte'
  import { SIDE_TONES, TEXT } from '../config'
  import { api } from '../lib/api'
  import { artFor } from '../lib/art'
  import type { Connection } from '../lib/connection'
  import { controlFor } from '../lib/decisions'
  import { botLabel } from '../lib/format'
  import { sender } from '../lib/sender.svelte'
  import { leave } from '../lib/session'
  import { type TablePlayer, type TableView, type Tone, pointsOf } from '../lib/table'
  import type { Catalog, LobbySeat, Options, PendingDecision, SceneShip } from '../lib/types'
  import { Button, ConnectionStatus } from '../lib/ui'
  import { type Zoom, WHOLE_TABLE } from '../lib/zoom'
  import { type Speaker, eventSentence, optionShip, playerName, shipNumber, shipTitle, waitingLine } from '../lib/wording'

  let { connection }: { connection: Connection } = $props()
  const { lobby, game, thinking, lastError, status } = $derived(connection)

  // ---- what the scene does not say: labels for bots, and the cards' own numbers (hull, shields, command) ----
  let options = $state<Options | null>(null)
  let catalog = $state<Catalog | null>(null)
  let catalogMissing = $state(false)
  void api.options().then((answer) => (options = answer), () => undefined) // a bot is then called by its id
  void api.catalog().then((answer) => (catalog = answer), () => (catalogMissing = true))

  // ---- who is who ----
  const view = $derived($game)
  const scene = $derived(view?.scene ?? null)
  const you = $derived(view?.you ?? null)
  const seats = $derived($lobby?.seats ?? [])
  const seatName = (seat: LobbySeat | undefined, index: number) =>
    !seat ? `Player ${index + 1}` : seat.bot === null ? seat.name || `Player ${index + 1}` : botLabel(seat.bot, options)
  const toneOf = (seat: LobbySeat | undefined): Tone => (seat ? (SIDE_TONES[seat.faction] ?? 'plain') : 'plain')
  /** One entry per player of the game (the scene's count; the lobby's names). */
  const playerCount = $derived(Math.max(scene?.players.length ?? 0, seats.length))
  const players = $derived(
    Array.from({ length: playerCount }, (_, index): TablePlayer => {
      const name = seatName(seats[index], index)
      return index === you
        ? { name: 'You', tone: toneOf(seats[index]), edge: 'Your edge' }
        : { name, tone: toneOf(seats[index]), edge: `${name}'s edge` }
    }),
  )
  const who = $derived<Speaker>({ you, names: players.map((player) => player.name) })
  const wording = $derived(scene ? { scene, who } : null)

  // ---- the decision ----
  const pending = $derived(scene?.pending ?? null)
  const decision = $derived<PendingDecision | null>(pending?.type === 'decision' ? pending : null)
  /** The reader's own decision, with its options: the only kind that gets controls. */
  const mine = $derived(decision !== null && decision.player === you && decision.options !== null ? decision : null)
  const Control = $derived(mine ? controlFor(mine.kind) : null)

  const outbox = sender(() => connection)
  const connected = $derived($status === 'open')
  const busy = $derived(!connected || outbox.pending)

  /** Whether keyboard focus was on the decision when it was answered: it then goes to what follows. */
  let turnBox = $state<HTMLElement>()
  let follow = false

  function answer(option: number): void {
    if (!view) return
    follow = turnBox?.contains(document.activeElement) ?? false
    outbox.send({ type: 'answer', option, answered: view.answered })
  }
  function course(clicks: number[], side: string | null): void {
    if (!view) return
    follow = turnBox?.contains(document.activeElement) ?? false
    outbox.send({ type: 'course', clicks, side, answered: view.answered })
  }

  /** A refusal arrives as a clause ("that decision has already been answered"): shown as a sentence. */
  function asSentence(text: string): string {
    const clause = text.trim()
    return clause.charAt(0).toUpperCase() + clause.slice(1) + (/[.!?]$/.test(clause) ? '' : '.')
  }

  const turnLine = $derived.by(() => {
    if (!scene || !wording) return 'Waiting for the game server…'
    if (scene.game_over) return 'The game is over.'
    if ($thinking !== null && $thinking !== you) return `${playerName(who, $thinking)} is thinking…`
    if (decision) return waitingLine(decision, wording)
    return 'The game is working out what happens next…'
  })
  const resultLine = $derived.by(() => {
    const result = scene?.result
    if (!result) return null
    const score = result.scores.join(' to ')
    if (result.winner === null) return `A draw, ${score}.`
    return `${result.winner === you ? 'You' : playerName(who, result.winner)} won by ${result.margin} (${score}).`
  })
  /** Who the game waits for, for the top row. */
  const turnOf = $derived.by(() => {
    if (!scene || scene.game_over || !decision) return null
    return { player: decision.player, text: decision.player === you ? 'Your decision' : `${playerName(who, decision.player)}'s decision` }
  })

  // ---- ship by ship ----
  /** The reader's own ships first, then the others, each side in the server's order. */
  const ships = $derived.by(() => {
    const all = scene?.ships ?? []
    return [...all.filter((ship) => ship.owner === you), ...all.filter((ship) => ship.owner !== you)]
  })
  let picked = $state<number | null>(null)
  const chosen = $derived<SceneShip | null>(ships.find((ship) => ship.uid === picked) ?? ships[0] ?? null)
  const selected = $derived(chosen?.uid ?? null)
  const cardOf = (ship: SceneShip) => catalog?.cards.find((card) => card.id === ship.card_id) ?? null

  /** The ship a decision is about: the engine's `ship`, or the reader's own ship of an attack. */
  function shipAbout(asked: PendingDecision): number | null {
    if (asked.ship !== null) return asked.ship
    for (const key of ['attacker', 'defender']) {
      const uid = asked.context.find(([name]) => name === key)?.[1]
      if (typeof uid === 'number' && scene?.ships.some((ship) => ship.uid === uid && ship.owner === you)) return uid
    }
    return null
  }

  // Each new decision of the reader's brings its ship to the front; the reader may then look elsewhere.
  $effect(() => {
    void view?.answered
    const about = mine ? shipAbout(mine) : null
    if (about !== null) untrack(() => (picked = about))
  })

  // What follows an answer gets the focus the answered control had.
  $effect(() => {
    void view?.answered
    if (!follow) return
    follow = false
    void tick().then(() => turnBox?.focus())
  })

  /** What the tabs say of the ships right now: which ones the pending decision lets the reader activate. */
  const notes = $derived.by(() => {
    const out: Record<number, string> = {}
    if (mine?.kind === 'activate_ship')
      for (const option of mine.options ?? []) {
        const uid = optionShip(option)
        if (uid !== null) out[uid] = 'Can activate'
      }
    return out
  })

  let playArea = $state<ReturnType<typeof PlayArea>>()
  let zoom = $state<Zoom>(WHOLE_TABLE)
  function select(uid: number): void {
    picked = uid
  }
  function find(ship: SceneShip): void {
    playArea?.showSpot([ship.pose[0], ship.pose[1]])
  }

  // ---- overlays ----
  let showZones = $state(true)
  let showArcs = $state(false)
  /** Ships still in play, with or without their hull zone lines. */
  const onTable = $derived(
    (scene?.ships ?? []).filter((ship) => !ship.destroyed).map((ship) => (showZones ? ship : { ...ship, zones: [] })),
  )
  const uid = $props.id()
  const clipId = `table-clip-${uid}`

  // ---- the log ----
  const logLines = $derived(scene && wording ? scene.events.map((event) => eventSentence(event, wording)) : [])

  const PANEL_ID = 'ship-panel'
  const tabId = (uid: number) => `ship-tab-${uid}`
</script>

<div class="game" style:--table-width={scene?.play_area.width} style:--table-depth={scene?.play_area.depth}>
  <header class="top">
    <div class="title">
      <h1 class="label">Game table</h1>
      <p class="round" data-round>Round <span class="number">{scene?.round ?? '–'}</span></p>
    </div>
    <PhaseTracker phase={scene?.phase ?? ''} over={scene?.game_over ?? false} />
    <span class="gap"></span>
    {#if turnOf}
      <span class="whose"><SideMark player={turnOf.player} tone={players[turnOf.player]?.tone ?? 'plain'} />{turnOf.text}</span>
    {/if}
    {#if scene}
      <span class="score">
        <span class="muted">Score</span>
        {#each scene.players as player, index (player.index)}
          {#if index}<span class="muted" aria-hidden="true">–</span>{/if}
          <span><span class="visually-hidden">{players[player.index]?.name}: </span><span class="number">{player.score}</span></span>
        {/each}
      </span>
    {/if}
    <ConnectionStatus {status} />
    <Button size="small" variant="quiet" onclick={leave}>Leave game</Button>
  </header>

  <section class="board" aria-label="Table">
    {#if scene}
      <div class="tools">
        <span class="label">Show</span>
        <button type="button" class="switch" aria-pressed={showZones} onclick={() => (showZones = !showZones)}>Hull zones</button>
        <button type="button" class="switch" aria-pressed={showArcs} onclick={() => (showArcs = !showArcs)}>Firing arcs</button>
        {#if showArcs}
          <span class="muted small">
            {chosen && !chosen.destroyed ? `Arcs of ${shipTitle(scene, chosen.uid)}.` : 'Choose a ship to see its arcs.'}
          </span>
        {/if}
        <span class="gap"></span>
        <ZoomButtons bind:zoom />
      </div>
      <PlayArea
        bind:this={playArea}
        area={scene.play_area}
        viewer={you}
        obstacles={scene.obstacles}
        ships={onTable}
        {players}
        label="Play area. Choose a ship here or in the list of ships; plus and minus zoom, the arrow keys move a zoomed view."
        zoomable
        bind:zoom
        zoomButtons={false}
        {selected}
        nameAlways={(ship) => !artFor({ id: ship.card_id })}
        onship={(ship) => 'uid' in ship && select(ship.uid)}
      >
        {#snippet overlays(table: TableView)}
          {#if showArcs && chosen && !chosen.destroyed}
            <clipPath id={clipId}><rect width={table.width} height={table.depth} /></clipPath>
            <g class={['arcs', `tone-${players[chosen.owner]?.tone ?? 'plain'}`]} clip-path="url(#{clipId})">
              {#each chosen.arcs as [zone, outline] (zone)}
                <polygon data-arc={zone} points={pointsOf(outline)} />
              {/each}
            </g>
          {/if}
        {/snippet}
      </PlayArea>
    {:else}
      <p class="muted">The table is being laid out…</p>
    {/if}
  </section>

  <aside class="side" aria-label="Ships and decisions">
    {#if scene && chosen}
      <ShipTabs
        {ships}
        {players}
        numberOf={(uid) => shipNumber(scene, uid)}
        {selected}
        onselect={select}
        {notes}
        panelId={PANEL_ID}
        {tabId}
        {you}
      />
    {/if}

    <div class="turn" bind:this={turnBox} tabindex="-1">
      {#if $lastError}<p class="refusal" role="alert">{asSentence($lastError)}</p>{/if}
      {#if outbox.notSent}<p class="refusal" role="alert">{TEXT.notSent}</p>{/if}
      {#if view && mine && Control}
        <section class="card decision chamfer" aria-label="Your decision">
          <span class="label yours">Your decision</span>
          <!-- Each decision starts its control afresh (a dial that was turned, a list that was scrolled). -->
          {#key view.answered}
            <Control {view} decision={mine} {who} {catalog} {busy} {selected} {select} {answer} {course} />
          {/key}
        </section>
      {:else}
        <p class="waiting" role="status">{turnLine}</p>
        {#if resultLine}<p class="result">{resultLine}</p>{/if}
      {/if}
    </div>

    {#if scene && chosen}
      <div class="card chamfer">
        <ShipPanel
          ship={chosen}
          title={shipTitle(scene, chosen.uid)}
          owner={players[chosen.owner] ?? { name: `Player ${chosen.owner + 1}`, tone: 'plain' }}
          mine={chosen.owner === you}
          card={cardOf(chosen)}
          id={PANEL_ID}
          labelledby={tabId(chosen.uid)}
          onfind={() => find(chosen)}
        />
        {#if catalogMissing}<p class="muted small">{TEXT.catalogMissing}</p>{/if}
      </div>
    {/if}
  </aside>

  <div class="log"><BattleLog lines={logLines} /></div>
</div>

<style>
  .game {
    --row-gap: var(--space-3);
    /* What the window's height leaves for the table: under the top row and the switches, above the log. */
    --play-area-max-height: max(
      var(--table-min-height),
      calc(100dvh - var(--table-header) - var(--table-toolbar) - var(--table-log-height) - 5 * var(--row-gap))
    );
    display: grid;
    grid-template:
      'top top' var(--table-header)
      'board side' auto
      'log side' minmax(var(--table-log-height), 1fr)
      / minmax(0, 1fr) var(--table-side-width);
    gap: var(--row-gap) var(--space-4);
    height: 100dvh;
    padding: 0 var(--space-4) var(--row-gap);
  }

  .top {
    grid-area: top;
    display: flex;
    align-items: center;
    gap: var(--space-2) var(--space-4);
    min-width: 0;
    border-bottom: var(--border-width) solid var(--color-line);
  }

  .title {
    white-space: nowrap;
  }

  .round {
    font-family: var(--font-display);
    font-size: var(--text-lg);
    font-weight: var(--weight-display-strong);
    line-height: var(--leading-tight);
  }

  .gap {
    flex: 1;
  }

  .whose,
  .score {
    display: inline-flex;
    align-items: center;
    gap: var(--space-2);
    font-size: var(--text-sm);
    white-space: nowrap;
  }

  .whose {
    font-family: var(--font-display);
    font-weight: var(--weight-display-strong);
  }

  .board {
    grid-area: board;
    display: grid;
    align-content: start;
    justify-items: center;
    gap: var(--row-gap);
    min-width: 0;
  }

  .tools {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-self: stretch;
    gap: var(--space-2);
    min-height: var(--table-toolbar);
  }

  /* An overlay's switch: `aria-pressed` says whether it is on; the filled mark shows it. */
  .switch {
    display: inline-flex;
    align-items: center;
    gap: var(--space-2);
    min-height: var(--control-height-small);
    padding: 0 var(--space-3);
    border: var(--border-width) solid var(--color-line);
    background: none;
    color: var(--color-text-muted);
    font-size: var(--text-sm);
    cursor: pointer;
  }

  .switch::before {
    content: '';
    width: var(--mark-size);
    height: var(--mark-size);
    border: var(--border-width) solid currentcolor;
  }

  .switch[aria-pressed='true'] {
    border-color: var(--color-accent);
    background: var(--color-dial);
    color: var(--color-text);
  }

  .switch[aria-pressed='true']::before {
    background: var(--color-accent);
    border-color: var(--color-accent);
  }

  .switch:hover {
    color: var(--color-text);
  }

  /* A firing arc's edges, from the scene's own outlines, cut off at the table's edge. */
  .arcs {
    --tone: var(--color-accent);
    fill: none;
    stroke: var(--tone);
    stroke-width: var(--table-line-width);
    stroke-dasharray: var(--table-arc-dash);
    stroke-opacity: var(--table-arc-opacity);
    pointer-events: none;
  }

  .arcs.tone-empire {
    --tone: var(--color-empire);
  }

  .arcs.tone-rebels {
    --tone: var(--color-rebels);
  }

  .arcs polygon {
    vector-effect: non-scaling-stroke;
  }

  .side {
    grid-area: side;
    /* Hidden words inside (placed out of the flow) scroll with it, instead of making the page taller. */
    position: relative;
    display: flex;
    flex-direction: column;
    gap: var(--row-gap);
    min-height: 0;
    padding-left: var(--space-4);
    border-left: var(--border-width) solid var(--color-line);
    overflow-y: auto;
    /* As tall as the rows beside it, however much it holds: it scrolls by itself, the page does not. */
    contain: size;
  }

  .card {
    display: grid;
    flex: none;
    gap: var(--space-2);
    padding: var(--space-3) var(--space-4);
    background: var(--color-panel);
  }

  .turn {
    display: grid;
    flex: none;
    gap: var(--space-2);
  }

  .turn:focus-visible {
    outline-offset: calc(-1 * var(--focus-ring-width));
  }

  .yours {
    color: var(--color-accent);
  }

  .waiting {
    padding: var(--space-3) var(--space-4);
    border: var(--border-width) dashed var(--color-line-strong);
    font-family: var(--font-display);
    font-size: var(--text-md);
  }

  .result {
    font-family: var(--font-display);
    font-size: var(--text-lg);
    font-weight: var(--weight-display-strong);
  }

  .refusal {
    color: var(--color-alert);
    font-weight: var(--weight-body-strong);
  }

  .small {
    font-size: var(--text-sm);
  }

  .log {
    grid-area: log;
    position: relative;
    display: grid;
    min-height: 0;
  }

  /*
   * A narrow window (a phone, a small tablet upright): one column, the page scrolls. (A media query
   * cannot read a custom property, so its width is written here: two side columns' worth.)
   */
  @media (max-width: 60rem) {
    .game {
      --play-area-max-height: calc(100dvh - var(--table-header));
      grid-template: 'top' auto 'board' auto 'side' auto 'log' auto / minmax(0, 1fr);
      height: auto;
      padding: 0 var(--space-3) var(--space-4);
    }

    .top {
      flex-wrap: wrap;
      padding: var(--space-2) 0;
    }

    .side {
      padding-left: 0;
      border-left: 0;
      overflow-y: visible;
      contain: none;
    }

    .log {
      max-height: var(--table-min-height);
    }
  }
</style>
