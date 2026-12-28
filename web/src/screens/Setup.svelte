<!--
  Setup: the players take turns putting down one ship, into their deployment zone and with a speed, or two
  squadrons, each near a ship of theirs. The table, whose turn it is, the next ship and the speeds it may take are
  the server's (`setup` messages), and so is what may go down now (`may_place`: the ship, a squadron or either);
  this page only steers a ghost of what is placed next and asks: `place` with the ghost's pose and the chosen speed,
  `place_squadron` with the card and the spot, or `auto_place` for places of the server's choosing.

  Ships go down in the fleet's order; squadrons are picked from a tray (components/SetupTray.svelte). The turn after
  the first of two squadrons is told by `may_place`: only a squadron, with ships still to come. With no ship left
  the message does not say which of the two is next, so neither does the page. One message can bring several new
  squadrons, of either player: the server puts down by itself those with no room near their ships.

  The server decides what is legal. The page never moves the ghost into a legal place by itself: it
  sends what the player set, and shows the server's refusal (a sentence, shown as it came) above
  the table and beside "Place ship", with the ghost left where it was. (It does say when the ghost
  is not wholly inside the zone the server sent, or a squadron's not where it may stand
  (lib/setupSquadrons.ts), since that much can be seen from the message; "Place ship" stays available
  all the same.)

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
  the table writes the names by the ships if the player wants that (at first only in a game without
  squadrons); a tap or click on a ship names it either way. The squadrons on the table are rows of buttons
  there, for either player: one that is chosen is outlined and named on the table, whoever's turn it is, and
  the ghost stays where it is. A click on a squadron on the table does the same only while the other player
  places: on the player's own turn it sets the spot, as beside it.

  `auto_place` places what is left of one turn, the ship while one may go down and squadrons otherwise (the
  players still alternate). "Place all my ships automatically" (the whole fleet, when it has squadrons)
  is this page asking again on each of the player's turns until everything is down, the player
  stops it, the server refuses, or no answer comes (it never asks twice for one turn).

  Each player sees their own zone at the bottom of the screen (lib/table.ts); what is sent is
  always in the server's coordinates, and what is read out is as the player sees it.
-->
<script lang="ts">
  import { untrack } from 'svelte'

  import PieceButton from '../components/PieceButton.svelte'
  import PlayArea from '../components/PlayArea.svelte'
  import SetupTray from '../components/SetupTray.svelte'
  import ShipSilhouette from '../components/ShipSilhouette.svelte'
  import ShipToken from '../components/ShipToken.svelte'
  import SideMark from '../components/SideMark.svelte'
  import SquadronToken from '../components/SquadronToken.svelte'
  import { REDUCED_MOTION_QUERY, SETUP_KEYS, SETUP_STEPS, SIDE_TONES, TABLE_ONE_COLUMN_QUERY, TEXT } from '../config'
  import { api } from '../lib/api'
  import { artFor } from '../lib/art'
  import type { Connection } from '../lib/connection'
  import { botLabel, factionName, squadronTypeName, titled } from '../lib/format'
  import { mediaQuery } from '../lib/media.svelte'
  import { sender } from '../lib/sender.svelte'
  import { leave } from '../lib/session'
  import { type SpotFault, spotFault, startSpot } from '../lib/setupSquadrons'
  import {
    type TablePlayer,
    type TablePose,
    type Tone,
    HEADING_UP_DEG,
    baseAt,
    centreOf,
    outlineAround,
    placedSquadrons,
    poseAsSeen,
    screenStepToTable,
    tableView,
    withinBounds,
    wrapDegrees,
  } from '../lib/table'
  import type { Catalog, ClientMessage, LobbySeat, Options, Point, SetupView } from '../lib/types'
  import { Button, ChoicePills, ConnectionStatus, Panel } from '../lib/ui'
  import { classTitles, owned } from '../lib/wording'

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
  /** The ship that may be placed now; null while only squadrons may. */
  const next = $derived($setup?.next ?? null)
  /** What it is called. */
  const nextName = $derived(next ? (next.given_name ?? next.name) : '')
  const toPlace = $derived($setup?.to_place ?? null)
  const maySquadron = $derived($setup?.may_place.includes('squadron') ?? false)
  const myTurn = $derived(toPlace !== null && toPlace === me)
  const shipsLeft = $derived($setup && me !== null ? ($setup.unplaced[me]?.length ?? 0) : 0)
  /** Whose turn it is, while it is not the player's: who the page waits for. */
  const otherName = $derived.by(() => {
    const other = toPlace === null ? undefined : seats[toPlace]
    return other ? seatName(other) : 'the other player'
  })
  /** What a turn is, with either kind to choose from: `squadrons_per_setup_turn` in armada/web/fleet_rules.toml. */
  const theirPiece = $derived(!maySquadron ? nextName : next ? `${nextName} or two squadrons` : 'a squadron')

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

  // ---- the squadrons, card by card ----
  interface SquadronRow {
    card: string
    name: string
    /** Its type in words, where its name does not say it. */
    typeName: string | null
    count: number
    state: 'placed' | 'nearest' | 'waiting' | 'left_out'
  }
  const SQUADRON_STATE_WORDS = {
    placed: 'Placed', nearest: 'Placed as near as it fits', waiting: 'Waiting', left_out: 'Not in this game',
  } as const

  const squadronCard = (cardId: string) => {
    const card = catalog?.cards.find((one) => one.id === cardId)
    return card?.kind === 'squadron' ? card : undefined
  }
  const squadronName = (table: SetupView, cardId: string): string =>
    table.squadrons.find((one) => one.card_id === cardId)?.name ?? squadronCard(cardId)?.name ?? titled(cardId)
  /** The type a card's drawing goes by; before the catalog is known its id, which has no drawing but gives initials. */
  const squadronType = (table: SetupView, cardId: string): string =>
    table.squadrons.find((one) => one.card_id === cardId)?.type ?? squadronCard(cardId)?.type ?? cardId

  /** What a card's squadron is called, with its type where that does not say it. */
  const named = (table: SetupView, cardId: string) => {
    const name = squadronName(table, cardId)
    return { name, typeName: squadronTypeName({ name, type: squadronType(table, cardId) }, catalog?.cards) }
  }

  /** Cards with how many there are of each, in the order they come. */
  const counted = (cards: string[]) =>
    [...new Set(cards)].map((card) => ({ card, count: cards.filter((one) => one === card).length }))

  /** A player's squadrons: those on the table, those still to come, and those the table had no place for. */
  function squadronsOf(table: SetupView, player: number): SquadronRow[] {
    const down = table.squadrons.filter((one) => one.owner === player)
    const cards: [SquadronRow['state'], string[]][] = [
      ['placed', down.filter((one) => !one.nearest_free).map((one) => one.card_id)],
      ['nearest', down.filter((one) => one.nearest_free).map((one) => one.card_id)],
      ['waiting', table.unplaced_squadrons[player] ?? []],
      ['left_out', table.left_out_squadrons[player] ?? []],
    ]
    return cards.flatMap(([state, ids]) =>
      counted(ids).map((one) => ({ ...named(table, one.card), ...one, state })),
    )
  }

  /** The squadrons on the table, each by a name of its own: a player's several of one card are numbered. */
  const onTable = $derived.by(() => {
    if (!$setup) return []
    const all = placedSquadrons($setup)
    const titles = new Map(
      seats.flatMap((_, player) => {
        const theirs = all.filter((one) => one.owner === player)
        const names = classTitles(theirs.map((one) => one.title))
        return theirs.map((one, index) => [one.uid, names[index]] as const)
      }),
    )
    return all.map((one) => ({
      ...one, title: titles.get(one.uid) ?? one.title, typeName: squadronTypeName(one, catalog?.cards),
    }))
  })

  const isOffTable = ({ state }: SquadronRow) => state === 'waiting' || state === 'left_out'

  /** How much of a fleet is on the table, ships and squadrons together. */
  function progress(ships: FleetShip[], squadrons: SquadronRow[]): string {
    const total = (rows: SquadronRow[]) => rows.reduce((sum, row) => sum + row.count, 0)
    const placed = ships.filter((ship) => ship.state === 'placed').length
    const flying = total(squadrons.filter((row) => row.state === 'placed' || row.state === 'nearest'))
    return `${placed + flying} of ${ships.length + total(squadrons)} placed`
  }

  /** What the server did with the squadrons that had no room, in sentences: it sends the outcome only. */
  const roomNotes = $derived.by(() => {
    if (!$setup) return []
    const table = $setup
    return seats.flatMap((seat, player) => {
      const rows = squadronsOf(table, player)
      const listed = (state: SquadronRow['state']) => {
        const these = rows.filter((row) => row.state === state)
        const names = these.map((row) => (row.count === 1 ? row.name : `${row.count} × ${row.name}`)).join(', ')
        return { names, one: these.length === 1 && these[0].count === 1 }
      }
      const [near, out] = [listed('nearest'), listed('left_out')]
      const ships = player === me ? 'your ships' : owned(seatName(seat), 'ships')
      return [
        ...(near.names
          ? [
              `There was no room left near ${ships} for ${near.names}, ` +
                `so the server placed ${near.one ? 'it as near as it fits' : 'them as near as they fit'}.`,
            ]
          : []),
        ...(out.names
          ? [
              'There was no free place left for ' +
                `${player === me ? `your ${out.names}` : `${out.names} of ${seatName(seat)}`}: ` +
                `${out.one ? 'it is' : 'they are'} not in this game.`,
            ]
          : []),
      ]
    })
  })

  // ---- the tray ----
  const tray = $derived.by(() => {
    if (!$setup || me === null) return []
    const table = $setup
    return counted(table.unplaced_squadrons[me] ?? []).map((one) => ({
      ...one, ...named(table, one.card), type: squadronType(table, one.card),
    }))
  })
  const mineLeft = $derived(shipsLeft + tray.reduce((sum, { count }) => sum + count, 0))
  /** The card the player took from the tray last; null: the ship. */
  let wanted = $state<string | null>(null)
  /** The squadron being placed; null while it is a ship, or not the player's turn. */
  const flying = $derived(
    myTurn && maySquadron ? (tray.find(({ card }) => card === wanted) ?? (next ? null : (tray[0] ?? null))) : null,
  )
  /** Whether the controls are a squadron's; between the player's turns, whether only squadrons are left. */
  const forSquadron = $derived(myTurn ? flying !== null : shipsLeft === 0 && tray.length > 0)
  const piece = $derived(forSquadron ? 'squadron' : 'ship')
  /** The ship I place next, on this turn or my next one. */
  const mine = $derived($setup && me !== null ? fleetOf($setup, me).find((ship) => ship.state === 'next') : undefined)

  // ---- the ghost: where the next piece would go. Until it is steered, a ship's is in the middle of my zone, facing
  // the other side, and a squadron's beside one of my ships ----
  interface Steered extends TablePose {
    /** Which piece this is the ghost of: a new ship or squadron starts afresh. */
    piece: string
    /** The spot is set, by a click, a key or a button: the pointer no longer carries the ghost along. */
    pinned: boolean
  }
  let steered = $state<Steered | null>(null)

  const view = $derived($setup ? tableView($setup.play_area, me) : null)
  /** Another card of the tray keeps the spot: only the squadron that goes there is another. */
  const pieceKey = $derived(
    flying
      ? `squadron ${$setup?.squadrons.filter((one) => one.owner === me).length}`
      : next ? `ship ${next.index}` : '',
  )
  const myZone = $derived($setup && me !== null ? ($setup.zones[me] ?? null) : null)
  const start = $derived.by((): TablePose | null => {
    if (!$setup || !myZone || me === null) return null
    if (flying) {
      const spot = startSpot($setup, me)
      return spot && { x: spot[0], y: spot[1], headingDeg: 0 } // a squadron has no heading
    }
    const [x, y] = centreOf(myZone)
    // Toward the far edge: a zone in the lower half of the table (in its y) faces up the y axis.
    return { x, y, headingDeg: y < $setup.play_area.depth_mm / 2 ? HEADING_UP_DEG : -HEADING_UP_DEG }
  })
  const ghost = $derived.by((): (TablePose & { pinned: boolean }) | null => {
    if (!myTurn || !start) return null
    return steered?.piece === pieceKey ? steered : { ...start, pinned: false }
  })
  const ghostBase = $derived(
    ghost && next && !flying ? baseAt(ghost, next.base_mm.width_mm, next.base_mm.length_mm) : null,
  )
  /** Why the ghost is not where it may stand, in words; null when it is. */
  const fault = $derived.by((): string | null => {
    if (!$setup || !ghost || me === null) return null
    if (flying) {
      const found = spotFault($setup, me, [ghost.x, ghost.y])
      return found && faultWords(found)
    }
    return ghostBase && myZone && !withinBounds(ghostBase, myZone)
      ? 'Part of the ship is outside your deployment zone.'
      : null
  })
  const outside = $derived(fault !== null)
  function faultWords(found: SpotFault): string {
    if (found.kind === 'area') return 'Part of the squadron is outside the setup area.'
    if (found.kind === 'overlap') return `The squadron overlaps ${found.what}.`
    return 'The squadron is too far from your ships: its base must reach into the marked area around one of them.'
  }
  /** The ghost's pose in words, as the player sees the table (what is sent is the server's own). */
  const seen = $derived(ghost && view ? poseAsSeen(view, ghost) : null)

  function steer(change: Partial<TablePose>, pinned = true): void {
    if (!ghost) return
    steered = { ...ghost, ...change, piece: pieceKey, pinned }
  }

  const follow = (point: Point) => {
    if (ghost && !ghost.pinned) steer({ x: point[0], y: point[1] }, false)
  }
  const setSpot = (point: Point) => steer({ x: point[0], y: point[1] })
  /** Anticlockwise is to the left, as both players see the table. */
  const canTurn = $derived(ghost !== null && !flying)
  const turn = (degrees: number) => ghost && canTurn && steer({ headingDeg: wrapDegrees(ghost.headingDeg + degrees) })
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
  /** Whether anyone has squadrons in this game: they stand close to the ships, where the names would cover them. */
  const withSquadrons = $derived(
    $setup !== null &&
      [$setup.squadrons, ...$setup.unplaced_squadrons, ...$setup.left_out_squadrons].some((some) => some.length > 0),
  )
  /** What the player chose; null until then: names in sight, unless there are squadrons. */
  let namesWanted = $state<boolean | null>(null)
  const showNames = $derived(namesWanted ?? !withSquadrons)
  /** A placed ship (its place in the table's list) or squadron the player tapped or clicked: outlined and named. */
  let picked = $state<number | null>(null)
  const pick = (key: number) => (picked = picked === key ? null : key)
  let tableColumn = $state<HTMLElement>()

  /** A squadron chosen by its row. In one column the table is out of sight from there: it is brought into view. */
  function find(uid: number): void {
    pick(uid)
    if (picked === null || !narrow.matches) return
    tableColumn?.scrollIntoView?.({ behavior: calm.matches ? 'auto' : 'smooth', block: 'start' })
  }

  // ---- speed: one of the speeds the server allows this ship ----
  let speedWanted = $state('')
  const speed = $derived(next ? (next.speeds.find((s) => String(s) === speedWanted) ?? next.speeds[0]) : null)

  // ---- sending: one question at a time (lib/sender: the wait ends on the server's `setup` message or its refusal) ----
  const outbox = sender(() => connection)
  const connected = $derived($status === 'open')
  /** Whether a place can be asked for now at all: my turn, connected, and no answer still on its way. */
  const canAsk = $derived(myTurn && connected && !outbox.pending)
  const canPlace = $derived(canAsk && ghost !== null && ghost.pinned)

  function send(message: ClientMessage): boolean {
    autoStalled = false
    return outbox.send(message)
  }

  function place(): void {
    if (!canPlace || !ghost) return
    if (flying) {
      send({ type: 'place_squadron', card: flying.card, x: ghost.x, y: ghost.y })
      return
    }
    if (speed === null || speed === undefined) return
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
    if (toPlace === null) {
      return `Every ship${$setup.squadrons.length ? ' and squadron' : ''} is placed. The battle is about to begin.`
    }
    if (!myTurn) return `${titled(otherName)} is placing ${theirPiece}.`
    // Only a squadron may go down while there are ships to come: it is the second of the turn.
    if (!next) return shipsLeft > 0 ? 'Your turn: place one more squadron.' : 'Your turn: place a squadron.'
    return `Your turn: place ${theirPiece}.`
  })
  /** What `auto_place` puts down now, or on the player's next turn. */
  const autoOneWords = $derived(
    tray.length === 0 ? 'Place this ship automatically'
    : shipsLeft > 0 && (next || !myTurn) ? 'Place the next ship automatically'
    : 'Place squadrons automatically',
  )

  const whole = (value: number) => Math.round(value)

  // ---- the layout: one column in a window as narrow as the game table's one-column layout ----
  const narrow = mediaQuery(TABLE_ONE_COLUMN_QUERY)
  const calm = mediaQuery(REDUCED_MOTION_QUERY)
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
  {#if withSquadrons}
    <p class="room" role="status" aria-label="Squadrons without room">{roomNotes.join(' ')}</p>
  {/if}

  <div class="layout">
    <div class="table-column" bind:this={tableColumn}>
      {#if $setup}
        <PlayArea
          area={$setup.play_area}
          viewer={me}
          obstacles={$setup.obstacles}
          ships={$setup.ships}
          squadrons={onTable}
          cards={catalog?.cards}
          zones={$setup.zones}
          highlightZone={myTurn && !flying ? me : null}
          {players}
          label={flying
            ? `Play area: steer ${flying.name} to a place near one of your ships`
            : myTurn && next
            ? `Play area: steer ${nextName} into your deployment zone`
            : 'Play area: nothing to steer until your turn'}
          describedby="setup-help"
          focusable
          application
          pointer={myTurn}
          names={showNames ? 'always' : 'hover'}
          nameAlways={(ship) => !artFor(ship)}
          selected={picked}
          onship={(_ship, key) => pick(key)}
          onsquadron={myTurn ? undefined : pick}
          onhover={follow}
          onpoint={setSpot}
          onkeydown={keyed}
        >
          {#snippet overlays()}
            {#if ghost && flying}
              <g class="reach">
                {#each $setup.ships.filter((ship) => ship.owner === me) as ship, index (index)}
                  <path data-reach d={outlineAround(ship.base, $setup.squadron_reach_mm)} />
                {/each}
              </g>
              <g data-ghost={outside ? 'outside' : 'inside'}>
                <SquadronToken
                  type={flying.type}
                  centre={[ghost.x, ghost.y]}
                  radius={$setup.squadron_radius_mm}
                  ghost
                  {outside}
                />
              </g>
            {:else if ghost && ghostBase && next}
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
        <!-- In one column the panel that says it as well is out of sight from the table. -->
        {#if narrow.matches && fault}<p class="small warning">{fault}</p>{/if}
        <div class="under">
          <label class="switch small">
            <input type="checkbox" bind:checked={() => showNames, (on) => (namesWanted = on)} />
            Show ship names
          </label>
          <p class="muted small" id="setup-help">
            On your turn: click or tap the table to set the spot. With the table selected, the arrow keys move the
            {#if withSquadrons}
              ship or squadron, Q and E turn a ship and Enter places it; hold Shift for small steps. A click or tap on
              a placed ship names it. A squadron is named by its button in the list of fleets, and while the other
              player's turn lasts by a click or tap on it too.
            {:else}
              ship, Q and E turn it and Enter places it; hold Shift for small steps. A click or tap on a placed ship
              names it.
            {/if}
            <span id="setup-frame">
              A ship's place is read out in millimetres from the left corner of your edge, as you see the table; a
              heading of {HEADING_UP_DEG}° faces the other player.
            </span>
          </p>
        </div>
      {/if}
    </div>

    <aside class="side">
      {#if $setup && toPlace !== null && me !== null}
        <Panel title="Next {piece}" tone={myTurn ? 'accent' : 'plain'}>
          <div class="rows" data-waiting={!myTurn}>
            <div>
              <h2 class="ship">
                {forSquadron
                  ? (flying?.name ?? 'Your squadrons')
                  : (mine?.name ?? (withSquadrons ? 'Everything you have is placed' : 'All your ships are placed'))}
              </h2>
              {#if !forSquadron && mine?.klass}<p class="muted small">{mine.klass}</p>{/if}
              {#if forSquadron && flying?.typeName}<p class="muted small">{flying.typeName}</p>{/if}
            </div>
            {#if !myTurn}
              <p class="small waiting">
                Waiting for {otherName} to place {theirPiece}.
                {#if mineLeft > 0}These controls work again on your turn.{/if}
              </p>
            {/if}

            {#if tray.length}
              <SetupTray
                ship={mine?.name ?? null}
                squadrons={tray}
                faction={seats[me].faction}
                chosen={flying ? { squadron: flying.card } : myTurn ? 'ship' : null}
                shipOff={!myTurn || !next}
                squadronsOff={!myTurn || !maySquadron}
                onpick={(card) => (wanted = card)}
              />
              {#if myTurn && !maySquadron}<p class="small">{TEXT.squadronsWait}</p>{/if}
            {/if}

            {#if myTurn && next && !flying}
              <ChoicePills
                legend="Speed"
                name="setup-speed"
                choices={next.speeds.map((s) => ({ value: String(s), label: String(s) }))}
                bind:value={() => String(speed), (chosen) => (speedWanted = chosen)}
              />
            {/if}

            <div class="steering">
              <div class="rotates" role="group" aria-label="Heading">
                <Button size="small" aria-disabled={!canTurn} onclick={() => turn(SETUP_STEPS.rotateDeg)}>
                  Rotate left
                </Button>
                <Button size="small" aria-disabled={!canTurn} onclick={() => turn(-SETUP_STEPS.rotateDeg)}>
                  Rotate right
                </Button>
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
                <span class="number">{whole(seen.right)}, {whole(seen.up)} mm</span
                >{#if !flying}<span class="muted">, heading</span>
                  <span class="number">{whole(seen.headingDeg)}°</span>{/if}
              </p>
            {/if}
            <!-- Always in the page, so that a screen reader hears it while the player steers with the keys. -->
            <p class="small warning" data-fault aria-live="polite">{fault}</p>
            {#if ghost && !ghost.pinned}
              <p class="small" id="setup-spot">
                Set the spot first: click or tap the table, or move the {piece} with the arrow keys or the Move buttons.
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
              Place {piece}
            </Button>
          </div>
        </Panel>
      {/if}

      {#if mineLeft > 0}
        <Panel title="Let the server choose">
          <div class="turning">
            <Button size="small" aria-disabled={!canAsk} onclick={autoOne}>{autoOneWords}</Button>
            <Button size="small" aria-disabled={!autoAll && !connected} onclick={() => (autoAll || connected) && toggleAutoAll()}>
              {#if autoAll}Stop placing automatically
              {:else if tray.length}Place my whole fleet automatically
              {:else}Place all my ships automatically{/if}
            </Button>
          </div>
          <p class="muted small note" role="status">
            {#if autoAll}
              {tray.length
                ? 'Placing your fleet automatically, turn by turn.'
                : 'Placing your ships automatically, one each turn.'}
            {:else if autoStalled}
              No answer came from the game server, so placing automatically has stopped.
              If {withSquadrons ? 'nothing new appears on the table' : 'the ship does not appear'}, try again.
            {/if}
          </p>
          {#if withSquadrons && shipsLeft > 0}<p class="muted small note">{TEXT.noPlaceForShip}</p>{/if}
        </Panel>
      {/if}

      {#if $setup}
        <Panel title="Fleets">
          <ul class="fleets" aria-label="Fleets">
            {#each seats as seat, index (index)}
              {@render fleetRow(
                seat, index, index === me ? 'You' : seatName(seat), fleetOf($setup, index), squadronsOf($setup, index),
              )}
            {/each}
          </ul>
        </Panel>
      {/if}
    </aside>
  </div>
</div>

{#snippet fleetRow(seat: LobbySeat, index: number, who: string, ships: FleetShip[], squadrons: SquadronRow[])}
  <li>
    <div class="fleet">
      <SideMark player={index} tone={toneOf(seat)} />
      <span class="who">
        <strong>{who}</strong><span class="muted small"
          >, {factionName(seat.faction, $lobby?.settings.ruleset ?? '', options)}</span
        >
      </span>
      <span class="number small">{progress(ships, squadrons)}</span>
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
    {#if squadrons.length}
      <ul class="ships squadrons small" aria-label={index === me ? 'Your squadrons' : `${who}'s squadrons`}>
        {#each onTable.filter((one) => one.owner === index) as one (one.uid)}
          <li class="on-table">
            <PieceButton pressed={picked === one.uid} onclick={() => find(one.uid)}>
              {#snippet drawing()}
                <ShipSilhouette card={{ kind: 'squadron', type: one.type, faction: seat.faction }} />
              {/snippet}
              <span><span class="visually-hidden">{who}:</span>{' '}<span class="name">{one.title}</span></span>{' '}
              {#if one.typeName}<span class="muted klass" data-type>{one.typeName}</span>{' '}{/if}
              <span class="state">{SQUADRON_STATE_WORDS[one.nearest_free ? 'nearest' : 'placed']}</span>
            </PieceButton>
          </li>
        {/each}
        {#each squadrons.filter(isOffTable) as row (`${row.state} ${row.card}`)}
          <li class="ship-{row.state}">
            <span class="ship-name"><span class="number">{row.count} ×</span> {row.name}
              {#if row.typeName}<span class="muted klass" data-type>{row.typeName}</span>{/if}
            </span>
            <span class="state">{SQUADRON_STATE_WORDS[row.state]}</span>
          </li>
        {/each}
      </ul>
    {/if}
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

  /* Nothing to say most of the time: then it takes no row of the page, and stays in it for the day it speaks. */
  .room:empty {
    position: absolute;
  }

  /* It lies under the pointer nearly always: a click goes through it, to a placed ship it covers or to the table. */
  [data-ghost] {
    pointer-events: none;
  }

  /* Where a squadron's base must reach into: around each of the player's ships. */
  .reach path {
    fill: var(--color-accent);
    fill-opacity: var(--table-zone-opacity);
    stroke: var(--color-accent);
    stroke-width: var(--table-line-width);
    vector-effect: non-scaling-stroke;
    pointer-events: none;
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

  /* As `.room`: with nothing to say it takes no row. */
  .warning:empty {
    position: absolute;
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

  /* The squadrons on the table side by side where there is room, as in the tray; the others a line each. */
  .squadrons {
    grid-template-columns: repeat(auto-fill, minmax(min(100%, var(--tray-piece-min)), 1fr));
  }

  .squadrons li:not(.on-table) {
    grid-column: 1 / -1;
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

  .ship-left_out .state {
    color: var(--color-text);
    text-align: right;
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
