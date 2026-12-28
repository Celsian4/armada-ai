<!--
  The spot being set for a squadron, on the table (inside PlayArea's `overlays`, in table coordinates): how far a move
  may go as a circle, the server's suggested spots as faint dots, and the squadron's ghost where it is now. Once the
  server has answered about that spot, a line runs to each squadron it would be engaged with there, and what it could
  reach from there is outlined; where it may not go the ghost is red, dotted and hollow. SquadronMove says it in words.

  The ghost can be dragged with a mouse or a finger. It is taken by the disc around it, as wide as a finger needs, and
  moves as far as the pointer does. A press on it is not one on the table under it (the zoomed table would move); a
  click beside its base without a drag is the table's, so that a spot close by can be clicked.
-->
<svelte:options namespace="svg" />

<script lang="ts">
  import { TABLE_ZOOM, TOUCH_TARGET_PX } from '../config'
  import type { SpotTool } from '../lib/spotTool.svelte'
  import { type TableView, apart, clientToTable } from '../lib/table'
  import type { Point, Scene } from '../lib/types'
  import SquadronToken from './SquadronToken.svelte'
  import TargetOutline from './TargetOutline.svelte'

  interface Props {
    tool: SpotTool
    scene: Pick<Scene, 'ships' | 'squadrons'>
    table: TableView
  }

  let { tool, scene, table }: Props = $props()

  const verdict = $derived(tool.verdict)
  const refused = $derived(verdict !== null && !verdict.legal)
  const engaged = $derived(scene.squadrons.filter((one) => verdict?.engages.includes(one.uid)))
  const reached = $derived([
    ...scene.squadrons.map((squadron) => ({ squadron, uid: squadron.uid })),
    ...scene.ships.map((ship) => ({ ship, uid: ship.uid })),
  ].filter(({ uid }) => verdict?.attacks.includes(uid)))

  /** The ghost's own events: straight on the element, so that they come before the table's gestures. */
  function draggable(node: SVGGElement): () => void {
    let held: { id: number; from: Point; ghost: Point; dragging: boolean } | null = null
    let dragged = false
    const client = (event: MouseEvent): Point => [event.clientX, event.clientY]
    const onTable = ([x, y]: Point) => clientToTable(table, node.ownerSVGElement?.getScreenCTM?.(), x, y)

    function pressed(event: PointerEvent): void {
      if (event.button !== 0) return
      event.stopPropagation()
      dragged = false
      if (held) return // a second finger
      held = { id: event.pointerId, from: client(event), ghost: tool.at, dragging: false }
      node.setPointerCapture?.(event.pointerId)
    }
    function moved(event: PointerEvent): void {
      if (event.pointerId !== held?.id) return
      event.stopPropagation()
      const to = client(event)
      held.dragging ||= apart(to, held.from) >= TABLE_ZOOM.dragPx
      const [start, now] = [onTable(held.from), onTable(to)]
      if (!held.dragging || !start || !now) return
      dragged = true
      tool.put([held.ghost[0] + now[0] - start[0], held.ghost[1] + now[1] - start[1]])
    }
    function released(event: PointerEvent): void {
      if (event.pointerId === held?.id) held = null
    }
    function clicked(event: MouseEvent): void {
      const at = onTable(client(event))
      const onBase = at !== null && apart(at, tool.at) <= tool.squadron.radius
      if (dragged || onBase) event.stopPropagation()
      dragged = false
    }

    /** A finger that drags the ghost does not scroll the page: `touch-action` on a part of a drawing is not heeded. */
    function slid(event: TouchEvent): void {
      if (held && event.cancelable) event.preventDefault()
    }

    const listeners: [string, (event: never) => void][] = [
      ['pointerdown', pressed],
      ['pointermove', moved],
      ['pointerup', released],
      ['pointercancel', released],
      ['click', clicked],
      ['touchmove', slid],
    ]
    for (const [type, listener] of listeners) node.addEventListener(type, listener as EventListener, { passive: false })
    return () => {
      for (const [type, listener] of listeners) node.removeEventListener(type, listener as EventListener)
    }
  }
</script>

<g class={['spot', { refused }]}>
  {#if tool.reach !== null}
    {const [x, y] = $derived(tool.squadron.centre)}
    <circle class="reach" data-reach cx={x} cy={y} r={tool.reach} />
    <line class="way" x1={x} y1={y} x2={tool.at[0]} y2={tool.at[1]} />
  {/if}
  {#each tool.suggestions as spot, index (index)}
    <!-- A line without length: its round ends make a dot of the same size on the screen at every zoom. -->
    <path class="dot" data-suggestion={index} d="M{spot[0]} {spot[1]}h0" />
  {/each}
  {#each engaged as { uid, centre } (uid)}
    <line class="engages" data-engages={uid} x1={tool.at[0]} y1={tool.at[1]} x2={centre[0]} y2={centre[1]} />
  {/each}
  {#each reached as piece (piece.uid)}
    <g data-in-reach={piece.uid}><TargetOutline {...piece} /></g>
  {/each}
  <g class="ghost" data-ghost {@attach draggable}>
    <path class="grip" d="M{tool.at[0]} {tool.at[1]}h0" stroke-width={TOUCH_TARGET_PX} />
    <SquadronToken type={tool.squadron.type} centre={tool.at} radius={tool.squadron.radius} ghost outside={refused} />
  </g>
</g>

<style>
  .spot > :not(.ghost) {
    pointer-events: none;
  }

  .reach,
  .way,
  .engages {
    fill: none;
    stroke: var(--color-maneuver);
    stroke-width: var(--table-line-width);
    vector-effect: non-scaling-stroke;
  }

  .way {
    stroke-dasharray: var(--table-dash-dot);
    stroke-linecap: round;
  }

  .engages {
    stroke-width: var(--table-line-width-strong);
  }

  .dot {
    stroke: var(--color-maneuver);
    stroke-width: var(--spot-dot-size);
    stroke-linecap: round;
    stroke-opacity: var(--spot-dot-opacity);
    vector-effect: non-scaling-stroke;
  }

  .refused .way {
    stroke: var(--color-alert);
  }

  .ghost {
    cursor: grab;
  }

  .grip {
    stroke: transparent;
    stroke-linecap: round;
    pointer-events: stroke;
    vector-effect: non-scaling-stroke;
  }
</style>
