<!--
  Setup: the players take turns putting one ship at a time into their deployment zone, each with a
  speed. The table, whose turn it is, the next ship and the speeds it may take are the server's
  (`setup` messages); this page only steers a ghost of the next ship and asks: `place` with the
  ghost's pose and the chosen speed, or `auto_place` for a place of the server's choosing.

  The server decides what is legal. The page never moves the ghost into a legal place by itself: it
  sends what the player set, and shows the server's refusal (a sentence, shown as it came) above
  the table and beside "Place ship", with the ghost left where it was. (It does say when the ghost
  is not wholly inside the zone the server sent, since that much can be seen from the message;
  "Place ship" stays available all the same.)

  Steering the ghost, each way complete by itself: the pointer (it follows the mouse until a click
  sets the spot; a tap sets it on a touch screen), the keyboard while the table has focus (arrows,
  Q and E, Enter; no handler outside the table), and the move and rotate buttons. "Place ship"
  works once the spot is set by one of them: where the mouse last was is not a choice.

  The focus stays where the player put it for the whole stage. The table is a stop for the Tab key
  on every turn (its keys do nothing while there is no ghost), and the buttons are always in the
  page: when one cannot be used it says so with `aria-disabled` and does nothing (a `disabled`
  button, or one taken out of the page, would drop the focus to the top of the page after every
  ship).

  Which ship is which: a ship is called by the name its player gave it, or else by its card's. The side
  column lists both fleets ship by ship (placed, next, waiting; a named ship with its class), and
  the table writes the names by the ships unless the player turns that off; a tap or click on a
  ship names it either way.

  `auto_place` places one ship (the players still alternate). "Place all my ships automatically"
  is this page asking again on each of the player's turns until every ship is down, the player
  stops it, the server refuses, or no answer comes (it never asks twice for one turn).

  Each player sees their own zone at the bottom of the screen (lib/table.ts); what is sent is
  always in the server's coordinates, and what is read out is as the player sees it.
-->
<script lang="ts">
  import { untrack } from 'svelte'

  import PlayArea from '../components/PlayArea.svelte'
  import ShipToken from '../components/ShipToken.svelte'
  import SideMark from '../components/SideMark.svelte'
  import { SETUP_KEYS, SETUP_STEPS, SIDE_TONES, TABLE_ONE_COLUMN_QUERY, TEXT } from '../config'
  import { api } from '../lib/api'
  import { artFor } from '../lib/art'
  import type { Connection } from '../lib/connection'
  import { botLabel, factionName, titled } from '../lib/format'
  import { mediaQuery } from '../lib/media.svelte'
  import { sender } from '../lib/sender.svelte'
  import { leave } from '../lib/session'
  import {
    type TablePlayer,
    type TablePose,
    type Tone,
    HEADING_UP_DEG,
    baseAt,
    centreOf,
    poseAsSeen,
    screenStepToTable,
    tableView,
    withinBounds,
    wrapDegrees,
  } from '../lib/table'
  import type { Catalog, ClientMessage, LobbySeat, Options, Point, SetupView } from '../lib/types'
  import { Button, ChoicePills, ConnectionStatus, Panel } from '../lib/ui'
  import { classTitles } from '../lib/wording'

  let { connection }: { connection: Connection } = $props()
  const { lobby, setup, lastError, status } = $derived(connection)

  // ---- names (the server's labels for bots, sides and cards; the page works without them) ----
  let options = $state<Options | null>(null)
  void api.options().then(
    (answer) => (options = answer),
    () => undefined, // a bot is then called by its id and a side by its own name: nothing is lost
  )
  let catalog = $state<Catalog | null>(null)
  void api.catalog().then(
    (answer) => (catalog = answer),
    () => undefined, // a ship still to come is then called as the table's messages name its card, or by the card's id
  )

  // ---- the seats ----
  const seats = $derived($lobby?.seats ?? [])
  const me = $derived.by(() => {
    const index = seats.findIndex((seat) => seat.is_you)
    return index < 0 ? null : index
  })
  const seatName = (seat: LobbySeat) => (seat.bot === null ? seat.name : botLabel(seat.bot, options))
  const toneOf = (seat: LobbySeat): Tone => SIDE_TONES[seat.faction] ?? 'plain'
  const players = $derived(
    seats.map((seat, index): TablePlayer => {
      const name = seatName(seat)
      return index === me
        ? { name: 'You', tone: toneOf(seat), edge: 'Your edge' }
        : { name, tone: toneOf(seat), edge: `${name}'s edge` }
    }),
  )

  // ---- the turn ----
  const next = $derived($setup?.next ?? null)
  /** What the ship to place now is called. */
  const nextName = $derived(next ? (next.given_name ?? next.name) : '')
  const myTurn = $derived(next !== null && next.player === me)
  const mineLeft = $derived($setup && me !== null ? ($setup.unplaced[me]?.length ?? 0) : 0)
  /** Who the page waits for while it is not the player's turn. */
  const otherName = $derived.by(() => {
    const other = next ? seats[next.player] : undefined
    return other ? seatName(other) : 'the other player'
  })

  // ---- the fleets, ship by ship ----
  interface FleetShip {
    /** The name its player gave it, or its card's. */
    name: string
    /** Its class and number, when it has a name of its own: "CR90 Corvette A 2". */
    klass: string | null
    /** On the table; the first of the fleet still to place; or behind that one. */
    state: 'placed' | 'next' | 'waiting'
  }
  const STATE_WORDS = { placed: 'Placed', next: 'Next', waiting: 'Waiting' } as const

  /** A card's name: as the table's own messages name it, else the catalog's, else its id. */
  function cardName(table: SetupView, cardId: string): string {
    if (table.next?.card_id === cardId) return table.next.name
    const known = table.ships.find((ship) => ship.card_id === cardId)?.name
    return known ?? catalog?.cards.find((card) => card.id === cardId)?.name ?? titled(cardId)
  }

  /** A player's ships in the order they are placed (the fleet's own): those on the table, then those still to come. */
  function fleetOf(table: SetupView, player: number): FleetShip[] {
    const down = table.ships.filter((ship) => ship.owner === player)
    const toCome = table.unplaced[player] ?? []
    const ships = [
      ...down.map((ship) => ({ card: ship.name, given: ship.given_name, state: 'placed' as const })),
      ...toCome.map((cardId, place) => ({
        card: cardName(table, cardId),
        given: table.unplaced_names[player]?.[place],
        state: place === 0 ? ('next' as const) : ('waiting' as const),
      })),
    ]
    const classes = classTitles(ships.map((ship) => ship.card))
    return ships.map(({ card, given, state }, index) =>
      given ? { name: given, klass: classes[index], state } : { name: card, klass: null, state },
    )
  }
  const placedIn = (ships: FleetShip[]) => ships.filter((ship) => ship.state === 'placed').length
  /** The ship I place next, on this turn or my next one. */
  const mine = $derived($setup && me !== null ? fleetOf($setup, me).find((ship) => ship.state === 'next') : undefined)

  // ---- the ghost: where the next ship would go, until it is steered the middle of my zone, facing the other side ----
  interface Steered extends TablePose {
    /** Which ship this is the ghost of: a new ship starts afresh. */
    ship: string
    /** The spot is set, by a click, a key or a button: the pointer no longer carries the ghost along. */
    pinned: boolean
  }
  let steered = $state<Steered | null>(null)

  const view = $derived($setup ? tableView($setup.play_area, me) : null)
  const shipKey = $derived(next ? `${next.player}:${next.index}` : '')
  const myZone = $derived($setup && me !== null ? ($setup.zones[me] ?? null) : null)
  const start = $derived.by((): TablePose | null => {
    if (!$setup || !myZone) return null
    const [x, y] = centreOf(myZone)
    // Toward the far edge: a zone in the lower half of the table (in its y) faces up the y axis.
    return { x, y, headingDeg: y < $setup.play_area.depth_mm / 2 ? HEADING_UP_DEG : -HEADING_UP_DEG }
  })
  const ghost = $derived.by((): (TablePose & { pinned: boolean }) | null => {
    if (!myTurn || !start) return null
    return steered?.ship === shipKey ? steered : { ...start, pinned: false }
  })
  const ghostBase = $derived(ghost && next ? baseAt(ghost, next.base_mm.width_mm, next.base_mm.length_mm) : null)
  const outside = $derived(ghostBase !== null && myZone !== null && !withinBounds(ghostBase, myZone))
  /** The ghost's pose in words, as the player sees the table (what is sent is the server's own). */
  const seen = $derived(ghost && view ? poseAsSeen(view, ghost) : null)

  function steer(change: Partial<TablePose>, pinned = true): void {
    if (!ghost) return
    steered = { ...ghost, ...change, ship: shipKey, pinned }
  }

  const follow = (point: Point) => {
    if (ghost && !ghost.pinned) steer({ x: point[0], y: point[1] }, false)
  }
  const setSpot = (point: Point) => steer({ x: point[0], y: point[1] })
  /** Anticlockwise is to the left, as both players see the table. */
  const turn = (degrees: number) => ghost && steer({ headingDeg: wrapDegrees(ghost.headingDeg + degrees) })
  /** A step as the player sees the table: to their right and up their screen. */
  function nudge(right: number, up: number): void {
    if (!ghost || !view) return
    const [dx, dy] = screenStepToTable(view, right, up)
    steer({ x: ghost.x + dx, y: ghost.y + dy })
  }

  function keyed(event: KeyboardEvent): void {
    if (!ghost || event.altKey || event.ctrlKey || event.metaKey) return
    const key = event.key.length === 1 ? event.key.toLowerCase() : event.key
    const step = event.shiftKey ? SETUP_STEPS.nudgeFineMm : SETUP_STEPS.nudgeMm
    const angle = event.shiftKey ? SETUP_STEPS.rotateFineDeg : SETUP_STEPS.rotateDeg
    if (key === SETUP_KEYS.left) nudge(-step, 0)
    else if (key === SETUP_KEYS.right) nudge(step, 0)
    else if (key === SETUP_KEYS.up) nudge(0, step)
    else if (key === SETUP_KEYS.down) nudge(0, -step)
    else if (key === SETUP_KEYS.rotateLeft) turn(angle)
    else if (key === SETUP_KEYS.rotateRight) turn(-angle)
    else if (key === SETUP_KEYS.place) place()
    else return
    event.preventDefault() // the arrows would scroll the page
  }

  /** The four move buttons, laid out as the arrow keys are. */
  const MOVES = [
    { name: 'Move up', sign: '↑', where: 'up', right: 0, up: 1 },
    { name: 'Move left', sign: '←', where: 'left', right: -1, up: 0 },
    { name: 'Move down', sign: '↓', where: 'down', right: 0, up: -1 },
    { name: 'Move right', sign: '→', where: 'right', right: 1, up: 0 },
  ] as const

  // ---- ship names on the table ----
  let showNames = $state(true)
  /** A placed ship the player tapped or clicked (its place in the table's list): outlined and named. */
  let picked = $state<number | null>(null)

  // ---- speed: one of the speeds the server allows this ship ----
  let speedWanted = $state('')
  const speed = $derived(next ? (next.speeds.find((s) => String(s) === speedWanted) ?? next.speeds[0]) : null)

  // ---- sending: one question at a time (lib/sender: the wait ends on the server's `setup` message or its refusal) ----
  const outbox = sender(() => connection)
  const connected = $derived($status === 'open')
  /** Whether a ship can be asked for now at all: my turn, connected, and no answer still on its way. */
  const canAsk = $derived(myTurn && connected && !outbox.pending)
  const canPlace = $derived(canAsk && ghost !== null && ghost.pinned)

  function send(message: ClientMessage): boolean {
    autoStalled = false
    return outbox.send(message)
  }

  function place(): void {
    if (!canPlace || !ghost || speed === null || speed === undefined) return
    send({ type: 'place', x: ghost.x, y: ghost.y, heading_deg: ghost.headingDeg, speed })
  }

  // ---- automatic placing ----
  let autoAll = $state(false)
  /** The loop stopped because the server did not answer its last question. */
  let autoStalled = $state(false)
  /** The loop has asked and not heard yet (a wait that ran out before the loop began is not the loop's). */
  let autoAsked = false

  function autoOne(): void {
    if (canAsk) send({ type: 'auto_place' })
  }

  function toggleAutoAll(): void {
    if (!autoAll) connection.clearError()
    autoStalled = false
    autoAsked = false
    autoAll = !autoAll
  }

  $effect(() => {
    if (!autoAll) return
    if ($lastError !== null || mineLeft === 0) {
      autoAll = false // refused (the sentence is above the table), or done
    } else if (autoAsked && outbox.unanswered) {
      // No answer in time. The question may still be answered: asking again could be asking out of turn.
      autoAll = false
      autoStalled = true
    } else if (canAsk) {
      untrack(() => {
        autoAsked = send({ type: 'auto_place' })
      })
    }
  })

  // ---- words ----
  const turnLine = $derived.by(() => {
    if (!$setup) return 'Waiting for the table.'
    if (!next) return 'Every ship is placed. The battle is about to begin.'
    if (myTurn) return `Your turn: place ${nextName}.`
    return `${titled(otherName)} is placing ${nextName}.`
  })

  const whole = (value: number) => Math.round(value)

  // ---- the layout: one column in a window as narrow as the game table's one-column layout ----
  const narrow = mediaQuery(TABLE_ONE_COLUMN_QUERY)
</script>

<div
  class={['setup', { stacked: narrow.matches }]}
  style:--table-width={$setup?.play_area.width_mm}
  style:--table-depth={$setup?.play_area.depth_mm}
>
  <header class="top">
    <h1>Deploy your fleet</h1>
    <div class="corner">
      <ConnectionStatus {status} />
      <Button variant="quiet" size="small" onclick={leave}>Leave game</Button>
    </div>
  </header>

  <p class="turn" role="status" aria-label="Turn">{turnLine}</p>
  <!-- The one place a refusal is announced; it is written again beside "Place ship", without a second announcement. -->
  {#if $lastError}<p class="refusal" role="alert">{$lastError}</p>{/if}
  {#if outbox.notSent}<p class="refusal" role="alert">{TEXT.notSent}</p>{/if}

  <div class="layout">
    <div class="table-column">
      {#if $setup}
        <PlayArea
          area={$setup.play_area}
          viewer={me}
          obstacles={$setup.obstacles}
          ships={$setup.ships}
          zones={$setup.zones}
          highlightZone={myTurn ? me : null}
          {players}
          label={myTurn && next
            ? `Play area: steer ${nextName} into your deployment zone`
            : 'Play area: nothing to steer until your turn'}
          describedby="setup-help"
          focusable
          application
          pointer={myTurn}
          names={showNames ? 'always' : 'hover'}
          nameAlways={(ship) => !artFor(ship)}
          selected={picked}
          onship={(_ship, key) => (picked = picked === key ? null : key)}
          onhover={follow}
          onpoint={setSpot}
          onkeydown={keyed}
        >
          {#snippet overlays()}
            {#if ghost && ghostBase && next}
              <g data-ghost={outside ? 'outside' : 'inside'}>
                <ShipToken
                  art={next.art}
                  pose={ghost}
                  base={ghostBase}
                  localZones={next.local.zones}
                  ghost
                  {outside}
                />
              </g>
            {/if}
          {/snippet}
        </PlayArea>
        <div class="under">
          <label class="switch small">
            <input type="checkbox" bind:checked={showNames} />
            Show ship names
          </label>
          <p class="muted small" id="setup-help">
            On your turn: click or tap the table to set the spot. With the table selected, the arrow keys move the
            ship, Q and E turn it and Enter places it; hold Shift for small steps. A click or tap on a placed ship
            names it.
            <span id="setup-frame">
              A ship's place is read out in millimetres from the left corner of your edge, as you see the table; a
              heading of {HEADING_UP_DEG}° faces the other player.
            </span>
          </p>
        </div>
      {/if}
    </div>

    <aside class="side">
      {#if $setup && next && me !== null}
        <Panel title="Next ship" tone={myTurn ? 'accent' : 'plain'}>
          <div class="rows" data-waiting={!myTurn}>
            <div>
              <h2 class="ship">{mine?.name ?? 'All your ships are placed'}</h2>
              {#if mine?.klass}<p class="muted small">{mine.klass}</p>{/if}
            </div>
            {#if !myTurn}
              <p class="small waiting">
                Waiting for {otherName} to place {nextName}.
                {#if mineLeft > 0}These controls work again on your turn.{/if}
              </p>
            {/if}

            {#if myTurn}
              <ChoicePills
                legend="Speed"
                name="setup-speed"
                choices={next.speeds.map((s) => ({ value: String(s), label: String(s) }))}
                bind:value={() => String(speed), (chosen) => (speedWanted = chosen)}
              />
            {/if}

            <div class="steering">
              <div class="rotates" role="group" aria-label="Heading">
                <Button size="small" aria-disabled={!ghost} onclick={() => turn(SETUP_STEPS.rotateDeg)}>Rotate left</Button>
                <Button size="small" aria-disabled={!ghost} onclick={() => turn(-SETUP_STEPS.rotateDeg)}>Rotate right</Button>
              </div>
              <div class="moves" role="group" aria-label="Move">
                {#each MOVES as move (move.name)}
                  <span class="move {move.where}">
                    <Button
                      size="small"
                      aria-label={move.name}
                      title={move.name}
                      aria-disabled={!ghost}
                      onclick={() => nudge(move.right * SETUP_STEPS.nudgeMm, move.up * SETUP_STEPS.nudgeMm)}
                    >
                      <span aria-hidden="true">{move.sign}</span>
                    </Button>
                  </span>
                {/each}
              </div>
            </div>

            {#if seen}
              <p class="small" data-pose aria-describedby="setup-frame">
                <span class="muted">At</span>
                <span class="number">{whole(seen.right)}, {whole(seen.up)} mm</span><span class="muted">, heading</span>
                <span class="number">{whole(seen.headingDeg)}°</span>
              </p>
            {/if}
            {#if outside}
              <p class="small warning">Part of the ship is outside your deployment zone.</p>
            {/if}
            {#if ghost && !ghost.pinned}
              <p class="small" id="setup-spot">
                Set the spot first: click or tap the table, or move the ship with the arrow keys or the Move buttons.
              </p>
            {/if}

            {#if $lastError}<p class="refusal small">{$lastError}</p>{/if}
            {#if outbox.notSent}<p class="refusal small">{TEXT.notSent}</p>{/if}
            <Button
              variant="primary"
              aria-disabled={!canPlace}
              aria-describedby={ghost && !ghost.pinned ? 'setup-spot' : undefined}
              onclick={place}
            >
              Place ship
            </Button>
          </div>
        </Panel>
      {/if}

      {#if mineLeft > 0}
        <Panel title="Let the server choose">
          <div class="turning">
            <Button size="small" aria-disabled={!canAsk} onclick={autoOne}>Place this ship automatically</Button>
            <Button size="small" aria-disabled={!autoAll && !connected} onclick={() => (autoAll || connected) && toggleAutoAll()}>
              {autoAll ? 'Stop placing automatically' : 'Place all my ships automatically'}
            </Button>
          </div>
          <p class="muted small note" role="status">
            {#if autoAll}
              Placing your ships automatically, one each turn.
            {:else if autoStalled}
              No answer came from the game server, so placing automatically has stopped. If the ship does not
              appear, try again.
            {/if}
          </p>
        </Panel>
      {/if}

      {#if $setup}
        <Panel title="Fleets">
          <ul class="fleets" aria-label="Fleets">
            {#each seats as seat, index (index)}
              {@render fleetRow(seat, index, index === me ? 'You' : seatName(seat), fleetOf($setup, index))}
            {/each}
          </ul>
        </Panel>
      {/if}
    </aside>
  </div>
</div>

{#snippet fleetRow(seat: LobbySeat, index: number, who: string, ships: FleetShip[])}
  <li>
    <div class="fleet">
      <SideMark player={index} tone={toneOf(seat)} />
      <span class="who">
        <strong>{who}</strong><span class="muted small"
          >, {factionName(seat.faction, $lobby?.settings.ruleset ?? '', options)}</span
        >
      </span>
      <span class="number small">{placedIn(ships)} of {ships.length} placed</span>
    </div>
    <ol class="ships small" aria-label={index === me ? 'Your ships' : `${who}'s ships`}>
      {#each ships as ship, place (place)}
        <li class="ship-{ship.state}">
          <span class="ship-name">
            {ship.name}{#if ship.klass}{' '}<span class="muted klass">{ship.klass}</span>{/if}
          </span>
          <span class="state">{STATE_WORDS[ship.state]}</span>
        </li>
      {/each}
    </ol>
  </li>
{/snippet}

<style>
  .setup {
    /* The table gets what the window's height leaves under the heading and the turn line. */
    --play-area-max-height: max(var(--table-min-height), calc(100dvh - var(--table-above)));
    display: grid;
    gap: var(--space-3);
    padding: var(--space-4) var(--space-5);
  }

  .top {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    justify-content: space-between;
    gap: var(--space-3);
  }

  h1 {
    font-size: var(--text-xl);
  }

  .turn {
    font-family: var(--font-display);
    font-size: var(--text-lg);
    font-weight: var(--weight-display);
  }

  /* What holds a ship's name, which may be one long word: it breaks within, and never widens the page on a phone. */
  .turn,
  .ship,
  .waiting {
    min-width: 0;
    overflow-wrap: anywhere;
  }

  .refusal {
    color: var(--color-alert);
    font-weight: var(--weight-body-strong);
  }

  .layout {
    display: flex;
    flex-wrap: wrap;
    align-items: flex-start;
    gap: var(--space-5);
  }

  /* As wide as the table can be drawn at the height it has; narrower when the window is. */
  .table-column {
    display: grid;
    gap: var(--space-2);
    /* ...and never so wide that the side column has to go below it while there is room for both. */
    flex: 0 1
      min(
        calc(var(--play-area-max-height) * var(--table-width, 1) / var(--table-depth, 1)),
        calc(100% - var(--column-side-min) - var(--space-5))
      );
    min-width: min(100%, var(--column-main-min));
  }

  .corner {
    display: flex;
    flex-wrap: wrap;
    align-items: center;
    gap: var(--space-3);
  }

  .note {
    margin-top: var(--space-2);
  }

  .side {
    flex: 1 1 var(--column-side-min);
    display: grid;
    gap: var(--space-3);
    max-width: var(--content-width-narrow);
  }

  /* Beside the table the side column is no taller than the window: it scrolls by itself, the page does not. */
  .setup:not(.stacked) .side {
    max-height: max(var(--table-min-height), calc(100dvh - var(--setup-side-above)));
    overflow-y: auto;
    scrollbar-width: thin;
    scrollbar-color: var(--color-line-strong) transparent;
    /* Room for a focus ring at the column's own edge. */
    --ring-room: calc(var(--focus-ring-width) + var(--focus-ring-offset));
    padding: var(--ring-room);
    margin: calc(-1 * var(--ring-room));
  }

  .rows {
    display: grid;
    gap: var(--space-3);
    justify-items: start;
  }

  .ship {
    font-size: var(--text-lg);
  }

  .turning {
    display: flex;
    flex-wrap: wrap;
    gap: var(--space-2);
  }

  /* Turning and moving side by side: two buttons over each other beside the four arrows. */
  .steering {
    display: flex;
    flex-wrap: wrap;
    align-items: end;
    gap: var(--space-4);
  }

  .rotates {
    display: grid;
    gap: var(--space-1);
  }

  /* A finger needs more of a button than a mouse does: on a touch screen, and on any screen as narrow as a phone's. */
  @media (pointer: coarse) {
    .steering :global(.button.small) {
      --height: var(--control-height);
    }
  }

  .stacked .steering :global(.button.small) {
    --height: var(--control-height);
  }

  /* The four arrows as on a keyboard: up over down, left and right beside them. */
  .moves {
    display: grid;
    grid-template-areas:
      '. up .'
      'left down right';
    gap: var(--space-1);
  }

  /* An arrow's button is at least as wide as it is high. */
  .move :global(.button) {
    min-width: var(--height);
  }

  .move.up {
    grid-area: up;
  }

  .move.left {
    grid-area: left;
  }

  .move.down {
    grid-area: down;
  }

  .move.right {
    grid-area: right;
  }

  /* A control that is there but cannot be used now (it keeps the focus, which a disabled button would drop). */
  .setup :global(.button[aria-disabled='true']) {
    opacity: var(--opacity-disabled);
    cursor: default;
  }

  .waiting {
    font-weight: var(--weight-body-strong);
  }

  .under {
    display: grid;
    gap: var(--space-1);
  }

  .switch {
    display: inline-flex;
    align-items: center;
    gap: var(--space-2);
    justify-self: start;
    min-height: var(--control-height-small);
    cursor: pointer;
  }

  .switch input {
    accent-color: var(--color-accent);
  }

  .small {
    font-size: var(--text-sm);
  }

  .warning {
    color: var(--color-alert);
  }

  .fleets {
    display: grid;
    gap: var(--space-2);
    margin: 0;
    padding: 0;
    list-style: none;
  }

  .fleet {
    display: flex;
    align-items: center;
    gap: var(--space-2);
  }

  .ships {
    display: grid;
    gap: var(--space-1);
    margin: var(--space-1) 0 0;
    padding: 0 0 0 calc(var(--side-mark-size) + var(--space-2));
    list-style: none;
  }

  .ships li {
    display: flex;
    justify-content: space-between;
    gap: var(--space-2);
  }

  .state {
    color: var(--color-text-muted);
    font-family: var(--font-display);
    font-size: var(--text-xs);
    letter-spacing: var(--tracking-label);
  }

  .ship-placed .ship-name {
    color: var(--color-text-muted);
  }

  .ship-name {
    min-width: 0;
    overflow-wrap: anywhere;
  }

  .klass {
    font-size: var(--text-xs);
  }

  .ship-next .state {
    color: var(--color-text);
  }

  .who {
    flex: 1;
    min-width: 0;
  }
</style>
