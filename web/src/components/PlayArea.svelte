<!--
  The table, drawn to scale. The SVG's viewBox is the play area in the server's own millimetres;
  everything on the table (grid, deployment zones, obstacles, ships, and a screen's `overlays`) is
  drawn in the server's coordinates inside one `<g>` whose transform is the view (lib/table.ts: the
  viewer's own edge is at the bottom of the screen). Nothing is ever converted by hand.

  It takes the setup message and the game scene as they are: `area` is either one's `play_area`,
  `ships` either one's ships, `obstacles` are the same in both. Hull zone lines are drawn from the
  `zones` each ship carries (both messages send them). `zones` (deployment zones) are only in the setup message.

  Words and numbers are HTML laid over the SVG, placed with `toPercent` from the same geometry:
  the mark of each ship's owner with the ship's name, obstacle kinds, and a screen's `over`. A
  ship's name is always in the page for a screen reader; `names` says when it is in sight: `hover`
  (while the pointer is on the ship, and for the chosen ship), `always`, or `selected` (the chosen
  ship only). `nameAlways` picks ships that are named in every mode (a screen passes the ships
  nobody has drawn: the table itself knows nothing of the drawings). The name is on the ship's side
  that is away from the nearest edge of the table. Whose edge is whose is written in the margin
  above and below the table, where it covers nothing.

  What a player can do with the table is three things, each a prop of its own:
    - `pointer`: it reports the pointer in table coordinates (`onhover`, `onpoint` for a click or tap);
    - `focusable`: it is a stop for the Tab key and hands the keys pressed on it (on the table
      itself, not on a control inside it; only while it has focus: there is no handler on the page)
      to `onkeydown`;
    - `application`: its role is "application" (a control with keys of its own) instead of "group".
  `interactive` is the three at once; each of them, when given, wins over it. A screen whose table
  must keep the focus while there is nothing to steer keeps `focusable` and `application` on and
  turns only `pointer` off. A zoomable table is focusable unless told otherwise.

  Size: as wide as its container, but no taller than `--play-area-max-height` (set it on a parent);
  the names of the edges are within that height.

  `zoomable` lets the player look closer (ships are small at true scale on a full table): buttons
  over the table, the wheel, a pinch, and, with the table in focus, the keys of `TABLE_KEYS`; when
  zoomed in, dragging moves the view. The gestures themselves are lib/tableGestures.ts. The wheel
  is the table's only while it can zoom that way (otherwise the page scrolls); on a page that
  itself scrolls, pass `wheel="modifier"`: the wheel then zooms only with Ctrl or Cmd held. The table is drawn on a "sheet" laid out `scale` times the
  size of the play area and shifted (lib/zoom.ts); the SVG and the HTML over it are both the
  sheet, so `toPercent` and the browser's own pointer conversion hold at every zoom. A parent can
  call `showSpot(point)` (through `bind:this`) to bring a spot of the table into the middle, and `clickReach(event)` to
  know how much of the table a click may miss by.

  `onship` makes the ships clickable (a pointer's shortcut: a screen offers the same choice as real
  controls elsewhere); a click on a ship is then the ship's and is not reported by `onpoint` too.
  It is told where on the table the click was, so a screen can tell the hull zone.
  `selected` (a game ship's `uid`, or a setup ship's place in the list) is outlined and named.
  A ship is labelled with the name its player gave it, or else its card's name and, in the game, the
  number that tells it from its fleet's others of the same card (lib/wording.ts `shipLabel`; a long name
  is cut short; the number never is).

  `squadrons` are the game scene's, or setup's through `placedSquadrons` (lib/table.ts), drawn over the ships and the
  obstacles and under the overlays. The mark of its owner is by each one always, its name while the pointer is on it
  or while it is `selected` (a squadron's `uid` is no ship's), whatever `names` says: there are too many of them to
  name all. For a screen reader the name comes with the hull left and whether it has activated. `onsquadron(uid)`
  makes them clickable, as `onship` does the ships. A base is small on a phone, so around each one a tap counts for
  the nearest squadron (`TOUCH_TARGET_PX` across), except on a ship, and except while the table itself takes clicks
  (`pointer` with `onpoint`): then the ground beside a base is a spot like any other, where a squadron may be put.
-->
<script lang="ts">
  import type { Snippet } from 'svelte'

  import { INCHES_PER_FOOT, MM_PER_INCH, TABLE_GRID, TABLE_LABEL_ROOM, TABLE_ZOOM, TOUCH_TARGET_PX } from '../config'
  import { squadronTypeName, titled } from '../lib/format'
  import {
    type AreaSize,
    type TablePlayer,
    type TableSquadron,
    type TableView,
    type Tone,
    centreOf,
    clientToTable,
    gridLines,
    mmPerPixel,
    pointsOf,
    poseOf,
    svgTransform,
    tableView,
    toPercent,
    toSvg,
    uprightTransform,
  } from '../lib/table'
  import type { CardInfo, ObstacleShape, PlayerIndex, Point, Polygon, SceneShip, SetupShip } from '../lib/types'
  import { type GestureState, tableGestures, viewKey } from '../lib/tableGestures'
  import { type Zoom, WHOLE_TABLE, centredOn, clampZoom, sheetBox } from '../lib/zoom'
  import { shipLabel } from '../lib/wording'
  import ShipToken from './ShipToken.svelte'
  import SideMark from './SideMark.svelte'
  import SquadronToken from './SquadronToken.svelte'
  import ZoomButtons from './ZoomButtons.svelte'

  interface Props {
    /** The play area's size: the setup message's or the game scene's `play_area`. */
    area: AreaSize
    /** The player who looks at the table: their edge is at the bottom. Null for no seat (as player 0). */
    viewer?: PlayerIndex | null
    obstacles?: ObstacleShape[]
    /** Ships of the setup message or of the game scene, as sent. */
    ships?: (SetupShip | SceneShip)[]
    /** Squadrons of the game scene, or of the setup message through `placedSquadrons`. */
    squadrons?: TableSquadron[]
    /** Each player's deployment zone (setup message), drawn as a dashed line. */
    zones?: Polygon[]
    /** The player whose zone is lit: where a ship may be placed now. */
    highlightZone?: PlayerIndex | null
    players?: TablePlayer[]
    /** The catalog's cards, for the type of a squadron whose name does not say it. */
    cards?: readonly CardInfo[] | null
    /** Ships and squadrons (by key) whose name does not come in sight by their being the chosen one. */
    quiet?: readonly number[]
    /** The table's name for a screen reader. */
    label?: string
    /** The id of an element that explains how to use the table. */
    describedby?: string
    /** `pointer`, `focusable` and `application` at once (each of them, when given, wins). */
    interactive?: boolean
    /** Report the pointer on the table: `onhover` and `onpoint`. */
    pointer?: boolean
    /** A stop for the Tab key, whose key presses go to `onkeydown`. Without it: `interactive`, or `zoomable` (for the view's keys). */
    focusable?: boolean
    /** The role "application": a control with keys of its own. Otherwise a plain group. */
    application?: boolean
    /** When a ship's name is in sight (it is always in the page): see the top of this file. */
    names?: 'hover' | 'always' | 'selected'
    /** Ships named in sight whatever `names` says (the ships with no drawing, on a screen that knows them). */
    nameAlways?: (ship: SetupShip | SceneShip) => boolean
    /** The pointer moved over the table (not for a finger: a touch that slides scrolls the page). */
    onhover?: (point: Point, event: PointerEvent) => void
    /** A click or tap on the table (not one on a ship, when `onship` takes those). */
    onpoint?: (point: Point, event: MouseEvent) => void
    onkeydown?: (event: KeyboardEvent, view: TableView) => void
    /** SVG drawn over the ships in table coordinates (ghosts, arcs, range bands). */
    overlays?: Snippet<[TableView]>
    /** HTML over the table; place it with `toPercent(view, point)`. */
    over?: Snippet<[TableView]>
    /** Let the player zoom and pan the table. */
    zoomable?: boolean
    /**
     * The view of a zoomable table (lib/zoom.ts). Bind it to show the zoom elsewhere or to offer
     * buttons of the screen's own (then set `zoomButtons` to false); change it only through lib/zoom.ts.
     */
    zoom?: Zoom
    /** The table's own zoom buttons, in its corner. */
    zoomButtons?: boolean
    /** `modifier`: the wheel zooms only with Ctrl or Cmd held (a page that itself scrolls); `plain`: the wheel alone. */
    wheel?: 'plain' | 'modifier'
    /** The chosen ship (its `uid`; a setup ship's place in `ships`) or squadron (its `uid`): outlined and named. */
    selected?: number | null
    /**
     * A click or tap on a ship: the ship's alone, not also the table's (`onpoint`). `point` is where
     * on the table it was (null where the page cannot tell: no layout), so a screen can tell which
     * hull zone was clicked.
     */
    onship?: (ship: SetupShip | SceneShip, key: number, point: Point | null, event: MouseEvent) => void
    /** A click or tap on a squadron, or near it: the squadron's alone, not also the table's. `point` as for a ship. */
    onsquadron?: (uid: number, point: Point | null, event: MouseEvent) => void
  }

  let {
    area,
    viewer = null,
    obstacles = [],
    ships = [],
    squadrons = [],
    zones = [],
    highlightZone = null,
    players = [],
    cards = null,
    quiet = [],
    label = 'Play area',
    describedby,
    interactive = false,
    pointer,
    focusable,
    application,
    names = 'hover',
    nameAlways,
    onhover,
    onpoint,
    onkeydown,
    overlays,
    over,
    zoomable = false,
    zoom = $bindable(WHOLE_TABLE),
    zoomButtons = true,
    wheel = 'plain',
    selected = null,
    onship,
    onsquadron,
  }: Props = $props()

  const view = $derived(tableView(area, viewer))
  const reportsPointer = $derived(pointer ?? interactive)
  const takesFocus = $derived(focusable ?? (interactive || zoomable))
  const isApplication = $derived(application ?? interactive)
  const gridStep = (MM_PER_INCH * INCHES_PER_FOOT) / TABLE_GRID.linesPerFoot
  /** Every so-many-th line is a whole foot from the table's corner: drawn heavier. */
  const lines = (length: number) =>
    gridLines(length, gridStep).map((line) => ({ ...line, foot: line.index % TABLE_GRID.linesPerFoot === 0 }))
  const columns = $derived(lines(view.width))
  const rows = $derived(lines(view.depth))
  const toneOf = (player: PlayerIndex): Tone => players[player]?.tone ?? 'plain'

  interface LabelPlace {
    left: string
    top: string
    /** Over the ship or under it, as the viewer sees it. */
    side: 'above' | 'below'
    /** Where the label is against the ship's middle: centred on it, or starting or ending there. */
    align: 'start' | 'centre' | 'end'
  }

  /**
   * Where the label of a ship (or a squadron) goes, by its middle and the outline of its base: on the
   * side of its base that is away from the nearest edge of the table as the viewer sees it. A ship in the
   * lower half of the screen has its label over its base, one in the upper half under it; a ship within
   * `TABLE_LABEL_ROOM` of the left or right edge has its label run from the ship's middle away from
   * that edge. (No more than that: two ships side by side may still write over each other's names.)
   */
  function labelPlace(middle: Point, base: Point[]): LabelPlace {
    const [x, y] = toSvg(view, middle)
    const lowest = base.reduce((low, point) => (toSvg(view, point)[1] > toSvg(view, low)[1] ? point : low))
    const highest = base.reduce((high, point) => (toSvg(view, point)[1] < toSvg(view, high)[1] ? point : high))
    const side = y > view.depth / 2 ? 'above' : 'below'
    const across = x / view.width
    const align = across < TABLE_LABEL_ROOM ? 'start' : across > 1 - TABLE_LABEL_ROOM ? 'end' : 'centre'
    return {
      left: toPercent(view, middle).left,
      top: toPercent(view, side === 'above' ? highest : lowest).top,
      side,
      align,
    }
  }

  const middleOf = (obstacle: ObstacleShape): Point => obstacle.circle?.[0] ?? centreOf(obstacle.pieces.flat())
  /** A game's ship keeps its `uid`; a ship of the setup message is known by its place in the list. */
  const keyOf = (ship: SetupShip | SceneShip, index: number): number => ('uid' in ship ? ship.uid : index)

  const obstacleNames = $derived(obstacles.map((obstacle) => ({ obstacle, at: toPercent(view, middleOf(obstacle)) })))
  /** The ship or squadron under the pointer (its key): a ship is then named in sight in the `hover` mode. */
  let pointed = $state<number | null>(null)

  const shipNames = $derived(
    ships.map((ship, index) => {
      const key = keyOf(ship, index)
      const named =
        names === 'always' || (key === selected && !quiet.includes(key)) || (names === 'hover' && key === pointed) ||
        (nameAlways?.(ship) ?? false)
      const pose = poseOf(ship)
      return { ship, key, at: labelPlace([pose.x, pose.y], ship.base), named, ...shipLabel(ship) }
    }),
  )

  const squadronNames = $derived(
    squadrons.map((squadron) => {
      const { uid, centre: [x, y], radius } = squadron
      const at = labelPlace([x, y], [[x, y - radius], [x, y + radius]])
      const words = shipLabel({ name: squadron.name, given_name: null, class_title: squadron.title })
      const named = uid === pointed || (uid === selected && !quiet.includes(uid))
      return { squadron, at, named, type: squadronTypeName(squadron, cards), ...words }
    }),
  )

  /** Whose edge is at the top of the screen and whose at the bottom: written in the table's margin. */
  const edges = $derived(
    players.flatMap((player, index) => (player.edge ? [{ index, player, far: index !== view.viewer }] : [])),
  )
  const farEdges = $derived(edges.filter((edge) => edge.far))
  const nearEdges = $derived(edges.filter((edge) => !edge.far))

  // ---- the pointer, in table coordinates ----
  let svg = $state<SVGSVGElement>()

  function pointOf(event: MouseEvent): Point | null {
    // jsdom and a detached SVG have no screen matrix: then there is no position to report.
    return clientToTable(view, svg?.getScreenCTM?.(), event.clientX, event.clientY)
  }

  function moved(event: PointerEvent): void {
    if (!reportsPointer || !onhover || event.pointerType === 'touch') return
    const point = pointOf(event)
    if (point) onhover(point, event)
  }

  function clicked(event: MouseEvent): void {
    if (!reportsPointer || !onpoint) return
    const point = pointOf(event)
    if (point) onpoint(point, event)
  }

  function keyed(event: KeyboardEvent): void {
    // Only the keys pressed on the table itself: a control inside it (a zoom button, a screen's own) has its own keys.
    if (event.target !== event.currentTarget) return
    if (zoomable) {
      // The arrows move the view only where they are not the screen's own (placing a ship in setup).
      const next = viewKey(zoom, event.key, !(takesFocus && onkeydown))
      if (next) {
        event.preventDefault()
        zoom = next
        return
      }
    }
    if (takesFocus) onkeydown?.(event, view)
  }

  /** A click on a ship that the screen takes (`onship`) is not a click on the table under it. */
  function shipClicked(event: MouseEvent, ship: SetupShip | SceneShip, key: number): void {
    if (!onship) return
    event.stopPropagation()
    onship(ship, key, pointOf(event), event)
  }

  function squadronClicked(event: MouseEvent, uid: number): void {
    if (!onsquadron) return
    event.stopPropagation()
    onsquadron(uid, pointOf(event), event)
  }

  /** Whether the ground around a squadron's base is its own to tap: not while a click there sets a spot. */
  const touchAreas = $derived(onsquadron !== undefined && !(reportsPointer && onpoint))

  /** A tap on the area around a squadron: where several lie over each other, it is for the nearest squadron. */
  function areaClicked(event: MouseEvent, uid: number): void {
    const point = pointOf(event)
    const away = ({ centre: [x, y] }: TableSquadron) => (point ? Math.hypot(x - point[0], y - point[1]) : 0)
    const nearest = point ? squadrons.reduce((near, other) => (away(other) < away(near) ? other : near)).uid : uid
    squadronClicked(event, nearest)
  }

  // ---- looking closer (only when `zoomable`) ----
  const sheet = $derived(sheetBox(zoom))
  const zoomedIn = $derived(zoom.scale > TABLE_ZOOM.min)
  /** How a zoom is said: "150%". */
  const zoomPercent = $derived(`${Math.round(zoom.scale * 100)}%`)

  /** The wheel, the drag and the pinch (lib/tableGestures.ts) read and change the view through this. */
  const gestures: GestureState = {
    get enabled() {
      return zoomable
    },
    get zoom() {
      return zoom
    },
    set zoom(next: Zoom) {
      zoom = next
    },
    get wheelNeedsModifier() {
      return wheel === 'modifier'
    },
  }

  const gesturesOn = tableGestures(gestures)

  /** Bring a spot of the table into the middle of the view, at least `TABLE_ZOOM.find` times closer than the whole table. */
  export function showSpot(point: Point): void {
    const [x, y] = toSvg(view, point)
    zoom = centredOn(Math.max(zoom.scale, TABLE_ZOOM.find), x / view.width, y / view.depth, TABLE_ZOOM)
  }

  /**
   * How near a click must be to a spot of the table to mean it, in millimetres: `mousePx` pixels for a mouse, and half
   * the least touch area for a finger (or where the browser does not tell what clicked).
   */
  export function clickReach(event: MouseEvent, mousePx: number): number {
    const mouse = 'pointerType' in event && event.pointerType === 'mouse'
    return (mouse ? mousePx : TOUCH_TARGET_PX / 2) * (mmPerPixel(svg?.getScreenCTM?.()) ?? 0)
  }

  // A table of another size (another game) starts from the whole table again; news of the same
  // table (every message brings a new `area` of the same size) leaves the view where it is.
  const tableSize = $derived(`${view.width} × ${view.depth}`)
  let sizeShown: string | null = null
  $effect(() => {
    const size = tableSize
    if (sizeShown !== null && sizeShown !== size) zoom = clampZoom(WHOLE_TABLE, TABLE_ZOOM)
    sizeShown = size
  })
</script>

<div class={['play-area-box', { 'with-edges': edges.length > 0 }]} style:--table-width={view.width} style:--table-depth={view.depth}>
{#snippet edgeRow(row: typeof edges, where: 'far' | 'near')}
  {#if edges.length}
    <p class={['edges', where]}>
      {#each row as { index, player } (index)}
        <span class="edge" data-edge={index}><SideMark player={index} tone={player.tone} />{player.edge}</span>
      {/each}
    </p>
  {/if}
{/snippet}
{@render edgeRow(farEdges, 'far')}
<!-- svelte-ignore a11y_no_noninteractive_tabindex, a11y_no_static_element_interactions (a control with keys of its own when `application`: in the tab order when `focusable`, keys only while it has focus; otherwise a plain group that takes neither focus nor keys) -->
<div
  {@attach gesturesOn}
  class={[
    'play-area',
    { pointer: reportsPointer, zoomable, 'zoomed-in': zoomedIn, 'can-pick': onship, 'can-pick-squadron': onsquadron },
  ]}
  role={isApplication ? 'application' : 'group'}
  aria-label={label}
  aria-describedby={describedby}
  tabindex={takesFocus ? 0 : undefined}
  style:--table-width={view.width}
  style:--table-depth={view.depth}
  onpointermove={moved}
  onclick={clicked}
  onkeydown={keyed}
>
 <div class="sheet" data-sheet style:width={sheet.width} style:height={sheet.height} style:left={sheet.left} style:top={sheet.top}>
  <svg bind:this={svg} class="table" viewBox="0 0 {view.width} {view.depth}" aria-hidden="true" focusable="false">
    <g data-table transform={svgTransform(view)} style:--table-upright={uprightTransform(view)}>
      <g class="grid">
        {#each columns as line (line.index)}
          <line class={{ foot: line.foot }} x1={line.at} y1="0" x2={line.at} y2={view.depth} />
        {/each}
        {#each rows as line (line.index)}
          <line class={{ foot: line.foot }} x1="0" y1={line.at} x2={view.width} y2={line.at} />
        {/each}
      </g>

      {#each zones as zone, player (player)}
        {#if player === highlightZone}
          <polygon class="zone-lit" data-zone-highlight={player} points={pointsOf(zone)} />
        {/if}
        <polygon class="zone" data-zone={player} points={pointsOf(zone)} />
      {/each}

      {#each obstacles as obstacle (obstacle.name)}
        <g class="obstacle kind-{obstacle.kind}" data-obstacle={obstacle.name}>
          {#each obstacle.pieces as piece, i (i)}<polygon points={pointsOf(piece)} />{/each}
          {#if obstacle.circle}
            <circle cx={obstacle.circle[0][0]} cy={obstacle.circle[0][1]} r={obstacle.circle[1]} />
          {/if}
        </g>
      {/each}

      {#if touchAreas}
        {#each squadrons as { uid, centre } (uid)}
          <!-- A line without length: its round ends make a disc as wide as a finger needs, a length of the screen at
               every zoom. (The line of a dot-sized circle takes taps only along its outer edge.) Under the ships, which
               so keep their own taps. -->
          <!-- svelte-ignore a11y_click_events_have_key_events (a pointer's shortcut, as for the ships) -->
          <path class="touch" data-touch={uid} role="presentation" d="M{centre[0]} {centre[1]}h0"
            stroke-width={TOUCH_TARGET_PX} stroke-linecap="round" onclick={(event) => areaClicked(event, uid)} />
        {/each}
      {/if}

      {#each ships as ship, i (keyOf(ship, i))}
        <!-- svelte-ignore a11y_click_events_have_key_events (a pointer's shortcut: the SVG is hidden from assistive technology, and the screen that passes `onship` offers the same choice as real controls) -->
        <g
          data-ship={ship.card_id}
          role="presentation"
          onpointerenter={() => (pointed = keyOf(ship, i))}
          onpointerleave={() => (pointed = null)}
          onclick={(event) => shipClicked(event, ship, keyOf(ship, i))}
        >
          <ShipToken
            art={ship.art}
            pose={poseOf(ship)}
            base={ship.base}
            zones={'zones' in ship ? ship.zones : []}
            tone={toneOf(ship.owner)}
          />
          {#if keyOf(ship, i) === selected}
            <polygon class="selected" data-selected points={pointsOf(ship.base)} />
          {/if}
        </g>
      {/each}

      {#each squadrons as { uid, owner, type, centre, radius, hull, max_hull, activated } (uid)}
        <!-- A pointer's shortcut: the screen that passes `onsquadron` offers the same choice as real controls. -->
        <!-- svelte-ignore a11y_click_events_have_key_events -->
        <g
          data-squadron={uid}
          role="presentation"
          onpointerenter={() => (pointed = uid)}
          onpointerleave={() => (pointed = null)}
          onclick={(event) => squadronClicked(event, uid)}
        >
          <SquadronToken {type} {centre} {radius} tone={toneOf(owner)} {hull} maxHull={max_hull} {activated} />
          {#if uid === selected}
            <circle class="selected" data-selected cx={centre[0]} cy={centre[1]} r={radius} />
          {/if}
        </g>
      {/each}

      {@render overlays?.(view)}
    </g>
  </svg>

  <div class="over">
    {#each obstacleNames as { obstacle, at } (obstacle.name)}
      <span class="chip obstacle-name" data-obstacle-label={obstacle.name} style:left={at.left} style:top={at.top}>
        {titled(obstacle.kind)}
      </span>
    {/each}

    {#each shipNames as { ship, key, at, named, name, number } (key)}
      <span
        class={['chip', 'ship-name', at.side, `align-${at.align}`, { named, 'on-rim': !named && squadrons.length > 0 }]}
        data-ship-label={ship.card_id}
        data-label-side={at.side}
        data-label-align={at.align}
        style:left={at.left}
        style:top={at.top}
      >
        <SideMark player={ship.owner} tone={toneOf(ship.owner)} />
        {#if players[ship.owner]}<span class="visually-hidden">{players[ship.owner].name}:</span>{/if}
        <!-- Out of sight is not out of the page: a screen reader still reads every ship's name. -->
        <span class={['name', { 'visually-hidden': !named }]}>{name}</span>
        {#if number}<span class={['number', { 'visually-hidden': !named }]} data-ship-number>{' '}{number}</span>{/if}
      </span>
    {/each}

    {#each squadronNames as { squadron, at, named, name, number, type } (squadron.uid)}
      <span
        class={['chip', 'ship-name', 'squadron-name', at.side, `align-${at.align}`, { named, 'on-rim': !named }]}
        data-squadron-label={squadron.uid}
        style:left={at.left}
        style:top={at.top}
      >
        <SideMark player={squadron.owner} tone={toneOf(squadron.owner)} />
        {#if players[squadron.owner]}<span class="visually-hidden">{players[squadron.owner].name}:</span>{/if}
        <span class={['name', { 'visually-hidden': !named }]}>{name}</span>
        {#if number}<span class={['number', { 'visually-hidden': !named }]} data-ship-number>{' '}{number}</span>{/if}
        {#if type}<span class={['type', { 'visually-hidden': !named }]} data-type>{' '}({type})</span>{/if}
        {#if squadron.hull !== undefined}
          <span class="visually-hidden"
            >, hull {squadron.hull} of {squadron.max_hull}{squadron.activated ? ', activated' : ''}</span
          >
        {/if}
      </span>
    {/each}

    {@render over?.(view)}
  </div>
 </div>

  {#if zoomable && zoomButtons}
    <!-- A press on these buttons is not a click, a drag or a key press on the table under them. -->
    <!-- svelte-ignore a11y_no_static_element_interactions, a11y_click_events_have_key_events (it only keeps its own buttons' events from the table) -->
    <div
      class="zoom"
      onclick={(event) => event.stopPropagation()}
      onpointerdown={(event) => event.stopPropagation()}
      onkeydown={(event) => event.stopPropagation()}
    >
      <ZoomButtons bind:zoom />
    </div>
  {/if}
  {#if zoomable}<span class="visually-hidden" role="status" data-zoom={zoom.scale}>Zoom {zoomPercent}</span>{/if}
</div>
{@render edgeRow(nearEdges, 'near')}
</div>

<style>
  /* The table with the names of its edges above and below it. */
  .play-area-box {
    --edge-room: 0rem;
    display: grid;
    gap: var(--space-1);
    /* As wide as there is room, but never taller than the height it is given: the table keeps its shape. */
    width: min(
      100%,
      calc((var(--play-area-max-height, 100vh) - var(--edge-room)) * var(--table-width) / var(--table-depth))
    );
  }

  .with-edges {
    --edge-room: var(--table-edge-room);
  }

  .edges {
    display: flex;
    flex-wrap: wrap;
    gap: var(--space-3);
    min-height: var(--table-edge-height);
    color: var(--color-text-muted);
    font-family: var(--font-display);
    font-size: var(--text-xs);
    line-height: var(--table-edge-height);
  }

  .edge {
    display: inline-flex;
    align-items: center;
    gap: var(--space-1);
    white-space: nowrap;
  }

  .play-area {
    position: relative;
    width: 100%;
    aspect-ratio: var(--table-width) / var(--table-depth);
    background: var(--color-table);
    outline: var(--border-width) solid var(--color-line);
  }

  .play-area:focus-visible {
    outline: var(--focus-ring-width) solid var(--focus-ring-color);
    outline-offset: var(--focus-ring-offset);
  }

  .pointer {
    cursor: crosshair;
    /* A tap sets a spot; a finger that slides still scrolls the page. */
    touch-action: manipulation;
  }

  /* The table itself: the size of the play area, or `scale` times it when the player looks closer. */
  .sheet {
    position: absolute;
    inset: 0;
  }

  .zoomable {
    overflow: hidden;
    /* A drag moves the view: it must not select the names on the table on its way. */
    user-select: none;
    /* A finger still scrolls the page up and down over the whole table; zoomed in, it moves the view. */
    touch-action: pan-y;
  }

  .zoomable.zoomed-in {
    cursor: grab;
    touch-action: none;
  }

  .can-pick [data-ship],
  .can-pick-squadron [data-squadron],
  .touch {
    cursor: pointer;
  }

  /* The area alone: a ship or squadron under these rules would be hit on its lines only, not on its body. */
  .touch {
    fill: none;
    stroke: transparent;
    pointer-events: stroke;
    vector-effect: non-scaling-stroke;
  }

  .selected {
    fill: none;
    stroke: var(--color-table-select);
    stroke-width: var(--table-line-width-strong);
    stroke-linejoin: round;
    vector-effect: non-scaling-stroke;
    pointer-events: none;
  }

  .zoom {
    position: absolute;
    top: var(--space-2);
    right: var(--space-2);
  }

  .table {
    position: absolute;
    inset: 0;
    display: block;
    width: 100%;
    height: 100%;
  }

  .grid line {
    stroke: var(--color-grid);
    stroke-width: var(--table-line-width-thin);
    vector-effect: non-scaling-stroke;
  }

  .grid .foot {
    stroke: var(--color-grid-strong);
  }

  .zone {
    fill: none;
    stroke: var(--color-line-strong);
    stroke-width: var(--table-line-width);
    stroke-dasharray: var(--table-dash);
    vector-effect: non-scaling-stroke;
  }

  .zone-lit {
    fill: var(--color-accent);
    fill-opacity: var(--table-zone-opacity);
    stroke: var(--color-accent);
    stroke-width: var(--table-line-width);
    vector-effect: non-scaling-stroke;
  }

  /* The lit zone's own edge is solid: its dashed line would only blur it. */
  .zone-lit + .zone {
    stroke: none;
  }

  .obstacle {
    fill: var(--color-obstacle);
    stroke: var(--color-obstacle-line);
    stroke-width: var(--table-line-width);
    stroke-linejoin: round;
    vector-effect: non-scaling-stroke;
  }

  .obstacle * {
    vector-effect: non-scaling-stroke;
  }

  /* Debris is loose wreckage: an open, dashed outline, as on the mockup. */
  .kind-debris {
    fill-opacity: var(--table-base-opacity);
    stroke-dasharray: var(--table-dash-wide);
  }

  /* ---- words over the table ---- */
  .over {
    position: absolute;
    inset: 0;
    pointer-events: none;
  }

  .chip {
    position: absolute;
    display: inline-flex;
    align-items: center;
    gap: var(--space-1);
    padding: 0 var(--space-1);
    background: color-mix(in srgb, var(--color-ground) calc(var(--table-chip-opacity) * 100%), transparent);
    color: var(--color-text-muted);
    font-family: var(--font-display);
    font-size: var(--text-xs);
    line-height: var(--leading-body);
    white-space: nowrap;
  }

  /* Straight on the table or on the obstacle itself (theme.test.ts checks both), so the shape stays in sight. */
  .obstacle-name {
    padding: 0;
    background: none;
    transform: translate(-50%, -50%);
  }

  /* Under the ship or over it, and centred on its middle or running from there away from a near edge. */
  .ship-name {
    --shift-x: -50%;
    --shift-y: 0%;
    max-width: var(--table-label-width);
    margin-top: var(--space-1);
    transform: translate(var(--shift-x), var(--shift-y));
    color: var(--color-text);
  }

  .ship-name.above {
    --shift-y: -100%;
    margin-top: calc(-1 * var(--space-1));
  }

  .ship-name.align-start {
    --shift-x: 0%;
  }

  .ship-name.align-end {
    --shift-x: -100%;
  }

  /* An owner's mark alone, among squadrons, lies on the edge of its base: beside it, it would cover the next one. */
  .ship-name.on-rim {
    --shift-x: -50%;
    --shift-y: -50%;
    margin-top: 0;
    padding: 0;
    background: none;
  }

  /* On a phone a squadron's base is hardly wider than a ship's mark: its own is smaller, so the drawing shows. */
  .squadron-name.on-rim {
    --side-mark-size: var(--squadron-mark-size);
  }

  .name:not(:global(.visually-hidden)) {
    overflow: hidden;
    text-overflow: ellipsis;
  }

  /* The number is never cut short: it is what tells two ships of one card apart; nor is a squadron's type. */
  [data-ship-number],
  .type:not(:global(.visually-hidden)) {
    flex: none;
  }

  .ship-name.named {
    z-index: 1;
  }
</style>
