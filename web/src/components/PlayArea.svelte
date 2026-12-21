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
  zoomed in, dragging moves the view. The table is drawn on a "sheet" laid out `scale` times the
  size of the play area and shifted (lib/zoom.ts); the SVG and the HTML over it are both the
  sheet, so `toPercent` and the browser's own pointer conversion hold at every zoom. A parent can
  call `showSpot(point)` (through `bind:this`) to bring a spot of the table into the middle.

  `onship` makes the ships clickable (a pointer's shortcut: a screen offers the same choice as real
  controls elsewhere); a click on a ship is then the ship's and is not reported by `onpoint` too.
  `selected` (a game ship's `uid`, or a setup ship's place in the list) is outlined and named.
-->
<script lang="ts">
  import type { Snippet } from 'svelte'

  import { INCHES_PER_FOOT, MM_PER_INCH, TABLE_GRID, TABLE_KEYS, TABLE_LABEL_ROOM, TABLE_ZOOM } from '../config'
  import { titled } from '../lib/format'
  import {
    type AreaSize,
    type TablePlayer,
    type TableView,
    type Tone,
    centreOf,
    clientToTable,
    gridLines,
    pointsOf,
    poseOf,
    svgTransform,
    tableView,
    toPercent,
    toSvg,
  } from '../lib/table'
  import type { ObstacleShape, PlayerIndex, Point, Polygon, SceneShip, SetupShip } from '../lib/types'
  import { type Zoom, WHOLE_TABLE, centredOn, clampZoom, panBy, sheetBox, zoomAt } from '../lib/zoom'
  import ShipToken from './ShipToken.svelte'
  import SideMark from './SideMark.svelte'
  import ZoomButtons from './ZoomButtons.svelte'

  interface Props {
    /** The play area's size: the setup message's or the game scene's `play_area`. */
    area: AreaSize
    /** The player who looks at the table: their edge is at the bottom. Null for no seat (as player 0). */
    viewer?: PlayerIndex | null
    obstacles?: ObstacleShape[]
    /** Ships of the setup message or of the game scene, as sent. */
    ships?: (SetupShip | SceneShip)[]
    /** Each player's deployment zone (setup message), drawn as a dashed line. */
    zones?: Polygon[]
    /** The player whose zone is lit: where a ship may be placed now. */
    highlightZone?: PlayerIndex | null
    players?: TablePlayer[]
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
    /** The chosen ship (a game ship's `uid`; a setup ship's place in `ships`): outlined and named. */
    selected?: number | null
    /** A click or tap on a ship: the ship's alone, not also the table's (`onpoint`). */
    onship?: (ship: SetupShip | SceneShip, key: number) => void
  }

  let {
    area,
    viewer = null,
    obstacles = [],
    ships = [],
    zones = [],
    highlightZone = null,
    players = [],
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
    selected = null,
    onship,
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
   * Where a ship's label goes: on the side of its base that is away from the nearest edge of the
   * table as the viewer sees it. A ship in the lower half of the screen has its label over its
   * base, one in the upper half under it; a ship within `TABLE_LABEL_ROOM` of the left or right
   * edge has its label run from the ship's middle away from that edge. (No more than that: two
   * ships side by side may still write over each other's names.)
   */
  function labelPlace(ship: SetupShip | SceneShip): LabelPlace {
    const pose = poseOf(ship)
    const [x, y] = toSvg(view, [pose.x, pose.y])
    const lowest = ship.base.reduce((low, point) => (toSvg(view, point)[1] > toSvg(view, low)[1] ? point : low))
    const highest = ship.base.reduce((high, point) => (toSvg(view, point)[1] < toSvg(view, high)[1] ? point : high))
    const side = y > view.depth / 2 ? 'above' : 'below'
    const across = x / view.width
    const align = across < TABLE_LABEL_ROOM ? 'start' : across > 1 - TABLE_LABEL_ROOM ? 'end' : 'centre'
    return {
      left: toPercent(view, [pose.x, pose.y]).left,
      top: toPercent(view, side === 'above' ? highest : lowest).top,
      side,
      align,
    }
  }

  const middleOf = (obstacle: ObstacleShape): Point => obstacle.circle?.[0] ?? centreOf(obstacle.pieces.flat())
  /** A game's ship keeps its `uid`; a ship of the setup message is known by its place in the list. */
  const keyOf = (ship: SetupShip | SceneShip, index: number): number => ('uid' in ship ? ship.uid : index)

  const obstacleNames = $derived(obstacles.map((obstacle) => ({ obstacle, at: toPercent(view, middleOf(obstacle)) })))
  /** The ship under the pointer (its key): named in sight in the `hover` mode. */
  let pointed = $state<number | null>(null)

  const shipNames = $derived(
    ships.map((ship, index) => {
      const key = keyOf(ship, index)
      const named =
        names === 'always' || key === selected || (names === 'hover' && key === pointed) || (nameAlways?.(ship) ?? false)
      return { ship, key, at: labelPlace(ship), named }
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
    if (zoomable && viewKey(event)) return
    if (takesFocus) onkeydown?.(event, view)
  }

  /** A click on a ship that the screen takes (`onship`) is not a click on the table under it. */
  function shipClicked(event: MouseEvent, ship: SetupShip | SceneShip, key: number): void {
    if (!onship) return
    event.stopPropagation()
    onship(ship, key)
  }

  // ---- looking closer (only when `zoomable`) ----
  let frame = $state<HTMLElement>()
  const sheet = $derived(sheetBox(zoom))
  const zoomedIn = $derived(zoom.scale > TABLE_ZOOM.min)
  /** How a zoom is said: "150%". */
  const zoomPercent = $derived(`${Math.round(zoom.scale * 100)}%`)

  /** A pointer's place in the play area's box, as fractions of it; its middle when the box is not laid out. */
  function inFrame(clientX: number, clientY: number): { fx: number; fy: number } {
    const box = frame?.getBoundingClientRect()
    if (!box || !box.width || !box.height) return { fx: 0.5, fy: 0.5 }
    return { fx: (clientX - box.left) / box.width, fy: (clientY - box.top) / box.height }
  }

  const MIDDLE = { fx: 0.5, fy: 0.5 }
  function zoomBy(factor: number, about = MIDDLE): void {
    zoom = zoomAt(zoom, factor, about.fx, about.fy, TABLE_ZOOM)
  }
  function pan(dx: number, dy: number): void {
    zoom = panBy(zoom, dx, dy, TABLE_ZOOM)
  }

  /** Bring a spot of the table into the middle of the view, at least `TABLE_ZOOM.find` times closer than the whole table. */
  export function showSpot(point: Point): void {
    const [x, y] = toSvg(view, point)
    zoom = centredOn(Math.max(zoom.scale, TABLE_ZOOM.find), x / view.width, y / view.depth, TABLE_ZOOM)
  }

  function wheeled(event: WheelEvent): void {
    if (!zoomable || event.deltaY === 0) return
    event.preventDefault() // the wheel over the table zooms the table, not the page
    zoomBy(event.deltaY < 0 ? TABLE_ZOOM.wheel : 1 / TABLE_ZOOM.wheel, inFrame(event.clientX, event.clientY))
  }

  /** The table's own keys while it has focus. True when the key was one of them. */
  function viewKey(event: KeyboardEvent): boolean {
    const keys = TABLE_KEYS
    const has = (list: readonly string[]) => list.includes(event.key)
    if (has(keys.zoomIn)) zoomBy(TABLE_ZOOM.step)
    else if (has(keys.zoomOut)) zoomBy(1 / TABLE_ZOOM.step)
    else if (has(keys.reset)) zoom = WHOLE_TABLE
    // The arrows move the view only where they are not the screen's own (placing a ship in setup).
    else if ((takesFocus && onkeydown) || !zoomedIn) return false
    else if (event.key === keys.left) pan(-TABLE_ZOOM.pan, 0)
    else if (event.key === keys.right) pan(TABLE_ZOOM.pan, 0)
    else if (event.key === keys.up) pan(0, -TABLE_ZOOM.pan)
    else if (event.key === keys.down) pan(0, TABLE_ZOOM.pan)
    else return false
    event.preventDefault()
    return true
  }

  /**
   * Pointers that are down on the table: where each went down and where it was last. One, moved
   * `dragPx` from where it went down while zoomed in, drags the view; two (fingers) pinch: the
   * zoom follows the distance between them, about their middle.
   */
  const down = new Map<number, { from: Point; last: Point }>()
  let dragging = false
  let suppressClick = false

  function span(): { size: number; x: number; y: number } | null {
    const [a, b] = [...down.values()].map((pointer) => pointer.last)
    return a && b ? { size: Math.hypot(a[0] - b[0], a[1] - b[1]), x: (a[0] + b[0]) / 2, y: (a[1] + b[1]) / 2 } : null
  }

  function pressed(event: PointerEvent): void {
    if (!zoomable) return
    const at: Point = [event.clientX, event.clientY]
    down.set(event.pointerId, { from: at, last: at })
    dragging = false
    suppressClick = false
  }

  function dragged(event: PointerEvent): void {
    const pointer = down.get(event.pointerId)
    if (!zoomable || !pointer) return
    const at: Point = [event.clientX, event.clientY]
    if (down.size === 1) {
      const box = frame?.getBoundingClientRect()
      if (!zoomedIn || !box?.width || !box.height) return
      dragging ||= Math.hypot(at[0] - pointer.from[0], at[1] - pointer.from[1]) >= TABLE_ZOOM.dragPx
      if (!dragging) return
      suppressClick = true
      pan(-(at[0] - pointer.last[0]) / box.width, -(at[1] - pointer.last[1]) / box.height)
      pointer.last = at
      return
    }
    const before = span()
    pointer.last = at
    const after = span()
    if (before && after && before.size > 0) {
      suppressClick = true
      zoomBy(after.size / before.size, inFrame(after.x, after.y))
    }
  }

  function released(event: PointerEvent): void {
    down.delete(event.pointerId)
    dragging = false
  }

  /** The click that ends a drag or a pinch is not a click on the table or on a ship. */
  function swallowClick(event: MouseEvent): void {
    if (!suppressClick) return
    suppressClick = false
    event.stopPropagation()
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
  bind:this={frame}
  class={['play-area', { pointer: reportsPointer, zoomable, 'zoomed-in': zoomedIn, 'can-pick': onship }]}
  role={isApplication ? 'application' : 'group'}
  aria-label={label}
  aria-describedby={describedby}
  tabindex={takesFocus ? 0 : undefined}
  style:--table-width={view.width}
  style:--table-depth={view.depth}
  onpointermove={(event) => (dragged(event), moved(event))}
  onpointerdown={pressed}
  onpointerup={released}
  onpointercancel={released}
  onpointerleave={released}
  onclickcapture={swallowClick}
  onclick={clicked}
  onkeydown={keyed}
  onwheel={wheeled}
>
 <div class="sheet" data-sheet style:width={sheet.width} style:height={sheet.height} style:left={sheet.left} style:top={sheet.top}>
  <svg bind:this={svg} class="table" viewBox="0 0 {view.width} {view.depth}" aria-hidden="true" focusable="false">
    <g data-table transform={svgTransform(view)}>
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
            cardId={ship.card_id}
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

      {@render overlays?.(view)}
    </g>
  </svg>

  <div class="over">
    {#each obstacleNames as { obstacle, at } (obstacle.name)}
      <span class="chip obstacle-name" data-obstacle-label={obstacle.name} style:left={at.left} style:top={at.top}>
        {titled(obstacle.kind)}
      </span>
    {/each}

    {#each shipNames as { ship, key, at, named } (key)}
      <span
        class={['chip', 'ship-name', at.side, `align-${at.align}`, { named }]}
        data-ship-label={ship.card_id}
        data-label-side={at.side}
        data-label-align={at.align}
        style:left={at.left}
        style:top={at.top}
      >
        <SideMark player={ship.owner} tone={toneOf(ship.owner)} />
        {#if players[ship.owner]}<span class="visually-hidden">{players[ship.owner].name}:</span>{/if}
        <!-- Out of sight is not out of the page: a screen reader still reads every ship's name. -->
        <span class={['name', { 'visually-hidden': !named }]}>{ship.name}</span>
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
    /* A finger still scrolls the page up and down over the whole table; zoomed in, it moves the view. */
    touch-action: pan-y;
  }

  .zoomable.zoomed-in {
    cursor: grab;
    touch-action: none;
  }

  .can-pick [data-ship] {
    cursor: pointer;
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

  .name:not(:global(.visually-hidden)) {
    overflow: hidden;
    text-overflow: ellipsis;
  }

  .ship-name.named {
    z-index: 1;
  }
</style>
