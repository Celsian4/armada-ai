/**
 * The spot being set for a squadron: where it moves (`squadron_move`), or where it is put down beside the ship that
 * moved onto it (`place_squadron`). One thing holds it, because two places set it: the table (a drag, a click or
 * tap, the arrow keys) and the decision's control (components/SquadronMove.svelte).
 *
 * `spotTool(...)`, called while the game table is set up, is there for the screen's whole life; `active` says whether
 * the reader's decision asks for a spot now. Each decision starts afresh: a move at the squadron's own spot, a
 * placement at the server's first suggestion. The same decision sent again (a new connection) keeps the ghost.
 *
 * Where the ghost can go: a move anywhere on the table (the server says what is too far); a placement along the
 * line around the ship on which its base touches the ship's, since nowhere else is allowed. The server's suggested
 * spots can always be taken exactly as sent, by a click near one and by `step`: when nothing beside the ship has room,
 * the one suggestion is the only place there is, and it may be off that line.
 *
 * Asking. Whether a spot is allowed is the server's word alone (`preview_spot`). The spot the ghost is at is asked
 * about at most once every `PREVIEW_DEBOUNCE_MS`, also while it is dragged, until there is an answer about that very
 * spot; answers about older ones count for nothing. It can be confirmed (`ready`) once the answer allows it.
 *
 * An error in place of an answer may be about something older, so the same spot is asked about again, at the same
 * pace, `SPOT_CHECK_TRIES` times in all. After that this decision's spots count as ones that cannot be checked: a
 * suggested spot, which the server named itself, can then be confirmed without an answer, any other cannot.
 */
import { PREVIEW_DEBOUNCE_MS, SPOT_CHECK_TRIES, SPOT_KEYS, SPOT_STEPS } from '../config'
import { type TableView, apart, besideBase, screenStepToTable } from './table'
import type {
  GameView, PendingDecision, Point, SceneShip, SceneSquadron, SpotPreview, SpotPreviewResult,
} from './types'

export interface SpotTool {
  readonly squadron: SceneSquadron
  /** A placement: the ship it is put down beside. Null for a move. */
  readonly ship: SceneShip | null
  /** A move: how far its centre may go. Null for a placement. */
  readonly reach: number | null
  /** The server's suggested spots (a move's without the one it stands on). */
  readonly suggestions: Point[]
  /** The place among them of the one the ghost is at; null when it is at none. */
  readonly suggested: number | null
  /** Where the ghost is. */
  readonly at: Point
  /** It is where it started. */
  readonly atStart: boolean
  /** The server's answer about the spot it is at; null while there is none. */
  readonly verdict: SpotPreviewResult | null
  /** `asked`: the answer is on its way; `given_up`: the server did not check it; `none`: not asked yet. */
  readonly asking: 'asked' | 'given_up' | 'none'
  /** It can be confirmed now. */
  readonly ready: boolean
  /** Move the ghost to a spot (a drag). */
  put(point: Point): void
  /** A click or tap: the suggested spot nearest to it within `reachMm`, else the spot itself. */
  tap(point: Point, reachMm: number): void
  /** A step as the reader sees the table, in millimetres. */
  nudge(right: number, up: number): void
  /** The next (1) or the previous (-1) suggested spot. */
  step(by: 1 | -1): void
  /** Back to where it started. */
  back(): void
  confirm(): void
  /** A move: stay where it is. */
  stay(): void
  /** A key of the control's or the table's (`onTable`); whether it was one of the tool's. */
  keyed(event: KeyboardEvent, onTable: boolean): boolean
}

interface Sources {
  view: () => GameView | null
  /** The reader's own decision, with its options. */
  decision: () => PendingDecision | null
  /** How the reader sees the table. */
  table: () => TableView | null
  busy: () => boolean
  previewed: () => SpotPreview | null
  ask: (spot: Point) => boolean
  answer: (spot: Point) => void
}

const same = (one: Point, other: Point) => one[0] === other[0] && one[1] === other[1]

export function spotTool(from: Sources): { readonly active: SpotTool | null } {
  /** What the decision asks a spot for, with the pieces it names; null when it asks for none. */
  const task = $derived.by(() => {
    const [view, decision] = [from.view(), from.decision()]
    if (!view || !decision?.spot) return null
    const { squadron: uid, ship: beside, reach_mm: reach } = decision.spot
    const squadron = view.scene.squadrons.find((one) => one.uid === uid)
    const ship = view.scene.ships.find((one) => one.uid === beside) ?? null
    if (!squadron) return null
    const spots = (decision.options ?? []).flatMap(
      (option): Point[] => (option.kind === 'spot' ? [[option.x, option.y]] : []),
    )
    const start = ship ? (spots[0] ?? besideBase(ship.base, squadron.radius, squadron.centre)) : squadron.centre
    const suggestions = ship ? spots : spots.filter((spot) => !same(spot, squadron.centre))
    return { key: view.answered, squadron, ship, reach, start, suggestions, area: view.scene.play_area }
  })

  let moved = $state.raw<{ key: number; at: Point } | null>(null)
  const at = $derived<Point>(task ? (moved?.key === task.key ? moved.at : task.start) : [0, 0])
  /** What the connection holds about the very spot the ghost is at. */
  const asked = $derived.by(() => {
    const last = task ? from.previewed() : null
    return last && last.x === at[0] && last.y === at[1] ? last : null
  })
  const suggested = $derived.by(() => {
    const index = task?.suggestions.findIndex((spot) => same(spot, at)) ?? -1
    return index < 0 ? null : index
  })
  /** The spot asked about last and how often in a row; once that was in vain, it is `failed`. */
  let tried: { key: number; at: Point; times: number } | null = null
  let failed = $state.raw<{ key: number; at: Point } | null>(null)
  const givenUp = $derived(task !== null && failed?.key === task.key && !asked?.result)
  const ready = $derived(
    task !== null && !from.busy() && (asked?.result ? asked.result.legal : givenUp && suggested !== null),
  )

  // The timer runs on while the ghost moves, and then asks about where it is: a drag asks as it goes, never faster.
  let timer: ReturnType<typeof setTimeout> | null = null
  function stopAsking(): void {
    if (timer !== null) clearTimeout(timer)
    timer = null
  }
  $effect(() => {
    void at
    if (!task || from.busy() || (asked && !asked.refused)) return stopAsking()
    if (asked?.refused && (tried?.times ?? 0) >= SPOT_CHECK_TRIES) {
      failed = { key: task.key, at }
      return stopAsking()
    }
    const { key } = task
    timer ??= setTimeout(() => {
      timer = null
      const again = tried?.key === key && same(tried.at, at)
      if (from.ask(at)) tried = { key, at, times: again ? tried!.times + 1 : 1 }
    }, PREVIEW_DEBOUNCE_MS)
  })
  $effect(() => stopAsking)

  function set(spot: Point): void {
    if (task && !from.busy()) moved = { key: task.key, at: spot }
  }
  function send(spot: Point): void {
    stopAsking() // the decision is answered: nothing more is asked about it
    from.answer(spot)
  }

  const tool: SpotTool = {
    get squadron() {
      return task!.squadron
    },
    get ship() {
      return task!.ship
    },
    get reach() {
      return task!.reach
    },
    get suggestions() {
      return task!.suggestions
    },
    get suggested() {
      return suggested
    },
    get at() {
      return at
    },
    get atStart() {
      return task !== null && same(at, task.start)
    },
    get verdict() {
      return asked?.result ?? null
    },
    get asking() {
      if (givenUp && (suggested !== null || same(failed!.at, at))) return 'given_up'
      return asked ? 'asked' : 'none'
    },
    get ready() {
      return ready
    },
    put([x, y]) {
      if (!task) return
      const { ship, squadron, area } = task
      const onTable: Point = [Math.min(area.width, Math.max(0, x)), Math.min(area.depth, Math.max(0, y))]
      set(ship ? besideBase(ship.base, squadron.radius, onTable) : onTable)
    },
    tap(point, reachMm) {
      const near = (task?.suggestions ?? []).filter((spot) => apart(spot, point) <= reachMm)
      if (near.length) set(near.reduce((one, other) => (apart(other, point) < apart(one, point) ? other : one)))
      else tool.put(point)
    },
    nudge(right, up) {
      const table = from.table()
      if (!table) return
      const [dx, dy] = screenStepToTable(table, right, up)
      tool.put([at[0] + dx, at[1] + dy])
    },
    step(by) {
      const spots = task?.suggestions ?? []
      if (!spots.length) return
      const next = suggested === null ? (by > 0 ? 0 : spots.length - 1) : (suggested + by + spots.length) % spots.length
      set(spots[next])
    },
    back() {
      if (task) set(task.start)
    },
    confirm() {
      if (ready) send(at)
    },
    stay() {
      if (task && !task.ship && !from.busy()) send(task.squadron.centre)
    },
    keyed(event, onTable) {
      if (event.altKey || event.ctrlKey || event.metaKey) return false
      const step = event.shiftKey ? SPOT_STEPS.nudgeFineMm : SPOT_STEPS.nudgeMm
      if (event.key === SPOT_KEYS.left) tool.nudge(-step, 0)
      else if (event.key === SPOT_KEYS.right) tool.nudge(step, 0)
      else if (event.key === SPOT_KEYS.up) tool.nudge(0, step)
      else if (event.key === SPOT_KEYS.down) tool.nudge(0, -step)
      else if (event.key === SPOT_KEYS.back) tool.back()
      else if (onTable && event.key === SPOT_KEYS.confirm) {
        if (!event.repeat) tool.confirm()
      } else return false
      event.preventDefault()
      return true
    },
  }

  return {
    get active() {
      return task ? tool : null
    },
  }
}
