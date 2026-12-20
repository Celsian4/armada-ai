<!--
  Setup: the players take turns putting one ship at a time into their deployment zone, each with a
  speed. The table, whose turn it is, the next ship and the speeds it may take are the server's
  (`setup` messages); this page only steers a ghost of the next ship and asks: `place` with the
  ghost's pose and the chosen speed, or `auto_place` for a place of the server's choosing.

  The server decides what is legal. The page never moves the ghost into a legal place by itself: it
  sends what the player set, and shows the server's refusal above the table with the ghost left
  where it was. (It does say when the ghost is not wholly inside the zone the server sent, since
  that much can be seen from the message; "Place ship" stays available all the same.)

  Steering the ghost, each way complete by itself: the pointer (it follows the mouse until a click
  sets the spot; a tap sets it on a touch screen), the keyboard while the table has focus (arrows,
  Q and E, Enter; no handler outside the table), and the rotate buttons.

  `auto_place` places one ship (the players still alternate). "Place all my ships automatically"
  is this page asking again on each of the player's turns until every ship is down, the player
  stops it, or the server refuses.

  Each player sees their own zone at the bottom of the screen (lib/table.ts); what is sent is
  always in the server's coordinates.
-->
<script lang="ts">
  import { untrack } from 'svelte'

  import PlayArea from '../components/PlayArea.svelte'
  import ShipToken from '../components/ShipToken.svelte'
  import SideMark from '../components/SideMark.svelte'
  import { SEND_PENDING_MS, SETUP_KEYS, SETUP_STEPS, SIDE_TONES, TEXT } from '../config'
  import { api } from '../lib/api'
  import type { Connection } from '../lib/connection'
  import { botLabel, factionName } from '../lib/format'
  import { leave } from '../lib/session'
  import {
    type TablePlayer,
    type TablePose,
    type TableView,
    type Tone,
    HEADING_UP_DEG,
    baseAt,
    centreOf,
    screenStepToTable,
    withinBounds,
    wrapDegrees,
  } from '../lib/table'
  import type { ClientMessage, LobbySeat, Options, Point, SetupView } from '../lib/types'
  import { Button, ChoicePills, ConnectionStatus, Panel } from '../lib/ui'

  let { connection }: { connection: Connection } = $props()
  const { lobby, setup, lastError, status } = $derived(connection)

  // ---- names (the server's labels for bots and sides; the page works without them) ----
  let options = $state<Options | null>(null)
  void api.options().then(
    (answer) => (options = answer),
    () => undefined, // a bot is then called by its id and a side by its own name: nothing is lost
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
  const myTurn = $derived(next !== null && next.player === me)
  const placedBy = (table: SetupView, player: number) => table.ships.filter((ship) => ship.owner === player).length
  const mineLeft = $derived($setup && me !== null ? ($setup.unplaced[me]?.length ?? 0) : 0)

  // ---- the ghost: where the next ship would go, until it is steered the middle of my zone, facing the other side ----
  interface Steered extends TablePose {
    /** Which ship this is the ghost of: a new ship starts afresh. */
    ship: string
    /** Set by a click, a key or a button: the pointer no longer carries it along. */
    pinned: boolean
  }
  let steered = $state<Steered | null>(null)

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

  function keyed(event: KeyboardEvent, view: TableView): void {
    if (!ghost || event.altKey || event.ctrlKey || event.metaKey) return
    const key = event.key.length === 1 ? event.key.toLowerCase() : event.key
    const step = event.shiftKey ? SETUP_STEPS.nudgeFineMm : SETUP_STEPS.nudgeMm
    const angle = event.shiftKey ? SETUP_STEPS.rotateFineDeg : SETUP_STEPS.rotateDeg
    const nudge = (right: number, up: number) => {
      const [dx, dy] = screenStepToTable(view, right, up)
      steer({ x: ghost.x + dx, y: ghost.y + dy })
    }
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

  // ---- speed: one of the speeds the server allows this ship ----
  let speedWanted = $state('')
  const speed = $derived(next ? (next.speeds.find((s) => String(s) === speedWanted) ?? next.speeds[0]) : null)

  // ---- sending: one question at a time ----
  // (lib/sender does this for the lobby's messages, whose answer is a `lobby` message. The answer to
  // `place` and `auto_place` is a `setup` message, so the wait here ends on that.)
  /**
   * The table as it was when the last `place` or `auto_place` went out. Until the server answers
   * (a new table, or a refusal) nothing more is sent; after `SEND_PENDING_MS` without an answer the
   * player may ask again.
   */
  let asked = $state.raw<SetupView | null>(null)
  let notSent = $state(false)
  const connected = $derived($status === 'open')
  const awaiting = $derived(asked !== null && asked === $setup && $lastError === null)

  $effect(() => {
    if (!awaiting) return
    const timer = setTimeout(() => (asked = null), SEND_PENDING_MS)
    return () => clearTimeout(timer)
  })
  $effect(() => {
    if (connected) notSent = false
  })

  function send(message: ClientMessage): void {
    if (awaiting) return
    connection.clearError()
    notSent = !connection.send(message)
    asked = notSent ? null : $setup
  }

  function place(): void {
    if (!ghost || speed === null || speed === undefined) return
    send({ type: 'place', x: ghost.x, y: ghost.y, heading_deg: ghost.headingDeg, speed })
  }

  // ---- automatic placing ----
  let autoAll = $state(false)

  function startAutoAll(): void {
    connection.clearError()
    autoAll = true
  }

  $effect(() => {
    if (!autoAll) return
    if ($lastError !== null || mineLeft === 0) {
      autoAll = false // refused (the sentence is above the table), or done
    } else if (myTurn && connected && !awaiting) {
      untrack(() => send({ type: 'auto_place' }))
    }
  })

  // ---- words ----
  /** A refusal of the setup stage arrives as a clause ("that overlaps the station"): shown as a sentence. */
  function asSentence(text: string): string {
    const clause = text.trim()
    return clause.charAt(0).toUpperCase() + clause.slice(1) + (/[.!?]$/.test(clause) ? '' : '.')
  }

  const turnLine = $derived.by(() => {
    if (!$setup) return 'Waiting for the table.'
    if (!next) return 'Every ship is placed. The battle is about to begin.'
    if (myTurn) return `Your turn: place ${next.name}.`
    const other = seats[next.player]
    return `${other ? seatName(other) : 'The other player'} is placing ${next.name}.`
  })

  const whole = (value: number) => Math.round(value)
</script>

<div
  class="setup"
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
  {#if $lastError}<p class="refusal" role="alert">{asSentence($lastError)}</p>{/if}
  {#if notSent}<p class="refusal" role="alert">{TEXT.notSent}</p>{/if}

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
          label={myTurn && next ? `Play area: steer ${next.name} into your deployment zone` : 'Play area'}
          describedby={myTurn ? 'setup-help' : undefined}
          interactive={myTurn}
          onhover={follow}
          onpoint={setSpot}
          onkeydown={keyed}
        >
          {#snippet overlays()}
            {#if ghost && ghostBase && next}
              <g data-ghost={outside ? 'outside' : 'inside'}>
                <ShipToken cardId={next.card_id} pose={ghost} base={ghostBase} ghost {outside} />
              </g>
            {/if}
          {/snippet}
        </PlayArea>
        {#if myTurn}
          <p class="muted small" id="setup-help">
            Click or tap the table to set the spot. With the table selected, the arrow keys move the ship, Q and E
            turn it and Enter places it; hold Shift for small steps.
          </p>
        {/if}
      {/if}
    </div>

    <aside class="side">
      {#if myTurn && next && ghost}
        <Panel title="Next ship" tone="accent">
          <div class="rows">
            <h2 class="ship">{next.name}</h2>

            <ChoicePills
              legend="Speed"
              name="setup-speed"
              choices={next.speeds.map((s) => ({ value: String(s), label: String(s) }))}
              bind:value={() => String(speed), (chosen) => (speedWanted = chosen)}
            />

            <div class="turning" role="group" aria-label="Heading">
              <Button size="small" onclick={() => turn(SETUP_STEPS.rotateDeg)}>Rotate left</Button>
              <Button size="small" onclick={() => turn(-SETUP_STEPS.rotateDeg)}>Rotate right</Button>
            </div>

            <p class="small">
              <span class="muted">At</span>
              <span class="number">{whole(ghost.x)}, {whole(ghost.y)} mm</span><span class="muted">, heading</span>
              <span class="number">{whole(ghost.headingDeg)}°</span>
            </p>
            {#if outside}
              <p class="small warning">Part of the ship is outside your deployment zone.</p>
            {/if}

            <Button variant="primary" disabled={!connected || awaiting} onclick={place}>Place ship</Button>
          </div>
        </Panel>
      {/if}

      {#if mineLeft > 0}
        <Panel title="Let the server choose">
          <div class="turning">
            <Button
              size="small"
              disabled={!myTurn || !connected || awaiting}
              onclick={() => send({ type: 'auto_place' })}
            >
              Place this ship automatically
            </Button>
            {#if autoAll}
              <Button size="small" onclick={() => (autoAll = false)}>Stop placing automatically</Button>
            {:else}
              <Button size="small" disabled={!connected} onclick={startAutoAll}>Place all my ships automatically</Button>
            {/if}
          </div>
          {#if autoAll}
            <p class="muted small note" role="status">Placing your ships automatically, one each turn.</p>
          {/if}
        </Panel>
      {/if}

      {#if $setup}
        <Panel title="Fleets">
          <ul class="fleets" aria-label="Fleets">
            {#each seats as seat, index (index)}
              {@render fleetRow(seat, index, $setup)}
            {/each}
          </ul>
        </Panel>
      {/if}
    </aside>
  </div>
</div>

{#snippet fleetRow(seat: LobbySeat, index: number, table: SetupView)}
  <li>
    <SideMark player={index} tone={toneOf(seat)} />
    <span class="who">
      <strong>{index === me ? 'You' : seatName(seat)}</strong><span class="muted small"
        >, {factionName(seat.faction, $lobby?.settings.ruleset ?? '', options)}</span
      >
    </span>
    <span class="number small">
      {placedBy(table, index)} of {placedBy(table, index) + (table.unplaced[index]?.length ?? 0)} placed
    </span>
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

  .fleets li {
    display: flex;
    align-items: center;
    gap: var(--space-2);
  }

  .who {
    flex: 1;
    min-width: 0;
  }
</style>
