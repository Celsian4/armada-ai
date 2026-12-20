<!--
  The table, drawn to scale. The SVG's viewBox is the play area in the server's own millimetres;
  everything on the table (grid, deployment zones, obstacles, ships, and a screen's `overlays`) is
  drawn in the server's coordinates inside one `<g>` whose transform is the view (lib/table.ts: the
  viewer's own edge is at the bottom of the screen). Nothing is ever converted by hand.

  It takes the setup message and the game scene as they are: `area` is either one's `play_area`,
  `ships` either one's ships, `obstacles` are the same in both. Hull zone lines are drawn for ships
  that carry `zones` (the game scene's). `zones` (deployment zones) are only in the setup message.

  Words and numbers are HTML laid over the SVG, placed with `toPercent` from the same geometry:
  the mark of each ship's owner (with the ship's name: read out always, in sight while the pointer
  is on the ship or when the ship has no drawing), obstacle kinds, whose edge is whose, and a
  screen's `over`.

  `interactive` makes the table a focusable control: it then reports the pointer in table
  coordinates (`onhover`, `onpoint` for a click or tap) and hands its key presses to `onkeydown`
  (only while it has focus: there is no handler on the page).

  Size: as wide as its container, but no taller than `--play-area-max-height` (set it on a parent).
-->
<script lang="ts">
  import type { Snippet } from 'svelte'

  import { INCHES_PER_FOOT, MM_PER_INCH, TABLE_GRID } from '../config'
  import { artFor } from '../lib/art'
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
  import ShipToken from './ShipToken.svelte'
  import SideMark from './SideMark.svelte'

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
    interactive?: boolean
    /** The pointer moved over the table (not for a finger: a touch that slides scrolls the page). */
    onhover?: (point: Point, event: PointerEvent) => void
    /** A click or tap on the table. */
    onpoint?: (point: Point, event: MouseEvent) => void
    onkeydown?: (event: KeyboardEvent, view: TableView) => void
    /** SVG drawn over the ships in table coordinates (ghosts, arcs, range bands). */
    overlays?: Snippet<[TableView]>
    /** HTML over the table; place it with `toPercent(view, point)`. */
    over?: Snippet<[TableView]>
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
    onhover,
    onpoint,
    onkeydown,
    overlays,
    over,
  }: Props = $props()

  const view = $derived(tableView(area, viewer))
  const gridStep = (MM_PER_INCH * INCHES_PER_FOOT) / TABLE_GRID.linesPerFoot
  /** Every so-many-th line is a whole foot from the table's corner: drawn heavier. */
  const lines = (length: number) =>
    gridLines(length, gridStep).map((line) => ({ ...line, foot: line.index % TABLE_GRID.linesPerFoot === 0 }))
  const columns = $derived(lines(view.width))
  const rows = $derived(lines(view.depth))
  const toneOf = (player: PlayerIndex): Tone => players[player]?.tone ?? 'plain'

  /** A ship's label hangs under its base as the viewer sees it, centred on the ship. */
  function under(ship: SetupShip | SceneShip): { left: string; top: string } {
    const pose = poseOf(ship)
    const lowest = ship.base.reduce((low, point) => (toSvg(view, point)[1] > toSvg(view, low)[1] ? point : low))
    return { left: toPercent(view, [pose.x, pose.y]).left, top: toPercent(view, lowest).top }
  }

  const middleOf = (obstacle: ObstacleShape): Point => obstacle.circle?.[0] ?? centreOf(obstacle.pieces.flat())
  /** A game's ship keeps its `uid`; a ship of the setup message is known by its place in the list. */
  const keyOf = (ship: SetupShip | SceneShip, index: number): number => ('uid' in ship ? ship.uid : index)

  const obstacleNames = $derived(obstacles.map((obstacle) => ({ obstacle, at: toPercent(view, middleOf(obstacle)) })))
  const shipNames = $derived(ships.map((ship, index) => ({ ship, key: keyOf(ship, index), at: under(ship) })))

  /**
   * The ship under the pointer (its key), whose name is then written out. Ships stand close in a
   * deployment zone, so on the table a ship is known by its drawing and its owner's mark; its name
   * is always there for a screen reader, and in sight for a ship nobody has drawn yet.
   */
  let pointed = $state<number | null>(null)

  // ---- the pointer, in table coordinates ----
  let svg = $state<SVGSVGElement>()

  function pointOf(event: MouseEvent): Point | null {
    // jsdom and a detached SVG have no screen matrix: then there is no position to report.
    return clientToTable(view, svg?.getScreenCTM?.(), event.clientX, event.clientY)
  }

  function moved(event: PointerEvent): void {
    if (!interactive || !onhover || event.pointerType === 'touch') return
    const point = pointOf(event)
    if (point) onhover(point, event)
  }

  function clicked(event: MouseEvent): void {
    if (!interactive || !onpoint) return
    const point = pointOf(event)
    if (point) onpoint(point, event)
  }

  function keyed(event: KeyboardEvent): void {
    if (interactive) onkeydown?.(event, view)
  }
</script>

<!-- svelte-ignore a11y_no_noninteractive_tabindex, a11y_no_static_element_interactions (a control with keys of its own while `interactive`: role "application", in the tab order, keys only while it has focus; otherwise a plain group that takes neither focus nor keys) -->
<div
  class={['play-area', { interactive }]}
  role={interactive ? 'application' : 'group'}
  aria-label={label}
  aria-describedby={describedby}
  tabindex={interactive ? 0 : undefined}
  style:--table-width={view.width}
  style:--table-depth={view.depth}
  onpointermove={moved}
  onclick={clicked}
  onkeydown={keyed}
>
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
        <g
          data-ship={ship.card_id}
          role="presentation"
          onpointerenter={() => (pointed = keyOf(ship, i))}
          onpointerleave={() => (pointed = null)}
        >
          <ShipToken
            cardId={ship.card_id}
            pose={poseOf(ship)}
            base={ship.base}
            zones={'zones' in ship ? ship.zones : []}
            tone={toneOf(ship.owner)}
          />
        </g>
      {/each}

      {@render overlays?.(view)}
    </g>
  </svg>

  <div class="over">
    {#each players as player, index (index)}
      {#if player.edge}
        <span class={['chip', 'edge', { far: index !== view.viewer }]}>
          <SideMark player={index} tone={player.tone} />{player.edge}
        </span>
      {/if}
    {/each}

    {#each obstacleNames as { obstacle, at } (obstacle.name)}
      <span class="chip obstacle-name" data-obstacle-label={obstacle.name} style:left={at.left} style:top={at.top}>
        {titled(obstacle.kind)}
      </span>
    {/each}

    {#each shipNames as { ship, key, at } (key)}
      <span
        class={['chip', 'ship-name', { named: key === pointed || !artFor({ id: ship.card_id }) }]}
        data-ship-label={ship.card_id}
        style:left={at.left}
        style:top={at.top}
      >
        <SideMark player={ship.owner} tone={toneOf(ship.owner)} />
        {#if players[ship.owner]}<span class="visually-hidden">{players[ship.owner].name}:</span>{/if}
        <span class="name">{ship.name}</span>
      </span>
    {/each}

    {@render over?.(view)}
  </div>
</div>

<style>
  .play-area {
    position: relative;
    /* As wide as there is room, but never taller than the height it is given: the table keeps its shape. */
    width: min(100%, calc(var(--play-area-max-height, 100vh) * var(--table-width) / var(--table-depth)));
    aspect-ratio: var(--table-width) / var(--table-depth);
    background: var(--color-table);
    outline: var(--border-width) solid var(--color-line);
  }

  .play-area:focus-visible {
    outline: var(--focus-ring-width) solid var(--focus-ring-color);
    outline-offset: var(--focus-ring-offset);
  }

  .interactive {
    cursor: crosshair;
    /* A tap sets a spot; a finger that slides still scrolls the page. */
    touch-action: manipulation;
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
    overflow: hidden;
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

  .edge {
    left: var(--space-2);
    bottom: var(--space-2);
  }

  .edge.far {
    top: var(--space-2);
    bottom: auto;
  }

  /* Straight on the table or on the obstacle itself (theme.test.ts checks both), so the shape stays in sight. */
  .obstacle-name {
    padding: 0;
    background: none;
    transform: translate(-50%, -50%);
  }

  .ship-name {
    max-width: var(--table-label-width);
    margin-top: var(--space-1);
    transform: translateX(-50%);
    color: var(--color-text);
  }

  .name {
    overflow: hidden;
    text-overflow: ellipsis;
  }

  /* Out of sight, not out of the page: a screen reader still reads every ship's name. */
  .ship-name:not(.named) .name {
    position: absolute;
    width: 1px;
    height: 1px;
    clip-path: inset(50%);
  }

  .ship-name.named {
    z-index: 1;
  }
</style>
