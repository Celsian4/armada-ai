<!--
  The game table: the round and its phases on top, the table in the middle (drawn to scale, with
  zoom), and a side column for going ship by ship: a tab per ship, whatever the game is waiting
  for, and a ship's state. The battle log is under the table.

  Everything shown is one `game` message (the reader's own view: lib/types.ts `GameView`), the
  cards' numbers and the rounds and phases of the game included. The page holds nothing of the game
  but which ship is chosen and which overlays are on.

  Decisions. When the pending decision is the reader's own, its control is shown: the one
  lib/decisions.ts names for its `kind`, or `DecisionPanel` (every option as a button) for any
  other, so no decision can leave the game stuck. Every answer carries the view's `answered` count;
  the server refuses a stale or doubled answer with a sentence, shown here until the next view (a
  new view is the truth: an old refusal says nothing about it). While an answer is on its way
  nothing more is sent (lib/sender). When the decision is somebody else's, or the game waits for
  something this page does not know, there are no controls: a line says who is deciding what, or
  whose bot is thinking.

  The lockout. A control that has just come up takes no answer for `DECISION_LOCKOUT_MS`: it is
  shown disabled (`busy`) and `answer`/`course` do nothing. The second click of a double click, or
  a key held down, lands where the last control was; without this it would answer the next
  decision unseen. It is done here, once, for every control.

  The move timer. The clocks count down in the top row (lib/countdown.svelte.ts). The server decides that
  time is up and answers for the reader; until that comes, or the clocks are filled again, their controls
  are `busy` while their own clock is at zero and a sentence says why. An answer already on its way
  is waited for as always: the server still takes one that comes a moment late.

  What a decision points at. An option that refers to a ship or a hull zone is outlined on the
  table and its ship shown in the panel while the pointer is on the option or it has focus
  (`highlight`, from the controls). An attack is decided with the defender in the panel; the panel
  says when the ship it shows is not the one chosen in the tabs. The chosen ship changes by itself
  only when the ship the pending decision is about changes.

  Hidden information: the page draws what the view holds. The opponent's unrevealed dials are the
  server's `null` and a count: drawn face down. Nothing is inferred.

  The table as a control. A click on a ship (or on one of its hull zones) answers the reader's
  decision when exactly one of its options is that ship (or that hull zone of it): the same as
  pressing that option's button, lockout included (lib/decisions.ts `optionAt`). Any other click
  only chooses the ship to look at. The keyboard's way is always the decision's own buttons.

  Drawn on the table besides the ships: the maneuver tool's preview while the reader sets a course
  (the server's answer to the tool's last `preview`: its segments and where the ship ends, in the
  maneuver colour; dotted when the server says the course is not allowed), otherwise the last
  course moved (`scene.trace`, faint, switchable); while the reader chooses an attack, the range
  bands of the attacking hull zone (or of each zone offered, or of the one pointed at), named in
  words; the firing arcs on request; the ship and zone an option points at.

  Squadrons. In a game with squadrons they stand on the table and are listed under the ships (`SquadronPanel`): a click
  on one, or its row, chooses it as a tab chooses a ship, and its card then takes the ship's place; a click also
  answers as one on a ship does. The squadrons offered are ringed, and while a ship's Squadron command is resolved its
  range is drawn. A decision for a squadron's spot (`decision.spot`) is set with one tool, lib/spotTool.svelte.ts: the
  table then takes clicks and the arrow keys for its ghost (`SpotOverlay`), as does the control, and neither the
  squadron nor the ship it is put down beside has its name on the table, which would lie over the spots (the control
  names them), nor is the last move drawn; a click on another squadron's base or on a ship still only chooses what to
  look at. While several are offered to choose from, the chosen one has no name on the table either. A game without
  squadrons shows none of this.

  Layout slots: `TableTopBar`; `.board` (overlay switches, the `PlayArea` with its `overlays`
  snippet for anything drawn on the table); `.side` (ship tabs; `.turn`: the attack's dice tray
  and the decision's control; the ship panel); `.log`.
-->
<script lang="ts">
  import { tick, untrack } from 'svelte'

  import ArcsOverlay from '../components/ArcsOverlay.svelte'
  import BattleLog from '../components/BattleLog.svelte'
  import CoursePath from '../components/CoursePath.svelte'
  import DiceTray from '../components/DiceTray.svelte'
  import PlayArea from '../components/PlayArea.svelte'
  import RangeBands, { rangeSpots } from '../components/RangeBands.svelte'
  import ShipPanel from '../components/ShipPanel.svelte'
  import ShipTabs from '../components/ShipTabs.svelte'
  import SpotOverlay from '../components/SpotOverlay.svelte'
  import SquadronPanel from '../components/SquadronPanel.svelte'
  import TableTopBar from '../components/TableTopBar.svelte'
  import TargetOutline from '../components/TargetOutline.svelte'
  import ZoomButtons from '../components/ZoomButtons.svelte'
  import {
    COARSE_POINTER_QUERY, DECISION_LOCKOUT_MS, SIDE_TONES, SPOT_STEPS, TABLE_ONE_COLUMN_QUERY, TEXT,
  } from '../config'
  import { api } from '../lib/api'
  import { artFor } from '../lib/art'
  import type { Connection } from '../lib/connection'
  import { type TableTarget, controlFor, decisionShip, optionAt, optionTarget } from '../lib/decisions'
  import { countdown } from '../lib/countdown.svelte'
  import { botName } from '../lib/format'
  import { mediaQuery } from '../lib/media.svelte'
  import { sender } from '../lib/sender.svelte'
  import { leave } from '../lib/session'
  import { spotTool } from '../lib/spotTool.svelte'
  import {
    type TablePlayer, type TableView, type Tone, distanceToPolygon, outlineAround, tableView, toPercent,
  } from '../lib/table'
  import type {
    Catalog, ClientMessage, LobbySeat, Options, PendingDecision, Point, SceneShip, SceneSquadron, SquadronCardInfo,
  } from '../lib/types'
  import { type Zoom, WHOLE_TABLE } from '../lib/zoom'
  import { type Speaker, logSentence, owned, plain, playerName, sentence, shipOf, shipTitle, waitingLine } from '../lib/wording'

  let { connection }: { connection: Connection } = $props()
  const { lobby, game, clock, thinking, lastError, status, preview: previewed, spotPreview } = $derived(connection)
  const connected = $derived($status === 'open')

  // ---- what the game's messages do not say: how the server labels its bots, when a clock warns, the cards' text ----
  let options = $state<Options | null>(null)
  let catalog = $state<Catalog | null>(null)
  // Asked whenever the connection opens, for what is still missing. Without them a bot is called by its id and no
  // clock warns; a damage card is only its name.
  $effect(() => {
    if (!connected) return
    untrack(() => {
      if (!options) void api.options().then((answer) => (options = answer), () => undefined)
      if (!catalog) void api.catalog().then((answer) => (catalog = answer), () => undefined)
    })
  })

  // ---- who is who ----
  const view = $derived($game)
  const scene = $derived(view?.scene ?? null)
  const you = $derived(view?.you ?? null)
  const seats = $derived($lobby?.seats ?? [])
  const seatName = (seat: LobbySeat | undefined, index: number) =>
    !seat ? `Player ${index + 1}` : seat.bot === null ? seat.name || `Player ${index + 1}` : botName(seat.bot, options)
  const toneOf = (seat: LobbySeat | undefined): Tone => (seat ? (SIDE_TONES[seat.faction] ?? 'plain') : 'plain')
  /** One entry per player of the game (the scene's count; the lobby's names). */
  const playerCount = $derived(Math.max(scene?.players.length ?? 0, seats.length))
  const players = $derived(
    Array.from({ length: playerCount }, (_, index): TablePlayer => {
      const name = seatName(seats[index], index)
      return index === you
        ? { name: 'You', tone: toneOf(seats[index]), edge: 'Your edge' }
        : { name, tone: toneOf(seats[index]), edge: sentence(owned(name, 'edge')) }
    }),
  )
  const who = $derived<Speaker>({ you, names: players.map((player) => player.name) })
  const wording = $derived(scene ? { scene, who } : null)

  // ---- the decision ----
  const pending = $derived(scene?.pending ?? null)
  /** What the game waits for, when it is a decision. Anything else a server may one day wait on is simply waited for. */
  const decision = $derived<PendingDecision | null>(pending?.type === 'decision' ? pending : null)
  /** The reader's own decision, with its options: the only kind that gets controls. */
  const mine = $derived(decision !== null && decision.player === you && decision.options !== null ? decision : null)
  const Control = $derived(mine ? controlFor(mine.kind) : null)
  /** Which control is up: each of the reader's decisions is a new one (the count of answers tells them apart). */
  const controlKey = $derived(view && mine ? view.answered : null)

  const outbox = sender(() => connection)

  // The lockout: a control takes no answer until it has been up for a moment.
  /** The control (its key) that has been up long enough to be answered. */
  let settled = $state<number | null>(null)
  const settling = $derived(controlKey !== null && settled !== controlKey)
  $effect(() => {
    const key = controlKey
    if (key === null) return
    const timer = setTimeout(() => (settled = key), DECISION_LOCKOUT_MS)
    return () => clearTimeout(timer)
  })

  // The move timer.
  const timer = countdown(() => $clock)
  const running = $derived($clock?.clock.running ?? null)
  const clocks = $derived(timer.left && { left: timer.left, running, warn: options?.move_timer.warn ?? null })
  /**
   * The game waits for the reader, whose time is up. Whether their clock is said to run does not matter: without a
   * connection none is, and when it opens again the server has not spoken yet.
   */
  const outOfTime = $derived(mine !== null && you !== null && timer.left?.[you] === 0)

  const busy = $derived(!connected || outbox.pending || settling || outOfTime)

  /**
   * Whether keyboard focus was on the decision when it was answered: it then goes to what follows, or back to
   * the control pressed (`pressed`) when the answer is refused (it was disabled while the answer was on its way,
   * and a browser drops the focus of a disabled control).
   */
  let turnBox = $state<HTMLElement>()
  let follow = false
  let pressed: HTMLElement | null = null

  function sendAnswer(message: ClientMessage): void {
    const focused = document.activeElement instanceof HTMLElement ? document.activeElement : null
    follow = (focused && turnBox?.contains(focused)) ?? false
    pressed = follow ? focused : null
    outbox.send(message)
  }
  function answer(option: number): void {
    if (!view || settling || outOfTime) return
    sendAnswer({ type: 'answer', option, answered: view.answered })
  }
  function course(clicks: number[], side: string | null): void {
    if (!view || settling || outOfTime) return
    sendAnswer({ type: 'course', clicks, side, answered: view.answered })
  }

  /** Ask where a setting of the maneuver tool goes: not an answer, so not through the sender (it ends no wait). */
  function preview(clicks: number[], side: string | null): boolean {
    return connected && connection.send({ type: 'preview', clicks, side })
  }
  /** The maneuver tool's last preview while the reader sets a course (the connection forgets it with every view). */
  const asked = $derived(mine?.kind === 'course' ? $previewed : null)
  /** The server's answer to it, drawn on the table. */
  const coursePreview = $derived(asked?.result ?? null)

  /** The spot being set for a squadron, when that is what the reader decides. */
  const spots = spotTool({
    view: () => view,
    decision: () => mine,
    table: () => (scene ? tableView(scene.play_area, you) : null),
    busy: () => busy,
    previewed: () => $spotPreview,
    ask: ([x, y]) => connected && connection.send({ type: 'preview_spot', x, y }),
    answer: ([x, y]) => {
      if (view && !settling && !outOfTime) sendAnswer({ type: 'spot', x, y, answered: view.answered })
    },
  })
  const spot = $derived(spots.active)

  // A refusal is about the view it came to: the next view is the truth, and the old words go.
  let answeredSeen: number | null = null
  $effect(() => {
    const now = view?.answered ?? null
    if (answeredSeen !== null && now !== null && now !== answeredSeen) untrack(() => connection.clearError())
    answeredSeen = now
  })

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
    const text = decision.player === you ? 'Your decision' : `Decision: ${playerName(who, decision.player)}`
    return { player: decision.player, text }
  })

  // ---- ship by ship ----
  /** The reader's own ships first, then the others, each side in the server's order. */
  const ships = $derived.by(() => {
    const all = scene?.ships ?? []
    return [...all.filter((ship) => ship.owner === you), ...all.filter((ship) => ship.owner !== you)]
  })
  const shipBy = (uid: number | null | undefined) => (uid == null ? null : (scene?.ships.find((ship) => ship.uid === uid) ?? null))
  const squadrons = $derived(scene?.squadrons ?? [])
  const squadronBy = (uid: number | null | undefined) =>
    (uid == null ? null : (squadrons.find((one) => one.uid === uid) ?? null))
  /** The ship or squadron chosen, by its uid (no two have the same). */
  let picked = $state<number | null>(null)
  const chosenSquadron = $derived<SceneSquadron | null>(squadronBy(picked))
  const chosen = $derived<SceneShip | null>(
    chosenSquadron ? null : (ships.find((ship) => ship.uid === picked) ?? ships[0] ?? null),
  )
  const selected = $derived(chosenSquadron?.uid ?? chosen?.uid ?? null)

  /** What the reader's pending decision is about (an attack's defender, the one that acts), and as what. */
  const about = $derived(mine ? decisionShip(mine, squadrons) : null)
  // The ship a decision is about comes to the front when it is another one than last time; until
  // then the reader looks where they like, and a new view does not take that away.
  let aboutSeen: number | null = null
  $effect(() => {
    const uid = about?.ship ?? about?.squadron ?? null
    if (uid === null || uid === aboutSeen) return
    aboutSeen = uid
    untrack(() => (picked = uid))
  })

  // What follows an answer gets the focus the answered control had.
  $effect(() => {
    void view?.answered
    if (!follow) return
    follow = false
    pressed = null
    void tick().then(() => turnBox?.focus())
  })
  // A refused answer gives the focus back to the control that was pressed, once it is enabled again.
  $effect(() => {
    if ($lastError === null || !follow) return
    const back = pressed
    follow = false
    pressed = null
    void tick().then(() => {
      if (document.activeElement && document.activeElement !== document.body) return // the reader has moved on
      const usable = back?.isConnected && !back.matches(':disabled')
      ;(usable ? back : turnBox)?.focus()
    })
  })

  // Out of time, the control that has the focus is disabled, which would drop it.
  $effect(() => {
    if (outOfTime && turnBox?.contains(document.activeElement)) turnBox.focus()
  })

  // ---- what the decision points at ----
  /** The ship (and hull zone) of the option under the pointer or in focus. */
  let hinted = $state<TableTarget | null>(null)
  // An option that is gone points at nothing.
  $effect(() => {
    void controlKey
    untrack(() => (hinted = null))
  })
  const hintedShip = $derived(shipBy(hinted?.ship))
  const hintedSquadron = $derived(squadronBy(hinted?.squadron))
  /** The ships the reader's options refer to: named on the table without being pointed at. */
  const offered = $derived(
    new Set(mine && scene ? (mine.options ?? []).flatMap((option) => optionTarget(mine, option, scene)?.ship ?? []) : []),
  )
  /** The squadrons they refer to, ringed on the table. */
  const offeredSquadrons = $derived.by(() => {
    if (!mine || !scene) return []
    const uids = (mine.options ?? []).map((option) => optionTarget(mine, option, scene)?.squadron)
    return squadrons.filter((one) => !one.destroyed && uids.includes(one.uid))
  })
  /**
   * The pieces offered, when there are several and squadrons among them: they may stand close, and a name would lie
   * over the next one. They are ringed; the pointer, the options and the panel name them.
   */
  const crowd = $derived.by(() => {
    const all = [...offered, ...offeredSquadrons.map((one) => one.uid)]
    return offeredSquadrons.length && all.length > 1 ? all : []
  })
  /** What a click on the table can answer: ships, hull zones, squadrons (lib/decisions.ts `optionAt`). */
  const pickHint = $derived.by(() => {
    const kinds = new Set((mine?.options ?? []).map((option) => option.kind))
    const onShips = kinds.has('ship') || kinds.has('zone')
    if (kinds.has('squadron')) return onShips ? TEXT.pickPieceOnTable : TEXT.pickSquadronOnTable
    if (kinds.has('move')) return TEXT.pickToMove
    return onShips ? TEXT.pickOnTable : null
  })
  /** The hull zones of the attack being resolved, marked while no option points elsewhere. */
  const attackMarks = $derived.by(() => {
    const attack = scene?.attack
    if (!attack) return []
    return [
      { ship: shipBy(attack.attacker), zone: attack.attacking_zone },
      { ship: shipBy(attack.defender), zone: attack.defending_zone },
    ].flatMap((mark) => (mark.ship && !mark.ship.destroyed ? [{ ship: mark.ship, zone: mark.zone }] : []))
  })

  /** The squadrons of the attack being resolved, ringed as the ships' hull zones are marked. */
  const attackSquadrons = $derived(
    squadrons.filter((one) => !one.destroyed && [scene?.attack?.attacker, scene?.attack?.defender].includes(one.uid)),
  )

  /** The ship in the panel: the one an option points at while it does, otherwise the chosen one. */
  const shown = $derived<SceneShip | null>(hintedShip ?? (hintedSquadron ? null : chosen))
  /** The squadron shown in its place, likewise. */
  const shownSquadron = $derived<SceneSquadron | null>(hintedSquadron ?? (hintedShip ? null : chosenSquadron))
  /** Why the panel shows this ship, when it is not simply the reader's choice. */
  const showing = $derived.by(() => {
    const uid = (shown ?? shownSquadron)?.uid
    if (!wording || uid === undefined) return null
    if ((hintedShip || hintedSquadron) && uid !== selected) return `Preview of the option: ${shipOf(wording, uid)}.`
    if ((about?.ship ?? about?.squadron) !== uid) return null
    if (about?.role === 'defender') return `Showing the defender: ${shipOf(wording, uid)}.`
    if (about?.role === 'target')
      return (
        `Showing a possible target: ${shipOf(wording, uid)}. ` +
        `Point at an option to see its ${shown ? 'ship' : 'squadron'}.`
      )
    return null
  })

  /** What the tabs say of the ships right now: which ones the pending decision lets the reader activate. */
  const notes = $derived.by(() => {
    const out: Record<number, string> = {}
    if (mine?.kind === 'activate_ship')
      for (const option of mine.options ?? []) if (option.kind === 'ship') out[option.ship] = 'Can activate'
    return out
  })

  let playArea = $state<ReturnType<typeof PlayArea>>()
  let zoom = $state<Zoom>(WHOLE_TABLE)
  function select(uid: number): void {
    picked = uid
  }
  /** A row of the squadrons' list pressed: what it shows stands above the list, which can be longer than the window. */
  let squadronBox = $state<HTMLElement>()
  function selectRow(uid: number): void {
    select(uid)
    void tick().then(() => bringUp(squadronBox))
  }
  /** Scroll to a part of the side column: the column itself, or, where it does not scroll by itself, the page. */
  let sideBox = $state<HTMLElement>()
  function bringUp(part: HTMLElement | undefined): void {
    if (!part || !sideBox) return
    if (stacked) part.scrollIntoView?.({ block: 'start' })
    else sideBox.scrollTop += part.getBoundingClientRect().top - sideBox.getBoundingClientRect().top
  }
  // The side column scrolls by itself. With the squadrons under it a new decision would come up out of sight.
  $effect(() => {
    if (controlKey === null || stacked || !untrack(() => squadrons.length)) return
    void tick().then(() => {
      if (!turnBox || !sideBox) return
      const [turn, side] = [turnBox.getBoundingClientRect(), sideBox.getBoundingClientRect()]
      if (turn.top < side.top || turn.bottom > side.bottom) bringUp(turnBox)
    })
  })
  /** A click on a ship of the table: it is chosen, and it answers the decision when it is one of its options. */
  function clickedShip(uid: number, point: Point | null, event: MouseEvent): void {
    if (spot && spot.ship?.uid === uid) return setSpot(point, event) // it is among the spots now
    select(uid)
    if (!mine || !scene || busy) return
    const option = optionAt(mine, scene, uid, point)
    if (option !== null) answer(option)
  }
  /** While a spot is set, a click on the table moves the ghost there, or onto a suggested spot close by. */
  function setSpot(point: Point | null, event: MouseEvent): void {
    if (point) spot?.tap(point, playArea?.clickReach(event, SPOT_STEPS.snapPx) ?? 0)
  }
  /**
   * A click on a squadron: as on a ship. While a spot is set, the bases that are only still where they were (the one
   * that moves; those under the ship that moved onto them) are in nobody's way: a click there is one on the table.
   */
  function clickedSquadron(uid: number, point: Point | null, event: MouseEvent): void {
    const squadron = squadronBy(uid)
    const lifted =
      spot && squadron &&
      (uid === spot.squadron.uid || (spot.ship && distanceToPolygon(squadron.centre, spot.ship.base) < squadron.radius))
    if (lifted) return setSpot(point, event)
    select(uid)
    if (!mine || !scene || busy) return
    const option = optionAt(mine, scene, uid, null)
    if (option !== null) answer(option)
  }
  function find(ship: SceneShip): void {
    playArea?.showSpot([ship.pose[0], ship.pose[1]])
  }

  // ---- the layout: one column in a narrow window, where the page itself scrolls ----
  const narrow = mediaQuery(TABLE_ONE_COLUMN_QUERY)
  const finger = mediaQuery(COARSE_POINTER_QUERY)
  const stacked = $derived(narrow.matches)

  // ---- overlays ----
  let showZones = $state(true)
  let showArcs = $state(false)
  let showRange = $state(true)
  let showTrace = $state(true)

  /** The course being set: the ship and the server's answer about it. */
  const courseShip = $derived(mine?.kind === 'course' ? shipBy(view?.course?.ship ?? mine.ship) : null)
  /** The last course moved, when nothing is being set: neither a course nor a squadron's spot. */
  const trace = $derived(!coursePreview && !spot && scene?.trace ? scene.trace : null)
  const traceShip = $derived(shipBy(trace?.ship))

  /** While the reader chooses an attack: the ship that attacks and the hull zones whose ranges to draw. */
  const ranges = $derived.by(() => {
    if (!mine || !scene || !['attack_zone', 'attack_target', 'defending_zone'].includes(mine.kind)) return null
    const of = (key: string) => mine.context.find(([name]) => name === key)?.[1]
    const attacker = shipBy(mine.kind === 'attack_zone' ? (mine.ship ?? (of('ship') as number | undefined)) : (of('attacker') as number | undefined))
    if (!attacker || attacker.destroyed) return null
    const named = of('attacking_zone')
    const offered = (mine.options ?? []).flatMap((option) => (option.kind === 'zone' ? [option.zone] : []))
    const pointed = mine.kind === 'attack_zone' && hinted?.ship === attacker.uid && hinted.zone ? [hinted.zone] : null
    const zones = typeof named === 'string' ? [named] : (pointed ?? offered)
    return zones.length ? { ship: attacker, zones } : null
  })
  const rangeLabels = $derived(
    ranges && showRange && scene
      ? ranges.zones.flatMap((zone) => rangeSpots(ranges.ship, zone, scene.measures.range_ruler).map((spot) => ({ ...spot, zone })))
      : [],
  )
  /** While the reader resolves a Squadron command: the ship whose command it is, for its range. */
  const commander = $derived(mine?.kind === 'command_squadron' ? shipBy(about?.ship) : null)

  /** Ships still in play, with or without their hull zone lines. */
  const onTable = $derived(
    (scene?.ships ?? []).filter((ship) => !ship.destroyed).map((ship) => (showZones ? ship : { ...ship, zones: [] })),
  )

  // ---- the squadrons' cards ----
  const squadronCard = $derived.by(() => {
    const card = catalog?.cards.find((one) => one.kind === 'squadron' && one.id === shownSquadron?.card_id)
    return (card as SquadronCardInfo | undefined) ?? null
  })

  // ---- the log ----
  const logLines = $derived(view && wording ? (view.log ?? []).map((entry) => logSentence(entry, wording)) : [])

  const PANEL_ID = 'ship-panel'
  const tabId = (uid: number) => `ship-tab-${uid}`
</script>

<div
  class={['game', { stacked, 'sets-spot': spot }]}
  style:--table-width={scene?.play_area.width}
  style:--table-depth={scene?.play_area.depth}
>
  <div class="top"><TableTopBar {scene} {players} {turnOf} {clocks} {status} {stacked} onleave={leave} /></div>

  <section class="board" aria-label="Table">
    {#if scene}
      <div class="tools">
        <span class="label">Show</span>
        <button type="button" class="switch" aria-pressed={showZones} onclick={() => (showZones = !showZones)}>Hull zones</button>
        <button type="button" class="switch" aria-pressed={showArcs} onclick={() => (showArcs = !showArcs)}>Firing arcs</button>
        {#if ranges || commander}
          <button type="button" class="switch" aria-pressed={showRange} onclick={() => (showRange = !showRange)}>Range</button>
        {:else if trace}
          <button type="button" class="switch" aria-pressed={showTrace} onclick={() => (showTrace = !showTrace)}>Last move</button>
        {/if}
        {#if showArcs}
          <span class="muted small">
            {chosen && !chosen.destroyed ? `Arcs of ${shipTitle(scene, chosen.uid)}.` : 'Choose a ship to see its arcs.'}
          </span>
        {:else if ranges && showRange}
          <span class="muted small" data-range-words>
            Range from {shipTitle(scene, ranges.ship.uid)}, {ranges.zones.map(plain).join(', ')}: close, medium and long, in its firing arc.
          </span>
        {:else if commander && showRange}
          <span class="muted small" data-range-words>
            The line around {shipTitle(scene, commander.uid)}: its Squadron command reaches your squadrons whose bases
            are at least partly within it, and others that one with Relay can pass it on to.
          </span>
        {:else if trace && traceShip && showTrace}
          <span class="muted small" data-trace-words>
            Last move: {shipTitle(scene, traceShip.uid)}{trace.differs ? ', stopped short of the end of the tool' : ''}.
          </span>
        {/if}
        <span class="gap"></span>
        <ZoomButtons bind:zoom />
        {#if stacked}<p class="muted small hint" data-wheel-hint>{TEXT.wheelNeedsModifier}</p>{/if}
      </div>
      <PlayArea
        bind:this={playArea}
        area={scene.play_area}
        viewer={you}
        obstacles={scene.obstacles}
        ships={onTable}
        squadrons={squadrons.filter((one) => !one.destroyed)}
        {players}
        label={spot
          ? finger.matches ? TEXT.spotTableTouch : TEXT.spotTable
          : 'Play area. Choose a ship here or in the list of ships; plus and minus zoom, ' +
            'the arrow keys move a zoomed view.'}
        pointer={spot !== null}
        application={spot !== null}
        onpoint={spot ? setSpot : undefined}
        onkeydown={spot ? (event) => spot.keyed(event, true) : undefined}
        zoomable
        bind:zoom
        zoomButtons={false}
        wheel={stacked ? 'modifier' : 'plain'}
        selected={[spot?.squadron.uid, spot?.ship?.uid].includes(selected ?? undefined) ? null : selected}
        cards={catalog?.cards}
        quiet={crowd}
        nameAlways={(ship) =>
          !artFor(ship) ||
          ('uid' in ship && ((offered.has(ship.uid) && !crowd.length) || ship.uid === hinted?.ship))}
        onship={(ship, _key, point, event) => 'uid' in ship && clickedShip(ship.uid, point, event)}
        onsquadron={squadrons.length ? clickedSquadron : undefined}
      >
        {#snippet overlays(table: TableView)}
          {#if ranges && showRange}
            <RangeBands ship={ranges.ship} zones={ranges.zones} ruler={scene.measures.range_ruler} {table} />
          {/if}
          {#if commander && showRange}
            <path
              class="command-range"
              data-command-range={commander.uid}
              d={outlineAround(commander.base, scene.measures.range_ruler.medium_mm)}
            />
          {/if}
          {#if showArcs && chosen && !chosen.destroyed}
            <ArcsOverlay ship={chosen} tone={players[chosen.owner]?.tone ?? 'plain'} {table} />
          {/if}
          {#if coursePreview && courseShip}
            <CoursePath
              ship={courseShip}
              tool={coursePreview.tool}
              planned={coursePreview.planned}
              actual={coursePreview.differs ? (coursePreview.actual?.base ?? null) : null}
              variant={coursePreview.legal ? 'preview' : 'refused'}
            />
          {:else if trace && showTrace}
            <CoursePath ship={traceShip} tool={trace.tool} planned={trace.differs ? trace.planned : null} start={trace.start} variant="trace" />
          {/if}
          {#if hinted}
            {#if hintedShip && !hintedShip.destroyed}<TargetOutline ship={hintedShip} zone={hinted.zone ?? null} />{/if}
            {#if hintedSquadron && !hintedSquadron.destroyed}<TargetOutline squadron={hintedSquadron} />{/if}
          {:else}
            {#each attackMarks as mark (mark.ship.uid)}<TargetOutline ship={mark.ship} zone={mark.zone} base={false} />{/each}
            {#each attackSquadrons as squadron (squadron.uid)}<TargetOutline {squadron} />{/each}
            {#each offeredSquadrons as squadron (squadron.uid)}<TargetOutline {squadron} offered />{/each}
          {/if}
          {#if spot}<SpotOverlay tool={spot} {scene} {table} />{/if}
        {/snippet}
        {#snippet over(table: TableView)}
          {#each rangeLabels as spot (`${spot.zone}-${spot.band}`)}
            <span class="range-name" data-range-label={spot.band} style:left={toPercent(table, spot.at).left} style:top={toPercent(table, spot.at).top}>
              {spot.band}
            </span>
          {/each}
        {/snippet}
      </PlayArea>
    {:else}
      <p class="muted">The table is being laid out…</p>
    {/if}
  </section>

  <aside class="side" bind:this={sideBox} aria-label="Ships and decisions">
    {#if scene && ships.length}
      <ShipTabs
        {ships}
        {players}
        selected={chosen?.uid ?? null}
        onselect={select}
        {notes}
        panelId={PANEL_ID}
        {tabId}
        {you}
      />
    {/if}

    <div class="turn" bind:this={turnBox} tabindex="-1">
      {#if $lastError}<p class="refusal" role="alert">{$lastError}</p>{/if}
      {#if outbox.notSent}<p class="refusal" role="alert">{TEXT.notSent}</p>{/if}
      <!-- What the attack's decisions are about: the same for both players. -->
      {#if scene?.attack && wording}<DiceTray attack={scene.attack} {wording} />{/if}
      <!-- Always there, and only its words change: a screen reader may miss a sentence that comes with its element. -->
      <p class="out-of-time" role="status">{outOfTime && !outbox.pending ? TEXT.outOfTime : ''}</p>
      {#if view && mine && Control}
        <section class="card decision chamfer" aria-label="Your decision" aria-busy={settling} data-settling={settling}>
          <span class="label yours">Your decision</span>
          <!-- Each decision starts its control afresh (a dial that was turned, a list that was scrolled). -->
          {#key view.answered}
            <Control
              {view}
              decision={mine}
              {who}
              {busy}
              {selected}
              {select}
              highlight={(target) => (hinted = target)}
              {answer}
              {course}
              {preview}
              previewed={asked}
              {spot}
            />
            {#if pickHint}<p class="small muted pick-hint">{pickHint}</p>{/if}
          {/key}
        </section>
      {:else}
        <p class="waiting" role="status">{turnLine}</p>
        {#if resultLine}<p class="result">{resultLine}</p>{/if}
      {/if}
    </div>

    {#if scene && shown}
      <div class="card chamfer">
        <ShipPanel
          ship={shown}
          title={shipTitle(scene, shown.uid)}
          owner={players[shown.owner] ?? { name: `Player ${shown.owner + 1}`, tone: 'plain' }}
          mine={shown.owner === you}
          faction={seats[shown.owner]?.faction ?? ''}
          cards={catalog?.damage_cards[$lobby?.settings.ruleset ?? '']}
          features={$lobby?.settings.features}
          switches={options?.features[$lobby?.settings.ruleset ?? '']}
          {showing}
          id={PANEL_ID}
          labelledby={tabId(shown.uid)}
          onfind={() => find(shown)}
        />
      </div>
    {/if}
    {#if squadrons.length}
      <div class="card chamfer" bind:this={squadronBox}>
        <SquadronPanel
          {squadrons}
          {players}
          factions={seats.map((seat) => seat.faction)}
          {you}
          shown={shownSquadron}
          selected={chosenSquadron?.uid ?? null}
          onselect={selectRow}
          card={squadronCard}
          cards={catalog?.cards}
          showing={shownSquadron ? showing : null}
          onfind={() => shownSquadron && playArea?.showSpot(shownSquadron.centre)}
        />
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
    display: grid;
    min-width: 0;
  }

  .top > :global(*) {
    min-width: 0;
  }

  .gap {
    flex: 1;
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

  .hint {
    flex-basis: 100%;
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
    /* A ship's name may be one long word: whatever holds it here breaks within it, and never widens the page. */
    overflow-wrap: anywhere;
  }

  .turn:focus-visible {
    outline-offset: calc(-1 * var(--focus-ring-width));
  }

  .yours {
    color: var(--color-accent);
  }

  .out-of-time {
    color: var(--color-alert);
    font-weight: var(--weight-body-strong);
  }

  /* Without words it is out of the grid: no row, and no gap for one. Still displayed, so a screen reader keeps it. */
  .out-of-time:empty {
    position: absolute;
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

  /* How far a ship's Squadron command reaches: the same line for either side, named in words over the table. */
  .command-range {
    fill: none;
    stroke: var(--color-table-target);
    stroke-width: var(--table-line-width);
    stroke-dasharray: var(--command-range-dash);
    vector-effect: non-scaling-stroke;
    pointer-events: none;
  }

  /* A range band's name over the table, on a chip like a ship's name. */
  .range-name {
    position: absolute;
    transform: translate(-50%, -50%);
    padding: 0 var(--space-1);
    background: color-mix(in srgb, var(--color-ground) calc(var(--table-chip-opacity) * 100%), transparent);
    color: var(--color-text);
    font-family: var(--font-display);
    font-size: var(--text-xs);
    pointer-events: none;
  }

  .log {
    grid-area: log;
    position: relative;
    display: grid;
    /* The log is as tall as its row and scrolls inside it, however many lines it holds. */
    grid-template-rows: minmax(0, 1fr);
    min-height: 0;
  }

  /*
   * A narrow window (a phone, a small tablet upright): one column, the page scrolls. `stacked` is
   * set from config.ts `TABLE_ONE_COLUMN_QUERY` (a media query here could not read a constant, and
   * the script needs the same fact: where the page scrolls, the wheel is the page's).
   */
  .game.stacked {
    --play-area-max-height: calc(100dvh - var(--table-header));
    grid-template: 'top' auto 'board' auto 'side' auto 'log' auto / minmax(0, 1fr);
    height: auto;
    padding: 0 var(--space-3) var(--space-4);
  }

  .stacked .side {
    padding-left: 0;
    border-left: 0;
    overflow-y: visible;
    contain: none;
  }

  /* While a spot is set, its control comes right under the table it is set on. */
  .stacked.sets-spot .turn {
    order: -1;
  }

  .stacked .log {
    height: var(--table-min-height);
  }
</style>
